"""Derived operating cash flow is compared with the figure the issuer reports, once the named items are counted.

The comparison is one identity in statement sign (decision 49):

    residual = reported operating cash flow - derived operating cash flow - finance cost added back
               - current tax expense - income taxes paid + dividends received classified in investing

The named items are anchors typed from the report. They explain why the issuer's figure
differs from the derived one and never change FCF. The residual is judged in the rounding
unit with n counting every rounded figure of the identity: the reported total, each named
item the report prints, and every supplied figure that derived operating cash flow is
built from. Nothing absorbs a residual: no plug line exists.

A named item counts as zero only when the input states that the report prints none
(decision 46); dividends received in investing may simply be absent. An anchor that is
not the report's figure of that item (kind, sign, currency, scale, period, a second row)
leaves the comparison without a code. "Validated" (the year ties to its report anchors)
is never "verified" (an independent recalculation agrees).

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
from qopenbb_data.modeling.contracts.v2 import InputSnapshotV2
from qopenbb_data.modeling.models.issuer import report_ocf_comparison
from qopenbb_data.modeling.models.issuer.annual_fcf import AnnualFcf
from qopenbb_data.modeling.models.issuer.annual_fcf_lines import read_year
from qopenbb_data.modeling.models.issuer.report_checks import (
    FAIL,
    PASS,
    WITHIN_ROUNDING,
    check_lines,
    checks_tie,
    compare_operating_cash_flow,
    lines_tie,
)
from test_report_line_checks_and_rounding_band import (
    anchors_of,
    assumptions_of,
    changed,
    foreign,
    lines_of,
    name_of,
    renamed,
    rescaled,
    snapshot_of,
)

IDENTITY = tables.EXAMPLE_IDENTITY
Y1, Y2, Y3 = data.ACTUAL_YEARS
REPORTED, FINANCE_COST = "reported_operating_cash_flow", "finance_cost_added_back"
TAX_EXPENSE, TAXES_PAID = "current_tax_expense", "income_taxes_paid"
DIVIDENDS, DERIVED = "dividends_received_investing", "derived_operating_cash_flow"
STATABLE = (FINANCE_COST, TAX_EXPENSE, TAXES_PAID)
REQUIRED = (REPORTED, *STATABLE)
NAMED = (*REQUIRED, DIVIDENDS)
# The example's derived operating cash flow per year, and the rounded figures of its comparison:
# the reported total, three named items, net income, six balances and each D&A, non-cash and
# movement line (16, 18 and 17).
EXAMPLE = {Y1.label: (D(77), 16), Y2.label: (D(99), 18), Y3.label: (D(97), 17)}
NOT_JUDGED = "The operating cash flow comparison is not judged: "
CHECKED = ("line_check_residual", "line_check_code", "operating_cash_flow_residual", "operating_cash_flow_code",
           "validation_status")


def outputs_of(snapshot, assumptions):
    return {output.output_id: output.value for output in AnnualFcf().calculate(snapshot, assumptions).outputs}


def dividends_row(year, value):
    """An anchor of dividends received classified in investing: a flow of the year, like the reported total."""
    reported = next(row for row in anchors_of(year) if name_of(row) == REPORTED)
    return renamed(changed(reported, value=D(str(value))), DIVIDENDS)


def with_item(rows, name, change):
    """The anchor rows with the rows of one figure changed."""
    return [change(row) if name_of(row) == name else row for row in rows]


def stating(year, *names, without=()):
    """The year's assumptions with a statement of absence added for `names` and dropped for `without`."""
    document = assumptions_of(year, stating=names).model_dump()
    dropped = {f"stated_absent.{name}" for name in without}
    document["assumptions"] = [item for item in document["assumptions"] if item["assumption_id"] not in dropped]
    return AssumptionSet.model_validate(document)


def compared(year, *, derived=None, lines=None, anchors=None, assumptions=None, reverse=False):
    """The comparison of the year, with the derived figure the method itself calculates unless one is given."""
    snapshot = snapshot_of(year, lines=lines, anchors=anchors, reverse=reverse)
    assumptions = assumptions or assumptions_of(year)
    if derived is None:
        derived = outputs_of(snapshot, assumptions)[DERIVED]
    return compare_operating_cash_flow(D(str(derived)), read_year(snapshot, assumptions), snapshot, assumptions)


