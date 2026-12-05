"""Evidence contracts: publication receipts, reviewed filing facts, provider facts and the frozen bundle.

Figures follow the retained SAP.DE case (verification/financial-real-inputs/README.md):
FY2025 purchases of intangibles and PP&E EUR (739) million, published by the Form
20-F accepted on EDGAR at 2026-02-26 07:01:22 Eastern, and the Xetra quote received
at 09:28:47.186599 UTC on 2026-11-26. Printed labels, reviewer names, review-record
paths, the second share class and the stamped 2026-12-07 acquisition are synthetic.
"""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError
from qopenbb_data.modeling.contracts import EvaluationCutoff, equity_capture
from qopenbb_data.modeling.contracts.equity_capture import (
    CaptureReview,
    FilingFact,
    ProviderFact,
    PublicationReceipt,
)
from qopenbb_data.modeling.contracts.equity_evidence import (
    EvidenceBundle,
    ListingProfile,
)

SAP_20F = "sec.0001104659-26-020058"
SAP_QUOTE = "fmp.SAP.DE.quote.1795684423"
DIGEST = "c800e9ee971b1c22628e77096e60c5005f6843bfa1745b98bc30c46fc5650400"
QUOTE_DIGEST = "5557d22a1f050bd45bb260608715111e6760abd16b3def4b87a495eb279d70ab"
DECISION = datetime(2026, 11, 26, 9, 28, 49, 223710, tzinfo=UTC)
STAMPED = datetime(2026, 12, 7, 15, 0, tzinfo=UTC)
LIVE_QUOTE = "fmp.SAP.DE.quote.live"
LIVE_DIGEST = "d" * 64

# Fact identity version 1, derived independently from the stated payload definition.
GOLDEN_FILING_ID = "reviewed_filing-90ebeaaef584ebf82d42b2e8efe7c5590a6826d030d15918a66ba8282dcd2b73"
GOLDEN_PROVIDER_ID = "provider_api-bd3547a12609e78446bad1017da7ae310a5a71756916ed4eb764cb3ff2bbda30"


def review(**changes):
    fields = {
        "capturer": "analyst-a",
        "captured_at": "2026-12-01T10:00:00+00:00",
        "reviewer": "analyst-b",
        "reviewed_at": "2026-12-02T10:00:00+00:00",
        "review_record": "verification/issuer-evidence/sap-de/reviews/fy2025-20f.md",
    }
    return fields | changes


def receipt(**changes):
    fields = {
        "entity_id": "SAP",
        "filing_id": SAP_20F,
        "form": "20-F",
        "channel": "regulator",
        "locator": "https://www.sec.gov/Archives/edgar/data/1000184/000110465926020058/0001104659-26-020058-index.html",
        "accepted_at": "2026-02-26T07:01:22-05:00",
        "content_digest": DIGEST,
        "review": review(),
    }
    return PublicationReceipt(**(fields | changes))


def quote_receipt(**changes):
    fields = {
        "filing_id": SAP_QUOTE, "form": "quote", "channel": "market_data",
        "locator": "https://financialmodelingprep.com/stable/quote?symbol=SAP.DE",
        "accepted_at": "2026-11-26T09:28:47.186599+00:00", "content_digest": QUOTE_DIGEST,
        "review": review(review_record="verification/issuer-evidence/sap-de/reviews/quote.md"),
    }
    return receipt(**(fields | changes))


def filing_fact(**changes):
    fields = {
        "entity_id": "SAP",
        "metric_id": "capital_expenditures",
        "statement": "cash_flow",
        "original_label": "Purchases of intangible assets and property, plant, and equipment",
        "value": "-739",
        "unit": "currency",
        "currency": "EUR",
        "scale": 6,
        "sign": "additive",
        "quantity": "flow",
        "period_kind": "fiscal_year",
        "period_start": "2025-01-01",
        "period_end": "2025-12-31",
        "fiscal_period": "FY2025",
        "perimeter": "issuer_consolidated",
        "retrieved_at": "2026-12-01T09:00:00+00:00",
        "filing_id": SAP_20F,
        "locator": "SAP Form 20-F 2025, consolidated statements of cash flows, page F-7",
        "review": review(),
    }
    return FilingFact(**(fields | changes))


