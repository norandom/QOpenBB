"""Each supplied line of a fiscal year is checked against its report anchor within the rounding band.

A residual is judged in the rounding unit u the anchor table states: at most u passes
(code 0), at most half a unit per rounded figure of the identity is within rounding
(code 1), anything larger fails (code 2), and any other code is a failed check. A line
against its anchor is an identity of two figures, so half a unit per figure equals u and a
line either passes or fails.

The checks return data only: one record per supplied figure, the anchors the minimum
anchor set of design section 3 lacks, the faults that also keep a year from being
"validated", and the anchors no supplied line uses, which are reported and fail nothing.
The status of the year, the outputs and the operating cash flow comparison are not built
here. "Validated" (the year ties to its report anchors) is never "verified" (an
independent recalculation agrees).

Tables come from the shared builder under `.kiro/specs/equity-analysis-storybook/input-mapping.md`.
"""

import ast
from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pytest
import qopenbb_data.modeling.models.issuer.report_checks as checks_module
from fixtures import issuer_example_data as data
from fixtures import issuer_example_tables as tables
from qopenbb_data.modeling.contracts.inputs import AssumptionSet
from qopenbb_data.modeling.contracts.v2 import InputSnapshotV2, ObservationV2
from qopenbb_data.modeling.models.issuer.annual_fcf_lines import read_year
from qopenbb_data.modeling.models.issuer.report_checks import (
    FAIL,
    PASS,
    WITHIN_ROUNDING,
    check_lines,
    is_tied,
    lines_tie,
    tie_code,
)

IDENTITY = tables.EXAMPLE_IDENTITY
Y1, Y2, Y3 = data.ACTUAL_YEARS
NAMED_ITEMS = ("reported_operating_cash_flow", "finance_cost_added_back", "current_tax_expense", "income_taxes_paid")


def name_of(row):
    return row.metric_id.partition("@")[0]


def changed(row, context=None, **fields):
    """The row with fields or parts of its financial context changed, rebuilt through the contract."""
    document = row.model_dump() | fields
    document["context"] |= context or {}
    return ObservationV2.model_validate(document)


def rescaled(row, scale):
    """The same amount stated at another power-of-ten scale: 50 million is 50000 thousand."""
    return changed(row, context={"scale": scale}, value=row.value.scaleb(row.context.scale - scale))


def renamed(row, name):
    return changed(row, metric_id=row.metric_id.replace(name_of(row), name, 1),
                   record_id=row.record_id.replace(name_of(row), name, 1))


def lines_of(year, **restated):
    restated = {name: D(str(value)) for name, value in restated.items()}
    return list(tables.house_line_rows(IDENTITY, year, restated=restated))


def anchors_of(year, *, without=(), **printed):
    """The year's anchor rows, without the named figures and with `printed` values in place of the example's."""
    rows = [row for row in tables.anchor_rows(IDENTITY, year) if name_of(row) not in without]
    return [changed(row, value=D(str(printed[name_of(row)]))) if name_of(row) in printed else row for row in rows]


def snapshot_of(year, *, lines=None, anchors=None, reverse=False):
    """The year's builder snapshot with a table replaced, rebuilt through the contract."""
    document = tables.actual_year_snapshot(IDENTITY, year).model_dump()
    for item in document["tables"]:
        rows = {"house_lines": lines, "anchors": anchors}.get(item["table_id"])
        if rows is not None:
            item["rows"] = [row.model_dump() for row in sorted(rows, key=lambda row: row.record_id)]
        if reverse:
            item["rows"] = item["rows"][::-1]
    return InputSnapshotV2.model_validate(document)


def assumptions_of(year, *, stating=()):
    document = tables.actual_year_assumptions(year).model_dump()
    document["assumptions"] = [*document["assumptions"], *(
        {"assumption_id": f"stated_absent.{name}", "value_type": "boolean", "value": True, "origin": "user_supplied",
         "rationale": "The report has no such line", "author": data.AUTHOR}
        for name in stating
    )]
    return AssumptionSet.model_validate(document)


def checks_of(year, *, lines=None, anchors=None, stating=(), reverse=False, assumptions=None):
    snapshot = snapshot_of(year, lines=lines, anchors=anchors, reverse=reverse)
    assumptions = assumptions or assumptions_of(year, stating=stating)
    return check_lines(read_year(snapshot, assumptions), snapshot, assumptions)


def check_of(result, line, balance_date=None):
    (found,) = [item for item in result.lines if (item.line, item.balance_date) == (line, balance_date)]
    return found


# The band


@pytest.mark.parametrize(("unit", "scale_name"), [(D(1), "units"), (D(1000), "thousand"), (D(1000000), "million")])
@pytest.mark.parametrize("sign", [1, -1])
def test_each_band_ends_exactly_at_its_bound_in_the_rounding_unit(unit, scale_name, sign):
    # Four rounded figures including the total: within rounding up to 0.5 x 4 x u = 2u.
    just = unit / D(10 ** 12)
    assert tie_code(sign * D(0), unit, 4) == PASS
    assert tie_code(sign * unit, unit, 4) == PASS
    assert tie_code(sign * (unit + just), unit, 4) == WITHIN_ROUNDING
    assert tie_code(sign * 2 * unit, unit, 4) == WITHIN_ROUNDING
    assert tie_code(sign * (2 * unit + just), unit, 4) == FAIL


def test_an_odd_count_of_figures_gives_a_bound_of_half_units():
    assert tie_code(D("2.5"), D(1), 5) == WITHIN_ROUNDING
    assert tie_code(D("2.50000000000000000000000000000000000001"), D(1), 5) == FAIL


@pytest.mark.parametrize("figures", [1, 2])
def test_one_unit_always_passes_and_two_figures_leave_no_room_within_rounding(figures):
    # 0.5 x n x u does not exceed u for one or two figures, and at most u passes whatever n is.
    assert tie_code(D(1), D(1), figures) == PASS
    assert tie_code(D("0.75"), D(1), figures) == PASS
    assert tie_code(D("1.0000001"), D(1), figures) == FAIL


def test_the_band_is_judged_exactly_beyond_the_default_decimal_precision():
    # Twice a residual of 38 digits has more digits than the default context of 28 keeps.
    above = D("2.0000000000000000000000000000000000001")
    assert tie_code(above, D(1), 4) == FAIL
    assert tie_code(D(2), D(1), 4) == WITHIN_ROUNDING
    unit = D(10) ** 9
    assert tie_code(D("1000000000.00000000000000000000000000000000000001"), unit, 2) == FAIL


