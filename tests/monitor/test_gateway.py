"""Reconcile synthetic OpenBB envelopes through the installed gateway and both checkers."""

import asyncio
import json
from dataclasses import replace
from fractions import Fraction

import pytest
from qopenbb_data.modeling.monitor import changes, transport
from qopenbb_data.modeling.monitor.contracts import (
    GUIDE_SHA256,
    Query,
    Request,
    Snapshot,
)
from qopenbb_data.modeling.monitor.gateway import Gateway
from qopenbb_data.modeling.monitor.registry import CORE, FMP
from qopenbb_data.modeling.service.ports import Principal

from tests.monitor import test_economics, test_prices

PIN = {"schema_version": "monitor-v1", "guide_sha256": GUIDE_SHA256}
USER = Principal(subject="alice")


def request(role, *symbols, **kwargs):
    members = tuple(CORE[s].candidate.key for s in symbols)
    options = {
        "members": members,
        "active": members,
        "selected": members[0],
        "comparison": None,
        "horizon": "window",
        "currency_mode": "same_currency",
        "role": role,
        "window": test_prices.WINDOW if role == "equities" else test_economics.WINDOW,
        "generation": 1,
        "scope": "monitor",
        "method_version": "v1",
    }
    return Request(**PIN, **(options | kwargs))


def evaluate(req):
    result = asyncio.run(Gateway(transport.Reader()).evaluate(req, USER))
    assert result == Snapshot.model_validate_json(result.model_dump_json())
    assert len({f.mark for f in result.findings}) == len(result.findings)
    return result


@pytest.fixture(autouse=True)
def authorized(monkeypatch):
    monkeypatch.setenv("QOPENBB_MONITOR_PROVIDERS", "fred,fmp")
    monkeypatch.setenv("QOPENBB_MONITOR_ENTITLEMENTS", '{"alice":["fred","fmp"]}')


@pytest.mark.parametrize(
    "env,value",
    [
        ("PROVIDERS", "fmp"),
        ("ENTITLEMENTS", '{"bob":["fred"]}'),
        ("ENTITLEMENTS", '{"alice":"fred"}'),
        ("ENTITLEMENTS", "invalid"),
    ],
)
def test_denied_without_both_grants(monkeypatch, env, value):
    monkeypatch.setenv("QOPENBB_MONITOR_" + env, value)
    monkeypatch.setattr(transport, "_fetch", lambda *a: pytest.fail("unentitled read"))
    result = evaluate(request("macro", "DFII10"))
    assert not result.observations and result.failures[0].code == "entitlement"
    query = Query(**PIN, role="macro", text="DFII10", limit=1)
    assert not asyncio.run(Gateway(transport.Reader()).resolve(query, USER)).candidates


@pytest.fixture
def fred(monkeypatch):
    state = {"stamp": "2026-12-11T00:00:00Z", "end": 2.12}

    async def fetch(url, params):
        symbol = params["symbol"]
        if symbol == "NFCI":
            raise transport.ReadError("timeout")
        data = test_economics.payload(
            CORE[symbol],
            [("2026-12-04", 2.05), ("2026-12-09", 2.13), ("2026-12-10", state["end"])],
        )
        data["extra"]["results_metadata"]["__qopenbb_financial__"]["retrieved_at"] = (
            state["stamp"]
        )
        return json.dumps(data).encode()

    monkeypatch.setattr(transport, "_fetch", fetch)
    return state


def test_reacquisition_revision_and_partial_failure(fred):
    req = request("macro", "DFII10", "NFCI")
    first = evaluate(req)
    assert {
        f.mark.measure: f.value for f in first.findings if f.status == "checked"
    } == {"window.rate_bp": "7", "previous.rate_bp": "-1"}
    assert "timeout" in {e.code for e in first.failures}
    assert any(
        "retrospective" in c.reason and "unknown" in c.reason
        for c in first.capabilities
        if c.dimension == "timing" and c.status == "unavailable"
    )
    assert all(o.factor == "100" for f in first.findings for o in f.operands)
    fred["stamp"] = "2026-12-11T01:00:00Z"
    second = evaluate(req.model_copy(update={"generation": 2}))
    assert (
        second.receipts != first.receipts
        and first.evaluation_id != second.evaluation_id
    )
    assert (first.request_digest, first.revision) == (
        second.request_digest,
        second.revision,
    )
    fred["end"] = 2.11
    assert evaluate(req).revision != first.revision


def test_unsupported_commodity_schedule_retains_evidence(fred):
    result = evaluate(request("commodities", "DCOILWTICO", scope="chain"))
    assert len(result.observations) == 3
    assert result.findings and all(
        f.reason == "unknown_schedule" for f in result.findings
    )
    assert any(e.scope == "chain" for e in result.failures)