def provider_fact(**changes):
    fields = {
        "entity_id": "SAP",
        "metric_id": "capital_expenditures",
        "statement": "cash_flow",
        "original_label": "capitalExpenditure",
        "value": "-739000000",
        "unit": "currency",
        "currency": "EUR",
        "scale": 0,
        "sign": "additive",
        "quantity": "flow",
        "period_kind": "fiscal_year",
        "period_start": "2025-01-01",
        "period_end": "2025-12-31",
        "fiscal_period": "FY2025",
        "perimeter": "issuer_consolidated",
        "retrieved_at": "2026-11-26T09:28:49.223710+00:00",
        "provider": "fmp",
        "endpoint": "cash-flow-statement",
        "query": [["symbol", "SAP.DE"], ["period", "annual"], ["limit", "2"]],
        "response_digest": DIGEST,
        "provider_filing_date": "2025-12-31",
        "provider_accepted_date": "2025-12-31 00:00:00",
        "filing_id": SAP_20F,
    }
    return ProviderFact(**(fields | changes))


def market_value_fact(**changes):
    fields = {
        "metric_id": "equity_market_value", "statement": "market", "original_label": "marketCap",
        "value": "222345903252", "quantity": "stock", "period_kind": "balance_date",
        "period_start": None, "period_end": "2026-11-26", "fiscal_period": None,
        "share_class": "ordinary", "endpoint": "quote", "query": [["symbol", "SAP.DE"]],
        "response_digest": QUOTE_DIGEST, "retrieved_at": "2026-11-26T09:28:47.186599+00:00",
        "provider_filing_date": None, "provider_accepted_date": None, "filing_id": SAP_QUOTE,
    }
    return provider_fact(**(fields | changes))


def readiness(**statuses):
    states = {"balance_sheet": "ready", "income_statement": "ready", "cash_flow": "ready"} | statuses
    return [
        {"statement": name, "status": status, "reason": None if status == "ready" else "FY2021 not captured"}
        for name, status in states.items()
    ]


def listing(**changes):
    fields = {
        "listing_id": "SAP.DE",
        "entity_id": "SAP",
        "symbol": "SAP.DE",
        "exchange": "XETRA",
        "share_class": "ordinary",
        "session_timezone": "Europe/Berlin",
        "trading_currency": "EUR",
        "reporting_currency": "EUR",
        "perimeter": "issuer_consolidated",
        "accounting_standard": "ifrs",
        "fiscal_year_end": "2025-12-31",
        "industry_classification": "Technology / Software - Application",
        "latest_filing_id": SAP_20F,
        "readiness": readiness(),
    }
    return ListingProfile(**(fields | changes))


def bundle(**changes):
    fields = {
        "bundle_id": "bundle-sap-2026-11-26",
        "owner_id": "owner-1",
        "acquisition_id": "acq-sap-2026-11-26",
        "decision_basis": "retained_capture",
        "decision_at": DECISION,
        "evaluated_at": DECISION,
        "frozen_at": "2026-12-05T12:00:00+00:00",
        "reviewed_evidence_digest": DIGEST,
        "listings": [listing()],
        "receipts": [receipt(), quote_receipt()],
        "filing_facts": [filing_fact()],
        "provider_facts": [provider_fact(), market_value_fact()],
    }
    return EvidenceBundle(**(fields | changes))


def live_quote_receipt(**changes):
    fields = {
        "filing_id": LIVE_QUOTE, "accepted_at": "2026-12-07T14:59:00+00:00",
        "content_digest": LIVE_DIGEST, "review": None,
    }
    return quote_receipt(**(fields | changes))


def live_market_value(**changes):
    fields = {
        "period_end": "2026-12-07", "retrieved_at": "2026-12-07T14:59:00+00:00",
        "response_digest": LIVE_DIGEST, "filing_id": LIVE_QUOTE,
    }
    return market_value_fact(**(fields | changes))


def live_quote_price(**changes):
    """The share price recorded from the same quote response as the live market value."""
    fields = {"metric_id": "share_price", "original_label": "price", "value": "192.64", "unit": "currency"}
    return live_market_value(**(fields | changes))


