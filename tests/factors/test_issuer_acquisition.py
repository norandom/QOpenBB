"""Issuer acquisition preserves the installed route evidence and exact dates."""

import asyncio
from datetime import UTC, date, datetime
from decimal import Decimal
from hashlib import sha256
from json import dumps, loads
from threading import Event
from time import monotonic

import pytest

from qopenbb_data.modeling.contracts.equity_evidence import EvidenceBundle
from qopenbb_data.modeling.contracts.inputs import EvaluationCutoff
from qopenbb_data.modeling.service.issuer_acquisition import (
    AcquisitionError,
    IncompatibleIssuer,
    IssuerAcquisition,
    ListingSpec,
)

ORIGIN = "http://127.0.0.1:6900"
BASE_ROUTE = "/api/v1/equity"
CUTOFF = EvaluationCutoff(
    observation_date=date(2026, 3, 31),
    decision_at=datetime(2026, 3, 31, 16, tzinfo=UTC),
    evaluated_at=datetime(2026, 3, 31, 18, tzinfo=UTC),
    session_timezone="Europe/Berlin",
)
LISTING = ListingSpec(
    listing_id="listing:ordinary", entity_id="issuer:example", symbol="EXM.DE",
    exchange="XETRA", share_class="ordinary", session_timezone="Europe/Berlin",
    accounting_standard="ifrs", reporting_currency="USD",
)
PROFILE = {
    "symbol": "EXM.DE", "stock_exchange": "XETRA", "currency": "EUR",
    "sector": "Technology", "industry_category": "Software - Application",
}
DATES = ("2022-12-31", "2023-12-31", "2024-12-31", "2025-12-31")


def envelope(rows):
    return dumps({"provider": "fmp", "results": rows}).encode()


def statement_rows(name, dates=DATES):
    return [
        {"period_ending": ended, "reported_currency": "USD", "symbol": "EXM.DE",
         "fiscal_period": "FY", "fiscal_year": ended[:4], name: 0}
        for ended in reversed(dates)
    ]


def sample_responses():
    income = statement_rows("consolidated_net_income")
    income[0].update(
        filing_date="2026-03-01", accepted_date="2026-03-01T10:15:03",
        revenue=9007199254740993, basic_earnings_per_share=0.11, ebit=None,
    )
    sidecar = {
        "statement_provenance": {"rows": [
            {"row_index": 0, "period_end": income[0]["period_ending"], "facts": [
                {"semantic_key": "accepted_date", "source_field": "acceptedDate", "value": "2026-03-01 10:15:03"},
                {"semantic_key": "filing_date", "source_field": "filingDate", "value": "2026-03-01"},
            ]},
            *({"row_index": i, "period_end": row["period_ending"], "facts": []}
              for i, row in enumerate(income[1:], 1)),
        ]},
    }
    return {
        "/profile": envelope([PROFILE]),
        "/fundamental/income": dumps({
            "provider": "fmp", "results": income,
            "extra": {"results_metadata": {"__qopenbb_financial__": sidecar}},
        }).encode(),
        "/fundamental/balance": envelope(statement_rows("accounts_payable")),
        "/fundamental/cash": envelope(statement_rows("stock_based_compensation")),
        "/price/historical": (
            b'{"provider":"fmp","results":[{"date":"2026-03-30","close":8},'
            b'{"date":"2026-03-31","close":1.1234567890123456789}]}'
        ),
        "/fundamental/historical_market_cap": envelope([
            {"date": "2026-03-31", "symbol": "EXM.DE", "market_cap": 500}
        ]),
    }


def acquire(responses, *, listings=(LISTING,), **options):
    calls = []

    async def transport(url, query):
        assert url.startswith(ORIGIN + BASE_ROUTE)
        route = url.removeprefix(ORIGIN + BASE_ROUTE)
        calls.append((route, dict(query)))
        reply = responses[route]
        if isinstance(reply, Exception):
            raise reply
        return reply

    bundle = IssuerAcquisition(ORIGIN, transport=transport).acquire_bundle(
        listings, CUTOFF, owner_id="example", **options,
    )
    return bundle, calls


