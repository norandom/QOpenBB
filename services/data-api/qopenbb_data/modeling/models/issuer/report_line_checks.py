"""One supplied line of a fiscal year against its report anchor, for `issuer_annual_fcf@1`.

This is a support module of the report checks in `report_checks.py` and no method
of its own. It compares one supplied row with the anchor of the same line and
date: the figure typed from the issuer's report. Both amounts are brought to
single currency units by their own scale, exactly, so a line supplied in units
is compared with an anchor printed in millions without rounding. The residual
is the anchor less the supplied line, stated at the scale of the supplied row.

A line and its anchor are compared only when they are one figure: the same
fiscal period, report type and dates, the kind the line's name fixes, the same
currency, and a legitimate sign on both. A kind, a sign or a unit is never
corrected. A row that is not the report's figure gets no code and therefore
never ties, also when it is a line shown beside FCF, whose kind and sign the
reading does not judge because it never enters FCF (decision 47).

The band and the tie codes are owned by `report_checks.py`, which passes the
judgement of a residual in; this module imports nothing from it.

Follows section 3 of design-annual-fcf.md and the accepted input-mapping.md.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext

from ...contracts.inputs import FinancialContext
from ...contracts.v2.inputs import ObservationV2
from .annual_fcf_lines import EXACT, Line, LineRule

# A supplied line and its anchor are the two figures of their identity. Half a unit for each is
# one unit, which already passes, so a line passes or fails and is never within rounding.
LINE_FIGURES = 2


@dataclass(frozen=True)
class LineCheck:
    """One supplied figure against its anchor. Without a code the figure was not compared and is not tied."""

    line: str
    balance_date: date | None  # tells the opening from the closing balance; none for a figure of the period
    supplied: Decimal  # statement sign, at the scale of the supplied row
    anchor: Decimal | None  # as printed, at the scale of the anchor row
    residual: Decimal | None  # anchor less supplied line, exact, at the scale of the supplied row
    code: int | None
    reason: str | None  # why no code could be given
    record_ids: tuple[str, ...]  # the supplied row, then the anchor rows read for it


def label_of(name: str, balance_date: date | None) -> str:
    return name if balance_date is None else f"{name} at {balance_date.isoformat()}"


def money_of(context: FinancialContext) -> str | None:
    """The currency of an amount; for a row that is no currency amount, its unit."""
    return context.currency if context.unit == "currency" else context.unit


def period_of(context: FinancialContext) -> str:
    """What a figure covers: fiscal period, report type, stock or flow, and its dates."""
    return (f"{context.fiscal_period} {context.frequency} {context.quantity} "
            f"{context.period_start} to {context.period_end}")


def check_line(line: Line, row: ObservationV2, anchors: list[ObservationV2],
               judge: Callable[[Decimal], int] | None) -> LineCheck:
    """One supplied row against the anchor of its line and date.

    `judge` gives the tie code of a residual in single currency units; it is none when the
    anchors state no usable rounding unit, and the residual is then stated without a code.
    """
    balance_date = row.observation_date if line.rule.kind == "balance" else None
    label, value = label_of(line.name, balance_date), row.value or Decimal(0)
    # A balance anchor carries its balance date and a figure of the period the year end, as the
    # supplied row does, so the date alone finds the anchor of an opening or a closing balance.
    dated = [anchor for anchor in anchors if anchor.observation_date == row.observation_date]
    cited = (row.record_id, *(anchor.record_id for anchor in dated))
    if len(dated) != 1:
        reason = f"Line '{label}' has no anchor"
        if dated:
            reason = f"Line '{label}' has {len(dated)} anchors where one is expected"
        return LineCheck(line.name, balance_date, value, None, None, None, reason, cited)
    (anchor,) = dated
    reason = _incomparable(line, row, anchor)
    if reason or anchor.value is None:
        return LineCheck(line.name, balance_date, value, anchor.value, None, None, reason, cited)
    # Both amounts are brought to single currency units by their own scale, exactly.
    with localcontext(EXACT):
        gap = anchor.value.scaleb(anchor.context.scale) - value.scaleb(row.context.scale)
        residual = gap.scaleb(-row.context.scale)
    if judge is None:
        reason = f"Line '{label}' is not judged: the anchors state no usable rounding unit"
        return LineCheck(line.name, balance_date, value, anchor.value, residual, None, reason, cited)
    return LineCheck(line.name, balance_date, value, anchor.value, residual, judge(gap), None, cited)


def _wrong_sign(figure: str, value: Decimal, rule: LineRule) -> str | None:
    if value * rule.signs >= 0:
        return None
    direction = "negative" if rule.signs > 0 else "positive"
    return f"{figure} is {value:f} and this {rule.kind} is never {direction}; the sign is not flipped"


def _incomparable(line: Line, row: ObservationV2, anchor: ObservationV2) -> str | None:
    """Why a line and its anchor are not one figure; a kind, sign or unit is never corrected."""
    stated, supplied, rule = anchor.context, row.context, line.rule
    if anchor.value is None:
        return f"Anchor of '{line.name}' has no value"
    # The reading passes a line shown beside FCF whatever kind and sign its row has, because it
    # never enters FCF. Such a row is not the report's figure, so it never ties (decision 47).
    if supplied.basis != rule.kind:
        return f"House line '{line.name}' is declared as '{supplied.basis}' and its kind is '{rule.kind}'"
    if fault := _wrong_sign(f"House line '{line.name}'", row.value or Decimal(0), rule):
        return fault
    if period_of(stated) != period_of(supplied):
        return (f"Anchor of '{line.name}' states another period than the line: "
                f"{period_of(stated)}, not {period_of(supplied)}")
    if stated.basis != rule.kind:
        return f"Anchor of '{line.name}' is declared as '{stated.basis}' and its kind is '{rule.kind}'"
    if money_of(stated) != money_of(supplied):
        return f"Anchor of '{line.name}' is in {money_of(stated)} and the line in {money_of(supplied)}"
    return _wrong_sign(f"Anchor of '{line.name}'", anchor.value, rule)
