"""Captured historical facts for an equity analysis bundle (`equity_evidence@2`).

An analysis freezes historical inputs from two captures (owner decisions 113 and
114): provider API responses (`provider_api`) for statements and listed market
quotes, and parsed figures typed from an issuer's own report (`issuer_report`)
for validation anchors, rounding units and share counts. Statement and report
facts carry optional report identity (`report_id`) and optional `published_at`
without mandatory publication receipts or two-person review records (decisions 1,
2, 21, 25, 35 and 113). Provider and market facts retain `retrieved_at` and
`response_digest`; provider date fields stay verbatim and never become
`published_at`. Mapping raw provider fields to house statement lines belongs to
the issuer-mapping adapter. The bundle that freezes these facts is
`equity_evidence.EvidenceBundle`.

Design: `.kiro/specs/equity-analysis-storybook/design-annual-fcf.md`, section 10
(decisions 113 and 114).
"""

import re
from datetime import date
from hashlib import sha256
from json import dumps
from typing import Annotated, Literal, Self

from pydantic import Field, StringConstraints, model_validator

from .common import (
    Contract,
    Currency,
    Description,
    FinancialDate,
    FinancialDecimal,
    Identifier,
    ScaleExponent,
    Timestamp,
    require_unique,
)

Sha256 = Annotated[str, StringConstraints(strict=True, pattern=r"^[0-9a-f]{64}$")]
# Kept verbatim: provider filing/accepted dates can be local text without an offset,
# so they are not timestamps and never become `published_at`.
ProviderDate = Annotated[
    str, StringConstraints(strict=True, pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}( [0-9]{2}:[0-9]{2}:[0-9]{2})?$")
]

IssuerPerimeter = Literal["issuer_consolidated", "continuing_operations"]
Perimeter = IssuerPerimeter | Literal["discontinued_operations", "segment"]
CoreStatement = Literal["balance_sheet", "income_statement", "cash_flow"]
Statement = CoreStatement | Literal[
    "comprehensive_income", "equity_changes", "note", "supplementary", "market"
]
# A balance date is a stock, or a market value, on `period_end`. The interim kinds
# keep a standalone quarter apart from a cumulative year-to-date amount.
PeriodKind = Literal["balance_date", "fiscal_year", "interim_standalone", "interim_year_to_date"]
ReportType = Literal["annual", "half_year", "quarterly"]
HouseBasis = Literal["balance", "profit", "expense", "flow", "movement"]
# Shared stock/flow/rate vocabulary across captures, results and chapter rows.
Quantity = Literal["stock", "flow", "rate"]
# A report rounding-unit row has no stock/flow/rate quantity and uses `unknown`.
FactQuantity = Quantity | Literal["unknown"]
# `value` keeps the sign as printed, a bracketed figure being negative. `sign` says how
# the issuer's layout combines the printed figure into its total: `additive` adds as
# printed; `subtractive` is printed unbracketed and deducted by the layout.
Sign = Literal["additive", "subtractive"]

# Raised whenever the fields entering a fact identity change, so v1 and v2
# identities cannot be mistaken for each other.
FACT_IDENTITY_VERSION = "2"
_SLOT_FIELDS = (
    "entity_id", "metric_id", "statement", "perimeter", "segment_id", "share_class",
    "period_kind", "period_start", "period_end", "currency",
)
_REPORT_ID = re.compile(r"^(annual|half_year|quarterly)\.([0-9]{4}-[0-9]{2}-[0-9]{2})$")
_SHARES_PREFIX = "shares_outstanding."
_ROUNDING_UNIT = "rounding_unit"


def report_period_end(report_id: str) -> date | None:
    """Parse the report end date from `<report type>.<YYYY-MM-DD>`, or None if malformed."""
    matched = _REPORT_ID.fullmatch(report_id)
    if matched is None:
        return None
    try:
        return date.fromisoformat(matched.group(2))
    except ValueError:
        return None


def _fact_identity(fact: Contract, capture: str, distinguishing: dict[str, object]) -> str:
    payload = {"identity_version": FACT_IDENTITY_VERSION, "capture": capture}
    payload |= {name: getattr(fact, name) for name in _SLOT_FIELDS} | distinguishing
    encoded = dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return f"{capture}-{sha256(encoded.encode('utf-8')).hexdigest()}"


