"""Evidence contracts (`equity_evidence@2`): provider facts, issuer-report facts and the frozen bundle.

Figures follow the retained SAP.DE case (verification/financial-real-inputs/README.md):
FY2025 purchases of intangible assets and PP&E EUR (739) million, published on
2026-02-26, and the Xetra quote received at 09:28:47.186599 UTC on 2026-11-26.
Printed labels, report page numbers, share counts, the second share class and
the stamped 2026-12-07 acquisition are synthetic.
"""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError
from qopenbb_data.modeling.contracts import EvaluationCutoff, equity_capture
from qopenbb_data.modeling.contracts.equity_capture import (
    IssuerReportFact,
    ProviderFact,
    report_period_end,
)
from qopenbb_data.modeling.contracts.equity_evidence import (
    EvidenceBundle,
    ListingProfile,
)

SAP_ANNUAL_2025 = "annual.2025-12-31"
SAP_QUOTE = "quote.sap-2026-11-26"
SAP_PUBLISHED_2025 = datetime(2026, 2, 26, 12, 1, 22, tzinfo=UTC)
QUOTE_PUBLISHED = datetime(2026, 11, 26, 9, 28, 47, 186599, tzinfo=UTC)
DIGEST = "c800e9ee971b1c22628e77096e60c5005f6843bfa1745b98bc30c46fc5650400"
QUOTE_DIGEST = "5557d22a1f050bd45bb260608715111e6760abd16b3def4b87a495eb279d70ab"
DECISION = datetime(2026, 11, 26, 9, 28, 49, 223710, tzinfo=UTC)
STAMPED = datetime(2026, 12, 7, 15, 0, tzinfo=UTC)
LIVE_QUOTE = "quote.sap-2026-12-07"
LIVE_DIGEST = "d" * 64

# Fact identity version 2, derived independently from the stated payload definition.
GOLDEN_PROVIDER_ID = "provider_api-352e6e6dd77afe9e85f8447a47c14baeba2c6c444d4d8207c1a3207ae0ece0ef"
GOLDEN_REPORT_ID = "issuer_report-a6f7fdf9d8bf8d69a9f8e4b5f85f4b053454d9d6365a77c2499c8568144701e8"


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
        "report_id": SAP_ANNUAL_2025,
        "report_type": "annual",
        "published_at": SAP_PUBLISHED_2025,
    }
    return ProviderFact(**(fields | changes))


def market_value_fact(**changes):
    fields = {
        "metric_id": "equity_market_value",
        "statement": "market",
        "original_label": "marketCap",
        "value": "222345903252",
        "quantity": "stock",
        "period_kind": "balance_date",
        "period_start": None,
        "period_end": "2026-11-26",
        "fiscal_period": None,
        "share_class": "ordinary",
        "endpoint": "quote",
        "query": [["symbol", "SAP.DE"]],
        "response_digest": QUOTE_DIGEST,
        "retrieved_at": "2026-11-26T09:28:47.186599+00:00",
        "provider_filing_date": None,
        "provider_accepted_date": None,
        "report_id": SAP_QUOTE,
        "report_type": None,
        "published_at": QUOTE_PUBLISHED,
    }
    return provider_fact(**(fields | changes))


def report_fact(**changes):
    fields = {
        "entity_id": "SAP",
        "metric_id": f"capex_ppe@{SAP_ANNUAL_2025}",
        "report_id": SAP_ANNUAL_2025,
        "report_type": "annual",
        "statement": "cash_flow",
        "value": "-739",
        "unit": "currency",
        "currency": "EUR",
        "scale": 6,
        "basis": "flow",
        "quantity": "flow",
        "period_kind": "fiscal_year",
        "period_start": "2025-01-01",
        "period_end": "2025-12-31",
        "fiscal_period": "FY2025",
        "perimeter": "issuer_consolidated",
        "report_title": "SAP Integrated Report 2025",
        "page": 168,
        "published_at": SAP_PUBLISHED_2025,
    }
    return IssuerReportFact(**(fields | changes))


