"""The one report a fiscal year is read from, chosen for `issuer_annual_fcf@1`.

This module owns the one-report rule of the annual FCF method. It is a support
module of `issuer_annual_fcf@1` and no method of its own: it groups the year's
`house_lines` rows by the report they name, chooses the report the year is read
from and returns every other report's version apart. `annual_fcf_lines.py`
reads the chosen report's lines.

All flows and balances of a year, opening balances included, come from one
report. A later report restates a year in its comparative column, usually
without that year's opening balances. Differencing its closing balance against
the opening balance of the original report would show a working-capital
release that never happened, after a restatement or an IFRS 5
reclassification. So the year is read from the latest supplied report that
shows the year: one that supplies a flow of the year, at least one operating
account, and both the opening and the closing balance of every operating
account it supplies. A report that does not, such as a single restated row or
a comparative column without an opening balance, is never chosen and is kept
apart. When no report shows the year, it has no same-basis opening balance
and is withheld.

Among the reports that show the year, only a complete one is chosen (decision
54): one that leaves no line of the year without a row or a stated absence. A
later report that restates part of the year is kept apart, and the year is
read from the latest complete report. When none is complete, the latest report
that shows the year is read, so that the year is withheld with its missing
lines named. A later report that shows the year and supplies every required
line, but whose absent lines are not stated, is never passed over silently
(decision 57): the chosen report is still read, and the year is withheld with
that report named, so that its lines are stated or it is removed. How complete
a report is is the reading's question, which this module asks through the
`grade` argument.

The report cycle orders the reports (decision 35): the later period end is the
latest, and an annual report ranks after an interim report of the same period
end. When every report the choice is among states exactly one publication
date, the later date is the latest and the cycle only breaks a tie. No date is claimed
that was not supplied. Reports that cannot be ordered withhold the year, and
so does a report that states two publication dates. In a year of reported
lines, a report whose identity is not `<report type>.<period end>`, or that
ends before the snapshot's fiscal year end and so cannot show that year,
withholds the year with the report named. A projected year holds one
assumption identity (decision 59); two withhold it with both named. A table
that holds projected and reported lines together is withheld as a whole,
whatever identities its rows name, and nothing is read.

The rows must also be the year and the issuer of the snapshot, which records
its slice in its provenance: a flow covers the snapshot's fiscal year, a
balance is dated at its opening or its closing date, and every row is the
snapshot's own issuer's (decision 53). Rows that agree with each other can
still be another year's or another issuer's, so the year is then withheld with
the lines named. A row whose frequency is not the type of the report it names
contradicts itself about its report, and a row dated on another day than the
period end it states contradicts itself about its date; either withholds the
year as well. The slice states no period start; the start is the one most
flows state, and the opening date is the day before it. A flow that states no
start leaves the opening date unknown and withholds the year. From that start
to the period end the flows cover 350 to 380 days (decision 56), which admits a
leap year and a 53-week year and refuses a stub period or two years in one.

Follows section 2 and section 3 ("Dates") of design-annual-fcf.md and the
accepted input-mapping.md ("Report identity").
"""

from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Set
from dataclasses import dataclass
from datetime import date, timedelta

from ...contracts.v2.inputs import ObservationV2

HOUSE_LINES = "house_lines"
ANCHORS = "anchors"
# The rows of one report by house line name.
Rows = dict[str, list[ObservationV2]]
# Report types of the mapping. An annual report closes the cycle of its period end.
_ANNUAL, _INTERIM = "annual", ("half_year", "quarterly")
# The entries of `slice_restriction()` that name the snapshot's issuer and fiscal year.
_ISSUER, _FISCAL_PERIOD, _PERIOD_END = "entity_id", "fiscal_period", "period_end"
# Days a fiscal year covers, from its first to its last day (decision 56).
_YEAR_DAYS = (350, 380)
# How complete a report is for the year, as the reading grades it. `UNSTATED`: every required
# line and group has a value, and some line has neither a row nor a stated absence.
COMPLETE, UNSTATED, PARTIAL = "complete", "absent lines not stated", "required lines missing"
Grade = Callable[[str, Rows], str]


@dataclass(frozen=True)
class ReportChoice:
    """The report the year is read from, the versions kept apart and the reasons the year is withheld."""

    report_id: str | None  # none when no report can be chosen
    named: Rows  # the chosen report's rows by house line name
    # Every other supplied report's version of the year, by report identity: its rows as supplied,
    # in record order, without null-valued rows. An earlier report and a later one that was passed
    # over are both here. They never enter the calculation.
    other_versions: dict[str, tuple[ObservationV2, ...]]
    faults: tuple[str, ...]


