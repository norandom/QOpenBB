"""Count verified source acquisitions through a single signed monitor gateway."""

import asyncio
import json
from datetime import date, timedelta

import pytest
from qopenbb_data.modeling.monitor import contracts as api
from qopenbb_data.modeling.monitor import transport
from qopenbb_data.modeling.monitor.gateway import Gateway
from qopenbb_data.modeling.monitor.registry import CORE, FMP
from qopenbb_data.modeling.service.ports import Principal

from tests.monitor import test_economics, test_prices
from tests.monitor.test_gateway import request

USER = Principal(subject="alice", monitor_scope="a" * 64)


@pytest.fixture
def feed(monkeypatch):
    monkeypatch.setenv("QOPENBB_MONITOR_PROVIDERS", "fred,fmp")
    monkeypatch.setenv("QOPENBB_MONITOR_ENTITLEMENTS", '{"alice":["fred","fmp"]}')
    monkeypatch.setenv("QOPENBB_MONITOR_REDISTRIBUTION", '{"alice":["fred","fmp"]}')
    monkeypatch.delenv("QOPENBB_MONITOR_REUSE_PROVIDERS", raising=False)
    state = {"calls": [], "absent": set(), "value": 2, "stamp": "2026-12-11T00:00:00Z"}

    async def fetch(url, params):
        state["calls"].append(url.split("/api/v1/")[1])
        if params["provider"] == "fmp":

            def populate(route, rows, meta):
                meta["retrieved_at"] = state["stamp"]
                if route == FMP.routes[-1]:
                    rows[:] = [
                        {"date": d, "close": v}
                        for d, v in days(params)
                        if v is not None
                    ]
                    meta["bounds"]["returned_count"] = len(rows)

            return test_prices.reply(url, params, change=populate)
        data = test_economics.payload(CORE[params["symbol"]], list(days(params)))
        meta = data["extra"]["results_metadata"]["__qopenbb_financial__"]
        meta["retrieved_at"] = state["stamp"]
        meta["effective_query"].update(
            observation_start=params["start_date"], observation_end=params["end_date"]
        )
        return json.dumps(data).encode()

    def days(params):
        start, end = [date.fromisoformat(params[k]) for k in ("start_date", "end_date")]
        for n in range((end - start).days + 1):
            day = start + timedelta(days=n)
            if day.weekday() < 5 and day not in state["absent"]:
                yield (
                    day.isoformat(),
                    None if day == date(2026, 11, 26) else state["value"] + day.day,
                )

    monkeypatch.setattr(transport, "_fetch", fetch)
    return state


@pytest.mark.parametrize(
    "role,symbol,calls", [("macro", "DFII10", 1), ("equities", "SPY", 3)]
)
def test_exact_and_containing_reuse(feed, role, symbol, calls):
    gateway = Gateway(transport.Reader())
    req = request(role, symbol, window=test_economics.WINDOW, scope="history")
    first = asyncio.run(gateway.evaluate(req, USER))
    assert first.observations and len(feed["calls"]) == calls
    feed["stamp"] = "2026-12-11T01:00:00Z"
    same = asyncio.run(gateway.evaluate(req.model_copy(update={"generation": 2}), USER))
    assert same.revision == first.revision and same.receipts == first.receipts
    assert same.observations == first.observations and len(feed["calls"]) == calls
    window = req.window.model_copy(
        update={"start": date(2026, 12, 8), "end": date(2026, 12, 9)}
    )
    narrow = req.model_copy(update={"window": window})
    sub = asyncio.run(gateway.evaluate(narrow, USER))
    assert len(feed["calls"]) == calls and sub.receipts == first.receipts
    assert sub.observations and all(r.observed <= window.end for r in sub.observations)
    assert all(f.code != "after_window" for f in sub.failures)
    direct = asyncio.run(gateway.evaluate(narrow, Principal(subject="alice")))
    assert len(feed["calls"]) == 2 * calls and direct.revision == sub.revision


def test_partial_history_retries_including_missing_previous_anchor(feed):
    gateway = Gateway(transport.Reader())
    req = request("equities", "SPY", window=test_economics.WINDOW)
    window = req.window.model_copy(update={"start": req.window.end})
    req = req.model_copy(update={"window": window})
    feed["absent"].add(date(2026, 12, 9))
    first = asyncio.run(gateway.evaluate(req, USER))
    assert any(f.code == "missing_data" for f in first.failures)
    feed["absent"].clear()
    second = asyncio.run(gateway.evaluate(req, USER))
    assert len(feed["calls"]) == 6 and second.revision != first.revision