def share_count_fact(**changes):
    fields = {
        "entity_id": "SAP",
        "metric_id": f"shares_outstanding.ordinary@{SAP_ANNUAL_2025}",
        "report_id": SAP_ANNUAL_2025,
        "report_type": "annual",
        "statement": "supplementary",
        "value": "1166",
        "unit": "shares",
        "currency": None,
        "scale": 6,
        "basis": "balance",
        "quantity": "stock",
        "period_kind": "balance_date",
        "period_start": None,
        "period_end": "2025-12-31",
        "fiscal_period": "FY2025",
        "perimeter": "issuer_consolidated",
        "share_class": "ordinary",
        "report_title": "SAP Integrated Report 2025",
        "page": 214,
        "published_at": SAP_PUBLISHED_2025,
    }
    return IssuerReportFact(**(fields | changes))


def rounding_unit_fact(**changes):
    fields = {
        "entity_id": "SAP",
        "metric_id": f"rounding_unit@{SAP_ANNUAL_2025}",
        "report_id": SAP_ANNUAL_2025,
        "report_type": "annual",
        "statement": "supplementary",
        "value": "1",
        "unit": "currency",
        "currency": "EUR",
        "scale": 6,
        "basis": None,
        "quantity": "unknown",
        "period_kind": "balance_date",
        "period_start": None,
        "period_end": "2025-12-31",
        "fiscal_period": "FY2025",
        "perimeter": "issuer_consolidated",
        "share_class": None,
        "report_title": None,
        "page": None,
        "published_at": SAP_PUBLISHED_2025,
    }
    return IssuerReportFact(**(fields | changes))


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
        "latest_report_id": SAP_ANNUAL_2025,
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
        "listings": [listing()],
        "provider_facts": [provider_fact(), market_value_fact()],
        "report_facts": [report_fact(), share_count_fact(), rounding_unit_fact()],
    }
    return EvidenceBundle(**(fields | changes))


def live_market_value(**changes):
    fields = {
        "period_end": "2026-12-07",
        "retrieved_at": "2026-12-07T14:59:00+00:00",
        "published_at": "2026-12-07T14:59:00+00:00",
        "response_digest": LIVE_DIGEST,
        "report_id": LIVE_QUOTE,
    }
    return market_value_fact(**(fields | changes))


def stamped_bundle(**changes):
    """The service's own acquisition: provider facts retrieved by the freeze instant."""
    fields = {
        "decision_basis": "stamped_at_freeze",
        "decision_at": STAMPED,
        "evaluated_at": STAMPED,
        "frozen_at": STAMPED,
        "provider_facts": [provider_fact(retrieved_at="2026-12-07T14:58:00+00:00"), live_market_value()],
    }
    return bundle(**(fields | changes))


# --- Round trips and immutability ------------------------------------------------------------


def test_bundle_round_trips_through_json_and_python_with_typed_values():
    for frozen in (bundle(), stamped_bundle()):
        assert EvidenceBundle.model_validate_json(frozen.model_dump_json()) == frozen
        assert EvidenceBundle.model_validate(frozen.model_dump()) == frozen
    frozen = bundle()
    assert frozen.schema_version == "2"
    anchor = frozen.report_facts[0]
    assert anchor.value == Decimal(-739) and anchor.scale == 6 and anchor.capture == "issuer_report"
    assert frozen.provider_facts[0].capture == "provider_api"
    assert frozen.published_at(anchor) == SAP_PUBLISHED_2025
    assert frozen.published_at(frozen.provider_facts[1]) == QUOTE_PUBLISHED
    assert frozen.model_dump(mode="json")["report_facts"][0]["value"] == "-739"
    with pytest.raises(ValidationError):
        frozen.report_facts[0].value = Decimal(0)
    with pytest.raises(ValidationError):
        frozen.provider_facts[0].value = Decimal(0)
    with pytest.raises(ValidationError):
        frozen.bundle_id = "mutated"


