"""Resolve dates independently of price availability."""

from datetime import UTC, date, datetime, timedelta

import pytest
from qopenbb_data.modeling.monitor.contracts import Window
from qopenbb_data.modeling.monitor.registry import CORE, calendar_for
from qopenbb_data.modeling.monitor.schedule import expected, freshness, resolve

from tests.monitor import test_prices

SPY = CORE["SPY"]
NFCI = CORE["NFCI"]


def window(start, end, cutoff="2026-12-31T23:00Z"):
    return Window(
        start=date.fromisoformat(start),
        end=date.fromisoformat(end),
        cutoff=datetime.fromisoformat(cutoff),
        zone="UTC",
    )


def test_native_weekly_holiday_and_common_sessions():
    period = window("2026-06-26", "2026-07-05")
    friday = date(2026, 6, 26)
    weekly = expected(period, NFCI)
    assert weekly.sessions == (friday, date(2026, 7, 3))
    assert weekly.previous == friday
    daily = expected(period, SPY)
    assert daily.start == friday and daily.end == date(2026, 7, 2)
    assert daily.previous == date(2026, 7, 1)
    common = expected(period, SPY, NFCI)
    assert common.sessions == (friday,)
    assert common.previous == date(2026, 6, 12)


@pytest.mark.parametrize(
    "day,close,prior",
    [
        ("2026-11-27", "18:00", "2026-11-25"),
        ("2026-03-09", "20:00", "2026-03-06"),
        ("2026-03-02", "21:00", "2026-02-27"),
    ],
)
def test_inclusive_venue_close(day, close, prior):
    period = window(prior, day, f"{day}T{close}Z")
    before = period.model_copy(update={"cutoff": period.cutoff - timedelta(seconds=1)})
    assert expected(before, SPY).end == date.fromisoformat(prior)
    assert expected(period, SPY).end == date.fromisoformat(day)


def test_unknown_coverage_and_no_common_session():
    period = window("2026-07-03", "2026-07-05")
    assert expected(period, SPY, NFCI).reason == "no_session"
    assert expected(period, CORE["T10YIE"]).reason == "unknown_schedule"
    assert expected(window("2025-12-31", "2026-01-02"), SPY).reason == "unknown_schedule"
    single = expected(window("2026-01-01", "2026-01-02"), SPY)
    assert single.previous is None and single.end == date(2026, 1, 2)


def test_missing_endpoint_never_changes_schedule(monkeypatch):
    data, _ = test_prices.run(monkeypatch)
    prior, first, last = data.observations
    period = window("2026-02-27", "2026-03-03")
    result = resolve(period, (SPY,), (prior, last), (data.receipt,))
    assert result.dates.previous == first.session
    assert result.gaps == ((SPY.candidate.key, first.session),)
    assert result.qualified.retrospective == (prior, last)
    assert not result.qualified.point_in_time
    result = resolve(period, (SPY, CORE["XLK"]), (prior, first), (data.receipt,))
    assert result.dates.end == last.session
    assert result.gaps == (
        (SPY.candidate.key, last.session),
        *((CORE["XLK"].candidate.key, day) for day in result.dates.sessions),
    )


def test_late_publication_and_quotes_leave_gaps(monkeypatch):
    data, _ = test_prices.run(monkeypatch)
    _, first, last = data.observations
    period = window("2026-03-02", "2026-03-03", "2026-03-03T22:00Z")
    late = last.model_copy(update={"published": data.receipt.acquired})
    quote = first.model_copy(update={"field": "quote"})
    result = resolve(period, (SPY,), (quote, late), (data.receipt,))
    assert result.gaps == tuple((SPY.candidate.key, d) for d in result.dates.sessions)
    assert result.qualified.excluded[0].reason == "published_after_cutoff"


def test_next_publication_delay_and_unknown_timing():
    latest = date(2026, 3, 6)
    release = datetime(2026, 3, 18, 12, 30, tzinfo=UTC)
    releases = {date(2026, 3, 13): release}
    calendar = calendar_for(NFCI.calendar, latest, latest)
    known = calendar.model_copy(update={"delay_seconds": 900})
    deadline = release + timedelta(minutes=15)
    after = deadline + timedelta(microseconds=1)
    assert freshness(calendar, latest, after, releases).status == "unknown"
    assert freshness(known, latest, after, {}).status == "unknown"
    assert freshness(known, latest, deadline, releases).status == "fresh"
    result = freshness(known, latest, after, releases)
    assert result.status == "stale" and result.age_days == 12
    assert freshness(known, date(2026, 3, 13), after, releases).status == "unknown"


def test_unknown_calendar_keeps_observation_age():
    latest = date(2026, 3, 6)
    cutoff = datetime(2026, 3, 10, tzinfo=UTC)
    result = freshness(CORE["T10YIE"].calendar, latest, cutoff, {})
    assert result.age_days == 4 and result.status == "unknown"


def test_release_before_close_cannot_establish_a_close(monkeypatch):
    data, _ = test_prices.run(monkeypatch)
    _, first, last = data.observations
    premature = last.model_copy(
        update={"published": datetime(2026, 3, 3, 20, 59, tzinfo=UTC)}
    )
    result = resolve(
        test_prices.WINDOW, (SPY,), (first, premature), (data.receipt,)
    )
    assert result.gaps == ((SPY.candidate.key, last.session),)
    assert result.slots[0].retrospective == (first,)


@pytest.mark.parametrize("hour", [19, 21])
def test_close_requires_observation_at_or_after_venue_close(monkeypatch, hour):
    data, _ = test_prices.run(monkeypatch)
    _, first, last = data.observations
    stamp = datetime(2026, 3, 3, hour, tzinfo=UTC)
    timed = last.model_copy(update={"observed": stamp})
    result = resolve(test_prices.WINDOW, (SPY,), (first, timed), (data.receipt,))
    assert result.slots[0].retrospective == (first,)
    assert result.slots[1].retrospective == ((timed,) if hour == 21 else ())
