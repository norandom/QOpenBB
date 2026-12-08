"""Independent recalculation of the equity FCF yield for `issuer_equity_fcf_yield@1`.

This module owns the reference the yield must agree with before its figures
count as verified. It states the rules of design section 6 again from the
snapshot rows alone: which fiscal year is read, the parent share, parent FCF,
the yield, and every reason the yield is withheld. The market value, the
share-count note and the provider difference are recalculated in
`equity_fcf_yield_market_reference.py`, its support module (decision 52).

The yield is 100 times parent FCF over the equity market value on the
observation date. Parent FCF is the FCF of the annual FCF method, before
stock-compensation cost, after interest and before net borrowing, times the
parent share: net income less the profit attributable to noncontrolling
interests, over net income. The year is the latest fiscal period in table
`annual_fcf` whose label begins with `FY` and which ends on or before the
observation date (decision 51). An older year never stands in when that year
is withheld. Without such a year the latest period is judged, and it is
incomplete. The rows are the listing's, and the fiscal year is taken from each
row's fiscal period and period end.

The route is the reference's own. Each amount is brought to single currency
units as an exact fraction. The share and parent FCF are each formed from the
rows and rounded once, half-even, to the 38 significant digits a result states
(decision 63). The yield divides the shown parent FCF by the shown market
value, both in single units, and is rounded once in the same way, so a reader
reproduces it from the two shown figures. With FCF 3, net income 3 and a
noncontrolling profit of 2 the share is stated as 38 threes after the decimal
point, and parent FCF is exactly 1.

The reference decides for itself which of the design's reasons apply
(`applicable_reasons`), and gives a figure for the yield only when none does:

- "FCF withheld": the year lacks FCF, net income or the noncontrolling profit,
  or its row is null; or the table holds no result that is read.
- "year not validated": the year's validation status is not exactly one row
  with the value 1, the unit `code` and scale 0. A missing row, a null and any
  other value read as "calculated, not validated" (decision 41).
- "noncontrolling share undefined": net income is zero or negative. This is
  judged from net income alone (decision 16).
- "noncontrolling share outside 0 to 1": the noncontrolling profit is below
  zero or above net income. This is judged only when both are flows of one
  currency over one interval (decision 33).
- "period incomplete": the year ends after the observation date or its label
  does not begin with `FY`.
- "currencies differ": among the year's rows; among the prices that value the
  classes; or between the FCF row, a null row included, and any closing price
  read whose class is not stated unlisted, also when no market value is built
  (decision 88).
- The three reasons of the market side: "market value missing", "market value
  nonpositive" and "unlisted share class without a conversion ratio".

A year that is not validated keeps its parent share and parent FCF, and so
does a year whose denominator is missing: only the yield needs both sides.

Decision 67 is applied to the yield as follows. The reference gives no figure
for the parent share, parent FCF and the yield when a row of table
`annual_fcf` is another listing's, names a line the yield does not read, is no
`house_verified` result or states no fiscal period with its period end; when
two periods end on the latest date; when a line has two rows in the year; when
a row that states a value is no flow in a currency or covers another interval
than the other rows; or when FCF is not tagged as after interest. It gives no
figure for the yield when the market side gives none. A figure the result
contract cannot state has none (decision 61). Reasons are still decided on the
rows that were read, so a fault hides no reason.

The division tolerance is declared with the binding (decision 64) and is zero.
Both routes round the same exact quotient once to the same digits, so any
difference is a difference of method. The market value and the provider
difference are a product and a sum and are compared exactly, and the note is
compared as text.

Agreement here means "verified". Whether the fiscal year ties to the issuer's
report is the separate "validated" status, which the yield reads as an input.

The module shares the snapshot and the contract types with the method and
imports nothing from `models/issuer/`.

Follows sections 6 and 7 of design-annual-fcf.md and the accepted input-mapping.md.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from fractions import Fraction

from ...contracts.checks import Tolerance
from ...contracts.common import parse_decimal
from ...contracts.inputs import AssumptionSet
from ...contracts.v2.inputs import InputSnapshotV2, ObservationV2
from ..reference import Reference, ReferenceCalculation
from .equity_fcf_yield_market_reference import (
    DIFFER,
    MarketSide,
    market_reasons,
    market_scale,
    market_value,
    provider_difference,
    read_market_side,
    share_count_note,
    single,
)

FCF_WITHHELD, NOT_VALIDATED, INCOMPLETE = "FCF withheld", "year not validated", "period incomplete"
UNDEFINED, OUTSIDE = "noncontrolling share undefined", "noncontrolling share outside 0 to 1"
_PARENT = "issuer_annual_fcf."
_FCF, _NET_INCOME, _NONCONTROLLING, _STATUS = "fcf", "net_income", "net_income_nci", "validation_status"
_AMOUNTS = (_FCF, _NET_INCOME, _NONCONTROLLING)
_Period = tuple[date, str]  # period end and fiscal period label
_Lines = Mapping[str, list[ObservationV2]]


@dataclass(frozen=True)
class _Year:
    """The numerator's fiscal year as the reference read it."""

    sound: bool  # every row is the listing's own result of that year and can be read as stated
    reasons: frozenset[str]  # the design's reasons that leave no parent share and no parent FCF
    validated: bool
    amounts: Mapping[str, ObservationV2]  # the one valued row of each amount, where the year has it
    fcf_currency: str | None  # of the year's one FCF row, a null row included (decision 88)

    def readable(self) -> bool:
        return self.sound and not self.reasons


