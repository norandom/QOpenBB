"""Private OpenBB reads. Share a reader across requests on the service event loop."""

import asyncio
import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from email.utils import parsedate_to_datetime
from hashlib import sha256
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener

from ..service.acquisition import _valid_origin
from ..service.acquisition_http import _NoRedirect
from .evidence import Receipt
from .registry import FEEDS, FMP
from .sources import Row

_MAX = 16 * 1024 * 1024
_SEARCH, _PROFILE, _HISTORY = FMP.routes
_CODES = {
    "authentication",
    "entitlement",
    "missing_data",
    "throttling",
    "timeout",
    "invalid_response",
    "upstream",
    "too_large",
}
_LOCAL = {
    "unsupported_calendar",
    "ambiguous_listing",
    "listing_changed",
    "conflicting_data",
}


class ReadError(Exception):
    def __init__(self, code: str, retry_at: datetime | None = None):
        self.code = code if code in _CODES | _LOCAL else "upstream"
        self.retry_at = retry_at
        super().__init__(self.code)


@dataclass(frozen=True)
class Response:
    rows: list[Row]
    envelope: Row
    metadata: Row
    receipt: Receipt


def _retry(value: str) -> datetime | None:
    try:
        if value.isascii() and value.isdigit():
            return datetime.now(UTC) + timedelta(seconds=int(value))
        stamp = parsedate_to_datetime(value)
        if stamp.tzinfo:
            return stamp.astimezone(UTC)
    except (ValueError, TypeError, OverflowError):
        pass
    return None


def _error(error: HTTPError) -> str:
    status = {
        401: "authentication",
        403: "entitlement",
        404: "missing_data",
        408: "timeout",
        429: "throttling",
        504: "timeout",
    }.get(error.code)
    if status:
        return status
    if error.code in (400, 502):
        try:
            code = json.loads(error.read(4097))["code"]
            if code in _CODES:
                return code
        except (ValueError, TypeError, KeyError, RecursionError):
            pass
    return "upstream"


def _worker():
    opener = build_opener(ProxyHandler({}), _NoRedirect())
    request = Request(
        sys.stdin.readline().strip(), headers={"Accept": "application/json"}
    )
    try:
        with opener.open(request, timeout=15) as response:
            if response.status == 200:
                data = response.read(_MAX + 1)
                if len(data) <= _MAX:
                    sys.stdout.buffer.write(data)
                    return 0
                code = "too_large"
            else:
                code = "missing_data" if response.status == 204 else "upstream"
    except HTTPError as error:
        with error:
            print(json.dumps([_error(error), error.headers.get("Retry-After", "")]))
            return 2
    except TimeoutError:
        code = "timeout"
    except OSError as error:
        code = (
            "timeout"
            if isinstance(getattr(error, "reason", None), TimeoutError)
            else "upstream"
        )
    print(json.dumps([code, ""]))
    return 2


async def _fetch(url: str, params: Row) -> bytes:
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        __name__,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        body, _ = await process.communicate((url + "?" + urlencode(params)).encode())
    finally:
        if process.returncode is None:
            try:
                process.kill()
            except ProcessLookupError:
                pass
            await process.communicate()
    if process.returncode == 2:
        code, retry = json.loads(body)
        raise ReadError(code, _retry(retry))
    if process.returncode:
        raise ReadError("upstream")
    return body


