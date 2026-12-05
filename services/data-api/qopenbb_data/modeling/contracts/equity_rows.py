"""Chapter rows: each number the storybook displays, with where it came from and why it may be trusted.

Charts, tables and the finding share one row ID, derived from the row's key, so a
plotted mark, its table cell and a sentence that cites it cannot point at
different numbers. A row holds exactly one of an exact decimal value or a typed
withholding reason. Its origin separates a service result from a provider field,
a reviewed filing line and an analyst's own entry.

What the contract enforces toward design disproof condition 2 (a caller-supplied
number entering a revision as a service result): a service row that shows a value
cites a run output and its fingerprint, only a service row may carry run, check,
exception or trace evidence, and an analyst row is fixed to origin `analyst` with
status `analyst_owned`. What it cannot enforce: that the value equals the cited
run output, or that the run belongs to this revision. A relabelled copy of any row
with an unrelated citation still validates, so the projection must build service
rows only from the runs it reads (task 5.5); task 3.5 proves the condition end to end.

Design: `.kiro/specs/equity-analysis-storybook/design.md`, sections "Storage,
invalidation and presentation" and "Methods".
"""

from hashlib import sha256
from json import dumps
from typing import Annotated, Literal, Self

from pydantic import Field, StringConstraints, model_validator

from .checks import CheckOutcome
from .common import (
    Contract,
    Currency,
    Description,
    FinancialDate,
    FinancialDecimal,
    Identifier,
    References,
    ScaleExponent,
    require_unique,
)
from .v2.inputs import Fingerprint
from .v2.results import Quantity

# Raised whenever the fields entering a row identity change, so saved findings and
# dashboards cannot match a new row to an old ID.
ROW_IDENTITY_VERSION = "1"
RowId = Annotated[str, StringConstraints(strict=True, pattern=r"^row-[0-9a-f]{64}$")]

# The chapters of the financial workflow, in the dependency order of requirement 6.1.
# Scenario drivers are shown in the forecast chapter they drive.
Chapter = Literal["actuals", "balance_sheet", "forecast", "cash_yield", "economic_adjustments", "peer_review"]
# Chapters whose rows are statement lines or schedule movements, the only rows a
# finding may name as its statement-level driver (requirement 5.5).
STATEMENT_CHAPTERS = ("actuals", "balance_sheet", "forecast")
# `partial_year` is the current fiscal year before it completes (requirement 1.2).
Horizon = Literal["actual", "partial_year", "forecast"]
# The four peer factors of requirement 5.2, named as the method outputs are.
PeerFactor = Literal["fcf_yield", "operating_margin", "revenue_growth", "net_debt_to_ebitda"]
# `service_result`: an output of a run in this revision. `provider_api` and
# `reviewed_filing`: a captured fact from the revision's bundle, as in `v2.inputs.Capture`.
# `analyst`: a value the analyst entered, such as a driver; never a service result.
RowOrigin = Literal["service_result", "provider_api", "reviewed_filing", "analyst"]
RowStatus = Literal["verified", "unverified", "policy_exception", "withheld", "observed", "analyst_owned"]
_STATUSES_BY_ORIGIN = {
    "service_result": ("verified", "unverified", "policy_exception", "withheld"),
    "provider_api": ("observed", "withheld"),
    "reviewed_filing": ("observed", "withheld"),
    "analyst": ("analyst_owned",),
}
_FACT_KIND = {"provider_api": "provider_fact", "reviewed_filing": "filing_fact"}

# Why no value is shown. The causes stay apart because they call for different
# analyst action; requirement 6.5 and the design keep a failed tie, a missing
# denominator, unknown applicability and a policy exception separate.
# - failed_tie: a statement tie or roll-forward fell in the fail band.
# - failed_check: another blocking precondition or invariant failed.
# - missing_denominator: the denominator is absent, zero, or not positive where the
#   definition requires it (revenue, prior revenue, adjusted EBITDA, market value).
# - unknown_applicability: the treatment or definition is not established for this
#   issuer, such as an unknown SBC basis.
# - verification_mismatch: the independent reference disagrees beyond tolerance.
# - missing_input: a required observation or disclosure is absent, such as a gap year.
# - information_time: the input was not demonstrably public by the cutoff.
# - incompatible_basis: contradictory units, currencies, period spans or accounting bases.
#   A yield child whose filing span is not the target fiscal year uses this code
#   (task 8.1); a target year with no filing at all is missing_input.
# - incompatible_sector_model: the issuer needs a distinct sector model, such as a
#   bank or insurer, and the industrial definition does not apply (requirement 1.4);
#   the explanation names the incompatible definitions.
# - dependency_withheld: a required predecessor output was withheld.
# - insufficient_peers: no eligible peer remains, so no benchmark is formed.
# - deferred_scope: withheld by the approved first-delivery scope.
WithholdingCode = Literal[
    "failed_tie", "failed_check", "missing_denominator", "unknown_applicability",
    "verification_mismatch", "missing_input", "information_time", "incompatible_basis",
    "dependency_withheld", "insufficient_peers", "deferred_scope", "incompatible_sector_model",
]
# Codes whose cause is a failing check, which the withholding must cite.
CHECK_CODES = ("failed_tie", "failed_check")
_FAILING = ("fail", "unknown", "error")