def stamped_bundle(**changes):
    """The service's own acquisition: a live quote receipted by the service, frozen at once."""
    fields = {
        "decision_basis": "stamped_at_freeze", "decision_at": STAMPED, "evaluated_at": STAMPED,
        "frozen_at": STAMPED,
        "receipts": [receipt(), live_quote_receipt()],
        "provider_facts": [provider_fact(retrieved_at="2026-12-07T14:58:00+00:00"), live_market_value()],
    }
    return bundle(**(fields | changes))


# Round trips and the "Done" rejections.


def test_bundle_round_trips_through_json_and_python_with_typed_values():
    for frozen in (bundle(), stamped_bundle()):
        assert EvidenceBundle.model_validate_json(frozen.model_dump_json()) == frozen
        assert EvidenceBundle.model_validate(frozen.model_dump()) == frozen
    frozen = bundle()
    assert frozen.schema_version == "1"
    fact = frozen.filing_facts[0]
    assert fact.value == Decimal(-739) and fact.scale == 6 and fact.capture == "reviewed_filing"
    assert frozen.provider_facts[0].capture == "provider_api"
    assert frozen.receipts[0].accepted_at == datetime(2026, 2, 26, 12, 1, 22, tzinfo=UTC)
    assert frozen.model_dump(mode="json")["filing_facts"][0]["value"] == "-739"
    with pytest.raises(ValidationError):
        frozen.filing_facts[0].value = Decimal(0)


def test_each_contract_round_trips_on_its_own():
    items = (receipt(), quote_receipt(), live_quote_receipt(), filing_fact(), provider_fact(),
             market_value_fact(), listing())
    for item in items:
        assert type(item).model_validate_json(item.model_dump_json()) == item


@pytest.mark.parametrize("accepted_at", ["missing", None, "2026-02-26T07:01:22"])
def test_receipt_without_a_utc_acceptance_time_is_rejected(accepted_at):
    fields = receipt().model_dump()
    if accepted_at == "missing":
        del fields["accepted_at"]
    else:
        fields["accepted_at"] = accepted_at
    with pytest.raises(ValidationError, match="accepted_at"):
        PublicationReceipt.model_validate(fields)


@pytest.mark.parametrize("reviewer", ["analyst-a", "ANALYST-A", "analyst-a ", "analyst_a", "Analyst A"])
def test_filing_fact_reviewed_by_its_own_capturer_is_rejected(reviewer):
    with pytest.raises(ValidationError, match="independent reviewer"):
        filing_fact(review=review(reviewer=reviewer))


def test_receipt_reviewed_by_its_own_capturer_is_rejected():
    with pytest.raises(ValidationError, match="independent reviewer"):
        receipt(review=review(reviewer="Analyst_A"))


def test_review_cannot_precede_capture():
    with pytest.raises(ValidationError, match="review cannot precede"):
        filing_fact(review=review(reviewed_at="2026-11-30T10:00:00+00:00"))


@pytest.mark.parametrize("digest", ["ABC", "0" * 63, "G" * 64])
def test_receipt_requires_a_sha256_content_digest(digest):
    with pytest.raises(ValidationError):
        receipt(content_digest=digest)


# Service quote receipts.


def test_stamped_bundle_dates_a_live_quote_by_the_service_receipt():
    frozen = stamped_bundle()
    quote = frozen.provider_facts[1]
    assert frozen.published_at(quote) == quote.retrieved_at == datetime(2026, 12, 7, 14, 59, tzinfo=UTC)
    assert frozen.receipt_for(quote).review is None


def test_only_a_market_data_receipt_may_be_unreviewed():
    with pytest.raises(ValidationError, match="only a market-data receipt"):
        receipt(review=None)
    with pytest.raises(ValidationError, match="only a market-data receipt"):
        receipt(channel="issuer", review=None)


def capex_before_stamp():
    return provider_fact(retrieved_at="2026-12-07T14:58:00+00:00")


@pytest.mark.parametrize(
    "changes",
    [
        lambda: {"provider_facts": [capex_before_stamp(),
                                    live_market_value(retrieved_at="2026-12-07T14:58:59+00:00")]},
        lambda: {"provider_facts": [capex_before_stamp(), live_market_value(response_digest="e" * 64)]},
        lambda: {"provider_facts": [capex_before_stamp()]},
        lambda: {"provider_facts": [capex_before_stamp(), live_market_value(),
                                    live_quote_price(response_digest="e" * 64)]},
        lambda: {"decision_basis": "retained_capture"},
    ],
    ids=["retrieval-time-differs", "digest-differs", "uncited", "second-response-differs", "retained-capture"],
)
def test_unreviewed_receipt_is_only_the_services_own_acquisition_receipt(changes):
    # Each case is built inside the test, so a construction failure reports against its case.
    with pytest.raises(ValidationError, match="unreviewed receipt"):
        stamped_bundle(**changes())


