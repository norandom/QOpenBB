"""Admit verified parent outputs into a child snapshot as `house_verified` rows.

A child of an equity analysis reads an earlier child's verified output (a margin, a
closing balance, a yield) as one row of its own snapshot (design, "The v2 path",
"Predecessor rows"). The installed rule that traced records belong to the child's
own tables then still holds, and the number is a service result: the parent is
loaded from the run store under the calling principal, never taken from the request.

Value and context. A v2 parent gives the output's value and financial context. A
v1 parent has no context, so only a dimensionless output is admitted (a percent or
a ratio cannot be misread as an amount in some currency and scale), with its issuer
and period taken from the parent slice. A v1 run must also have been acquired by
the service on this bundle's acquisition: a public v1 run on caller-supplied inputs
reaches verified status too, and must never become a service result here.

Dating. A historical row is dated at its period end. A forecast row (a parent on a
`scenario_year` slice) is dated at the child's cutoff date, because the installed
eligibility test rejects observations dated after the cutoff; the forecast period
stays in its context.

Information time. `published_at` is the latest availability (publication or
vintage) among the source records the output cites; a parent citing anything
available after the child's decision instant is refused. If any cited record is
undated, or the output cites none, the row is undated: the latest receipt of the
other records would make the row look available while part of its evidence was
not. Undated rows still reach the child, and the method's eligibility rules refuse
them, as they refuse an undated bundle fact. The parent's computation time never
dates the row; analyses run after their decision instant.

Identity. `source_record_id` is the parent output fingerprint and the record ID
hashes the reference without its run ID, so a duplicated parent run gives the same
row and the same child input fingerprint. The run ID stays on the request, which
the revision manifest records. A row's entity is the parent slice's listing, so two
share classes or two issuers in one table never collide on the table key.

Withheld parents. Only a table declared `nullable` receives a withheld parent, as a
null row carrying the plan's reason. Every other refusal is a `PredecessorRefused`
raised while the snapshot is resolved, before any child starts.
"""

import json
from collections.abc import Mapping, Sequence
from datetime import datetime
from hashlib import sha256
from typing import Literal, Protocol

from pydantic import ValidationError

from ..contracts.descriptors import OutputDescriptor
from ..contracts.equity_evidence import EvidenceBundle
from ..contracts.inputs import FinancialContext, Observation, Transformation
from ..contracts.results import ModelRun, OutputResult, VerificationEvidence
from ..contracts.v2.inputs import EvidenceSlice, ObservationV2, PredecessorReference, ResolvedSource
from ..contracts.v2.results import OutputResultV2
from ..models.registry import ModelRegistry
from .evidence_resolver import SLICE_FIELDS, PredecessorRow, SliceTable, SliceUnavailable, slice_restriction
from .ports import Principal
from .run_store import RunNotFound

# Units without a currency or physical dimension, the only v1 outputs a child may read.
DIMENSIONLESS_UNITS = frozenset({"percent", "ratio", "percentage_points", "basis_points"})
_NOT_FOUND = "predecessor run not found"


class PredecessorRefused(SliceUnavailable):
    """A predecessor reference that cannot become a row; `code` names the failed check.

    A foreign run and a missing run share the code and the message, so a caller
    cannot probe another owner's run IDs.
    """

    def __init__(self, code: str, detail: str) -> None:
        self.code = code
        super().__init__(f"{code}: {detail}")


class RunReader(Protocol):
    def get(self, run_id: str, principal: Principal) -> ModelRun: ...


