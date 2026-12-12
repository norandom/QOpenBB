"""Resolve expected dates before joining qualified source evidence."""

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from .contracts import Window
from .evidence import Calendar, Listing, Missing, Observation, Receipt
from .observations import Qualified, qualify
from .registry import Source, calendar_for, session_close


@dataclass(frozen=True)
class Dates:
    sessions: tuple[date, ...]
    previous: date | None
    reason: Literal["unknown_schedule", "no_session"] | None = None

    @property
    def start(self) -> date | None:
        return self.sessions[0] if self.sessions else None

    @property
    def end(self) -> date | None:
        return self.sessions[-1] if self.sessions else None


def _sessions(source: Source, window: Window) -> set[date] | None:
    calendar = calendar_for(source.calendar, window.start, window.end)
    if isinstance(calendar, Missing) or calendar.cadence != source.cadence:
        return None
    cutoff = window.cutoff.astimezone(ZoneInfo(calendar.zone))
    end = min(window.end, cutoff.date())
    days = {day for day in calendar.sessions if day <= end}
    if isinstance(source.candidate, Listing) and cutoff.date() in days:
        close = session_close(calendar, cutoff.date())
        if isinstance(close, Missing):
            return None
        if cutoff.time() < close:
            days.remove(cutoff.date())
    return days


def expected(window: Window, *sources: Source) -> Dates:
    """Intersect complete calendars so a prior session may precede the window."""
    common = None
    for source in sources:
        days = _sessions(source, window)
        if days is None:
            return Dates((), None, "unknown_schedule")
        common = days if common is None else common & days
    if common is None:
        return Dates((), None, "unknown_schedule")
    sessions = tuple(sorted(day for day in common if day >= window.start))
    if not sessions:
        return Dates((), None, "no_session")
    previous = max((day for day in common if day < sessions[-1]), default=None)
    return Dates(sessions, previous)


@dataclass(frozen=True)
class Slot:
    instrument: str
    day: date
    point_in_time: tuple[Observation, ...]
    retrospective: tuple[Observation, ...]


@dataclass(frozen=True)
class Schedule:
    dates: Dates
    qualified: Qualified
    slots: tuple[Slot, ...]

    @property
    def gaps(self) -> tuple[tuple[str, date], ...]:
        """A retrospective value is displayable only with its availability label."""
        return tuple(
            (slot.instrument, slot.day)
            for slot in self.slots
            if not slot.point_in_time and not slot.retrospective
        )


def _index(rows, sources, window):
    index = defaultdict(list)
    for row in rows:
        source = sources.get(row.candidate.key)
        if (
            source is None
            or row.candidate != source.candidate
            or row.field != source.field
            or row.operation == "quotes"
            or row.calendar != source.calendar
            or row.cadence != source.cadence
        ):
            continue
        calendar = calendar_for(source.calendar, window.start, window.end)
        if isinstance(calendar, Missing) or row.zone != calendar.zone:
            continue
        day = row.observed
        if isinstance(day, datetime):
            day = day.astimezone(ZoneInfo(calendar.zone)).date()
        if isinstance(row.candidate, Listing):
            close = session_close(calendar, day)
            if row.session != day or isinstance(close, Missing):
                continue
            closed = datetime.combine(day, close, ZoneInfo(calendar.zone))
            if any(
                isinstance(stamp, datetime) and stamp < closed
                for stamp in (row.observed, row.acquired, row.published, row.vintage)
            ):
                continue
        index[row.candidate.key, day].append(row)
    return index


def resolve(
    window: Window,
    sources: tuple[Source, ...],
    observations: tuple[Observation, ...],
    receipts: tuple[Receipt, ...],
) -> Schedule:
    """Retain every eligible revision and expose missing operands by date and identity."""
    dates = expected(window, *sources)
    qualified = qualify(observations, receipts, window)
    if dates.reason:
        return Schedule(dates, qualified, ())
    days = dates.sessions
    if dates.previous and dates.previous < days[0]:
        days = (dates.previous, *days)
    members = {source.candidate.key: source for source in sources}
    proven = _index(qualified.point_in_time, members, window)
    historical = _index(qualified.retrospective, members, window)
    slots = tuple(
        Slot(key, day, tuple(proven[key, day]), tuple(historical[key, day]))
        for key in members
        for day in days
    )
    return Schedule(dates, qualified, slots)


@dataclass(frozen=True)
class Freshness:
    status: Literal["unknown", "stale", "fresh"]
    age_days: int
    deadline: datetime | None = None


def freshness(
    calendar: Calendar | Missing,
    latest: date,
    cutoff: datetime,
    publications: Mapping[date, datetime],
) -> Freshness:
    """Use the latest eligible source date and documented releases by reference date."""
    if cutoff.utcoffset() is None:
        raise ValueError("Cutoff requires a time zone.")
    if isinstance(calendar, Missing):
        # Without a source zone use the supplied cutoff's civil date.
        return Freshness("unknown", (cutoff.date() - latest).days)
    zone = ZoneInfo(calendar.zone)
    age = (cutoff.astimezone(zone).date() - latest).days
    unknown = Freshness("unknown", age)
    if (
        age < 0
        or latest not in calendar.sessions
        or isinstance(calendar.delay_seconds, Missing)
    ):
        return unknown
    following = min((day for day in calendar.sessions if day > latest), default=None)
    release = publications.get(following) if following else None
    if release is None or release.utcoffset() is None:
        return unknown
    deadline = release.astimezone(UTC) + timedelta(seconds=calendar.delay_seconds)
    status = "stale" if cutoff.astimezone(UTC) > deadline else "fresh"
    return Freshness(status, age, deadline)
