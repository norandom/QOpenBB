"""Reconstruct monitor operands from unmerged rows and reviewed calendar evidence."""

import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from importlib.resources import files
from typing import Protocol
from zoneinfo import ZoneInfo

from ..monitor.contracts import Window
from ..monitor.evidence import Candidate, Listing, Missing, Observation, Receipt


class Source(Protocol):
    candidate: Candidate
    institution: str
    field: str
    basis: str
    unit: str
    currency: str | Missing
    cadence: str
    calendar: str | Missing


_RULES = json.loads(
    files("qopenbb_data.modeling.monitor").joinpath("calendars.json").read_bytes()
)
_ZONE = ZoneInfo(_RULES["zone"])
_HEADINGS = tuple(map(date.fromisoformat, _RULES["h15_headings"]))
_START = date.fromisoformat(_RULES["start"])
_END = date.fromisoformat(_RULES["end"])


def _close(day):
    name = (
        "early_close" if day.isoformat() in _RULES["early_dates"] else "regular_close"
    )
    return datetime.combine(day, time.fromisoformat(_RULES[name]), _ZONE).astimezone(
        UTC
    )


def _calendar(source, window):
    key = source.calendar
    cutoff = window.cutoff.astimezone(UTC)
    end = min(window.end, cutoff.astimezone(_ZONE).date())
    if isinstance(key, Missing):
        return None
    if isinstance(source.candidate, Listing):
        if key not in _RULES["venues"] or key != source.candidate.exchange:
            return None
    elif key != source.candidate.identifier:
        return None
    if key == "DFII10" and source.cadence == "Daily":
        if _HEADINGS[0] <= window.start <= window.end <= _HEADINGS[-1]:
            return {day for day in _HEADINGS if day <= end}
        return None
    if window.start < _START or window.end > _END:
        return None
    days = (_START + timedelta(days=n) for n in range((end - _START).days + 1))
    if (
        key in _RULES["week_ending_friday"]
        and source.cadence == "Weekly, Ending Friday"
    ):
        return {day for day in days if day.isoweekday() == 5}
    if key in _RULES["venues"] and source.cadence == "Daily":
        return {
            day
            for day in days
            if day.isoweekday() <= 5
            and day.isoformat() not in _RULES["holidays"]
            and _close(day) <= cutoff
        }
    return None


@dataclass(frozen=True)
class ExpectedSlot:
    instrument: str
    day: date
    observation: Observation | None
    retrospective: bool = False


@dataclass(frozen=True)
class ExpectedDates:
    sessions: tuple[date, ...]
    previous: date | None
    slots: tuple[ExpectedSlot, ...]
    reason: str | None = None

    def matches(
        self, instrument, horizon, start, end, operands, *, retrospective=False
    ):
        """Require complete evidence, including the status of the selected revisions."""
        if not self.sessions or horizon not in ("window", "previous"):
            return False
        first = self.previous if horizon == "previous" else self.sessions[0]
        if first is None or (start, end) != (first, self.sessions[-1]):
            return False
        index = {slot.day: slot for slot in self.slots if slot.instrument == instrument}
        pair = [index.get(day) for day in (start, end)]
        if any(slot is None or slot.observation is None for slot in pair):
            return False
        return tuple(operands) == tuple(
            slot.observation for slot in pair
        ) and retrospective == any(slot.retrospective for slot in pair)


def _day(value):
    return value.astimezone(_ZONE).date() if isinstance(value, datetime) else value


def _terms(source, row, day):
    if any(
        getattr(source, name) != getattr(row, name)
        for name in (
            "candidate",
            "field",
            "basis",
            "unit",
            "cadence",
            "currency",
            "calendar",
            "institution",
        )
    ):
        return False
    if (
        row.zone != _ZONE.key
        or row.scale != "1"
        or row.provider != source.candidate.provider
    ):
        return False
    if isinstance(row.candidate, Listing):
        return (
            row.provider == "fmp"
            and row.operation == "equity/price/historical"
            and row.session == day
            and row.currency == row.candidate.currency
            and all(
                stamp.astimezone(UTC) >= _close(day)
                for stamp in (row.observed, row.acquired, row.published, row.vintage)
                if isinstance(stamp, datetime)
            )
        )
    return (
        row.provider == "fred"
        and row.operation == "economy/fred_series"
        and isinstance(row.session, Missing)
    )