# Stable fact identity.


def test_fact_identity_is_pinned_to_version_one():
    assert equity_capture.FACT_IDENTITY_VERSION == "1"
    assert filing_fact().fact_id == GOLDEN_FILING_ID
    assert provider_fact().fact_id == GOLDEN_PROVIDER_ID


def test_identity_version_enters_the_identity(monkeypatch):
    monkeypatch.setattr(equity_capture, "FACT_IDENTITY_VERSION", "2")
    assert filing_fact().fact_id != GOLDEN_FILING_ID
    assert provider_fact().fact_id != GOLDEN_PROVIDER_ID


SLOT_CHANGES = [
    ({}, {"entity_id": "XOM"}),
    ({}, {"metric_id": "purchases_of_ppe"}),
    ({}, {"statement": "income_statement"}),
    ({}, {"perimeter": "continuing_operations"}),
    ({"perimeter": "segment", "segment_id": "upstream"}, {"segment_id": "downstream"}),
    ({}, {"period_kind": "interim_year_to_date"}),
    ({}, {"period_start": "2025-01-02"}),
    ({}, {"period_end": "2025-12-30"}),
    ({}, {"currency": "USD"}),
    ({}, {"share_class": "class_a"}),
    ({}, {"filing_id": "sec.0001104659-27-000001"}),
]


@pytest.mark.parametrize("base, change", [
    *SLOT_CHANGES,
    ({"statement": "note", "section_reference": "Note 12"}, {"section_reference": "Note 13"}),
])
def test_each_identifying_field_changes_a_filing_fact_identity(base, change):
    assert filing_fact(**(base | change)).fact_id != filing_fact(**base).fact_id


@pytest.mark.parametrize("change", [
    {"original_label": "Purchases of intangible assets and property, plant and equipment"},
    {"locator": "SAP 20-F 2025 p. F-7"},
    {"unit": "money"},
    {"scale": 3, "value": "-739000"},
    {"sign": "subtractive", "value": "739"},
    {"review": review(capturer="analyst-c", reviewer="analyst-d")},
    {"retrieved_at": "2026-12-04T09:00:00+00:00"},
    {"value": "-740"},
    {"fiscal_period": "2025"},
    {"quantity": "rate"},
    {"restated": True},
])
def test_recapturing_a_filing_fact_keeps_its_identity(change):
    assert filing_fact(**change).fact_id == GOLDEN_FILING_ID


@pytest.mark.parametrize("base, change", [
    *SLOT_CHANGES,
    ({}, {"filing_id": None}),
    ({}, {"provider": "eodhd"}),
    ({}, {"endpoint": "cash-flow-statement-as-reported"}),
    ({}, {"original_label": "investmentsInPropertyPlantAndEquipment"}),
])
def test_each_identifying_field_changes_a_provider_fact_identity(base, change):
    # The XOM, other-filing and other-class variants are facts on their own; the bundle
    # rules for receipts and listings are exercised separately.
    assert provider_fact(**(base | change)).fact_id != provider_fact(**base).fact_id


@pytest.mark.parametrize("change", [
    {"value": "-741000000"},
    {"scale": 6, "value": "-739"},
    {"unit": "money"},
    {"sign": "subtractive"},
    {"retrieved_at": "2026-12-03T08:00:00+00:00"},
    {"response_digest": "a" * 64},
    {"query": [["symbol", "SAP.DE"], ["period", "annual"], ["limit", "5"]]},
    {"provider_filing_date": None, "provider_accepted_date": None},
    {"fiscal_period": "2025"},
    {"quantity": "rate"},
])
def test_rerecording_a_provider_fact_keeps_its_identity(change):
    assert provider_fact(**change).fact_id == GOLDEN_PROVIDER_ID


def test_two_provider_values_for_one_field_period_and_filing_are_a_duplicate():
    with pytest.raises(ValidationError, match="duplicate provider fact"):
        bundle(provider_facts=[provider_fact(), provider_fact(value="-741000000"), market_value_fact()])


