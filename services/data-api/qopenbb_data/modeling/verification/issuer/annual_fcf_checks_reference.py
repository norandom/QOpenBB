"""Independent recalculation of the report checks of `issuer_annual_fcf@1`.

This is a support module of the annual FCF reference (decision 52) and no
reference of its own. It restates how a fiscal year ties to the anchors typed
from the issuer's annual report, so that the five figures the method states for
its report checks are compared like every calculated figure:

- `line_check_residual`: the largest absolute difference between an anchor and
  its supplied line, at the year's scale. No figure when no line could be compared.
- `line_check_code`: the worst tie code of the lines. No figure as soon as one
  supplied figure is not judged, because no code is invented for it.
- `operating_cash_flow_residual`: reported operating cash flow, less the derived
  figure, the finance cost added back, the current tax expense and the income
  taxes paid, plus dividends received in investing, each in statement sign
  (decision 49). Positive when the issuer reports more than the identity explains.
- `operating_cash_flow_code`: the tie code of that residual.
- `validation_status`: 1 for "validated", 0 for "calculated, not validated".

A residual is judged in the rounding unit u of the anchors: at most u passes
(code 0), at most 0.5 x n x u is within rounding (code 1), anything larger
fails (code 2). n counts the rounded figures of the identity. A line and its
anchor are two. The comparison counts the reported total, each named item read
from an anchor and each supplied row behind derived operating cash flow, an
opening and a closing balance being two rows (decision 77).

The status is 1 only when all of this holds: the year is read from its own
annual report (decisions 14 and 48); every row of the anchor table is the
snapshot's own issuer's and labelled as typed from the issuer's report
(decisions 73 and 79); the report states one usable rounding unit; no anchor
contradicts a statement of absence (decisions 74 and 75); every compared anchor
is at the unit's scale (decision 76); every line shown beside FCF is one row of
its kind and sign (decision 47); every supplied line ties to its anchor; and the
comparison ties. A missing anchor needs no rule of its own: the line or the
comparison it belongs to is then not judged and has no code.

Both codes must be stated for a year to be validated (decision 87). No code is
stated when the rounding unit in single currency units is larger than the
result contract can state, and no comparison code when the result cannot state
its residual. Such a year has status 0, however small the residual.

The route is the reference's own. The anchors are grouped once by figure name,
each amount is brought to single currency units before it is compared, and the
status is one conjunction over the facts above. The module shares the snapshot
and the contract types with the method and imports nothing from `models/issuer/`.
The reference hands it the year as the reference itself read it (`ReportedYear`).

What it cannot judge, because the lifecycle compares no value the method
withholds: a residual the result contract cannot state, checks that rest on
more rows than a trace cites, and a year the method withholds for a fault that
only the method judges (the period start, a later full report that was passed
over). No figure is shown for such an output. Its saved evidence is a mismatch
that states the figure recalculated here, or reads `unavailable` when that
figure cannot itself be stated. A projected year has no report and no figure
here, and neither has a year the reference cannot read (decision 67).

Agreement here means "verified": both routes state the same status, code or
residual. It does not mean the year ties to its report, which is what the
status itself says.

Follows sections 3 and 7 of design-annual-fcf.md and the accepted input-mapping.md
("Validation status and tie codes", "The operating cash flow comparison").
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from ...contracts.common import parse_decimal
from ...contracts.inputs import FinancialContext, InputSnapshot
from ...contracts.v2.inputs import ObservationV2

CHECK_OUTPUTS = ("line_check_residual", "line_check_code", "operating_cash_flow_residual",
                 "operating_cash_flow_code", "validation_status")
_ANCHORS, _TYPED_FROM_REPORT, _PROJECTION = "anchors", "issuer_report", "analyst_projection"
_UNIT, _REPORTED, _DIVIDENDS = "rounding_unit", "reported_operating_cash_flow", "dividends_received_investing"
_FINANCE_COST, _TAX_EXPENSE, _TAXES_PAID = "finance_cost_added_back", "current_tax_expense", "income_taxes_paid"
# A report that prints none of these may say so, and the item then counts as zero (decision 46).
_MAY_BE_STATED_ABSENT = (_FINANCE_COST, _TAX_EXPENSE, _TAXES_PAID)
# How the printed sign of each anchor figure of the comparison is read, from the mapping's table of
# anchor figures: its kind, and whether it is ever printed negative (+1 never, 0 either sign).
# Dividends received are an inflow or nothing; a tax refund and a finance or tax credit are legitimate.
_NAMED = {
    _DIVIDENDS: ("flow", 1), _TAXES_PAID: ("flow", 0), _REPORTED: ("flow", 0),
    _TAX_EXPENSE: ("expense", 0), _FINANCE_COST: ("expense", 0),
}
# Lines shown beside FCF: kind and sign. The reading passes them as supplied, so they are judged here.
_SHOWN = {
    "asset_sale_proceeds": ("flow", 1), "acquisitions": ("flow", 0), "business_disposals": ("flow", 0),
    "discontinued_operations": ("profit", 0), "owc_write_down": ("expense", 1),
}
_NO_OTHER_ITEMS, _NAMED_ITEM = "noncash_other_named_items", "noncash_"
_PASS, _WITHIN_ROUNDING, _FAIL = 0, 1, 2
# A line and its anchor are the two rounded figures of their identity.
_LINE_FIGURES = 2
_Anchors = Mapping[str, list[ObservationV2]]


@dataclass(frozen=True)
class ReportedYear:
    """One actual or projected year as the reference read it, for the checks against its anchors."""

    report_id: str
    rows: Mapping[str, list[ObservationV2]]  # the supplied rows of that report by house line
    stated_absent: frozenset[str]  # the names the input states the report does not have
    # Kind and sign of every line that enters FCF or the yield, the report's named items included.
    signs: Mapping[str, tuple[str, int]]
    behind_derived: frozenset[str]  # the lines derived operating cash flow is built from
    # Derived operating cash flow last, after the sums the result states on the way to it. The
    # comparison is made only when the result can state each (decision 61): otherwise the method
    # shows no derived figure to compare.
    derived_sums: tuple[Decimal, ...]


@dataclass(frozen=True)
class _Line:
    """One supplied figure beside the one anchor of its line and date, when the report has one."""

    anchor: ObservationV2 | None
    gap: Decimal | None  # anchor less supplied figure in single currency units; none when not compared
    scale: int  # the power-of-ten scale of the supplied row


def report_check_figures(inputs: InputSnapshot, year: ReportedYear) -> dict[str, Decimal | None]:
    """The five figures of the year's report checks by output; none of them for a projected year."""
    if any(row.capture == _PROJECTION for rows in year.rows.values() for row in rows):
        return {}
    recorded = dict(inputs.provenance.query)
    table = [row for item in inputs.tables if item.table_id == _ANCHORS for row in item.rows]
    # A year is validated against figures typed from its own issuer's report: a row of another
    # issuer or under another label is never read, whatever report it names.
    typed = [row for row in table if row.entity_id == recorded.get("entity_id") and row.capture == _TYPED_FROM_REPORT]
    anchors: dict[str, list[ObservationV2]] = {}
    for row in typed:
        name, _, report_id = row.metric_id.partition("@")
        if report_id == year.report_id:
            anchors.setdefault(name, []).append(row)
    # Net income is a flow every year supplies: its row states the year's period, currency and scale.
    period = year.rows["net_income"][0]
    unit = _rounding_unit(anchors.get(_UNIT, []), period.context, year.report_id, recorded)
    # A code reads the band in single currency units. A unit too large to be stated there gives no
    # band to read, and a code without its band would be a figure nobody can check (decision 87).
    amount = None if unit is None else unit.value.scaleb(unit.context.scale)
    if amount is not None and not _statable(amount):
        amount = None
    lines = _lines(year, anchors)
    gaps = [line.gap.copy_abs() for line in lines if line.gap is not None]
    residuals = [line.gap.copy_abs().scaleb(-line.scale) for line in lines if line.gap is not None]
    line_code = None
    if amount is not None and lines and len(gaps) == len(lines):
        line_code = max(_tie_code(gap, amount, _LINE_FIGURES) for gap in gaps)
    compared = _comparison(year, anchors, period, unit)
    residual = None if compared is None else compared[0].scaleb(-period.context.scale)
    # The comparison is one identity: its code judges the one residual shown beside it, so a
    # residual the result cannot state leaves the code unstated too.
    comparison_code = None
    if compared is not None and amount is not None and _statable(residual):
        comparison_code = _tie_code(compared[0], amount, compared[1])
    # Validated needs both codes stated and tied: a code that is not stated ties nothing (decision 87).
    validated = (
        year.report_id == f"annual.{recorded.get('period_end')}"
        and len(typed) == len(table)
        and unit is not None
        and not _contradicted(year, anchors)
        and all(line.anchor is None or line.anchor.context.scale == unit.context.scale for line in lines)
        and all(len(rows) == 1 for name, rows in year.rows.items() if name in _SHOWN)
        and line_code in (_PASS, _WITHIN_ROUNDING)
        and comparison_code in (_PASS, _WITHIN_ROUNDING)
    )
    figures = (max(residuals, default=None), line_code, residual, comparison_code, int(validated))
    return {name: None if value is None else Decimal(value) for name, value in zip(CHECK_OUTPUTS, figures, strict=True)}


