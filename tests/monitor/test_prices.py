"""Synthetic OpenBB envelopes for bounded daily history acquisition."""

import asyncio
import json
from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from qopenbb_data.modeling.monitor import transport
from qopenbb_data.modeling.monitor.contracts import Window
from qopenbb_data.modeling.monitor.prices import closes
from qopenbb_data.modeling.monitor.registry import CORE, FMP

SPY = CORE["SPY"].candidate
WINDOW = Window(
    start=date(2026, 3, 2),
    end=date(2026, 3, 3),
    cutoff=datetime(2026, 3, 4, tzinfo=UTC),
    zone="UTC",
)
STAMP = "2026-03-04T00:00:00Z"


def reply(url, params, *, change=None):
    route = url.removeprefix("http://data-api:6900")
    search, profile, history = FMP.routes
    listing = {"symbol": "SPY", "currency": "USD", "name": SPY.issuer}
    rows = {
        search: [dict(listing, exchange="AMEX")],
        profile: [dict(listing, stock_exchange="AMEX", is_etf=True)],
        history: [
            {"date": "2026-03-03", "close": 0},
            {"date": "2026-03-02", "close": "exact"},
            {"date": "2026-03-02", "close": "exact"},
            {"date": "2026-02-27", "close": 55},
        ],
    }[route]
    meta = {
        "provider": "fmp",
        "dataset": route.removeprefix("/api/v1/"),
        "effective_query": {
            k: v for k, v in params.items() if k not in ("provider", "is_symbol")
        },
        "source": {"endpoint": "historical-price-eod/full"},
        "retrieved_at": STAMP,
        "point_in_time_safe": False,
        "bounds": {"returned_count": len(rows)},
        "fields": {
            "close": {
                "unit": "currency/share",
                "effective_frequency": "daily",
                "period_basis": "daily",
                "observation_date_field": "date",
                "scale": 1,
                "value_origin": "provider_observation",
            }
        },
    }
    if change:
        change(route, rows, meta)
    body = {
        "provider": "fmp",
        "results": rows,
        "extra": {"results_metadata": {"__qopenbb_financial__": meta}},
    }
    return json.dumps(body).replace('"exact"', "51.23456789012345678900").encode()


def run(monkeypatch, change=None):
    read = AsyncMock(side_effect=lambda *args: reply(*args, change=change))
    monkeypatch.setattr(transport, "_fetch", read)
    result = asyncio.run(closes(SPY, WINDOW, transport.Reader()))
    return result, read


def test_history(monkeypatch):
    result, read = run(monkeypatch)
    assert not result.failure
    params = read.call_args.args[1]
    assert params["start_date"] <= "2026-02-27"
    assert params["end_date"] == "2026-03-03"
    assert params["interval"] == "1d" and params["adjustment"] == "splits_only"
    prior, first, last = result.observations
    assert prior.observed == date(2026, 2, 27)
    assert first.amount == "51.23456789012345678900" and last.amount == "0"
    assert first.session == first.observed == WINDOW.start
    assert first.candidate == SPY and first.basis == "splits_only"
    assert first.acquired == WINDOW.cutoff and first.receipts == (result.receipt.key,)


@pytest.mark.parametrize(
    "field,value",
    [
        ("symbol", "OTHER"),
        ("currency", "EUR"),
        ("exchange", "NASDAQ"),
        ("close", True),
        ("close", "12"),
        ("close", None),
        ("adjustment", "dividends"),
        ("date", "2026-02-29"),
        ("date", "2026-02-28"),
        ("date", "2026-03-04"),
        ("interval", "1w"),
        ("revision", "unverified"),
        ("close", float("inf")),
    ],
)
def test_bad_row(monkeypatch, field, value):
    def mutate(route, rows, meta):
        if route == FMP.routes[-1]:
            rows[0][field] = value

    result, _ = run(monkeypatch, mutate)
    assert not result.observations and result.failure.instruments == (SPY.key,)


