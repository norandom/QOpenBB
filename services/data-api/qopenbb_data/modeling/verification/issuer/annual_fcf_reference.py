"""Independent recalculation of annual FCF for `issuer_annual_fcf@1`.

This module owns the reference the method must agree with before a year's FCF
counts as verified. It takes the other route of design section 7. The method
differences the opening and closing totals of operating working capital and
builds FCF step by step. The reference converts every line to its own cash
effect, inflow positive: the change of each operating account, each named
non-cash movement, each charge added back and each payment. Operating cash
flow, FCF and FCF after stock-compensation cost are then plain sums of cash
effects, and the change in operating working capital is the sum of the account
and movement effects with the sign turned. Sums are exact at Decimal precision
and the lifecycle compares them without a tolerance, so a mismatch withholds
the figure.

What the reference shares with the method is the input only: the snapshot, its
assumption set and the contract types they are built from. It imports nothing
from `models/issuer/` and holds its own statement of how a line acts on cash,
written from design section 2 and the accepted input mapping. That statement
is grouped by kind and side (`_Side`), not line by line as in the method, so
that a mistake in one table is not repeated in the other.

The lifecycle hands a reference the snapshot and the assumption set, not the
method's result, so the reference cannot ask which report the method read. It
applies the one-report rule of design section 2 itself (decisions 35, 54, 55
and 58): the latest supplied report that shows the year's flows with both
balances of its accounts and leaves no line without a row or a stated absence.
The order of the reports is restated here from decisions 35, 55 and 58 as a
pairwise "is later" relation and is pinned by literal tests.

A year it cannot read by its own statement has no reference figure: a line
with the wrong sign or kind, a line neither supplied nor stated absent, rows
in two currencies, a provider lump, a cash cost under a non-cash name. Rows
that are not the snapshot's own issuer and fiscal period give no figure either
(decision 67): the snapshot records both in its provenance.

The reference does not judge the following, and for each the method's
withholding stands: the period start and the length of the year, a later full
report that was passed over (decision 57), a malformed report identity, a
table that mixes projected with reported lines, the number of rows a trace can
cite, and a term the result contract cannot state. The lifecycle never shows a
figure the method withheld. The saved evidence of such an output then reads
`mismatch` and states the reference's figure, because the reference could add
the rows. The residuals, the codes and the status of the report checks are
recalculated from the anchors in `annual_fcf_checks_reference.py`, for the year
as it is read here.

Agreement here means "verified". Whether the year ties to the issuer's reports
is the separate "validated" status.

Follows sections 2, 3 and 7 of design-annual-fcf.md and the accepted input-mapping.md.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Context, Decimal, localcontext

from ...contracts.inputs import AssumptionSet, InputSnapshot
from ...contracts.v2.inputs import ObservationV2
from ..reference import Reference, ReferenceCalculation
from .annual_fcf_checks_reference import CHECK_OUTPUTS, ReportedYear, report_check_figures

_TABLE = "house_lines"
_STATEMENT = "stated_absent."
# An input amount has up to 38 significant digits between 1E-38 and 1E+38. A sum of a year's
# lines then needs fewer than 100 digits, so this precision never rounds one.
_WIDE = Context(prec=200)
# Rows of one report by house line name.
_Rows = dict[str, list[ObservationV2]]


@dataclass(frozen=True)
class _Side:
    """House lines of one kind that act on cash in the same direction."""

    kind: str  # how the printed sign is read (decision 42); a row declares it in `context.basis`
    cash: int  # effect on cash of one printed unit; for a balance, of one unit of increase over the year
    sign: int  # +1 never printed negative, -1 never printed positive, 0 printed in either sign
    lines: tuple[str, ...]


# Profit is the starting line; a loss is negative and stays negative.
_PROFIT = _Side("profit", 1, 0, ("net_income",))
# Charges that reduced profit without cash are added back. D&A and the equity-settled expense
# are never credits; remeasurement, deferred tax income and reversals can print negative.
_DA, _EQUITY_SETTLED = ("da_ppe", "da_intangibles", "da_right_of_use"), "noncash_stock_compensation"
_CHARGES = _Side("expense", 1, 1, (*_DA, _EQUITY_SETTLED))
_CHARGES_OR_CREDITS = _Side("expense", 1, 0, (
    "noncash_stock_compensation_cash_settled", "noncash_deferred_tax", "noncash_impairment"))
# Balances are printed positive on both sides. A larger operating asset has absorbed cash, a
# larger operating liability has released it.
_ASSETS = _Side("balance", -1, 1, ("owc_trade_receivables", "owc_inventories", "owc_prepaid"))
_LIABILITIES = _Side("balance", 1, 1, ("owc_trade_payables", "owc_accruals", "owc_contract_liabilities"))
# A named movement raised net operating working capital without cash from operations, so the
# cash its accounts seem to have absorbed is put back.
_MOVEMENTS = _Side("movement", 1, 0, (
    "owc_movement_acquired", "owc_movement_disposed", "owc_movement_translation", "owc_movement_reclassified"))
# Payments are printed negative in the cash flow statement and are outflows as printed.
_AWARDS_PAID = _Side("flow", 1, -1, ("stock_compensation_cash_paid",))
_CAPEX = ("capex_ppe", "capex_intangibles")
_INVESTED = _Side("flow", 1, -1, (*_CAPEX, "lease_principal"))
_ACCOUNTS = (_ASSETS, _LIABILITIES)
_SINGLE_ROW = (_PROFIT, _CHARGES, _CHARGES_OR_CREDITS, _MOVEMENTS, _AWARDS_PAID, _INVESTED)
# Outside FCF. The noncontrolling profit feeds the yield and net borrowing the valuation.
_NONCONTROLLING = _Side("profit", 0, 0, ("net_income_nci",))
_BORROWING = _Side("flow", 0, 0, ("net_borrowing",))
# Shown beside FCF as supplied, whatever the sign or declared kind (decision 47).
_SHOWN = ("asset_sale_proceeds", "acquisitions", "business_disposals", "discontinued_operations", "owc_write_down")
# Each group needs at least one member with a row: D&A, the operating balances, capital spending.
_ACCOUNT_LINES = (*_ASSETS.lines, *_LIABILITIES.lines)
_REQUIRED_GROUPS = (_DA, _ACCOUNT_LINES, _CAPEX)
# A further non-cash item the report names is its own line under this prefix; one output adds them.
_NAMED_ITEM, _OTHER_ITEMS = "noncash_", "noncash_other_named_items"
# Never a named non-cash item: the provider's lump, and costs that stay in net income or are
# paid in cash (decision 60). A row of such a name leaves the year without a reference figure.
_REFUSED = frozenset({
    _OTHER_ITEMS, _NAMED_ITEM, "noncash_operating_lease_cost", "noncash_lease_cost", "noncash_interest_expense",
    "noncash_interest_paid", "noncash_finance_cost", "noncash_current_tax_expense", "noncash_income_taxes_paid",
})
_STANDARD = frozenset(
    name for side in (*_SINGLE_ROW, *_ACCOUNTS, _NONCONTROLLING, _BORROWING) for name in side.lines) | set(_SHOWN)
# Report types of the mapping. Interim reports of one period end have no order among themselves.
_ANNUAL, _INTERIM = "annual", frozenset({"half_year", "quarterly"})
_PROJECTION = "analyst_projection"


@dataclass(frozen=True)
class _Year:
    """The lines of one year from one report, each in statement sign."""

    amounts: dict[str, Decimal]  # every single-row line that enters FCF; zero when stated absent
    balances: dict[str, tuple[Decimal, Decimal]]  # operating account -> (opening, closing)
    named_items: dict[str, Decimal]  # the further non-cash items the report names
    beside: dict[str, Decimal]  # lines outside FCF that the year supplies or states absent
    report_id: str  # the one report the year is read from
    rows: _Rows  # that report's supplied rows
    absent: frozenset[str]  # the names the input states that report does not have


def _read(inputs: InputSnapshot, assumptions: AssumptionSet) -> _Year | None:
    """The year's lines from its one report; none when the year cannot be read."""
    reports: dict[str, _Rows] = {}
    for table in inputs.tables:
        for row in table.rows if table.table_id == _TABLE else ():
            # A null is no statement about the report: the line counts as not supplied.
            if row.value is not None:
                name, _, report_id = row.metric_id.partition("@")
                reports.setdefault(report_id, {}).setdefault(name, []).append(row)
    # Rows that agree with each other can still be another issuer's or another year's (decision 67).
    recorded = dict(inputs.provenance.query)
    own = (recorded.get("entity_id"), recorded.get("fiscal_period"))
    supplied = {(row.entity_id, row.context.fiscal_period) for rows in reports.values() for row in _all(rows)}
    if None in own or supplied - {own}:
        return None
    report_id = _latest_complete(reports, assumptions)
    if report_id is None:
        return None
    rows, absent = reports[report_id], _stated_absent(assumptions, report_id)
    # Amounts in two currencies or scales cannot be added, and a row under a name that is no
    # house line may be a figure the year's sums would have to include.
    units = {(row.context.unit, row.context.currency, row.context.scale) for row in _all(rows)}
    if len(units) != 1 or not all(_is_line(name) for name in rows):
        return None
    ((unit, currency, _),) = units
    if unit != "currency" or currency is None:
        return None
    amounts = {name: _amount(side, rows.get(name), name in absent) for side in _SINGLE_ROW for name in side.lines}
    balances = {name: _balances(side, rows.get(name), name in absent) for side in _ACCOUNTS for name in side.lines}
    named_items = {name: _amount(_CHARGES_OR_CREDITS, group, False) for name, group in rows.items() if _is_named_item(name)}
    if None in amounts.values() or None in balances.values() or None in named_items.values():
        return None
    if named_items and _OTHER_ITEMS in absent:
        return None
    beside = {name: group[0].value for name, group in rows.items() if name in _SHOWN and len(group) == 1}
    # The noncontrolling profit feeds the yield, so an actual year needs its row or its stated
    # absence; a projected year needs neither and no statement applies to it.
    (minority,), actual = _NONCONTROLLING.lines, not _projected(rows)
    share = _amount(_NONCONTROLLING, rows.get(minority), actual and minority in absent)
    if share is None and minority in rows:
        return None
    # Net borrowing is carried as supplied; a row that cannot be read leaves only its own output empty.
    borrowing = _amount(_BORROWING, rows.get(_BORROWING.lines[0]), False)
    beside |= {name: value for name, value in ((minority, share), (_BORROWING.lines[0], borrowing)) if value is not None}
    return _Year(amounts, balances, named_items, beside, report_id, rows, frozenset(absent))


