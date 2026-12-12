"""Mutation checks against the original synthetic receipts and optional feeds."""

from dataclasses import replace
from datetime import date
from fractions import Fraction

import pytest
from qopenbb_data.modeling.monitor.cohorts import Membership, breadth, sector_map
from qopenbb_data.modeling.monitor.curves import (
    Tenor,
    curve,
    release_calendar,
    slope,
    spread,
)
from qopenbb_data.modeling.monitor.schedule import Dates
from qopenbb_data.modeling.verification.monitor_curves import (
    reconstruct_slope,
    reconstruct_spread,
    reconstruct_surprise,
)
from qopenbb_data.modeling.verification.monitor_groups import reconstruct_group
from test_cohorts import group, sectors
from test_curves import DAY, FAR, NEAR, event, forecast, leg, row
from test_monitor_dates import END, RECEIPT, SPY, START, WINDOW, price


def source(name):
    candidate = SPY.candidate.model_copy(
        update={
            "key": name,
            "identifier": name,
            "ticker": name,
            "instrument_type": "stock",
        }
    )
    return SPY.model_copy(update={"candidate": candidate})


SOURCES = tuple(map(source, "ABCD"))
FIRST = date(2026, 11, 24)
PERIOD = WINDOW.model_copy(update={"start": FIRST})
DATES = Dates((FIRST, START, END), START)
GROUP = group(tuple("BACDA"))
ROWS = tuple(
    price(
        day, candidate=item.candidate, key=f"{item.candidate.key}-{day}", amount=value
    )
    for item, close in zip(SOURCES, ("100.001", "100.0011", "100", "99"), strict=True)
    for day, value in ((FIRST, "100"), (START, "102"), (END, close))
)


def check(
    selection=GROUP, rows=ROWS, stale=frozenset(), proof=None, receipts=(RECEIPT,)
):
    return reconstruct_group(selection, PERIOD, SOURCES, rows, receipts, stale, proof)


def test_unrounded_rank_and_membership_mutations():
    expected = check()
    result = breadth(GROUP, ROWS, DATES, frozenset())
    assert expected.matches(result)
    assert expected.included == tuple("BACD")
    assert expected.counts == (2, 1, 1, 0)
    assert expected.denominator == 4 and expected.advancing_fraction == Fraction(1, 2)
    assert not expected.matches(breadth(group(tuple("ABC")), ROWS, DATES, frozenset()))
    assert not expected.matches(replace(result, advancing=3))
    assert not expected.matches(replace(result, ranks=result.ranks[::-1]))
    rounded = replace(result.ranks[0], value=Fraction(0))
    assert not expected.matches(replace(result, ranks=(rounded, *result.ranks[1:])))


def test_previous_session_stale_missing_receipt_and_dated_membership():
    previous = group(tuple("ABCD"), horizon="previous")
    proof = Membership(
        universe="sample", as_of=END, members=tuple("ABCD"), receipt="dated"
    )
    stale = frozenset({"A"})
    expected = check(previous, ROWS[:-1], stale, proof)
    result = breadth(previous, ROWS[:-1], DATES, stale, proof)
    assert expected.matches(result)
    assert expected.counts == (0, 0, 2, 2)
    assert not check(previous, ROWS[:-1], stale).matches(result)
    empty = check(receipts=())
    assert empty.denominator == 0 and empty.advancing_fraction is None
    assert not empty.matches(breadth(GROUP, ROWS, DATES, frozenset()))


def test_area_and_omissions_from_original_members():
    weights = sectors("1", "2", "4", "8")
    stale = frozenset({"C"})
    expected = check(stale=stale).sectors(weights)
    actual = sector_map(breadth(GROUP, ROWS, DATES, stale), weights)
    assert expected.matches(actual)
    assert expected.omitted_weight == 12
    assert not expected.matches(replace(actual, omitted_weight=8))
    changed = replace(actual.tiles[0], area=Fraction(1, 3))
    assert not expected.matches(replace(actual, tiles=(changed, actual.tiles[1])))
    for invalid in (
        sectors("0", "0", "1", "1"),
        sectors("1", "2"),
        sectors("1", "-1", "1", "0"),
        sectors("1", "1", "1", "1", day=date.max),
    ):
        assert check(stale=stale).sectors(invalid) is None


def test_leg_direction_identity_and_quote():
    expected = reconstruct_spread(NEAR, FAR)
    result = spread(NEAR, FAR)
    assert expected.matches(result)
    assert expected.value == Fraction(-2, 5)
    assert not expected.matches(replace(result, left=FAR, right=NEAR))
    assert not expected.matches(replace(result, value=-result.value))
    assert not expected.matches(replace(result, unit="bp"))
    assert reconstruct_spread(FAR, NEAR) is None
    assert reconstruct_spread(NEAR, leg(2, "73.60", multiplier="1")) is None


@pytest.mark.parametrize(
    "unit,a,b", [("Percent", "3.94", "4.42"), ("Decimal", "0.0394", "0.0442")]
)
def test_nominal_grid_and_slope(unit, a, b):
    grid = (
        Tenor(months=120, observation=row("long", b, unit=unit)),
        Tenor(months=24, observation=row("short", a, unit=unit)),
    )
    result = slope(*curve(DAY, "nominal", grid))
    expected = reconstruct_slope(DAY, "nominal", grid, 24, 120)
    assert expected.matches(result) and expected.value == 48
    assert not expected.matches(replace(result, value=Fraction(-48)))
    assert reconstruct_slope(DAY, "nominal", grid + grid[:1], 24, 120) is None
    assert reconstruct_slope(DAY, "nominal", grid, 60, 120) is None
    assert reconstruct_slope(DAY, "real", grid, 24, 120) is None


def test_consensus_publication_mutation_and_ambiguity():
    estimates = (
        forecast(9, "1"),
        forecast(10),
        forecast(11, basis="other"),
        forecast(12),
    )
    release = event(consensus=estimates)
    result = release_calendar((release,))[0].surprise
    expected = reconstruct_surprise(release.actual, estimates)
    assert expected.matches(result) and expected.value == Fraction(1, 5)
    assert not reconstruct_surprise(
        release.actual, (forecast(9, "1"), forecast(13))
    ).matches(result)
    assert reconstruct_surprise(release.actual, (forecast(12), forecast(13))) is None
    assert (
        reconstruct_surprise(release.actual, (forecast(10), forecast(10, "4"))) is None
    )


def test_exact_ties_ignore_selection_order_and_zero_eligible_withholds_fraction():
    tied = tuple(
        r.model_copy(update={"amount": "100"}) if r.observed == END else r for r in ROWS
    )
    expected = check(rows=tied)
    assert expected.included == tuple("ABCD")
    assert expected.matches(breadth(GROUP, tied, DATES, frozenset()))
    empty = check(rows=())
    assert empty.matches(breadth(GROUP, (), DATES, frozenset()))
    assert empty.counts == (0, 0, 0, 4)
    assert empty.advancing_fraction is None