def test_restated_filing_fact_is_a_separate_vintage_in_one_bundle():
    restatement = receipt(filing_id="sec.0001104659-26-099999", accepted_at="2026-10-01T08:00:00-04:00")
    frozen = bundle(
        receipts=[receipt(), quote_receipt(), restatement],
        filing_facts=[filing_fact(), filing_fact(filing_id=restatement.filing_id, value="-741", restated=True)],
    )
    assert [frozen.published_at(fact).month for fact in frozen.filing_facts] == [2, 10]


def test_conflicting_captures_of_one_filing_line_are_rejected():
    with pytest.raises(ValidationError, match="duplicate filing fact"):
        bundle(filing_facts=[filing_fact(), filing_fact(value="-740")])


# Publication, provider dates and disagreement.


def test_provider_dates_equal_to_period_end_are_flagged_as_placeholders():
    assert provider_fact().placeholder_dates() == ("provider_filing_date", "provider_accepted_date")
    genuine = provider_fact(provider_filing_date="2026-02-26", provider_accepted_date="2026-02-26 07:01:22")
    assert genuine.placeholder_dates() == ()
    assert market_value_fact().placeholder_dates() == ()


def test_publication_time_comes_only_from_a_receipt():
    unjoined = provider_fact(metric_id="operating_cash_flow", original_label="operatingCashFlow",
                             value="9156000000", filing_id=None)
    frozen = bundle(provider_facts=[provider_fact(), unjoined, market_value_fact()])
    assert frozen.published_at(frozen.provider_facts[0]) == datetime(2026, 2, 26, 12, 1, 22, tzinfo=UTC)
    assert frozen.published_at(unjoined) is None
    assert frozen.receipt_for(unjoined) is None


def test_disagreeing_provider_line_and_filing_fact_are_both_kept():
    frozen = bundle(filing_facts=[filing_fact(value="-740")])
    assert frozen.filing_facts[0].value * 10**6 != frozen.provider_facts[0].value


# Information time.


def test_no_receipt_is_dated_after_the_decision_instant():
    late = receipt(filing_id="sec.late", accepted_at="2026-11-26T09:28:49.223711+00:00")
    with pytest.raises(ValidationError, match="published after the decision instant"):
        bundle(receipts=[receipt(), quote_receipt(), late])


def test_stamped_bundle_retrieves_nothing_after_its_decision_instant():
    late = provider_fact(retrieved_at="2026-12-07T15:00:01+00:00")
    with pytest.raises(ValidationError, match="retrieved after the decision instant"):
        stamped_bundle(provider_facts=[late, live_market_value()])
    # A retained capture keeps its recorded decision time; a later retrieval is only recorded.
    late = provider_fact(retrieved_at="2026-11-26T09:30:00+00:00")
    assert bundle(provider_facts=[late, market_value_fact()]).provider_facts[0] == late


def test_filing_fact_without_a_receipt_of_its_issuer_is_rejected():
    with pytest.raises(ValidationError, match="no receipt for filing fact filing"):
        bundle(filing_facts=[filing_fact(filing_id="sap.annual-report-2025")])
    with pytest.raises(ValidationError, match="issuer of its receipt"):
        bundle(listings=[listing(), listing(listing_id="XOM", entity_id="XOM", symbol="XOM",
                                            latest_filing_id=None)],
               filing_facts=[filing_fact(entity_id="XOM")])


def test_review_dated_after_the_freeze_is_rejected():
    late = review(reviewed_at="2026-12-06T10:00:00+00:00")
    with pytest.raises(ValidationError, match="reviewed after the bundle was frozen"):
        bundle(filing_facts=[filing_fact(review=late)])
    with pytest.raises(ValidationError, match="reviewed after the bundle was frozen"):
        bundle(receipts=[receipt(review=late), quote_receipt()])


