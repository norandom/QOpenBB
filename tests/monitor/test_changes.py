"""Synthetic source observations for method revision 1, sections 2 and 3."""

from datetime import UTC, date, datetime
from fractions import Fraction

import pytest
from qopenbb_data.modeling.monitor.changes import change, compare, indexed_path
from qopenbb_data.modeling.monitor.evidence import Missing, Observation
from qopenbb_data.modeling.monitor.registry import CORE
from qopenbb_data.modeling.monitor.schedule import Dates

START, MID, END = (date(2026, 3, n) for n in (2, 3, 4))
DATES = Dates((START, MID, END), MID)
UNKNOWN = Missing(reason="Unspecified in synthetic example")


def row(symbol, day, value, **overrides):
    source = CORE[symbol]
    return Observation(
        candidate=source.candidate,
        provider=source.candidate.provider,
        institution=source.institution,
        operation="history",
        field=source.field,
        unit=source.unit,
        scale="1",
        currency=source.currency,
        basis=source.basis,
        observed=day,
        zone="UTC",
        cadence=source.cadence,
        calendar=source.calendar,
        session=day if source.field == "close" else UNKNOWN,
        amount=value,
        key=f"{symbol}:{day}",
        content_sha256="a" * 64,
        receipts=("sample",),
        acquired=datetime(2026, 3, 5, tzinfo=UTC),
        published=UNKNOWN,
        revision=None,
        vintage=UNKNOWN,
    ).model_copy(update=overrides)


def pair(symbol, a, b, **kwargs):
    return row(symbol, START, a, **kwargs), row(symbol, END, b, **kwargs)


@pytest.mark.parametrize(
    "method,symbol,a,b,kwargs,result",
    [
        ("rate_bp", "DFII10", "-0.05", "0.02", {}, 7),
        ("rate_bp", "T10Y2Y", "0.0205", "0.0212", {"unit": "Decimal"}, 7),
        ("points", "NFCI", "-0.30", "-0.15", {}, Fraction(3, 20)),
        ("native", "DCOILWTICO", "5", "-37", {}, -42),
        ("native", "DHHNGSP", "-2", "3", {"scale": "0.1"}, Fraction(1, 2)),
        ("return_pct", "DHHNGSP", "75", "0", {}, -100),
        ("return_pct", "DTWEXBGS", "3", "4", {}, Fraction(100, 3)),
        (
            "return_pct",
            "SPY",
            "3",
            "3.0000000000000000000000000000001",
            {},
            Fraction(1, 3 * 10**29),
        ),
    ],
)
def test_exact(method, symbol, a, b, kwargs, result):
    inputs = pair(symbol, a, b, **kwargs)
    actual = change(method, inputs, DATES)
    assert actual.value == result and actual.reason is None
    assert actual.operands == inputs and actual.method == method


@pytest.mark.parametrize("a,b", [("-2", "1"), ("1", "-2"), ("0", "1")])
def test_ineligible_ratios_keep_native(a, b):
    inputs = pair("DCOILWTICO", a, b)
    for method in ("return_pct", "indexed"):
        actual = change(method, inputs, DATES)
        assert actual.value is None and actual.reason
        assert actual.operands == inputs
    assert change("native", inputs, DATES).value == int(b) - int(a)


def test_matching_dates_previous_and_gaps():
    a, b = pair("SPY", "384", "408")
    mid = row("SPY", MID, "400")
    assert change("return_pct", (a, mid, b), DATES, "previous").value == 2
    assert change("return_pct", (a, b), DATES, "previous").reason
    assert (
        change("return_pct", (a, b), Dates((), None, "unknown_schedule")).reason
        == "unknown_schedule"
    )
    path = indexed_path((b, a), DATES)
    assert [point.value for point in path] == [100, None, Fraction(425, 4)]
    assert path[1].reason and path[1].operands == (a,)
    assert change("return_pct", (a, mid), DATES).operands == (a,)
    assert change("return_pct", (a, b, b), DATES).value is None


@pytest.mark.parametrize(
    "updates",
    [
        {"unit": "Index"},
        {"field": "settlement"},
        {"basis": "unadjusted"},
        {"session": MID},
        {"scale": "100"},
        {"currency": "EUR"},
        {"candidate": CORE["XLK"].candidate},
    ],
)
def test_incompatible_pair(updates):
    a, b = pair("SPY", "400", "408")
    assert change("return_pct", (a, b.model_copy(update=updates)), DATES).reason


def test_comparison_requires_both_endpoints_and_basis():
    left = pair("XLK", "400", "408")
    right = pair("SPY", "600", "606")
    result = compare(left, right, DATES)
    assert result.relative.value == 1 and result.relative.method == "relative_pp"
    assert result.relative.operands == left + right
    assert [p.value for p in result.listing] == [100, None, 102]
    assert [p.value for p in result.benchmark] == [100, None, 101]
    for wrong in [
        (right[0], row("SPY", MID, "606")),
        pair("SPY", "600", "606", basis="raw"),
    ]:
        blocked = compare(left, wrong, DATES)
        assert blocked.relative.value is None and blocked.relative.reason
        assert blocked.relative.operands[:2] == left


def test_local_currency_requires_explicit_choice():
    left = pair("XLK", "400", "408")
    eur = CORE["SPY"].candidate.model_copy(update={"currency": "EUR"})
    right = pair("SPY", "600", "606", currency="EUR", candidate=eur)
    assert compare(left, right, DATES).relative.reason
    assert all(p.value is None for p in compare(left, right, DATES).benchmark)
    result = compare(left, right, DATES, "local_returns")
    assert result.relative.value == 1 and result.currency_mode == "local_returns"


@pytest.mark.parametrize("zone", ["unknown", "/invalid"])
def test_unresolved_instant_preserves_evidence_and_unrelated_points(zone):
    a, b = pair("SPY", "400", "408")
    instant = datetime(2026, 3, 3, 21, tzinfo=UTC)
    mid = row("SPY", MID, "404", observed=instant, zone=zone)
    mid = Observation.model_validate(mid.model_dump())
    rows = (a, mid, b)
    path = indexed_path(rows, DATES)
    assert [point.value for point in path] == [100, None, 102]
    assert path[1].reason == "unresolved_source_date"
    assert path[1].operands == (a, mid)
    assert change("return_pct", rows, DATES).value == 2
    previous = change("return_pct", rows, DATES, "previous")
    assert previous.value is None and previous.reason == "unresolved_source_date"
    assert previous.operands == (mid, b)