def _read_year(inputs: InputSnapshotV2) -> _Year:
    """Read the latest completed fiscal year of table `annual_fcf` and decide the reasons of the numerator."""
    listing = dict(inputs.provenance.query).get("listing_id")
    observed = inputs.cutoff.observation_date
    supplied = next((table.rows for table in inputs.tables if table.table_id == "annual_fcf"), ())
    results = [row for row in supplied if _is_result(row, listing)]
    period = _latest_period({(row.context.period_end, row.context.fiscal_period) for row in results}, observed)
    if period is None:
        # No year is read, so nothing states its status; without any result FCF is withheld as well.
        return _Year(False, frozenset() if results else frozenset({FCF_WITHHELD}), False, {}, None)
    lines: dict[str, list[ObservationV2]] = {}
    for row in results:
        if (row.context.period_end, row.context.fiscal_period) == period:
            lines.setdefault(row.metric_id.removeprefix(_PARENT), []).append(row)
    amounts = {line: lines[line][0] for line in _AMOUNTS
               if len(lines.get(line, ())) == 1 and lines[line][0].value is not None}
    reasons = _share_reasons(amounts.get(_NET_INCOME), amounts.get(_NONCONTROLLING))
    if any(line not in amounts and len(lines.get(line, ())) <= 1 for line in _AMOUNTS):
        reasons.add(FCF_WITHHELD)
    if len({row.context.currency for row in amounts.values()} - {None}) > 1:
        reasons.add(DIFFER)
    if period[0] > observed or not period[1].startswith("FY"):
        reasons.add(INCOMPLETE)
    status, fcf_rows = lines.get(_STATUS, []), lines.get(_FCF, [])
    # Validated is exactly one status row that states the code 1 (decision 41); it is never inferred.
    validated = len(status) == 1 and status[0].value == 1 and (
        status[0].context.unit, status[0].context.scale) == ("code", 0)
    return _Year(len(results) == len(supplied) and _one_measure(lines, amounts), frozenset(reasons), validated,
                 amounts, fcf_rows[0].context.currency if len(fcf_rows) == 1 else None)


def _is_result(row: ObservationV2, listing: str | None) -> bool:
    """Whether a row is a result of the annual FCF method for the snapshot's own listing that the yield reads."""
    context = row.context
    return (row.entity_id == listing and row.metric_id.startswith(_PARENT)
            and row.metric_id.removeprefix(_PARENT) in (*_AMOUNTS, _STATUS) and row.category == "house_verified"
            and context.fiscal_period is not None and context.period_end is not None)


def _latest_period(periods: set[_Period], observed: date) -> _Period | None:
    """The latest completed fiscal year; without one the latest period; none when two end on that date."""
    completed = {period for period in periods if period[1].startswith("FY") and period[0] <= observed}
    among = completed or periods
    last = max((ended for ended, _ in among), default=None)
    latest = [period for period in among if period[0] == last]
    return latest[0] if len(latest) == 1 else None


def _is_flow(row: ObservationV2) -> bool:
    context = row.context
    return (context.unit, context.quantity) == ("currency", "flow") and context.currency is not None


def _one_measure(lines: _Lines, amounts: Mapping[str, ObservationV2]) -> bool:
    """Whether the year's amounts are one row each, flows in a currency over one interval, FCF after interest."""
    return (all(len(lines.get(line, ())) <= 1 for line in _AMOUNTS)
            and all(_is_flow(row) for row in amounts.values())
            and len({row.context.period_start for row in amounts.values()}) <= 1
            # A cash flow before interest belongs to lenders as well and is never paired with equity.
            and (_FCF not in amounts or amounts[_FCF].context.basis == "after_interest"))