class PredecessorResolver:
    """The `predecessor_rows` seam of the resolver, reading parents from the v1 and v2 run stores.

    The registry names the parent's method: its descriptor decides which store holds
    the run (the snapshot version it reads) and states the unit of an output that
    was never evaluated.
    """

    def __init__(self, v1_runs: RunReader, v2_runs: RunReader, registry: ModelRegistry) -> None:
        self._runs = {"1": v1_runs, "2": v2_runs}
        self._registry = registry

    def __call__(
        self, bundle: EvidenceBundle, source: ResolvedSource, principal: Principal, tables: Sequence[SliceTable],
    ) -> tuple[PredecessorRow, ...]:
        receiving = {table.table_id: table for table in tables if table.predecessors}
        return tuple(
            PredecessorRow(table_id=item.input_id, row=self._row(bundle, source.slice, item, principal, receiving))
            for item in source.predecessors
        )

    def _row(
        self, bundle: EvidenceBundle, child: EvidenceSlice, item: PredecessorReference, principal: Principal,
        receiving: Mapping[str, SliceTable],
    ) -> ObservationV2:
        table = receiving.get(item.input_id)
        if table is None:
            raise PredecessorRefused("predecessor_table", f"table {item.input_id} does not receive predecessor rows")
        if item.withheld_reason is not None and not table.nullable:
            raise PredecessorRefused("parent_withheld", f"table {item.input_id} admits verified parents only")
        _require_bundle_slice(bundle, item.parent_slice)
        definition, version = self._definition(item)
        if item.run_id is None:
            return _build(item, child, _slice_context(definition.unit, item.parent_slice, "unknown"), None, None)
        run = self._load(item, principal, version)
        output = _checked_output(run, item, bundle, version)
        context = _row_context(output, item.parent_slice, withheld=item.withheld_reason is not None)
        value = None if item.withheld_reason is not None else output.value
        return _build(item, child, context, value, _availability(run, output, child.cutoff.decision_at))

    def _definition(self, item: PredecessorReference) -> tuple[OutputDescriptor, str]:
        try:
            descriptor = self._registry.resolve(item.model_id, item.method_version).describe()
        except LookupError:
            raise PredecessorRefused("parent_method", f"{item.model_id}@{item.method_version} is not installed") from None
        version = descriptor.input_schema_version
        if version not in self._runs:
            raise PredecessorRefused("parent_method", f"no run store holds runs of snapshot version {version}")
        definition = next((entry for entry in descriptor.outputs if entry.output_id == item.output_id), None)
        if definition is None:
            raise PredecessorRefused("parent_method", f"{item.model_id}@{item.method_version} has no output {item.output_id}")
        if definition.value_type != "decimal" or (version == "1" and definition.unit not in DIMENSIONLESS_UNITS):
            raise PredecessorRefused("parent_unit", f"output {item.output_id} is not a v2 or dimensionless v1 number")
        return definition, version

    def _load(self, item: PredecessorReference, principal: Principal, version: str) -> ModelRun:
        try:
            return self._runs[version].get(item.run_id, principal)
        except RunNotFound:
            raise PredecessorRefused("parent_not_found", _NOT_FOUND) from None


def _require_bundle_slice(bundle: EvidenceBundle, part: EvidenceSlice) -> None:
    """The parent slice must be a slice of this bundle, at the bundle's decision instant."""
    try:
        listing = bundle.listing(part.listing_id)
    except KeyError:
        raise PredecessorRefused("parent_slice", f"listing {part.listing_id} is not in the bundle") from None
    if listing.entity_id != part.entity_id or part.cutoff != bundle.cutoff_for(part.listing_id):
        raise PredecessorRefused("parent_slice", f"the parent slice of {part.listing_id} is not a slice of this bundle")


def _checked_output(run: ModelRun, item: PredecessorReference, bundle: EvidenceBundle, version: str) -> OutputResult:
    if (run.descriptor.model_id, run.descriptor.method_version) != (item.model_id, item.method_version):
        raise PredecessorRefused("parent_method", f"run {item.run_id} is not a run of {item.model_id}@{item.method_version}")
    provenance = run.inputs.provenance
    if version == "1":
        # Only the service's own acquisition on this bundle; the public v1 path records caller inputs as user supplied.
        admissible = provenance.origin == "service_acquired" and provenance.acquisition_id == bundle.acquisition_id
    else:
        admissible = provenance.bundle_id == bundle.bundle_id
    if not admissible:
        raise PredecessorRefused("parent_source", f"run {item.run_id} was not resolved from this bundle")
    recorded = {name: value for name, value in provenance.query if name in SLICE_FIELDS}
    if recorded != dict(slice_restriction(item.parent_slice)) or run.inputs.cutoff != item.parent_slice.cutoff:
        raise PredecessorRefused("parent_slice", f"run {item.run_id} was evaluated on another slice")
    output = next((entry for entry in run.outputs if entry.output_id == item.output_id), None)
    if output is None:
        raise PredecessorRefused("parent_method", f"run {item.run_id} has no output {item.output_id}")
    if VerificationEvidence.fingerprint_output(output, run.trace, run.checks) != item.output_fingerprint:
        raise PredecessorRefused("parent_fingerprint", f"output {item.output_id} differs from the referenced fingerprint")
    if item.withheld_reason is None and output.status != "verified":
        code = "parent_withheld" if output.status == "withheld" else "parent_unverified"
        raise PredecessorRefused(code, f"output {item.output_id} of run {item.run_id} is {output.status}")
    return output


