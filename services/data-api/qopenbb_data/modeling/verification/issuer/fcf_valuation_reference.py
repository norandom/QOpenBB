"""Independent recalculation of the equity value for `issuer_fcf_valuation@1`.

This module owns the reference the valuation must agree with before its
figures count as verified. It takes the other route of design section 7. The
method discounts each year's equity cash flow and the terminal value in closed
form, by a power of one plus the cost of equity. The reference rolls value
back one year at a time: the value at the end of a year is the value at the
end of the next year plus that year's cash flow, over one plus the cost of
equity. Rolling the terminal value back through five years without cash flows
gives its present value, and rolling the five cash flows back from nothing
gives the present value of the explicit years. The two add to the roll of
both together, so they agree with the method only if every discount step and
the terminal value are consistent.

The year-six cash flow is stated here from decision 43 and the accepted input
mapping, in the statement sign of the rows and in another arrangement than the
method's: year five's recurring lines repeat, and growth is earned on those
lines, less the closing operating working capital that must grow with the
business, plus the debt that grows under the leverage policy. The equity cash
flow of a year is its FCF plus its net borrowing, a repayment being negative.

What the reference shares with the method is the input only: the snapshot, its
assumption set and the contract types they are built from. It imports nothing
from `models/issuer/` and no helper of another reference.

Sums and products are exact and are compared without a tolerance: the five
equity cash flows and the year-six cash flow. The terminal value, the two
present values and the equity value rest on a division and are compared within
the tolerance declared here with the reference binding (decision 64). The two
notes are texts and are compared for equality. Like the method, the reference
states a quotient at 38 significant digits, rolls the terminal value back as
stated and adds the equity value from the stated present values, so that a
reader reproduces each figure from the figures shown (decision 63, requirement
4.6).

Rows that are not the snapshot's own listing give no figure at all, so the
saved evidence states none. This is decision 67 applied to the valuation: the
predecessor rows name a listing and five different fiscal years, so the
identity the reference checks is the listing, which the snapshot records in
its provenance; a snapshot that records none has no figure. A valuation the reference cannot read by its own statement has
no figure either: a year without exactly one valued row of a line it reads, or
rows in more than one currency or scale. No input has a built-in default. A
rate out of bounds (decision 65) or missing leaves every figure that uses a
rate without a reference figure. Growth at or above the cost of equity leaves
the terminal value and what rests on it without one, as does a negative debt
at the end of year five for year six (decision 66), an unknown leverage policy
and, for the equity value, a claim that is not stated. A figure the result
contract cannot state is not stated here (decision 61).

The reference does not judge the following, and for each the method's
withholding stands: the fiscal periods of the rows and the sequence of the
five year tables from the valuation date, which is the method's check alone, the basis tag of FCF, whether a row is a verified annual FCF
result, a line in a table the valuation does not read, who supplied an
assumption and in which unit, the currency and scale stated for the monetary
assumptions, a negative monetary amount, and a term of a trace the result
contract cannot state. The lifecycle never shows a figure the method withheld.
The saved evidence of such an output then reads `mismatch` and states the
reference's figure, because the reference could add the rows.

Agreement here means "verified". Whether a fiscal year ties to the issuer's
reports is the separate "validated" status of the annual FCF method.

Follows sections 5 and 7 of design-annual-fcf.md and the accepted input-mapping.md.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext

from ...contracts.checks import Tolerance
from ...contracts.inputs import Assumption, AssumptionSet, InputSnapshot
from ..reference import Reference, ReferenceCalculation

_YEARS = 5
_PARENT = "issuer_annual_fcf."
# Profit, the charges added back and the payments of year five, each in statement sign: a
# charge is positive and a payment negative, so the cash they leave is their plain sum.
_PROFIT = ("net_income",)
_CHARGES = (
    "da_ppe", "da_intangibles", "da_right_of_use", "noncash_stock_compensation",
    "noncash_stock_compensation_cash_settled", "noncash_deferred_tax", "noncash_impairment",
    "noncash_other_named_items",
)
_PAYMENTS = ("stock_compensation_cash_paid", "capex_ppe", "capex_intangibles", "lease_principal")
_REPEATED = (*_PROFIT, *_CHARGES, *_PAYMENTS)
_WORKING_CAPITAL, _FCF, _BORROWING = "closing_operating_working_capital", "fcf", "net_borrowing"
_DEBT_GROWS, _DEBT_FLAT = "debt_grows_with_terminal_growth", "debt_held_flat"
_QUOTIENTS = ("terminal_value", "present_value_explicit_years", "present_value_terminal_value", "equity_value")
# An input amount has up to 38 significant digits between 1E-38 and 1E+38, and a rate as many.
# Sums of such amounts times a rate need fewer than 120 digits, so this precision never rounds
# one, and a quotient keeps more than 80 guard digits beyond the 38 a result states.
_WIDE = Context(prec=200)
# What a result can state (decisions 61 and 63): 38 significant digits, half-even, at most 38
# decimal places, and a magnitude from 1E-38 to below 1E+38.
_SIGNIFICANT = Context(prec=38, rounding=ROUND_HALF_EVEN)
_SMALLEST, _TOO_LARGE = Decimal("1E-38"), Decimal("1E+38")
# The division tolerance (decisions 64 and 71). The installed yield states an absolute bound of
# 0.00000001 in its unit, percent, with no relative part. An amount has no fixed magnitude in
# which an absolute bound could be stated, so the bound here is relative: one part in 1E30 of the
# recalculated figure, by owner decision 71. Both routes state a quotient at 38 significant
# digits, and the reference follows the stating rule of decision 63, so they state the same
# digits unless the exact figure lies half-way between two last places. They then differ by one
# unit of the last place, which is inside the bound only for a figure of 1E-8 or more and is
# otherwise refused as a mismatch, the safe direction. A discount step applied once more or once
# less moves a present value by about the cost of equity itself, and a term left out by its share
# of the figure; either is refused unless it is below one part in 1E30. The bound is taken on the
# reference's figure, so an equity value of exactly zero admits no deviation.
_TOLERANCE = Tolerance(unit="currency", scale=0, absolute=Decimal(0), relative=Decimal("1E-30"))


@dataclass(frozen=True)
class _Supplied:
    """What the valuation was given, as the reference reads it."""

    years: tuple[Mapping[str, Decimal], ...]  # per projected year, each line in statement sign
    stated: Mapping[str, Assumption]  # the assumptions by name; none has a default


def _read(inputs: InputSnapshot, assumptions: AssumptionSet) -> _Supplied | None:
    """The five projected years and the stated assumptions; none when the rows cannot be read."""
    own = dict(inputs.provenance.query).get("listing_id")
    tables = {table.table_id: table.rows for table in inputs.tables}
    years: list[dict[str, Decimal]] = []
    measures = set()
    for number in range(1, _YEARS + 1):
        year: dict[str, Decimal] = {}
        for row in tables.get(f"annual_fcf_year_{number}", ()):
            line = row.metric_id.removeprefix(_PARENT)
            # Rows that agree with each other can still be another issuer's (decision 67). Two
            # rows of one line, or a row without a value, do not state the line.
            if own is None or row.entity_id != own or row.value is None or line in year:
                return None
            year[line] = row.value
            measures.add((row.context.unit, row.context.currency, row.context.scale))
        # Only year five's lines recur in year six; every year states its FCF and net borrowing.
        needed = (_FCF, _BORROWING) if number < _YEARS else (_FCF, _BORROWING, _WORKING_CAPITAL, *_REPEATED)
        if any(line not in year for line in needed):
            return None
        years.append(year)
    # Amounts in two currencies or scales cannot be added.
    if len(measures) != 1 or next(iter(measures))[0] != "currency":
        return None
    return _Supplied(tuple(years), {item.assumption_id: item for item in assumptions.assumptions})


def _amount(supplied: _Supplied, name: str) -> Decimal | None:
    """A stated decimal input; none when it is not supplied or is no decimal."""
    item = supplied.stated.get(name)
    return item.value if item is not None and type(item.value) is Decimal else None


def _rates(supplied: _Supplied) -> tuple[Decimal, Decimal] | None:
    """Cost of equity and terminal growth, within the bounds outside which the formulas turn sign."""
    cost, growth = _amount(supplied, "cost_of_equity"), _amount(supplied, "terminal_growth")
    if cost is None or growth is None or cost <= 0 or growth <= -1:
        return None
    return cost, growth


def _stated(value: Decimal) -> Decimal | None:
    """The figure as a result states it, rounded once; none when a result cannot state it."""
    if value == 0:
        return Decimal(0)
    if not _SMALLEST <= abs(value) < _TOO_LARGE:
        return None
    # Below one, 38 significant digits would reach past the 38th decimal place.
    shown = _SIGNIFICANT.plus(value) if abs(value) >= 1 else value.quantize(_SMALLEST, rounding=ROUND_HALF_EVEN)
    return shown if abs(shown) < _TOO_LARGE else None


def _exact(value: Decimal | None) -> Decimal | None:
    """A sum or a product, which is never rounded: none when a result cannot state it exactly."""
    return value if value is not None and _stated(value) == value else None


def _equity_cash_flow(number: int) -> Callable[[_Supplied], Decimal | None]:
    """FCF after interest plus net borrowing of one year: proceeds positive, a repayment negative."""
    return lambda supplied: _exact(supplied.years[number - 1][_FCF] + supplied.years[number - 1][_BORROWING])


def _growing_debt(supplied: _Supplied) -> Decimal | None:
    """The debt that grows with g after year five; none when the policy or the inputs do not say."""
    policy = supplied.stated.get("leverage_policy")
    if policy is not None and policy.value == _DEBT_FLAT:
        return Decimal(0)
    at_valuation_date = _amount(supplied, "debt_at_valuation_date")
    if policy is None or policy.value != _DEBT_GROWS or at_valuation_date is None:
        return None
    # The forecast's borrowing and repayments change the debt the issuer ends year five with.
    debt = at_valuation_date + sum((year[_BORROWING] for year in supplied.years), Decimal(0))
    # Repayments beyond the debt contradict the inputs (decision 66); a debt of zero borrows nothing.
    return debt if debt >= 0 else None


def _year_six(supplied: _Supplied) -> Decimal | None:
    """The equity cash flow of the first year beyond the forecast (decision 43), in statement sign."""
    rates, debt = _rates(supplied), _growing_debt(supplied)
    if rates is None or debt is None:
        return None
    _, growth = rates
    last = supplied.years[-1]
    repeated = sum((last[line] for line in _REPEATED), Decimal(0))
    # Growth is earned on the repeated lines, costs the working capital that grows with the
    # business, and is financed by the borrowing that keeps debt growing at the same rate.
    return _exact(repeated + growth * (repeated - last[_WORKING_CAPITAL] + debt))


def _terminal_value(supplied: _Supplied) -> Decimal | None:
    """The value at the end of year five of the cash flows beyond it, growing for ever at g."""
    rates, year_six = _rates(supplied), _year_six(supplied)
    if rates is None or year_six is None:
        return None
    cost, growth = rates
    # A perpetuity that grows as fast as it is discounted has no value.
    return _stated(year_six / (cost - growth)) if growth < cost else None


def _rolled_back(value: Decimal, cash_flows: tuple[Decimal, ...], cost: Decimal) -> Decimal:
    """The value at the valuation date of a value at the end of the last year and the years' cash flows.

    One year at a time: a holder at the end of a year has the next year's cash
    flow, paid at its end, and the value then, both one year away.
    """
    for cash in reversed(cash_flows):
        value = (value + cash) / (1 + cost)
    return value


def _present_value_explicit(supplied: _Supplied) -> Decimal | None:
    rates = _rates(supplied)
    flows = (_equity_cash_flow(number)(supplied) for number in range(1, _YEARS + 1))
    stated = tuple(flow for flow in flows if flow is not None)
    # Without one of the five cash flows the present value of the explicit years is not theirs.
    if rates is None or len(stated) != _YEARS:
        return None
    return _stated(_rolled_back(Decimal(0), stated, rates[0]))


def _present_value_terminal(supplied: _Supplied) -> Decimal | None:
    rates, terminal = _rates(supplied), _terminal_value(supplied)
    if rates is None or terminal is None:
        return None
    # The terminal value as stated passes through five years that pay nothing towards it.
    return _stated(_rolled_back(terminal, (Decimal(0),) * _YEARS, rates[0]))


def _preferred_equity(supplied: _Supplied) -> Decimal | None:
    """The preferred equity deducted, zero when stated as none; none unless it is stated exactly once."""
    amount = _amount(supplied, "preferred_equity")
    stated_none = supplied.stated.get("preferred_equity_none")
    if amount is None:
        return Decimal(0) if stated_none is not None and stated_none.value is True else None
    return amount if stated_none is None else None


def _equity_value(supplied: _Supplied) -> Decimal | None:
    """The parent shareholders' value at the valuation date: the stated present values and the stated claims."""
    explicit, terminal = _present_value_explicit(supplied), _present_value_terminal(supplied)
    noncontrolling, preferred = _amount(supplied, "noncontrolling_interest_value"), _preferred_equity(supplied)
    # Excess cash is added only from an explicit input; an input that is no amount adds nothing readable.
    excess = _amount(supplied, "excess_cash") if "excess_cash" in supplied.stated else Decimal(0)
    if explicit is None or terminal is None or noncontrolling is None or preferred is None or excess is None:
        return None
    return _stated(explicit + terminal + excess - noncontrolling - preferred)


