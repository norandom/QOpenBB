"""Ties of interim reports to the issuer's cumulative figures, for results built from interim periods.

A result that uses interim periods, such as a trailing twelve months built from
quarters, rests on figures of quarterly and half-year reports. Before such a
result is shown, those figures tie to the cumulative year-to-date figures of
the issuer's own reports (design section 3, "Interim reports"). This module
states that tie for one figure, such as net income, over the interim reports a
caller names.

What uses it: nothing in `issuer_annual_fcf@1`. A fiscal year is validated by
the anchors of its annual report alone (decision 14), so the year's status,
its residuals and its codes never read an interim row, and interim ties add
no method output. The functions are for results that use interim periods; in
the first delivery that is a trailing period verified on one half-year and
first-quarter pair (requirement 4.5 as narrowed), which the yield lane may
build on. This module is a support module of the report checks (decision 52).

The basis of a report is what its rows state, never what its amounts suggest.
An interim anchor carries the interval of its figure. Reports whose intervals
start together are cumulative: the standalone period between two of them is
the later figure less the earlier one, a subtraction on one basis. Reports
whose intervals follow one another state standalone periods. A report alone
states its period and no basis, and ties to nothing. Reports that leave a gap,
that overlap, or that mix the two bases are rejected, each with a reason
naming the reports (requirement 1.5, decisions 80 and 81). A row whose
frequency or period end is not that of the report it names is refused. The
`fiscal_period` label of a row is not compared: the stated interval governs,
and a trailing period may span two fiscal years. Incompatible restatements
(requirement 1.5) are not handled here; they are deferred with decision 48.

The standalone periods are then summed and compared with a cumulative figure.
For standalone reports that is the report the caller names as their total,
and the residual is judged in the rounding band of the annual checks, with
every standalone period and the total counted as a rounded figure. Cumulative
reports tie to the latest of them: the differences sum back to it exactly, so
the residual is zero and no band is used. A total named beside cumulative
reports, other than their own latest report, or beside one report alone is
rejected, because differences of cumulative figures are no rounded figures and
earn no band (decision 82). Each report rounds to its own unit; when the units
differ and judge the residual differently, no code is given.

A report that states no such figure is named in `no_figure` and is no fault:
many issuers publish first- and third-quarter statements without a cash-flow
statement, and such a quarter has no cash-flow anchors. Nothing is derived
from the remaining reports then.

The functions return data only and read anchor rows, never an anchor file.

Follows section 3 of design-annual-fcf.md and "Interim anchors" of input-mapping.md.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, localcontext

from ...contracts.v2.inputs import ObservationV2
from .annual_fcf_lines import EXACT
from .report_checks import ROUNDING_UNIT, is_tied, own_anchors, tie_code
from .report_line_checks import money_of

CUMULATIVE, STANDALONE = "cumulative", "standalone"
# What the reading of a report returns when the report states no such figure.
_NO_FIGURE = "no figure"


@dataclass(frozen=True)
class StandalonePeriod:
    """One period of the chain with its amount, in statement sign at the tie's scale."""

    period_start: date
    period_end: date
    amount: Decimal
    # One report: the amount as that report states it. Two: the later cumulative figure less the earlier.
    report_ids: tuple[str, ...]


@dataclass(frozen=True)
class InterimTie:
    """The tie of one figure over the named interim reports. Amounts are at `scale`, the latest report's."""

    figure: str
    basis: str | None  # cumulative or standalone as the reports state it; none for one report or a rejected set
    currency: str | None
    scale: int | None
    periods: tuple[StandalonePeriod, ...]
    total_report: str | None  # the report whose cumulative figure the periods are summed to
    total: Decimal | None
    residual: Decimal | None  # the sum of the standalone periods less the cumulative figure
    code: int | None  # the tie code of the residual; none when nothing was judged
    no_figure: tuple[str, ...]  # named reports that state no such figure: no fault
    faults: tuple[str, ...]  # why the reports are rejected, each naming them


@dataclass(frozen=True)
class _Stated:
    """The figure as one report states it; the amount and the rounding unit in single currency units."""

    report_id: str
    start: date
    end: date
    amount: Decimal
    unit: Decimal
    currency: str
    scale: int
    kind: str | None

    @property
    def interval(self) -> str:
        return f"{self.start.isoformat()} to {self.end.isoformat()}"


def interim_tie_holds(tie: InterimTie) -> bool:
    """Whether the reports tie: every report states the figure, none is rejected, and the sum is within the band."""
    return not tie.faults and not tie.no_figure and is_tied(tie.code)