@pytest.mark.parametrize(
    "target", ["duplicate", "basis", "unit", "provider", "time", "ambiguous", "venue"]
)
def test_conflicting_evidence(monkeypatch, target):
    def mutate(route, rows, meta):
        if target == "provider":
            meta["provider"] = "other"
        if route == FMP.routes[0] and target == "ambiguous":
            rows.append(dict(rows[0], exchange="NASDAQ"))
            meta["bounds"]["returned_count"] += 1
        if route == FMP.routes[1] and target == "venue":
            rows[0]["stock_exchange"] = "NYSE"
        if route != FMP.routes[-1]:
            return
        if target == "duplicate":
            rows[2]["close"] = 6
        if target == "basis":
            meta["effective_query"]["adjustment"] = "dividends"
        if target == "unit":
            meta["fields"]["close"]["scale"] = 100
        if target == "time":
            meta["retrieved_at"] = "2099-01-01T00:00:00Z"

    result, _ = run(monkeypatch, mutate)
    assert not result.observations and result.failure.scope == "history"


def test_restricted_routes(monkeypatch):
    read = AsyncMock()
    monkeypatch.setattr(transport, "_fetch", read)
    reader = transport.Reader()
    for path in ("https://example.com", FMP.routes[1]):
        with pytest.raises(ValueError):
            asyncio.run(
                reader(path, {"provider": "fmp", "symbol": "SPY", "url": "secret"})
            )
    read.assert_not_called()


@pytest.mark.parametrize(
    "error,code",
    [(TimeoutError("secret"), "timeout"), (PermissionError("secret"), "entitlement")],
)
def test_safe_status(monkeypatch, error, code):
    monkeypatch.setattr(transport, "_fetch", AsyncMock(side_effect=error))
    failure = asyncio.run(closes(SPY, WINDOW, transport.Reader())).failure
    assert failure.code == code and "secret" not in repr(failure)


def test_provider_budget(monkeypatch):
    until = datetime.now(UTC) + timedelta(seconds=30)
    read = AsyncMock(side_effect=transport.ReadError("throttling", until))
    monkeypatch.setattr(transport, "_fetch", read)

    async def parallel():
        reader = transport.Reader()
        return await asyncio.gather(*(closes(SPY, WINDOW, reader) for _ in range(5)))

    for result in asyncio.run(parallel()):
        assert result.failure.retry_at == until and result.failure.retryable
    assert read.await_count == 1


def test_transformed_close(monkeypatch):
    def mutate(route, rows, meta):
        meta["transformations"] = [{"affected_fields": ["close"]}]

    result, _ = run(monkeypatch, mutate)
    assert result.failure.code == "invalid_response"


def test_invalid_origin(monkeypatch):
    monkeypatch.setenv("QOPENBB_MODEL_DATA_ORIGIN", "https://a:b@example.com")
    with pytest.raises(ValueError):
        transport.Reader()


def test_retry_dates():
    now = datetime.now(UTC)
    assert transport._retry("42") >= now + timedelta(seconds=42)
    assert transport._retry("Wed, 04 Mar 2026 00:00:00 GMT") == WINDOW.cutoff
    assert transport._retry("invalid") is None


@pytest.mark.parametrize(
    "section, value",
    [
        ("fields", {"close": None}),
        ("fields", {"close": []}),
        ("fields", None),
        ("bounds", None),
        ("bounds", []),
        ("source", None),
        ("transformations", [None]),
        ("effective_query", None),
    ],
)
def test_malformed_history_metadata_is_scoped(monkeypatch, section, value):
    def mutate(route, rows, meta):
        if route == FMP.routes[-1]:
            meta[section] = value

    result, _ = run(monkeypatch, mutate)
    assert not result.observations and result.receipt is None
    assert result.failure.instruments == (SPY.key,)
    assert result.failure.scope == "history"
    assert result.failure.code == "invalid_response"