def term_of(result, name):
    (found,) = [term for term in result.terms if term.name == name]
    return found


# The example


@pytest.mark.parametrize(("year", "without_items"), [(Y1, 3), (Y2, 3), (Y3, 2)], ids=lambda item: getattr(item, "label", None))
def test_the_example_ties_at_code_zero_with_the_named_items_and_misses_by_three_three_and_two_without(
        year, without_items):
    derived, figures = EXAMPLE[year.label]
    result = compared(year)
    assert term_of(result, DERIVED).value == derived
    assert (result.residual, result.code, result.reason) == (0, PASS, None)
    assert result.without_named_items == without_items
    assert result.figures == figures


def test_the_terms_are_the_identity_s_figures_in_statement_sign_with_the_rows_they_were_read_from():
    result = compared(Y3)
    assert [(term.name, term.value, term.place) for term in result.terms] == [
        (REPORTED, 99, 1), (DERIVED, 97, -1), (FINANCE_COST, 4, -1), (TAX_EXPENSE, 22, -1), (TAXES_PAID, -24, -1),
        (DIVIDENDS, 0, 1),
    ]
    assert term_of(result, TAXES_PAID).record_ids == ("anchor.income_taxes_paid@annual.2025-12-31.2025-12-31",)
    # The derived figure is the method's own output, and absent dividends are zero without a row.
    assert term_of(result, DERIVED).record_ids == () and term_of(result, DIVIDENDS).record_ids == ()


@pytest.mark.parametrize(("year", "fcf"), [(Y1, 40), (Y2, 59), (Y3, 54)], ids=lambda item: getattr(item, "label", None))
def test_the_named_items_never_change_fcf(year, fcf):
    assumptions = assumptions_of(year)
    with_items = outputs_of(snapshot_of(year), assumptions)
    altered = anchors_of(year, without=STATABLE, reported_operating_cash_flow=1000)
    without = outputs_of(snapshot_of(year, anchors=[*altered, dividends_row(year, 500)]), assumptions)
    assert with_items["fcf"] == without["fcf"] == fcf
    # The residuals, the codes and the status are outputs and do change; no calculated figure does.
    assert {name: value for name, value in with_items.items() if name not in CHECKED} == {
        name: value for name, value in without.items() if name not in CHECKED}
    assert with_items["validation_status"] == 1 and without["validation_status"] == 0


def test_nothing_absorbs_a_residual_and_the_terms_reproduce_it():
    result = compared(Y2, anchors=anchors_of(Y2, reported_operating_cash_flow=120))
    assert (result.residual, result.code) == (18, FAIL)
    assert sum(term.place * term.value for term in result.terms) == result.residual
    assert {term.name for term in result.terms} == {*NAMED, DERIVED}


# The named items


def test_a_finance_cost_beyond_the_band_fails_while_the_report_is_said_to_print_none():
    # The issuer adds back a finance cost of 12, so it reports 89 where the method derives 77.
    anchors = anchors_of(Y1, reported_operating_cash_flow=89, finance_cost_added_back=12)
    assert (compared(Y1, anchors=anchors).residual, compared(Y1, anchors=anchors).code) == (0, PASS)
    without = compared(Y1, anchors=[row for row in anchors if name_of(row) != FINANCE_COST],
                       assumptions=stating(Y1, FINANCE_COST))
    # Fifteen rounded figures allow 7.5, and the unexplained 12 is not rounding.
    assert (without.residual, without.figures, without.code) == (12, 15, FAIL)


def test_dividends_received_classified_in_investing_tie_once_they_are_added():
    # Dividends of 9 are in net income and the issuer shows them in investing: it reports 90, not 99.
    anchors = anchors_of(Y3, reported_operating_cash_flow=90)
    without = compared(Y3, anchors=anchors)
    assert (without.residual, without.figures, without.code) == (-9, 17, FAIL)
    result = compared(Y3, anchors=[*anchors, dividends_row(Y3, 9)])
    assert (result.residual, result.figures, result.code) == (0, 18, PASS)
    assert result.without_named_items == -7
    assert term_of(result, DIVIDENDS).record_ids == ("anchor.dividends_received_investing@annual.2025-12-31.2025-12-31",)