def test_each_contract_round_trips_on_its_own():
    items = (provider_fact(), market_value_fact(), report_fact(), share_count_fact(), rounding_unit_fact(), listing())
    for item in items:
        assert type(item).model_validate_json(item.model_dump_json()) == item


# --- Stable fact identity --------------------------------------------------------------------


def test_fact_identity_is_pinned_to_version_two():
    assert equity_capture.FACT_IDENTITY_VERSION == "2"
    assert provider_fact().fact_id == GOLDEN_PROVIDER_ID
    assert report_fact().fact_id == GOLDEN_REPORT_ID


def test_identity_version_enters_the_identity(monkeypatch):
    monkeypatch.setattr(equity_capture, "FACT_IDENTITY_VERSION", "3")
    assert provider_fact().fact_id != GOLDEN_PROVIDER_ID
    assert report_fact().fact_id != GOLDEN_REPORT_ID


PROVIDER_IDENTIFYING_CHANGES = [
    ({}, {"entity_id": "XOM"}),
    ({}, {"metric_id": "purchases_of_ppe"}),
    ({}, {"statement": "income_statement"}),
    ({}, {"perimeter": "continuing_operations"}),
    ({"perimeter": "segment", "segment_id": "upstream"}, {"segment_id": "downstream"}),
    ({}, {"share_class": "class_a"}),
    ({"report_type": None}, {"period_kind": "interim_year_to_date"}),
    ({}, {"period_start": "2025-01-02"}),
    ({}, {"period_end": "2025-12-30"}),
    ({}, {"currency": "USD"}),
    ({}, {"report_id": "annual.2024-12-31"}),
    ({}, {"report_id": None}),
    ({}, {"provider": "eodhd"}),
    ({}, {"endpoint": "cash-flow-statement-as-reported"}),
    ({}, {"original_label": "investmentsInPropertyPlantAndEquipment"}),
]


@pytest.mark.parametrize("base, change", PROVIDER_IDENTIFYING_CHANGES)
def test_each_identifying_field_changes_a_provider_fact_identity(base, change):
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
    {"report_type": None},
    {"published_at": None},
    {"published_at": "2026-03-01T00:00:00+00:00"},
])
def test_rerecording_a_provider_fact_keeps_its_identity(change):
    assert provider_fact(**change).fact_id == GOLDEN_PROVIDER_ID


REPORT_IDENTIFYING_CHANGES = [
    ({}, {"entity_id": "XOM"}),
    ({}, {"metric_id": f"capex_intangibles@{SAP_ANNUAL_2025}"}),
    ({}, {"statement": "supplementary"}),
    ({}, {"perimeter": "continuing_operations"}),
    ({"perimeter": "segment", "segment_id": "cloud"}, {"segment_id": "services"}),
    ({"report_id": "half_year.2025-06-30", "report_type": "half_year", "metric_id": "capex_ppe@half_year.2025-06-30",
      "period_kind": "interim_year_to_date", "period_start": "2025-01-01", "period_end": "2025-06-30",
      "fiscal_period": "H1 2025"},
     {"period_kind": "interim_standalone", "period_start": "2025-04-01"}),
    ({}, {"period_start": "2025-01-02"}),
    ({}, {"period_end": "2025-12-30"}),
    ({}, {"currency": "USD"}),
    ({}, {"report_id": "annual.2024-12-31", "metric_id": "capex_ppe@annual.2024-12-31"}),
    ({"basis": "balance", "quantity": "stock", "period_kind": "balance_date", "period_start": None,
      "period_end": "2025-06-30", "report_id": "annual.2025-12-31", "report_type": "annual",
      "metric_id": "owc_trade_receivables@annual.2025-12-31"},
     {"report_id": "half_year.2025-06-30", "report_type": "half_year",
      "metric_id": "owc_trade_receivables@half_year.2025-06-30"}),
]


