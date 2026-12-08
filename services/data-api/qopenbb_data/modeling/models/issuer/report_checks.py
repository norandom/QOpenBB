"""Checks of a fiscal year against the issuer's own reports, part of `issuer_annual_fcf@1`.

This module owns the validation half of the annual FCF method. Each supplied
statement line is compared with its anchor, a figure typed from the issuer's
report with report and page. Derived operating cash flow, with the finance
cost, dividends and tax items the report names, is compared with reported
operating cash flow; that cross-statement check shows whether the
working-capital account set and the named movements are complete.

A residual is judged in the rounding unit the anchors state and gets a tie
code: within one unit it passes (0), within half a unit per rounded figure of
the identity it is within rounding (1), and anything larger fails (2). A year
is "validated" only when its annual anchors are supplied and every check
passes or is within rounding; otherwise it stays "calculated, not validated"
with FCF and residual visible, and no plug line closes the gap. "Validated"
says the year ties to the reports. It does not say the arithmetic was
independently recalculated, which is what "verified" means.

`check_lines` returns data only. What keeps a year from tying: a supplied line
without its anchor, a line whose anchor cannot be compared or lies outside the
band, a missing figure of the minimum anchor set, an unreadable rounding unit,
a figure both anchored and stated absent (decisions 74 and 75), a shown-only
line that cannot be read or has the wrong sign (decision 47), anchor rows of
another issuer (decision 73), anchor rows that are not labelled as typed from
the issuer's report (decision 79), a year that is not read from its own annual
report (decisions 14 and 48), and every fault of the reading. An anchor that
no supplied line uses is reported and fails nothing. Rows of another
report, such as interim anchors, are not the year's anchors and are not read
here. In the line checks the four required items of the operating cash flow
comparison are judged by presence only: their kind, sign, unit and period belong
to that comparison.

`compare_operating_cash_flow` returns the comparison of the year for the derived
figure the method calculated, and `checks_tie` says whether the line checks and
the comparison both hold, which is what "validated" requires of the checks.

The checks read anchor rows from the snapshot and never an anchor file. The
comparison of one line with its anchor is in the support module
`report_line_checks.py` and the operating cash flow comparison in
`report_ocf_comparison.py`; the band and the tie codes are owned here.

Follows section 3 of design-annual-fcf.md and the accepted input-mapping.md.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, localcontext

from ...contracts.inputs import AssumptionSet
from ...contracts.v2.inputs import InputSnapshotV2, ObservationV2
from .annual_fcf_lines import EXACT, LINE_RULES, OTHER_NAMED_ITEMS, PROJECTED, SHOWN, YearReading
from .annual_fcf_reports import ANCHORS, HOUSE_LINES
from .report_line_checks import LINE_FIGURES, LineCheck, check_line, label_of, money_of
from .report_ocf_comparison import (
    DIVIDENDS_RECEIVED_INVESTING,
    REPORTED_OPERATING_CASH_FLOW,
    STATABLE_ITEMS,
    OcfComparison,
    compare,
)

# Tie codes. Any other value, a missing code included, is a failed check.
PASS, WITHIN_ROUNDING, FAIL = 0, 1, 2
ROUNDING_UNIT = "rounding_unit"
# The minimum anchor set requires reported operating cash flow and the statable items of the
# operating cash flow comparison. A report that prints none of a statable item may state so
# (decision 46); reported operating cash flow admits no stated absence.
# The figures that must be anchored whatever lines the year supplies. Only the statable items
# count as supplied when stated absent; a statement beside an anchor contradicts it (decision 75).
_REQUIRED = (ROUNDING_UNIT, REPORTED_OPERATING_CASH_FLOW, *STATABLE_ITEMS)
# Anchors that belong to no line check: the required figures, dividends received in investing,
# which may be absent, and the share counts, which are not part of a year's status.
_NOT_LINES = (*_REQUIRED, DIVIDENDS_RECEIVED_INVESTING)
_SHARE_COUNTS = "shares_outstanding."
_STATED_ABSENT = "stated_absent."
# The capture label of a figure typed from the issuer's own report (decision 39).
_ISSUER_REPORT = "issuer_report"


@dataclass(frozen=True)
class AnchorChecks:
    """The line checks of one fiscal year against the anchors of its annual report."""

    report_id: str | None
    # In single currency units, none when the anchors state no usable one. An amount at the
    # year's `scale` is brought to single units by that scale before `tie_code` judges it.
    rounding_unit: Decimal | None
    scale: int | None  # the power-of-ten scale of the year's supplied lines and of its outputs
    lines: tuple[LineCheck, ...]
    missing: tuple[str, ...]  # every figure of the minimum anchor set without an anchor
    faults: tuple[str, ...]  # what else keeps the year from tying to its anchors
    unused: tuple[str, ...]  # anchors no supplied line uses: reported, and no failure of the year


def tie_code(residual: Decimal, unit: Decimal, figures: int) -> int:
    """Judge a residual in the rounding unit; both are amounts at one scale.

    `figures` counts every rounded figure of the identity, the total included: each can be
    off by half a unit. At most one unit passes whatever the count, so with one or two
    figures nothing is within rounding. Both amounts are finite, as the input contract
    guarantees for a row value.
    """
    if unit <= 0:
        raise ValueError("a rounding unit is positive")
    if figures < 1:
        raise ValueError("an identity has at least one rounded figure")
    with localcontext(EXACT):
        size = abs(residual)
        if size <= unit:
            return PASS
        return WITHIN_ROUNDING if 2 * size <= figures * unit else FAIL


def is_tied(code: object) -> bool:
    """Whether a tie code says the check holds: pass or within rounding, and nothing else.

    A code is an integer or, as a row value, a finite decimal. A truth value, a float and a
    decimal that is no number are failed checks.
    """
    integer = isinstance(code, int) and not isinstance(code, bool)
    return (integer or (isinstance(code, Decimal) and code.is_finite())) and code in (PASS, WITHIN_ROUNDING)


def lines_tie(checks: AnchorChecks) -> bool:
    """Whether the line checks of the year hold: the anchor set is complete, without a fault, and every line ties.

    A status is derived from a `check_lines` result only, never from a record built by hand:
    the faults of the reading and of the anchors travel in that result.
    """
    return not checks.missing and not checks.faults and all(is_tied(check.code) for check in checks.lines)


def checks_tie(checks: AnchorChecks, comparison: OcfComparison) -> bool:
    """Whether the year's report checks hold: its line checks tie and so does the operating cash flow comparison."""
    return lines_tie(checks) and is_tied(comparison.code)


