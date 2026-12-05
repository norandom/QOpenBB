"""Captured evidence for an equity analysis: reviews, publication receipts and captured facts.

An analysis reads statement lines from two captures: provider responses
(`provider_api`) and lines hand-captured from a filing and independently reviewed
(`reviewed_filing`). Neither capture dates itself. Only a `PublicationReceipt` says
when a filing or quote became available, so a fact without one is ineligible for any
point-in-time measure. Mapping a fact to a house definition, including its house
sign, belongs to the issuer mappings. The bundle that freezes these records is
`equity_evidence.EvidenceBundle`.

Design: `.kiro/specs/equity-analysis-storybook/design.md`, section "Evidence".
"""

import re
from hashlib import sha256
from json import dumps
from typing import Annotated, Literal, Self

from pydantic import Field, StrictBool, StringConstraints, model_validator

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
# Kept verbatim: FMP sends `acceptedDate` as local text without an offset, so it is
# not a timestamp and never becomes `published_at`.
ProviderDate = Annotated[
    str, StringConstraints(strict=True, pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}( [0-9]{2}:[0-9]{2}:[0-9]{2})?$")
]

# The perimeter is the reporting entity whose figure this is. `issuer_consolidated` is
# the scope `issuer_fcf_yield@1` requires, so SAP's FY2025 continuing-operations
# operating cash flow is captured as `issuer_consolidated`, as the retained case does
# (requirement 4.4). `continuing_operations` is for a figure the filing presents beside
# a different consolidated total, such as years around SAP's Qualtrics disposal.
IssuerPerimeter = Literal["issuer_consolidated", "continuing_operations"]
Perimeter = IssuerPerimeter | Literal["discontinued_operations", "segment"]
CoreStatement = Literal["balance_sheet", "income_statement", "cash_flow"]
Statement = CoreStatement | Literal[
    "comprehensive_income", "equity_changes", "note", "supplementary", "market"
]
# A balance date is a stock, or a market value, on `period_end`. The interim kinds
# keep a standalone quarter apart from a cumulative year-to-date amount.
PeriodKind = Literal["balance_date", "fiscal_year", "interim_standalone", "interim_year_to_date"]
# The installed `FinancialContext.quantity` values without `unknown`: a captured line's
# nature is known. Only a flow is additive over time, so only a flow may enter the
# interim subtraction; realized prices and average daily production are rates.
Quantity = Literal["stock", "flow", "rate"]
# `value` keeps the sign as printed, a bracketed figure being negative. `sign` says how
# the issuer's layout combines the printed figure into its total: `additive` adds as
# printed; `subtractive` is printed unbracketed and deducted by the layout, as cost of
# sales above gross profit often is.
Sign = Literal["additive", "subtractive"]

# Raised whenever the fields entering a fact identity change, so old and new
# identities cannot be mistaken for each other.
FACT_IDENTITY_VERSION = "1"
_SLOT_FIELDS = (
    "entity_id", "metric_id", "statement", "perimeter", "segment_id", "share_class",
    "period_kind", "period_start", "period_end", "currency",
)


def _person(name: str) -> str:
    return re.sub(r"[\s._-]+", "", name.casefold())


class CaptureReview(Contract):
    """Who captured a record and who independently checked it against its source.

    `review_record` is the path of the review record inside the reviewed evidence set,
    following the retained SAP case in `verification/financial-real-inputs/`.
    """

    capturer: Identifier
    captured_at: Timestamp
    reviewer: Identifier
    reviewed_at: Timestamp
    review_record: Description

    @model_validator(mode="after")
    def validate_independence(self) -> Self:
        # Case, spaces, dots, hyphens and underscores are ignored, so a retyped name such
        # as `Analyst_A` or `analyst.a` cannot pass as a second person beside `analyst-a`.
        if _person(self.capturer) == _person(self.reviewer):
            raise ValueError("a captured record needs an independent reviewer other than its capturer")
        if self.reviewed_at < self.captured_at:
            raise ValueError("a review cannot precede the capture it checks")
        return self


class PublicationReceipt(Contract):
    """When one filing, or one market-data response, became available; the only source of `published_at`.

    `regulator` is an acceptance record such as EDGAR's, `issuer` the issuer's own
    dated publication. `market_data` is the time a quote response was received, which
    bounds the availability of a market value. The digest is SHA-256 of the document
    or response the receipt describes.

    A hand-captured receipt carries its review. The only unreviewed receipt is the
    service's own receipt for a quote it fetched while acquiring a stamped bundle; the
    bundle admits it only when every fact citing it was recorded from that response.
    """

    entity_id: Identifier
    filing_id: Identifier
    form: Identifier
    channel: Literal["regulator", "issuer", "market_data"]
    locator: Description
    accepted_at: Timestamp
    content_digest: Sha256
    review: CaptureReview | None

    @model_validator(mode="after")
    def validate_review(self) -> Self:
        if self.review is None and self.channel != "market_data":
            raise ValueError("only a market-data receipt may be unreviewed: filing receipts are hand-captured")
        return self


