"""Exercise the private listener without an upstream network or provider account."""

import asyncio
import json
from pathlib import Path
from time import time
from unittest.mock import AsyncMock

import jwt
import pytest
from fastapi import FastAPI
from qopenbb_data.modeling.monitor import contracts as api
from qopenbb_data.modeling.service.http import create_model_app
from qopenbb_data.modeling.service.identity import IdentityError, IdentityVerifier
from qopenbb_data.modeling.service.ports import Principal

pytest_plugins = ("tests.monitor.test_gateway_cache",)

BUNDLE = json.loads(
    (
        Path(__file__).resolve().parents[2] / "contracts/consumers/monitor-v1.json"
    ).read_bytes()
)
PIN = {"schema_version": "monitor-v1", "guide_sha256": BUNDLE["guide_sha256"]}
QUERY = dict(**PIN, text="DFII10", role="macro", limit=1)
WINDOW = {
    "start": "2026-01-01",
    "end": "2026-02-01",
    "cutoff": "2026-02-02T00:00:00Z",
    "zone": "UTC",
}
REQUEST = dict(
    **PIN,
    role="macro",
    members=["fred:DFII10"],
    active=["fred:DFII10"],
    selected="fred:DFII10",
    comparison=None,
    horizon="window",
    currency_mode="same_currency",
    window=WINDOW,
    generation=1,
    scope="history",
    method_version="v1",
)
EXPORT = {
    "scope": "history",
    "request": REQUEST,
    "expected_revision": "a" * 64,
    "scale": "native",
}
OWNER = Principal(subject="owner")


class Verifier:
    def authenticate(self, authorization):
        if authorization != "Bearer signed":
            raise IdentityError("private")
        return OWNER


def build(handler=None, *, verifier=None, **options):
    if handler:
        from qopenbb_data.modeling.service.monitor_http import MonitorHandlers

        options["monitor"] = MonitorHandlers(handler, handler, handler)
    app = FastAPI()
    app.mount("/modeling/v1", create_model_app(None, None, verifier or Verifier(), **options))
    return app


async def call(
    app, operation, payload=None, *, auth=True, disconnect=None, on_body=None, extra_headers=(),
):
    events = []
    headers = [(b"content-type", b"application/json"), *extra_headers]
    if auth:
        headers.append((b"authorization", b"Bearer signed"))
    scope = {
        "type": "http",
        "path": "/modeling/v1/" + (
            "evaluations" if operation == "evaluations" else "monitor/v1/" + operation
        ),
        "method": "GET" if operation == "capabilities" else "POST",
        "query_string": b"",
        "headers": headers,
        "root_path": "",
    }
    body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
    chunks = [body if payload is not None else b""]

    async def receive():
        if chunks:
            if on_body:
                await on_body()
            return {"type": "http.request", "body": chunks.pop()}
        if disconnect:
            await disconnect.wait()
            return {"type": "http.disconnect"}
        await asyncio.Future()

    async def send(event):
        events.append(event)

    await app(scope, receive, send)
    if operation != "evaluations":
        assert dict(events[0]["headers"])[b"cache-control"] == b"private, no-store"
    return events[0]["status"], json.loads(events[-1]["body"])


@pytest.mark.parametrize("operation", ["capabilities", "resolve", "evaluate", "export"])
def test_assertion_required_before_body(operation):
    status, error = asyncio.run(call(build(), operation, b"private", auth=False))
    assert status == 401 and error["code"] == "unauthorized"
    assert "private" not in str(error)


def test_monitor_scope_comes_only_from_signed_claims():
    key = b"monitor-assertion-test-key-material"
    verifier = IdentityVerifier((("test", key),))
    handler = AsyncMock(return_value=api.Candidates(**PIN, candidates=()))
    scope = "1a" * 32
    now = int(time())
    claims = {"iss": "qopenbb-workspace", "aud": "qfm", "sub": "owner", "iat": now, "exp": now + 30}

    async def exercise():
        app = build(handler, verifier=verifier)

        async def submit(operation, payload, claims_override=None):
            headers = [(b"monitor-scope", scope.encode())]
            if claims_override is not None:
                token = jwt.encode(claims | claims_override, key, headers={"kid": "test", "typ": "qfm-identity"})
                headers.append((b"authorization", f"Bearer {token}".encode()))
            return await call(app, operation, payload, auth=False, extra_headers=headers)

        unsigned = await submit("resolve", QUERY)
        malformed = await submit("resolve", QUERY, {"monitor_scope": scope.upper()})
        assert unsigned[0] == malformed[0] == 401
        handler.assert_not_called()

        legacy = await submit("resolve", QUERY, {})
        assert handler.call_args.args[1].monitor_scope is None
        scoped = await submit("resolve", QUERY, {"monitor_scope": scope})
        assert handler.call_args.args[1].monitor_scope == scope
        assert legacy[0] == scoped[0] == 200
        for response in (unsigned, malformed, legacy, scoped):
            assert scope not in json.dumps(response[1])

        assert (await submit("evaluations", {}))[0] == 401
        assert (await submit("evaluations", {}, {}))[0] == 422
        assert (await submit("evaluations", {}, {"monitor_scope": scope}))[0] == 422

    asyncio.run(exercise())