@pytest.mark.parametrize(("name", "printed", "residual"), [
    (REPORTED, -80, -160), (FINANCE_COST, -3, 6), (TAX_EXPENSE, -18, 36), (TAXES_PAID, 18, -36),
])
def test_each_term_with_its_sign_turned_moves_the_residual_as_the_identity_says(name, printed, residual):
    # 80 - 77 - 3 - 18 - (-18) + 0 = 0 in the example's first year.
    assert compared(Y1, anchors=anchors_of(Y1, **{name: printed})).residual == residual


def test_the_derived_figure_and_the_dividends_enter_with_their_own_direction():
    assert compared(Y1, derived=-77).residual == 154
    assert compared(Y1, derived=70).residual == 7
    assert compared(Y1, anchors=[*anchors_of(Y1), dividends_row(Y1, 5)]).residual == 5


def test_a_tax_payment_above_the_expense_is_explained_by_the_two_tax_items():
    # Year three expenses 22 of current tax and pays 24, so the issuer's figure is lower by 2.
    result = compared(Y3)
    assert (term_of(result, TAX_EXPENSE).value, term_of(result, TAXES_PAID).value) == (22, -24)
    paid_as_expensed = compared(Y3, anchors=anchors_of(Y3, income_taxes_paid=-22))
    assert (paid_as_expensed.residual, paid_as_expensed.code) == (-2, WITHIN_ROUNDING)


# The band of the comparison


@pytest.mark.parametrize("sign", [1, -1])
def test_the_band_counts_every_rounded_figure_of_the_identity(sign):
    # Sixteen figures in the example's first year: one unit passes and 0.5 x 16 x 1 = 8 is within rounding.
    def judged(gap):
        result = compared(Y1, anchors=anchors_of(Y1, reported_operating_cash_flow=80 + sign * D(gap)))
        assert (result.residual, result.figures) == (sign * D(gap), 16)
        return result.code

    assert [judged(gap) for gap in ("1", "1.000001", "8", "8.000001")] == [PASS, WITHIN_ROUNDING, WITHIN_ROUNDING, FAIL]


def test_an_item_stated_absent_is_no_rounded_figure_and_narrows_the_band():
    # Without the two tax items, which cancel in year one, fourteen figures allow 7.
    def judged(reported):
        anchors = anchors_of(Y1, without=(TAX_EXPENSE, TAXES_PAID), reported_operating_cash_flow=reported)
        result = compared(Y1, anchors=anchors, assumptions=stating(Y1, TAX_EXPENSE, TAXES_PAID))
        assert result.figures == 14
        return result.code

    assert [judged(reported) for reported in (87, "87.000001")] == [WITHIN_ROUNDING, FAIL]


def test_every_supplied_figure_behind_the_derived_side_is_counted_and_investment_is_not():
    # Cash paid to settle awards enters derived operating cash flow; capex and lease principal come after it.
    assumptions = stating(Y1, without=("stock_compensation_cash_paid",))
    result = compared(Y1, lines=lines_of(Y1, stock_compensation_cash_paid=-2), assumptions=assumptions)
    assert (term_of(result, DERIVED).value, result.figures, result.residual) == (75, 17, 2)


@pytest.mark.parametrize("year", data.ACTUAL_YEARS, ids=lambda year: year.label)
def test_the_counted_lines_are_exactly_the_lines_the_derived_figure_is_built_from(year):
    snapshot, assumptions = snapshot_of(year), assumptions_of(year)
    counted = report_ocf_comparison.lines_of_derived(read_year(snapshot, assumptions).lines)
    assert sum(line.cash_effect for line in counted) == outputs_of(snapshot, assumptions)[DERIVED]
    assert not {"capex_ppe", "capex_intangibles", "lease_principal", "net_income_nci"} & {line.name for line in counted}
    assert sum(len(line.record_ids) for line in counted) + 4 == EXAMPLE[year.label][1]


# A named item that is not labelled as typed from the issuer's report (decision 79)