def _amount(side: _Side, rows: list[ObservationV2] | None, stated_absent: bool) -> Decimal | None:
    """One line's printed amount, zero when the report is stated to have no such line; none when unreadable."""
    if not rows:
        return Decimal(0) if stated_absent else None
    if stated_absent or len(rows) != 1 or not _legitimate(side, rows[0]):
        return None
    return rows[0].value


def _balances(side: _Side, rows: list[ObservationV2] | None, stated_absent: bool) -> tuple[Decimal, Decimal] | None:
    """The opening and the closing balance of one operating account, told apart by the balance date."""
    if not rows:
        return (Decimal(0), Decimal(0)) if stated_absent else None
    if stated_absent or len(rows) != 2 or not all(_legitimate(side, row) for row in rows):
        return None
    opening, closing = sorted(rows, key=lambda row: row.observation_date)
    if opening.observation_date == closing.observation_date or opening.value is None or closing.value is None:
        return None
    return opening.value, closing.value


def _legitimate(side: _Side, row: ObservationV2) -> bool:
    """Whether the row declares the kind of its line and prints a sign that line can have. No sign is turned."""
    return row.context.basis == side.kind and (row.value or 0) * side.sign >= 0


def _is_named_item(name: str) -> bool:
    return name.startswith(_NAMED_ITEM) and name not in _REFUSED and name not in _STANDARD