def _tie_code(gap: Decimal, unit: Decimal, figures: int) -> int:
    """Judge a residual in the rounding unit, both in single currency units; each rounded figure can be off by half a unit."""
    size = gap.copy_abs()
    if size <= unit:
        return _PASS
    return _WITHIN_ROUNDING if size <= Decimal("0.5") * figures * unit else _FAIL


def _rounding_unit(rows: list[ObservationV2], year: FinancialContext, report_id: str,
                   recorded: Mapping[str, str]) -> ObservationV2 | None:
    """The one row that states the report's rounding unit, or none when the anchors state no usable one.

    The unit is a positive amount in the year's currency, dated at the year end of the snapshot's
    fiscal period, of the report's own type, without a period start and without a kind. A row of
    another year or report would judge the year in a unit its report does not round to.
    """
    if len(rows) != 1:
        return None
    (row,) = rows
    stated, ended = row.context, recorded.get("period_end")
    of_the_report = (
        stated.fiscal_period == recorded.get("fiscal_period")
        and stated.period_end is not None and stated.period_end.isoformat() == ended
        and row.observation_date.isoformat() == ended
        and stated.frequency == report_id.partition(".")[0]
        and stated.period_start is None and stated.basis is None
    )
    usable = row.value is not None and row.value > 0 and stated.unit == "currency" and stated.currency == year.currency
    return row if of_the_report and usable else None