@pytest.mark.parametrize("base, change", REPORT_IDENTIFYING_CHANGES)
def test_each_identifying_field_changes_an_issuer_report_fact_identity(base, change):
    assert report_fact(**(base | change)).fact_id != report_fact(**base).fact_id


def test_share_class_changes_a_share_count_fact_identity():
    ordinary = share_count_fact()
    preference = share_count_fact(
        metric_id=f"shares_outstanding.preference@{SAP_ANNUAL_2025}", share_class="preference",
    )
    assert ordinary.fact_id != preference.fact_id


@pytest.mark.parametrize("change", [
    {"value": "-740"},
    {"scale": 3, "value": "-739000"},
    {"basis": "expense"},
    {"basis": "profit"},
    {"basis": "movement"},
    {"fiscal_period": "2025"},
    {"report_title": "SAP Annual Report 2025"},
    {"page": 169},
    {"published_at": None},
    {"published_at": "2026-03-01T00:00:00+00:00"},
])
def test_recapturing_an_issuer_report_fact_keeps_its_identity(change):
    assert report_fact(**change).fact_id == GOLDEN_REPORT_ID


# --- ProviderFact validation rules -----------------------------------------------------------


@pytest.mark.parametrize(
    "changes, message",
    [
        ({"period_kind": "balance_date", "quantity": "stock"}, "balance date has no period start"),
        ({"period_start": None}, "requires its period start"),
        ({"period_start": "2025-12-31"}, "period start must precede the period end"),
        ({"period_start": "2026-01-01"}, "period start must precede the period end"),
        ({"quantity": "stock"}, "stock is observed on a balance date"),
        ({"quantity": "flow", "period_kind": "balance_date", "period_start": None}, "flow is measured over"),
        ({"quantity": "unknown"}, "quantity"),
        ({"perimeter": "segment"}, "segment identity is required exclusively"),
        ({"segment_id": "cloud"}, "segment identity is required exclusively"),
        ({"currency": None}, "a currency amount states its currency"),
        ({"sign": "negative"}, "sign"),
        ({"query": [["symbol", "SAP.DE"], ["symbol", "SAP"]]}, "duplicate query parameter"),
        ({"report_type": "half_year"}, "fiscal-year fact cannot carry an interim report type"),
        ({"report_type": "quarterly"}, "fiscal-year fact cannot carry an interim report type"),
        ({"period_kind": "interim_standalone", "report_type": "annual"}, "interim fact cannot carry an annual"),
        ({"period_kind": "interim_year_to_date", "report_type": "annual"}, "interim fact cannot carry an annual"),
    ],
)
def test_provider_fact_period_perimeter_currency_query_and_report_type_rules(changes, message):
    with pytest.raises(ValidationError, match=message):
        provider_fact(**changes)


def test_provider_fact_accepts_segment_rates_non_currency_units_and_balance_report_types():
    segment = provider_fact(perimeter="segment", segment_id="cloud")
    assert segment.segment_id == "cloud"
    price = provider_fact(
        metric_id="realized_price", statement="supplementary", unit="currency_per_unit",
        currency="USD", scale=0, value="76.12", quantity="rate",
    )
    assert (price.quantity, price.period_kind) == ("rate", "fiscal_year")
    non_currency = provider_fact(unit="units", currency=None, quantity="rate", value="2617")
    assert non_currency.currency is None
    for report_type in (None, "annual", "half_year", "quarterly"):
        balance = provider_fact(
            statement="balance_sheet", quantity="stock", period_kind="balance_date",
            period_start=None, report_type=report_type,
        )
        assert balance.report_type == report_type


def test_provider_market_fact_rules():
    for report_type in ("annual", "half_year", "quarterly"):
        with pytest.raises(ValidationError, match="market fact carries no report type"):
            market_value_fact(report_type=report_type)
    with pytest.raises(ValidationError, match="published after it was retrieved"):
        market_value_fact(published_at="2026-11-26T09:28:48+00:00")
    earlier = market_value_fact(published_at="2026-11-26T09:28:00+00:00")
    undated = market_value_fact(published_at=None)
    assert earlier.published_at < earlier.retrieved_at and undated.published_at is None


