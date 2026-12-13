"""Private monitor routes share identity checks and have a separate HTTP concurrency limit."""

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from threading import BoundedSemaphore
from typing import Protocol, TypeAlias

from anyio import create_task_group, current_time, move_on_after
from anyio.lowlevel import checkpoint
from fastapi import FastAPI, Request, Response
from starlette.requests import ClientDisconnect

from ..monitor import contracts as api
from .execution import ExecutionError
from .http_errors import execution_failure, failure
from .identity import IdentityError
from .ports import Principal

_MAX_RESPONSE_BYTES = 16 * 1024 * 1024
_SCHEMAS_SHA256 = "eca26c8a32911e00961a2dcb41389bd66c6984f0a782fdb84b7334d01974133b"
_BUNDLE = Path("contracts/consumers/monitor-v1.json")
_OPERATIONS = {"resolve": api.Query, "evaluate": api.Request, "export": api.Export}
_SPECIALIST = {
    "curve": "macro",
    "calendar": "macro",
    "sector": "equities",
    "chain": "commodities",
}
_ReadBody: TypeAlias = Callable[[Request, float], Awaitable[bytearray]]


class Evaluate(Protocol):
    async def __call__(
        self, request: api.Request, principal: Principal, *, refresh: bool = False
    ) -> api.Snapshot: ...


@dataclass(frozen=True)
class MonitorHandlers:
    resolve: Callable[[api.Query, Principal], Awaitable[api.Candidates]] | None = None
    evaluate: Evaluate | None = None
    export: (
        Callable[[api.Export, Principal], Awaitable[api.ExportRows | api.ExportFailure]]
        | None
    ) = None


def _discover(handlers: MonitorHandlers) -> api.Capabilities:
    path = Path("/app") / _BUNDLE
    parents = Path(__file__).resolve().parents
    if len(parents) > 5 and parents[4].name == "services":
        path = parents[5] / _BUNDLE
    bundle = json.loads(path.read_bytes())
    schemas = json.dumps(
        bundle["schemas"], sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode()
    if (
        sha256(schemas).hexdigest() != bundle["schemas_sha256"]
        or bundle["schemas_sha256"] != _SCHEMAS_SHA256
        or sha256(bundle["guide"].encode()).hexdigest() != api.GUIDE_SHA256
    ):
        raise ValueError("Monitor bundle differs from reviewed bytes")
    return api.Capabilities(
        schema_version=bundle["schema_version"],
        guide_sha256=bundle["guide_sha256"],
        schemas_sha256=_SCHEMAS_SHA256,
        operations=tuple(name for name in _OPERATIONS if getattr(handlers, name)),
    )


def _unique(pairs: list[tuple]) -> dict:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return obj


def _parse(operation: str, body: bytearray):
    # Reject duplicate fields before strict JSON-mode validation of dates and tuples.
    json.loads(body, object_pairs_hook=_unique)
    payload = _OPERATIONS[operation].model_validate_json(body)
    if isinstance(payload, api.Query):
        if "://" in payload.text:
            raise ValueError("Expected search text")
        return payload
    selection = payload.request if isinstance(payload, api.Export) else payload
    if (
        _SPECIALIST.get(selection.scope, selection.role) != selection.role
        or selection.scope == "history"
        and selection.selected is None
        or selection.scope == "comparison"
        and (
            selection.selected is None
            or selection.comparison is None
            or selection.selected == selection.comparison
        )
        or any("://" in member for member in selection.members)
    ):
        raise ValueError("Invalid selection for requested scope")
    return payload


def _encode(value: api.Record) -> Response:
    body = value.model_dump_json().encode()
    if len(body) > _MAX_RESPONSE_BYTES:
        return failure(422, "row_limit")
    type(value).model_validate_json(body)
    return Response(body, media_type="application/json")


async def _dispatch(payload, principal: Principal, handler: Callable, refresh: bool) -> Response:
    result = await handler(payload, principal, refresh=True) if refresh else await handler(payload, principal)
    if isinstance(payload, api.Query):
        valid = (
            type(result) is api.Candidates and len(result.candidates) <= payload.limit
        )
    elif isinstance(payload, api.Request):
        valid = type(result) is api.Snapshot and result.generation == payload.generation
    elif type(result) is api.ExportFailure:
        valid = result.failure.scope == payload.scope
    else:
        valid = (
            type(result) is api.ExportRows
            and result.scope == payload.scope
            and result.scale == payload.scale
            and result.revision == payload.expected_revision
        )
    return _encode(result) if valid else failure(500, "internal_error")


async def _execute(
    request, operation, handlers, capabilities, principal, body, deadline, refresh
):
    if capabilities is None:
        return failure(503, "discovery_unavailable")
    if operation == "capabilities":
        return failure(422, "invalid_request") if body else _encode(capabilities)
    try:
        payload = _parse(operation, body)
    except (ValueError, RecursionError, OverflowError):
        return failure(422, "invalid_request")
    handler = getattr(handlers, operation)
    if handler is None:
        return failure(503, "evaluation_unavailable")
    if current_time() >= deadline:
        return failure(503, "timeout")

    async def watch_disconnect():
        while (await request.receive())["type"] != "http.disconnect":
            await checkpoint()
        group.cancel_scope.cancel()

    response = failure(503, "cancelled")
    async with create_task_group() as group:
        group.start_soon(watch_disconnect)
        response = await _dispatch(payload, principal, handler, refresh)
        group.cancel_scope.cancel()
    return response


def install_monitor(
    app: FastAPI,
    handlers: MonitorHandlers,
    authenticate: Callable[[Request], Principal],
    read_body: _ReadBody,
    admission: BoundedSemaphore,
    body_timeout: float,
    request_timeout: float,
) -> None:
    try:
        capabilities = _discover(handlers)
    except (OSError, KeyError, ValueError, TypeError, AttributeError):
        # A missing or mismatched bundle closes only the monitor routes.
        capabilities = None

    async def serve(request: Request, operation: str) -> Response:
        try:
            principal = authenticate(request)
        except IdentityError:
            return failure(401, "unauthorized")
        intents = request.headers.getlist("x-qopenbb-refresh")
        if request.scope["query_string"] or (
            intents and (operation != "evaluate" or intents not in (["manual"], ["scheduled"]))
        ):
            return failure(422, "invalid_request")
        if not admission.acquire(blocking=False):
            return failure(503, "capacity")
        try:
            with move_on_after(min(request_timeout, 60)) as scope:
                body = await read_body(request, body_timeout)
                result = await _execute(
                    request,
                    operation,
                    handlers,
                    capabilities,
                    principal,
                    body,
                    scope.deadline,
                    bool(intents),
                )
                if current_time() < scope.deadline:
                    return result
            return failure(503, "timeout")
        except ClientDisconnect:
            return failure(503, "cancelled")
        except ExecutionError as error:
            return execution_failure(error.code)
        finally:
            admission.release()

    def register(operation: str) -> None:
        async def route(request: Request) -> Response:
            try:
                response = await serve(request, operation)
            except Exception:  # noqa: BLE001 - Never echo provider errors or input.
                response = failure(500, "internal_error")
            response.headers["Cache-Control"] = "private, no-store"
            return response

        method = "GET" if operation == "capabilities" else "POST"
        app.add_api_route(f"/monitor/v1/{operation}", route, methods=[method])

    for name in ("capabilities", *_OPERATIONS):
        register(name)