@pytest.mark.parametrize("name", REQUIRED)
def test_a_required_item_under_a_provider_label_is_not_read_and_the_comparison_is_not_judged(name):
    anchors = with_item(anchors_of(Y1), name, lambda row: changed(row, capture="provider_api", category="provider"))
    result = compared(Y1, anchors=anchors)
    assert (result.residual, result.code) == (None, None)
    assert f"Anchor figure '{name}' has no anchor" in result.reason


def test_dividends_under_a_provider_label_are_not_read_and_the_line_checks_keep_the_year_from_tying():
    # Year one misses by 5 without the dividends; the provider's figure must not close the gap.
    dividends = changed(dividends_row(Y1, 5), capture="provider_api", category="provider")
    anchors = [*anchors_of(Y1, reported_operating_cash_flow=75), dividends]
    snapshot, assumptions = snapshot_of(Y1, anchors=anchors), assumptions_of(Y1)
    reading = read_year(snapshot, assumptions)
    result = compare_operating_cash_flow(D(77), reading, snapshot, assumptions)
    assert (term_of(result, DIVIDENDS).value, term_of(result, DIVIDENDS).record_ids, result.residual) == (0, (), -5)
    checks = check_lines(reading, snapshot, assumptions)
    assert checks.faults == (f"Anchors that are not labelled 'issuer_report' are not read: {dividends.record_id}",)
    assert not checks_tie(checks, result)


# An anchor that is not the report's figure of its item


def another_report(row):
    return changed(row, metric_id=row.metric_id.replace("annual.2023-12-31", "half_year.2023-06-30"))


DEFECTS = {
    "kind": (lambda row: changed(row, context={"basis": "profit"}), "is declared as 'profit' and its kind is"),
    "currency": (lambda row: changed(row, context={"currency": "XXX"}), "is in XXX and the year's lines in XTS"),
    "unit": (lambda row: changed(row, context={"unit": "shares", "currency": None}),
             "is in shares and the year's lines in XTS"),
    "scale": (lambda row: rescaled(row, 3), "is at scale 3 and the rounding unit at scale 6"),
    "fiscal period": (lambda row: changed(row, context={"fiscal_period": "FY2022"}), "states another period"),
    "frequency": (lambda row: changed(row, context={"frequency": "half_year"}), "states another period"),
    "period start": (lambda row: changed(row, context={"period_start": date(2023, 7, 1)}), "states another period"),
    "period end": (lambda row: changed(row, context={"period_end": date(2024, 1, 1)}), "states another period"),
    "stock": (lambda row: changed(row, context={"quantity": "stock", "period_start": None}), "states another period"),
    "observation date": (lambda row: changed(row, observation_date=date(2023, 6, 30)), "states another period"),
}


@pytest.mark.parametrize("name", NAMED)
@pytest.mark.parametrize("defect", DEFECTS)
def test_an_anchor_that_is_not_the_report_s_figure_of_its_item_leaves_the_comparison_unjudged(name, defect):
    change, wording = DEFECTS[defect]
    result = compared(Y1, anchors=with_item([*anchors_of(Y1), dividends_row(Y1, 0)], name, change))
    assert (result.residual, result.without_named_items, result.code, result.terms) == (None, None, None, ())
    assert result.reason.startswith(NOT_JUDGED) and f"'{name}'" in result.reason and wording in result.reason


@pytest.mark.parametrize("name", NAMED)
def test_two_anchors_of_one_item_leave_the_comparison_unjudged(name):
    rows = [*anchors_of(Y1), dividends_row(Y1, 0)]
    second = changed(next(row for row in rows if name_of(row) == name), published_at="2024-03-01T00:00:00Z",
                     record_id=f"anchor.{name}.second")
    result = compared(Y1, anchors=[*rows, second])
    assert (result.residual, result.code) == (None, None)
    assert result.reason == (f"{NOT_JUDGED}Anchor figure '{name}' has 2 anchors where one is expected: "
                             f"anchor.{name}.second, anchor.{name}@annual.2023-12-31.2023-12-31")


def test_negative_dividends_received_are_not_flipped_and_leave_the_comparison_unjudged():
    result = compared(Y1, anchors=[*anchors_of(Y1), dividends_row(Y1, -5)])
    assert (result.residual, result.code) == (None, None)
    assert result.reason == (f"{NOT_JUDGED}Anchor of '{DIVIDENDS}' is -5 and this flow is never negative; "
                             "the sign is not flipped")


