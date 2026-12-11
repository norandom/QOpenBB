"""The frozen evidence bundle (`equity_evidence@2`) and the listings it covers.

The bundle freezes historical inputs for one analysis revision (owner decisions
113 and 114): provider statement and listed-market facts (`provider_facts`) plus
parsed issuer-report anchors, rounding units and share counts (`report_facts`).
Stated absences travel on `EvaluationRequestV2.assumptions` and projected lines
stay outside the bundle so scenario edits reuse one frozen historical bundle
(requirement 6.3). No fact carrying `published_at` may post-date `decision_at`.

Design: `.kiro/specs/equity-analysis-storybook/design-annual-fcf.md`, section 10
(decisions 113 and 114).
"""

from datetime import datetime
from typing import Annotated, Literal, Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, model_validator

from .common import (
    Contract,
    Currency,
    Description,
    FinancialDate,
    Identifier,
    Timestamp,
    require_unique,
)
from .equity_capture import (
    CoreStatement,
    IssuerPerimeter,
    IssuerReportFact,
    ProviderFact,
)
from .inputs import EvaluationCutoff


class StatementReadiness(Contract):
    statement: CoreStatement
    status: Literal["ready", "partial", "missing"]
    reason: Description | None = None

    @model_validator(mode="after")
    def validate_reason(self) -> Self:
        if (self.status == "ready") != (self.reason is None):
            raise ValueError("a reason is required exclusively for a partial or missing statement")
        return self


class ListingProfile(Contract):
    """Scope of one listing at the cutoff (requirement 1.1).

    `fiscal_year_end` is the end of the latest completed fiscal year, a date rather
    than a month because 52/53-week years end on a weekday. Two listings of one issuer
    differ by share class, so every listed share class carries its own closing price.
    """

    listing_id: Identifier
    entity_id: Identifier
    symbol: Identifier
    exchange: Identifier
    share_class: Identifier
    session_timezone: Identifier
    trading_currency: Currency
    reporting_currency: Currency
    perimeter: IssuerPerimeter
    accounting_standard: Literal["ifrs", "us_gaap"]
    fiscal_year_end: FinancialDate
    industry_classification: Description | None = None
    latest_report_id: Identifier | None = None
    readiness: Annotated[tuple[StatementReadiness, ...], Field(max_length=3)]

    @model_validator(mode="after")
    def validate_listing(self) -> Self:
        try:
            ZoneInfo(self.session_timezone)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("unknown session time zone") from exc
        if sorted(item.statement for item in self.readiness) != ["balance_sheet", "cash_flow", "income_statement"]:
            raise ValueError("readiness covers each of the three statements once")
        return self