def test_discovery_and_unavailable_operations():
    app = build()
    assert asyncio.run(call(app, "capabilities")) == (
        200,
        PIN | {"schemas_sha256": BUNDLE["schemas_sha256"], "operations": []},
    )
    assert asyncio.run(call(app, "resolve", QUERY))[0] == 503
    status, result = asyncio.run(call(build(AsyncMock()), "capabilities"))
    assert status == 200 and result["operations"] == ["resolve", "evaluate", "export"]


@pytest.mark.parametrize(
    "operation,payload",
    [
        ("resolve", QUERY | {"limit": True}),
        ("resolve", QUERY | {"credentials": "private"}),
        ("resolve", QUERY | {"text": "https://private"}),
        ("resolve", b'{"role":"a","role":"b"}'),
        ("evaluate", REQUEST | {"guide_sha256": "b" * 64}),
        ("evaluate", REQUEST | {"method_version": "v2"}),
        ("evaluate", REQUEST | {"scope": "chain"}),
        ("evaluate", REQUEST | {"active": ["foreign"]}),
        ("evaluate", REQUEST | {"selected": "foreign"}),
        ("evaluate", REQUEST | {"members": ["fred:DFII10"] * 2}),
        ("evaluate", REQUEST | {"window": WINDOW | {"start": "2027-01-01"}}),
        ("export", EXPORT | {"scope": "monitor"}),
    ],
)
def test_preflight(operation, payload):
    handler = AsyncMock()
    status, error = asyncio.run(call(build(handler), operation, payload))
    assert status == 422 and error["code"] == "invalid_request"
    assert "private" not in str(error)
    handler.assert_not_called()


def test_size_limits(monkeypatch):
    from qopenbb_data.modeling.service import monitor_http

    handler = AsyncMock(return_value=api.Candidates(**PIN, candidates=()))
    app = build(handler)
    assert asyncio.run(call(app, "resolve", b"x" * (2**21 + 1)))[0] == 413
    handler.assert_not_called()
    monkeypatch.setattr(monitor_http, "_MAX_RESPONSE_BYTES", 1)
    status, error = asyncio.run(call(app, "resolve", QUERY))
    assert status == 422 and error["code"] == "row_limit"


def test_operations_bind_authenticated_principal_and_typed_payload():
    failure = api.Failure(
        instruments=("fred:DFII10",), scope="history", code="access", retryable=False
    )
    snapshot = api.Snapshot(
        **PIN,
        evaluation_id="test",
        generation=1,
        request_digest="a" * 64,
        revision="a" * 64,
        method_version="v1",
        capabilities=(),
        observations=(),
        receipts=(),
        calendars=(),
        cohorts=(),
        findings=(),
        failures=(failure,),
    )
    for op, payload, model, result in [
        ("resolve", QUERY, api.Query, api.Candidates(**PIN, candidates=())),
        ("evaluate", REQUEST, api.Request, snapshot),
        (
            "export",
            EXPORT,
            api.Export,
            api.ExportFailure(**PIN, status="failed", failure=failure),
        ),
    ]:
        handler = AsyncMock(return_value=result)
        assert asyncio.run(call(build(handler), op, payload)) == (
            200,
            result.model_dump(mode="json"),
        )
        handler.assert_awaited_once_with(
            model.model_validate_json(json.dumps(payload)), OWNER
        )


def test_bad_result_or_exception_does_not_leak():
    for handler in (
        AsyncMock(return_value={"private": True}),
        AsyncMock(side_effect=RuntimeError("private")),
    ):
        status, result = asyncio.run(call(build(handler), "resolve", QUERY))
        assert status == 500 and "private" not in str(result)


@pytest.mark.parametrize("code", ["cancelled", "timeout"])
def test_cancellation_releases_capacity(code):
    started = asyncio.Event()
    stopped = asyncio.Event()

    async def wait(*args):
        started.set()
        try:
            await asyncio.Future()
        finally:
            stopped.set()

    app = build(wait, request_timeout_seconds=0.1)
    signal = started if code == "cancelled" else None

    async def exercise():
        # Exercise every slot so leaked permits cannot hide behind spare capacity.
        for _ in range(8):
            started.clear()
            stopped.clear()
            status, error = await call(app, "resolve", QUERY, disconnect=signal)
            assert status == 503 and error["code"] == code and stopped.is_set()
        assert (await call(app, "capabilities"))[0] == 200

    asyncio.run(exercise())