def tie_interim_reports(rows: Iterable[ObservationV2], issuer: str | None, figure: str, reports: Iterable[str],
                        total: str | None = None) -> InterimTie:
    """Tie one figure of the named interim reports to a cumulative figure of the issuer's reports.

    `rows` are anchor rows and `issuer` the snapshot's own issuer; `reports` name the
    reports whose periods build the result, in any order, as `half_year.<period end>`,
    `quarterly.<period end>` or the annual report that closes a cumulative chain. `total`
    names the report whose cumulative figure standalone reports are summed to; cumulative
    reports take none but their own latest report, which is that figure.
    """
    supplied = list(rows)
    names = sorted(set(reports))
    read: dict[str, _Stated] = {}
    faults: list[str] = []
    absent: list[str] = []
    for report_id in sorted({*names, *([] if total is None else [total])}):
        stated, found = _read(report_id, supplied, issuer, figure)
        faults += [fault for fault in found if fault not in faults]
        if stated is _NO_FIGURE:
            absent.append(report_id)
        elif stated is not None:
            read[report_id] = stated
    no_figure = tuple(absent)
    parts = sorted((read[name] for name in names if name in read),
                   key=lambda part: (part.end, part.start, part.report_id))
    if not faults and not no_figure:
        faults += _unlike(list(read.values()))
    rejected = InterimTie(figure, None, None, None, (), total, None, None, None, no_figure, tuple(faults))
    if faults or no_figure or not parts:
        return rejected
    basis, chain_faults = _basis(parts)
    own_latest = basis == CUMULATIVE and total == parts[-1].report_id
    if not chain_faults and total is not None and basis != STANDALONE and not own_latest:
        chain_faults.append(
            f"Report '{total}' is named as the total of {_named(parts)}, which are no standalone periods: one "
            "report alone states no basis, and cumulative reports tie to the latest of them")
    cumulative = read[total] if total is not None else parts[-1] if basis == CUMULATIVE else None
    covered = (parts[0].start, parts[-1].end)
    if not chain_faults and cumulative is not None and (cumulative.start, cumulative.end) != covered:
        chain_faults.append(
            f"The cumulative figure of report '{cumulative.report_id}' covers {cumulative.interval} and the reports "
            f"{_named(parts)} cover {parts[0].start.isoformat()} to {parts[-1].end.isoformat()}")
    if chain_faults:
        return InterimTie(figure, None, None, None, (), total, None, None, None, (), tuple(chain_faults))
    return _judged(figure, basis, parts, cumulative)


def _read(report_id: str, rows: list[ObservationV2], issuer: str | None,
          figure: str) -> tuple[_Stated | str | None, list[str]]:
    """The figure as the report states it, and why it or other rows cannot be read.

    Rows of another issuer and rows that are not typed from the issuer's report are
    never read and reject the tie whatever report they name (decisions 73 and 79). A
    report without the figure gives `_NO_FIGURE` and no fault of its own; a figure that
    cannot be read gives none with its faults.
    """
    anchors, unread = own_anchors(report_id, rows, issuer)
    stated = anchors.get(figure, [])
    if not stated:
        return _NO_FIGURE, unread
    if len(stated) > 1:
        cited = ", ".join(row.record_id for row in stated)
        return None, [*unread, f"Report '{report_id}' states figure '{figure}' {len(stated)} times: {cited}"]
    (row,), units = stated, anchors.get(ROUNDING_UNIT, [])
    context, faults = row.context, _misnamed(row, report_id)
    if row.value is None:
        faults.append(f"Figure '{row.record_id}' of report '{report_id}' has no value")
    if context.period_start is None or context.period_end is None or context.quantity != "flow":
        faults.append(f"Figure '{row.record_id}' of report '{report_id}' covers no period: it is no flow with an "
                      "interval, and a balance keeps its date and is never summed over periods")
    usable = len(units) == 1 and units[0].value is not None and units[0].value > 0
    if not usable or units[0].context.unit != "currency" or units[0].context.currency is None:
        faults.append(f"Report '{report_id}' states no one positive rounding unit in a currency ({len(units)} rows), "
                      f"so figure '{figure}' has no unit to be judged in")
        return None, [*unread, *faults]
    unit = units[0]
    faults += _misnamed(unit, report_id)
    # The parser gives every monetary figure its file's currency and scale; a row that differs did
    # not pass it, and its unit row would judge it in a band of another size (decision 76).
    if (money_of(context), context.scale) != (unit.context.currency, unit.context.scale):
        faults.append(
            f"Figure '{row.record_id}' is in {money_of(context)} at scale {context.scale} and the rounding unit of "
            f"report '{report_id}' is in {unit.context.currency} at scale {unit.context.scale}")
    if faults:
        return None, [*unread, *faults]
    with localcontext(EXACT):
        stated_figure = _Stated(
            report_id, context.period_start, context.period_end, row.value.scaleb(context.scale),
            unit.value.scaleb(unit.context.scale), unit.context.currency, context.scale, context.basis)
    return stated_figure, unread


