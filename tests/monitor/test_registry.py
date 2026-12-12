"""Cross-check packaged monitor policy against the installed and reviewed inventories."""

import json
from datetime import date, time
from pathlib import Path

import pytest
from qopenbb_data.modeling.monitor import registry as reg
from qopenbb_data.modeling.monitor.evidence import Listing, Missing

ROOT = Path(__file__).resolve().parents[2]
COVERAGE = json.loads((ROOT / "docs/reference/cross-asset-inputs.json").read_text())


def test_installed_operations_and_independent_budgets():
    installed = json.loads((ROOT / "contracts/datasets.json").read_text())["datasets"]
    assert {
        (feed.provider, path) for feed in reg.FEEDS.values() for path in feed.routes
    } == {
        (row["provider"], row["path"])
        for row in installed
        if row["id"] in {"company-search", "company-profile", "daily-prices", "gdp"}
    }
    assert [reg.FMP.cost(route) for route in reg.FMP.routes] == [1, 1, 1]
    assert reg.FRED.cost("/api/v1/economy/fred_series") == 2
    with pytest.raises(ValueError):
        reg.FMP.cost("/api/v1/economy/fred_series")
    assert reg.FMP.max_years == 5
    assert reg.FRED.max_rows == 100_000
    for feed in (reg.FMP, reg.FRED):
        assert feed.max_symbols == 1
        assert not feed.scheduled_refresh_budget_known
        assert isinstance(feed.requests_per_minute, Missing)
        assert isinstance(feed.entitlement, Missing)
        assert isinstance(feed.delay_seconds, Missing)


def test_registered_evidence_matches_coverage():
    assert set(reg.CORE) == {row["id"] for row in COVERAGE["inputs"]}
    assert reg.FRED_NOTICE == COVERAGE["notice"].split('"')[1]
    for row in COVERAGE["inputs"]:
        source = reg.CORE[row["id"]]
        identity = row["identity"]
        assert source.candidate.identifier == row["id"]
        assert source.candidate.provider == row["provider"]
        assert source.feed.routes[-1] == row["route"]
        assert isinstance(source.redistribution, Missing)
        assert isinstance(source.vintage, Missing)
        if row["provider"] == "fred":
            assert source.institution == row["display_status"]["source_institution"]
            assert source.rights == row["display_status"]["rights_label"]
            assert source.notice == reg.FRED_NOTICE
            assert source.unit == identity["units"]
            assert source.cadence == identity["frequency"]
            assert source.seasonal_adjustment == identity["seasonal_adjustment"]
            assert source.field == row["id"]
        else:
            assert source.candidate.issuer == identity["name"]
            assert source.candidate.exchange == "NYSE_ARCA"
            assert source.candidate.instrument_type == "fund"
            assert source.basis == row["price_basis"]["adjustment"]
            assert source.field == "close"
            assert source.permitted_uses == ()


def test_commodity_classification():
    assert isinstance(reg.CORE["DCOILWTICO"].candidate.classification, Missing)
    assert reg.CORE["DHHNGSP"].candidate.convention == "spot"
    assert reg.CORE["DBC"].candidate.exposure == "futures"
    assert reg.CORE["GLD"].candidate.exposure == "bullion"


def test_stock_policy_requires_server_resolved_listing():
    stock = Listing(
        kind="listing",
        provider="fmp",
        key="fmp:NASDAQ:MSFT:USD:common",
        ticker="MSFT",
        identifier="MSFT",
        issuer="Microsoft",
        exchange="NASDAQ",
        currency="USD",
        instrument_type="stock",
        share_class="common",
        exposure=Missing(reason="stock"),
    )
    assert reg.stock_source(stock).calendar == "NASDAQ"
    assert isinstance(
        reg.stock_source(stock.model_copy(update={"exchange": "OTHER"})).calendar,
        Missing,
    )
    for change in (
        {"provider": "other"},
        {"share_class": Missing(reason="unknown")},
        {"instrument_type": "index"},
    ):
        with pytest.raises(ValueError):
            reg.stock_source(stock.model_copy(update=change))


@pytest.mark.parametrize("venue", ["NYSE_ARCA", "NASDAQ"])
def test_bounded_sessions(venue):
    calendar = reg.calendar_for(venue, date(2026, 1, 1), date(2026, 12, 31))
    assert calendar.zone == "America/New_York"
    assert len(calendar.sessions) == 251
    assert date(2026, 4, 3) in calendar.holidays
    assert date(2026, 4, 4) not in calendar.sessions
    assert isinstance(calendar.delay_seconds, Missing)
    assert reg.session_close(calendar, date(2026, 11, 27)) == time(13)
    assert reg.session_close(calendar, date(2026, 12, 24)) == time(13)
    assert reg.session_close(calendar, date(2026, 11, 25)) == time(16)
    assert isinstance(reg.session_close(calendar, date(2026, 11, 26)), Missing)
    assert isinstance(
        reg.calendar_for(venue, date(2025, 12, 31), date(2026, 2, 1)), Missing
    )
    assert isinstance(
        reg.calendar_for(venue, date(2026, 12, 1), date(2027, 1, 1)), Missing
    )


def test_weekly_periods_are_distinct_from_publication():
    for key in ("STLFSI4", "NFCI"):
        source = reg.CORE[key]
        calendar = reg.calendar_for(
            source.calendar, date(2026, 1, 1), date(2026, 12, 31)
        )
        assert len(calendar.sessions) == 52
        assert all(day.weekday() == 4 for day in calendar.sessions)
        assert date(2026, 4, 3) in calendar.sessions
        assert isinstance(reg.session_close(calendar, date(2026, 4, 3)), Missing)
    assert "08:30" in reg.CORE["NFCI"].release
    assert isinstance(reg.CORE["STLFSI4"].release, Missing)
    assert isinstance(
        reg.calendar_for("UNKNOWN", date(2026, 1, 1), date(2026, 1, 2)), Missing
    )


def test_h15_date_headings_do_not_imply_other_treasury_sessions():
    source = reg.CORE["DFII10"]
    schedule = reg.calendar_for(source.calendar, date(2026, 12, 4), date(2026, 12, 10))
    assert schedule.sessions == tuple(date(2026, 12, d) for d in (4, 7, 8, 9, 10))
    assert "16:15" in source.release
    assert isinstance(schedule.delay_seconds, Missing)
    assert isinstance(
        reg.calendar_for(source.calendar, date(2026, 12, 4), date(2026, 12, 11)),
        Missing,
    )
    assert isinstance(reg.CORE["T10YIE"].calendar, Missing)


def test_unreported_class_requires_key_bound_to_listing():
    key = "fmp:NASDAQ:EX:USD:identified:" + "a" * 64
    stock = Listing(
        kind="listing",
        provider="fmp",
        key=key,
        ticker="EX",
        identifier="EX",
        issuer="Example",
        exchange="NASDAQ",
        currency="USD",
        instrument_type="stock",
        share_class=Missing(reason="Not reported"),
        exposure=Missing(reason="stock"),
    )
    assert reg.stock_source(stock).candidate == stock
    for change in (
        {"key": key[:-1]},
        {"exchange": "NYSE"},
        {"currency": "CAD"},
        {"ticker": "OTHER", "identifier": "OTHER"},
    ):
        with pytest.raises(ValueError):
            reg.stock_source(stock.model_copy(update=change))
