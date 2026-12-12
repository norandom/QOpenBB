"""Enforce installed financial provider selection before native execution."""

import json
from decimal import Decimal
from urllib.parse import parse_qs

from openbb_core.provider.utils.financial_errors import (
    FinancialError,
    FinancialErrorCode,
)
from starlette._utils import get_route_path
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Receive, Scope, Send

from qopenbb_data.financial_errors import financial_error_response
from qopenbb_data.financial_query_policy import admit_query, compile_queries


def _compile(document: dict) -> dict[tuple[str, str], frozenset[str]]:
    operations = {}
    for path, path_item in document.get("paths", {}).items():
        for method, operation in path_item.items():
            if method not in {"get", "put", "post", "delete", "options", "head", "patch", "trace"}:
                continue
            if not isinstance(operation, dict) or "x-qopenbb-financial" not in operation:
                continue
            descriptor = operation["x-qopenbb-financial"]
            if not isinstance(descriptor, dict):
                raise TypeError("Financial operation requires a policy descriptor")
            policy = descriptor.get("provider_policy")
            choices = descriptor.get("providers")
            if policy not in ("explicit", "baseline_default"):
                raise ValueError("Financial operation has an invalid provider policy")
            if (not isinstance(choices, list) or not choices
                    or any(not isinstance(value, str) or not value or value.strip() != value
                           for value in choices)
                    or len(set(choices)) != len(choices)):
                raise ValueError("Financial operation has invalid provider choices")
            if policy == "explicit":
                operations[path, method.upper()] = frozenset(choices)
    return operations


class FinancialProviderPolicy:
    """Compile projected exact operations; preserve native defaults and dispatch."""

    def __init__(self, app: ASGIApp, *, document: dict, registry=None, routes=()):
        self.app = app
        self.operations = _compile(document)
        self.queries = compile_queries(document, registry, routes) if registry is not None else {}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            if (scope["method"] == "GET" and get_route_path(scope) in _STATEMENTS
                    and parse_qs(scope.get("query_string", b"")).get(b"provider") == [b"fmp"]):
                send = _statement_sender(send)
            choices = self.operations.get((get_route_path(scope), scope["method"]))
            if choices is not None:
                # Keep raw multiplicity until admission, before native filtering.
                parameters = parse_qs(scope.get("query_string", b"").decode("latin-1"),
                                      keep_blank_values=True)
                selected = parameters.get("provider", [])
                if len(selected) != 1 or selected[0] not in choices:
                    response = financial_error_response(
                        FinancialError(FinancialErrorCode.INVALID_PARAMETERS),
                        locations=(("query", "provider"),),
                    )
                    await response(scope, receive, send)
                    return
                admission = self.queries.get((get_route_path(scope), scope['method']))
                if selected == ['fmp'] and admission is not None:
                    try:
                        encoded = admit_query(parameters, *admission)
                    except FinancialError:
                        response = financial_error_response(
                            FinancialError(FinancialErrorCode.INVALID_PARAMETERS))
                        await response(scope, receive, send)
                        return
                    scope = dict(scope, query_string=encoded)
                    from qopenbb_data.financial_http_quarter import (
                        admitted_http_quarter,
                    )
                    with admitted_http_quarter(admission[0]):
                        await self.app(scope, receive, send)
                    return
        await self.app(scope, receive, send)


_STATEMENTS = {f"/api/v1/equity/fundamental/{name}" for name in ("income", "balance", "cash")}


class _Object(list):
    """JSON member pairs, including repeated names before validation."""


def _render(value, *, row=False):
    if isinstance(value, _Object):
        fields = {}
        repeated = set()
        for key, item in value:
            if key in fields:
                prior = fields[key]
                year = key == "fiscal_year" and type(prior) is int and str(prior) == item
                filing = key == "filing_date" and prior == item and (item is None or isinstance(item, str))
                if not row or key in repeated or not (year or filing):
                    raise ValueError("Ambiguous statement field")
                repeated.add(key)
            else:
                fields[key] = item
        return "{" + ",".join(json.dumps(k) + ":" + _render(v) for k, v in fields.items()) + "}"
    if isinstance(value, list):
        return "[" + ",".join(_render(item) for item in value) + "]"
    if isinstance(value, Decimal):
        return str(value)
    return json.dumps(value, allow_nan=False)


def _statement_body(body: bytes) -> bytes:
    # The installed models retain the current aliases as extras after copying them into
    # legacy fields. Their serializer then emits two identical normalized column names.
    pairs = json.loads(body, parse_float=Decimal, object_pairs_hook=_Object)
    if not isinstance(pairs, _Object) or len(dict(pairs)) != len(pairs):
        raise ValueError("Expected one statement envelope")
    parts = []
    for key, value in pairs:
        if key == "results" and type(value) is list:
            encoded = "[" + ",".join(_render(item, row=True) for item in value) + "]"
        else:
            encoded = _render(value)
        parts.append(json.dumps(key) + ":" + encoded)
    return ("{" + ",".join(parts) + "}").encode()


def _statement_sender(send: Send) -> Send:
    """Normalize native, single-body JSON before committing its length to the client."""
    start = None

    async def forward(message):
        nonlocal start
        if message["type"] == "http.response.start" and message["status"] == 200:
            headers = dict(message["headers"])
            if headers.get(b"content-type", b"").startswith(b"application/json") and b"content-encoding" not in headers:
                start = message
                return
        if start is not None:
            if message["type"] == "http.response.body" and not message.get("more_body"):
                try:
                    body = _statement_body(message["body"])
                except (ValueError, RecursionError):
                    error = financial_error_response(FinancialError(FinancialErrorCode.INVALID_RESPONSE, provider="fmp"))
                    start = dict(start, status=error.status_code, headers=error.raw_headers)
                    body = error.body
                MutableHeaders(scope=start)["content-length"] = str(len(body))
                message = dict(message, body=body)
            await send(start)
            start = None
        await send(message)

    return forward