@pytest.mark.parametrize("unit", [D(0), D(-1)])
def test_a_rounding_unit_that_is_not_positive_judges_nothing(unit):
    with pytest.raises(ValueError, match="rounding unit"):
        tie_code(D(0), unit, 2)
    with pytest.raises(ValueError, match="rounded figure"):
        tie_code(D(0), D(1), 0)


@pytest.mark.parametrize(("code", "tied"), [
    (PASS, True), (WITHIN_ROUNDING, True), (D(0), True), (D(1), True),
    (FAIL, False), (3, False), (-1, False), (D("0.5"), False), (None, False), ("0", False),
    # A code is an integer or a finite decimal: a truth value and a float are no codes.
    (True, False), (False, False), (0.0, False), (1.0, False), (D("NaN"), False), (D("sNaN"), False),
    (D("Infinity"), False),
])
def test_only_pass_and_within_rounding_are_tied_and_any_other_code_is_a_failed_check(code, tied):
    assert is_tied(code) is tied


# The example


@pytest.mark.parametrize("year", data.ACTUAL_YEARS, ids=lambda year: year.label)
def test_every_supplied_line_of_the_example_ties_at_code_zero(year):
    result = checks_of(year)
    assert result.report_id == f"annual.{year.period_end.isoformat()}"
    assert result.rounding_unit == D(1000000)
    assert {(item.line, item.balance_date) for item in result.lines} == (
        {(name, None) for name in year.flows}
        | {(name, day) for name in year.balances for day in (year.opening_date, year.period_end)}
    )
    for item in result.lines:
        assert (item.code, item.residual, item.reason) == (PASS, 0, None), item.line
        assert item.supplied == item.anchor
        assert item.record_ids == (f"line.{item.line}@{result.report_id}.{item.balance_date or year.period_end}",
                                   f"anchor.{item.line}@{result.report_id}.{item.balance_date or year.period_end}")
    assert (result.missing, result.faults, result.unused) == ((), (), ())
    assert result.scale == 6 and lines_tie(result)


def test_a_line_stated_absent_needs_no_anchor_and_has_no_check():
    assert "noncash_impairment" in Y1.stated_absent and "owc_prepaid" in Y1.stated_absent
    result = checks_of(Y1)
    assert not [item for item in result.lines if item.line in Y1.stated_absent]
    assert result.missing == ()


def test_the_checks_do_not_depend_on_the_order_of_the_rows():
    anchors = anchors_of(Y3, without=("da_ppe",), net_income=64)
    assert checks_of(Y3, reverse=True) == checks_of(Y3)
    assert checks_of(Y3, anchors=anchors, reverse=True) == checks_of(Y3, anchors=anchors)


# A line against its anchor


def test_a_line_one_unit_from_its_anchor_passes_and_the_residual_is_the_anchor_less_the_line():
    item = check_of(checks_of(Y1, lines=lines_of(Y1, net_income=51)), "net_income")
    assert (item.supplied, item.anchor, item.residual, item.code) == (51, 50, -1, PASS)
    item = check_of(checks_of(Y1, lines=lines_of(Y1, net_income="49.5")), "net_income")
    assert (item.residual, item.code) == (D("0.5"), PASS)


@pytest.mark.parametrize("supplied", ["51.000001", "48.999999", 52, 40, -50, 5000])
def test_a_line_altered_by_more_than_the_band_never_shows_as_tied(supplied):
    result = checks_of(Y1, lines=lines_of(Y1, net_income=supplied))
    item = check_of(result, "net_income")
    assert item.code == FAIL and not is_tied(item.code)
    assert item.residual == 50 - D(str(supplied))
    # The other lines are judged on their own figures.
    assert {other.code for other in result.lines if other.line != "net_income"} == {PASS}


@pytest.mark.parametrize(("line", "supplied", "residual", "code"), [
    ("capex_ppe", -30, 0, PASS), ("capex_ppe", -31, 1, PASS), ("capex_ppe", -28, -2, FAIL),
    ("lease_principal", -4, 2, FAIL),
])
def test_a_payment_is_compared_in_statement_sign(line, supplied, residual, code):
    item = check_of(checks_of(Y1, lines=lines_of(Y1, **{line: supplied})), line)
    assert (item.supplied, item.anchor < 0, item.residual, item.code) == (supplied, True, residual, code)


def test_an_anchor_printed_as_a_magnitude_for_a_payment_is_not_compared():
    result = checks_of(Y1, anchors=anchors_of(Y1, capex_ppe=30))
    item = check_of(result, "capex_ppe")
    assert (item.anchor, item.residual, item.code) == (30, None, None)
    assert item.reason == "Anchor of 'capex_ppe' is 30 and this flow is never positive; the sign is not flipped"
    assert not is_tied(item.code) and result.missing == ()


def test_an_opening_and_a_closing_balance_are_each_checked_on_their_own_date():
    opening = ("owc_trade_receivables", Y1.opening_date)
    anchors = [changed(row, value=D(104)) if (name_of(row), row.observation_date) == opening else row
               for row in anchors_of(Y1)]
    result = checks_of(Y1, anchors=anchors)
    opening = check_of(result, "owc_trade_receivables", Y1.opening_date)
    closing = check_of(result, "owc_trade_receivables", Y1.period_end)
    assert (opening.supplied, opening.anchor, opening.residual, opening.code) == (100, 104, 4, FAIL)
    assert (closing.supplied, closing.anchor, closing.residual, closing.code) == (110, 110, 0, PASS)


# Units and scales


@pytest.mark.parametrize(("scale", "unit"), [(0, D(1)), (3, D(1000)), (6, D(1000000)), (9, D(1000000000))])
def test_the_rounding_unit_is_read_from_its_row_in_single_currency_units(scale, unit):
    lines = [rescaled(row, scale) for row in lines_of(Y1)]
    anchors = [rescaled(row, scale) if name_of(row) != "rounding_unit" else changed(row, context={"scale": scale})
               for row in anchors_of(Y1)]
    result = checks_of(Y1, lines=lines, anchors=anchors)
    assert result.rounding_unit == unit
    assert {item.code for item in result.lines} == {PASS}