def _is_line(name: str) -> bool:
    return name in _STANDARD or _is_named_item(name)


def _all(rows: _Rows) -> Iterable[ObservationV2]:
    return (row for group in rows.values() for row in group)


def _projected(rows: _Rows) -> bool:
    return any(row.capture == _PROJECTION for row in _all(rows))


def _stated_absent(assumptions: AssumptionSet, report_id: str) -> set[str]:
    """The lines the input states the report does not have. The set's version names that one report."""
    if assumptions.version != report_id:
        return set()
    return {item.assumption_id.removeprefix(_STATEMENT) for item in assumptions.assumptions
            if item.assumption_id.startswith(_STATEMENT) and item.value is True}


def _latest_complete(reports: dict[str, _Rows], assumptions: AssumptionSet) -> str | None:
    """The one report the year is read from, or none when the design gives no single report.

    A report shows the year when it supplies a flow and both balances of every
    operating account it supplies; it is complete when it also leaves no line open.
    """
    complete = [
        report_id for report_id, rows in sorted(reports.items())
        if _shows_year(rows) and _states_every_line(rows, _stated_absent(assumptions, report_id))
    ]
    # A row that names no report belongs to none, so no report can be said to hold the year.
    if "" in reports or not complete:
        return None
    if len(complete) == 1:
        return complete[0]
    if any(_period_end(report_id) is None for report_id in complete):
        return None
    published = {report_id: _publication_date(reports[report_id]) for report_id in complete}
    # Publication dates decide only when every complete report states one (decisions 55 and 58).
    by_date = None not in published.values()
    newest = [
        report_id for report_id in complete
        if all(_is_later(report_id, other, published if by_date else {}) for other in complete if other != report_id)
    ]
    # A report is the latest when it is later than every other; without one, nothing is read.
    return newest[0] if newest else None