def _supported(row, receipts):
    for key in row.receipts:
        receipt = receipts.get(key)
        if receipt is None or (
            receipt.provider,
            receipt.operation,
            receipt.acquired,
        ) != (row.provider, row.operation, row.acquired):
            return False
    return True


def _within(row, limit):
    for value in (row.observed, row.published, row.vintage):
        if isinstance(value, datetime):
            if value.astimezone(UTC) > limit:
                return False
        elif isinstance(value, date) and value > _day(limit):
            return False
    return True


def _proven(row, cutoff):
    vintage = row.vintage
    if isinstance(vintage, datetime):
        return True
    if isinstance(vintage, date):
        if vintage < _day(cutoff):
            return True
        return isinstance(row.published, datetime) and _day(row.published) >= vintage
    return isinstance(row.published, datetime)


def _release(row):
    stamp = row.published if isinstance(row.published, datetime) else row.vintage
    return stamp.astimezone(UTC) if isinstance(stamp, datetime) else stamp


def _combine(rows):
    by_revision = {}
    for row in rows:
        prior = by_revision.get(row.revision)
        if prior is not None:
            repeated = row.model_copy(
                update={
                    "key": prior.key,
                    "receipts": prior.receipts,
                    "acquired": prior.acquired,
                }
            )
            if repeated != prior:
                return ()
            refs = tuple(dict.fromkeys(prior.receipts + row.receipts))
            row = prior.model_copy(update={"receipts": refs})
        by_revision[row.revision] = row
    if len(by_revision) > 1:
        stamps = [_release(row) for row in by_revision.values()]
        if None in by_revision or any(isinstance(stamp, Missing) for stamp in stamps):
            return ()
        # A vintage day cannot order two revisions within the same civil day.
        if len(set(stamps)) != len(stamps):
            return ()
        date_only = {stamp for stamp in stamps if type(stamp) is date}
        if any(
            _day(stamp) in date_only for stamp in stamps if isinstance(stamp, datetime)
        ):
            return ()
    return tuple(by_revision.values())


def _slot(source, day, rows, ambiguous, cutoff):
    key = source.candidate.key
    gap = ExpectedSlot(key, day, None)
    if any(row.key in ambiguous or not _terms(source, row, day) for row in rows):
        return gap
    eligible = [row for row in _combine(rows) if _within(row, cutoff)]
    if not eligible:
        return gap
    if len(eligible) == 1:
        chosen = eligible[0]
    else:
        latest = max(_day(_release(row)) for row in eligible)
        same_day = [row for row in eligible if _day(_release(row)) == latest]
        chosen = max(same_day, key=_release)
    return ExpectedSlot(key, day, chosen, not _proven(chosen, cutoff))


def _originals(observations, receipts):
    evidence = {}
    for receipt in receipts:
        if evidence.setdefault(receipt.key, receipt) != receipt:
            evidence[receipt.key] = None
    groups = defaultdict(list)
    identities = defaultdict(set)
    for row in observations:
        if _supported(row, evidence) and _within(row, row.acquired):
            identities[row.key].add(
                (row.candidate.key, row.field, row.observed, row.revision)
            )
            groups[row.candidate.key, row.field, _day(row.observed)].append(row)
    return groups, {key for key, values in identities.items() if len(values) > 1}


def reconstruct_dates(
    window: Window,
    sources: tuple[Source, ...],
    observations: tuple[Observation, ...],
    receipts: tuple[Receipt, ...],
) -> ExpectedDates:
    """Intersect calendars before consulting any values, including prior history."""
    if not sources or len({source.candidate.key for source in sources}) != len(sources):
        return ExpectedDates((), None, (), "invalid_membership")
    calendars = [_calendar(source, window) for source in sources]
    if None in calendars:
        return ExpectedDates((), None, (), "unknown_schedule")
    common = sorted(set.intersection(*calendars))
    sessions = tuple(day for day in common if day >= window.start)
    if not sessions:
        return ExpectedDates((), None, (), "no_session")
    previous = common[-2] if len(common) >= 2 else None
    required = (
        (previous, *sessions) if previous and previous < sessions[0] else sessions
    )
    rows, ambiguous = _originals(observations, receipts)
    slots = tuple(
        _slot(
            source,
            day,
            rows[source.candidate.key, source.field, day],
            ambiguous,
            window.cutoff.astimezone(UTC),
        )
        for source in sources
        for day in required
    )
    return ExpectedDates(sessions, previous, slots)
