"""Reconcile synthetic receipts against the worked monitor examples."""

from dataclasses import replace
from datetime import UTC, date, datetime
from fractions import Fraction

import pytest
from qopenbb_data.modeling.monitor.evidence import Missing, Observation, Ratio
from qopenbb_data.modeling.monitor.registry import CORE
from qopenbb_data.modeling.verification.monitor import project, reconstruct, verify


def pair(symbol, first, last, **terms):
    source = CORE[symbol]
    missing = Missing(reason="Unavailable in synthetic record")

    def record(day, amount):
        observed = date(2026, 3, day)
        return Observation(
            candidate=source.candidate,
            provider=source.candidate.provider,
            institution=source.institution,
            operation="history",
            field=source.field,
            unit=terms.get("unit", source.unit),
            scale=terms.get("scale", "1"),
            currency=source.currency,
            basis=source.basis,
            observed=observed,
            zone="UTC",
            cadence=source.cadence,
            calendar=source.calendar,
            session=observed if source.field == "close" else missing,
            amount=amount,
            key=f"{symbol}:{day}",
            content_sha256="b" * 64,
            receipts=("example",),
            acquired=datetime(2026, 3, 5, tzinfo=UTC),
            published=missing,
            revision=None,
            vintage=missing,
        )

    return record(2, first), record(3, last)


@pytest.mark.parametrize(
    "method,rows,value,text",
    [
        ("rate_bp", pair("DFII10", "2.05", "2.12"), "7", "+7.00"),
        ("rate_bp", pair("T10Y2Y", "0.0205", "0.0212", unit="Decimal"), "7", "+7.00"),
        ("points", pair("NFCI", "-0.30", "-0.15"), "0.15", "+0.15"),
        ("native", pair("DHHNGSP", "-2", "3", scale="0.1"), "0.5", "+0.50"),
        ("return_pct", pair("SPY", "400", "408"), "2", "+2.00"),
        ("return_pct", pair("DCOILWTICO", "75", "73.50"), "-2", "-2.00"),
        ("return_pct", pair("DCOILWTICO", "75", "0"), "-100", "-100.00"),
        ("indexed", pair("XLK", "384", "408"), "106.25", "+106.25"),
        (
            "relative_pp",
            pair("XLK", "400", "408") + pair("SPY", "600", "606"),
            "1",
            "+1.00",
        ),
        ("native", pair("DCOILWTICO", "5", "-37"), "-42", "-42.00"),
        ("native", pair("DCOILWTICO", "2", "2"), "0", "0.00"),
        ("native", pair("SPY", "1", "2.005"), "1.005", "+1.01"),
        ("native", pair("SPY", "2.005", "1"), "-1.005", "-1.01"),
        ("return_pct", pair("SPY", "20000", "20001"), "0.005", "+0.01"),
    ],
)
def test_guide(method, rows, value, text):
    expected = reconstruct(method, rows)
    assert expected.value == Fraction(value) and expected.operands == rows
    label = project(expected, "native")
    assert label.signed_text == text
    proof = verify(expected, value, label, scale="native")
    assert proof.passed and proof.residual == proof.tolerance == 0


def test_cross_products_before_rounding():
    expected = reconstruct("return_pct", pair("XLK", "30000", "40000"))
    label = project(expected, "native")
    assert label.signed_text == "+33.33"
    ratio = Ratio(numerator="1000000", denominator="30000")
    assert verify(expected, ratio, label, scale="native").passed
    for d in (29999, 30001):
        changed = Ratio(numerator="1000000", denominator=str(d))
        proof = verify(expected, changed, label, scale="native")
        assert not proof.passed
        assert proof.residual == Fraction(1000000, d) - Fraction(100, 3)
    wrong = replace(label, signed_text="+33.34")
    assert not verify(expected, ratio, wrong, scale="native").passed


def test_display_scale_is_separate_from_conversion():
    rows = pair("DHHNGSP", "1", "1005001", scale="1000")
    expected = reconstruct("native", rows)
    for scale, text in (("million", "+1005.00"), ("billion", "+1.01")):
        label = project(expected, scale)
        assert label.signed_text == text
        assert label.raw == expected.value == 1005000000 and rows[1].amount == "1005001"
        assert verify(expected, label.raw, label, scale=scale).passed
        assert not verify(expected, label.raw, label, scale="native").passed
        for wrong in (replace(label, scaled=label.raw), replace(label, precision=1)):
            assert not verify(expected, label.raw, wrong, scale=scale).passed


@pytest.mark.parametrize("sign,direction", [("-", "down"), ("+", "up")])
def test_subincrement_move(sign, direction):
    tiny = "1." + "0" * 32 + "1"
    rows = pair("SPY", tiny, "1") if sign == "-" else pair("SPY", "1", tiny)
    expected = reconstruct("return_pct", rows)
    label = project(expected, "native")
    assert label.signed_text == sign + "0.00" and label.direction == direction
    for wrong in (replace(label, signed_text="0.00"), replace(label, direction="flat")):
        assert not verify(expected, expected.value, wrong, scale="native").passed


def test_bp_precision_and_declared_places():
    expected = reconstruct("rate_bp", pair("DFII10", "2", "1.99999997"))
    assert expected.factors == (100, 100)
    label = project(expected, "native")
    assert label.precision == 6 and label.signed_text == "-0.000003"
    assert verify(expected, "-0.000003", label, scale="native").passed
    expected = reconstruct("return_pct", pair("SPY", "3", "2"))
    label = project(expected, "native", precision=4)
    assert label.signed_text == "-33.3333"
    assert verify(expected, expected.value, label, scale="native", precision=4).passed


def test_scoped_withholding():
    a, b = pair("SPY", "1", "3")
    for rows in [
        (a,),
        (b, a),
        (a, b.model_copy(update={"basis": "raw"})),
        (a, b.model_copy(update={"scale": "100"})),
        pair("SPY", "0", "1"),
        pair("SPY", "2", "-3"),
        pair("SPY", "2", "3", scale="0"),
    ]:
        expected = reconstruct("indexed", rows)
        assert expected.value is None and expected.reason and expected.operands == rows
        assert not verify(expected, "0", None, scale="native").passed
    assert reconstruct("return_pct", (a, b)).value == 200


def test_relative_requires_matched_dates_basis_and_currency_choice():
    left, right = pair("XLK", "3", "4"), pair("SPY", "5", "6")
    assert reconstruct("relative_pp", left + right).value == Fraction(40, 3)
    for terms in ({"basis": "raw"}, {"session": date(2026, 3, 4)}):
        altered = tuple(row.model_copy(update=terms) for row in right)
        assert reconstruct("relative_pp", left + altered).reason
    eur = right[0].candidate.model_copy(update={"currency": "EUR"})
    other = tuple(
        row.model_copy(update={"currency": "EUR", "candidate": eur}) for row in right
    )
    assert reconstruct("relative_pp", left + other).reason
    assert reconstruct(
        "relative_pp", left + other, local_returns=True
    ).value == Fraction(40, 3)


def test_unrepresentable_ratio_is_scoped():
    expected = reconstruct("indexed", pair("SPY", "2", "2"))
    label = project(expected, "native")
    assert expected.value == 100
    huge = Ratio(numerator="1", denominator="9" * 5000)
    assert not verify(expected, huge, label, scale="native").passed
    assert not verify(expected, None, label, scale="native").passed
    assert verify(expected, "100", label, scale="native").passed