def _share_reasons(income: ObservationV2 | None, minority: ObservationV2 | None) -> set[str]:
    """Why no share of FCF can be given to the parent's shareholders."""
    if income is None or not _is_flow(income):
        return set()
    profit = single(income)
    if profit <= 0:
        # A proportional share needs positive profit (decision 16).
        return {UNDEFINED}
    comparable = minority is not None and _is_flow(minority) and (
        minority.context.currency, minority.context.period_start) == (
        income.context.currency, income.context.period_start)
    return {OUTSIDE} if comparable and not 0 <= single(minority) <= profit else set()


def _rounded(value: Fraction) -> Decimal | None:
    """A quotient as a result states it: rounded once, half-even, to 38 significant digits.

    Below one the 38th decimal place is the last. None when a result cannot state the
    figure: a magnitude below 1E-38, which is not rounded to zero, or of 1E+38 and above.
    """
    if value == 0:
        return Decimal(0)
    leading = len(str(abs(value.numerator))) - len(str(value.denominator))
    # The digit counts place the leading digit within one position.
    if abs(value) < Fraction(10) ** leading:
        leading -= 1
    if leading < -38:
        return None
    last = max(leading - 37, -38)
    units = round(value / Fraction(10) ** last)
    try:
        return parse_decimal(Decimal((int(units < 0), tuple(int(digit) for digit in str(abs(units))), last)))
    except ValueError:
        return None


def _parent_share_exactly(year: _Year) -> Fraction | None:
    if not year.readable():
        return None
    profit = single(year.amounts[_NET_INCOME])
    return (profit - single(year.amounts[_NONCONTROLLING])) / profit


def _parent_share(year: _Year, side: MarketSide) -> Decimal | None:
    share = _parent_share_exactly(year)
    return None if share is None else _rounded(share)


def _parent_fcf(year: _Year, side: MarketSide) -> Decimal | None:
    """FCF times the parent share at the scale of the FCF row, from the rows and not from the shown share."""
    share = _parent_share_exactly(year)
    return None if share is None else _rounded(Fraction(year.amounts[_FCF].value) * share)


def _reasons(year: _Year, side: MarketSide) -> frozenset[str]:
    """Every design reason the yield is withheld for."""
    reasons = set(year.reasons | market_reasons(side))
    if not year.validated:
        reasons.add(NOT_VALIDATED)
    # FCF and a price in two currencies do not divide, whatever else withholds the yield (decision 88).
    if year.fcf_currency is not None and side.currencies - {year.fcf_currency}:
        reasons.add(DIFFER)
    return frozenset(reasons)


def _yield(year: _Year, side: MarketSide) -> Decimal | None:
    """100 x the shown parent FCF / the shown market value, both in single currency units."""
    parent_fcf, house = _parent_fcf(year, side), market_value(side)
    if parent_fcf is None or house is None or _reasons(year, side):
        return None
    cash_flow = Fraction(parent_fcf) * Fraction(10) ** year.amounts[_FCF].context.scale
    return _rounded(100 * cash_flow / (Fraction(house) * Fraction(10) ** market_scale(side)))


def applicable_reasons(inputs: InputSnapshotV2, assumptions: AssumptionSet) -> frozenset[str]:
    """The design's reasons, by their words in design section 6, for which the yield of a snapshot is withheld."""
    return _reasons(_read_year(inputs), read_market_side(inputs, assumptions))


def _calculation(figure: Callable[[_Year, MarketSide], Decimal | str | None]) -> ReferenceCalculation:
    """A reference calculator: read both sides independently and state one figure."""
    def calculate(inputs: InputSnapshotV2, assumptions: AssumptionSet) -> Decimal | str | None:
        return figure(_read_year(inputs), read_market_side(inputs, assumptions))
    return calculate


def equity_fcf_yield_reference() -> Reference:
    """The independent reference of `issuer_equity_fcf_yield@1`, with the tolerance of its quotients."""
    figures: dict[str, Callable[[_Year, MarketSide], Decimal | str | None]] = {
        "equity_market_value": lambda year, side: market_value(side),
        "share_count_note": lambda year, side: share_count_note(side),
        "provider_market_capitalization_difference": lambda year, side: provider_difference(side),
        "parent_share": _parent_share,
        "parent_fcf": _parent_fcf,
        "equity_fcf_yield": _yield,
    }
    # The bound of a division is declared here and not in the method descriptor (decision 64). It is
    # zero: both routes state the same quotient, rounded once to 38 significant digits (decision 63).
    quotients = {"parent_share": "ratio", "parent_fcf": "currency", "equity_fcf_yield": "percent"}
    tolerances = {name: Tolerance(unit=unit, scale=0, absolute=Decimal(0), relative=Decimal(0))
                  for name, unit in quotients.items()}
    return Reference("1", {name: _calculation(figure) for name, figure in figures.items()}, tolerances)