def compare_operating_cash_flow(derived: Decimal | None, reading: YearReading, inputs: InputSnapshotV2,
                                assumptions: AssumptionSet) -> OcfComparison:
    """Compare the derived operating cash flow of the year with the figure its report states.

    The caller passes the method's own derived figure of an actual year, exact and at the scale
    of the year's lines, or none for a year the method withholds; the comparison is then not
    judged. It is not called for a projected year, which has no report. The anchors are those
    `check_lines` reads: the rows of the year's report and of the snapshot's own issuer. The band
    counts the rounded figures of this identity.

    The residual and the gap before the named items are at the year's scale in statement sign,
    positive when the issuer reports more than the identity explains. "Validated" is taken from
    `checks_tie` only, never from this code alone: the faults of the reading and of the anchors
    travel in the line checks.
    """
    recorded = dict(inputs.provenance.query)
    anchors, _ = _own_anchors(reading.report_id, _rows(inputs, ANCHORS), recorded.get("entity_id"))
    units = anchors.get(ROUNDING_UNIT, [])
    unit, _ = _rounding_unit(units, reading, recorded)
    # The year's period, currency and scale are those of its net income row, a flow every year supplies.
    cited = reading.lines["net_income"].record_ids if "net_income" in reading.lines else ()
    year = next((row for row in _rows(inputs, HOUSE_LINES) if row.record_id in cited), None)
    judge = None if unit is None else lambda gap, figures: tie_code(gap, unit, figures)
    return compare(derived, year, reading.lines, anchors, _stated_absent(assumptions, reading.report_id),
                   None if unit is None else units[0].context.scale, judge)