@pytest.mark.parametrize("name", REQUIRED)
@pytest.mark.parametrize("elsewhere", [foreign, another_report], ids=["another issuer", "another report"])
def test_an_item_anchored_only_for_another_issuer_or_report_has_no_anchor(name, elsewhere):
    result = compared(Y1, anchors=with_item(anchors_of(Y1), name, elsewhere))
    assert (result.residual, result.code) == (None, None)
    assert result.reason.startswith(f"{NOT_JUDGED}Anchor figure '{name}' has no anchor")


@pytest.mark.parametrize("elsewhere", [foreign, another_report], ids=["another issuer", "another report"])
def test_dividends_of_another_issuer_or_report_never_enter_the_comparison(elsewhere):
    anchors = [*anchors_of(Y1), elsewhere(dividends_row(Y1, 5))]
    result = compared(Y1, anchors=anchors)
    assert (result.residual, term_of(result, DIVIDENDS).value, term_of(result, DIVIDENDS).record_ids) == (0, 0, ())
    if elsewhere is foreign:
        # The year still does not tie: the row is named in the fault of the line checks (decision 73).
        snapshot, assumptions = snapshot_of(Y1, anchors=anchors), assumptions_of(Y1)
        checks = check_lines(read_year(snapshot, assumptions), snapshot, assumptions)
        assert checks.faults and not checks_tie(checks, result)


def test_every_defective_item_is_named_and_not_only_the_first():
    anchors = with_item(anchors_of(Y1, without=(TAXES_PAID,)), FINANCE_COST, DEFECTS["kind"][0])
    reason = compared(Y1, anchors=anchors).reason
    assert f"'{FINANCE_COST}' is declared as 'profit'" in reason
    assert f"Anchor figure '{TAXES_PAID}' has no anchor and no statement that the report prints none" in reason


# Stated absence (decisions 46, 74 and 75)


@pytest.mark.parametrize(("name", "residual"), [(FINANCE_COST, 3), (TAX_EXPENSE, 18), (TAXES_PAID, -18)])
def test_an_item_the_report_is_stated_not_to_print_counts_as_zero(name, residual):
    result = compared(Y1, anchors=anchors_of(Y1, without=(name,)), assumptions=stating(Y1, name))
    assert (result.residual, result.figures, result.reason) == (residual, 15, None)
    assert (term_of(result, name).value, term_of(result, name).record_ids) == (0, ())


@pytest.mark.parametrize("name", REQUIRED)
def test_an_item_that_is_simply_missing_is_never_zero(name):
    result = compared(Y1, anchors=anchors_of(Y1, without=(name,)))
    assert (result.residual, result.without_named_items, result.code) == (None, None, None)
    assert result.reason.startswith(f"{NOT_JUDGED}Anchor figure '{name}' has no anchor")


@pytest.mark.parametrize("change", [{"version": "annual.2024-12-31"}, {"value": False}],
                         ids=["another report", "stated false"])
def test_a_statement_about_another_report_or_with_the_value_false_is_no_stated_absence(change):
    document = stating(Y1, TAXES_PAID).model_dump()
    document["version"] = change.get("version", document["version"])
    document["assumptions"][-1]["value"] = change.get("value", True)
    # A statement about another report withholds the year, so the derived figure is given here.
    result = compared(Y1, derived=77, anchors=anchors_of(Y1, without=(TAXES_PAID,)),
                      assumptions=AssumptionSet.model_validate(document))
    assert result.code is None and f"'{TAXES_PAID}' has no anchor" in result.reason


def test_reported_operating_cash_flow_stated_absent_is_still_missing():
    result = compared(Y1, anchors=anchors_of(Y1, without=(REPORTED,)), assumptions=stating(Y1, REPORTED))
    assert result.code is None
    assert result.reason == f"{NOT_JUDGED}Anchor figure '{REPORTED}' has no anchor"


