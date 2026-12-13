"""Reconfirm an authorized listing before accepting symbol-only FMP history."""

import asyncio
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from hashlib import sha256

from .contracts import Failure, Window
from .evidence import Listing, Missing, Observation, Receipt
from .registry import CORE, FMP, Source, calendar_for, stock_source
from .sources import Row, _match
from .transport import Reader, ReadError, Response

_SEARCH, _PROFILE, _HISTORY = FMP.routes
_UNKNOWN = Missing(reason="FMP supplied no publication or vintage evidence.")


@dataclass(frozen=True)
class History:
    observations: tuple[Observation, ...] = ()
    receipt: Receipt | None = None
    failure: Failure | None = None
    provider_exchange: str | None = None


async def _confirm(item: Listing, reader: Reader) -> tuple[Source, str]:
    symbol = item.ticker
    source = CORE.get(symbol) or stock_source(item)
    if source.candidate != item:
        raise ValueError("Unregistered listing.")
    search = await reader.request(
        _SEARCH, {"provider": "fmp", "query": symbol, "is_symbol": True, "limit": 50}
    )
    matches = [row for row in search.rows if row.get("symbol") == symbol]
    if not matches:
        raise ReadError("missing_data")
    if len(matches) != 1 or search.metadata["bounds"].get("truncated") is True:
        raise ReadError("ambiguous_listing")
    profiles = await reader(_PROFILE, {"provider": "fmp", "symbol": symbol})
    if len(profiles) != 1:
        raise ReadError("ambiguous_listing")
    found = _match(matches[0], profiles[0])
    if item.instrument_type == "stock":
        if found != item:
            raise ReadError("listing_changed")
    else:
        # Only the registered funds document FMP's AMEX code for NYSE Arca.
        if (
            not isinstance(found.share_class, Missing)
            or found.exchange not in ("AMEX", item.exchange)
            or any(
                getattr(found, field) != getattr(item, field)
                for field in (
                    "ticker",
                    "issuer",
                    "currency",
                    "instrument_type",
                )
            )
        ):
            raise ReadError("listing_changed")
    return source, found.exchange


def _check(response: Response, source: Source):
    meta = response.metadata
    bounds = meta["bounds"]
    fields = meta["fields"]
    transformations = meta.get("transformations", [])
    if (
        not isinstance(bounds, dict)
        or not isinstance(fields, dict)
        or not isinstance(fields.get("close"), dict)
        or not isinstance(meta.get("source"), dict)
        or not isinstance(transformations, list)
        or not all(isinstance(entry, dict) for entry in transformations)
    ):
        raise ReadError("invalid_response")
    field = fields["close"]
    if (
        meta["source"]["endpoint"] != "historical-price-eod/full"
        or meta["point_in_time_safe"] is not False
        or (bounds.get("truncated") is not None and bounds["truncated"] is not False)
        or bounds.get("completeness") == "partial"
        or any(t["affected_fields"] != ["change_percent"] for t in transformations)
        or field.get("availability", "available") != "available"
        or field["effective_frequency"] != "daily"
        or field["period_basis"] != "daily"
        or field["observation_date_field"] != "date"
        or field.get("requested_transform") is not None
        or field["unit"] != source.unit
        or not isinstance(field["scale"], Decimal)
        or field["scale"] != 1
        or field.get("currency") not in (None, source.currency)
        or field["value_origin"] != "provider_observation"
        or meta.get("revision") is not None
        or meta.get("observation_date_field", "date") != "date"
    ):
        raise ValueError("Invalid close metadata.")


def _row(row: Row, item: Listing, exchange: str, start: date, end: date):
    expected = {
        "symbol": item.ticker,
        "currency": item.currency,
        "interval": "1d",
        "adjustment": "splits_only",
        "revision": None,
        "basis": "splits_only",
        "frequency": "1d",
        "scale": Decimal(1),
        "session": row["date"],
        "share_class": None
        if isinstance(item.share_class, Missing)
        else item.share_class,
        "instrument_type": item.instrument_type,
        "unit": "currency/share",
    }
    if any(row.get(k, v) != v for k, v in expected.items()) or row.get(
        "exchange", exchange
    ) not in (exchange, item.exchange):
        raise ValueError("Unmatched price.")
    day = date.fromisoformat(row["date"])
    value = row["close"]
    if row["date"] != day.isoformat() or not start <= day <= end:
        raise ValueError("Invalid date.")
    if not isinstance(value, Decimal) or not value.is_finite() or value < 0:
        raise ValueError("Invalid close.")
    if abs(value.adjusted()) > 128 or abs(value.as_tuple().exponent) > 128:
        raise ValueError("Unsupported precision.")
    return day, format(value, "f")


def _observations(
    source: Source, exchange: str, response: Response, start: date, end: date
):
    item = source.candidate
    receipt = response.receipt
    values = {}
    for row in response.rows:
        day, amount = _row(row, item, exchange, start, end)
        if values.setdefault(day, amount) != amount:
            raise ReadError("conflicting_data")
    result = []
    for day, amount in sorted(values.items()):
        calendar = calendar_for(source.calendar, day, day)
        if isinstance(calendar, Missing):
            raise ReadError("unsupported_calendar")
        if day not in calendar.sessions or day > receipt.acquired.date():
            raise ValueError("Invalid session.")
        key = sha256(f"{item.key}:{day}:{amount}:{source.basis}".encode()).hexdigest()
        result.append(
            Observation(
                key=f"close:{key}",
                provider=item.provider,
                operation=receipt.operation,
                acquired=receipt.acquired,
                content_sha256=key,
                receipts=(receipt.key,),
                candidate=item,
                field=source.field,
                institution=source.institution,
                revision=None,
                amount=amount,
                scale="1",
                unit=source.unit,
                currency=source.currency,
                basis=source.basis,
                cadence=source.cadence,
                observed=day,
                zone=calendar.zone,
                session=day,
                calendar=calendar.key,
                published=_UNKNOWN,
                vintage=_UNKNOWN,
            )
        )
    return tuple(result)


async def _history(source: Source, exchange: str, start: date, end: date, reader: Reader):
    response = await reader.request(
        _HISTORY,
        {
            "provider": "fmp",
            "symbol": source.candidate.ticker,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "interval": "1d",
            "adjustment": "splits_only",
        },
    )
    _check(response, source)
    if not response.rows:
        raise ReadError("missing_data")
    observations = _observations(source, exchange, response, start, end)
    return History(observations, response.receipt, provider_exchange=exchange)


async def closes(item: Listing, window: Window, reader: Reader) -> History:
    """Acquire one server-selected listing after the gateway authorizes both access scopes."""
    retry_at = None
    exchange = None
    try:
        async with asyncio.timeout(55):
            calendar = calendar_for(item.exchange, window.start, window.end)
            if isinstance(calendar, Missing):
                raise ReadError("unsupported_calendar")
            start = max(calendar.start, window.start - timedelta(days=14))
            source, exchange = await _confirm(item, reader)
            return await _history(source, exchange, start, window.end, reader)
    except ReadError as error:
        code = error.code
        retry_at = error.retry_at
    except TimeoutError:
        code = "timeout"
    except (ValueError, KeyError, TypeError, ArithmeticError):
        code = "invalid_response"
    return History(
        provider_exchange=exchange,
        failure=Failure(
            instruments=(item.key,),
            scope="history",
            code=code,
            retryable=code
            not in (
                "authentication",
                "entitlement",
                "too_large",
                "unsupported_calendar",
                "listing_changed",
                "ambiguous_listing",
            ),
            retry_at=retry_at,
        )
    )
