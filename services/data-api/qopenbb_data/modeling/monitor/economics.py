"""Read one authorized FRED series without resampling or transforming its values."""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from hashlib import sha256

from .contracts import Failure, Window
from .evidence import Missing, Observation, Receipt, Reference, Series
from .registry import CORE, FRED, WEEKLY, Source, calendar_for
from .sources import Row
from .transport import Reader, ReadError, Response

(_ROUTE,) = FRED.routes
_UNKNOWN = Missing(reason="FRED real-time intervals do not establish publication.")
_NO_SESSION = Missing(reason="Economic observations have date-only reference periods.")


@dataclass(frozen=True)
class NativeHistory:
    source: Source | None = None
    observations: tuple[Observation, ...] = ()
    receipt: Receipt | None = None
    missing_dates: tuple[date, ...] = ()
    failure: Failure | None = None


def _check(response: Response, source: Source, params: Row):
    symbol = source.field
    meta = response.metadata
    query = {
        "series_id": symbol,
        "symbol": symbol,
        "observation_start": params["start_date"],
        "observation_end": params["end_date"],
        "use_cache": False,
        "limit": FRED.max_rows,
        "aggregation_method": "eop",
    }
    # OpenBB includes its default aggregation method even without a frequency request.
    used = meta["effective_query"]
    bounds = meta["bounds"]
    if (
        used != query
        or used["use_cache"] is not False
        or meta["dataset"] != "economy.fred_series"
        or meta["source"]["endpoint"] != "series/observations"
        or meta["point_in_time_safe"] is not False
        or meta["transformations"] != []
        or meta["observation_date_field"] != "date"
        or meta.get("revision") is not None
        or meta.get("publication_date_field") is not None
        or bounds.get("truncated") is True
        or bounds.get("completeness") == "partial"
        or set(meta["fields"]) != {symbol}
    ):
        raise ReadError("invalid_response")
    series = response.envelope["extra"]["results_metadata"][symbol]
    field = meta["fields"][symbol]
    if (
        series["units"] != source.unit
        or series.get("institution", source.institution) != source.institution
        or series.get("revision") is not None
        or field.get("revision") is not None
        or series["frequency"] != source.cadence
        or series["seasonal_adjustment"] != source.seasonal_adjustment
        or field["source"] != "fred"
        or field["unit"] != source.unit
        or field["source_unit"] != source.unit
        or field["source_frequency"] != source.cadence
        or field["effective_frequency"] != source.cadence
        or field["seasonal_adjustment"] != source.seasonal_adjustment
        or field["value_origin"] != "provider_observation"
        or field["observation_date_field"] != "date"
        or field["aggregation"] is not None
        or field["requested_transform"] is not None
        or field.get("publication_date_field") is not None
        or field.get("availability") not in (None, "available", "unknown")
        or field.get("currency") not in (None, source.currency)
        or field["scale"] is not None
        and (not isinstance(field["scale"], Decimal) or field["scale"] != 1)
    ):
        raise ReadError("invalid_response")


def _amount(value: object) -> str | None:
    if value is None or value == ".":
        return None
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ReadError("invalid_response")
    if abs(value.adjusted()) > 128 or abs(value.as_tuple().exponent) > 128:
        raise ReadError("invalid_response")
    return format(value, "f")


def _observation(source: Source, receipt: Receipt, day: date, amount: str):
    calendar = calendar_for(source.calendar, day, day)
    digest = sha256(
        f"{source.candidate.key}:{day}:{amount}:{source.basis}".encode()
    ).hexdigest()
    return Observation(
        key=f"native:{digest}",
        provider=receipt.provider,
        operation=receipt.operation,
        acquired=receipt.acquired,
        content_sha256=digest,
        receipts=(receipt.key,),
        candidate=source.candidate,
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
        zone="unknown" if isinstance(calendar, Missing) else calendar.zone,
        session=_NO_SESSION,
        calendar=calendar if isinstance(calendar, Missing) else calendar.key,
        published=_UNKNOWN,
        vintage=source.vintage,
    )


def _normalize(source: Source, response: Response, start: date, end: date):
    values = {}
    for row in response.rows:
        if row.keys() != {"date", source.field}:
            raise ReadError("invalid_response")
        day = date.fromisoformat(row["date"])
        if (
            day.isoformat() != row["date"]
            or not start <= day <= end
            or day > response.receipt.acquired.date()
            or source.cadence == WEEKLY
            and day.weekday() != 4
        ):
            raise ReadError("invalid_response")
        value = _amount(row[source.field])
        if values.setdefault(day, value) != value:
            raise ReadError("conflicting_data")
    observations = []
    missing = []
    for day, amount in sorted(values.items()):
        if amount is None:
            missing.append(day)
        else:
            observations.append(_observation(source, response.receipt, day, amount))
    if not observations:
        raise ReadError("missing_data")
    return NativeHistory(source, tuple(observations), response.receipt, tuple(missing))


async def native(
    item: Series | Reference, window: Window, reader: Reader, *, budget: int = 2
) -> NativeHistory:
    """The gateway allocates a per-read allowance after both access checks."""
    retry_at = None
    try:
        source = CORE[item.identifier]
        if source.feed != FRED or item != source.candidate:
            raise ReadError("invalid_response")
        if type(budget) is not int or budget < FRED.cost(_ROUTE):
            raise ReadError("throttling")
        start = window.start - timedelta(days=14)
        params = {
            "provider": FRED.provider,
            "symbol": item.identifier,
            "start_date": start.isoformat(),
            "end_date": window.end.isoformat(),
            "use_cache": False,
        }
        response = await reader.request(_ROUTE, params)
        _check(response, source, params)
        return _normalize(source, response, start, window.end)
    except ReadError as error:
        code = error.code
        retry_at = error.retry_at
    except (ValueError, KeyError, TypeError, ArithmeticError, AttributeError):
        code = "invalid_response"
    return NativeHistory(
        failure=Failure(
            instruments=(item.key,),
            scope="history",
            code=code,
            retryable=code not in ("authentication", "entitlement", "too_large"),
            retry_at=retry_at,
        )
    )