def _covers(context: FinancialContext) -> tuple[object, ...]:
    """The stretch of the books a row speaks for, so that two rows are compared only when it is the same.

    A net income of FY2024 and one of FY2023, an annual and a half-year figure, and a balance
    and the flow that moved it are different figures even when their amounts agree.
    """
    return (context.fiscal_period, context.frequency, context.quantity, context.period_start, context.period_end)


def _money(context: FinancialContext) -> str | None:
    return context.currency if context.unit == "currency" else context.unit


def _lines(year: ReportedYear, anchors: _Anchors) -> list[_Line]:
    """Every supplied figure of the year that needs an anchor, beside the anchor of its line and date.

    Net borrowing of an actual year is ignored by the method and needs none. A line shown beside
    FCF that is not one row is not a figure to compare; it keeps the year from validating.
    """
    checked: list[_Line] = []
    for name, rows in sorted(year.rows.items()):
        kind, sign = year.signs.get(name) or _SHOWN.get(name) or (None, 0)
        if kind is None or (name in _SHOWN and len(rows) != 1):
            continue
        for row in rows:
            # A balance anchor carries its balance date and a flow the year end, as the line does.
            dated = [anchor for anchor in anchors.get(name, []) if anchor.observation_date == row.observation_date]
            anchor = dated[0] if len(dated) == 1 else None
            gap = None
            if anchor is not None and _one_figure(row, anchor, kind, sign):
                gap = anchor.value.scaleb(anchor.context.scale) - row.value.scaleb(row.context.scale)
            checked.append(_Line(anchor, gap, row.context.scale))
    return checked