def test_an_anchor_in_millions_is_compared_exactly_with_a_line_supplied_in_units():
    def supplied(net_income):
        lines = [rescaled(row, 0) for row in lines_of(Y1)]
        return [changed(row, value=D(net_income)) if name_of(row) == "net_income" else row for row in lines]

    item = check_of(checks_of(Y1, lines=supplied("50000000")), "net_income")
    assert (item.supplied, item.anchor, item.residual, item.code) == (50000000, 50, 0, PASS)
    # The band is one million, the unit the report rounds to, whatever the scale of the line.
    item = check_of(checks_of(Y1, lines=supplied("49000000")), "net_income")
    assert (item.residual, item.code) == (1000000, PASS)
    item = check_of(checks_of(Y1, lines=supplied("48999999.99")), "net_income")
    assert (item.residual, item.code) == (D("1000000.01"), FAIL)


def test_an_anchor_in_thousands_narrows_the_band_for_a_line_supplied_in_millions():
    anchors = [rescaled(row, 3) if name_of(row) != "rounding_unit" else changed(row, context={"scale": 3})
               for row in anchors_of(Y1)]
    item = check_of(checks_of(Y1, anchors=anchors), "net_income")
    assert (item.supplied, item.anchor, item.residual, item.code) == (50, 50000, 0, PASS)
    item = check_of(checks_of(Y1, lines=lines_of(Y1, net_income="50.001"), anchors=anchors), "net_income")
    assert (item.residual, item.code) == (D("-0.001"), PASS)
    item = check_of(checks_of(Y1, lines=lines_of(Y1, net_income="50.0011"), anchors=anchors), "net_income")
    assert (item.residual, item.code) == (D("-0.0011"), FAIL)


def test_a_rounding_unit_of_ten_thousand_is_the_value_of_its_row_times_its_scale():
    anchors = [changed(row, value=D(10), context={"scale": 3}) if name_of(row) == "rounding_unit" else row
               for row in anchors_of(Y1)]
    result = checks_of(Y1, lines=lines_of(Y1, net_income="50.02"), anchors=anchors)
    assert result.rounding_unit == 10000
    assert check_of(result, "net_income").code == FAIL
    assert check_of(checks_of(Y1, lines=lines_of(Y1, net_income="50.01"), anchors=anchors), "net_income").code == PASS


# Figures that cannot be compared


def test_an_anchor_in_another_currency_is_not_compared_and_the_line_is_not_tied():
    anchors = [changed(row, context={"currency": "XXX"}) if name_of(row) == "da_ppe" else row for row in anchors_of(Y1)]
    result = checks_of(Y1, anchors=anchors)
    item = check_of(result, "da_ppe")
    assert (item.supplied, item.anchor, item.residual, item.code) == (24, 24, None, None)
    assert item.reason == "Anchor of 'da_ppe' is in XXX and the line in XTS"
    assert result.missing == () and {other.code for other in result.lines if other.line != "da_ppe"} == {PASS}


def test_an_anchor_declared_as_another_kind_is_not_compared():
    anchors = [changed(row, context={"basis": "flow"}) if name_of(row) == "da_ppe" else row for row in anchors_of(Y1)]
    item = check_of(checks_of(Y1, anchors=anchors), "da_ppe")
    assert (item.code, item.reason) == (None, "Anchor of 'da_ppe' is declared as 'flow' and its kind is 'expense'")


def test_an_anchor_of_another_fiscal_period_is_not_compared():
    anchors = [changed(row, context={"fiscal_period": "FY2022"}) if name_of(row) == "da_ppe" else row
               for row in anchors_of(Y1)]
    item = check_of(checks_of(Y1, anchors=anchors), "da_ppe")
    assert (item.code, item.residual) == (None, None)
    assert item.reason == ("Anchor of 'da_ppe' states another period than the line: "
                           "FY2022 annual flow 2023-01-01 to 2023-12-31, "
                           "not FY2023 annual flow 2023-01-01 to 2023-12-31")


def test_a_balance_anchor_dated_neither_opening_nor_closing_leaves_that_balance_without_an_anchor():
    stray_day = date(2022, 12, 30)
    anchors = [
        changed(row, observation_date=stray_day, context={"period_end": stray_day},
                record_id=row.record_id.replace("2022-12-31", "2022-12-30"))
        if (name_of(row), row.observation_date) == ("owc_inventories", Y1.opening_date) else row
        for row in anchors_of(Y1)
    ]
    result = checks_of(Y1, anchors=anchors)
    opening = check_of(result, "owc_inventories", Y1.opening_date)
    assert (opening.anchor, opening.residual, opening.code) == (None, None, None)
    assert opening.reason == "Line 'owc_inventories at 2022-12-31' has no anchor"
    assert result.missing == ("owc_inventories at 2022-12-31",)
    assert result.unused == (
        "Anchor 'anchor.owc_inventories@annual.2023-12-31.2022-12-30' "
        "matches no supplied line of the year and is not read",
    )
    assert check_of(result, "owc_inventories", Y1.period_end).code == PASS


def test_an_anchor_for_a_figure_the_year_does_not_use_is_reported_and_fails_nothing():
    spare = renamed(next(row for row in anchors_of(Y1) if name_of(row) == "da_ppe"), "owc_write_down")
    result = checks_of(Y1, anchors=[*anchors_of(Y1), spare])
    assert result.unused == (
        "Anchor 'anchor.owc_write_down@annual.2023-12-31.2023-12-31' "
        "matches no supplied line of the year and is not read",
    )
    assert (result.missing, result.faults) == ((), ())
    assert {item.code for item in result.lines} == {PASS}


def test_an_anchor_for_a_line_stated_absent_contradicts_the_statement():
    spare = renamed(next(row for row in anchors_of(Y1) if name_of(row) == "da_ppe"), "noncash_impairment")
    result = checks_of(Y1, anchors=[*anchors_of(Y1), spare])
    assert result.faults == (
        "House line 'noncash_impairment' is stated absent for the report and has an anchor: "
        "anchor.noncash_impairment@annual.2023-12-31.2023-12-31",
    )
    assert result.unused == () and not [item for item in result.lines if item.line == "noncash_impairment"]


def test_two_anchors_of_one_figure_are_not_compared():
    second = changed(next(row for row in anchors_of(Y1) if name_of(row) == "da_ppe"),
                     published_at="2024-03-01T00:00:00Z", record_id="anchor.da_ppe.second")
    result = checks_of(Y1, anchors=[*anchors_of(Y1), second])
    item = check_of(result, "da_ppe")
    assert (item.code, item.reason) == (None, "Line 'da_ppe' has 2 anchors where one is expected")
    assert result.missing == () and result.unused == ()