def test_cutoff_session_terms_and_export(feed, monkeypatch):
    gateway = Gateway(transport.Reader())
    req = request("macro", "DFII10", scope="history")
    first = asyncio.run(gateway.evaluate(req, USER))
    asyncio.run(
        gateway.evaluate(req, USER.model_copy(update={"monitor_scope": "b" * 64}))
    )
    window = req.window.model_copy(
        update={"cutoff": req.window.cutoff + timedelta(hours=1)}
    )
    asyncio.run(gateway.evaluate(req.model_copy(update={"window": window}), USER))
    assert len(feed["calls"]) == 3
    feed["value"] += 1
    payload = api.Export(
        request=req, scope=req.scope, scale="native", expected_revision=first.revision
    )
    assert asyncio.run(gateway.export(payload, USER)).failure.code == "revision_changed"
    assert len(feed["calls"]) == 4
    replacement = asyncio.run(gateway.evaluate(req, USER))
    assert replacement.revision != first.revision and len(feed["calls"]) == 5
    monkeypatch.setenv("QOPENBB_MONITOR_REUSE_PROVIDERS", "")
    for _ in range(2):
        asyncio.run(gateway.evaluate(req, USER))
    assert len(feed["calls"]) == 7
    monkeypatch.setenv("QOPENBB_MONITOR_REDISTRIBUTION", "{}")
    assert asyncio.run(gateway.export(payload, USER)).failure.code == "entitlement"
    assert len(feed["calls"]) == 7


def test_containing_without_previous_session_acquires_again(feed):
    # The wider multi-day result is complete even when the session before its
    # first mark was absent. The single-day chart needs that additional close.
    gateway = Gateway(transport.Reader())
    req = request("equities", "SPY", window=test_economics.WINDOW)
    feed["absent"].add(date(2026, 12, 3))
    first = asyncio.run(gateway.evaluate(req, USER))
    assert not any(f.code == "missing_data" for f in first.failures)
    window = req.window.model_copy(update={"end": req.window.start})
    feed["absent"].clear()
    one = asyncio.run(gateway.evaluate(req.model_copy(update={"window": window}), USER))
    assert len(feed["calls"]) == 6 and one.receipts != first.receipts
    assert {r.observed for r in one.observations} == {
        req.window.start,
        date(2026, 12, 3),
    }


def test_dynamic_stock_key_coalesces_all_five_calls_and_rechecks_after_refresh(
    feed, monkeypatch
):
    from qopenbb_data.modeling.monitor import sources

    from tests.monitor import test_sources

    identity = {"share_class": "A"}
    search, profile = test_sources.SEARCH, test_sources.PROFILE
    listing = sources._match(search | identity, profile | identity)

    original = transport._fetch

    async def stock(url, params):
        if url.endswith("/historical"):
            return await original(url, params)

        def metadata(route, rows, meta):
            rows[:] = [(search if route == FMP.routes[0] else profile) | identity]

        feed["calls"].append(url.split("/api/v1/")[1])
        return test_prices.reply(url, params, change=metadata)

    monkeypatch.setattr(transport, "_fetch", stock)
    gateway = Gateway(transport.Reader())
    req = request(
        "equities",
        "SPY",
        window=test_economics.WINDOW,
        members=(listing.key,),
        active=(listing.key,),
        selected=listing.key,
    )

    async def concurrent():
        return await asyncio.gather(
            gateway.evaluate(req, USER), gateway.evaluate(req, USER)
        )

    first, second = asyncio.run(concurrent())
    assert first.observations and first.receipts == second.receipts
    assert len(feed["calls"]) == 5
    assert asyncio.run(gateway.evaluate(req, USER)).revision == first.revision
    assert len(feed["calls"]) == 5
    identity["share_class"] = "B"
    changed = asyncio.run(gateway.evaluate(req, USER, refresh=True))
    assert (
        changed.failures[0].code == "unresolved_identity" and not changed.observations
    )
    retry = asyncio.run(gateway.evaluate(req, USER))
    assert not retry.observations and len(feed["calls"]) == 9


def test_revoke_during_acquisition_and_restore(feed, monkeypatch):
    gateway = Gateway(transport.Reader())
    req = request("macro", "DFII10")
    original = transport._fetch

    async def revoke(*args):
        monkeypatch.setenv("QOPENBB_MONITOR_ENTITLEMENTS", "{}")
        return await original(*args)

    monkeypatch.setattr(transport, "_fetch", revoke)
    denied = asyncio.run(gateway.evaluate(req, USER))
    assert not denied.observations and not denied.receipts
    assert denied.failures[0].code == "entitlement"
    monkeypatch.setenv("QOPENBB_MONITOR_ENTITLEMENTS", '{"alice":["fred","fmp"]}')
    monkeypatch.setattr(transport, "_fetch", original)
    assert asyncio.run(gateway.evaluate(req, USER)).observations
    assert len(feed["calls"]) == 2