def test_freezes_exact_provider_facts_with_installed_names_and_wire_labels():
    responses = sample_responses()
    bundle, calls = acquire(responses, include_market_cap=True)
    by_metric = {row.metric_id: row for row in bundle.provider_facts if row.period_end == date(2025, 12, 31)}
    income = by_metric["consolidated_net_income"]
    assert income.original_label == "netIncome"
    assert income.value == Decimal(0)
    assert income.currency == "USD"
    assert income.scale == 0
    assert income.fiscal_period == "FY2025"
    assert income.period_start == date(2025, 1, 1)
    assert income.report_id == "annual.2025-12-31"
    assert income.report_type == "annual"
    assert income.provider_filing_date == "2026-03-01"
    assert income.provider_accepted_date == "2026-03-01 10:15:03"
    assert income.published_at is None
    assert income.endpoint == BASE_ROUTE + "/fundamental/income"
    assert income.retrieved_at.tzinfo == UTC
    assert income.query == (("limit", "5"), ("period", "annual"), ("provider", "fmp"), ("symbol", "EXM.DE"))
    assert income.response_digest == sha256(responses["/fundamental/income"]).hexdigest()
    assert by_metric["revenue"].value == Decimal(9007199254740993)
    assert by_metric["basic_earnings_per_share"].unit == "currency_per_share"
    assert by_metric["accounts_payable"].original_label == "accountPayables"
    assert "ebit" not in by_metric
    assert {row.statement for row in bundle.provider_facts if row.period_end == date(2022, 12, 31)} == {"balance_sheet"}

    price, comparison = bundle.issuer_market_values(LISTING.entity_id)
    assert (price.metric_id, price.currency, price.unit) == ("closing_price.ordinary", "EUR", "currency_per_share")
    assert price.value == Decimal("1.1234567890123456789")
    assert price.published_at is None
    assert (price.quantity, comparison.quantity) == ("rate", "stock")
    assert price.report_type is None
    assert price.period_end == CUTOFF.observation_date
    assert comparison.metric_id == "provider_market_capitalization"
    assert comparison.value == Decimal(500)

    expected_query = {"provider": "fmp", "symbol": "EXM.DE"}
    assert calls[:4] == [
        ("/profile", expected_query),
        *((route, expected_query | {"period": "annual", "limit": "5"}) for route in (
            "/fundamental/income", "/fundamental/balance", "/fundamental/cash",
        )),
    ]
    assert calls[4][1]["start_date"] == "2026-03-24"
    assert calls[4][1]["end_date"] == "2026-03-31"
    listing = bundle.listing(LISTING.listing_id)
    assert all(item.status == "ready" for item in listing.readiness)
    assert listing.fiscal_year_end == date(2025, 12, 31)
    assert listing.latest_report_id == "annual.2025-12-31"
    assert bundle.cutoff_for(LISTING.listing_id) == CUTOFF
    assert bundle.decision_basis == "retained_capture"
    assert EvidenceBundle.model_validate_json(bundle.model_dump_json()) == bundle


def test_missing_gap_and_opening_balance_stay_visible():
    reports = sample_responses()
    reports["/fundamental/income"] = envelope(statement_rows("revenue", (DATES[0], DATES[2], DATES[3])))
    reports["/fundamental/balance"] = envelope(statement_rows("inventory", DATES[1:]))
    reports["/fundamental/cash"] = LookupError("opaque remote body")
    reports["/price/historical"] = envelope([{"date": "2026-03-30", "close": 5}])

    bundle, _ = acquire(reports)

    readiness = {item.statement: item for item in bundle.listing(LISTING.listing_id).readiness}
    assert [readiness[name].status for name in ("income_statement", "balance_sheet", "cash_flow")] == [
        "partial", "partial", "missing",
    ]
    assert all(item.reason for item in readiness.values())
    assert {row.period_end.isoformat() for row in bundle.provider_facts if row.statement == "income_statement"} == {
        DATES[2], DATES[3],
    }
    assert not bundle.market_values(LISTING.listing_id)


def test_cash_flow_balances_keep_their_opening_and_closing_dates():
    responses = sample_responses()
    cash = statement_rows("net_income")
    cash[0].update(cash_at_beginning_of_period=800, cash_at_end_of_period=1000)
    responses["/fundamental/cash"] = envelope(cash)
    bundle, _ = acquire(responses)

    facts = {fact.metric_id: fact for fact in bundle.provider_facts if fact.report_id == "annual.2025-12-31"}
    opening = facts["cash_at_beginning_of_period"]
    closing = facts["cash_at_end_of_period"]
    assert (opening.period_kind, opening.period_start, opening.period_end, opening.value) == (
        "balance_date", None, date(2024, 12, 31), Decimal(800),
    )
    assert (closing.period_kind, closing.period_start, closing.period_end, closing.value) == (
        "balance_date", None, date(2025, 12, 31), Decimal(1000),
    )