def test_provider_dates_equal_to_period_end_are_flagged_as_placeholders():
    assert provider_fact().placeholder_dates() == ("provider_filing_date", "provider_accepted_date")
    only_filing = provider_fact(provider_accepted_date="2026-02-26 07:01:22")
    assert only_filing.placeholder_dates() == ("provider_filing_date",)
    genuine = provider_fact(provider_filing_date="2026-02-26", provider_accepted_date="2026-02-26 07:01:22")
    assert genuine.placeholder_dates() == ()
    assert market_value_fact().placeholder_dates() == ()


def test_one_provider_line_is_not_both_bound_to_a_report_and_unbound():
    with pytest.raises(ValidationError, match="both bound to a report and unbound"):
        bundle(provider_facts=[provider_fact(), provider_fact(report_id=None), market_value_fact()])
    other_period = provider_fact(
        report_id=None, report_type=None, published_at=None,
        period_start="2024-01-01", period_end="2024-12-31", fiscal_period="FY2024",
    )
    frozen = bundle(provider_facts=[provider_fact(), other_period, market_value_fact()])
    assert len(frozen.provider_facts) == 3
    assert frozen.published_at(other_period) is None


# --- IssuerReportFact validation rules -------------------------------------------------------


def test_report_period_end_parses_report_ids():
    assert report_period_end("annual.2025-12-31") == date(2025, 12, 31)
    assert report_period_end("half_year.2025-06-30") == date(2025, 6, 30)
    assert report_period_end("quarterly.2025-03-31") == date(2025, 3, 31)
    for bad in ("annual.2025-02-30", "fy.2025-12-31", "annual-2025-12-31", "quote.2025-12-31", "annual.2025-12-31.v2"):
        assert report_period_end(bad) is None


@pytest.mark.parametrize(
    "changes, message",
    [
        ({"statement": "market"}, "never a market quote"),
        ({"report_id": "fy2025", "metric_id": "capex_ppe@fy2025"}, "report_id must match"),
        ({"report_id": "annual.2025-02-30", "metric_id": "capex_ppe@annual.2025-02-30"}, "report_id must match"),
        ({"report_type": "half_year"}, "report_id must match"),
        ({"metric_id": "capex_ppe"}, "metric_id must be"),
        ({"metric_id": f"@{SAP_ANNUAL_2025}"}, "metric_id must be"),
        ({"metric_id": "capex_ppe@annual.2024-12-31"}, "metric_id must be"),
        ({"perimeter": "segment"}, "segment identity is required exclusively"),
        ({"segment_id": "cloud"}, "segment identity is required exclusively"),
        ({"currency": None}, "a currency amount states its currency"),
    ],
)
def test_issuer_report_fact_envelope_rules(changes, message):
    with pytest.raises(ValidationError, match=message):
        report_fact(**changes)


def test_issuer_report_fact_requires_explicit_scale():
    fields = report_fact().model_dump()
    del fields["scale"]
    with pytest.raises(ValidationError, match="scale"):
        IssuerReportFact.model_validate(fields)


@pytest.mark.parametrize(
    "changes, message",
    [
        ({"basis": "balance"}, "rounding unit has no basis"),
        ({"quantity": "stock"}, "rounding unit has no basis"),
        ({"period_kind": "fiscal_year", "period_start": "2025-01-01"}, "rounding unit has no basis"),
        ({"period_end": "2024-12-31"}, "positive currency amount dated at the report period end"),
        ({"unit": "shares", "currency": None}, "positive currency amount dated at the report period end"),
        ({"value": "0"}, "positive currency amount dated at the report period end"),
        ({"value": "-1"}, "positive currency amount dated at the report period end"),
        ({"share_class": "ordinary"}, "carries no share class, report title or page"),
        ({"report_title": "SAP Integrated Report 2025"}, "carries no share class, report title or page"),
        ({"page": 1}, "carries no share class, report title or page"),
    ],
)
def test_rounding_unit_fact_rules(changes, message):
    with pytest.raises(ValidationError, match=message):
        rounding_unit_fact(**changes)