def check_lines(reading: YearReading, inputs: InputSnapshotV2, assumptions: AssumptionSet) -> AnchorChecks:
    """Check every supplied line of the year against its anchor and name what the minimum anchor set lacks.

    The anchors are the rows of the report the year was read from. A line stated absent has
    no row and needs no anchor. Net borrowing of an actual year is ignored by the method and
    is not checked.
    """
    recorded = dict(inputs.provenance.query)
    anchors, unread = _own_anchors(reading.report_id, _rows(inputs, ANCHORS), recorded.get("entity_id"))
    units = anchors.get(ROUNDING_UNIT, [])
    unit, fault = _rounding_unit(units, reading, recorded)
    unit_scale = units[0].context.scale if units else None
    judge = None if unit is None else lambda gap: tie_code(gap, unit, LINE_FIGURES)
    # A year the reading withholds never ties, whatever its anchors say.
    faults = [*reading.faults, *_other_report(reading.report_id, recorded), *unread, *([fault] if fault else [])]
    # A line shown beside FCF that cannot be read never withholds FCF, and the year does not tie.
    faults += [reason for name, reason in sorted(reading.unread.items()) if LINE_RULES[name].presence == SHOWN]
    supplied = {row.record_id: row for row in _rows(inputs, HOUSE_LINES)}
    stated = _stated_absent(assumptions, reading.report_id)
    checks: list[LineCheck] = []
    contradicted: list[str] = []
    for line in reading.lines.values():
        named = anchors.get(line.name, [])
        if line.rule.presence == PROJECTED:
            continue
        if named and not line.record_ids:
            cited = [row.record_id for row in named]
            contradicted += cited
            faults.append(
                f"House line '{line.name}' is stated absent for the report and has an anchor: {', '.join(cited)}")
        checks += [check_line(line, supplied[record_id], named, judge) for record_id in line.record_ids]
    read = {record_id for check in checks for record_id in check.record_ids}
    # The parser gives every monetary figure the unit's scale; a unit row of another scale could
    # widen the band for rows that did not pass it (decision 76). The line's own scale is free.
    off_scale = [f"{row.record_id} at scale {row.context.scale}" for rows in anchors.values() for row in rows
                 if unit is not None and row.record_id in read and row.context.scale != unit_scale]
    if off_scale:
        faults.append(
            f"Anchors are at another scale than the rounding unit's scale {unit_scale}: {', '.join(off_scale)}")
    absent = [name for name in _REQUIRED
              if name not in anchors and not (name in STATABLE_ITEMS and name in stated)]
    faults += [f"Anchor figure '{name}' has both an anchor and the statement '{_STATED_ABSENT}{name}'"
               for name in _REQUIRED if name in anchors and name in stated]
    missing = [name for name in absent if name == ROUNDING_UNIT]
    missing += [label_of(check.line, check.balance_date) for check in checks if len(check.record_ids) == 1]
    missing += [name for name in absent if name != ROUNDING_UNIT]
    spare = [
        (name, row.record_id) for name, rows in sorted(anchors.items())
        if name not in _NOT_LINES and not name.startswith(_SHARE_COUNTS)
        for row in rows if row.record_id not in read and row.record_id not in contradicted
    ]
    # The statement says the report names no further non-cash item, and the anchor is one.
    items = [record_id for name, record_id in spare
             if OTHER_NAMED_ITEMS in stated and name.startswith("noncash_") and name not in LINE_RULES]
    if items:
        faults.append(f"The statement '{_STATED_ABSENT}{OTHER_NAMED_ITEMS}' is made and a named non-cash item "
                      f"has an anchor: {', '.join(items)}")
    # A line with a row and no check could not be read, or is net borrowing of an actual year.
    unchecked = {row.metric_id.partition("@")[0] for row in supplied.values()
                 if row.value is not None and row.metric_id.partition("@")[2] == reading.report_id}
    unchecked -= {check.line for check in checks}
    unused = [
        f"Anchor '{record_id}' is of the supplied line '{name}', which is not checked, and is not read"
        if name in unchecked else f"Anchor '{record_id}' matches no supplied line of the year and is not read"
        for name, record_id in spare if record_id not in items
    ]
    return AnchorChecks(reading.report_id, unit, reading.scale, tuple(checks), tuple(missing), tuple(faults),
                        tuple(unused))


def _rows(inputs: InputSnapshotV2, table_id: str) -> list[ObservationV2]:
    return [row for table in inputs.tables if table.table_id == table_id for row in table.rows]