def test_anchors_of_another_report_are_not_the_year_s_anchors():
    other = [changed(row, metric_id=row.metric_id.replace("annual.2023-12-31", "half_year.2023-06-30"))
             for row in anchors_of(Y1)]
    result = checks_of(Y1, anchors=other)
    assert {item.reason for item in result.lines if item.line == "net_income"} == {"Line 'net_income' has no anchor"}
    assert "net_income" in result.missing and result.unused == ()


# The minimum anchor set


def test_a_year_with_an_incomplete_anchor_set_names_every_missing_anchor():
    result = checks_of(Y2, anchors=anchors_of(
        Y2, without=("net_income", "owc_movement_acquired", "owc_trade_payables", "capex_intangibles",
                     "reported_operating_cash_flow", "income_taxes_paid")))
    assert result.missing == (
        "net_income", "owc_trade_payables at 2023-12-31", "owc_trade_payables at 2024-12-31", "owc_movement_acquired",
        "capex_intangibles", "reported_operating_cash_flow", "income_taxes_paid",
    )
    item = check_of(result, "net_income")
    assert (item.supplied, item.anchor, item.residual, item.code, item.reason) == (
        56, None, None, None, "Line 'net_income' has no anchor")
    assert not is_tied(item.code)
    assert check_of(result, "da_ppe").code == PASS


def test_a_supplied_line_shown_beside_fcf_needs_its_anchor_too():
    result = checks_of(Y3, anchors=anchors_of(Y3, without=("asset_sale_proceeds",)))
    assert result.missing == ("asset_sale_proceeds",)


def test_a_year_without_anchors_lacks_the_rounding_unit_every_line_and_the_required_named_items():
    snapshot = tables.actual_year_snapshot(IDENTITY, Y1, anchored=False)
    assumptions = tables.actual_year_assumptions(Y1)
    result = check_lines(read_year(snapshot, assumptions), snapshot, assumptions)
    labels = [name for name in Y1.flows] + [
        f"{name} at {day}" for name in Y1.balances for day in (Y1.opening_date, Y1.period_end)]
    assert result.rounding_unit is None
    assert set(result.missing) == {"rounding_unit", *labels, *NAMED_ITEMS}
    assert len(result.missing) == len(set(result.missing))
    assert {item.code for item in result.lines} == {None}


def test_without_a_rounding_unit_a_residual_is_stated_and_not_judged():
    result = checks_of(Y1, lines=lines_of(Y1, net_income=52), anchors=anchors_of(Y1, without=("rounding_unit",)))
    item = check_of(result, "net_income")
    assert (item.residual, item.code) == (-2, None)
    assert item.reason == "Line 'net_income' is not judged: the anchors state no usable rounding unit"
    assert result.missing == ("rounding_unit",) and result.rounding_unit is None


@pytest.mark.parametrize(("change", "fault"), [
    ({"value": D(0)}, "Rounding unit 'anchor.rounding_unit@annual.2023-12-31.2023-12-31' is 0 and must be positive"),
    ({"context": {"currency": "XXX"}},
     "Rounding unit 'anchor.rounding_unit@annual.2023-12-31.2023-12-31' is in XXX and the year's lines in XTS"),
])
def test_a_rounding_unit_that_cannot_be_read_is_a_fault_and_judges_nothing(change, fault):
    anchors = [changed(row, **change) if name_of(row) == "rounding_unit" else row for row in anchors_of(Y1)]
    result = checks_of(Y1, anchors=anchors)
    assert (result.rounding_unit, result.faults, result.missing) == (None, (fault,), ())
    assert {item.code for item in result.lines} == {None}


@pytest.mark.parametrize("item", ["finance_cost_added_back", "current_tax_expense", "income_taxes_paid"])
def test_a_named_item_the_report_does_not_print_counts_as_supplied_when_stated_absent(item):
    assert checks_of(Y1, anchors=anchors_of(Y1, without=(item,))).missing == (item,)
    stated = checks_of(Y1, anchors=anchors_of(Y1, without=(item,)), stating=(item,))
    assert (stated.missing, stated.faults) == ((), ())


def test_a_named_item_with_both_an_anchor_and_a_statement_of_absence_is_a_fault():
    result = checks_of(Y1, stating=("current_tax_expense",))
    assert result.faults == (
        "Anchor figure 'current_tax_expense' has both an anchor and the statement "
        "'stated_absent.current_tax_expense'",
    )
    assert result.missing == ()


def test_reported_operating_cash_flow_admits_no_stated_absence():
    result = checks_of(Y1, anchors=anchors_of(Y1, without=("reported_operating_cash_flow",)),
                       stating=("reported_operating_cash_flow",))
    assert result.missing == ("reported_operating_cash_flow",)


def test_dividends_received_and_share_counts_are_neither_required_nor_reported_as_unused():
    assert "dividends_received_investing" not in Y3.named_items and Y3.shares_outstanding
    dividends = renamed(changed(next(row for row in anchors_of(Y3) if name_of(row) == "reported_operating_cash_flow"),
                                value=D(1)), "dividends_received_investing")
    result = checks_of(Y3, anchors=[*anchors_of(Y3), dividends])
    assert (result.missing, result.faults, result.unused) == ((), (), ())


# Anchors of another issuer (decision 73)


def foreign(row):
    return changed(row, entity_id="SYNTHETIC-ISSUER-B")


def test_a_year_whose_anchors_are_all_another_issuer_s_has_no_anchor_and_one_fault():
    result = checks_of(Y1, anchors=[foreign(row) for row in anchors_of(Y1)])
    (fault,) = result.faults
    assert fault.startswith(
        "Anchors of an issuer other than the snapshot's own are not read: anchor.capex_intangibles@")
    assert all(row.record_id in fault for row in anchors_of(Y1))
    assert {"rounding_unit", "net_income", "owc_inventories at 2022-12-31", *NAMED_ITEMS} <= set(result.missing)
    assert result.rounding_unit is None and {item.code for item in result.lines} == {None}
    assert not lines_tie(result) and result.unused == ()