@pytest.mark.parametrize(
    "changes, message",
    [
        ({"metric_id": f"shares_outstanding.@{SAP_ANNUAL_2025}", "share_class": None}, "single dot-free share class"),
        ({"metric_id": f"shares_outstanding.class.a@{SAP_ANNUAL_2025}", "share_class": "class.a"}, "single dot-free"),
        ({"share_class": None}, "single dot-free share class"),
        ({"share_class": "preference"}, "single dot-free share class"),
        ({"unit": "currency", "currency": "EUR"}, "non-negative count in unit 'shares' with no currency"),
        ({"currency": "EUR"}, "non-negative count in unit 'shares' with no currency"),
        ({"value": "-1"}, "non-negative count in unit 'shares' with no currency"),
        ({"basis": None}, "balance stock on its balance date"),
        ({"basis": "flow"}, "balance stock on its balance date"),
        ({"quantity": "unknown"}, "balance stock on its balance date"),
        ({"quantity": "rate", "period_kind": "fiscal_year", "period_start": "2025-01-01"}, "balance stock"),
        ({"report_title": None}, "states its report title and page"),
        ({"page": None}, "states its report title and page"),
        ({"page": 0}, "greater than or equal to 1"),
    ],
)
def test_share_count_fact_rules(changes, message):
    with pytest.raises(ValidationError, match=message):
        share_count_fact(**changes)


def test_share_count_allows_zero_and_two_classes_coexist_in_one_bundle():
    zero_pref = share_count_fact(
        metric_id=f"shares_outstanding.preference@{SAP_ANNUAL_2025}", share_class="preference", value="0",
    )
    frozen = bundle(
        listings=[listing(), preference_listing()],
        report_facts=[report_fact(), share_count_fact(), zero_pref, rounding_unit_fact()],
    )
    counts = {fact.share_class: fact.value for fact in frozen.report_facts if fact.unit == "shares"}
    assert counts == {"ordinary": Decimal(1166), "preference": Decimal(0)}


@pytest.mark.parametrize(
    "changes, message",
    [
        ({"basis": None}, "states its house basis and stock or flow quantity"),
        ({"quantity": "unknown"}, "states its house basis and stock or flow quantity"),
        ({"quantity": "rate"}, "states its house basis and stock or flow quantity"),
        ({"unit": "shares", "currency": None}, "uses unit 'currency' and names no share class"),
        ({"share_class": "ordinary"}, "uses unit 'currency' and names no share class"),
        ({"report_title": None}, "states its report title and page"),
        ({"page": None}, "states its report title and page"),
        ({"basis": "balance", "quantity": "flow"}, "balance anchor must have quantity 'stock'"),
        ({"basis": "flow", "quantity": "stock", "period_kind": "balance_date", "period_start": None},
         "flow, profit, expense or movement anchor must have quantity 'flow'"),
        ({"basis": "profit", "quantity": "stock", "period_kind": "balance_date", "period_start": None},
         "flow, profit, expense or movement anchor must have quantity 'flow'"),
        ({"basis": "expense", "quantity": "stock", "period_kind": "balance_date", "period_start": None},
         "flow, profit, expense or movement anchor must have quantity 'flow'"),
        ({"basis": "movement", "quantity": "stock", "period_kind": "balance_date", "period_start": None},
         "flow, profit, expense or movement anchor must have quantity 'flow'"),
        ({"period_kind": "interim_year_to_date"}, "annual report flow anchor requires period_kind 'fiscal_year'"),
        ({"period_kind": "interim_standalone"}, "annual report flow anchor requires period_kind 'fiscal_year'"),
        ({"report_id": "half_year.2025-06-30", "report_type": "half_year",
          "metric_id": "capex_ppe@half_year.2025-06-30", "period_kind": "fiscal_year"},
         "interim report flow anchor requires an interim period_kind"),
        ({"report_id": "quarterly.2025-03-31", "report_type": "quarterly",
          "metric_id": "capex_ppe@quarterly.2025-03-31", "period_kind": "fiscal_year"},
         "interim report flow anchor requires an interim period_kind"),
    ],
)
def test_monetary_anchor_fact_rules(changes, message):
    with pytest.raises(ValidationError, match=message):
        report_fact(**changes)