def _other_report(report_id: str | None, recorded: Mapping[str, str]) -> list[str]:
    """Why a year that is not read from its own annual report does not tie.

    A fiscal year is validated by its annual report's anchors only (decision 14). A year
    read from a later report's comparative columns, or from a report of another type, has
    no agreed way to be anchored (decision 48), so anchors under that report's identity
    never validate it.
    """
    own = f"annual.{recorded.get('period_end')}"
    if report_id is None or report_id == own:
        return []
    return [f"The year is read from report '{report_id}' and not from its own annual report '{own}'; "
            "a fiscal year is validated against the anchors of its own annual report only"]


def _own_anchors(report_id: str | None, rows: list[ObservationV2],
                 issuer: str | None) -> tuple[dict[str, list[ObservationV2]], list[str]]:
    """The anchors of the year's report by figure name, and the faults naming the rows that are not read.

    A year is validated against figures typed from its own reports. Rows of another issuer
    are never read (decision 73), and neither are rows under another capture label than
    `issuer_report` (decision 79): a provider's own figure agrees with the provider's line
    by construction. Either holds whatever report the row names, and each kind is named in
    one fault.
    """
    anchors: dict[str, list[ObservationV2]] = {}
    foreign, mislabelled = [], []
    for row in sorted(rows, key=lambda row: row.record_id):
        name, _, named_report = row.metric_id.partition("@")
        if row.entity_id != issuer:
            foreign.append(row.record_id)
        elif row.capture != _ISSUER_REPORT:
            mislabelled.append(row.record_id)
        elif named_report == report_id:
            anchors.setdefault(name, []).append(row)
    found = (
        (foreign, "Anchors of an issuer other than the snapshot's own are not read"),
        (mislabelled, f"Anchors that are not labelled '{_ISSUER_REPORT}' are not read"),
    )
    return anchors, [f"{text}: {', '.join(cited)}" for cited, text in found if cited]


def _rounding_unit(rows: list[ObservationV2], reading: YearReading,
                   recorded: Mapping[str, str]) -> tuple[Decimal | None, str | None]:
    """The rounding unit in single currency units, or why the anchors state none that can judge the year.

    The unit is one row of the year's report, dated at the year end, without a period start or
    a kind. A row of another year or report type would judge the year in a unit its report
    does not round to.
    """
    if len(rows) != 1:
        return None, f"The anchors state {len(rows)} rounding units where one is expected" if rows else None
    (row,) = rows
    context, currency, ended = row.context, reading.currency, recorded.get("period_end")
    identity = (
        ("fiscal period", context.fiscal_period, recorded.get("fiscal_period")),
        ("period end", context.period_end and context.period_end.isoformat(), ended),
        ("frequency", context.frequency, (reading.report_id or "").partition(".")[0]),
        ("period start", context.period_start and context.period_start.isoformat(), None),
        ("observation date", row.observation_date.isoformat(), ended), ("kind", context.basis, None),
    )
    off = [f"{part} {stated}, not {expected}" for part, stated, expected in identity if stated != expected]
    if off:
        return None, f"Rounding unit '{row.record_id}' is not the unit of the year's report: {'; '.join(off)}"
    if row.value is None or row.value <= 0:
        return None, f"Rounding unit '{row.record_id}' is {row.value} and must be positive"
    if money_of(context) != currency or context.unit != "currency":
        lines = f"in {currency}" if currency else "state no one currency"
        return None, f"Rounding unit '{row.record_id}' is in {money_of(context)} and the year's lines {lines}"
    # A unit row without a currency agrees with lines that state no one currency on nothing.
    if currency is None:
        return None, f"Rounding unit '{row.record_id}' judges nothing: the year's lines state no one currency"
    return row.value.scaleb(row.context.scale, EXACT), None


def _stated_absent(assumptions: AssumptionSet, report_id: str | None) -> set[str]:
    """The names the input states the report does not have; the set's version names its one report."""
    if assumptions.version != report_id:
        return set()
    return {item.assumption_id.removeprefix(_STATED_ABSENT) for item in assumptions.assumptions
            if item.assumption_id.startswith(_STATED_ABSENT) and item.value is True}


