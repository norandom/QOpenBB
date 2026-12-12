"""Matched comparisons over qualified optional observations, before independent checks."""

from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime
from fractions import Fraction

from pydantic import PositiveInt

from .evidence import Contract, Missing, Observation, Record, Series


@dataclass(frozen=True)
class Difference:
    left: Observation
    right: Observation
    value: Fraction
    unit: str


def _difference(a: Observation, b: Observation, unit: str, factor: int = 1):
    value = Fraction(b.amount) * Fraction(b.scale) - Fraction(a.amount) * Fraction(
        a.scale
    )
    return Difference(a, b, value * factor, unit)


def _mismatch(a, b, fields):
    for field in fields:
        left, right = getattr(a, field), getattr(b, field)
        if isinstance(left, Missing) or left != right:
            return field
    return None


def _comparison(a: Observation, b: Observation):
    if Fraction(a.scale) <= 0 or Fraction(a.scale) != Fraction(b.scale):
        return "scale"
    return _mismatch(a, b, ("observed", "basis", "unit", "cadence"))


class Tenor(Record):
    months: PositiveInt
    observation: Observation | Missing


@dataclass(frozen=True)
class Point:
    months: int
    observation: Observation | Missing
    reason: str | None


def _tenor_error(row, day, basis):
    if isinstance(row, Missing):
        return row.reason
    if not isinstance(row.candidate, Series) or row.field != "yield":
        return "field"
    if row.basis != basis or isinstance(basis, Missing):
        return "basis"
    if row.observed != day:
        return "observed"
    if row.unit.casefold() not in ("percent", "decimal"):
        return "unit"
    if Fraction(row.scale) <= 0:
        return "scale"
    return None


def curve(
    day: date, nominal_basis: str | Missing, tenors: tuple[Tenor, ...]
) -> tuple[Point, ...]:
    """The qualified nominal universe supplies the maturity grid, including gaps."""
    counts = Counter(t.months for t in tenors)
    return tuple(
        Point(
            t.months,
            t.observation,
            "duplicate_maturity"
            if counts[t.months] > 1
            else _tenor_error(t.observation, day, nominal_basis),
        )
        for t in sorted(tenors, key=lambda x: x.months)
    )


def slope(short: Point, long: Point) -> Difference | Missing:
    if short.months >= long.months:
        return Missing(reason="maturity_order")
    a, b = short.observation, long.observation
    if isinstance(a, Missing) or isinstance(b, Missing):
        return a if isinstance(a, Missing) else b
    error = short.reason or long.reason or _comparison(a, b)
    if a.candidate == b.candidate or a.key == b.key:
        error = error or "identity"
    if a.currency != b.currency:
        error = error or "currency"
    if error:
        return Missing(reason=error)
    return _difference(a, b, "bp", 100 if a.unit.casefold() == "percent" else 10_000)


@dataclass(frozen=True)
class Settlement:
    observation: Observation
    final: bool
    break_reason: str | None


def _contract_error(row: Observation):
    contract = row.candidate
    if not isinstance(contract, Contract):
        return "contract"
    if row.field != "settlement":
        return "field"
    if type(row.observed) is not date:
        return "observed"
    for field in (
        "expiry",
        "month",
        "exchange",
        "product",
        "specification",
        "settlement",
        "multiplier",
    ):
        if isinstance(getattr(contract, field), Missing):
            return field
    if Fraction(contract.multiplier) <= 0:
        return "multiplier"
    if row.observed > contract.expiry:
        return "after_expiry"
    if isinstance(row.currency, Missing):
        return "currency"
    return None


def _break(near: Observation, deferred: Observation):
    error = _contract_error(near) or _contract_error(deferred)
    if error:
        return error
    a, b = near.candidate, deferred.candidate
    error = _mismatch(a, b, ("exchange", "product", "specification", "settlement"))
    if error:
        return error
    if Fraction(a.multiplier) != Fraction(b.multiplier):
        return "multiplier"
    if a.expiry >= b.expiry:
        return "expiry_order"
    if a.key == b.key or a.identifier == b.identifier or near.key == deferred.key:
        return "identity"
    if a.month == b.month:
        return "month"
    return _comparison(near, deferred) or _mismatch(near, deferred, ("currency",))


def spread(near: Observation, deferred: Observation) -> Difference | Missing:
    if error := _break(near, deferred):
        return Missing(reason=error)
    return _difference(near, deferred, near.unit)


def _expiry(row):
    contract = row.candidate
    if isinstance(contract, Contract) and isinstance(contract.expiry, date):
        return contract.expiry
    return None


def chain(rows: tuple[Observation, ...]) -> tuple[Settlement, ...]:
    ordered = sorted(rows, key=lambda row: _expiry(row) or date.max)
    result = []
    for i, row in enumerate(ordered):
        reason = _break(ordered[i - 1], row) if i else _contract_error(row)
        result.append(Settlement(row, row.observed == _expiry(row), reason))
    return tuple(result)


class Release(Record):
    """The initial release and any later revision occupy separate source fields."""

    actual: Observation
    prior: Observation | Missing
    revision: Observation | Missing
    consensus: tuple[Observation, ...]


@dataclass(frozen=True)
class CalendarItem:
    event: Release
    surprise: Difference | Missing


def _instant(row):
    return (
        row.published.astimezone(UTC) if isinstance(row.published, datetime) else None
    )


def _forecast_error(estimate, actual):
    if estimate.field != "consensus":
        return "field"
    if estimate.candidate != actual.candidate:
        return "definition"
    if estimate.currency != actual.currency:
        return "currency"
    return _comparison(estimate, actual)


def _surprise(event: Release) -> Difference | Missing:
    actual = event.actual
    if actual.field != "actual" or not isinstance(actual.candidate, Series):
        return Missing(reason="initial_actual")
    published = _instant(actual)
    if published is None:
        return Missing(reason="publication")
    earlier = [r for r in event.consensus if _instant(r) and _instant(r) < published]
    if not earlier:
        return Missing(reason="publication" if event.consensus else "missing_consensus")
    compatible = [r for r in earlier if not _forecast_error(r, actual)]
    if not compatible:
        return Missing(reason=_forecast_error(max(earlier, key=_instant), actual))
    latest = max(map(_instant, compatible))
    selected = [r for r in compatible if _instant(r) == latest]
    if len(selected) != 1:
        return Missing(reason="ambiguous_consensus")
    unit = "percentage points" if actual.unit.casefold() == "percent" else actual.unit
    return _difference(selected[0], actual, unit)


def release_calendar(events: tuple[Release, ...]) -> tuple[CalendarItem, ...]:
    last = datetime.max.replace(tzinfo=UTC)
    ordered = sorted(events, key=lambda event: _instant(event.actual) or last)
    return tuple(CalendarItem(event, _surprise(event)) for event in ordered)