def test_monetary_anchor_accepts_comparative_balance_and_interim_flow():
    comparative = report_fact(
        metric_id=f"owc_trade_receivables@{SAP_ANNUAL_2025}", statement="balance_sheet",
        value="8200", basis="balance", quantity="stock", period_kind="balance_date",
        period_start=None, period_end="2024-12-31", fiscal_period="FY2024",
    )
    interim = report_fact(
        report_id="half_year.2025-06-30", report_type="half_year",
        metric_id="reported_operating_cash_flow@half_year.2025-06-30",
        value="4500", basis="flow", quantity="flow", period_kind="interim_year_to_date",
        period_start="2025-01-01", period_end="2025-06-30", fiscal_period="H1 2025",
    )
    assert (comparative.basis, comparative.period_end) == ("balance", date(2024, 12, 31))
    assert (interim.report_type, interim.period_kind) == ("half_year", "interim_year_to_date")


# --- EvidenceBundle identity, timing, reference and share-class rules ------------------------


def test_duplicate_provider_and_report_facts_are_refused():
    with pytest.raises(ValidationError, match="duplicate provider fact"):
        bundle(provider_facts=[provider_fact(), provider_fact(value="-741000000"), market_value_fact()])
    with pytest.raises(ValidationError, match="duplicate issuer report fact"):
        bundle(report_facts=[report_fact(), report_fact(value="-740")])


def test_disagreeing_provider_fact_and_issuer_report_anchor_coexist():
    frozen = bundle(report_facts=[report_fact(value="-740")])
    assert frozen.report_facts[0].value * 10**6 != frozen.provider_facts[0].value


def test_no_fact_may_be_published_after_the_decision_instant():
    late_stamp = "2026-11-26T09:28:49.223711+00:00"
    with pytest.raises(ValidationError, match="published after the decision instant"):
        bundle(provider_facts=[provider_fact(published_at=late_stamp), market_value_fact()])
    with pytest.raises(ValidationError, match="published after the decision instant"):
        bundle(report_facts=[report_fact(published_at=late_stamp)])


def test_stamped_bundle_retrieves_nothing_after_its_decision_instant():
    late = provider_fact(retrieved_at="2026-12-07T15:00:01+00:00")
    with pytest.raises(ValidationError, match="retrieved after the decision instant"):
        stamped_bundle(provider_facts=[late, live_market_value()])
    # A retained capture keeps its recorded decision time; a later retrieval is only recorded.
    later_retained = provider_fact(retrieved_at="2026-11-26T09:30:00+00:00")
    assert bundle(provider_facts=[later_retained, market_value_fact()]).provider_facts[0] == later_retained


@pytest.mark.parametrize(
    "changes, message",
    [
        ({"evaluated_at": "2026-11-26T09:28:49+00:00"}, "evaluation time"),
        ({"frozen_at": "2026-11-26T09:00:00+00:00"}, "frozen before"),
        ({"schema_version": "1"}, "schema_version"),
        ({"listings": []}, "listings"),
    ],
    ids=["evaluated-early", "frozen-early", "old-version", "no-listing"],
)
def test_bundle_timing_and_version_rules(changes, message):
    with pytest.raises(ValidationError, match=message):
        bundle(**changes)