def _validate_period_window(
    period_kind: PeriodKind, period_start: date | None, period_end: date, quantity: FactQuantity,
) -> None:
    if period_kind == "balance_date":
        if period_start is not None:
            raise ValueError("a balance date has no period start")
    elif period_start is None:
        raise ValueError(f"a {period_kind} fact requires its period start")
    elif period_start >= period_end:
        raise ValueError("period start must precede the period end")
    if quantity == "stock" and period_kind != "balance_date":
        raise ValueError("a stock is observed on a balance date")
    if quantity == "flow" and period_kind == "balance_date":
        raise ValueError("a flow is measured over a period")


def _validate_perimeter_and_currency(
    perimeter: Perimeter, segment_id: str | None, unit: str, currency: str | None,
) -> None:
    if (perimeter == "segment") != (segment_id is not None):
        raise ValueError("a segment identity is required exclusively for a segment perimeter")
    if unit == "currency" and currency is None:
        raise ValueError("a currency amount states its currency")


class ProviderFact(Contract):
    """One provider field from a recorded API response, with retrieval time and digest.

    `report_id`, `report_type` and `published_at` are optional report provenance;
    provider date fields are kept verbatim and never populate `published_at`.
    For a market quote (`statement="market"`), `published_at` may not post-date
    `retrieved_at` and `report_type` is omitted.
    """

    capture: Literal["provider_api"] = "provider_api"
    entity_id: Identifier
    metric_id: Identifier
    statement: Statement
    original_label: Description
    value: FinancialDecimal
    unit: Identifier
    currency: Currency | None = None
    scale: ScaleExponent = 0
    sign: Sign
    quantity: Quantity
    period_kind: PeriodKind
    period_start: FinancialDate | None = None
    period_end: FinancialDate
    fiscal_period: Identifier | None = None
    perimeter: Perimeter
    segment_id: Identifier | None = None
    share_class: Identifier | None = None
    retrieved_at: Timestamp
    provider: Identifier
    endpoint: Identifier
    query: Annotated[tuple[tuple[Identifier, Description], ...], Field(max_length=128)]
    response_digest: Sha256
    provider_filing_date: ProviderDate | None = None
    provider_accepted_date: ProviderDate | None = None
    report_id: Identifier | None = None
    report_type: ReportType | None = None
    published_at: Timestamp | None = None

    @model_validator(mode="after")
    def validate_fact(self) -> Self:
        _validate_period_window(self.period_kind, self.period_start, self.period_end, self.quantity)
        _validate_perimeter_and_currency(self.perimeter, self.segment_id, self.unit, self.currency)
        require_unique(tuple(name for name, _ in self.query), "query parameter")
        if self.statement == "market":
            if self.report_type is not None:
                raise ValueError("a market fact carries no report type")
            if self.published_at is not None and self.published_at > self.retrieved_at:
                raise ValueError("a market fact cannot be published after it was retrieved")
        elif self.period_kind == "fiscal_year" and self.report_type not in (None, "annual"):
            raise ValueError("a fiscal-year fact cannot carry an interim report type")
        elif self.period_kind in ("interim_standalone", "interim_year_to_date") and self.report_type == "annual":
            raise ValueError("an interim fact cannot carry an annual report type")
        return self

    @property
    def fact_id(self) -> str:
        """Identify the provider field for one issuer, share class, perimeter, period and report."""
        return _fact_identity(self, self.capture, {
            "provider": self.provider, "endpoint": self.endpoint,
            "original_label": self.original_label, "report_id": self.report_id,
        })

    def placeholder_dates(self) -> tuple[str, ...]:
        """Provider date fields whose calendar date equals `period_end`."""
        end = self.period_end.isoformat()
        fields = (("provider_filing_date", self.provider_filing_date),
                  ("provider_accepted_date", self.provider_accepted_date))
        return tuple(name for name, value in fields if value is not None and value[:10] == end)


