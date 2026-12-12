"""Synthetic listing closes and membership for market monitor method 1, section 4."""

from datetime import UTC, date, datetime
from fractions import Fraction

from qopenbb_data.modeling.monitor.cohorts import (
    Group,
    Membership,
    Sectors,
    Weight,
    breadth,
    sector_map,
)
from qopenbb_data.modeling.monitor.evidence import Missing, Observation
from qopenbb_data.modeling.monitor.registry import CORE
from qopenbb_data.modeling.monitor.schedule import Dates

START, MID, END = (date(2026, 3, n) for n in (2, 3, 4))
DATES = Dates((START, MID, END), MID)
UNKNOWN = Missing(reason="Unverified")
NAMES = ("NVDA", "MSFT", "ADBE", "ORCL", "AAPL", "META")


def group(names=NAMES, **kwargs):
    return Group(
        universe="sample",
        members=names,
        instrument_type="stock",
        basis="splits_only",
        currency="USD",
        currency_mode=kwargs.get("mode", "same_currency"),
        horizon=kwargs.get("horizon", "window"),
    )


def closes(key, end, currency="USD", kind="stock", basis="splits_only"):
    candidate = CORE["SPY"].candidate.model_copy(
        update={
            "key": key,
            "identifier": key,
            "ticker": key,
            "instrument_type": kind,
            "currency": currency,
            "issuer": key,
        }
    )
    return tuple(
        Observation(
            candidate=candidate,
            provider=candidate.provider,
            institution="Example",
            operation="history",
            field="close",
            unit="currency/share",
            scale="1",
            currency=currency,
            basis=basis,
            observed=day,
            zone="UTC",
            cadence="daily",
            calendar="sample",
            session=day,
            amount=value,
            key=f"{key}:{day}",
            content_sha256="a" * 64,
            receipts=("sample",),
            acquired=datetime(2026, 3, 5, tzinfo=UTC),
            published=UNKNOWN,
            revision=None,
            vintage=UNKNOWN,
        )
        for day, value in ((START, "100"), (MID, "101"), (END, end))
    )


def test_method_example_exact_ties_signs_and_missing_close():
    ends = ("100.001", "100.001", "100.00099999999999999999", "100", "99", "0")
    rows = tuple(r for key, end in zip(NAMES, ends) for r in closes(key, end))
    result = breadth(group(NAMES + ("NVDA",)), rows, DATES, frozenset())
    assert result.cohort.members == NAMES
    assert result.cohort.included == ("MSFT", "NVDA", "ADBE", "ORCL", "AAPL", "META")
    assert [rank.value for rank in result.ranks] == [
        Fraction(end) - 100 for end in ends
    ]
    assert (result.advancing, result.unchanged, result.declining) == (3, 1, 2)
    assert (result.denominator, result.advancing_fraction) == (6, Fraction(1, 2))
    assert result.label == "watchlist" and isinstance(result.cohort.membership, Missing)
    reduced = breadth(group(), rows[:-1], DATES, frozenset())
    assert (
        reduced.excluded == 1
        and reduced.cohort.exclusions[0].reason == "missing_endpoint"
    )
    assert reduced.denominator == 5 and reduced.advancing_fraction == Fraction(3, 5)


def test_current_eligibility_and_explicit_currency_mode():
    rows = (
        closes("A", "105")
        + closes("B", "104", "EUR")
        + closes("C", "99", kind="fund")
        + closes("D", "103", basis="total_return")
    )
    names = tuple("ABCD")
    stale = frozenset({"A"})
    result = breadth(group(names), rows, DATES, stale)
    assert result.denominator == 0 and result.advancing_fraction is None
    assert [e.reason for e in result.cohort.exclusions] == [
        "stale",
        "currency_mismatch",
        "instrument_type_mismatch",
        "unsupported_close",
    ]
    local = breadth(group(names, mode="local_returns"), rows, DATES, stale)
    assert local.cohort.included == ("B",) and local.ranks[0].value == 4


def test_reselection_requires_matching_membership_and_previous_session():
    rows = closes("A", "100") + closes("B", "102")
    proof = Membership(
        universe="sample", as_of=END, members=("B", "A"), receipt="dated"
    )
    selected = group(("A", "B"), horizon="previous")
    result = breadth(selected, rows, DATES, frozenset(), proof)
    assert result.label == "index" and result.cohort.membership == "dated"
    assert result.cohort.start == MID and result.cohort.end == END
    assert [r.value for r in result.ranks] == [Fraction(100, 101), Fraction(-100, 101)]
    assert breadth(group(("A",)), rows, DATES, frozenset(), proof).label == "watchlist"
    for update in ({"as_of": MID}, {"universe": "other"}):
        old = proof.model_copy(update=update)
        assert breadth(selected, rows, DATES, frozenset(), old).label == "watchlist"
    assert isinstance(
        breadth(selected, rows, Dates((END,), None), frozenset()), Missing
    )


def sectors(*weights, day=MID):
    return Sectors(
        classification_date=day,
        measure="market cap USD",
        receipt="weights",
        weights=tuple(
            Weight(instrument=k, sector=UNKNOWN if k == "D" else "Tech", amount=w)
            for k, w in zip("ABCD", weights)
        ),
    )


def test_conditional_sector_area_includes_omissions_and_signed_horizon():
    rows = closes("A", "98") + closes("B", "99") + closes("D", "105")
    result = breadth(group(tuple("ABCD")), rows, DATES, frozenset())
    areas = sector_map(result, sectors("0.1", "0.2", "0.4", "0.3"))
    assert areas.omitted_weight == Fraction(7, 10)
    assert areas.horizon == "window" and areas.measure == "market cap USD"
    assert areas.classification_date == MID
    assert [(a.instrument, a.sector, a.area, a.return_pct) for a in areas.tiles] == [
        ("B", "Tech", Fraction(2, 3), -1),
        ("A", "Tech", Fraction(1, 3), -2),
    ]
    assert sector_map(result, sectors("0", "1", "1", "0")).tiles[1].area == 0
    for invalid in (
        sectors("0", "0", "1", "1"),
        sectors("1", "-1", "1", "1"),
        sectors("1", "2"),
        sectors("1", "2", "3", "4", day=date.max),
    ):
        assert isinstance(sector_map(result, invalid), Missing)
