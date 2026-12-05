"""Analyst-owned peer entries and the finding that links the peer review to the statements.

A peer entry records why the analyst nominated a listing and what qualifies the
comparison. It holds no eligibility: the benchmark method decides eligibility per
issuer and factor, and the analyst's inclusion and rationale stay unchanged by that
decision (requirement 5.6). A finding is analyst text tied to service rows: the
separating factor's benchmark and spread, one statement-level driver, and a
counter-explanation or open question. It has no field for a composite score, a
recommendation or a causal claim, which need their own supported method (requirement 5.5).

Design: `.kiro/specs/equity-analysis-storybook/design.md`, sections "Financial
definitions" and "Financial workflow".
"""

from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from .common import Contract, Description, FinancialDate, Identifier, Timestamp, require_unique
from .equity_rows import STATEMENT_CHAPTERS, PeerFactor, RowReference

# The listing's reporting basis, spelled as on the bundle's listing profile. It decides
# the lease treatment: IFRS 16 reports lease principal as financing, US GAAP keeps
# operating lease cost in operating cash flow.
AccountingBasis = Literal["ifrs", "us_gaap"]
# The differences requirement 5.1 says qualify a comparison, plus the accounting basis
# that carries the lease qualifier on yield and margin.
ComparabilityDimension = Literal[
    "business_mix", "size", "currency", "fiscal_calendar", "capital_structure", "accounting_basis",
]


class ComparabilityQualifier(Contract):
    dimension: ComparabilityDimension
    note: Description


class PeerEntry(Contract):
    """One nominated peer listing, in the analyst's order.

    `entity_id` is the economic issuer: two share classes of one issuer are two
    entries, and the benchmark median keeps only one of them. `fiscal_period` and
    `period_end` name the financial period compared, and `as_of` the date the
    analyst's comparability assessment refers to.
    """

    listing_id: Identifier
    entity_id: Identifier
    share_class: Identifier
    rationale: Description
    operating_comparability: Description
    fiscal_period: Identifier
    period_end: FinancialDate
    accounting_basis: AccountingBasis
    as_of: FinancialDate
    qualifiers: Annotated[tuple[ComparabilityQualifier, ...], Field(max_length=6)] = ()
    author: Identifier

    @model_validator(mode="after")
    def validate_qualifiers(self) -> Self:
        require_unique(tuple(item.dimension for item in self.qualifiers), "comparability dimension")
        return self


class AnalystNote(Contract):
    """Analyst text. Its origin is fixed, so it is never presented as a service result."""

    kind: Literal["counter_explanation", "open_question"]
    text: Description
    author: Identifier
    origin: Literal["analyst"] = "analyst"


class Finding(Contract):
    """The dated conclusion of a revision: which factor separates the issuer, by how much, and why.

    The benchmark and spread rows are service results of the separating factor; the
    spread row quantifies the difference with its units. The driver is a statement
    line or schedule row, observed or computed, never an analyst entry. The revision
    checks that every link belongs to its subject listing.

    `authored_revision_id` and `authored_at` say where and when the analyst wrote
    the text. A finding carried into a later revision keeps them, so a reader sees
    that the text predates the current numbers without walking the ancestors
    (requirement 6.6).
    """

    factor: PeerFactor
    benchmark: RowReference
    spread: RowReference
    driver: RowReference
    counterpoint: AnalystNote
    summary: Description
    author: Identifier
    authored_revision_id: Identifier
    authored_at: Timestamp
    origin: Literal["analyst"] = "analyst"

    @model_validator(mode="after")
    def validate_links(self) -> Self:
        for name, link in (("benchmark", self.benchmark), ("spread", self.spread)):
            key = link.key
            if (key.chapter, key.factor, key.origin) != ("peer_review", self.factor, "service_result"):
                raise ValueError(f"the {name} link must be a {name} row of the separating factor")
        if self.benchmark.row_id == self.spread.row_id:
            raise ValueError("the benchmark and spread links must be distinct rows")
        driver = self.driver.key
        if driver.chapter not in STATEMENT_CHAPTERS or driver.origin == "analyst":
            raise ValueError("the driver link must be a statement-level driver row")
        return self

    def links(self) -> tuple[RowReference, ...]:
        return (self.benchmark, self.spread, self.driver)