@pytest.mark.parametrize("name", ["da_ppe", "rounding_unit", "reported_operating_cash_flow"])
def test_one_anchor_of_another_issuer_is_named_and_its_figure_is_missing(name):
    result = checks_of(Y1, anchors=[foreign(row) if name_of(row) == name else row for row in anchors_of(Y1)])
    assert result.faults == (
        "Anchors of an issuer other than the snapshot's own are not read: "
        f"anchor.{name}@annual.2023-12-31.2023-12-31",
    )
    assert result.missing == (name,) and not lines_tie(result)
    if name == "rounding_unit":
        assert result.rounding_unit is None and {item.code for item in result.lines} == {None}


# Anchors that are not labelled as typed from the issuer's report (decision 79)


def relabelled(row, capture="provider_api", category="provider"):
    return changed(row, capture=capture, category=category)


def test_a_year_whose_anchors_are_all_provider_rows_has_no_anchor_and_one_fault():
    result = checks_of(Y1, anchors=[relabelled(row) for row in anchors_of(Y1)])
    (fault,) = result.faults
    assert fault.startswith("Anchors that are not labelled 'issuer_report' are not read: anchor.capex_intangibles@")
    assert all(row.record_id in fault for row in anchors_of(Y1))
    assert {"rounding_unit", "net_income", "owc_inventories at 2022-12-31", *NAMED_ITEMS} <= set(result.missing)
    assert result.rounding_unit is None and {item.code for item in result.lines} == {None}
    assert not lines_tie(result) and result.unused == ()


@pytest.mark.parametrize(("capture", "category"), [
    ("provider_api", "provider"), ("reviewed_filing", "raw"), ("analyst_projection", "estimate")])
@pytest.mark.parametrize("name", ["da_ppe", "rounding_unit", "reported_operating_cash_flow"])
def test_one_anchor_under_another_label_is_named_and_its_figure_is_missing(name, capture, category):
    anchors = [relabelled(row, capture, category) if name_of(row) == name else row for row in anchors_of(Y1)]
    result = checks_of(Y1, anchors=anchors)
    assert result.faults == (
        "Anchors that are not labelled 'issuer_report' are not read: "
        f"anchor.{name}@annual.2023-12-31.2023-12-31",
    )
    assert result.missing == (name,) and not lines_tie(result)


def test_an_anchor_agreeing_with_its_line_under_a_provider_label_never_ties_the_line():
    # The line and the provider's own figure agree by construction: that is no validation.
    anchors = [relabelled(row) if name_of(row) == "net_income" else row for row in anchors_of(Y1)]
    item = check_of(checks_of(Y1, anchors=anchors), "net_income")
    assert (item.anchor, item.residual, item.code, item.reason) == (None, None, None, "Line 'net_income' has no anchor")


def test_anchors_of_another_issuer_and_under_another_label_are_each_named_in_one_fault_in_any_row_order():
    rows = anchors_of(Y1)
    anchors = [foreign(rows[0]), foreign(relabelled(rows[1])), relabelled(rows[2]), relabelled(rows[3]), *rows[4:]]
    result, backward = checks_of(Y1, anchors=anchors), checks_of(Y1, anchors=anchors, reverse=True)
    assert result == backward
    other_issuer, other_label = result.faults
    # A row of another issuer is named there only, whatever its label.
    assert other_issuer == ("Anchors of an issuer other than the snapshot's own are not read: "
                            f"{rows[0].record_id}, {rows[1].record_id}")
    assert other_label == f"Anchors that are not labelled 'issuer_report' are not read: {rows[2].record_id}, {rows[3].record_id}"


def test_a_share_count_under_another_label_is_named_although_no_check_reads_it():
    anchors = [relabelled(row) if name_of(row).startswith("shares_outstanding.") else row for row in anchors_of(Y3)]
    result = checks_of(Y3, anchors=anchors)
    assert len(result.faults) == 1 and "shares_outstanding." in result.faults[0] and not lines_tie(result)


# A year read from another report than its own annual report (decisions 14 and 48)


def test_a_year_read_from_a_later_annual_report_does_not_tie_to_anchors_under_that_report_s_identity():
    later = tables.Report(kind="annual", period_end=Y3.period_end, title="Synthetic later report")
    lines = list(tables.house_line_rows(IDENTITY, Y2, report=later))
    document = assumptions_of(Y2).model_dump() | {"version": later.report_id}
    result = checks_of(Y2, lines=lines, anchors=list(tables.anchor_rows(IDENTITY, Y2, report=later)),
                       assumptions=AssumptionSet.model_validate(document))
    assert result.report_id == "annual.2025-12-31" and {item.code for item in result.lines} == {PASS}
    assert result.missing == () and not lines_tie(result)
    assert result.faults == (
        "The year is read from report 'annual.2025-12-31' and not from its own annual report 'annual.2024-12-31'; "
        "a fiscal year is validated against the anchors of its own annual report only",)


# Lines shown beside FCF, and net borrowing of an actual year


def test_a_shown_only_line_declared_as_another_kind_is_not_compared():
    lines = [changed(row, context={"basis": "expense"}) if name_of(row) == "asset_sale_proceeds" else row
             for row in lines_of(Y3)]
    result = checks_of(Y3, lines=lines)
    item = check_of(result, "asset_sale_proceeds")
    assert (item.supplied, item.anchor, item.residual, item.code) == (2, 2, None, None)
    assert item.reason == "House line 'asset_sale_proceeds' is declared as 'expense' and its kind is 'flow'"
    assert not lines_tie(result)


def test_a_shown_only_line_that_cannot_be_read_is_a_fault_of_the_checks():
    twice = changed(next(row for row in lines_of(Y3) if name_of(row) == "asset_sale_proceeds"),
                    published_at="2026-03-01T00:00:00Z", record_id="line.asset_sale_proceeds.second")
    result = checks_of(Y3, lines=[*lines_of(Y3), twice])
    assert result.faults == ("House line 'asset_sale_proceeds' has 2 rows where one is expected",)
    assert not [item for item in result.lines if item.line == "asset_sale_proceeds"]
    assert not lines_tie(result)


def test_net_borrowing_of_an_actual_year_has_no_check_and_needs_no_anchor():
    borrowed = renamed(next(row for row in lines_of(Y1) if name_of(row) == "capex_ppe"), "net_borrowing")
    result = checks_of(Y1, lines=[*lines_of(Y1), borrowed])
    assert not [item for item in result.lines if item.line == "net_borrowing"]
    assert (result.missing, result.faults) == ((), ()) and lines_tie(result)
    twice = changed(borrowed, published_at="2026-03-01T00:00:00Z", record_id="line.net_borrowing.second")
    assert checks_of(Y1, lines=[*lines_of(Y1), borrowed, twice]).faults == ()