def _misnamed(row: ObservationV2, report_id: str) -> list[str]:
    """Why a row is not of the report it names: the identity is the report type and the period end.

    Rows of another year or another report under this report's name would otherwise tie
    as if the report stated them.
    """
    frequency, _, ended = report_id.partition(".")
    stated_end = row.context.period_end and row.context.period_end.isoformat()
    if (row.context.frequency, stated_end) == (frequency, ended):
        return []
    return [f"Row '{row.record_id}' states frequency {row.context.frequency} and period end {stated_end}, which is "
            f"not report '{report_id}'"]


def _named(parts: Iterable[_Stated]) -> str:
    return ", ".join(f"'{part.report_id}'" for part in parts)


def _unlike(read: list[_Stated]) -> list[str]:
    """Why the reports do not state one figure: amounts in two currencies, or under two kinds of line."""
    faults = []
    stated = (("currencies", lambda part: part.currency), ("kinds", lambda part: part.kind))
    for label, value_of in stated:
        if len({value_of(part) for part in read}) > 1:
            each = ", ".join(f"'{part.report_id}' {value_of(part)}" for part in read)
            faults.append(f"The reports state the figure in different {label}: {each}")
    return faults


def _basis(parts: list[_Stated]) -> tuple[str | None, list[str]]:
    """The one basis the reports state by their intervals, or why they state none.

    `parts` are in order of period end. Each report is compared with the one before it:
    the same start is the cumulative basis, a start on the next day the standalone basis.
    """
    faults: list[str] = []
    found: dict[str, list[_Stated]] = {CUMULATIVE: [], STANDALONE: []}
    for earlier, later in zip(parts, parts[1:], strict=False):
        pair = f"'{earlier.report_id}' ({earlier.interval}) and '{later.report_id}' ({later.interval})"
        days = (later.start - earlier.end).days
        if (later.start, later.end) == (earlier.start, earlier.end):
            faults.append(f"Reports {pair} state the same period, so one figure is supplied twice")
        elif later.start == earlier.start:
            found[CUMULATIVE] += [earlier, later]
        elif days == 1:
            found[STANDALONE] += [earlier, later]
        elif days > 1:
            faults.append(f"Reports {pair} leave a gap: no report covers the days between them")
        elif later.start < earlier.start or later.end == earlier.end:
            # One period lies inside the other without a common start: a standalone period beside
            # a cumulative one. Their difference is no period either report states.
            faults.append(f"Reports {pair} are on different bases: one is cumulative and the other a standalone "
                          "period inside it")
        else:
            faults.append(f"Reports {pair} overlap: both cover {later.start.isoformat()} to {earlier.end.isoformat()}")
    if faults:
        return None, faults
    if found[CUMULATIVE] and found[STANDALONE]:
        return None, [f"The reports are on different bases: {_named(dict.fromkeys(found[CUMULATIVE]))} are cumulative "
                      f"from one start and {_named(dict.fromkeys(found[STANDALONE]))} follow one another as "
                      "standalone periods"]
    return (CUMULATIVE if found[CUMULATIVE] else STANDALONE if found[STANDALONE] else None), []


def _judged(figure: str, basis: str | None, parts: list[_Stated], cumulative: _Stated | None) -> InterimTie:
    """The standalone periods of an accepted chain and their sum against the cumulative figure."""
    latest = parts[-1]
    faults: list[str] = []
    with localcontext(EXACT):
        periods = [(parts[0].start, parts[0].end, parts[0].amount, (parts[0].report_id,))]
        for earlier, later in zip(parts, parts[1:], strict=False):
            periods.append(
                (earlier.end + timedelta(days=1), later.end, later.amount - earlier.amount,
                 (earlier.report_id, later.report_id)) if basis == CUMULATIVE
                else (later.start, later.end, later.amount, (later.report_id,)))
        stated = tuple(StandalonePeriod(start, end, amount.scaleb(-latest.scale), cited)
                       for start, end, amount, cited in periods)
        if cumulative is None:
            return InterimTie(figure, basis, latest.currency, latest.scale, stated, None, None, None, None, (), ())
        residual = sum((amount for _, _, amount, _ in periods), Decimal(0)) - cumulative.amount
        # Every standalone period and the total is a rounded figure of the identity (design section 3).
        judging = list(dict.fromkeys([*parts, cumulative]))
        codes = {tie_code(residual, part.unit, len(periods) + 1) for part in judging}
        if len(codes) > 1:
            units = ", ".join(f"'{part.report_id}' {part.unit}" for part in judging)
            faults.append(f"The reports state different rounding units and these judge the residual differently, so "
                          f"it is not judged: {units} in single currency units")
        return InterimTie(figure, basis, latest.currency, latest.scale, stated, cumulative.report_id,
                          cumulative.amount.scaleb(-latest.scale), residual.scaleb(-latest.scale),
                          codes.pop() if len(codes) == 1 else None, (), tuple(faults))