@pytest.fixture
def fmp(monkeypatch):
    def mutate(route, rows, meta):
        symbol = (
            meta["effective_query"].get("symbol") or meta["effective_query"]["query"]
        )
        if route == FMP.routes[-1]:
            rows[:] = [{"date": "2026-03-02", "close": 3}]
            if symbol != "XLB":
                rows.append(
                    {"date": "2026-03-03", "close": 4 if symbol == "SPY" else 3}
                )
            meta["bounds"]["returned_count"] = len(rows)
        else:
            rows[0].update(symbol=symbol, name=CORE[symbol].candidate.issuer)

    async def fetch(url, params):
        return test_prices.reply(url, params, change=mutate)

    monkeypatch.setattr(transport, "_fetch", fetch)


def test_comparison_and_visible_ranking(fmp):
    req = request(
        "equities", "SPY", "XLB", "XLK", "XLE", comparison=CORE["XLK"].candidate.key
    )
    result = evaluate(req.model_copy(update={"active": req.members[:3]}))
    (cohort,) = result.cohorts
    assert cohort.included == (req.selected, req.comparison)
    assert cohort.exclusions[0].instrument == req.members[1]
    assert (
        len(
            [
                f
                for f in result.findings
                if f.mark.measure == "indexed" and f.status == "checked"
            ]
        )
        == 4
    )
    values = {f.mark.measure: f.value for f in result.findings if f.status == "checked"}
    assert (
        values["relative_pp"].numerator == "100"
        and values["relative_pp"].denominator == "3"
    )
    assert values["advancing_fraction"].denominator == "2"
    assert values["unchanged"] == "1" and values["declining"] == "0"


def test_corrupt_arithmetic_scoped(monkeypatch, fred):
    real = changes.change

    def corrupt(*args):
        move = real(*args)
        if move.start == test_economics.WINDOW.start:
            return replace(move, value=move.value - Fraction(1, 10))
        return move

    monkeypatch.setattr(changes, "change", corrupt)
    result = evaluate(request("macro", "DFII10"))
    (blocked,) = [f for f in result.findings if f.status == "blocked"]
    assert (
        blocked.value == "6.9"
        and blocked.independent == "7"
        and blocked.residual == "-0.1"
    )
    assert any(f.status == "checked" for f in result.findings)
    assert "consistency_defect" in {e.code for e in result.failures}


def test_explicit_stock_resolution_and_changed_class(monkeypatch):
    from tests.monitor import test_sources

    issuer = {"share_class": "A"}

    def mutate(route, rows, meta):
        if route == FMP.routes[0]:
            rows[0] = test_sources.SEARCH | issuer
        if route == FMP.routes[1]:
            rows[0] = test_sources.PROFILE | issuer

    async def fetch(url, params):
        return test_prices.reply(url, params, change=mutate)

    monkeypatch.setattr(transport, "_fetch", fetch)
    query = Query(**test_sources.QUERY)
    (choice,) = asyncio.run(Gateway(transport.Reader()).resolve(query, USER)).candidates
    req = request(
        "equities",
        "SPY",
        members=(choice.key,),
        active=(choice.key,),
        selected=choice.key,
    )
    result = evaluate(req)
    assert result.observations[-1].candidate == choice
    issuer["share_class"] = "B"
    changed = evaluate(req)
    assert (
        not changed.observations and changed.failures[0].code == "unresolved_identity"
    )


@pytest.mark.parametrize(
    "damage", ["duplicate", "missing", "wrong_key", "label", "dates"]
)
def test_disagreement_is_blocked(monkeypatch, fmp, damage):
    from qopenbb_data.modeling.monitor import reconciliation as rec

    original = changes.compare

    def corrupt(*args):
        result = original(*args)
        first, last = result.listing
        path = {
            "duplicate": (first, last, last),
            "missing": (first,),
            "wrong_key": (first, result.benchmark[-1]),
        }
        return replace(result, listing=path[damage])

    if damage == "label":
        label = rec._label

        def damaged(method, value):
            result = label(method, value)
            if method == "indexed" and value == Fraction(400, 3):
                return replace(result, signed_text="+133.34")
            return result

        monkeypatch.setattr(rec, "_label", damaged)
    elif damage == "dates":
        reconstruct = rec.monitor_dates.reconstruct_dates

        def shifted(*args):
            result = reconstruct(*args)
            return (
                replace(result, slots=result.slots + result.slots[:1])
                if len(args[1]) == 2
                else result
            )

        monkeypatch.setattr(rec.monitor_dates, "reconstruct_dates", shifted)
    else:
        monkeypatch.setattr(changes, "compare", corrupt)
    req = request("equities", "SPY", "XLK", comparison=CORE["XLK"].candidate.key)
    result = evaluate(req)
    assert any(e.code == "consistency_defect" for e in result.failures)
    (mark,) = [
        f
        for f in result.findings
        if f.mark.instrument == req.selected
        and f.mark.measure == "indexed"
        and f.mark.observed == req.window.end
    ]
    assert mark.status == "blocked"
    assert any(
        f.mark.scope == "history" and f.status == "checked" for f in result.findings
    )