class RowKey(Contract):
    """What a row measures, for whom, when and from which origin; the source of its ID.

    `entity_id` is the economic issuer and `listing_id` the listing whose slice the
    row belongs to, so two share classes of one issuer remain two rows. A cutoff-date
    measure such as a current-date yield has `period_end` on the observation date and
    names its latest eligible fiscal period. `basis` names the definition the value
    follows, for example `reported`, `provider_normalized`, `house` or `lease_adjusted`.
    """

    chapter: Chapter
    entity_id: Identifier
    listing_id: Identifier
    measure: Identifier
    basis: Identifier
    horizon: Horizon
    fiscal_period: Identifier | None = None
    period_start: FinancialDate | None = None
    period_end: FinancialDate
    scenario_id: Identifier | None = None
    factor: PeerFactor | None = None
    origin: RowOrigin

    @model_validator(mode="after")
    def validate_key(self) -> Self:
        if self.period_start is not None and self.period_start > self.period_end:
            raise ValueError("period start must not follow the period end")
        if (self.horizon == "forecast") != (self.scenario_id is not None):
            raise ValueError("a scenario identity is required exclusively for a forecast row")
        if self.factor is not None and self.chapter != "peer_review":
            raise ValueError("a peer factor belongs to the peer_review chapter")
        return self

    @property
    def row_id(self) -> str:
        """`row-` and the SHA-256 hex of the key's JSON with `identity_version` added.

        The payload is `{"identity_version": "1", **key.model_dump(mode="json")}`,
        every field present (null included), keys sorted, separators `,` and `:`.
        Dates are ISO strings. The value, status and evidence do not enter, so a
        recomputed row keeps its ID and a saved finding still finds it.
        """
        payload = {"identity_version": ROW_IDENTITY_VERSION, **self.model_dump(mode="json")}
        encoded = dumps(payload, sort_keys=True, separators=(",", ":"))
        return f"row-{sha256(encoded.encode('utf-8')).hexdigest()}"


class RowReference(Contract):
    """A row ID with the key it is derived from, so a link is readable without the row itself."""

    row_id: RowId
    key: RowKey

    @model_validator(mode="after")
    def validate_identity(self) -> Self:
        if self.row_id != self.key.row_id:
            raise ValueError("row ID differs from the ID derived from its key")
        return self

    @classmethod
    def of(cls, key: RowKey) -> "RowReference":
        return cls(row_id=key.row_id, key=key)


class WithholdingReason(Contract):
    """A typed cause and its wording; `check_ids` name failing checks carried by the row.

    The wording is generated deterministically by the plan or method, so a repeated
    projection shows the same reason.
    """

    code: WithholdingCode
    explanation: Description
    check_ids: References = ()


class Qualifier(Contract):
    """A condition the reader must weigh, such as the lease basis on yield and margin.

    `row_ids` name the rows that quantify it, for example the issuer's lease principal paid.
    """

    code: Identifier
    explanation: Description
    row_ids: Annotated[tuple[RowId, ...], Field(max_length=32)] = ()


class EvidenceReference(Contract):
    """A record in the revision's frozen bundle: a fact ID, or a receipt's filing ID."""

    kind: Literal["provider_fact", "filing_fact", "publication_receipt"]
    record_id: Identifier


class RunOutputReference(Contract):
    """The run output a service row shows. An installed v1 method publishes to the v1 store."""

    run_store: Literal["v1", "v2"]
    run_id: Identifier
    model_id: Identifier
    method_version: Identifier
    output_id: Identifier
    output_fingerprint: Fingerprint