def test_unknown_issuer_and_duplicate_listings_are_refused():
    with pytest.raises(ValidationError, match="unknown issuer"):
        bundle(provider_facts=[provider_fact(entity_id="XOM"), market_value_fact()])
    with pytest.raises(ValidationError, match="unknown issuer"):
        bundle(report_facts=[report_fact(entity_id="XOM")])
    with pytest.raises(ValidationError, match="duplicate listing"):
        bundle(listings=[listing(), listing()])
    with pytest.raises(ValidationError, match="duplicate issuer share class"):
        bundle(listings=[listing(), listing(listing_id="SAP.F", symbol="SAP.F", exchange="XFRA")])


def test_conflicting_publication_dates_within_one_issuer_report_are_refused():
    # Decision 69: every fact of one (entity_id, report_id) states the same published_at (or all None).
    with pytest.raises(ValidationError, match="conflicting publication dates"):
        bundle(report_facts=[
            report_fact(published_at=SAP_PUBLISHED_2025),
            share_count_fact(published_at="2026-03-01T00:00:00+00:00"),
        ])
    with pytest.raises(ValidationError, match="conflicting publication dates"):
        bundle(report_facts=[report_fact(published_at=SAP_PUBLISHED_2025), share_count_fact(published_at=None)])
    # Distinct reports of one issuer or the same report_id across two issuers may carry distinct dates.
    other_report = report_fact(
        report_id="annual.2024-12-31", metric_id="capex_ppe@annual.2024-12-31",
        period_start="2024-01-01", period_end="2024-12-31", fiscal_period="FY2024",
        published_at="2025-02-27T12:00:00+00:00",
    )
    other_issuer_listing = listing(
        listing_id="ACME.US", entity_id="ACME", symbol="ACME", exchange="XNYS",
        session_timezone="America/New_York", trading_currency="USD", reporting_currency="USD",
        accounting_standard="us_gaap", latest_report_id=SAP_ANNUAL_2025,
    )
    other_issuer_report = report_fact(
        entity_id="ACME", currency="USD", published_at="2026-03-10T00:00:00+00:00",
    )
    frozen = bundle(
        listings=[listing(), other_issuer_listing],
        report_facts=[report_fact(), share_count_fact(), other_report, other_issuer_report],
    )
    assert len(frozen.report_facts) == 4


# --- Share classes, market_values vs issuer_market_values, listings and cutoffs --------------


def preference_listing():
    return listing(listing_id="SAP.PREF", symbol="SAP.PREF", share_class="preference")


def test_market_values_and_issuer_market_values_across_multiple_listed_classes():
    preference_value = market_value_fact(
        metric_id="closing_price.preference", original_label="price", unit="currency_per_share",
        quantity="rate", share_class="preference", value="180.00", query=[["symbol", "SAP.PREF"]],
    )
    frozen = bundle(
        listings=[listing(), preference_listing()],
        provider_facts=[provider_fact(), market_value_fact(), preference_value],
    )
    assert [fact.value for fact in frozen.market_values("SAP.DE")] == [Decimal(222345903252)]
    assert [fact.value for fact in frozen.market_values("SAP.PREF")] == [Decimal("180.00")]
    assert [fact.share_class for fact in frozen.issuer_market_values("SAP")] == ["ordinary", "preference"]
    with pytest.raises(KeyError):
        frozen.market_values("XOM")
    with pytest.raises(KeyError):
        frozen.issuer_market_values("XOM")


@pytest.mark.parametrize("share_class", [None, "class_b"])
def test_market_value_names_a_listed_share_class(share_class):
    with pytest.raises(ValidationError, match="share class of a listing"):
        bundle(provider_facts=[provider_fact(), market_value_fact(share_class=share_class)])


def test_listing_reports_readiness_of_exactly_the_three_statements():
    partial = listing(readiness=readiness(income_statement="partial"), latest_report_id=None)
    assert [item.status for item in partial.readiness] == ["ready", "partial", "ready"]
    assert partial.latest_report_id is None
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
