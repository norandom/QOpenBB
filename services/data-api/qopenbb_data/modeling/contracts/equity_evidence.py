"""The frozen evidence bundle of an equity analysis and the listings it covers.

The bundle holds receipts and both captures of each line (see `equity_capture`).
Where a provider line and a filing fact disagree, it keeps both; the difference is
shown, never resolved here. It rejects any record that would let an as-of claim rest
on information published after the decision instant.

Design: `.kiro/specs/equity-analysis-storybook/design.md`, sections "Evidence",
"Cutoff" and "Storage, invalidation and presentation".
"""

from datetime import datetime
from typing import Annotated, Literal, Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, PrivateAttr, model_validator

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
    FilingFact,
    IssuerPerimeter,
    ProviderFact,
    PublicationReceipt,
    Sha256,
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
    differ by share class, which is how each finds its own market value.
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
    latest_filing_id: Identifier | None = None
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
    """The immutable, owner-scoped evidence of one analysis revision.

    The decision instant is stamped at freeze, or taken from a retained capture's
    recorded decision. No receipt in the bundle is later than it, so no row resolved
    from the bundle carries a later `published_at`. A stamped bundle also retrieved
    every provider row by then. A retained capture may have been retrieved after its
    recorded decision, as the retained Apple quote was; its retrieval time is kept but
    must not be used as availability, and the capture must be pinned by the digest of
    the reviewed evidence it was converted into. `evaluated_at` is fixed per bundle so
    repeated runs of one child share an input fingerprint.
    """

    schema_version: Literal["1"] = "1"
    bundle_id: Identifier
    owner_id: Identifier
    acquisition_id: Identifier
    decision_basis: Literal["stamped_at_freeze", "retained_capture"]
    decision_at: Timestamp
    evaluated_at: Timestamp
    frozen_at: Timestamp
    reviewed_evidence_digest: Sha256 | None = None
    listings: Annotated[tuple[ListingProfile, ...], Field(min_length=1, max_length=64)]
    receipts: Annotated[tuple[PublicationReceipt, ...], Field(max_length=4096)] = ()
    filing_facts: Annotated[tuple[FilingFact, ...], Field(max_length=10_000)] = ()
    provider_facts: Annotated[tuple[ProviderFact, ...], Field(max_length=10_000)] = ()
    # Lookup keyed to the receipts tuple it was built from. It is built at validation, so
    # equal bundles carry equal private state; `model_copy(update=...)` copies it without
    # validation, so the tuple identity is rechecked before every answer.
    _receipt_index: tuple[tuple[PublicationReceipt, ...], dict[str, PublicationReceipt]] = PrivateAttr()

    def model_post_init(self, context: object) -> None:
        self._receipt_index = (self.receipts, {item.filing_id: item for item in self.receipts})

    @model_validator(mode="after")
    def validate_identity(self) -> Self:
        require_unique(tuple(item.listing_id for item in self.listings), "listing")
        require_unique(tuple((item.entity_id, item.share_class) for item in self.listings), "issuer share class")
        require_unique(tuple(item.filing_id for item in self.receipts), "receipt filing")
        require_unique(tuple(item.fact_id for item in self.filing_facts), "filing fact")
        require_unique(tuple(item.fact_id for item in self.provider_facts), "provider fact")
        # A provider line joined to a filing and the same line unjoined would show a
        # retrospective reader two values for one provider field.
        joined = {item.model_copy(update={"filing_id": None}).fact_id for item in self.provider_facts if item.filing_id}
        for fact in self.provider_facts:
            if fact.filing_id is None and fact.fact_id in joined:
                raise ValueError(f"provider line {fact.fact_id} is both joined to a filing and unjoined")
        return self

    @model_validator(mode="after")
    def validate_information_time(self) -> Self:
        if self.evaluated_at < self.decision_at:
            raise ValueError("the evaluation time precedes the decision instant")
        if self.frozen_at < self.decision_at:
            raise ValueError("a bundle cannot be frozen before its decision instant")
        for receipt in self.receipts:
            if receipt.accepted_at > self.decision_at:
                raise ValueError(f"filing {receipt.filing_id} was published after the decision instant")
        if self.decision_basis == "stamped_at_freeze":
            for fact in self.provider_facts:
                if fact.retrieved_at > self.decision_at:
                    raise ValueError(f"provider fact {fact.fact_id} was retrieved after the decision instant")
        return self

    @model_validator(mode="after")
    def validate_reviewed_evidence(self) -> Self:
        if self.reviewed_evidence_digest is None:
            if self.decision_basis == "retained_capture":
                raise ValueError("a retained capture requires the reviewed evidence digest it was converted at")
            if self.filing_facts or any(item.review is not None for item in self.receipts):
                raise ValueError("reviewed receipts and filing facts require the reviewed evidence digest")
        reviewed = [(item.filing_id, item.review) for item in self.receipts if item.review is not None]
        reviewed += [(item.fact_id, item.review) for item in self.filing_facts]
        for record_id, review in reviewed:
            if review.reviewed_at > self.frozen_at:
                raise ValueError(f"{record_id} was reviewed after the bundle was frozen")
        return self

    @model_validator(mode="after")
    def validate_service_receipts(self) -> Self:
        # A quote receipt dates only rows from its own response, received at its time, as
        # price and market value from one quote are. Otherwise a retained capture, which
        # admits later retrievals, would let a next-day quote borrow an earlier receipt.
        # An unreviewed receipt is credible only as the service's own record of a quote it
        # fetched for this stamped bundle, so it must also be cited.
        for receipt in self.receipts:
            kind = "unreviewed receipt" if receipt.review is None else "market-data receipt"
            if receipt.review is None and self.decision_basis != "stamped_at_freeze":
                raise ValueError(f"unreviewed receipt {receipt.filing_id} is admitted only in a stamped bundle")
            if receipt.channel != "market_data":
                continue
            responses = {
                (item.retrieved_at, item.response_digest)
                for item in self.provider_facts if item.filing_id == receipt.filing_id
            }
            if responses - {(receipt.accepted_at, receipt.content_digest)} or (
                receipt.review is None and not responses
            ):
                raise ValueError(
                    f"{kind} {receipt.filing_id} must record the one provider response "
                    "its citing facts were retrieved from, at its retrieval time and digest"
                )
        return self

    @model_validator(mode="after")
    def validate_listing_references(self) -> Self:
        receipts = {item.filing_id: item for item in self.receipts}
        for listing in self.listings:
            if listing.latest_filing_id is None:
                continue
            latest = receipts.get(listing.latest_filing_id)
            if latest is None or latest.entity_id != listing.entity_id or latest.channel == "market_data":
                raise ValueError(f"latest filing of {listing.listing_id} must be a filing receipt of its issuer")
        return self

    @model_validator(mode="after")
    def validate_fact_references(self) -> Self:
        issuers = {item.entity_id for item in self.listings}
        classes = {(item.entity_id, item.share_class) for item in self.listings}
        receipts = {item.filing_id: item for item in self.receipts}
        for fact in (*self.filing_facts, *self.provider_facts):
            kind = "filing fact" if isinstance(fact, FilingFact) else "provider fact"
            if fact.entity_id not in issuers:
                raise ValueError(f"{kind} {fact.fact_id} belongs to an unknown issuer")
            if fact.statement == "market" and (fact.entity_id, fact.share_class) not in classes:
                raise ValueError(f"a market value names the share class of a listing of its issuer: {fact.fact_id}")
            if fact.filing_id is None:
                continue
            receipt = receipts.get(fact.filing_id)
            if receipt is None:
                raise ValueError(f"no receipt for {kind} filing {fact.filing_id}")
            if receipt.entity_id != fact.entity_id:
                raise ValueError(f"{kind} {fact.fact_id} does not share the issuer of its receipt")
            if receipt.channel == "market_data" and (kind == "filing fact" or fact.statement != "market"):
                raise ValueError(f"a market-data receipt dates only a provider market value: {fact.fact_id}")
            if kind == "provider fact" and fact.statement == "market" and receipt.channel != "market_data":
                raise ValueError(f"a provider market value is dated only by a market-data receipt: {fact.fact_id}")
        return self

    def receipt_for(self, fact: FilingFact | ProviderFact) -> PublicationReceipt | None:
        if fact.filing_id is None:
            return None
        if self._receipt_index[0] is not self.receipts:
            self._receipt_index = (self.receipts, {item.filing_id: item for item in self.receipts})
        return self._receipt_index[1].get(fact.filing_id)

    def published_at(self, fact: FilingFact | ProviderFact) -> datetime | None:
        """Return the receipt's acceptance time; None makes the fact ineligible for point-in-time use."""
        receipt = self.receipt_for(fact)
        return None if receipt is None else receipt.accepted_at

    def listing(self, listing_id: str) -> ListingProfile:
        """Return the listing; an unknown listing raises KeyError."""
        found = next((item for item in self.listings if item.listing_id == listing_id), None)
        if found is None:
            raise KeyError(listing_id)
        return found

    def market_values(self, listing_id: str) -> tuple[FilingFact | ProviderFact, ...]:
        """Market facts of the listing's issuer and share class, both captures, in bundle order."""
        listing = self.listing(listing_id)
        return tuple(
            fact for fact in (*self.filing_facts, *self.provider_facts)
            if fact.statement == "market" and (fact.entity_id, fact.share_class) == (listing.entity_id, listing.share_class)
        )

    def cutoff_for(self, listing_id: str) -> EvaluationCutoff:
        """Date the decision instant on the listing's local session date."""
        listing = self.listing(listing_id)
        local_date = self.decision_at.astimezone(ZoneInfo(listing.session_timezone)).date()
        return EvaluationCutoff(
            observation_date=local_date, decision_at=self.decision_at,
            evaluated_at=self.evaluated_at, session_timezone=listing.session_timezone,
        )