@pytest.mark.parametrize(
    "changes, message",
    [
        ({"evaluated_at": "2026-11-26T09:28:49+00:00"}, "evaluation time"),
        ({"frozen_at": "2026-11-26T09:00:00+00:00"}, "frozen before"),
        ({"reviewed_evidence_digest": None}, "reviewed evidence digest"),
        ({"reviewed_evidence_digest": None, "receipts": [], "filing_facts": [],
          "listings": [{"latest_filing_id": None}],
          "provider_facts": [{"filing_id": None}]}, "retained capture"),
        ({"schema_version": "2"}, "schema_version"),
        ({"listings": []}, "listings"),
    ],
    ids=["evaluated-early", "frozen-early", "reviewed-without-digest", "retained-without-digest",
         "version", "no-listing"],
)
def test_bundle_timing_and_version_rules(changes, message):
    # Listing and provider entries are changes to the default fixtures, built inside the test.
    if "listings" in changes:
        changes = changes | {"listings": [listing(**item) for item in changes["listings"]]}
    if "provider_facts" in changes:
        changes = changes | {"provider_facts": [provider_fact(**item) for item in changes["provider_facts"]]}
    with pytest.raises(ValidationError, match=message):
        bundle(**changes)


def test_stamped_bundle_with_only_its_own_receipts_needs_no_reviewed_evidence():
    frozen = stamped_bundle(reviewed_evidence_digest=None, receipts=[live_quote_receipt()], filing_facts=[],
                            listings=[listing(latest_filing_id=None)],
                            provider_facts=[provider_fact(filing_id=None, retrieved_at="2026-12-07T14:58:00+00:00"),
                                            live_market_value()])
    assert frozen.reviewed_evidence_digest is None


# References and market-data receipts.


def test_every_reference_resolves_inside_the_bundle():
    with pytest.raises(ValidationError, match="no receipt for provider fact filing"):
        bundle(provider_facts=[provider_fact(filing_id="sec.unknown"), market_value_fact()])
    with pytest.raises(ValidationError, match="latest filing"):
        bundle(listings=[listing(latest_filing_id="sec.unknown")])
    with pytest.raises(ValidationError, match="unknown issuer"):
        bundle(filing_facts=[filing_fact(entity_id="XOM")])
    with pytest.raises(ValidationError, match="duplicate receipt filing"):
        bundle(receipts=[receipt(), receipt(), quote_receipt()])
    with pytest.raises(ValidationError, match="duplicate listing"):
        bundle(listings=[listing(), listing()])


def test_market_data_receipt_dates_only_market_values():
    with pytest.raises(ValidationError, match="latest filing"):
        bundle(listings=[listing(latest_filing_id=SAP_QUOTE)])
    with pytest.raises(ValidationError, match="market-data receipt"):
        bundle(filing_facts=[filing_fact(filing_id=SAP_QUOTE)])
    with pytest.raises(ValidationError, match="market-data receipt"):
        bundle(provider_facts=[provider_fact(filing_id=SAP_QUOTE), market_value_fact()])


# Share classes.


def preference_listing():
    return listing(listing_id="SAP.PREF", symbol="SAP.PREF", share_class="preference")


def test_share_counts_of_two_classes_from_one_note_coexist():
    shares = {"metric_id": "shares_outstanding", "statement": "note", "section_reference": "Note 21",
              "original_label": "Number of shares outstanding", "unit": "shares", "currency": None,
              "scale": 3, "quantity": "stock", "period_kind": "balance_date", "period_start": None}
    ordinary = filing_fact(**shares, share_class="ordinary", value="1166000")
    preference = filing_fact(**shares, share_class="preference", value="1000")
    frozen = bundle(listings=[listing(), preference_listing()], filing_facts=[ordinary, preference])
    assert {fact.share_class for fact in frozen.filing_facts} == {"ordinary", "preference"}


def test_each_listing_resolves_its_own_market_value():
    preference_value = market_value_fact(share_class="preference", value="1000000",
                                         query=[["symbol", "SAP.PREF"]])
    frozen = bundle(listings=[listing(), preference_listing()],
                    provider_facts=[provider_fact(), market_value_fact(), preference_value])
    assert [fact.value for fact in frozen.market_values("SAP.DE")] == [Decimal(222345903252)]
    assert [fact.value for fact in frozen.market_values("SAP.PREF")] == [Decimal(1000000)]
    with pytest.raises(KeyError):
        frozen.market_values("XOM")


@pytest.mark.parametrize("share_class", [None, "class_b"])
def test_market_value_names_a_listed_share_class(share_class):
    with pytest.raises(ValidationError, match="share class of a listing"):
        bundle(provider_facts=[provider_fact(), market_value_fact(share_class=share_class)])