class EvidenceBundle(Contract):
    """The immutable, owner-scoped historical evidence of one analysis revision (`equity_evidence@2`).

    The decision instant is stamped at freeze or taken from a retained capture's
    recorded decision. No fact carries `published_at` later than `decision_at`.
    A stamped bundle also retrieved every provider fact by `decision_at`; a
    retained capture keeps later retrieval timestamps without using them as
    availability. `evaluated_at` is fixed per bundle so repeated runs share an
    input fingerprint.
    """

    schema_version: Literal["2"] = "2"
    bundle_id: Identifier
    owner_id: Identifier
    acquisition_id: Identifier
    decision_basis: Literal["stamped_at_freeze", "retained_capture"]
    decision_at: Timestamp
    evaluated_at: Timestamp
    frozen_at: Timestamp
    listings: Annotated[tuple[ListingProfile, ...], Field(min_length=1, max_length=64)]
    provider_facts: Annotated[tuple[ProviderFact, ...], Field(max_length=10_000)] = ()
    report_facts: Annotated[tuple[IssuerReportFact, ...], Field(max_length=10_000)] = ()

    @model_validator(mode="after")
    def validate_identity(self) -> Self:
        require_unique(tuple(item.listing_id for item in self.listings), "listing")
        require_unique(tuple((item.entity_id, item.share_class) for item in self.listings), "issuer share class")
        require_unique(tuple(item.fact_id for item in self.provider_facts), "provider fact")
        require_unique(tuple(item.fact_id for item in self.report_facts), "issuer report fact")
        # A provider line bound to a report and the same line unbound would expose two values for one field.
        bound = {item.model_copy(update={"report_id": None}).fact_id for item in self.provider_facts if item.report_id}
        for fact in self.provider_facts:
            if fact.report_id is None and fact.fact_id in bound:
                raise ValueError(f"provider line {fact.fact_id} is both bound to a report and unbound")
        return self

    @model_validator(mode="after")
    def validate_information_time(self) -> Self:
        if self.evaluated_at < self.decision_at:
            raise ValueError("the evaluation time precedes the decision instant")
        if self.frozen_at < self.decision_at:
            raise ValueError("a bundle cannot be frozen before its decision instant")
        for fact in (*self.provider_facts, *self.report_facts):
            if fact.published_at is not None and fact.published_at > self.decision_at:
                raise ValueError(f"fact {fact.fact_id} was published after the decision instant")
        if self.decision_basis == "stamped_at_freeze":
            for fact in self.provider_facts:
                if fact.retrieved_at > self.decision_at:
                    raise ValueError(f"provider fact {fact.fact_id} was retrieved after the decision instant")
        return self

    @model_validator(mode="after")
    def validate_fact_references(self) -> Self:
        issuers = {item.entity_id for item in self.listings}
        classes = {(item.entity_id, item.share_class) for item in self.listings}
        for fact in self.provider_facts:
            if fact.entity_id not in issuers:
                raise ValueError(f"provider fact {fact.fact_id} belongs to an unknown issuer")
            if fact.statement == "market" and (fact.entity_id, fact.share_class) not in classes:
                raise ValueError(f"a market value names the share class of a listing of its issuer: {fact.fact_id}")
        report_stamps: dict[tuple[str, str], datetime | None] = {}
        for fact in self.report_facts:
            if fact.entity_id not in issuers:
                raise ValueError(f"issuer report fact {fact.fact_id} belongs to an unknown issuer")
            key = (fact.entity_id, fact.report_id)
            if key in report_stamps and report_stamps[key] != fact.published_at:
                raise ValueError(f"issuer report {fact.report_id} states conflicting publication dates")
            report_stamps[key] = fact.published_at
        return self

    def published_at(self, fact: ProviderFact | IssuerReportFact) -> datetime | None:
        """Return the fact's optional publication timestamp; None leaves it undated."""
        return fact.published_at

    def listing(self, listing_id: str) -> ListingProfile:
        """Return the listing; an unknown listing raises KeyError."""
        found = next((item for item in self.listings if item.listing_id == listing_id), None)
        if found is None:
            raise KeyError(listing_id)
        return found

    def market_values(self, listing_id: str) -> tuple[ProviderFact, ...]:
        """Market facts of one listing's issuer and share class, in bundle order."""
        listing = self.listing(listing_id)
        return tuple(
            fact for fact in self.provider_facts
            if fact.statement == "market" and (fact.entity_id, fact.share_class) == (listing.entity_id, listing.share_class)
        )

    def issuer_market_values(self, entity_id: str) -> tuple[ProviderFact, ...]:
        """Market facts across all listed share classes of one issuer, in bundle order."""
        if not any(item.entity_id == entity_id for item in self.listings):
            raise KeyError(entity_id)
        return tuple(
            fact for fact in self.provider_facts
            if fact.statement == "market" and fact.entity_id == entity_id
        )

    def cutoff_for(self, listing_id: str) -> EvaluationCutoff:
        """Date the decision instant on the listing's local session date."""
        listing = self.listing(listing_id)
        local_date = self.decision_at.astimezone(ZoneInfo(listing.session_timezone)).date()
        return EvaluationCutoff(
            observation_date=local_date, decision_at=self.decision_at,
            evaluated_at=self.evaluated_at, session_timezone=listing.session_timezone,
        )
