"""Which report a fiscal year is read from, restated for the independent recalculation of annual FCF.

This is a support module of the reference of `issuer_annual_fcf@1` and no
reference of its own. A later report restates a year in its comparative
column, so a year can be supplied in more than one version, and the versions
are never mixed: every flow and balance of the year comes from one report.
This module chooses that report among the complete ones by the order of
decisions 35, 55 and 58, restated here as a pairwise "is later" relation.

The report cycle orders the reports: the later period end is the later
statement of the year, and at one period end the annual report ranks after an
interim one. When every complete report states one publication date, the later
date decides first. No date is claimed that was not supplied. Reports the
order cannot tell apart leave the year without a report, and so without a
reference figure.

Whether a report is complete for the year is the caller's question, because it
rests on the reference's own statement of the house lines. Nothing is imported
from `models/issuer/`.

Follows sections 2 and 3 ("Dates") of design-annual-fcf.md and the accepted
input-mapping.md ("Report identity").
"""

from collections.abc import Callable, Iterable
from datetime import date, datetime

from ...contracts.v2.inputs import ObservationV2

# Rows of one report by house line name.
Rows = dict[str, list[ObservationV2]]
# Report types of the mapping. Interim reports of one period end have no order among themselves.
_ANNUAL, _INTERIM = "annual", frozenset({"half_year", "quarterly"})


def _all(rows: Rows) -> Iterable[ObservationV2]:
    return (row for group in rows.values() for row in group)


def latest_complete(reports: dict[str, Rows], is_complete: Callable[[str, Rows], bool]) -> str | None:
    """The one report the year is read from, or none when the design gives no single report.

    `is_complete` says whether a report, by its identity and rows, shows the year
    and leaves no line of it open.
    """
    complete = [report_id for report_id, rows in sorted(reports.items()) if is_complete(report_id, rows)]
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


def _publication_date(rows: Rows) -> datetime | None:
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
