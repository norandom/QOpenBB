"""Acquire normalized evidence only for a currently entitled, resolved source."""

import asyncio
import re
from dataclasses import dataclass

from . import contracts as api
from . import economics, prices, sources
from .evidence import Listing, Observation, Receipt
from .registry import CORE, Source, stock_source
from .transport import ReadError

STOCK = re.compile(
    r"fmp:(?P<venue>[A-Z0-9_]+):(?P<symbol>[A-Z0-9][A-Z0-9.-]{0,39}):"
    r"(?P<currency>[A-Z]{3}):(?:identified:)?[0-9a-f]{64}"
)


def registered(key):
    return next((s for s in CORE.values() if s.candidate.key == key), None)


@dataclass(frozen=True)
class Read:
    source: Source | None = None
    rows: tuple[Observation, ...] = ()
    receipts: tuple[Receipt, ...] = ()
    failure: api.Failure | None = None


def _denied(key, code, retry_at=None):
    return Read(
        failure=api.Failure(
            instruments=(key,),
            scope="history",
            code=code,
            retryable=code
            in {"timeout", "throttling", "upstream", "missing_data", "superseded"},
            retry_at=retry_at,
        )
    )


def registered_for_role(key, request):
    source = registered(key)
    if not source:
        return None
    query = api.Query(
        schema_version=request.schema_version,
        guide_sha256=request.guide_sha256,
        text=source.candidate.identifier,
        limit=50,
        role=request.role,
    )
    return source if source.candidate in sources._registered(query) else None


async def _lookup(key, request, reader):
    if source := registered_for_role(key, request):
        return source
    match = STOCK.fullmatch(key)
    if match and request.role == "equities":
        query = api.Query(
            schema_version=request.schema_version,
            guide_sha256=request.guide_sha256,
            text=match["symbol"],
            # History separately reconfirms that there is exactly one match across 50 hits.
            limit=1,
            role=request.role,
        )
        choices = await sources.resolve(query, reader, deployment=True, principal=True)
        for candidate in choices.candidates:
            if candidate.key == key:
                return stock_source(candidate)
    return None


async def _acquire(key, request, grants, reader):
    if key.partition(":")[0] not in grants:
        return _denied(key, "entitlement")
    try:
        async with asyncio.timeout(50):
            source = await _lookup(key, request, reader)
            if not source:
                return _denied(key, "unresolved_identity")
            item = source.candidate
            load = prices.closes if isinstance(item, Listing) else economics.native
            result = await load(item, request.window, reader)
            if isinstance(result, prices.History) and result.failure and not result.provider_exchange:
                return Read(failure=result.failure)
            return Read(
                source,
                result.observations,
                (result.receipt,) if result.receipt else (),
                result.failure,
            )
    except ReadError as error:
        return _denied(key, error.code, error.retry_at)
    except TimeoutError:
        return _denied(key, "timeout")
    except (ValueError, KeyError, TypeError, ArithmeticError):
        return _denied(key, "invalid_response")