def _validate(route: str, params: Row):
    feed = FEEDS.get(params.get("provider"))
    if not feed or route not in feed.routes:
        raise ValueError("Unregistered route.")
    if route == _SEARCH:
        valid = (
            params.keys() == {"provider", "query", "is_symbol", "limit"}
            and type(params["limit"]) is int
            and 1 <= params["limit"] <= 50
            and type(params["is_symbol"]) is bool
            and re.fullmatch(r"[\w .,'&()+-]{1,128}", params["query"])
        )
    else:
        expected = {"provider", "symbol"}
        valid = re.fullmatch(r"[A-Z0-9][A-Z0-9.-]{0,39}", params["symbol"])
        if route != _PROFILE:
            expected.update(("start_date", "end_date"))
            start = date.fromisoformat(params["start_date"])
            end = date.fromisoformat(params["end_date"])
            valid = valid and start <= end and (end - start).days < feed.max_rows
            if route == _HISTORY:
                expected.update(("interval", "adjustment"))
                valid = (
                    valid
                    and (end.year, end.month, end.day)
                    <= (start.year + feed.max_years, start.month, start.day)
                    and params["interval"] == "1d"
                    and params["adjustment"] == "splits_only"
                )
            else:
                expected.add("use_cache")
                valid = valid and params["use_cache"] is False
        valid = valid and params.keys() == expected
    if not valid:
        raise ValueError("Invalid source parameters.")
    return feed


def _unique(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("Conflicting fields.")
    return result


def _invalid(token):
    raise ValueError("Nonfinite value.")


def _decode(body: bytes, route: str, params: Row) -> Response:
    data = json.loads(
        body,
        parse_float=Decimal,
        parse_int=Decimal,
        parse_constant=_invalid,
        object_pairs_hook=_unique,
    )
    rows = data["results"]
    provider = params["provider"]
    if (
        data["provider"] != provider
        or not isinstance(rows, list)
        or not all(isinstance(row, dict) for row in rows)
    ):
        raise ValueError("Invalid source response.")
    meta = data["extra"]["results_metadata"]["__qopenbb_financial__"]
    used = meta["effective_query"]
    if not isinstance(used, dict) or meta["provider"] != provider:
        raise ValueError("Unmatched provider.")
    if provider == FMP.provider:
        query = {k: v for k, v in params.items() if k not in {"provider", "is_symbol"}}
        if meta["dataset"] != route.removeprefix("/api/v1/") or used != query:
            raise ValueError("Unmatched request.")
    count = meta["bounds"]["returned_count"]
    if (
        not isinstance(count, Decimal)
        or count != len(rows)
        or count > params.get("limit", FEEDS[provider].max_rows)
    ):
        raise ValueError("Unmatched count.")
    digest = sha256(body).hexdigest()
    receipt = Receipt(
        key=f"{provider}:{digest}",
        provider=provider,
        operation=route.removeprefix("/api/v1/"),
        content_sha256=digest,
        acquired=meta["retrieved_at"],
    )
    if receipt.acquired > datetime.now(UTC):
        raise ValueError("Future acquisition.")
    return Response(rows, data, meta, receipt)


class Reader:
    def __init__(self):
        origin = os.environ.get("QOPENBB_MODEL_DATA_ORIGIN", "http://data-api:6900")
        if not _valid_origin(origin):
            raise ValueError("Invalid internal origin.")
        self._origin = origin.rstrip("/")
        self._slots = {name: asyncio.Lock() for name in FEEDS}
        self._retry = {}

    async def __call__(self, route: str, params: Row) -> list[Row]:
        return (await self.request(route, params)).rows

    async def request(self, route: str, params: Row) -> Response:
        params = dict(params)
        try:
            provider = _validate(route, params).provider
        except (ValueError, KeyError, TypeError):
            raise ValueError("Invalid source request.") from None
        try:
            async with asyncio.timeout(18), self._slots[provider]:
                until = self._retry.get(provider)
                if until and until > datetime.now(UTC):
                    raise ReadError("throttling", until)
                try:
                    body = await _fetch(self._origin + route, params)
                except ReadError as error:
                    if error.code == "throttling" or error.retry_at:
                        error.retry_at = error.retry_at or datetime.now(
                            UTC
                        ) + timedelta(minutes=1)
                        self._retry[provider] = error.retry_at
                    raise
                return _decode(body, route, params)
        except TimeoutError:
            raise ReadError("timeout") from None
        except PermissionError:
            raise ReadError("entitlement") from None
        except OSError:
            raise ReadError("upstream") from None
        except (
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
            RecursionError,
            ArithmeticError,
        ):
            raise ReadError("invalid_response") from None


if __name__ == "__main__":
    raise SystemExit(_worker())