def _excess_cash_note(supplied: _Supplied) -> str | None:
    """How the excess cash was determined, which is the rationale of its input, or that none was supplied."""
    excess = supplied.stated.get("excess_cash")
    note = "no excess cash input: nothing added" if excess is None else f"excess cash: {excess.rationale}"
    # A text output holds 4096 characters; a longer basis is not cut, so it has no reference text.
    return note if len(note) <= 4096 else None


def _preferred_equity_note(supplied: _Supplied) -> str | None:
    if _preferred_equity(supplied) is None:
        return None
    return "preferred equity deducted" if "preferred_equity" in supplied.stated else "preferred equity: none"


def _calculation(figure: Callable[[_Supplied], Decimal | str | None]) -> ReferenceCalculation:
    """A reference calculator: read the valuation independently and state one figure of it."""
    def calculate(inputs: InputSnapshot, assumptions: AssumptionSet) -> Decimal | str | None:
        with localcontext(_WIDE):
            supplied = _read(inputs, assumptions)
            return None if supplied is None else figure(supplied)
    return calculate


def fcf_valuation_reference() -> Reference:
    """The independent reference of `issuer_fcf_valuation@1`, with the tolerance of its quotients."""
    figures: dict[str, Callable[[_Supplied], Decimal | str | None]] = {
        f"equity_cash_flow_year_{number}": _equity_cash_flow(number) for number in range(1, _YEARS + 1)
    }
    figures |= {
        "year_six_equity_cash_flow": _year_six,
        "terminal_value": _terminal_value,
        "present_value_explicit_years": _present_value_explicit,
        "present_value_terminal_value": _present_value_terminal,
        "equity_value": _equity_value,
        "excess_cash_note": _excess_cash_note,
        "preferred_equity_note": _preferred_equity_note,
    }
    return Reference("1", {name: _calculation(figure) for name, figure in figures.items()},
                     dict.fromkeys(_QUOTIENTS, _TOLERANCE))
