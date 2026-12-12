"""Exact method v1 candidates from qualified observations and resolved calendars."""

from dataclasses import dataclass, replace
from datetime import date, datetime
from fractions import Fraction
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .evidence import Listing, Missing, Observation, Series
from .schedule import Dates

Method = Literal["rate_bp", "points", "native", "return_pct", "indexed"]
CurrencyMode = Literal["same_currency", "local_returns"]
Rows = tuple[Observation, ...]


@dataclass(frozen=True)
class Change:
    method: Method | Literal["relative_pp"]
    start: date | None
    end: date | None
    operands: Rows
    value: Fraction | None
    reason: str | None


@dataclass(frozen=True)
class Comparison:
    listing: tuple[Change, ...]
    benchmark: tuple[Change, ...]
    relative: Change
    currency_mode: CurrencyMode


def _index(rows: Rows) -> dict[date | None, list[Observation]]:
    days = {}
    for row in rows:
        day = row.observed
        if isinstance(day, datetime):
            try:
                day = day.astimezone(ZoneInfo(row.zone)).date()
            except (ZoneInfoNotFoundError, ValueError, OverflowError, OSError):
                # The instant's UTC date need not be the source session.
                day = None
        days.setdefault(day, []).append(row)
    return days


def _basis(row: Observation):
    return (
        row.candidate,
        row.provider,
        row.institution,
        row.operation,
        row.field,
        row.unit,
        Fraction(row.scale),
        row.currency,
        row.basis,
        row.cadence,
        row.zone,
        row.calendar,
    )


def _eligibility(method: Method, row: Observation) -> str | None:
    candidate = row.candidate
    unit = row.unit.casefold()
    if Fraction(row.scale) <= 0:
        return "invalid_scale"
    if isinstance(candidate, Series):
        if unit in ("percent", "decimal"):
            return None if method == "rate_bp" else "rate_method_required"
        if unit == "index" or unit.startswith("index "):
            return (
                None
                if method in ("points", "return_pct", "indexed")
                else "index_method_required"
            )
        return "unknown_series_unit"
    if method not in ("native", "return_pct", "indexed"):
        return "price_method_required"
    if isinstance(row.currency, Missing):
        return "unknown_currency"
    if isinstance(candidate, Listing):
        if candidate.currency != row.currency:
            return "currency_mismatch"
        if (
            row.field != "close"
            or row.basis != "splits_only"
            or row.unit != "currency/share"
        ):
            return "unsupported_close"
    return None


def _compute(method: Method, a: Observation, b: Observation):
    start = Fraction(a.amount) * Fraction(a.scale)
    end = Fraction(b.amount) * Fraction(b.scale)
    if method == "rate_bp":
        factor = 100 if a.unit.casefold() == "percent" else 10_000
        return (end - start) * factor, None
    if method in ("native", "points"):
        return end - start, None
    if start <= 0:
        return None, "nonpositive_base"
    if end < 0:
        return None, "negative_price"
    return 100 * end / start - (100 if method == "return_pct" else 0), None


def _pair(method, days, start, end, reason):
    first = tuple(days.get(start, ())) if start else ()
    last = tuple(days.get(end, ())) if end else ()
    operands = first if start == end else first + last
    value = None
    if reason is None:
        if start is None or end is None or start > end:
            reason = "missing_or_reversed_dates"
        elif (not first or not last) and None in days:
            reason = "unresolved_source_date"
            operands = first + tuple(days[None]) + last
        elif not first or not last:
            reason = "missing_endpoint"
        elif len(first) != 1 or len(last) != 1:
            reason = "ambiguous_endpoint"
        elif _basis(first[0]) != _basis(last[0]):
            reason = "incompatible_basis"
        elif isinstance(first[0].candidate, Listing) and (
            first[0].session != start or last[0].session != end
        ):
            reason = "session_mismatch"
        else:
            reason = _eligibility(method, first[0])
            if reason is None:
                value, reason = _compute(method, first[0], last[0])
    return Change(method, start, end, operands, value, reason)


def change(
    method: Method,
    rows: Rows,
    dates: Dates,
    horizon: Literal["window", "previous"] = "window",
) -> Change:
    """Supply one qualified instrument and its expected dates, including any prior session."""
    start = dates.previous if horizon == "previous" else dates.start
    return _pair(method, _index(rows), start, dates.end, dates.reason)


def indexed_path(rows: Rows, dates: Dates) -> tuple[Change, ...]:
    days = _index(rows)
    return tuple(
        _pair("indexed", days, dates.start, day, dates.reason) for day in dates.sessions
    )


def _comparison_reason(left: Observation, right: Observation, mode: CurrencyMode):
    if not isinstance(left.candidate, Listing) or not isinstance(
        right.candidate, Listing
    ):
        return "listing_required"
    if (
        left.basis != right.basis
        or left.unit != right.unit
        or left.cadence != right.cadence
    ):
        return "incompatible_benchmark"
    if mode not in ("same_currency", "local_returns"):
        return "unsupported_currency_mode"
    if left.currency != right.currency and mode != "local_returns":
        return "currency_mismatch"
    return None


def compare(
    listing: Rows,
    benchmark: Rows,
    dates: Dates,
    currency_mode: CurrencyMode = "same_currency",
) -> Comparison:
    """Use a precomputed common schedule. Interior gaps do not change either base."""
    left = change("return_pct", listing, dates)
    right = change("return_pct", benchmark, dates)
    paths = indexed_path(listing, dates), indexed_path(benchmark, dates)
    incompatibility = None
    if dates.sessions:
        a, b = paths[0][0], paths[1][0]
        incompatibility = (
            a.reason
            or b.reason
            or _comparison_reason(a.operands[0], b.operands[0], currency_mode)
        )
    if incompatibility:
        paths = tuple(
            tuple(
                replace(p, value=None, reason=p.reason or incompatibility) for p in path
            )
            for path in paths
        )
    reason = left.reason or right.reason or incompatibility
    value = None
    if reason is None and left.value is not None and right.value is not None:
        value = left.value - right.value
    relative = Change(
        "relative_pp",
        dates.start,
        dates.end,
        left.operands + right.operands,
        value,
        reason,
    )
    return Comparison(*paths, relative, currency_mode)