def choose_report(rows: Iterable[ObservationV2], recorded: Mapping[str, str], accounts: Set[str],
                  grade: Grade) -> ReportChoice:
    """Choose the year's report among the supplied rows.

    `recorded` is the snapshot's provenance query, which holds its slice, and
    `accounts` are the house lines that are operating balances. `grade` says
    how complete a report is for the year, by its identity and rows.
    """
    by_report: dict[str, Rows] = {}
    for row in rows:
        name, _, report_id = row.metric_id.partition("@")
        by_report.setdefault(report_id, {}).setdefault(name, []).append(row)
    faults = _year_faults(by_report, recorded, accounts)
    unusable = _mix_faults(by_report) + _report_faults(by_report, recorded.get(_PERIOD_END))
    # A report that cannot be placed leaves no choice to make: nothing is read.
    report_id, fault = (None, None) if unusable else _latest(by_report, accounts, grade)
    faults += unusable if fault is None else [fault]
    if report_id is not None:
        faults += _passed_over(report_id, by_report, accounts, grade)
    others = {
        other: tuple(sorted((row for rows in named.values() for row in rows), key=lambda row: row.record_id))
        for other, named in sorted(by_report.items()) if other != report_id
    }
    return ReportChoice(report_id, by_report.get(report_id, {}), others, tuple(faults))


def _latest(by_report: dict[str, Rows], accounts: Set[str], grade: Grade) -> tuple[str | None, str | None]:
    """The latest complete report that shows the year, or the reason there is none."""
    if not by_report:
        return None, f"Table '{HOUSE_LINES}' holds no house line of the year"
    if "" in by_report:
        return None, f"House lines name no report after '@': {', '.join(sorted(by_report['']))}"
    gaps = {report_id: _gap(named, accounts) for report_id, named in sorted(by_report.items())}
    showing = [report_id for report_id, gap in gaps.items() if gap is None]
    if not showing:
        if len(gaps) == 1 and not accounts & by_report[next(iter(gaps))].keys():
            # One report without any operating account lacks the required group, not an opening
            # balance: the reading names the group.
            return next(iter(gaps)), None
        return None, (
            "No supplied report shows the year's flows with one opening and one closing balance of every operating "
            "account it supplies, so the year has no same-basis opening balance: "
            + "; ".join(f"{report_id} shows {gap}" for report_id, gap in gaps.items())
        )
    # Without a complete report the latest one that shows the year is read, and its missing
    # lines withhold the year by name.
    candidates = [report_id for report_id in showing if grade(report_id, by_report[report_id]) == COMPLETE] or showing
    if len(candidates) == 1:
        return candidates[0], None
    return _ranked(candidates, by_report)


def _mix_faults(by_report: dict[str, Rows]) -> list[str]:
    """Why a table that holds projected and reported lines together is withheld as a whole.

    A projected line is an analyst's estimate and a reported line is a statement figure. A
    year is one or the other, whatever identities the rows name, so that the rules of an
    actual and a projected year never blend. The fewer lines are named.
    """
    rows = [row for named in by_report.values() for rows in named.values() for row in rows]
    kinds: dict[bool, list[ObservationV2]] = {}
    for row in rows:
        kinds.setdefault(row.capture == "analyst_projection", []).append(row)
    if len(kinds) < 2:
        return []
    # The kind with more lines prevails, as in every grouping of the reading; the other is named.
    lines = {projected: _named(group, len(by_report) > 1).split(", ") for projected, group in kinds.items()}
    _, (projected, names) = sorted(lines.items(), key=lambda item: (-len(item[1]), item[1]))
    return [f"The year mixes projected and reported lines ({'projected' if projected else 'reported'}: "
            f"{', '.join(names)}); a year is either projected or actual"]