class ChapterRow(RowReference):
    """One displayed number with its status, checks, qualifiers and drill-down references.

    A policy exception lets a value be shown after a failed blocking check, but never
    as verified, and never over an independent-reference mismatch: a mismatch always
    withholds the row, whatever exceptions it carries. Checks are the installed check
    outcomes, so the row exposes the production value, the independent value and the
    unit-specific tolerance before display rounding (requirement 6.5). `trace_ids`
    name trace entries of the cited run; `source_row_ids` name the rows it was built from.

    As on `OutputContext`, `currency` and `scale` have no default: a projection that
    forgot the scale would show EUR 9,156m as EUR 9,156, so both are always stated,
    the currency as null for a percent, a day count or a share count.
    """

    value: FinancialDecimal | None
    withheld: WithholdingReason | None
    unit: Identifier
    currency: Currency | None
    scale: ScaleExponent
    quantity: Quantity
    status: RowStatus
    note: Description | None = None
    reference_status: Literal["match", "mismatch", "unavailable"] | None = None
    run: RunOutputReference | None = None
    checks: Annotated[tuple[CheckOutcome, ...], Field(max_length=256)] = ()
    exception_ids: References = ()
    trace_ids: References = ()
    evidence: Annotated[tuple[EvidenceReference, ...], Field(max_length=256)] = ()
    source_row_ids: Annotated[tuple[RowId, ...], Field(max_length=256)] = ()
    assumption_ids: References = ()
    qualifiers: Annotated[tuple[Qualifier, ...], Field(max_length=32)] = ()
    author: Identifier | None = None

    @model_validator(mode="after")
    def validate_measure(self) -> Self:
        if (self.value is None) == (self.withheld is None):
            raise ValueError("a row states exactly one of a value or a withholding reason")
        if (self.status == "withheld") != (self.withheld is not None):
            raise ValueError("withheld status is used exactly when a withholding reason is given")
        if self.quantity == "stock" and self.key.period_start is not None:
            raise ValueError("a stock is measured at a balance date and has no period start")
        if self.quantity == "flow" and self.key.period_start is None:
            raise ValueError("a flow requires its measurement interval")
        if self.unit == "currency" and self.currency is None:
            raise ValueError("a currency amount states its currency")
        require_unique(tuple(item.code for item in self.qualifiers), "qualifier")
        return self

    @model_validator(mode="after")
    def validate_origin(self) -> Self:
        origin = self.key.origin
        if self.status not in _STATUSES_BY_ORIGIN[origin]:
            raise ValueError(f"a row of origin {origin} cannot have status {self.status}")
        if origin != "service_result" and (
            self.run or self.reference_status or self.checks or self.exception_ids or self.trace_ids
        ):
            raise ValueError("only a service result carries run, reference, check, exception or trace evidence")
        if origin != "analyst" and self.author is not None:
            raise ValueError("only an analyst row names an author")
        if origin == "analyst" and (self.author is None or len(self.assumption_ids) != 1):
            raise ValueError("an analyst row names its author and exactly one assumption")
        if origin in _FACT_KIND:
            self._validate_fact_evidence(_FACT_KIND[origin])
        return self

    @model_validator(mode="after")
    def validate_service_status(self) -> Self:
        if self.key.origin != "service_result":
            return self
        if (self.run is None) != (self.reference_status is None):
            raise ValueError("a run output and its reference comparison are cited together")
        if self.run is None and self.status != "withheld":
            raise ValueError("a service result with a value cites its run output")
        mismatch = self.reference_status == "mismatch"
        coded = self.withheld is not None and self.withheld.code == "verification_mismatch"
        if mismatch != coded:
            raise ValueError("a reference mismatch withholds the row as verification_mismatch")
        self._validate_shown_status()
        if self.withheld is not None and self.withheld.code in CHECK_CODES:
            self._validate_cited_checks(self.withheld.check_ids)
        return self

    def _validate_shown_status(self) -> None:
        failing_blocking = any(
            check.severity == "blocking" and check.status != "pass" for check in self.checks
        )
        if self.status == "verified" and (
            self.reference_status != "match" or failing_blocking or not self.trace_ids or self.exception_ids
        ):
            raise ValueError("a verified row requires a matching reference, passing blocking checks and trace")
        if self.status == "policy_exception" and not (self.exception_ids and failing_blocking):
            raise ValueError("policy_exception status requires an exception over a failed blocking check")
        if self.status == "unverified" and self.exception_ids:
            raise ValueError("an unverified row with a policy exception has policy_exception status")
        if self.status in ("unverified", "policy_exception") and self.note is None:
            raise ValueError("an unverified or policy_exception row requires a note")

    def _validate_cited_checks(self, check_ids: tuple[str, ...]) -> None:
        failing = {check.rule_id for check in self.checks if check.status in _FAILING}
        if not check_ids or not set(check_ids) <= failing:
            raise ValueError("a failed tie or check withholding cites its failing checks")

    def _validate_fact_evidence(self, kind: str) -> None:
        kinds = {item.kind for item in self.evidence}
        other = "filing_fact" if kind == "provider_fact" else "provider_fact"
        if kind not in kinds or other in kinds:
            raise ValueError(f"a {self.key.origin} row cites a {kind} and no {other}")