def test_partial_support_has_no_substituted_formula(fmp):
    result = evaluate(request("equities", "XLB"))
    assert not result.cohorts[0].included
    assert all(f.status == "blocked" and f.value is None for f in result.findings)
    assert all(
        f.expression is None for f in result.findings if f.mark.scope == "history"
    )


def test_cutoff_before_close(fmp):
    req = request("equities", "SPY")
    window = req.window.model_copy(
        update={"cutoff": req.window.cutoff.replace(day=3, hour=16)}
    )
    result = evaluate(req.model_copy(update={"window": window}))
    assert all(row.observed < window.end for row in result.observations)
    assert not any(
        f.status == "checked" and f.mark.observed >= window.end for f in result.findings
    )


def test_six_saved_stock_listings_serialize_all_metadata(monkeypatch):
    from qopenbb_data.modeling.monitor import sources

    from tests.monitor import test_sources

    symbols = [f"EX{i}" for i in range(6)]

    def metadata(s):
        return (
            test_sources.SEARCH | {"symbol": s, "share_class": "A"},
            test_sources.PROFILE | {"symbol": s, "share_class": "A"},
        )

    members = tuple(sources._match(*metadata(symbol)).key for symbol in symbols)
    concurrent = high = 0
    calls = []

    async def fetch(url, params):
        nonlocal concurrent, high
        concurrent += 1
        high = max(high, concurrent)
        await asyncio.sleep(0)
        concurrent -= 1

        def mutate(route, rows, meta):
            symbol = params.get("query") or params["symbol"]
            calls.append((symbol, route))
            if route != FMP.routes[-1]:
                rows[0] = metadata(symbol)[FMP.routes.index(route)]

        return test_prices.reply(url, params, change=mutate)

    monkeypatch.setattr(transport, "_fetch", fetch)
    result = evaluate(
        request("equities", "SPY", members=members, active=members, selected=members[0])
    )
    assert len(result.cohorts[0].included) == 6
    assert high == 1
    assert len(calls) == 30
    assert all(calls.count((symbol, FMP.routes[-1])) == 1 for symbol in symbols)


def test_monitor_reports_optional_feeds_separately(fred):
    for req, scopes in [
        (request("macro", "DFII10"), {"curve", "calendar"}),
        (request("commodities", "DHHNGSP"), {"chain"}),
    ]:
        result = evaluate(req)
        assert {
            e.scope for e in result.failures if e.code == "unsupported_feed"
        } == scopes
        assert result.observations


def test_missing_endpoint_is_not_a_consistency_defect(fmp):
    req = request("equities", "SPY", "XLB", comparison=CORE["XLB"].candidate.key)
    result = evaluate(req)
    assert not any(e.code == "consistency_defect" for e in result.failures)
    (gap,) = [f for f in result.findings if f.mark.measure == "relative_pp"]
    assert gap.status == "blocked" and gap.reason == "missing_endpoint"
    assert gap.value is None and gap.expression is None


@pytest.mark.parametrize("horizon", ["previous", "window"])
def test_duplicate_cohort_endpoint_blocks_ranks_and_counts(monkeypatch, fmp, horizon):
    from qopenbb_data.modeling.verification import monitor_dates, monitor_groups

    reconstruct = monitor_dates.reconstruct_dates

    def duplicate(window, sources, *args):
        dates = reconstruct(window, sources, *args)
        if len(sources) != 2:
            return dates
        return replace(dates, slots=dates.slots + dates.slots[-1:])

    for module in (monitor_dates, monitor_groups):
        monkeypatch.setattr(module, "reconstruct_dates", duplicate)
    req = request("equities", "SPY", "XLK", horizon=horizon)
    result = evaluate(req)
    assert not result.cohorts
    assert not any(f.mark.scope == "cohort" for f in result.findings)
    (defect,) = (e for e in result.failures if e.code == "consistency_defect")
    assert (defect.instruments, defect.scope) == (req.active, "cohort")
    checked = [f.mark for f in result.findings if f.status == "checked"]
    assert {m.instrument for m in checked if m.scope == "history"} == set(req.active)