# The period an anchor states


@pytest.mark.parametrize(("context", "stated"), [
    ({"frequency": "quarterly"}, "FY2023 quarterly flow 2023-01-01 to 2023-12-31"),
    ({"period_start": date(2023, 1, 2)}, "FY2023 annual flow 2023-01-02 to 2023-12-31"),
    ({"period_end": date(2024, 1, 1)}, "FY2023 annual flow 2023-01-01 to 2024-01-01"),
    ({"quantity": "rate"}, "FY2023 annual rate 2023-01-01 to 2023-12-31"),
])
def test_an_anchor_that_differs_from_its_line_in_one_part_of_the_period_is_not_compared(context, stated):
    anchors = [changed(row, context=context) if name_of(row) == "da_ppe" else row for row in anchors_of(Y1)]
    result = checks_of(Y1, anchors=anchors)
    item = check_of(result, "da_ppe")
    assert (item.code, item.residual) == (None, None)
    assert item.reason == (f"Anchor of 'da_ppe' states another period than the line: {stated}, "
                           "not FY2023 annual flow 2023-01-01 to 2023-12-31")
    assert not lines_tie(result)


def test_an_anchor_in_shares_is_not_compared_with_a_currency_line():
    anchors = [changed(row, context={"unit": "shares", "currency": None}) if name_of(row) == "da_ppe" else row
               for row in anchors_of(Y1)]
    item = check_of(checks_of(Y1, anchors=anchors), "da_ppe")
    assert (item.code, item.reason) == (None, "Anchor of 'da_ppe' is in shares and the line in XTS")


@pytest.mark.parametrize(("fields", "context", "stated"), [
    ({}, {"fiscal_period": "FY2022"}, "fiscal period FY2022, not FY2023"),
    ({}, {"period_end": date(2022, 12, 31)}, "period end 2022-12-31, not 2023-12-31"),
    ({}, {"frequency": "quarterly"}, "frequency quarterly, not annual"),
    ({}, {"frequency": "half_year"}, "frequency half_year, not annual"),
    ({}, {"frequency": None}, "frequency None, not annual"),
    ({}, {"period_start": date(2023, 1, 1)}, "period start 2023-01-01, not None"),
    ({"observation_date": date(2023, 12, 30)}, {}, "observation date 2023-12-30, not 2023-12-31"),
    ({}, {"basis": "flow"}, "kind flow, not None"),
])
def test_a_rounding_unit_that_is_not_the_row_of_the_year_s_report_judges_nothing(fields, context, stated):
    # A unit of 1000 would widen the band a thousandfold if such a row were accepted.
    anchors = [changed(row, context=context, value=D(1000), **fields) if name_of(row) == "rounding_unit" else row
               for row in anchors_of(Y1)]
    result = checks_of(Y1, anchors=anchors)
    assert result.faults == (
        "Rounding unit 'anchor.rounding_unit@annual.2023-12-31.2023-12-31' is not the unit of the year's report: "
        f"{stated}",
    )
    assert result.rounding_unit is None and {item.code for item in result.lines} == {None}
    assert not lines_tie(result)


def test_two_rounding_units_judge_nothing():
    second = changed(next(row for row in anchors_of(Y1) if name_of(row) == "rounding_unit"),
                     published_at="2024-03-01T00:00:00Z", record_id="anchor.rounding_unit.second")
    result = checks_of(Y1, anchors=[*anchors_of(Y1), second])
    assert result.faults == ("The anchors state 2 rounding units where one is expected",)
    assert (result.rounding_unit, result.missing) == (None, ())
    assert {item.code for item in result.lines} == {None} and not lines_tie(result)


def test_a_zero_anchor_of_a_one_direction_line_is_compared():
    result = checks_of(Y1, anchors=anchors_of(Y1, capex_ppe=0, da_ppe=0))
    assert (check_of(result, "capex_ppe").residual, check_of(result, "capex_ppe").code) == (30, FAIL)
    assert (check_of(result, "da_ppe").residual, check_of(result, "da_ppe").reason) == (-24, None)
    tied = check_of(checks_of(Y1, lines=lines_of(Y1, capex_ppe=0), anchors=anchors_of(Y1, capex_ppe=0)), "capex_ppe")
    assert (tied.residual, tied.code) == (0, PASS)


def test_duplicate_anchors_are_reported_the_same_in_any_row_order():
    second = changed(next(row for row in anchors_of(Y1) if name_of(row) == "da_ppe"),
                     published_at="2024-03-01T00:00:00Z", record_id="anchor.da_ppe.second")
    anchors = [*anchors_of(Y1), second]
    assert checks_of(Y1, anchors=anchors, reverse=True) == checks_of(Y1, anchors=anchors)
    assert check_of(checks_of(Y1, anchors=anchors, reverse=True), "da_ppe").record_ids == (
        "line.da_ppe@annual.2023-12-31.2023-12-31", "anchor.da_ppe.second",
        "anchor.da_ppe@annual.2023-12-31.2023-12-31")


# Stated absent and anchored (decision 74), and statements that do not count


def test_a_named_non_cash_item_anchored_while_the_other_items_are_stated_absent_is_a_fault():
    assert "noncash_other_named_items" in Y1.stated_absent
    spare = renamed(next(row for row in anchors_of(Y1) if name_of(row) == "da_ppe"), "noncash_restructuring")
    result = checks_of(Y1, anchors=[*anchors_of(Y1), spare])
    assert result.faults == (
        "The statement 'stated_absent.noncash_other_named_items' is made and a named non-cash item has an anchor: "
        "anchor.noncash_restructuring@annual.2023-12-31.2023-12-31",
    )
    assert result.unused == () and not lines_tie(result)


def test_a_spare_named_non_cash_anchor_is_only_reported_when_no_absence_is_stated():
    assert "noncash_other_named_items" not in Y3.stated_absent
    spare = renamed(next(row for row in anchors_of(Y3) if name_of(row) == "da_ppe"), "noncash_restructuring")
    result = checks_of(Y3, anchors=[*anchors_of(Y3), spare])
    assert result.faults == () and len(result.unused) == 1 and lines_tie(result)


@pytest.mark.parametrize("change", [{"version": "annual.2024-12-31"}, {"value": False}],
                         ids=["another report", "stated false"])
