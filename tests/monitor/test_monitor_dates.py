"""Calendar and receipt counterexamples for the independent monitor check."""

from datetime import date, datetime, timedelta

import pytest
from qopenbb_data.modeling.monitor.contracts import Window
from qopenbb_data.modeling.monitor.evidence import Missing, Observation, Receipt
from qopenbb_data.modeling.monitor.registry import CORE
from qopenbb_data.modeling.verification.monitor_dates import reconstruct_dates

SPY = CORE["SPY"]
NFCI = CORE["NFCI"]
KEY = SPY.candidate.key
START = date(2026, 11, 25)
END = date(2026, 11, 27)
CLOSE = datetime.fromisoformat("2026-11-27T18:00Z")
WINDOW = Window(start=START, end=END, cutoff=CLOSE, zone="UTC")
UNKNOWN = Missing(reason="Undocumented")
RECEIPT = Receipt(
    key="history",
    operation="equity/price/historical",
    provider="fmp",
    acquired=CLOSE + timedelta(days=2),
    content_sha256="b" * 64,
)


def price(day, **updates):
    return Observation(
        **RECEIPT.model_dump(exclude={"key", "content_sha256"}),
        key=str(day),
        content_sha256="a" * 64,
        candidate=SPY.candidate,
        receipts=(RECEIPT.key,),
        amount="100",
        scale="1",
        unit="currency/share",
        currency="USD",
        basis="splits_only",
        institution="Financial Modeling Prep",
        field="close",
        cadence="Daily",
        calendar="NYSE_ARCA",
        zone="America/New_York",
        observed=day,
        session=day,
        published=CLOSE,
        vintage=UNKNOWN,
        revision="initial",
    ).model_copy(update=updates)


def check(*rows, receipts=(RECEIPT,)):
    return reconstruct_dates(WINDOW, (SPY,), rows, receipts)


def test_holiday_and_early_close_without_prices():
    before = WINDOW.model_copy(update={"cutoff": CLOSE - timedelta(microseconds=1)})
    assert reconstruct_dates(before, (SPY,), (), ()).sessions == (START,)
    expected = check()
    assert expected.sessions == (START, END)
    assert expected.previous == START
    assert not expected.matches(KEY, "window", START, END, (price(START), price(END)))


def test_common_fridays_and_previous_outside_window():
    period = WINDOW.model_copy(
        update={"start": date(2026, 6, 26), "end": date(2026, 7, 5)}
    )
    weekly = reconstruct_dates(period, (NFCI,), (), ())
    assert weekly.sessions == (period.start, date(2026, 7, 3))
    common = reconstruct_dates(period, (SPY, NFCI), (), ())
    assert common.sessions == (period.start,)
    assert common.previous == date(2026, 6, 12)
    assert (
        reconstruct_dates(period, (CORE["DFII10"],), (), ()).reason
        == "unknown_schedule"
    )


def test_shifted_date_and_duplicate_conflicts_fail():
    a, b = price(START), price(END)
    expected = check(a, b)
    assert expected.matches(KEY, "window", START, END, (a, b))
    assert not expected.matches(KEY, "window", START, START, (a, a))
    assert not expected.matches(KEY, "previous", START, END, (b, a))
    duplicate = price(END, key="other", amount="101")
    assert not check(a, b, duplicate).matches(KEY, "window", START, END, (a, b))
    assert not check(a, price(END, key=a.key)).matches(
        KEY, "window", START, END, (a, price(END, key=a.key))
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"basis": "total_return"},
        {"unit": "percent"},
        {"scale": "100"},
        {"currency": "EUR"},
        {"cadence": "Weekly"},
        {"session": START},
        {"candidate": SPY.candidate.model_copy(update={"exchange": "NASDAQ"})},
        {"published": CLOSE - timedelta(seconds=1)},
        {"observed": CLOSE - timedelta(seconds=1)},
        {"published": CLOSE + timedelta(seconds=1)},
        {"vintage": CLOSE + timedelta(seconds=1)},
        {"acquired": CLOSE},
        {"receipts": ("unknown",)},
    ],
)
def test_unqualified_evidence_cannot_match(changes):
    a, b = price(START), price(END, **changes)
    assert not check(a, b).matches(KEY, "previous", START, END, (a, b))


def test_revision_cutoff_and_retrospective_label():
    a = price(START, published=CLOSE - timedelta(days=1))
    b = price(END, published=UNKNOWN, vintage=END)
    late = price(
        START, key="rev", revision="revised", published=CLOSE + timedelta(hours=1)
    )
    expected = check(a, b, late)
    assert not expected.matches(KEY, "window", START, END, (a, b))
    assert expected.matches(KEY, "window", START, END, (a, b), retrospective=True)
    assert not expected.matches(
        KEY, "window", START, END, (late, b), retrospective=True
    )
    revised = late.model_copy(update={"published": CLOSE})
    expected = check(a, b, revised)
    assert expected.matches(KEY, "window", START, END, (revised, b), retrospective=True)
    assert not expected.matches(KEY, "window", START, END, (a, b), retrospective=True)


def test_identical_repeats_retain_both_receipts():
    a, b = price(START), price(END)
    other = RECEIPT.model_copy(update={"key": "other"})
    repeat = price(END, key="repeat", receipts=(other.key,))
    expected = check(a, b, repeat, receipts=(RECEIPT, other))
    merged = b.model_copy(update={"receipts": ("history", "other")})
    assert expected.matches(KEY, "previous", START, END, (a, merged))
    assert not expected.matches(KEY, "previous", START, END, (a, b))


def test_weekly_vintage_day_is_not_a_midnight_release():
    period = WINDOW.model_copy(update={"start": date(2026, 11, 20)})
    receipt = RECEIPT.model_copy(
        update={"operation": "economy/fred_series", "provider": "fred"}
    )
    terms = {
        name: getattr(NFCI, name)
        for name in (
            "field",
            "basis",
            "unit",
            "cadence",
            "currency",
            "calendar",
            "institution",
        )
    }
    rows = tuple(
        price(
            day,
            candidate=NFCI.candidate,
            session=UNKNOWN,
            provider="fred",
            operation=receipt.operation,
            published=UNKNOWN,
            vintage=day,
            **terms,
        )
        for day in (period.start, period.end)
    )
    expected = reconstruct_dates(period, (NFCI,), rows, (receipt,))
    assert [slot.retrospective for slot in expected.slots] == [False, True]
    assert expected.matches(
        NFCI.candidate.key, "window", period.start, END, rows, retrospective=True
    )


def test_ambiguous_receipt_cannot_support_a_close():
    a, b = price(START), price(END)
    conflict = RECEIPT.model_copy(update={"content_sha256": "c" * 64})
    expected = check(a, b, receipts=(RECEIPT, conflict))
    assert not expected.matches(KEY, "window", START, END, (a, b))


def test_other_fields_neither_replace_nor_conflict_with_closes():
    a, b = price(START), price(END)
    other = price(END, key="high", field="high", amount="150")
    assert check(a, b, other).matches(KEY, "window", START, END, (a, b))
    assert not check(a, other).matches(KEY, "window", START, END, (a, other))
