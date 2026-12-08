"""Derived against reported operating cash flow of a fiscal year, for `issuer_annual_fcf@1`.

This is a support module of the report checks in `report_checks.py` and no method
of its own. It is the cross-statement check of the year: the operating cash flow
the method derives from net income is compared with the figure the issuer
reports. A gap that the report itself does not explain means the working-capital
account set or the named movements are incomplete.

In statement sign the comparison is one identity (decision 49):

    residual = reported operating cash flow - derived operating cash flow
               - finance cost added back - current tax expense
               - income taxes paid + dividends received classified in investing

- Reported operating cash flow is the issuer's figure, inflow positive.
- Derived operating cash flow is OCF* of the method, after interest and current
  tax expense, inflow positive.
- The issuer adds its finance cost back in its own reconciliation, so its figure
  is higher by that charge.
- The issuer adds the current tax expense back and deducts the tax it paid.
  Taxes paid is a negative flow, so subtracting it puts the payment back.
- Dividends received that the issuer classifies in investing are in net income
  and not in reported operating cash flow, so they are taken out of the derived
  side. A report without such a figure counts zero.

The four named items are anchors typed from the report. They explain the gap and
never change FCF. Finance cost, current tax expense and income taxes paid count
as zero only when the input states that the report prints none (decision 46). An
item with an anchor is read from the anchor, also beside such a statement: the
contradiction is a fault of the line checks, and zero would hide a real item.

A named figure enters only as the report's figure of that item: one row of the
year's report, of the item's kind and sign, in the year's currency, at the scale
of the rounding unit (decision 76) and over the year's period. Nothing is
corrected. One defect leaves the comparison without residual and code, with every
defective figure named. Without a usable rounding unit the residual is stated and
not judged. No term absorbs a residual: no plug line exists.

The band counts every rounded figure of the identity, the total included: the
reported total, each named item read from an anchor, and every supplied figure
the derived side is built from, an opening and a closing balance being two. An
item that counts as zero is no rounded figure.

The band and the tie codes are owned by `report_checks.py`, which passes the
judgement of a residual in; this module imports nothing from it.

Follows section 3 of design-annual-fcf.md and the accepted input-mapping.md.
"""

from collections.abc import Callable, Mapping, Set
from dataclasses import dataclass
from decimal import Decimal, localcontext

from ...contracts.v2.inputs import ObservationV2
from .annual_fcf_lines import EXACT, Line
from .report_line_checks import money_of, period_of

REPORTED_OPERATING_CASH_FLOW = "reported_operating_cash_flow"
DERIVED_OPERATING_CASH_FLOW = "derived_operating_cash_flow"
# A report that prints none of these may state so (decision 46); the item then counts as zero.
STATABLE_ITEMS = ("finance_cost_added_back", "current_tax_expense", "income_taxes_paid")
# May be absent without a statement: a report that classifies no dividends in investing has no figure.
DIVIDENDS_RECEIVED_INVESTING = "dividends_received_investing"
# The supplied lines that enter FCF after derived operating cash flow: gross investment and
# lease principal. Every other line with a cash effect is part of the derived side.
_AFTER_DERIVED = ("capex_ppe", "capex_intangibles", "lease_principal")
_NOT_JUDGED = "The operating cash flow comparison is not judged: "


@dataclass(frozen=True)
class _Item:
    """One anchor figure of the identity: the row of the mapping's tables of anchor figures and terms."""

    name: str
    kind: str
    signs: int  # +1 never negative, 0 legitimate in either sign
    place: int  # +1 added in the identity, -1 subtracted, each figure in statement sign


_ITEMS = (
    _Item(REPORTED_OPERATING_CASH_FLOW, "flow", 0, 1),
    _Item("finance_cost_added_back", "expense", 0, -1),
    _Item("current_tax_expense", "expense", 0, -1),
    _Item("income_taxes_paid", "flow", 0, -1),
    _Item(DIVIDENDS_RECEIVED_INVESTING, "flow", 1, 1),
)


@dataclass(frozen=True)
class Term:
    """One figure of the identity as it entered."""

    name: str
    # Statement sign. An anchor as printed, at the scale of its row; the derived figure at the
    # year's scale; zero for an item the report does not print.
    value: Decimal
    place: int  # +1 added, -1 subtracted
    record_ids: tuple[str, ...]  # the anchor row read; none for the derived figure and for a zero


@dataclass(frozen=True)
class OcfComparison:
    """The operating cash flow comparison of one fiscal year. Without a code it is not tied."""

    # Signed, exact, at the year's scale: positive when the issuer reports more than the identity explains.
    residual: Decimal | None
    # Reported less derived operating cash flow at the year's scale, shown beside the residual:
    # what the named items have to explain.
    without_named_items: Decimal | None
    code: int | None
    figures: int | None  # the rounded figures of the identity, the total included
    terms: tuple[Term, ...]  # empty when the figures could not be compared
    reason: str | None  # why no code could be given