@pytest.mark.parametrize("name", STATABLE)
def test_an_item_both_anchored_and_stated_absent_is_read_from_its_anchor_and_the_year_does_not_tie(name):
    snapshot, assumptions = snapshot_of(Y1), stating(Y1, name)
    reading = read_year(snapshot, assumptions)
    result = compare_operating_cash_flow(D(77), reading, snapshot, assumptions)
    # The figure typed from the report is not replaced by zero: that would hide a real item.
    assert (result.residual, result.figures, result.code) == (0, 16, PASS)
    assert term_of(result, name).record_ids
    checks = check_lines(reading, snapshot, assumptions)
    assert any(f"'{name}' has both an anchor and the statement" in fault for fault in checks.faults)
    assert not checks_tie(checks, result)


def test_a_statement_of_absence_for_dividends_changes_nothing():
    anchors = [*anchors_of(Y1), dividends_row(Y1, 5)]
    assert compared(Y1, anchors=anchors, assumptions=stating(Y1, DIVIDENDS)).residual == 5
    assert compared(Y1, assumptions=stating(Y1, DIVIDENDS)).residual == 0


# Units and scales


def test_anchors_in_millions_are_compared_exactly_with_a_year_supplied_in_units():
    lines = [rescaled(row, 0) for row in lines_of(Y1)]
    result = compared(Y1, lines=lines)
    assert term_of(result, DERIVED).value == 77000000 and term_of(result, REPORTED).value == 80
    assert (result.residual, result.without_named_items, result.code) == (0, 3000000, PASS)
    # The residual is stated at the year's scale and judged in the report's unit of one million.
    result = compared(Y1, lines=lines, derived="76000000")
    assert (result.residual, result.code) == (1000000, PASS)
    result = compared(Y1, lines=lines, derived="75999999.99")
    assert (result.residual, result.code) == (D("1000000.01"), WITHIN_ROUNDING)
    result = compared(Y1, lines=lines, derived="68999999.99")
    assert (result.residual, result.code) == (D("8000000.01"), FAIL)


def test_anchors_in_thousands_narrow_the_band_for_a_year_supplied_in_millions():
    anchors = [rescaled(row, 3) if name_of(row) != "rounding_unit" else changed(row, context={"scale": 3})
               for row in anchors_of(Y1)]
    assert (compared(Y1, anchors=anchors).residual, compared(Y1, anchors=anchors).code) == (0, PASS)
    result = compared(Y1, anchors=anchors, derived="76.992")
    assert (result.residual, result.code) == (D("0.008"), WITHIN_ROUNDING)
    assert compared(Y1, anchors=anchors, derived="76.9919").code == FAIL


def test_without_a_rounding_unit_the_residual_is_stated_and_not_judged():
    result = compared(Y1, anchors=anchors_of(Y1, without=("rounding_unit",), reported_operating_cash_flow=85))
    assert (result.residual, result.without_named_items, result.code) == (5, 8, None)
    assert result.reason == f"{NOT_JUDGED}the anchors state no usable rounding unit"
    two = [*anchors_of(Y1), changed(next(row for row in anchors_of(Y1) if name_of(row) == "rounding_unit"),
                                    published_at="2024-03-01T00:00:00Z", record_id="anchor.rounding_unit.second")]
    assert (compared(Y1, anchors=two).residual, compared(Y1, anchors=two).code) == (0, None)


# The year as a whole


def test_the_report_checks_of_a_year_tie_only_when_the_lines_and_the_comparison_tie():
    def tied(**given):
        snapshot = snapshot_of(Y1, lines=given.get("lines"), anchors=given.get("anchors"))
        assumptions = assumptions_of(Y1)
        reading = read_year(snapshot, assumptions)
        derived = outputs_of(snapshot, assumptions)[DERIVED]
        return checks_tie(check_lines(reading, snapshot, assumptions),
                          compare_operating_cash_flow(derived, reading, snapshot, assumptions))

    assert tied()
    assert tied(anchors=anchors_of(Y1, reported_operating_cash_flow=88))
    assert not tied(anchors=anchors_of(Y1, reported_operating_cash_flow=89))
    # Every line ties, and the comparison has no code.
    assert not tied(anchors=with_item(anchors_of(Y1), FINANCE_COST, DEFECTS["kind"][0]))
    # The comparison ties, and one line does not.
    assert not tied(anchors=anchors_of(Y1, capex_ppe=-34))


