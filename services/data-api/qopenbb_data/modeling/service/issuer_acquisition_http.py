"""Cancellable transport for the installed annual issuer data routes."""

import asyncio
import json
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener

from .acquisition import AcquisitionError
from .acquisition_http import MAX_RESPONSE_BYTES, _NoRedirect

_FAILURES = {
    1: "upstream",
    2: "missing_data",
    3: "invalid_response",
    4: "entitlement",
    5: "throttling",
    6: "timeout",
}


@dataclass(frozen=True)
class RouteCapture:
    endpoint: str
    query: tuple[tuple[str, str], ...]
    retrieved_at: datetime
    response_digest: str
    rows: tuple[dict, ...]
    extra: object

    def provenance(self) -> dict:
        return {
            "provider": "fmp", "endpoint": self.endpoint, "query": self.query,
            "retrieved_at": self.retrieved_at, "response_digest": self.response_digest,
        }


def decode_capture(
    body: bytes, endpoint: str, query: tuple[tuple[str, str], ...], checkpoint: Callable[[], float],
) -> RouteCapture:
    """Keep JSON number precision and bound validation on untrusted route bodies."""
    if not isinstance(body, bytes) or len(body) > MAX_RESPONSE_BYTES:
        raise ValueError("Invalid response body.")
    retrieved_at = datetime.now(UTC)

    def number(token: str) -> Decimal:
        if len(token) > 128:
            raise ValueError("Response number exceeds the token limit.")
        return Decimal(token)

    def constant(_token: str) -> None:
        raise ValueError("Non-finite response number.")

    def unique_object(pairs: list[tuple[str, object]]) -> dict:
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("Duplicate response property.")
        return result

    payload = json.loads(
        body, parse_float=number, parse_int=number, parse_constant=constant,
        object_pairs_hook=unique_object,
    )
    _check_depth(payload, checkpoint)
    if not isinstance(payload, dict) or payload.get("provider") != "fmp":
        raise ValueError("Invalid provider result envelope.")
    rows = payload.get("results")
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("Invalid result rows.")
    return RouteCapture(endpoint, query, retrieved_at, sha256(body).hexdigest(), tuple(rows), payload.get("extra"))


def _check_depth(value: object, checkpoint: Callable[[], float], depth: int = 0) -> None:
    if depth > 32:
        raise ValueError("Response exceeds the nesting limit.")
    checkpoint()
    if isinstance(value, dict):
        for item in value.values():
            _check_depth(item, checkpoint, depth + 1)
    elif isinstance(value, list):
        for item in value:
            _check_depth(item, checkpoint, depth + 1)


async def fetch(url: str, query: tuple[tuple[str, str], ...]) -> bytes:
    """Run blocking HTTP in a process the acquisition deadline can stop."""
    process = await asyncio.create_subprocess_exec(
        sys.executable, "-m", __name__, url + "?" + urlencode(query),
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        body, _ = await process.communicate()
    finally:
        if process.returncode is None:
            try:
                process.kill()
            except ProcessLookupError:
                pass
            await process.communicate()
    if process.returncode:
        raise AcquisitionError(_FAILURES.get(process.returncode, "upstream"))
    return body


def _http_failure(error: HTTPError) -> int:
    if error.code in {401, 403, 404, 408, 429, 504}:
        return {401: 4, 403: 4, 404: 2, 408: 6, 429: 5, 504: 6}[error.code]
    if error.code not in {400, 502}:
        return 1
    try:
        body = error.read(4097)
        payload = json.loads(body) if len(body) <= 4096 else None
    except (OSError, ValueError, RecursionError):
        return 1
    if not isinstance(payload, dict) or payload.get("provider") != "fmp":
        return 1
    code = payload.get("code")
    if not isinstance(code, str):
        return 1
    return {
        "authentication": 4, "entitlement": 4, "invalid_response": 3,
        "missing_data": 2, "throttling": 5, "timeout": 6,
    }.get(code, 1)


def _main() -> int:
    opener = build_opener(ProxyHandler({}), _NoRedirect())
    request = Request(sys.argv[1], headers={"Accept": "application/json", "Accept-Encoding": "identity"})
    try:
        with opener.open(request, timeout=30) as response:
            if response.status == 204:
                return 2
            if response.status != 200:
                return 1
            body = response.read(MAX_RESPONSE_BYTES + 1)
    except HTTPError as error:
        with error:
            return _http_failure(error)
    except URLError as error:
        return 6 if isinstance(error.reason, TimeoutError) else 1
    except TimeoutError:
        return 6
    except (OSError, ValueError):
        return 1
    if len(body) > MAX_RESPONSE_BYTES:
        return 3
    sys.stdout.buffer.write(body)
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
