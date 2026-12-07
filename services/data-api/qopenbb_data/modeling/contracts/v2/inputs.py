"""Version 2 inputs: a service-resolved snapshot and the request that names its source.

A v2 snapshot is built only by the analysis service from one frozen evidence
bundle. Every row states how its value was captured, so a reviewed filing line or
a figure typed from a report is never presented as provider data, a projected line
is never presented as a reported one, and a verified result of an earlier run enters
a child as a `house_verified` row instead of as a caller-supplied number.

Each class subclasses its v1 counterpart without editing it. The installed rule,
output and reference helpers are typed to the v1 classes and read snapshots by
attribute, so they accept a v2 snapshot unchanged. The v1 classes keep their own
literals: a v1 table, snapshot or run rejects a v2 row, provenance or version.
"""

import re
from typing import Annotated, Literal, Self

from pydantic import Field, StringConstraints, model_validator

from ..checks import PolicyException
from ..common import Contract, Description, FinancialDate, Identifier, require_unique
from ..inputs import (
    AssumptionSet,
    EvaluationCutoff,
    InputSnapshot,
    Observation,
    ObservationTable,
    SourceProvenance,
)

# SHA-256 hex digest produced by `VerificationEvidence.fingerprint_output`.
FINGERPRINT_PATTERN = r"^[0-9a-f]{64}$"
Fingerprint = Annotated[str, StringConstraints(strict=True, pattern=FINGERPRINT_PATTERN)]

# `provider_api`: returned by an allowlisted provider adapter. `reviewed_filing`:
# hand-captured from a filing and independently reviewed. `issuer_report`: typed
# from the issuer's own report, an anchor or an actual house line; it claims neither
# a provider response nor a review record, and is never an estimate. `analyst_projection`: a projected line
# supplied by an analyst or a driver model; it claims no report and no provider,
# and is always an estimate. A `house_verified` row has no capture of its own; its
# evidence is cited by the parent run it names.
Capture = Literal["provider_api", "reviewed_filing", "issuer_report", "analyst_projection"]


class ObservationV2(Observation):
    category: Literal["raw", "provider", "estimate", "house_verified"]
    capture: Capture | None
    withheld_reason: Description | None = None

    @model_validator(mode="after")
    def validate_capture(self) -> Self:
        if self.category == "house_verified":
            return self._validate_predecessor()
        if self.capture is None:
            raise ValueError("a captured row must state how its value was captured")
        if self.capture == "reviewed_filing" and self.category == "provider":
            raise ValueError("a reviewed filing line cannot be labelled as provider data")
        if self.capture == "issuer_report" and self.category == "provider":
            raise ValueError("a figure typed from the issuer's report cannot be labelled as provider data")
        # An anchor or an actual house line is a reported figure. Admitting an estimate
        # here would let a projection be attributed to the issuer's report.
        if self.capture == "issuer_report" and self.category != "raw":
            raise ValueError("a figure typed from the issuer's report is a reported figure, not an estimate")
        # The converse does not hold: a provider's consensus figure is an estimate too.
        if self.capture == "analyst_projection" and self.category != "estimate":
            raise ValueError("a projected line is an estimate")
        if self.withheld_reason is not None:
            raise ValueError("only a withheld predecessor row carries a withholding reason")
        return self

    def _validate_predecessor(self) -> Self:
        # The source ID is `PredecessorReference.row_source_record_id()`: the parent
        # output fingerprint, or the reference fingerprint for an unevaluated parent.
        if self.capture is not None:
            raise ValueError("a house_verified row inherits its capture from the parent run")
        if self.source_record_id is None or not re.fullmatch(FINGERPRINT_PATTERN, self.source_record_id):
            raise ValueError("a house_verified row cites its predecessor fingerprint")
        if (self.value is None) != (self.withheld_reason is not None):
            raise ValueError("a predecessor row is null exactly when its parent was withheld with a reason")
        return self


class ObservationTableV2(ObservationTable):
    rows: Annotated[tuple[ObservationV2, ...], Field(max_length=10_000)]


class ResolvedProvenance(SourceProvenance):
    """The frozen bundle a child snapshot was resolved from.

    `retrieved_at` is the bundle's freeze time, fixed per bundle, so repeated
    resolutions of one child share an input fingerprint. The bundle, not an
    acquisition, identifies the evidence, so the inherited acquisition ID is null.
    """

    origin: Literal["service_resolved"]
    acquisition_id: None = None
    bundle_id: Identifier


class InputSnapshotV2(InputSnapshot):
    schema_version: Literal["2"] = "2"
    provenance: ResolvedProvenance
    tables: Annotated[tuple[ObservationTableV2, ...], Field(min_length=1, max_length=64)]
    cutoff: EvaluationCutoff

    @model_validator(mode="after")
    def validate_information_time(self) -> Self:
        # The bundle admits nothing published or revised after its decision instant,
        # so no as-of claim in a child can rest on later information.
        instant = self.cutoff.decision_at
        for table in self.tables:
            for row in table.rows:
                if any(stamp is not None and stamp > instant for stamp in (row.published_at, row.vintage_at)):
                    raise ValueError(f"row {row.record_id} is dated after the decision instant")
        return self


