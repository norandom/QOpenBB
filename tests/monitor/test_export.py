"""Reacquire source fields for the exact authorized monitor selection."""

import asyncio
import json

import pytest
from qopenbb_data.modeling.monitor import contracts as api
from qopenbb_data.modeling.monitor import transport
from qopenbb_data.modeling.monitor.gateway import Gateway
from qopenbb_data.modeling.monitor.registry import CORE

from tests.monitor import test_gateway
from tests.monitor.test_gateway import USER, evaluate, request

fmp = test_gateway.fmp
fred = test_gateway.fred

RIGHTS = "QOPENBB_MONITOR_REDISTRIBUTION"


@pytest.fixture(autouse=True)
def authorize(monkeypatch):
    monkeypatch.setenv("QOPENBB_MONITOR_PROVIDERS", "fred,fmp")
    monkeypatch.setenv("QOPENBB_MONITOR_ENTITLEMENTS", '{"alice":["fred","fmp"]}')
    monkeypatch.setenv(RIGHTS, '{"alice":["fred","fmp"]}')


def export(req, snapshot, scale="native"):
    payload = api.Export(
        scope=req.scope, request=req, expected_revision=snapshot.revision, scale=scale
    )
    result = asyncio.run(Gateway(transport.Reader()).export(payload, USER))
    assert type(result).model_validate_json(result.model_dump_json()) == result
    return result


@pytest.mark.parametrize(
    "scale,amount",
    [("native", "2.12"), ("million", "0.00000212"), ("billion", "0.00000000212")],
)
def test_monitor_source_fields_and_selection(fred, scale, amount):
    req = request("macro", "DFII10", "T10YIE")
    req = req.model_copy(update={"active": (req.selected,)})
    snapshot = evaluate(req)
    result = export(req, snapshot, scale)
    assert result.status == "exported" and result.scale == scale
    assert result.guide_sha256 == snapshot.guide_sha256
    assert {row.mark.instrument for row in result.rows} == {req.selected}
    last = max(result.rows, key=lambda row: row.mark.observed)
    assert (
        last.mark.observed == req.window.end and last.mark.revision == snapshot.revision
    )
    assert (last.field, last.amount, last.unit, last.basis) == (
        "DFII10",
        amount,
        "Percent",
        "native",
    )


def test_history_rechecks_revision_and_selection(fred):
    req = request("macro", "DFII10", "T10YIE", scope="history")
    snapshot = evaluate(req)
    assert {row.field for row in export(req, snapshot).rows} == {"DFII10"}
    other = req.model_copy(update={"selected": req.members[1]})
    assert export(other, snapshot).failure.code == "revision_changed"
    fred["end"] = 2.11
    assert export(req, snapshot).failure.code == "revision_changed"


@pytest.mark.parametrize(
    "value",
    [
        None,
        '{"alice":["fmp"]}',
        '{"bob":["fred"]}',
        '{"alice":[],"alice":["fred"]}',
        "invalid",
    ],
)
def test_rights_distinct_from_access(fred, monkeypatch, value):
    req = request("macro", "DFII10")
    snapshot = evaluate(req)
    assert any(
        c.dimension == "redistribution" and c.operations == ("export",)
        for c in snapshot.capabilities
    )
    if value is None:
        monkeypatch.delenv(RIGHTS)
    else:
        monkeypatch.setenv(RIGHTS, value)
    assert any(
        c.dimension == "redistribution" and c.status == "unavailable"
        for c in evaluate(req).capabilities
    )
    monkeypatch.setattr(
        transport, "_fetch", lambda *args: pytest.fail("unentitled read")
    )
    assert export(req, snapshot).failure.code == "entitlement"


@pytest.mark.parametrize(
    "variable", [RIGHTS, "QOPENBB_MONITOR_ENTITLEMENTS", "QOPENBB_MONITOR_PROVIDERS"]
)
def test_revoked_during_read(fred, monkeypatch, variable):
    req = request("macro", "DFII10")
    snapshot = evaluate(req)
    fetch = transport._fetch

    async def revoke(*args):
        monkeypatch.delenv(variable)
        return await fetch(*args)

    monkeypatch.setattr(transport, "_fetch", revoke)
    assert export(req, snapshot).failure.code == "entitlement"


@pytest.mark.parametrize("scope", ["comparison", "cohort"])
def test_currency_and_exclusions(fmp, scope):
    req = request(
        "equities",
        "SPY",
        "XLB",
        "XLK",
        comparison=CORE["XLK"].candidate.key,
        scope=scope,
    )
    result = export(req, evaluate(req))
    assert {r.mark.instrument for r in result.rows} == {req.selected, req.comparison}
    assert all(r.unit == "USD/share" and r.basis == "splits_only" for r in result.rows)
    if scope == "cohort":
        assert {e.instrument for e in result.exclusions} == {req.members[1]}


def test_never_echo_provider_envelope(fred, monkeypatch):
    fetch = transport._fetch

    async def annotated(*args):
        body = json.loads(await fetch(*args))
        body["extra"].update(notes="private notes", api_key="secret", raw="restricted")
        return json.dumps(body).encode()

    monkeypatch.setattr(transport, "_fetch", annotated)
    req = request("macro", "DFII10")
    result = export(req, evaluate(req))
    assert result.rows
    for private in ("secret", "private notes", "restricted", "receipts", "extra"):
        assert private not in result.model_dump_json()


def test_scale_preserves_digits_beyond_default_decimal_precision(fred, monkeypatch):
    fetch = transport._fetch
    digits = "123456789012345678901234567890123456789"

    async def precise(*args):
        return (await fetch(*args)).replace(b"2.12", f"2.{digits}".encode())

    monkeypatch.setattr(transport, "_fetch", precise)
    req = request("macro", "DFII10", scope="history")
    result = export(req, evaluate(req), "billion")
    assert result.rows[-1].amount == "0.000000002" + digits


def test_unresolved_member_cannot_be_echoed_as_exclusion(fred):
    req = request("macro", "DFII10")
    members = req.members + ("fred:PRIVATE_NOTE",)
    req = req.model_copy(update={"members": members, "active": members})
    result = export(req, evaluate(req))
    assert result.status == "failed"
    assert "PRIVATE_NOTE" not in result.model_dump_json()