def _row_context(output: OutputResult, part: EvidenceSlice, *, withheld: bool) -> FinancialContext:
    """The parent's stated context; else, from v1 or a context-free withheld output, one built from the slice."""
    if isinstance(output, OutputResultV2) and output.context is not None:
        return FinancialContext.model_validate(output.context.model_dump())
    return _slice_context(output.unit, part, "unknown" if withheld else "rate")


def _slice_context(unit: str, part: EvidenceSlice, quantity: Literal["rate", "unknown"]) -> FinancialContext:
    # A cutoff-date slice has no statement period; its value is measured on the cutoff date.
    return FinancialContext(
        unit=unit, quantity=quantity, period_end=part.period_end or part.cutoff.observation_date,
        fiscal_period=part.fiscal_period,
    )


def _availability(run: ModelRun, output: OutputResult, decision_at: datetime) -> datetime | None:
    """The latest availability of the cited records, None if any is undated; later than the decision is refused."""
    records = {row.record_id: row for table in run.inputs.tables for row in table.rows}
    cited = [
        records[record_id] for entry in run.trace if entry.trace_id in output.trace_ids
        for record_id in entry.source_record_ids
    ]
    # A v1 snapshot does not bound its rows by the cutoff, so a v1 parent may cite later
    # information; no as-of claim of the child may rest on it, whatever else it cites.
    if any(stamp is not None and stamp > decision_at for row in cited for stamp in (row.published_at, row.vintage_at)):
        raise PredecessorRefused("parent_availability", "the parent cites information available after the decision instant")
    if not cited or any(_undated(row) for row in cited):
        return None
    return max(max(row.published_at, row.vintage_at or row.published_at) for row in cited)


def _undated(row: Observation) -> bool:
    # The installed eligibility test treats unknown or unavailable vintage coverage as undated too.
    return row.published_at is None or row.context.vintage_coverage in ("unknown", "unavailable")


def _build(
    item: PredecessorReference, child: EvidenceSlice, context: FinancialContext, value: object,
    published_at: datetime | None,
) -> ObservationV2:
    part = item.parent_slice
    observed = child.cutoff.observation_date if part.grain == "scenario_year" else context.period_end
    try:
        return ObservationV2(
            record_id=_record_id(item), entity_id=part.listing_id, metric_id=f"{item.model_id}.{item.output_id}",
            observation_date=observed, context=context, value=value, category="house_verified", capture=None,
            published_at=published_at, source_record_id=item.row_source_record_id(),
            withheld_reason=item.withheld_reason,
            transformations=(Transformation(
                transformation_id="house_verified_predecessor", version="1", description=_statement(item),
            ),),
        )
    except ValidationError as error:
        raise PredecessorRefused("predecessor_row", f"output {item.output_id} cannot form a row: "
                                 f"{error.errors()[0]['msg']}") from None


def _record_id(item: PredecessorReference) -> str:
    """Hash the reference without its run ID: every plan input, none of the run's identity."""
    identity = json.dumps(item.model_dump(mode="json", exclude={"run_id"}), sort_keys=True, separators=(",", ":"))
    return "predecessor." + sha256(identity.encode("utf-8")).hexdigest()


def _statement(item: PredecessorReference) -> str:
    """Whose output the row is, for which listing, period and scenario."""
    part = item.parent_slice
    stated = [f"{item.model_id}@{item.method_version} output {item.output_id}", f"listing {part.listing_id}",
              f"grain {part.grain}"]
    stated += [f"{name.replace('_', ' ')} {value}" for name, value in (
        ("fiscal_period", part.fiscal_period), ("period_end", part.period_end), ("scenario", part.scenario_id),
    ) if value is not None]
    return "; ".join(stated)
