"""Reconstruct monitor amounts from independently selected source observations."""

from dataclasses import dataclass
from datetime import date, datetime
from fractions import Fraction
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from ..monitor.evidence import Listing, Missing, Observation, Ratio, Scale, Series


@dataclass(frozen=True)
class Expected:
    method: str
    operands: tuple[Observation, ...]
    factors: tuple[Fraction, ...]
    value: Fraction | None
    reason: str | None = None


@dataclass(frozen=True)
class Label:
    raw: Fraction
    scaled: Fraction
    scale: Scale
    precision: int
    signed_text: str
    direction: str


@dataclass(frozen=True)
class Proof:
    expected: Expected
    residual: Fraction | None
    reason: str | None
    tolerance: int = 0

    @property
    def passed(self) -> bool:
        return self.reason is None and self.residual == 0


class _Ineligible(ValueError):
    """An observation cannot support the requested measure."""


def _day(row: Observation) -> date:
    day = row.observed
    if isinstance(day, datetime):
        day = day.astimezone(ZoneInfo(row.zone)).date()
    if isinstance(row.session, date) and row.session != day:
        raise _Ineligible("session_mismatch")
    if isinstance(row.candidate, Listing) and isinstance(row.session, Missing):
        raise _Ineligible("missing_session")
    return day


def _factor(row: Observation, method: str) -> Fraction:
    factor = Fraction(row.scale)
    if factor <= 0:
        raise _Ineligible("invalid_scale")
    unit = row.unit.lower()
    if isinstance(row.candidate, Series):
        if method == "rate_bp" and unit in ("percent", "decimal"):
            return factor * (10000 if unit == "decimal" else 100)
        if method in ("points", "return_pct", "indexed") and (
            unit == "index" or unit.startswith("index ")
        ):
            return factor
        raise _Ineligible("unsupported_series_measure")
    if method not in ("native", "return_pct", "indexed", "relative_pp"):
        raise _Ineligible("unsupported_price_measure")
    if isinstance(row.currency, Missing):
        raise _Ineligible("missing_currency")
    if isinstance(row.candidate, Listing):
        if row.currency != row.candidate.currency or (
            row.basis,
            row.field,
            row.unit,
        ) != ("splits_only", "close", "currency/share"):
            raise _Ineligible("incompatible_listing")
    elif method == "relative_pp":
        raise _Ineligible("listing_required")
    return factor


def _dates(first: Observation, last: Observation) -> tuple[date, date]:
    terms = (
        "candidate",
        "field",
        "basis",
        "unit",
        "currency",
        "cadence",
        "calendar",
        "provider",
        "institution",
        "operation",
        "zone",
    )
    if any(getattr(first, key) != getattr(last, key) for key in terms):
        raise _Ineligible("incompatible_observations")
    if Fraction(first.scale) != Fraction(last.scale):
        raise _Ineligible("scale_mismatch")
    dates = _day(first), _day(last)
    if dates[0] > dates[1] or (dates[0] == dates[1] and first != last):
        raise _Ineligible("ambiguous_or_reversed_dates")
    return dates


def _validate(method, rows, local_returns):
    if len(rows) != (4 if method == "relative_pp" else 2):
        raise _Ineligible("missing_or_extra_operands")
    dates = _dates(*rows[:2])
    if method == "relative_pp":
        if dates != _dates(*rows[2:]):
            raise _Ineligible("benchmark_date_mismatch")
        listing, benchmark = rows[0], rows[2]
        if listing.cadence != benchmark.cadence or listing.basis != benchmark.basis:
            raise _Ineligible("benchmark_basis_mismatch")
        if listing.currency != benchmark.currency and local_returns is not True:
            raise _Ineligible("currency_mismatch")


def _amount(method, amounts):
    start, end = amounts[:2]
    if method in ("native", "points", "rate_bp"):
        return end - start
    if min(amounts[::2]) <= 0:
        raise _Ineligible("nonpositive_base")
    if min(amounts[1::2]) < 0:
        raise _Ineligible("negative_price")
    if method == "relative_pp":
        base, close = amounts[2:]
        return 100 * (end * base - start * close) / (start * base)
    if method == "indexed":
        return 100 * end / start
    return 100 * (end - start) / start


def reconstruct(
    method: str, operands: tuple[Observation, ...], *, local_returns: bool = False
) -> Expected:
    """Use ordered endpoints from the date checker, listing before benchmark."""
    factors = ()
    try:
        _validate(method, operands, local_returns)
        factors = tuple(_factor(row, method) for row in operands)
        amounts = tuple(
            Fraction(row.amount) * factor
            for row, factor in zip(operands, factors, strict=True)
        )
        return Expected(method, operands, factors, _amount(method, amounts))
    except (ZoneInfoNotFoundError, OverflowError):
        return Expected(method, operands, factors, None, "unresolved_source_date")
    except ValueError as exc:
        return Expected(method, operands, factors, None, str(exc))


def project(expected: Expected, scale: Scale, precision: int = 2) -> Label:
    """Round the magnitude once and preserve direction from the exact sign."""
    if expected.value is None:
        raise ValueError(expected.reason)
    if type(precision) is not int or not 0 <= precision <= 512:
        raise ValueError("invalid_precision")
    divisor = {"native": 1, "million": 10**6, "billion": 10**9}.get(scale)
    if not divisor:
        raise ValueError("invalid_scale")
    scaled = expected.value / divisor
    magnitude = abs(scaled.numerator) * 10**precision
    denominator = scaled.denominator
    while expected.method == "rate_bp" and magnitude and 2 * magnitude < denominator:
        precision += 1
        magnitude *= 10
    whole, remainder = divmod(magnitude, denominator)
    rounded = whole + int(2 * remainder >= denominator)
    digits = str(rounded).zfill(precision + 1)
    if precision:
        digits = digits[:-precision] + "." + digits[-precision:]
    sign, direction = (
        ("+", "up") if scaled > 0 else ("-", "down") if scaled else ("", "flat")
    )
    return Label(expected.value, scaled, scale, precision, sign + digits, direction)


def verify(
    expected: Expected,
    published: Fraction | str | Ratio | None,
    label: Label | None,
    *,
    scale: Scale,
    precision: int = 2,
) -> Proof:
    """Check exact equality before comparing independently projected text."""
    target = expected.value
    if target is None:
        return Proof(expected, None, expected.reason)
    if published is None:
        return Proof(expected, None, "missing_value")
    try:
        if isinstance(published, Ratio):
            numerator, denominator = (
                int(published.numerator),
                int(published.denominator),
            )
        else:
            numerator, denominator = Fraction(published).as_integer_ratio()
    except (ValueError, ZeroDivisionError):
        return Proof(expected, None, "invalid_value")
    difference = numerator * target.denominator - target.numerator * denominator
    residual = Fraction(difference, denominator * target.denominator)
    if difference:
        return Proof(expected, residual, "value_mismatch")
    if project(expected, scale, precision) != label:
        return Proof(expected, residual, "label_mismatch")
    return Proof(expected, residual, None)