def test_macro_groups_admit_discovery_and_interaction_independently_of_v1():
    async def exercise():
        app = build()
        release = asyncio.Event()
        pending = []

        async def hold(operation, payload):
            admitted = asyncio.Event()

            async def wait_for_body():
                admitted.set()
                await release.wait()

            task = asyncio.create_task(
                call(app, operation, payload, on_body=wait_for_body)
            )
            pending.append(task)
            task.add_done_callback(lambda _: admitted.set())
            await asyncio.wait_for(admitted.wait(), timeout=2)
            assert not task.done(), (operation, task.result())

        try:
            for generation in range(1, 7):
                await hold("evaluate", REQUEST | {"generation": generation})
            assert (await call(app, "capabilities"))[0] == 200
            await hold("capabilities", None)
            await hold("resolve", QUERY)
            status, error = await call(app, "evaluate", REQUEST)
            assert status == 503 and error["code"] == "capacity"
            await hold("evaluations", {})
            status, error = await call(app, "evaluations", {})
            assert status == 503 and error["code"] == "capacity"
        finally:
            release.set()
            await asyncio.gather(*pending)
        assert (await call(app, "capabilities"))[0] == 200
        assert (await call(app, "evaluations", {}))[0] == 422

    asyncio.run(exercise())


def test_changed_bundle_disables_acquisition(tmp_path, monkeypatch):
    from qopenbb_data.modeling.service import monitor_http

    path = tmp_path / "monitor-v1.json"
    path.write_text(json.dumps(BUNDLE | {"schemas": {}}))
    monkeypatch.setattr(monitor_http, "_BUNDLE", path)
    handler = AsyncMock()
    app = build(handler)
    for operation, payload in [("capabilities", None), ("resolve", QUERY)]:
        status, error = asyncio.run(call(app, operation, payload))
        assert status == 503 and error["code"] == "discovery_unavailable"
    handler.assert_not_called()


@pytest.mark.parametrize(
    "operation,payload,values",
    [
        ("capabilities", None, [b"manual"]),
        ("resolve", QUERY, [b"scheduled"]),
        ("export", EXPORT, [b"manual"]),
        ("evaluate", REQUEST, [b""]),
        ("evaluate", REQUEST, [b"Manual"]),
        ("evaluate", REQUEST, [b"manual, scheduled"]),
        ("evaluate", REQUEST, [b"manual", b"manual"]),
    ],
)
def test_refresh_intent_rejected_before_dispatch(operation, payload, values):
    handler = AsyncMock()
    headers = [(b"x-qopenbb-refresh", value) for value in values]
    status, error = asyncio.run(call(build(handler), operation, payload, extra_headers=headers))
    assert status == 422 and error["code"] == "invalid_request"
    handler.assert_not_called()


def test_listener_refresh_acquires_new_evidence_and_warm_returns_reuse_it(feed, monkeypatch):
    from qopenbb_data.modeling.monitor import refresh_budget
    from qopenbb_data.modeling.monitor.gateway import Gateway
    from qopenbb_data.modeling.monitor.transport import Reader

    from tests.monitor.test_economics import WINDOW as COMPLETE
    from tests.monitor.test_gateway import request

    key = b"monitor-refresh-test-signing-key-material"
    now = int(time())
    claims = {
        "iss": "qopenbb-workspace", "aud": "qfm", "sub": "alice", "iat": now,
        "exp": now + 30, "monitor_scope": "a" * 64,
    }
    token = jwt.encode(claims, key, headers={"kid": "test", "typ": "qfm-identity"})
    app = build(Gateway(Reader()).evaluate, verifier=IdentityVerifier((("test", key),)))
    clock = 0
    monkeypatch.setattr(refresh_budget, "monotonic", lambda: clock)
    monkeypatch.setenv("QOPENBB_MONITOR_REFRESH_FLOOR_MS", "60000")
    visits = [
        ("macro", "DFII10", None), ("equities", "SPY", None),
        ("commodities", "DHHNGSP", None), ("macro", "DFII10", None),
        ("macro", "DFII10", b"manual"), ("macro", "DFII10", None), ("macro", "DFII10", b"scheduled"),
    ]
    counts = []
    previous = None
    for generation, (role, symbol, intent) in enumerate(visits, start=1):
        headers = [(b"authorization", f"Bearer {token}".encode())]
        if intent:
            headers.append((b"x-qopenbb-refresh", intent))
            clock += 60
            feed["value"] += 1
            feed["stamp"] = f"2026-12-11T0{generation}:00:00Z"
        req = request(role, symbol, scope="history", window=COMPLETE, generation=generation)
        status, snap = asyncio.run(
            call(app, "evaluate", req.model_dump(mode="json"), auth=False, extra_headers=headers)
        )
        assert status == 200 and snap["observations"]
        counts.append(len(feed["calls"]))
        if role == "macro":
            if previous:
                assert (previous["receipts"] == snap["receipts"]) == (intent is None)
                assert (previous["revision"] == snap["revision"]) == (intent is None)
            previous = snap
    assert counts == [1, 4, 5, 5, 6, 6, 7]

    blocked = req.model_copy(update={"generation": generation + 1})
    status, snap = asyncio.run(call(
        app, "evaluate", blocked.model_dump(mode="json"), auth=False,
        extra_headers=[(b"authorization", f"Bearer {token}".encode()), (b"x-qopenbb-refresh", b"manual")],
    ))
    assert status == 200 and not snap["observations"]
    assert any(f["code"] == "throttling" and f["retry_at"] for f in snap["failures"])
    assert len(feed["calls"]) == 7