def _one_figure(row: ObservationV2, anchor: ObservationV2, kind: str, sign: int) -> bool:
    """Whether a line and its anchor are one figure of the report. A kind, a sign or a unit is never corrected."""
    if anchor.value is None or row.value is None:
        return False
    return (
        row.context.basis == kind == anchor.context.basis
        and row.value * sign >= 0 and anchor.value * sign >= 0
        and _covers(anchor.context) == _covers(row.context)
        and _money(anchor.context) == _money(row.context)
    )


def _comparison(year: ReportedYear, anchors: _Anchors, period: ObservationV2,
                unit: ObservationV2 | None) -> tuple[Decimal, int] | None:
    """The residual of the comparison in single currency units and its count of rounded figures.

    None when a figure of the identity is not the report's figure of its item, or when the
    result states no derived operating cash flow. No term absorbs a residual.
    """
    if not all(_statable(value) for value in year.derived_sums):
        return None
    read = {name: _named_amount(name, year, anchors, period, unit) for name in _NAMED}
    if None in read.values():
        return None
    derived = year.derived_sums[-1].scaleb(period.context.scale)
    # Decision 49, each figure in statement sign. The issuer's total is higher than the derived
    # figure by the finance cost and the tax expense it adds back, and lower by the tax it paid,
    # a negative flow. Dividends it classifies in investing are in net income and so in the
    # derived figure, but not in its operating total.
    residual = (read[_REPORTED] - derived - read[_FINANCE_COST] - read[_TAX_EXPENSE] - read[_TAXES_PAID]
                + read[_DIVIDENDS])
    behind = sum(len(rows) for name, rows in year.rows.items() if name in year.behind_derived)
    return residual, behind + sum(1 for name in _NAMED if anchors.get(name))


def _named_amount(name: str, year: ReportedYear, anchors: _Anchors, period: ObservationV2,
                  unit: ObservationV2 | None) -> Decimal | None:
    """One anchor figure of the comparison in single currency units; none when the report's figure cannot be told.

    Zero for dividends the report does not classify in investing, and for an item the input
    states the report does not print. An item that is simply missing is never zero.
    """
    rows = anchors.get(name, [])
    if not rows:
        counts_zero = name == _DIVIDENDS or (name in _MAY_BE_STATED_ABSENT and name in year.stated_absent)
        return Decimal(0) if counts_zero else None
    kind, sign = _NAMED[name]
    if len(rows) != 1 or not _is_item(rows[0], period, kind, sign, unit):
        return None
    return rows[0].value.scaleb(rows[0].context.scale)


def _is_item(row: ObservationV2, period: ObservationV2, kind: str, sign: int, unit: ObservationV2 | None) -> bool:
    """Whether an anchor is the report's figure of a named item: a flow of the year, at the rounding unit's scale."""
    return (
        row.value is not None and row.value * sign >= 0 and row.context.basis == kind
        and (_covers(row.context), row.observation_date) == (_covers(period.context), period.observation_date)
        and _money(row.context) == _money(period.context)
        and (unit is None or row.context.scale == unit.context.scale)
    )


def _statable(value: Decimal) -> bool:
    try:
        parse_decimal(value)
    except ValueError:
        return False
    return True


def _contradicted(year: ReportedYear, anchors: _Anchors) -> bool:
    """Whether a figure typed from the report contradicts a statement that the report has none."""
    stated = year.stated_absent
    # Reported operating cash flow and the rounding unit admit no stated absence, and a named
    # item of the comparison is read from its anchor also beside a statement (decision 75).
    if any(name in anchors and name in stated for name in (_UNIT, _REPORTED, *_MAY_BE_STATED_ABSENT)):
        return True
    # Comparing zero with the anchor of a line stated absent would let a small real line pass.
    if any(name in anchors for name in stated if name in year.signs and name not in year.rows):
        return True
    return _NO_OTHER_ITEMS in stated and any(
        name.startswith(_NAMED_ITEM) and name not in year.signs for name in anchors)