def test_listings_are_unique_by_issuer_and_share_class():
    with pytest.raises(ValidationError, match="duplicate issuer share class"):
        bundle(listings=[listing(), listing(listing_id="SAP.F", symbol="SAP.F", exchange="XFRA")])


# Fact fields.


@pytest.mark.parametrize(
    "changes, message",
    [
        ({"period_kind": "balance_date", "quantity": "stock"}, "balance date has no period start"),
        ({"period_start": None}, "requires its period start"),
        ({"period_start": "2026-01-01"}, "period start"),
        ({"perimeter": "segment"}, "segment"),
        ({"segment_id": "upstream"}, "segment"),
        ({"statement": "note"}, "note or supplementary"),
        ({"sign": "negative"}, "sign"),
        ({"currency": None}, "currency"),
        ({"quantity": "stock"}, "stock is observed on a balance date"),
        ({"quantity": "flow", "period_kind": "balance_date", "period_start": None}, "flow is measured over"),
        ({"quantity": "unknown"}, "quantity"),
    ],
)
def test_fact_period_quantity_perimeter_and_location_rules(changes, message):
    with pytest.raises(ValidationError, match=message):
        filing_fact(**changes)


def test_a_hand_capture_states_its_scale():
    fields = filing_fact().model_dump()
    del fields["scale"]
    with pytest.raises(ValidationError, match="scale"):
        FilingFact.model_validate(fields)
    assert provider_fact(scale=0).scale == 0


def test_rates_are_not_flows():
    price = filing_fact(metric_id="realized_crude_price", statement="supplementary",
                        section_reference="Oil and gas results", unit="currency_per_barrel",
                        currency="USD", scale=0, value="76.12", quantity="rate")
    assert (price.quantity, price.period_kind) == ("rate", "fiscal_year")
    production = filing_fact(metric_id="liquids_production", statement="supplementary",
                             section_reference="Oil and gas production", unit="thousand_barrels_per_day",
                             currency=None, scale=0, value="2617", quantity="rate")
    assert production.quantity == "rate"


# Listings and cutoffs.


def test_listing_reports_readiness_of_exactly_the_three_statements():
    partial = listing(readiness=readiness(income_statement="partial"))
    assert [item.status for item in partial.readiness] == ["ready", "partial", "ready"]
    with pytest.raises(ValidationError, match="three statements"):
        listing(readiness=readiness()[:2])
    with pytest.raises(ValidationError, match="reason"):
        listing(readiness=[{"statement": "cash_flow", "status": "missing", "reason": None}, *readiness()[:2]])


def test_bundle_supplies_each_listing_cutoff_on_its_local_date():
    frozen = bundle()
    cutoff = frozen.cutoff_for("SAP.DE")
    assert cutoff == EvaluationCutoff(
        observation_date=date(2026, 11, 26), decision_at=DECISION, evaluated_at=DECISION,
        session_timezone="Europe/Berlin",
    )
    with pytest.raises(KeyError):
        frozen.cutoff_for("XOM")
    with pytest.raises(ValidationError, match="unknown session time zone"):
        bundle(listings=[listing(session_timezone="Mars/Olympus")])


def test_capture_review_is_reusable_and_strict():
    record = CaptureReview(**review())
    assert record.reviewer == "analyst-b"
    with pytest.raises(ValidationError):
        CaptureReview(**review(extra="x"))


# Rules pinned before the freeze (review round 2).


@pytest.mark.parametrize("changes", [{}, {"filing_facts": []}], ids=["receipts-and-facts", "receipts-only"])
def test_stamped_bundle_with_reviewed_evidence_needs_its_digest(changes):
    with pytest.raises(ValidationError, match="reviewed receipts and filing facts require"):
        stamped_bundle(reviewed_evidence_digest=None, **changes)


def test_market_filing_fact_cannot_cite_a_quote_receipt():
    disclosed = filing_fact(statement="market", metric_id="equity_market_value", share_class="ordinary",
                            quantity="stock", period_kind="balance_date", period_start=None,
                            period_end="2026-11-26", filing_id=SAP_QUOTE)
    with pytest.raises(ValidationError, match="market-data receipt dates only a provider market value"):
        bundle(filing_facts=[filing_fact(), disclosed])


def test_market_data_receipt_states_its_review_even_when_null():
    fields = live_quote_receipt().model_dump()
    del fields["review"]
    with pytest.raises(ValidationError, match="review"):
        PublicationReceipt.model_validate(fields)