def _is_later(report_id: str, other: str, published: dict[str, datetime]) -> bool:
    """Whether a report is the later statement of the year than another (decisions 35 and 55).

    The later publication date wins when both are dated and differ. Otherwise the
    report cycle orders them: the later period end, and at one period end the
    annual report after an interim one. Two reports the cycle cannot tell apart
    are neither later than the other.
    """
    if published and published[report_id] != published[other]:
        return published[report_id] > published[other]
    ended, other_ended = _period_end(report_id), _period_end(other)
    if ended is None or other_ended is None:
        return False
    if ended != other_ended:
        return ended > other_ended
    return report_id.startswith(_ANNUAL + ".") and not other.startswith(_ANNUAL + ".")


def _publication_date(rows: _Rows) -> datetime | None:
    """The publication date of a report, when all its rows state the same one."""
    stated = {row.published_at for row in _all(rows)}
    return next(iter(stated)) if len(stated) == 1 else None


def _period_end(report_id: str) -> date | None:
    """The period end a report identity names after its report type; none when it names neither."""
    report_type, _, day = report_id.partition(".")
    if report_type != _ANNUAL and report_type not in _INTERIM:
        return None
    try:
        return date.fromisoformat(day)
    except ValueError:
        return None


def _shows_year(rows: _Rows) -> bool:
    accounts = [group for name, group in rows.items() if name in _ACCOUNT_LINES]
    both_dates = all(len({row.observation_date for row in group}) >= 2 for group in accounts)
    return bool(accounts) and len(accounts) < len(rows) and both_dates


def _states_every_line(rows: _Rows, absent: set[str]) -> bool:
    """Decision 44 per line: a row or a stated absence, a value for net income and for each required group."""
    needed = [name for side in (*_SINGLE_ROW[1:], *_ACCOUNTS) for name in side.lines]
    if not _projected(rows):
        needed += _NONCONTROLLING.lines
    return (
        _PROFIT.lines[0] in rows
        and all(name in rows or name in absent for name in needed)
        and (_OTHER_ITEMS in absent or any(_is_named_item(name) for name in rows))
        and all(any(name in rows for name in group) for group in _REQUIRED_GROUPS)
    )


def _cash_effects(year: _Year) -> dict[str, Decimal]:
    """What each line that enters FCF did to cash, inflow positive, each line on its own."""
    effects = {name: side.cash * year.amounts[name] for side in _SINGLE_ROW for name in side.lines}
    for side in _ACCOUNTS:
        for name in side.lines:
            opening, closing = year.balances[name]
            effects[name] = side.cash * (closing - opening)
    return effects | year.named_items