def _report_faults(by_report: dict[str, Rows], ended: str | None) -> list[str]:
    """Why a supplied report cannot be a version of the snapshot's year, with the report named."""
    rows_of = {report_id: [row for rows in named.values() for row in rows]
               for report_id, named in sorted(by_report.items()) if report_id}
    faults = []
    # A projected year names an assumption identity where an actual year names a report.
    if not any(row.capture == "analyst_projection" for rows in rows_of.values() for row in rows):
        place = {report_id: _cycle_place(report_id) for report_id in rows_of}
        unformed = [f"'{report_id}'" for report_id in rows_of if place[report_id] is None]
        early = [report_id for report_id in rows_of
                 if place[report_id] is not None and ended is not None and place[report_id][0].isoformat() < ended]
        if unformed:
            faults.append(f"House lines name a report whose identity is not of the form "
                          f"'<report type>.<period end>': {', '.join(unformed)}")
        if early:
            faults.append(f"House lines name a report that ends before the snapshot's fiscal year end {ended} "
                          f"and cannot show that year: {', '.join(early)}")
    else:
        projections = [f"'{report_id}'" for report_id, rows in rows_of.items()
                       if any(row.capture == "analyst_projection" for row in rows)]
        if len(projections) > 1:
            faults.append("Projected house lines name more than one assumption identity, and a projected year "
                          f"holds one: {', '.join(projections)}")
    twice = [report_id for report_id, rows in rows_of.items() if len({row.published_at for row in rows} - {None}) > 1]
    if twice:
        faults.append(f"House lines of one report state more than one publication date: {', '.join(twice)}")
    return faults


def _passed_over(chosen: str, by_report: dict[str, Rows], accounts: Set[str], grade: Grade) -> list[str]:
    """The later full reports the choice passed over because their absent lines are not stated (decision 57).

    Such a report may be the year's restated figures. A report that lacks a required line or
    group is a partial version and is kept apart without a fault.
    """
    faults = []
    for other, named in sorted(by_report.items()):
        if other == chosen or _gap(named, accounts) is not None or grade(other, named) != UNSTATED:
            continue
        later = _is_later(other, chosen, by_report)
        if later is not False:
            # Reports that cannot be ordered are treated as later: the year is not read past one silently.
            order = "is later than" if later else "cannot be ordered against"
            faults.append(f"Report {other} {order} {chosen} and shows the year, but its absent lines are not stated; "
                          "state them for that report or remove it")
    return faults


def _is_later(report_id: str, than: str, by_report: dict[str, Rows]) -> bool | None:
    """Whether a report ranks after another; none when the two cannot be ordered.

    Publication dates decide when each of the two states exactly one, otherwise the report cycle.
    """
    cycle = (_cycle_place(report_id), _cycle_place(than))
    if None in cycle:
        return None
    stamps = [{row.published_at for rows in by_report[key].values() for row in rows} for key in (report_id, than)]
    dated = all(len(stamp) == 1 and None not in stamp for stamp in stamps)
    first, second = ((*(stamp if dated else ()), *place) for stamp, place in zip(stamps, cycle, strict=True))
    return None if first == second else first > second


def _gap(named: Rows, accounts: Set[str]) -> str | None:
    """What a report lacks to show the year on one basis; none when it shows it."""
    if all(name in accounts for name in named):
        return "no flow of the year"
    if not any(name in accounts for name in named):
        return "no operating balance"
    one_date = [f"'{name}'" for name, rows in sorted(named.items())
                if name in accounts and len({row.observation_date for row in rows}) < 2]
    return f"one balance date only for {', '.join(one_date)}" if one_date else None


def _ranked(showing: list[str], by_report: dict[str, Rows]) -> tuple[str | None, str | None]:
    """The latest of several reports that show the year, or the reason they cannot be ordered."""
    cycle = {report_id: _cycle_place(report_id) for report_id in showing}
    # Every report here has a place in the cycle: an actual year is refused any other identity
    # before the choice, a projected year holds one identity, and a mixed table is not read.
    stamps = {report_id: {row.published_at for rows in by_report[report_id].values() for row in rows}
              for report_id in showing}
    # A publication date orders the reports only when each of them states exactly one.
    dated = all(len(stamp) == 1 and None not in stamp for stamp in stamps.values())
    place = {report_id: (*(stamps[report_id] if dated else ()), *cycle[report_id]) for report_id in showing}
    latest = max(showing, key=lambda report_id: place[report_id])
    level = sorted(report_id for report_id in showing if place[report_id] == place[latest])
    if len(level) > 1:
        return None, (
            f"Reports {', '.join(level)} have the same place in the report cycle and cannot be ordered; "
            "a year is read from one report and versions are never mixed"
        )
    return latest, None


def _cycle_place(report_id: str) -> tuple[date, int] | None:
    """Period end and rank of a report identity `<report type>.<period end>`; none for any other text."""
    kind, _, ended = report_id.partition(".")
    if kind != _ANNUAL and kind not in _INTERIM:
        return None
    try:
        return date.fromisoformat(ended), int(kind == _ANNUAL)
    except ValueError:
        return None