class IssuerReportFact(Contract):
    """One parsed figure or rounding unit from an issuer's own report (`issuer_report`).

    Holds validation anchors, report rounding units and anchored share counts
    parsed from plain issuer anchor files (decisions 1, 17, 113 and 114). Carries
    no receipt, content hash or two-person review record; `published_at` is
    optional and taken only from the report itself.
    """

    capture: Literal["issuer_report"] = "issuer_report"
    entity_id: Identifier
    metric_id: Identifier
    report_id: Identifier
    report_type: ReportType
    statement: Statement = "supplementary"
    value: FinancialDecimal
    unit: Identifier
    currency: Currency | None = None
    scale: ScaleExponent
    basis: HouseBasis | None = None
    quantity: FactQuantity
    period_kind: PeriodKind
    period_start: FinancialDate | None = None
    period_end: FinancialDate
    fiscal_period: Identifier
    perimeter: Perimeter = "issuer_consolidated"
    segment_id: Identifier | None = None
    share_class: Identifier | None = None
    report_title: Description | None = None
    page: Annotated[int, Field(ge=1)] | None = None
    published_at: Timestamp | None = None

    @model_validator(mode="after")
    def validate_report_fact(self) -> Self:
        if self.statement == "market":
            raise ValueError("an issuer report fact is never a market quote")
        _validate_period_window(self.period_kind, self.period_start, self.period_end, self.quantity)
        _validate_perimeter_and_currency(self.perimeter, self.segment_id, self.unit, self.currency)
        ended = report_period_end(self.report_id)
        if ended is None or not self.report_id.startswith(f"{self.report_type}."):
            raise ValueError("report_id must match '<report_type>.<YYYY-MM-DD>'")
        name, sep, suffix = self.metric_id.partition("@")
        if sep != "@" or not name or suffix != self.report_id:
            raise ValueError("metric_id must be '<figure name>@<report_id>'")
        if name == _ROUNDING_UNIT:
            self._validate_rounding_unit(ended)
        elif name.startswith(_SHARES_PREFIX):
            self._validate_share_count(name.removeprefix(_SHARES_PREFIX))
        else:
            self._validate_monetary_anchor()
        return self

    def _validate_rounding_unit(self, report_end: date) -> None:
        if self.basis is not None or self.quantity != "unknown" or self.period_kind != "balance_date":
            raise ValueError("a rounding unit has no basis, quantity 'unknown' and balance_date period kind")
        if self.period_end != report_end or self.unit != "currency" or self.value <= 0:
            raise ValueError("a rounding unit is a positive currency amount dated at the report period end")
        if self.share_class is not None or self.report_title is not None or self.page is not None:
            raise ValueError("a rounding unit carries no share class, report title or page")

    def _validate_share_count(self, class_name: str) -> None:
        if not class_name or "." in class_name or self.share_class != class_name:
            raise ValueError("a share count names a single dot-free share class matching its metric_id")
        if self.unit != "shares" or self.currency is not None or self.value < 0:
            raise ValueError("a share count is a non-negative count in unit 'shares' with no currency")
        if self.basis != "balance" or self.quantity != "stock" or self.period_kind != "balance_date":
            raise ValueError("a share count is a balance stock on its balance date")
        if self.report_title is None or self.page is None:
            raise ValueError("a share count states its report title and page")

    def _validate_monetary_anchor(self) -> None:
        if self.basis is None or self.quantity not in ("stock", "flow"):
            raise ValueError("a monetary anchor states its house basis and stock or flow quantity")
        if self.unit != "currency" or self.share_class is not None:
            raise ValueError("a monetary anchor uses unit 'currency' and names no share class")
        if self.report_title is None or self.page is None:
            raise ValueError("a monetary anchor states its report title and page")
        if self.basis == "balance":
            if self.quantity != "stock":
                raise ValueError("a balance anchor must have quantity 'stock'")
        else:
            if self.quantity != "flow":
                raise ValueError("a flow, profit, expense or movement anchor must have quantity 'flow'")
            if self.report_type == "annual" and self.period_kind != "fiscal_year":
                raise ValueError("an annual report flow anchor requires period_kind 'fiscal_year'")
            if self.report_type != "annual" and self.period_kind == "fiscal_year":
                raise ValueError("an interim report flow anchor requires an interim period_kind")

    @property
    def fact_id(self) -> str:
        """Identify the parsed issuer-report figure by issuer, report, line, period and share class."""
        return _fact_identity(self, self.capture, {
            "report_id": self.report_id, "report_type": self.report_type,
        })