@pytest.mark.parametrize(
    "changed", [{"notice": "Updated attribution."}, {"basis": "revised native basis"}]
)
def test_changed_registered_source_requires_acquisition(feed, monkeypatch, changed):
    from qopenbb_data.modeling.monitor import acquisition, economics

    gateway = Gateway(transport.Reader())
    req = request("macro", "DFII10")
    first = asyncio.run(gateway.evaluate(req, USER))
    updated = CORE["DFII10"].model_copy(update=changed)
    for module in (acquisition, economics):
        monkeypatch.setattr(module, "CORE", dict(CORE, DFII10=updated))
    new = asyncio.run(gateway.evaluate(req, USER))
    assert len(feed["calls"]) == 2 and new.revision != first.revision


def test_warm_member_superseded_while_other_member_loads(feed, monkeypatch):
    gateway = Gateway(transport.Reader())
    req = request("macro", "DFII10")
    combined = request("macro", "DFII10", "T10YIE")
    original = transport._fetch

    async def scenario():
        started, release = asyncio.Event(), asyncio.Event()

        async def hold(url, params):
            if params["symbol"] == "T10YIE":
                started.set()
                await release.wait()
            return await original(url, params)

        await gateway.evaluate(req, USER)
        monkeypatch.setattr(transport, "_fetch", hold)
        old = asyncio.create_task(gateway.evaluate(combined, USER))
        await started.wait()
        fresh = asyncio.create_task(gateway.evaluate(req, USER, refresh=True))
        # Wait until the refresh generation is allocated, before the held reader
        # releases its per-provider transport slot.
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        release.set()
        return await asyncio.gather(old, fresh)

    old, fresh = asyncio.run(scenario())
    assert any(f.code == "superseded" and f.retryable for f in old.failures)
    assert {r.field for r in old.observations} == {"T10YIE"}
    assert {r.field for r in fresh.observations} == {"DFII10"}


def test_corrected_wider_observation_retires_only_conflicting_ranges(feed):
    gateway = Gateway(transport.Reader())
    wide = request("macro", "DFII10")
    window = wide.window.model_copy(
        update={"start": date(2026, 12, 8), "end": date(2026, 12, 9)}
    )
    narrow = wide.model_copy(update={"window": window})
    prior = asyncio.run(gateway.evaluate(narrow, USER))
    feed["value"] += 1
    revised = asyncio.run(gateway.evaluate(wide, USER))
    current = asyncio.run(gateway.evaluate(narrow, USER))
    assert len(feed["calls"]) == 2
    assert current.receipts == revised.receipts and current.revision != prior.revision
    assert (
        next(row.amount for row in current.observations if row.observed == window.end)
        == "12"
    )


@pytest.mark.parametrize("changes", [False, True])
def test_late_overlapping_acquisition_checks_newer_evidence(feed, changes):
    from qopenbb_data.modeling.monitor import acquisition

    gateway = Gateway(transport.Reader())
    wide = request("macro", "DFII10")
    window = wide.window.model_copy(
        update={"start": date(2026, 12, 8), "end": date(2026, 12, 9)}
    )
    narrow = wide.model_copy(update={"window": window})

    async def scenario():
        started, release = asyncio.Event(), asyncio.Event()

        async def hold(item, requested, grants, reader):
            read = await acquisition._acquire(item, requested, grants, reader)
            if requested.window == window:
                started.set()
                await release.wait()
            return read

        from unittest.mock import patch

        with patch("qopenbb_data.modeling.monitor.acquisition_reuse._acquire", hold):
            pending = asyncio.create_task(gateway.evaluate(narrow, USER))
            await started.wait()
            feed["value"] += int(changes)
            latest = await gateway.evaluate(wide, USER)
            release.set()
            late = await pending
            warm = await gateway.evaluate(narrow, USER)
            return late, latest, warm

    late, latest, warm = asyncio.run(scenario())
    assert len(feed["calls"]) == 2
    if changes:
        assert not late.observations and any(
            f.code == "superseded" for f in late.failures
        )
        assert warm.receipts == latest.receipts
    else:
        assert late.observations == warm.observations and late.receipts == warm.receipts


def test_partial_wider_read_retires_confirmed_correction_without_covering_gap(feed):
    gateway = Gateway(transport.Reader())
    wide = request("macro", "DFII10")
    window = wide.window.model_copy(
        update={"start": date(2026, 12, 8), "end": date(2026, 12, 9)}
    )
    narrow = wide.model_copy(update={"window": window})
    prior = asyncio.run(gateway.evaluate(narrow, USER))
    feed["value"] += 1
    feed["absent"].add(wide.window.end)
    partial = asyncio.run(gateway.evaluate(wide, USER))
    assert any(f.code == "missing_data" for f in partial.failures)
    current = asyncio.run(gateway.evaluate(narrow, USER))
    assert len(feed["calls"]) == 3 and current.revision != prior.revision
