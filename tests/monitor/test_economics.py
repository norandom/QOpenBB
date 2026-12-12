"""Synthetic FRED responses exercise native units, gaps and evidence boundaries."""

import asyncio
import json
from datetime import date

import pytest
from qopenbb_data.modeling.monitor import transport
from qopenbb_data.modeling.monitor.contracts import Window
from qopenbb_data.modeling.monitor.economics import native
from qopenbb_data.modeling.monitor.evidence import Missing
from qopenbb_data.modeling.monitor.registry import CORE, FRED, FRED_NOTICE

WINDOW = Window(
    start=date(2026, 12, 4),
    end=date(2026, 12, 10),
    cutoff="2026-12-11T00:00:00Z",
    zone="UTC",
)


def payload(source, rows):
    symbol = source.field
    query = {
        "series_id": symbol,
        "symbol": symbol,
        "observation_start": "2026-11-20",
        "observation_end": "2026-12-10",
        "limit": 100000,
        "use_cache": False,
        "aggregation_method": "eop",
    }
    series = {
        "units": source.unit,
        "frequency": source.cadence,
        "seasonal_adjustment": source.seasonal_adjustment,
    }
    field = {
        "source": "fred",
        "unit": source.unit,
        "source_unit": source.unit,
        "effective_frequency": source.cadence,
        "source_frequency": source.cadence,
        "seasonal_adjustment": source.seasonal_adjustment,
        "value_origin": "provider_observation",
        "observation_date_field": "date",
        "scale": None,
        "requested_transform": None,
        "aggregation": None,
    }
    meta = {
        "provider": "fred",
        "dataset": "economy.fred_series",
        "source": {"endpoint": "series/observations"},
        "effective_query": query,
        "fields": {symbol: field},
        "bounds": {"returned_count": len(rows)},
        "transformations": [],
        "point_in_time_safe": False,
        "observation_date_field": "date",
        "retrieved_at": "2026-12-11T00:00:00Z",
        "observation_provenance": {
            symbol: {"2026-12-04": {"realtime_start": "2026-12-11"}}
        },
    }
    return {
        "provider": "fred",
        "results": [{"date": day, symbol: value} for day, value in rows],
        "extra": {"results_metadata": {symbol: series, "__qopenbb_financial__": meta}},
    }


def read(monkeypatch, symbol, data, **kwargs):
    async def fetch(url, params):
        assert url.endswith("/api/v1/economy/fred_series")
        assert params == {
            "provider": "fred",
            "symbol": symbol,
            "start_date": "2026-11-20",
            "end_date": "2026-12-10",
            "use_cache": False,
        }
        if isinstance(data, Exception):
            raise data
        return json.dumps(data).replace('"exact"', "-0.12345678912345678900").encode()

    monkeypatch.setattr(transport, "_fetch", fetch)
    return asyncio.run(
        native(CORE[symbol].candidate, WINDOW, transport.Reader(), **kwargs)
    )


@pytest.mark.parametrize("symbol", [k for k, v in CORE.items() if v.feed == FRED])
def test_native_evidence(monkeypatch, symbol):
    source = CORE[symbol]
    data = payload(
        source, [("2026-12-04", "exact"), ("2026-11-27", None), ("2026-11-20", 0)]
    )
    result = read(monkeypatch, symbol, data)
    assert result.failure is None
    assert result.source.notice == FRED_NOTICE
    assert result.source.seasonal_adjustment == "Not Seasonally Adjusted"
    assert result.missing_dates == (date(2026, 11, 27),)
    prior, latest = result.observations
    assert prior.amount == "0" and prior.observed == date(2026, 11, 20)
    assert latest.observed == WINDOW.start
    assert latest.amount == "-0.12345678912345678900"
    assert latest.candidate == source.candidate
    assert latest.unit == source.unit and latest.currency == source.currency
    assert latest.cadence == source.cadence and latest.field == symbol
    assert latest.institution == source.institution
    assert latest.receipts == (result.receipt.key,)
    assert latest.acquired == result.receipt.acquired
    assert isinstance(latest.published, Missing) and isinstance(latest.vintage, Missing)


@pytest.mark.parametrize(
    "section,key,value",
    [
        ("query", "series_id", "NFCI"),
        ("query", "units", "chg"),
        ("query", "use_cache", True),
        ("field", "unit", "Percent"),
        ("field", "source_frequency", "Daily"),
        ("field", "effective_frequency", "Daily"),
        ("field", "requested_transform", "chg"),
        ("field", "seasonal_adjustment", "SA"),
        ("field", "scale", 100),
        ("series", "units", "Percent"),
        ("series", "institution", "other"),
        ("field", "revision", "other"),
        ("field", "currency", "EUR"),
        ("meta", "dataset", "other"),
        ("meta", "transformations", ["chg"]),
        ("row", "date", "2026-12-03"),
        ("row", "date", "2026-11-13"),
        ("row", "NFCI", 1),
        ("row", "STLFSI4", False),
        ("row", "STLFSI4", "1.2"),
        ("row", "revision", "different"),
    ],
)
def test_mismatched_response(monkeypatch, section, key, value):
    data = payload(CORE["STLFSI4"], [("2026-12-04", 1)])
    info = data["extra"]["results_metadata"]
    meta = info["__qopenbb_financial__"]
    sections = {
        "meta": meta,
        "query": meta["effective_query"],
        "field": meta["fields"]["STLFSI4"],
        "series": info["STLFSI4"],
        "row": data["results"][0],
    }
    sections[section][key] = value
    result = read(monkeypatch, "STLFSI4", data)
    assert result.failure.code == "invalid_response"
    assert result.failure.instruments == ("fred:STLFSI4",)
    assert not result.observations


@pytest.mark.parametrize(
    "values,code",
    [
        ([], "missing_data"),
        ([None], "missing_data"),
        (["."], "missing_data"),
        ([1, 2], "conflicting_data"),
        ([None, 1], "conflicting_data"),
        ([1, 1], None),
    ],
)
def test_duplicates_and_empty(monkeypatch, values, code):
    data = payload(CORE["DFII10"], [("2026-12-04", v) for v in values])
    result = read(monkeypatch, "DFII10", data)
    if code:
        assert result.failure.code == code
    else:
        assert len(result.observations) == 1


def test_reserve_both_calls_before_io(monkeypatch):
    async def forbidden(*args):
        pytest.fail("No budget for both metadata and observations")

    monkeypatch.setattr(transport, "_fetch", forbidden)
    result = asyncio.run(
        native(CORE["NFCI"].candidate, WINDOW, transport.Reader(), budget=1)
    )
    assert result.failure.code == "throttling"


def test_retain_retry(monkeypatch):
    result = read(monkeypatch, "NFCI", transport.ReadError("throttling", WINDOW.cutoff))
    assert result.failure.retry_at == WINDOW.cutoff
    assert result.failure.retryable