class EvidenceSlice(Contract):
    """The part of a bundle one child may read: one issuer, one period, one cutoff.

    A slice holds statement rows at or before `period_end` plus the listing's market
    value row on the cutoff date. Statement rows are annual, because the installed
    filing selector prefers quarter rows when present. Enterprise value pins a balance
    sheet date and therefore uses a `fiscal_year` slice with the cutoff-date market
    value row. A `cutoff_date` slice (the peer benchmark) has no statement period of
    its own and reads its issuers through predecessor references.
    """

    entity_id: Identifier
    listing_id: Identifier
    grain: Literal["fiscal_year", "scenario_year", "cutoff_date"]
    fiscal_period: Identifier | None = None
    period_end: FinancialDate | None = None
    scenario_id: Identifier | None = None
    cutoff: EvaluationCutoff

    @model_validator(mode="after")
    def validate_period(self) -> Self:
        dated = (self.fiscal_period is not None, self.period_end is not None)
        if self.grain == "cutoff_date":
            if any(dated) or self.scenario_id is not None:
                raise ValueError("a cutoff-date slice has no statement period or scenario")
            return self
        if not all(dated):
            raise ValueError("a fiscal or scenario year slice names its fiscal period and period end")
        if (self.grain == "scenario_year") != (self.scenario_id is not None):
            raise ValueError("a scenario identity is required exclusively for a scenario year")
        if self.grain == "fiscal_year" and self.period_end > self.cutoff.observation_date:
            raise ValueError("an actual fiscal year must be complete by the cutoff date")
        return self


class PredecessorReference(Contract):
    """One output of another planned child that this child reads as a `house_verified` row.

    `parent_slice` is the parent child's own slice, copied by the analysis plan. It
    states whose output this is (issuer and listing) and for which fiscal period,
    period end or scenario, so peers that share a fiscal year end stay distinct rows
    in a `peer_benchmark` table. The resolver checks it against the parent run.

    Without `withheld_reason` the parent ran and its output must be verified. With a
    reason, the resolver writes a null row carrying it, which only a nullable
    predecessor table accepts, so the benchmark can count and list the exclusion:
    - the parent ran and its output was withheld or unverified;
    - the parent ran and is verified, but the plan withholds it for this use, for
      example a yield whose filing span missed the target period;
    - the plan withheld the parent child without evaluating it. Such a reference
      has no run ID and no output fingerprint.
    """

    input_id: Identifier
    model_id: Identifier
    method_version: Identifier
    output_id: Identifier
    parent_slice: EvidenceSlice
    run_id: Identifier | None = None
    output_fingerprint: Fingerprint | None = None
    withheld_reason: Description | None = None

    @model_validator(mode="after")
    def validate_parent(self) -> Self:
        if (self.run_id is None) != (self.output_fingerprint is None):
            raise ValueError("a parent run and its output fingerprint are cited together")
        if self.run_id is None and self.withheld_reason is None:
            raise ValueError("a parent without a run must be withheld with a reason")
        return self

    def row_source_record_id(self) -> str:
        """The deterministic `source_record_id` of the row this reference resolves to.

        A parent that ran is cited by its output fingerprint, so a duplicated parent
        run leaves the child's input fingerprint unchanged. A parent withheld without
        evaluation has no output; the fingerprint of this reference is used instead.
        It depends only on plan inputs (method, output, parent slice with its
        bundle-fixed cutoff, and reason), so repeated resolutions share it.
        """
        return self.output_fingerprint or self.fingerprint()


class ResolvedSource(Contract):
    """A child's evidence, constructed only by the analysis service; no public route accepts it."""

    bundle_id: Identifier
    slice: EvidenceSlice
    predecessors: Annotated[tuple[PredecessorReference, ...], Field(max_length=256)] = ()

    @model_validator(mode="after")
    def validate_predecessors(self) -> Self:
        # One row per table, parent identity, period and output; a run output is read once.
        require_unique(tuple(_predecessor_key(item) for item in self.predecessors), "predecessor output")
        require_unique(
            tuple((item.run_id, item.output_id) for item in self.predecessors if item.run_id is not None),
            "predecessor run output",
        )
        return self


def _predecessor_key(item: PredecessorReference) -> tuple:
    parent = item.parent_slice
    return (
        item.input_id, item.model_id, item.output_id, parent.entity_id, parent.listing_id,
        parent.grain, parent.fiscal_period, parent.period_end, parent.scenario_id,
    )


_V1_SOURCES = ("inputs", "acquisition")


class EvaluationRequestV2(Contract):
    """An exact method and its single resolved source.

    v1 requests choose `inputs` or `acquisition`; a v2 request has only `resolved`,
    so a caller-supplied snapshot can never enter an analysis revision as a result.
    """

    model_id: Identifier
    method_version: Identifier
    assumptions: AssumptionSet
    resolved: ResolvedSource
    exceptions: Annotated[tuple[PolicyException, ...], Field(max_length=256)] = ()

    @model_validator(mode="before")
    @classmethod
    def validate_source(cls, fields: object) -> object:
        if isinstance(fields, dict) and any(name in fields for name in _V1_SOURCES):
            raise ValueError("evaluation requires exactly one input source: resolved")
        return fields

    @model_validator(mode="after")
    def validate_exceptions(self) -> Self:
        require_unique(tuple(item.exception_id for item in self.exceptions), "policy exception")
        return self
