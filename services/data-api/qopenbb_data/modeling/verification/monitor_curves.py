"""Reconstruct ordered differences from qualified optional market records."""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from fractions import Fraction
from typing import Protocol

from ..monitor.evidence import Contract, Missing, Observation, Series
from .monitor import Expected


class Maturity(Protocol):
    months: int
    observation: Observation | Missing


@dataclass(frozen=True)
class ExpectedDifference(Expected):
    unit: str = ""

    def matches(self, finding) -> bool:
        return (
            not isinstance(finding, Missing)
            and self.operands == (finding.left, finding.right)
            and self.unit == finding.unit
            and self.value == finding.value
        )


def _compatible(a, b):
    return (
        a.key != b.key
        and a.observed == b.observed
        and a.currency == b.currency
        and a.unit == b.unit
        and a.basis == b.basis
        and a.cadence == b.cadence
        and Fraction(a.scale) == Fraction(b.scale) > 0
    )


def _expected(method, a, b, unit, conversion=1):
    factor = conversion * Fraction(a.scale)
    delta = (Fraction(b.amount) - Fraction(a.amount)) * factor
    return ExpectedDifference(method, (a, b), (factor, factor), delta, unit=unit)


def _contract(row):
    contract = row.candidate
    if not isinstance(contract, Contract) or row.field != "settlement":
        return None
    if type(row.observed) is not date or isinstance(row.currency, Missing):
        return None
    if not isinstance(contract.expiry, date) or row.observed > contract.expiry:
        return None
    if isinstance(contract.month, Missing) or isinstance(contract.multiplier, Missing):
        return None
    multiplier = Fraction(contract.multiplier)
    terms = (
        contract.product,
        contract.specification,
        contract.exchange,
        contract.settlement,
    )
    if multiplier > 0 and all(isinstance(value, str) for value in terms):
        return terms, multiplier
    return None


def reconstruct_spread(
    near: Observation, deferred: Observation
) -> ExpectedDifference | None:
    terms = _contract(near)
    if not terms or terms != _contract(deferred) or not _compatible(near, deferred):
        return None
    a, b = near.candidate, deferred.candidate
    if (
        a.key == b.key
        or a.identifier == b.identifier
        or a.month == b.month
        or a.expiry >= b.expiry
    ):
        return None
    return _expected("spread", near, deferred, near.unit)


def reconstruct_slope(
    day: date,
    nominal_basis: str | Missing,
    grid: tuple[Maturity, ...],
    short: int,
    long: int,
) -> ExpectedDifference | None:
    """Resolve both maturities on the qualified nominal grid without interpolating gaps."""
    if short >= long or isinstance(nominal_basis, Missing):
        return None
    legs = []
    for maturity in (short, long):
        rows = [item.observation for item in grid if item.months == maturity]
        if len(rows) != 1 or isinstance(rows[0], Missing):
            return None
        row = rows[0]
        if not isinstance(row.candidate, Series) or row.field != "yield":
            return None
        if row.observed != day or row.basis != nominal_basis:
            return None
        legs.append(row)
    a, b = legs
    conversion = {"percent": 100, "decimal": 10000}.get(a.unit.casefold())
    if not conversion or not _compatible(a, b) or a.candidate.key == b.candidate.key:
        return None
    return _expected("slope", a, b, "bp", conversion)


def reconstruct_surprise(
    actual: Observation, consensus: tuple[Observation, ...]
) -> ExpectedDifference | None:
    """Use only the first actual and a unique final comparable pre-release forecast."""
    if actual.field != "actual" or not isinstance(actual.candidate, Series):
        return None
    if not isinstance(actual.published, datetime):
        return None
    release = actual.published.astimezone(UTC)
    candidates = {}
    for estimate in consensus:
        if estimate.field != "consensus" or estimate.candidate != actual.candidate:
            continue
        if not isinstance(estimate.published, datetime) or not _compatible(
            estimate, actual
        ):
            continue
        stamp = estimate.published.astimezone(UTC)
        if stamp < release:
            candidates.setdefault(stamp, []).append(estimate)
    if not candidates or len(latest := candidates[max(candidates)]) != 1:
        return None
    unit = "percentage points" if actual.unit.casefold() == "percent" else actual.unit
    return _expected("surprise", latest[0], actual, unit)