@pytest.mark.parametrize("changes", [
    {"row_index": 40},
    {"coverage_status": "conflicting"},
    {"fiscal_year": 2024},
    {"fiscal_period": "Q4"},
    {"requested_frequency": "quarter"},
    {"period_end": "2024-12-31"},
    {"facts": ["unstructured"]},
])
def test_malformed_statement_provenance_fails_without_exposing_provider_content(changes):
    responses = sample_responses()
    route = "/fundamental/income"
    payload = loads(responses[route])
    meta = payload["extra"]["results_metadata"]["__qopenbb_financial__"]["statement_provenance"]
    meta["rows"][0].update(changes)
    responses[route] = dumps(payload).encode()

    with pytest.raises(AcquisitionError) as caught:
        acquire(responses)
    assert caught.value.code == "invalid_response"
    assert "unstructured" not in str(caught.value)


def test_each_share_class_gets_its_local_cutoff_price_without_fetching_statements_twice():
    calls = []
    responses = sample_responses()
    second = ListingSpec(
        listing_id="listing:preferred", entity_id=LISTING.entity_id, symbol="EXMP.DE",
        exchange=LISTING.exchange, share_class="preferred", session_timezone="Asia/Tokyo",
        accounting_standard="ifrs", reporting_currency="USD",
    )

    async def transport(url, query):
        route = url.removeprefix(ORIGIN + BASE_ROUTE)
        params = dict(query)
        calls.append((route, params))
        if params["symbol"] == second.symbol:
            if route == "/profile":
                return envelope([PROFILE | {"symbol": second.symbol}])
            return envelope([{"date": params["end_date"], "close": 12}])
        return responses[route]

    bundle = IssuerAcquisition(ORIGIN, transport=transport).acquire_bundle(
        (LISTING, second), CUTOFF, owner_id="example",
    )
    assert [query["symbol"] for route, query in calls if route == "/fundamental/balance"] == [LISTING.symbol]
    prices = {fact.share_class: fact for fact in bundle.issuer_market_values(LISTING.entity_id)}
    assert prices["ordinary"].period_end == CUTOFF.observation_date
    assert prices["preferred"].period_end == date(2026, 4, 1)
    assert prices["preferred"].value == Decimal(12)


@pytest.mark.parametrize(("sector", "industry"), [
    ("Financial Services", "Banks - Diversified"),
    ("Real Estate", "REIT - Diversified"),
    ("Services", "Insurance - Life"),
    ("Other", "Asset Management"),
])
def test_financial_issuers_fail_closed_before_statement_requests(sector, industry):
    calls = []

    async def transport(url, _query):
        calls.append(url)
        return envelope([PROFILE | {"sector": sector, "industry_category": industry}])

    with pytest.raises(IncompatibleIssuer) as caught:
        IssuerAcquisition(ORIGIN, transport=transport).acquire_bundle(
            (LISTING,), CUTOFF, owner_id="example",
        )
    assert (caught.value.sector, caught.value.industry) == (sector, industry)
    assert "industrial-company" in str(caught.value)
    assert calls == [ORIGIN + BASE_ROUTE + "/profile"]


@pytest.mark.parametrize("body", [
    b'{"provider":"fred","results":[]}',
    b'{"provider":"fmp","provider":"fmp","results":[]}',
    b'{"provider":"fmp","results":[{"fiscal_year":2025,"fiscal_year":"2025"}]}',
    b'{"provider":"fmp","results":[],"bad":NaN}',
    b'{"provider":"fmp","results":[],"bad":Infinity}',
    b'{"provider":"fmp","results":[],"bad":' + b"[" * 33 + b"0" + b"]" * 33 + b"}",
    b'{"provider":"fmp","results":[],"bad":' + b"1" * 129 + b"}",
    b" " * (2 * 1024 * 1024 + 1),
])
def test_invalid_response_uses_safe_typed_errors(body):
    with pytest.raises(AcquisitionError) as caught:
        acquire({"/profile": body})
    assert caught.value.code == "invalid_response"
    assert "bad" not in str(caught.value)


@pytest.mark.parametrize("with_cancel", [False, True])
def test_deadline_and_thread_cancellation_stop_a_stalled_transport(with_cancel):
    cancel = Event()
    cleaned = []

    async def stalled(_url, _query):
        if with_cancel:
            asyncio.get_running_loop().call_later(0.01, cancel.set)
        try:
            await asyncio.sleep(10)
        finally:
            cleaned.append(True)

    with pytest.raises(AcquisitionError) as caught:
        IssuerAcquisition(ORIGIN, transport=stalled).acquire_bundle(
            (LISTING,), CUTOFF, owner_id="example",
            deadline=monotonic() + (1 if with_cancel else 0.1), cancel=cancel,
        )
    assert caught.value.code == ("cancelled" if with_cancel else "timeout")
    assert cleaned == [True]