def test_a_comparison_without_a_code_or_with_another_code_never_ties():
    snapshot, assumptions = snapshot_of(Y1), assumptions_of(Y1)
    reading = read_year(snapshot, assumptions)
    checks = check_lines(reading, snapshot, assumptions)
    assert lines_tie(checks)
    comparison = compare_operating_cash_flow(D(77), reading, snapshot, assumptions)
    for code in (None, FAIL, 3, True, D("NaN")):
        assert not checks_tie(checks, report_ocf_comparison.OcfComparison(
            comparison.residual, comparison.without_named_items, code, comparison.figures, comparison.terms, None))


def test_the_comparison_does_not_depend_on_the_order_of_the_rows():
    second = changed(dividends_row(Y3, 4), published_at="2026-03-01T00:00:00Z",
                     record_id="anchor.dividends_received_investing.second")
    for anchors in (None, [*anchors_of(Y3), dividends_row(Y3, 4)], [*anchors_of(Y3), dividends_row(Y3, 4), second],
                    with_item(anchors_of(Y3, without=(TAXES_PAID,)), REPORTED, DEFECTS["scale"][0])):
        assert compared(Y3, anchors=anchors, derived=97, reverse=True) == compared(Y3, anchors=anchors, derived=97)


def test_a_year_that_could_not_be_read_is_not_compared_and_raises_nothing():
    snapshot, assumptions = snapshot_of(Y1, lines=[]), assumptions_of(Y1)
    reading = read_year(snapshot, assumptions)
    assert reading.faults and not reading.lines
    result = compare_operating_cash_flow(D(77), reading, snapshot, assumptions)
    assert (result.residual, result.code, result.figures, result.terms) == (None, None, None, ())
    assert result.reason == f"{NOT_JUDGED}the year's lines could not be read"


def test_a_year_the_reading_withholds_never_ties_whatever_the_comparison_says():
    # The method gives such a year no derived figure; a figure passed in all the same decides nothing.
    snapshot, assumptions = snapshot_of(Y1, lines=[foreign(row) for row in lines_of(Y1)]), assumptions_of(Y1)
    reading = read_year(snapshot, assumptions)
    assert reading.faults and outputs_of(snapshot, assumptions)[DERIVED] is None
    result = compare_operating_cash_flow(D(77), reading, snapshot, assumptions)
    assert not checks_tie(check_lines(reading, snapshot, assumptions), result)


def test_a_year_without_anchors_has_no_comparison():
    result = compared(Y1, anchors=[])
    assert (result.residual, result.code) == (None, None)
    assert all(f"'{name}' has no anchor" in result.reason for name in REQUIRED)


# The modules


def test_the_comparison_module_imports_neither_the_checks_nor_the_verification_package_nor_the_parser():
    tree = ast.parse(Path(report_ocf_comparison.__file__).read_text(encoding="utf-8"))
    imported = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            imported += [f"{'.' * node.level}{node.module or ''}.{alias.name}" for alias in node.names]
    assert imported, "the module imports its contracts and the reading of the lines"
    assert not [name for name in imported
                if "verification" in name or "anchor_file" in name or "report_checks" in name]
    assert not [name for name in imported if name.startswith(".annual_fcf.")]


def test_the_record_and_the_item_names_are_one_in_both_modules():
    assert checks_module.OcfComparison is report_ocf_comparison.OcfComparison
    assert checks_module.STATABLE_ITEMS is report_ocf_comparison.STATABLE_ITEMS == STATABLE
    assert checks_module.REPORTED_OPERATING_CASH_FLOW == REPORTED


# A year without a derived figure, the example's failing year, and the year's period


def test_a_withheld_year_without_a_derived_figure_is_not_compared_and_raises_nothing():
    snapshot, assumptions = snapshot_of(Y1, lines=lines_of(Y1, capex_ppe=30)), assumptions_of(Y1)
    reading = read_year(snapshot, assumptions)
    assert reading.faults and "net_income" in reading.lines
    assert outputs_of(snapshot, assumptions)[DERIVED] is None
    result = compare_operating_cash_flow(None, reading, snapshot, assumptions)
    assert (result.residual, result.without_named_items, result.code, result.terms) == (None, None, None, ())
    assert result.reason == f"{NOT_JUDGED}the year has no derived operating cash flow"
    assert not checks_tie(check_lines(reading, snapshot, assumptions), result)