def test_a_statement_about_another_report_or_with_the_value_false_leaves_the_item_missing(change):
    document = assumptions_of(Y1, stating=("income_taxes_paid",)).model_dump()
    document["version"] = change.get("version", document["version"])
    document["assumptions"][-1]["value"] = change.get("value", True)
    result = checks_of(Y1, anchors=anchors_of(Y1, without=("income_taxes_paid",)),
                       assumptions=AssumptionSet.model_validate(document))
    assert "income_taxes_paid" in result.missing and not lines_tie(result)


# The line checks of a year as a whole


def test_the_line_checks_of_a_year_tie_only_without_a_gap_a_fault_or_an_untied_line():
    assert lines_tie(checks_of(Y1, lines=lines_of(Y1, net_income=51)))
    assert not lines_tie(checks_of(Y1, lines=lines_of(Y1, net_income=52)))
    assert not lines_tie(checks_of(Y1, anchors=anchors_of(Y1, without=("current_tax_expense",))))
    assert not lines_tie(checks_of(Y1, stating=("current_tax_expense",)))
    assert not lines_tie(checks_of(Y1, anchors=anchors_of(Y1, capex_ppe=30)))
    # An anchor nothing uses is reported and fails nothing.
    spare = renamed(next(row for row in anchors_of(Y3) if name_of(row) == "da_ppe"), "owc_write_down")
    assert lines_tie(checks_of(Y3, anchors=[*anchors_of(Y3), spare]))


def test_the_year_s_scale_travels_with_the_rounding_unit_in_single_units():
    lines = [rescaled(row, 0) for row in lines_of(Y1)]
    result = checks_of(Y1, lines=lines)
    assert (result.scale, result.rounding_unit) == (0, 1000000)
    assert (checks_of(Y1).scale, checks_of(Y1).rounding_unit) == (6, 1000000)


# A wrong sign on a line shown beside FCF (decision 47)


def write_down(supplied, printed):
    """A supplied working-capital write-down and its anchor, built from the rows of another expense."""
    line = next(row for row in lines_of(Y1) if name_of(row) == "da_ppe")
    anchor = next(row for row in anchors_of(Y1) if name_of(row) == "da_ppe")
    return ([*lines_of(Y1), changed(renamed(line, "owc_write_down"), value=D(supplied))],
            [*anchors_of(Y1), changed(renamed(anchor, "owc_write_down"), value=D(printed))])


@pytest.mark.parametrize(("supplied", "printed"), [("-1", "0"), ("-0.4", "0.6"), ("-2", "2")])
def test_a_wrong_signed_line_shown_beside_fcf_never_ties_to_its_anchor(supplied, printed):
    result = checks_of(Y3, lines=lines_of(Y3, asset_sale_proceeds=supplied),
                       anchors=anchors_of(Y3, asset_sale_proceeds=printed))
    item = check_of(result, "asset_sale_proceeds")
    assert (item.supplied, item.anchor, item.residual, item.code) == (D(supplied), D(printed), None, None)
    assert item.reason == (f"House line 'asset_sale_proceeds' is {supplied} and this flow is never negative; "
                           "the sign is not flipped")
    assert not lines_tie(result) and result.faults == ()


def test_a_negative_write_down_never_ties_and_a_charge_ties():
    lines, anchors = write_down("-1", "0")
    result = checks_of(Y1, lines=lines, anchors=anchors)
    item = check_of(result, "owc_write_down")
    assert (item.code, item.reason) == (
        None, "House line 'owc_write_down' is -1 and this expense is never negative; the sign is not flipped")
    assert not lines_tie(result)
    lines, anchors = write_down("1", "1")
    result = checks_of(Y1, lines=lines, anchors=anchors)
    assert (check_of(result, "owc_write_down").code, lines_tie(result)) == (PASS, True)


# A year the reading withholds


def test_a_fault_of_the_reading_is_a_fault_of_the_checks_and_the_year_does_not_tie():
    snapshot = snapshot_of(Y1, lines=lines_of(Y1, capex_ppe=30))
    assumptions = assumptions_of(Y1)
    reading = read_year(snapshot, assumptions)
    assert reading.faults
    result = check_lines(reading, snapshot, assumptions)
    assert result.faults == reading.faults and not lines_tie(result)
    assert {item.code for item in result.lines} == {PASS}
    # The line was supplied and could not be read, so its anchor is not described as spare.
    assert result.unused == (
        "Anchor 'anchor.capex_ppe@annual.2023-12-31.2023-12-31' is of the supplied line 'capex_ppe', "
        "which is not checked, and is not read",
    )


def test_the_anchor_of_an_unread_shown_only_line_is_worded_as_such():
    twice = changed(next(row for row in lines_of(Y3) if name_of(row) == "asset_sale_proceeds"),
                    published_at="2026-03-01T00:00:00Z", record_id="line.asset_sale_proceeds.second")
    result = checks_of(Y3, lines=[*lines_of(Y3), twice])
    assert result.unused == (
        "Anchor 'anchor.asset_sale_proceeds@annual.2025-12-31.2025-12-31' is of the supplied line "
        "'asset_sale_proceeds', which is not checked, and is not read",
    )


# A stated absence the checks do not admit (decision 75)


@pytest.mark.parametrize("name", ["reported_operating_cash_flow", "rounding_unit"])
def test_a_stated_absence_of_a_figure_that_admits_none_beside_its_anchor_is_a_fault(name):
    result = checks_of(Y1, stating=(name,))
    assert result.faults == (f"Anchor figure '{name}' has both an anchor and the statement 'stated_absent.{name}'",)
    assert result.missing == () and not lines_tie(result)
    without = checks_of(Y1, anchors=anchors_of(Y1, without=(name,)), stating=(name,))
    assert (without.missing, without.faults) == ((name,), ())


def test_a_stated_absence_for_a_line_shown_beside_fcf_is_ignored():
    result = checks_of(Y3, stating=("asset_sale_proceeds",))
    assert (check_of(result, "asset_sale_proceeds").code, result.faults, lines_tie(result)) == (PASS, (), True)
    # Without a row the statement still says nothing: the anchor is spare, and no contradiction.
    spare = renamed(next(row for row in anchors_of(Y1) if name_of(row) == "da_ppe"), "asset_sale_proceeds")
    spare = changed(spare, context={"basis": "flow"})
    result = checks_of(Y1, anchors=[*anchors_of(Y1), spare], stating=("asset_sale_proceeds",))
    assert result.faults == () and len(result.unused) == 1 and lines_tie(result)