def _year_faults(by_report: dict[str, Rows], recorded: Mapping[str, str], accounts: Set[str]) -> list[str]:
    """Why the supplied rows are not the snapshot's own year and issuer, every report's version included."""
    if not by_report:
        return []
    issuer, label, ended = (recorded.get(field) for field in (_ISSUER, _FISCAL_PERIOD, _PERIOD_END))
    if issuer is None or label is None or ended is None:
        return ["The snapshot records no issuer, fiscal period and period end of its slice, "
                "so its house lines cannot be matched to a year and an issuer"]
    lines = [(name, rows) for named in by_report.values() for name, rows in named.items()]
    flows = [row for name, rows in lines if name not in accounts for row in rows]
    starts = Counter(row.context.period_start for row in flows if row.context.period_start is not None)
    # The start most flows state; the earlier one when two are stated equally often.
    start = min(starts, key=lambda day: (-starts[day], day)) if starts else None
    year = f"{label} ({'' if start is None else f'{start.isoformat()} to '}{ended})"
    # Without a start the opening date is unknown, so such a flow is a fault of its own and the
    # balance dates of a table whose flows state none are never passed as checked.
    no_start = [row for row in flows if row.context.period_start is None]
    off_period = [row for row in flows if row not in no_start and _period_of(row) != (label, start, ended)
                  or row in no_start and _period_of(row) != (label, None, ended)]
    off_label = [row for name, rows in lines if name in accounts for row in rows if row.context.fiscal_period != label]
    balance_dates = (ended, None if start is None else (start - timedelta(days=1)).isoformat())
    # An account with more than two rows is a fault of the reading, which names it for its count.
    off_date = [row for name, rows in lines if name in accounts and len(rows) <= 2 and start is not None
                for row in rows if row.observation_date.isoformat() not in balance_dates]
    foreign = [row for _, rows in lines for row in rows if row.entity_id != issuer]
    # The report type travels twice, in the report identity and in the frequency. An identity
    # that is no report's, such as a projection's assumption identity, states no type.
    off_type = [row for report_id, named in by_report.items() if _cycle_place(report_id) is not None
                for rows in named.values() for row in rows if row.context.frequency != report_id.partition(".")[0]]
    off_day = [row for _, rows in lines for row in rows if row.observation_date != row.context.period_end]
    several = "are rows of more than one issuer" if len(foreign) < sum(len(rows) for _, rows in lines) else (
        "are rows of an issuer other than the snapshot's own")
    found = (
        (foreign, f"House lines of the year {several}"),
        (off_type, "House lines state a frequency that is not the type of the report they name"),
        (off_day, "House lines are dated on another day than the period end they state"),
        (no_start, f"House lines state no period start, so the opening date of the snapshot's fiscal year {label} "
                   "is unknown"),
        (off_period, f"House lines state a period that is not the snapshot's fiscal year {year}"),
        (off_label, f"Operating balances name a fiscal period other than the snapshot's {label}"),
        (off_date, "Operating balances have a balance date that is neither the opening date "
                   f"{balance_dates[1]} nor the closing date {ended} of the snapshot's fiscal year"),
    )
    faults = [f"{text}: {_named(rows, len(by_report) > 1)}" for rows, text in found if rows]
    return faults + _length_faults(start, ended)


def _length_faults(start: date | None, ended: str) -> list[str]:
    """Why the period the flows state is not one fiscal year; nothing when no flow states a start."""
    try:
        days = (date.fromisoformat(ended) - start).days + 1 if start is not None else None
    except ValueError:
        # A snapshot period end that is no ISO date withholds through the period mismatch of every row.
        return []
    if days is None or _YEAR_DAYS[0] <= days <= _YEAR_DAYS[1]:
        return []
    return [f"House lines cover {days} days from {start.isoformat()} to {ended}; "
            f"a fiscal year covers {_YEAR_DAYS[0]} to {_YEAR_DAYS[1]} days"]


def _period_of(row: ObservationV2) -> tuple[str | None, date | None, str | None]:
    context = row.context
    return context.fiscal_period, context.period_start, None if context.period_end is None else context.period_end.isoformat()


def _named(rows: list[ObservationV2], with_report: bool) -> str:
    """The lines of the rows; with their report where the table holds more than one."""
    return ", ".join(sorted({row.metric_id if with_report else row.metric_id.partition("@")[0] for row in rows}))