def lines_of_derived(lines: Mapping[str, Line]) -> tuple[Line, ...]:
    """The lines derived operating cash flow is built from; each row of one is a printed and so a rounded figure."""
    return tuple(line for line in lines.values()
                 if line.cash_effect is not None and line.name not in _AFTER_DERIVED)


def compare(derived: Decimal | None, year: ObservationV2 | None, lines: Mapping[str, Line],
            anchors: Mapping[str, list[ObservationV2]], stated: Set[str], unit_scale: int | None,
            judge: Callable[[Decimal, int], int] | None) -> OcfComparison:
    """Compare derived with reported operating cash flow once the named items are counted.

    `derived` is the method's figure at the scale of `year`, a supplied flow of the year whose
    context states the year's period, currency and scale; a withheld year has none. `anchors` are the rows of the year's
    report and of the snapshot's own issuer, by figure name. `judge` gives the tie code of a
    residual in single currency units for a count of rounded figures; it is none, like
    `unit_scale`, when the anchors state no usable rounding unit.
    """
    if year is None:
        return OcfComparison(None, None, None, None, (), f"{_NOT_JUDGED}the year's lines could not be read")
    if derived is None:
        return OcfComparison(None, None, None, None, (), f"{_NOT_JUDGED}the year has no derived operating cash flow")
    if not derived.is_finite():
        reason = f"{_NOT_JUDGED}the derived operating cash flow is no finite amount"
        return OcfComparison(None, None, None, None, (), reason)
    named: list[Term] = []
    defects: list[str] = []
    with localcontext(EXACT):
        # Every amount is brought to single currency units by its own scale, exactly.
        gap = -derived.scaleb(year.context.scale)
        for item in _ITEMS:
            rows = anchors.get(item.name, [])
            defect = _defect(item, rows, year, stated, unit_scale)
            if defect:
                defects.append(defect)
            elif rows:
                named.append(Term(item.name, rows[0].value, item.place, (rows[0].record_id,)))
                gap += item.place * rows[0].value.scaleb(rows[0].context.scale)
            else:
                named.append(Term(item.name, Decimal(0), item.place, ()))
        if defects:
            return OcfComparison(None, None, None, None, (), _NOT_JUDGED + "; ".join(defects))
        reported = named[0]
        residual = gap.scaleb(-year.context.scale)
        printed_scale = anchors[reported.name][0].context.scale
        without = reported.value.scaleb(printed_scale - year.context.scale) - derived
    terms = (reported, Term(DERIVED_OPERATING_CASH_FLOW, derived, -1, ()), *named[1:])
    figures = sum(len(line.record_ids) for line in lines_of_derived(lines)) + sum(1 for term in terms if term.record_ids)
    if judge is None:
        reason = f"{_NOT_JUDGED}the anchors state no usable rounding unit"
        return OcfComparison(residual, without, None, figures, terms, reason)
    return OcfComparison(residual, without, judge(gap, figures), figures, terms, None)


def _defect(item: _Item, rows: list[ObservationV2], year: ObservationV2, stated: Set[str],
            unit_scale: int | None) -> str | None:
    """Why the anchors do not give the item's figure; none when one sound row does or the item counts as zero."""
    if not rows:
        if item.name == DIVIDENDS_RECEIVED_INVESTING or (item.name in STATABLE_ITEMS and item.name in stated):
            return None
        statable = " and no statement that the report prints none" if item.name in STATABLE_ITEMS else ""
        return f"Anchor figure '{item.name}' has no anchor{statable}"
    if len(rows) != 1:
        cited = ", ".join(sorted(row.record_id for row in rows))
        return f"Anchor figure '{item.name}' has {len(rows)} anchors where one is expected: {cited}"
    (row,) = rows
    context = row.context
    # A table declared nullable can hold a row without a value; such a row states no figure.
    if row.value is None:
        return f"Anchor of '{item.name}' has no value"
    if context.basis != item.kind:
        return f"Anchor of '{item.name}' is declared as '{context.basis}' and its kind is '{item.kind}'"
    covered, expected = (period_of(context), row.observation_date), (period_of(year.context), year.observation_date)
    if covered != expected:
        return (f"Anchor of '{item.name}' states another period than the year: {covered[0]} observed "
                f"{covered[1]}, not {expected[0]} observed {expected[1]}")
    if money_of(context) != money_of(year.context):
        return f"Anchor of '{item.name}' is in {money_of(context)} and the year's lines in {money_of(year.context)}"
    # The parser gives every monetary figure the unit's scale (decision 76).
    if unit_scale is not None and context.scale != unit_scale:
        return f"Anchor of '{item.name}' is at scale {context.scale} and the rounding unit at scale {unit_scale}"
    if row.value * item.signs < 0:
        return f"Anchor of '{item.name}' is {row.value:f} and this {item.kind} is never negative; the sign is not flipped"
    return None