class _CapturedFact(Contract):
    """Fields shared by both captures: one line, for one issuer, share class, period and perimeter."""

    capture: Literal["provider_api", "reviewed_filing"]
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

    @model_validator(mode="after")
    def validate_period(self) -> Self:
        if self.period_kind == "balance_date":
            if self.period_start is not None:
                raise ValueError("a balance date has no period start")
        elif self.period_start is None:
            raise ValueError(f"a {self.period_kind} fact requires its period start")
        elif self.period_start >= self.period_end:
            raise ValueError("period start must precede the period end")
        if self.quantity == "stock" and self.period_kind != "balance_date":
            raise ValueError("a stock is observed on a balance date")
        if self.quantity == "flow" and self.period_kind == "balance_date":
            raise ValueError("a flow is measured over a period")
        return self

    @model_validator(mode="after")
    def validate_measure(self) -> Self:
        if (self.perimeter == "segment") != (self.segment_id is not None):
            raise ValueError("a segment identity is required exclusively for a segment perimeter")
        # Units are free-form identifiers; the installed methods accept a currency amount
        # only as unit "currency", so that is the one spelling that demands a currency.
        # A currency on another unit, such as a realized price per barrel, stays allowed.
        if self.unit == "currency" and self.currency is None:
            raise ValueError("a currency amount states its currency")
        return self

    def _identity(self, distinguishing: dict[str, object]) -> str:
        # Dates serialize through `str`, which is their ISO form.
        payload = {"identity_version": FACT_IDENTITY_VERSION, "capture": self.capture}
        payload |= {name: getattr(self, name) for name in _SLOT_FIELDS} | distinguishing
        encoded = dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
        return f"{self.capture}-{sha256(encoded.encode('utf-8')).hexdigest()}"


class FilingFact(_CapturedFact):
    """One line captured from a filing: the label and value as printed, located to its page or table.

    The scale has no default: a hand capture states the "in millions" it read.
    """

    capture: Literal["reviewed_filing"] = "reviewed_filing"
    scale: ScaleExponent
    filing_id: Identifier
    section_reference: Identifier | None = None
    locator: Description
    restated: StrictBool = False
    review: CaptureReview

    @model_validator(mode="after")
    def validate_section(self) -> Self:
        if self.statement in ("note", "supplementary") and self.section_reference is None:
            raise ValueError("a note or supplementary fact names its section")
        return self

    @property
    def fact_id(self) -> str:
        """Identify the printed slot: issuer, share class, filing, statement or note, line, perimeter and period.

        The filing enters, so a restated figure is a separate vintage. The statement and
        section enter, so a line on the face and in a note are kept apart; the share
        class keeps class A and class B counts of one note apart. Value, label, locator,
        unit, scale, sign, quantity, fiscal period label, restatement flag, retrieval and
        review do not, so re-capturing the same line keeps its identity and a
        contradictory second capture collides in a bundle. The identity is derived
        rather than stored, so it cannot disagree with its content.
        """
        return self._identity({"filing_id": self.filing_id, "section_reference": self.section_reference})


class ProviderFact(_CapturedFact):
    """One provider field from one recorded response, with the provider's own date fields kept verbatim.

    `filing_id` is set when the freeze joins the row to a receipt by issuer, line and
    period, or for a market value to its quote receipt; it then dates the row. The
    provider dates never do.
    """

    capture: Literal["provider_api"] = "provider_api"
    provider: Identifier
    endpoint: Identifier
    query: Annotated[tuple[tuple[Identifier, Description], ...], Field(max_length=128)]
    response_digest: Sha256
    provider_filing_date: ProviderDate | None = None
    provider_accepted_date: ProviderDate | None = None
    filing_id: Identifier | None = None

    @model_validator(mode="after")
    def validate_query(self) -> Self:
        require_unique(tuple(name for name, _ in self.query), "query parameter")
        return self

    @property
    def fact_id(self) -> str:
        """Identify the provider field for one issuer, share class, perimeter, period and joined filing.

        One acquisition makes one call per issuer and dataset, and a new provider vintage
        is a new bundle, so the value never separates vintages inside a bundle: a second
        value for the same field, period and filing is a duplicate. Value, scale, unit,
        sign, quantity, response digest, retrieval time, query and provider dates do not
        enter, so recording the same field again keeps its identity. The joined filing
        enters, as it does for a filing fact.
        """
        return self._identity({
            "provider": self.provider, "endpoint": self.endpoint,
            "original_label": self.original_label, "filing_id": self.filing_id,
        })

    def placeholder_dates(self) -> tuple[str, ...]:
        """Name the provider date fields equal to the period end, which FMP fills when it has no filing date."""
        end = self.period_end.isoformat()
        fields = ("provider_filing_date", "provider_accepted_date")
        return tuple(name for name in fields if (getattr(self, name) or "")[:10] == end)