def test_only_unit_currency_requires_a_currency():
    with pytest.raises(ValidationError, match="a currency amount states its currency"):
        filing_fact(currency=None)
    # Units are free-form identifiers; the installed methods test only for "currency".
    assert filing_fact(unit="money", currency=None).currency is None
    assert filing_fact(unit="currency_per_barrel", currency="USD").currency == "USD"


def test_one_provider_line_is_not_both_joined_and_unjoined():
    with pytest.raises(ValidationError, match="both joined to a filing and unjoined"):
        bundle(provider_facts=[provider_fact(), provider_fact(filing_id=None), market_value_fact()])
    other_period = provider_fact(filing_id=None, period_start="2024-01-01", period_end="2024-12-31",
                                 fiscal_period="FY2024")
    assert len(bundle(provider_facts=[provider_fact(), other_period, market_value_fact()]).provider_facts) == 3


def test_one_quote_response_dates_price_and_market_value_through_one_service_receipt():
    frozen = stamped_bundle(provider_facts=[capex_before_stamp(), live_market_value(), live_quote_price()])
    assert {frozen.published_at(fact) for fact in frozen.provider_facts[1:]} == {
        datetime(2026, 12, 7, 14, 59, tzinfo=UTC)
    }


def test_provider_market_value_cites_only_a_market_data_receipt():
    with pytest.raises(ValidationError, match="provider market value is dated only by a market-data receipt"):
        bundle(provider_facts=[provider_fact(), market_value_fact(filing_id=SAP_20F)])
    assert bundle(provider_facts=[provider_fact(), market_value_fact(filing_id=None)]).provider_facts


def test_publication_lookup_follows_a_copy_with_other_receipts():
    frozen = bundle()
    fact = frozen.provider_facts[0]
    assert frozen.published_at(fact) == datetime(2026, 2, 26, 12, 1, 22, tzinfo=UTC)
    moved = frozen.model_copy(update={"receipts": (receipt(accepted_at="2026-03-02T08:00:00-05:00"),
                                                   quote_receipt())})
    assert moved.published_at(fact) == datetime(2026, 3, 2, 13, 0, tzinfo=UTC)
    assert frozen.published_at(fact) == datetime(2026, 2, 26, 12, 1, 22, tzinfo=UTC)
    assert moved.model_copy(update={"receipts": ()}).published_at(fact) is None
    # Answering a lookup leaves equality with an unqueried bundle intact.
    assert frozen == bundle() and EvidenceBundle.model_validate(moved) == moved


@pytest.mark.parametrize("reviewer", ["analyst.a", "Analyst. A"])
def test_reviewer_names_differing_only_by_dots_are_one_person(reviewer):
    with pytest.raises(ValidationError, match="independent reviewer"):
        filing_fact(review=review(reviewer=reviewer))


# Every quote receipt dates only its own response (review round 3).


@pytest.mark.parametrize(
    "changes",
    [
        {"retrieved_at": "2026-11-27T09:00:00+00:00"},
        {"response_digest": "f" * 64, "value": "230000000000"},
        {"retrieved_at": "2026-11-27T09:00:00+00:00", "response_digest": "f" * 64, "value": "230000000000"},
    ],
    ids=["later-retrieval", "other-response", "next-day-other-value"],
)
def test_reviewed_quote_receipt_cannot_date_a_market_value_from_another_response(changes):
    # A retained capture admits retrievals after its decision, so only the response match
    # stops a next-day quote from borrowing the reviewed receipt's earlier time.
    with pytest.raises(ValidationError, match="market-data receipt"):
        bundle(provider_facts=[provider_fact(), market_value_fact(**changes)])


def test_retained_quote_matching_its_reviewed_receipt_is_dated_by_it():
    frozen = bundle()
    quote = frozen.provider_facts[1]
    assert frozen.receipt_for(quote).review is not None
    assert frozen.published_at(quote) == quote.retrieved_at == datetime(2026, 11, 26, 9, 28, 47, 186599, tzinfo=UTC)
    price = market_value_fact(metric_id="share_price", original_label="price", value="192.64")
    assert len(bundle(provider_facts=[provider_fact(), market_value_fact(), price]).market_values("SAP.DE")) == 2