def _sum(effects: dict[str, Decimal], leaving_out: tuple[str, ...] = ()) -> Decimal:
    return sum((value for name, value in effects.items() if name not in leaving_out), Decimal(0))


def _owc_change(year: _Year) -> Decimal:
    # The cash the accounts absorbed, less what the named movements explain without cash:
    # positive for an increase of net operating working capital, which FCF deducts.
    effects = _cash_effects(year)
    return -sum((effects[name] for side in (*_ACCOUNTS, _MOVEMENTS) for name in side.lines), Decimal(0))


def _working_capital(year: _Year, closing: bool = True) -> Decimal:
    """Operating assets less operating liabilities, at the year end or at its opening."""
    held = {name: balance[1 if closing else 0] for name, balance in year.balances.items()}
    return (sum((held[name] for name in _ASSETS.lines), Decimal(0))
            - sum((held[name] for name in _LIABILITIES.lines), Decimal(0)))


def _derived_operating_cash_flow(year: _Year) -> Decimal:
    # Operating cash flow is every cash effect but investment and lease principal.
    return _sum(_cash_effects(year), _INVESTED.lines)


def _calculation(figure: Callable[[_Year], Decimal | None]) -> ReferenceCalculation:
    """A reference calculator: read the year independently and state one figure of it exactly."""
    def calculate(inputs: InputSnapshot, assumptions: AssumptionSet) -> Decimal | None:
        with localcontext(_WIDE):
            year = _read(inputs, assumptions)
            return None if year is None else figure(year)
    return calculate


def _check(name: str) -> ReferenceCalculation:
    """A reference calculator for one figure of the report checks, from the anchors and the year as read here."""
    def calculate(inputs: InputSnapshot, assumptions: AssumptionSet) -> Decimal | None:
        with localcontext(_WIDE):
            year = _read(inputs, assumptions)
            if year is None:
                return None
            sides = (*_SINGLE_ROW, *_ACCOUNTS, _NONCONTROLLING)
            signs = {line: (side.kind, side.sign) for side in sides for line in side.lines}
            signs |= dict.fromkeys(year.named_items, (_CHARGES_OR_CREDITS.kind, _CHARGES_OR_CREDITS.sign))
            # The sums the result states on the way to derived operating cash flow, and that figure last.
            sums = (_working_capital(year, closing=False), _working_capital(year), _owc_change(year),
                    _sum(year.named_items), _derived_operating_cash_flow(year))
            behind = frozenset(_cash_effects(year)) - set(_INVESTED.lines)
            reported = ReportedYear(year.report_id, year.rows, year.absent, signs, behind, sums)
            return report_check_figures(inputs, reported).get(name)
    return calculate


def _repeated(name: str) -> Callable[[_Year], Decimal | None]:
    """A supplied line as its output repeats it: in statement sign, zero when stated absent."""
    return lambda year: year.amounts.get(name, year.beside.get(name))


def annual_fcf_reference() -> Reference:
    """The independent reference of `issuer_annual_fcf@1`: exact comparison, no tolerance."""
    lines = (*(name for side in _SINGLE_ROW for name in side.lines), *_NONCONTROLLING.lines, *_BORROWING.lines, *_SHOWN)
    figures: dict[str, Callable[[_Year], Decimal | None]] = {name: _repeated(name) for name in lines}
    figures |= {
        _OTHER_ITEMS: lambda year: _sum(year.named_items),
        "owc_change": _owc_change,
        "closing_operating_working_capital": _working_capital,
        "derived_operating_cash_flow": _derived_operating_cash_flow,
        "fcf": lambda year: _sum(_cash_effects(year)),
        # The equity-settled expense was never paid in cash: without its add-back, FCF bears the cost.
        "fcf_after_stock_compensation_cost": lambda year: _sum(_cash_effects(year), (_EQUITY_SETTLED,)),
    }
    calculations = {name: _calculation(figure) for name, figure in figures.items()}
    return Reference("1", calculations | {name: _check(name) for name in CHECK_OUTPUTS}, {})