def test_a_standard_non_cash_anchor_on_another_date_is_missing_and_no_contradicted_statement():
    assert "noncash_other_named_items" in Y1.stated_absent
    stray = date(2023, 12, 30)
    anchors = [changed(row, observation_date=stray, context={"period_end": stray})
               if name_of(row) == "noncash_deferred_tax" else row for row in anchors_of(Y1)]
    result = checks_of(Y1, anchors=anchors)
    assert (result.missing, result.faults) == (("noncash_deferred_tax",), ())
    assert result.unused == (
        "Anchor 'anchor.noncash_deferred_tax@annual.2023-12-31.2023-12-31' matches no supplied line of the year "
        "and is not read",
    )


# The scale of the rounding unit and of the anchors (decision 76)


@pytest.mark.parametrize(("value", "scale"), [(1, 9), (1, 3), (1000, 3), (1, 0)])
def test_anchors_at_another_scale_than_the_rounding_unit_are_a_fault_of_the_year(value, scale):
    # The parser gives every monetary figure the unit's scale; a unit row of another scale could widen the band.
    anchors = [changed(row, value=D(value), context={"scale": scale}) if name_of(row) == "rounding_unit" else row
               for row in anchors_of(Y1)]
    for supplied in (50, 950):
        result = checks_of(Y1, lines=lines_of(Y1, net_income=supplied), anchors=anchors)
        (fault,) = result.faults
        assert fault.startswith(f"Anchors are at another scale than the rounding unit's scale {scale}: ")
        assert "anchor.net_income@annual.2023-12-31.2023-12-31 at scale 6" in fault
        assert "anchor.owc_inventories@annual.2023-12-31.2022-12-31 at scale 6" in fault
        assert "rounding_unit" not in fault and "reported_operating_cash_flow" not in fault
        assert not lines_tie(result)


def test_a_line_at_another_scale_than_its_anchor_stays_legitimate():
    result = checks_of(Y1, lines=[rescaled(row, 0) for row in lines_of(Y1)])
    assert result.faults == () and lines_tie(result)
    assert (check_of(result, "net_income").supplied, check_of(result, "net_income").anchor) == (50000000, 50)


def test_a_rounding_unit_whose_value_is_not_one_is_no_fault_at_the_anchors_scale():
    anchors = [changed(row, value=D(10)) if name_of(row) == "rounding_unit" else row for row in anchors_of(Y1)]
    result = checks_of(Y1, anchors=anchors)
    assert (result.rounding_unit, result.faults, lines_tie(result)) == (10000000, (), True)


# Further faults


@pytest.mark.parametrize("value", ["-1", "-0.000001"])
def test_a_negative_rounding_unit_is_a_fault_and_judges_nothing(value):
    anchors = [changed(row, value=D(value)) if name_of(row) == "rounding_unit" else row for row in anchors_of(Y1)]
    result = checks_of(Y1, anchors=anchors)
    assert result.faults == (
        f"Rounding unit 'anchor.rounding_unit@annual.2023-12-31.2023-12-31' is {value} and must be positive",)
    assert result.rounding_unit is None and {item.code for item in result.lines} == {None}
    assert not lines_tie(result)


def test_every_fault_of_the_reading_is_carried_and_not_only_the_first():
    snapshot = snapshot_of(Y1, lines=lines_of(Y1, capex_ppe=30, da_ppe=-24))
    assumptions = assumptions_of(Y1)
    reading = read_year(snapshot, assumptions)
    assert len(reading.faults) == 2
    result = check_lines(reading, snapshot, assumptions)
    assert result.faults == reading.faults and not lines_tie(result)


def test_a_year_whose_lines_state_no_one_currency_words_the_unit_fault_without_a_placeholder():
    lines = [changed(row, context={"currency": "XXX"}) if name_of(row) == "da_ppe" else row for row in lines_of(Y1)]
    snapshot = snapshot_of(Y1, lines=lines)
    assumptions = assumptions_of(Y1)
    reading = read_year(snapshot, assumptions)
    assert reading.currency is None
    result = check_lines(reading, snapshot, assumptions)
    assert result.faults[-1] == ("Rounding unit 'anchor.rounding_unit@annual.2023-12-31.2023-12-31' is in XTS "
                                 "and the year's lines state no one currency")
    assert not [fault for fault in result.faults if "None" in fault]


def test_a_unit_without_a_currency_judges_nothing_when_the_lines_state_no_one_currency():
    # Neither side names a currency, so the two would agree on nothing and the unit would judge the year.
    lines = [changed(row, context={"currency": "XXX"}) if name_of(row) == "da_ppe" else row for row in lines_of(Y1)]
    anchors = [changed(row, context={"currency": None}) if name_of(row) == "rounding_unit" else row
               for row in anchors_of(Y1)]
    snapshot = snapshot_of(Y1, lines=lines, anchors=anchors)
    assumptions = assumptions_of(Y1)
    reading = read_year(snapshot, assumptions)
    assert reading.currency is None
    result = check_lines(reading, snapshot, assumptions)
    assert result.rounding_unit is None and {item.code for item in result.lines} == {None}
    assert result.faults[-1] == ("Rounding unit 'anchor.rounding_unit@annual.2023-12-31.2023-12-31' judges nothing: "
                                 "the year's lines state no one currency")
    assert not [fault for fault in result.faults if "None" in fault]
    assert checks_module.compare_operating_cash_flow(D(77), reading, snapshot, assumptions).code is None


# The module


@pytest.mark.parametrize("module", ["report_checks.py", "report_line_checks.py", "report_ocf_comparison.py",
                                    "annual_fcf_status.py"])
def test_the_checks_import_neither_the_verification_package_nor_the_anchor_file_parser(module):
    tree = ast.parse((Path(checks_module.__file__).parent / module).read_text(encoding="utf-8"))
    imported = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            imported += [f"{'.' * node.level}{node.module or ''}.{alias.name}" for alias in node.names]
    assert imported, "the module imports its contracts and the reading of the lines"
    assert not [name for name in imported if "verification" in name or "anchor_file" in name]


def test_the_record_of_one_line_check_is_one_class_in_both_modules():
    from qopenbb_data.modeling.models.issuer import report_line_checks

    assert checks_module.LineCheck is report_line_checks.LineCheck