@pytest.mark.parametrize("derived", ["NaN", "sNaN", "Infinity", "-Infinity"])
def test_a_derived_figure_that_is_no_number_is_not_compared_and_raises_nothing(derived):
    snapshot, assumptions = snapshot_of(Y1), assumptions_of(Y1)
    reading = read_year(snapshot, assumptions)
    result = compare_operating_cash_flow(D(derived), reading, snapshot, assumptions)
    assert (result.residual, result.without_named_items, result.code, result.terms) == (None, None, None, ())
    assert result.reason == f"{NOT_JUDGED}the derived operating cash flow is no finite amount"
    assert not checks_tie(check_lines(reading, snapshot, assumptions), result)


def test_the_example_s_year_without_its_acquisition_note_misses_by_twelve_and_keeps_its_fcf_of_47():
    lines = [row for row in lines_of(Y2) if name_of(row) != "owc_movement_acquired"]
    snapshot = snapshot_of(Y2, lines=lines, anchors=anchors_of(Y2, without=("owc_movement_acquired",)))
    assumptions = stating(Y2, "owc_movement_acquired")
    reading = read_year(snapshot, assumptions)
    outputs = outputs_of(snapshot, assumptions)
    result = compare_operating_cash_flow(outputs[DERIVED], reading, snapshot, assumptions)
    # Every line matches its anchor; 17 rounded figures allow 8.5 and the year misses by 12.
    checks = check_lines(reading, snapshot, assumptions)
    assert lines_tie(checks) and not checks_tie(checks, result)
    assert (result.residual, result.figures, result.code, outputs["fcf"]) == (12, 17, FAIL, 47)


@pytest.mark.parametrize("reverse", [False, True])
def test_the_year_s_period_is_that_of_its_own_net_income_row_and_not_of_a_version_kept_apart(reverse):
    # A later half-year report restates the year's flows without its opening balances, so its rows
    # are kept apart. They state another report type, and their record IDs sort before and after
    # the chosen report's rows.
    later = tables.Report(kind="half_year", period_end=date(2026, 6, 30), title="Synthetic half-year report")
    apart = tables.house_line_rows(IDENTITY, Y1, report=later, restated={"acquisitions": D(-7)}, opening=False)
    assert {row.context.frequency for row in apart} == {"half_year"}
    snapshot = snapshot_of(Y1, lines=[*lines_of(Y1), *apart], reverse=reverse)
    assumptions = assumptions_of(Y1)
    reading = read_year(snapshot, assumptions)
    assert not reading.faults and reading.report_id == "annual.2023-12-31" and reading.other_versions
    result = compare_operating_cash_flow(D(77), reading, snapshot, assumptions)
    assert (result.residual, result.figures, result.code, result.reason) == (0, 16, PASS, None)
    # The named items are held to that period: an anchor of the other report type is not the year's.
    halved = with_item(anchors_of(Y1), FINANCE_COST, DEFECTS["frequency"][0])
    snapshot = snapshot_of(Y1, lines=[*lines_of(Y1), *apart], anchors=halved, reverse=reverse)
    result = compare_operating_cash_flow(D(77), reading, snapshot, assumptions)
    assert result.code is None and "FY2023 half_year flow" in result.reason and "not FY2023 annual flow" in result.reason


@pytest.mark.parametrize("name", NAMED)
def test_an_anchor_without_a_value_in_a_table_declared_nullable_leaves_the_comparison_unjudged(name):
    document = snapshot_of(Y1, anchors=[*anchors_of(Y1), dividends_row(Y1, 0)]).model_dump()
    for table in document["tables"]:
        if table["table_id"] == "anchors":
            table["nullable"] = True
            for row in table["rows"]:
                if row["metric_id"].partition("@")[0] == name:
                    row["value"] = None
    snapshot, assumptions = InputSnapshotV2.model_validate(document), assumptions_of(Y1)
    result = compare_operating_cash_flow(D(77), read_year(snapshot, assumptions), snapshot, assumptions)
    assert (result.residual, result.code, result.terms) == (None, None, ())
    assert result.reason == f"{NOT_JUDGED}Anchor of '{name}' has no value"
