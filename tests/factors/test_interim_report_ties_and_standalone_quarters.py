"""Interim reports tie to the issuer's cumulative figures, and only results that use interim periods need them.

A result built from interim periods, such as a trailing twelve months built from quarters, ties
to the year-to-date figures of the issuer's interim reports. Each report states its basis in the
interval of its figure: reports that start together are cumulative, and their standalone periods
are the differences; reports that follow one another state standalone periods, and their sum is
judged against a cumulative figure within the rounding band. The basis is never read off the
amounts. A gap, an overlap and reports on different bases are rejected with a reason that names
the reports. A quarter published without a cash-flow statement has no cash-flow anchors, which
is no figure and no fault.

A fiscal year is validated by its annual report anchors alone (decision 14): the annual FCF
method returns the same outputs with and without interim anchors.

Interim anchor rows come from the anchor parser, as input-mapping.md states them; the annual
tables come from the shared builder.
"""

import ast
from datetime import UTC, date, datetime
from decimal import Decimal as D
from pathlib import Path

import pytest
import qopenbb_data.modeling.models.issuer.interim_ties as ties_module
from fixtures import issuer_example_data as data
from fixtures import issuer_example_tables as tables
from qopenbb_data.modeling.contracts.v2 import ModelRunV2, OutputResultV2
from qopenbb_data.modeling.models.issuer.anchor_file import parse_anchor_file
from qopenbb_data.modeling.models.issuer.annual_fcf import OUTPUT_IDS, AnnualFcf
from qopenbb_data.modeling.models.issuer.annual_fcf_status import RULE_INPUTS, RULE_OUTPUTS, STATUS_RULE, status_outcome
from qopenbb_data.modeling.models.issuer.interim_ties import (
    CUMULATIVE,
    STANDALONE,
    StandalonePeriod,
    interim_tie_holds,
    tie_interim_reports,
)
from qopenbb_data.modeling.models.issuer.report_checks import FAIL, PASS, WITHIN_ROUNDING
from qopenbb_data.modeling.models.protocol_v2 import CandidateResultV2
from qopenbb_data.modeling.validation.lifecycle import evaluate_run
from qopenbb_data.modeling.validation.rules import Rule
from test_report_line_checks_and_rounding_band import anchors_of, assumptions_of, changed, name_of, snapshot_of

IDENTITY = tables.EXAMPLE_IDENTITY
ISSUER = IDENTITY.entity_id
Y3 = data.ACTUAL_YEARS[-1]
NET_INCOME, OCF = "net_income", "reported_operating_cash_flow"
JAN1, APR1, JUL1, OCT1 = date(2025, 1, 1), date(2025, 4, 1), date(2025, 7, 1), date(2025, 10, 1)
MAR31, JUN30, SEP30, DEC31 = date(2025, 3, 31), date(2025, 6, 30), date(2025, 9, 30), date(2025, 12, 31)
Q1, H1, NINE_MONTHS = "quarterly.2025-03-31", "half_year.2025-06-30", "quarterly.2025-09-30"
SECOND_QUARTER, FOURTH_QUARTER, ANNUAL = "quarterly.2025-06-30", "quarterly.2025-12-31", "annual.2025-12-31"


def report(kind, start, end, *, unit="XTS million", **figures):
    """The anchor rows of one interim report as the parser states them; a figure's interval is the report's."""
    text = f'rounding_unit = "{unit}"\n' + "".join(
        f'[[figure]]\nname = "{name}"\nvalue = "{value}"\nunit = "{unit}"\nreport = "Synthetic interim report"\n'
        f"page = 3\n" for name, value in figures.items())
    return list(parse_anchor_file(text, entity_id=ISSUER, fiscal_period=Y3.label, period_start=start, period_end=end,
                                  report_type=kind))


def cumulative_reports(first="14", half="29", nine="44"):
    """The example's first-quarter, half-year and nine-month reports, each cumulative from the year start."""
    return [*report("quarterly", JAN1, MAR31, net_income=first), *report("half_year", JAN1, JUN30, net_income=half),
            *report("quarterly", JAN1, SEP30, net_income=nine)]


def standalone_quarters(first="14", second="15"):
    """A first and a second quarter that each state their own three months."""
    return [*report("quarterly", JAN1, MAR31, net_income=first), *report("quarterly", APR1, JUN30, net_income=second)]


def figure_of(rows, report_id, name=NET_INCOME):
    (row,) = [row for row in rows if row.metric_id == f"{name}@{report_id}"]
    return row


def replaced(rows, old, *new):
    return [*(row for row in rows if row is not old), *new]


def amounts(tie):
    return [period.amount for period in tie.periods]


def assert_rejected(tie, *named):
    """The tie is refused with one reason that names every given text, and derives nothing."""
    assert any(all(text in fault for text in named) for fault in tie.faults), tie.faults
    assert (tie.periods, tie.total, tie.residual, tie.code) == ((), None, None, None)
    assert not interim_tie_holds(tie)


# The example


def test_the_first_quarter_and_half_year_pair_ties_and_the_standalone_second_quarter_is_15():
    rows = cumulative_reports()
    tie = tie_interim_reports(rows, ISSUER, NET_INCOME, [Q1, H1])
    assert tie.basis == CUMULATIVE
    assert tie.periods == (StandalonePeriod(JAN1, MAR31, D(14), (Q1,)), StandalonePeriod(APR1, JUN30, D(15), (Q1, H1)))
    assert (tie.total_report, tie.total, tie.residual, tie.code) == (H1, D(29), D(0), PASS)
    assert (tie.figure, tie.currency, tie.scale, tie.no_figure, tie.faults) == (NET_INCOME, "XTS", 6, (), ())
    assert interim_tie_holds(tie)


def test_three_cumulative_reports_and_the_annual_report_give_the_four_quarters_whatever_the_order():
    rows = [*cumulative_reports(), *anchors_of(Y3)]
    tie = tie_interim_reports(rows[::-1], ISSUER, NET_INCOME, [NINE_MONTHS, ANNUAL, Q1, H1])
    assert tie.basis == CUMULATIVE
    assert amounts(tie) == [D(14), D(15), D(15), D(16)]
    assert [(period.period_start, period.period_end) for period in tie.periods] == [
        (JAN1, MAR31), (APR1, JUN30), (JUL1, SEP30), (OCT1, DEC31)]
    assert [period.report_ids for period in tie.periods] == [(Q1,), (Q1, H1), (H1, NINE_MONTHS), (NINE_MONTHS, ANNUAL)]
    assert (tie.total_report, tie.total, tie.residual, tie.code) == (ANNUAL, D(60), D(0), PASS)
    assert interim_tie_holds(tie)


def test_the_result_does_not_depend_on_the_order_of_the_rows_or_of_the_report_names():
    rows = [*cumulative_reports(), *anchors_of(Y3)]
    expected = tie_interim_reports(rows, ISSUER, NET_INCOME, [Q1, H1, NINE_MONTHS, ANNUAL])
    assert tie_interim_reports(rows[::-1], ISSUER, NET_INCOME, [ANNUAL, H1, Q1, NINE_MONTHS, H1]) == expected
    assert tie_interim_reports(iter(sorted(rows, key=lambda row: row.value or 0)), ISSUER, NET_INCOME,
                               (H1, ANNUAL, NINE_MONTHS, Q1)) == expected


# Standalone reports and the band


def test_standalone_quarters_are_summed_to_the_cumulative_figure_of_the_half_year():
    rows = [*standalone_quarters(), *report("half_year", JAN1, JUN30, net_income="29")]
    tie = tie_interim_reports(rows, ISSUER, NET_INCOME, [SECOND_QUARTER, Q1], total=H1)
    assert tie.basis == STANDALONE
    assert tie.periods == (StandalonePeriod(JAN1, MAR31, D(14), (Q1,)),
                           StandalonePeriod(APR1, JUN30, D(15), (SECOND_QUARTER,)))
    assert (tie.total_report, tie.total, tie.residual, tie.code) == (H1, D(29), D(0), PASS)
    assert interim_tie_holds(tie)


@pytest.mark.parametrize(("half_year", "residual", "code"), [
    # Two quarters and the total are three rounded figures: within rounding up to 0.5 x 3 x u = 1.5 u.
    ("30", "-1", PASS), ("28", "1", PASS), ("30.000001", "-1.000001", WITHIN_ROUNDING),
    ("30.5", "-1.5", WITHIN_ROUNDING), ("27.5", "1.5", WITHIN_ROUNDING),
    ("30.500001", "-1.500001", FAIL), ("27.499999", "1.500001", FAIL),
])
def test_a_sum_of_rounded_quarters_is_judged_in_the_band_of_its_figures(half_year, residual, code):
    rows = [*standalone_quarters(), *report("half_year", JAN1, JUN30, net_income=half_year)]
    tie = tie_interim_reports(rows, ISSUER, NET_INCOME, [Q1, SECOND_QUARTER], total=H1)
    # The residual is the sum of the standalone periods less the cumulative figure.
    assert (tie.residual, tie.code, tie.faults) == (D(residual), code, ())
    assert amounts(tie) == [D(14), D(15)]
    assert interim_tie_holds(tie) is (code != FAIL)


@pytest.mark.parametrize(("annual", "code"), [("61", PASS), ("62.5", WITHIN_ROUNDING), ("62.500001", FAIL)])
def test_four_standalone_quarters_and_the_annual_figure_are_five_rounded_figures(annual, code):
    quarters = [*standalone_quarters("15", "15"), *report("quarterly", JUL1, SEP30, net_income="15"),
                *report("quarterly", OCT1, DEC31, net_income="15")]
    rows = [*quarters, *anchors_of(Y3, net_income=annual)]
    tie = tie_interim_reports(rows, ISSUER, NET_INCOME, [Q1, SECOND_QUARTER, NINE_MONTHS, FOURTH_QUARTER], total=ANNUAL)
    assert (tie.basis, tie.total, tie.residual, tie.code) == (STANDALONE, D(annual), D(60) - D(annual), code)


def test_standalone_reports_without_a_cumulative_figure_are_not_tied():
    tie = tie_interim_reports(standalone_quarters(), ISSUER, NET_INCOME, [Q1, SECOND_QUARTER])
    assert (tie.basis, amounts(tie)) == (STANDALONE, [D(14), D(15)])
    assert (tie.total_report, tie.total, tie.residual, tie.code, tie.faults) == (None, None, None, None, ())
    assert not interim_tie_holds(tie)


def test_one_report_alone_states_its_period_and_no_basis():
    tie = tie_interim_reports(cumulative_reports(), ISSUER, NET_INCOME, [H1])
    assert (tie.basis, tie.periods) == (None, (StandalonePeriod(JAN1, JUN30, D(29), (H1,)),))
    assert (tie.code, tie.faults) == (None, ())
    assert not interim_tie_holds(tie)


# The basis is stated, never inferred


def test_the_basis_is_the_one_the_reports_state_and_is_never_read_off_the_amounts():
    # A second quarter that states its own three months stays standalone though 29 looks cumulative.
    standalone = tie_interim_reports(standalone_quarters("14", "29"), ISSUER, NET_INCOME, [Q1, SECOND_QUARTER])
    assert (standalone.basis, amounts(standalone)) == (STANDALONE, [D(14), D(29)])
    # A half-year that states the six months stays cumulative though 15 looks like one quarter.
    cumulative = tie_interim_reports(cumulative_reports(half="15"), ISSUER, NET_INCOME, [Q1, H1])
    assert (cumulative.basis, amounts(cumulative), cumulative.total) == (CUMULATIVE, [D(14), D(1)], D(15))


def test_a_gap_between_two_reports_is_rejected_with_both_named():
    rows = [*report("quarterly", JAN1, MAR31, net_income="14"), *report("quarterly", JUL1, SEP30, net_income="15")]
    tie = tie_interim_reports(rows, ISSUER, NET_INCOME, [NINE_MONTHS, Q1])
    assert_rejected(tie, "gap", Q1, NINE_MONTHS, "2025-03-31", "2025-07-01")


def test_an_overlap_of_two_reports_is_rejected_with_both_named():
    rows = [*report("quarterly", JAN1, MAR31, net_income="14"),
            *report("quarterly", date(2025, 3, 1), JUN30, net_income="20")]
    tie = tie_interim_reports(rows, ISSUER, NET_INCOME, [Q1, SECOND_QUARTER])
    assert_rejected(tie, "overlap", Q1, SECOND_QUARTER)


def test_two_reports_that_state_the_same_period_are_rejected():
    rows = [*cumulative_reports(), *report("quarterly", JAN1, JUN30, net_income="29")]
    tie = tie_interim_reports(rows, ISSUER, NET_INCOME, [Q1, H1, SECOND_QUARTER])
    assert_rejected(tie, "same period", H1, SECOND_QUARTER)


def test_a_cumulative_pair_followed_by_a_standalone_quarter_is_rejected_as_different_bases():
    rows = [*report("quarterly", JAN1, MAR31, net_income="14"), *report("half_year", JAN1, JUN30, net_income="29"),
            *report("quarterly", JUL1, SEP30, net_income="15")]
    tie = tie_interim_reports(rows, ISSUER, NET_INCOME, [Q1, H1, NINE_MONTHS])
    assert_rejected(tie, "different bases", Q1, H1, NINE_MONTHS)


@pytest.mark.parametrize(("other", "start", "end", "kind"), [
    (NINE_MONTHS, JAN1, SEP30, "quarterly"),  # a later cumulative report beside a standalone second quarter
    (H1, JAN1, JUN30, "half_year"),  # the half-year beside the standalone quarter it ends with
])
def test_a_standalone_quarter_inside_a_cumulative_report_is_rejected_as_different_bases(other, start, end, kind):
    rows = [*report("quarterly", APR1, JUN30, net_income="15"), *report(kind, start, end, net_income="44")]
    tie = tie_interim_reports(rows, ISSUER, NET_INCOME, [SECOND_QUARTER, other])
    assert_rejected(tie, "different bases", SECOND_QUARTER, other)


def test_a_cumulative_figure_that_does_not_cover_the_reports_is_rejected():
    rows = [*standalone_quarters(), *report("quarterly", JAN1, SEP30, net_income="44")]
    tie = tie_interim_reports(rows, ISSUER, NET_INCOME, [Q1, SECOND_QUARTER], total=NINE_MONTHS)
    assert_rejected(tie, NINE_MONTHS, "2025-01-01 to 2025-09-30", "2025-01-01 to 2025-06-30", Q1, SECOND_QUARTER)


def test_a_gap_of_one_day_and_an_overlap_of_one_day_are_each_rejected_with_both_reports_named():
    first = report("quarterly", JAN1, MAR31, net_income="14")
    gap = [*first, *report("quarterly", date(2025, 4, 2), JUN30, net_income="15")]
    assert_rejected(tie_interim_reports(gap, ISSUER, NET_INCOME, [Q1, SECOND_QUARTER]), "gap", Q1, SECOND_QUARTER)
    overlap = [*first, *report("quarterly", MAR31, JUN30, net_income="15")]
    tie = tie_interim_reports(overlap, ISSUER, NET_INCOME, [Q1, SECOND_QUARTER])
    assert_rejected(tie, "overlap", Q1, SECOND_QUARTER, "both cover 2025-03-31 to 2025-03-31")


# A total is the sum of standalone periods only (decision 82)

NO_STANDALONE_PERIODS = "which are no standalone periods"


def test_one_report_alone_does_not_tie_to_itself_when_it_is_named_as_its_own_total():
    tie = tie_interim_reports(cumulative_reports(), ISSUER, NET_INCOME, [H1], total=H1)
    assert_rejected(tie, NO_STANDALONE_PERIODS, H1, "one report alone states no basis")


@pytest.mark.parametrize("printed", ["29", "30"])
def test_one_report_alone_does_not_tie_to_another_report_of_the_same_interval(printed):
    rows = [*cumulative_reports(), *report("quarterly", JAN1, JUN30, net_income=printed)]
    tie = tie_interim_reports(rows, ISSUER, NET_INCOME, [H1], total=SECOND_QUARTER)
    assert_rejected(tie, NO_STANDALONE_PERIODS, H1, SECOND_QUARTER)


@pytest.mark.parametrize("printed", ["60", "62.5"])
def test_a_cumulative_chain_is_not_judged_against_a_second_full_year_report(printed):
    # Differences of cumulative figures are no rounded figures, so they earn no band against another total.
    rows = [*cumulative_reports(), *anchors_of(Y3), *report("quarterly", JAN1, DEC31, net_income=printed)]
    tie = tie_interim_reports(rows, ISSUER, NET_INCOME, [Q1, H1, NINE_MONTHS, ANNUAL], total=FOURTH_QUARTER)
    assert_rejected(tie, NO_STANDALONE_PERIODS, Q1, H1, NINE_MONTHS, ANNUAL, FOURTH_QUARTER,
                    "cumulative reports tie to the latest of them")


def test_a_cumulative_chain_does_not_take_an_earlier_report_of_its_own_as_the_total():
    rows = [*cumulative_reports(), *anchors_of(Y3)]
    tie = tie_interim_reports(rows, ISSUER, NET_INCOME, [Q1, H1, NINE_MONTHS, ANNUAL], total=NINE_MONTHS)
    assert_rejected(tie, f"Report '{NINE_MONTHS}' is named as the total", NO_STANDALONE_PERIODS, ANNUAL,
                    "cumulative reports tie to the latest of them")
    assert len(tie.faults) == 1


def test_a_cumulative_chain_may_name_its_own_latest_report_as_the_total():
    rows = [*cumulative_reports(), *anchors_of(Y3)]
    names = [Q1, H1, NINE_MONTHS, ANNUAL]
    tie = tie_interim_reports(rows, ISSUER, NET_INCOME, names, total=ANNUAL)
    assert tie == tie_interim_reports(rows, ISSUER, NET_INCOME, names)
    assert interim_tie_holds(tie)


# A row belongs to the report it names


def named_as(row, report_id):
    """The row unchanged apart from the report it claims to come from."""
    old = row.metric_id.partition("@")[2]
    return changed(row, metric_id=row.metric_id.replace(old, report_id), source_record_id=report_id,
                   record_id=row.record_id.replace(old, report_id))


def test_rows_of_another_fiscal_year_under_this_year_s_report_names_do_not_tie():
    earlier = [*report("quarterly", date(2024, 1, 1), date(2024, 3, 31), net_income="14"),
               *report("half_year", date(2024, 1, 1), date(2024, 6, 30), net_income="29")]
    rows = [named_as(row, Q1 if row.context.frequency == "quarterly" else H1) for row in earlier]
    tie = tie_interim_reports(rows, ISSUER, NET_INCOME, [Q1, H1])
    assert_rejected(tie, figure_of(rows, Q1).record_id, Q1, "period end 2024-03-31")
    assert_rejected(tie, figure_of(rows, H1).record_id, H1, "period end 2024-06-30")


def test_rows_named_one_report_late_do_not_tie():
    first = report("quarterly", JAN1, MAR31, net_income="14")
    half = report("half_year", JAN1, JUN30, net_income="29")
    rows = [*(named_as(row, H1) for row in first), *(named_as(row, NINE_MONTHS) for row in half)]
    tie = tie_interim_reports(rows, ISSUER, NET_INCOME, [H1, NINE_MONTHS])
    assert_rejected(tie, figure_of(rows, H1).record_id, H1, "frequency quarterly", "period end 2025-03-31")
    assert_rejected(tie, figure_of(rows, NINE_MONTHS).record_id, NINE_MONTHS, "frequency half_year")


@pytest.mark.parametrize(("context", "named"), [
    ({"frequency": "annual"}, "frequency annual"), ({"frequency": None}, "frequency None"),
    ({"period_end": date(2025, 6, 29)}, "period end 2025-06-29"),
])
@pytest.mark.parametrize("figure", [NET_INCOME, "rounding_unit"])
def test_a_figure_or_a_rounding_unit_that_contradicts_its_report_identity_is_rejected(context, named, figure):
    rows = cumulative_reports()
    row = figure_of(rows, H1, figure)
    tie = tie_interim_reports(replaced(rows, row, changed(row, context=context)), ISSUER, NET_INCOME, [Q1, H1])
    assert_rejected(tie, row.record_id, H1, named)


def test_a_stock_that_keeps_a_period_start_is_no_period_figure():
    rows = cumulative_reports()
    half = figure_of(rows, H1)
    tie = tie_interim_reports(replaced(rows, half, changed(half, context={"quantity": "stock"})), ISSUER, NET_INCOME,
                              [Q1, H1])
    assert_rejected(tie, half.record_id, "no period")


def test_a_rounding_unit_in_shares_that_still_names_a_currency_judges_nothing():
    rows = cumulative_reports()
    unit = figure_of(rows, H1, "rounding_unit")
    in_shares = replaced(rows, unit, changed(unit, context={"unit": "shares"}))
    tie = tie_interim_reports(in_shares, ISSUER, NET_INCOME, [Q1, H1])
    assert_rejected(tie, "rounding unit", H1)


def test_reports_that_state_the_figure_under_different_kinds_are_rejected():
    rows = cumulative_reports()
    half = figure_of(rows, H1)
    as_flow = replaced(rows, half, changed(half, context={"basis": "flow"}))
    tie = tie_interim_reports(as_flow, ISSUER, NET_INCOME, [Q1, H1])
    assert_rejected(tie, "kind", Q1, H1)


# Scales, currencies and the rounding unit


def test_a_standalone_quarter_is_subtracted_exactly_across_the_scales_of_two_reports():
    rows = [*report("quarterly", JAN1, MAR31, net_income="14"),
            *report("half_year", JAN1, JUN30, unit="XTS thousand", net_income="29000.25")]
    tie = tie_interim_reports(rows, ISSUER, NET_INCOME, [Q1, H1])
    # Amounts are stated at the scale of the latest report read, here thousands.
    assert (tie.scale, amounts(tie), tie.total, tie.code) == (3, [D(14000), D("15000.25")], D("29000.25"), PASS)
    turned = [*report("quarterly", JAN1, MAR31, unit="XTS thousand", net_income="14000.5"),
              *report("half_year", JAN1, JUN30, net_income="29")]
    tie = tie_interim_reports(turned, ISSUER, NET_INCOME, [Q1, H1])
    assert (tie.scale, amounts(tie), tie.total) == (6, [D("14.0005"), D("14.9995")], D(29))


def test_amounts_of_38_digits_are_subtracted_without_rounding():
    large, small = "9" * 30 + ".12345678", "0.00000001"
    rows = cumulative_reports(first=small, half=large)
    tie = tie_interim_reports(rows, ISSUER, NET_INCOME, [Q1, H1])
    # The default decimal context would round the difference to 28 digits.
    assert [str(amount) for amount in amounts(tie)] == ["1E-8", "9" * 30 + ".12345677"]


def test_a_residual_that_reports_of_different_rounding_units_judge_differently_is_not_judged():
    quarters = standalone_quarters()
    exact = [*quarters, *report("half_year", JAN1, JUN30, unit="XTS thousand", net_income="29000")]
    assert tie_interim_reports(exact, ISSUER, NET_INCOME, [Q1, SECOND_QUARTER], total=H1).code == PASS
    # 1.2 million is within rounding in millions and fails in thousands; the design names no unit for that sum.
    off = [*quarters, *report("half_year", JAN1, JUN30, unit="XTS thousand", net_income="30200")]
    tie = tie_interim_reports(off, ISSUER, NET_INCOME, [Q1, SECOND_QUARTER], total=H1)
    assert (tie.scale, tie.total, tie.residual, tie.code) == (6, D("30.2"), D("-1.2"), None)
    assert any("rounding units" in fault and Q1 in fault and H1 in fault for fault in tie.faults)
    assert not interim_tie_holds(tie)


@pytest.mark.parametrize(("context", "named"), [
    ({"scale": 3}, "scale 3"),  # decision 76: a figure at another scale than its report's rounding unit
    ({"currency": "EUR"}, "EUR"),
    ({"unit": "shares", "currency": None}, "shares"),
])
def test_a_figure_that_conflicts_with_the_rounding_unit_of_its_report_is_rejected(context, named):
    rows = cumulative_reports()
    half = figure_of(rows, H1)
    tie = tie_interim_reports(replaced(rows, half, changed(half, context=context)), ISSUER, NET_INCOME, [Q1, H1])
    assert_rejected(tie, half.record_id, named, "rounding unit")


def test_reports_in_two_currencies_are_rejected():
    rows = [*report("quarterly", JAN1, MAR31, net_income="14"),
            *report("half_year", JAN1, JUN30, unit="EUR million", net_income="29")]
    assert_rejected(tie_interim_reports(rows, ISSUER, NET_INCOME, [Q1, H1]), "currencies", Q1, H1, "EUR", "XTS")


@pytest.mark.parametrize("units", ["none", "two", "zero", "negative", "shares"])
def test_a_report_without_one_usable_rounding_unit_is_rejected(units):
    rows = cumulative_reports()
    unit = figure_of(rows, H1, "rounding_unit")
    new = {
        "none": [],
        "two": [unit, changed(unit, record_id=unit.record_id + ".again",
                              published_at=datetime(2025, 8, 1, tzinfo=UTC))],
        "zero": [changed(unit, value=D(0))], "negative": [changed(unit, value=D(-1))],
        "shares": [changed(unit, context={"unit": "shares", "currency": None})],
    }[units]
    tie = tie_interim_reports(replaced(rows, unit, *new), ISSUER, NET_INCOME, [Q1, H1])
    assert_rejected(tie, "rounding unit", H1)


# Missing, duplicated and unreadable figures


def test_a_quarter_without_a_cash_flow_statement_has_no_cash_flow_figure_and_that_is_no_fault():
    rows = [*report("quarterly", JAN1, MAR31, net_income="14"),
            *report("half_year", JAN1, JUN30, net_income="29", reported_operating_cash_flow="40")]
    tie = tie_interim_reports(rows, ISSUER, OCF, [Q1, H1])
    assert (tie.no_figure, tie.faults) == ((Q1,), ())
    assert (tie.periods, tie.total, tie.residual, tie.code) == ((), None, None, None)
    assert not interim_tie_holds(tie)
    # The same reports tie on the figure both state.
    assert interim_tie_holds(tie_interim_reports(rows, ISSUER, NET_INCOME, [Q1, H1]))


def test_a_report_that_supplies_no_rows_has_no_figure():
    tie = tie_interim_reports(cumulative_reports(), ISSUER, NET_INCOME, [Q1, "quarterly.2024-03-31"],
                              total=FOURTH_QUARTER)
    assert (tie.no_figure, tie.faults, tie.periods) == (("quarterly.2024-03-31", FOURTH_QUARTER), (), ())


def test_a_figure_stated_twice_by_one_report_is_rejected():
    rows = cumulative_reports()
    half = figure_of(rows, H1)
    again = changed(half, record_id=half.record_id + ".again", published_at=datetime(2025, 8, 1, tzinfo=UTC))
    for copy in (again, changed(again, value=D(30))):
        tie = tie_interim_reports([*rows, copy], ISSUER, NET_INCOME, [Q1, H1])
        assert_rejected(tie, "2 times", H1, half.record_id, again.record_id)
        # A figure that cannot be read is a fault of its report, not a report without the figure.
        assert tie.no_figure == ()


def test_a_balance_and_a_figure_without_a_value_are_rejected():
    rows = [*report("quarterly", JAN1, MAR31, net_income="14"), *report("half_year", JAN1, JUN30, net_income="29")]
    half = figure_of(rows, H1)
    stock = changed(half, context={"quantity": "stock", "period_start": None})
    tie = tie_interim_reports(replaced(rows, half, stock), ISSUER, NET_INCOME, [Q1, H1])
    assert_rejected(tie, half.record_id, "no period")
    null = changed(half, value=None)
    tie = tie_interim_reports(replaced(rows, half, null), ISSUER, NET_INCOME, [Q1, H1])
    assert_rejected(tie, half.record_id, "no value")


# Rows of another issuer and rows that are not typed from the report


def test_an_interim_figure_of_another_issuer_is_not_read_and_is_named():
    rows = cumulative_reports()
    half = figure_of(rows, H1)
    foreign = changed(half, entity_id="ANOTHER-ISSUER")
    tie = tie_interim_reports(replaced(rows, half, foreign), ISSUER, NET_INCOME, [Q1, H1])
    assert_rejected(tie, "issuer other than the snapshot's own", half.record_id)
    assert tie.no_figure == (H1,)
    # A foreign row beside a complete set still rejects the tie: the rows are not one issuer's.
    beside = changed(foreign, record_id=half.record_id + ".other")
    assert_rejected(tie_interim_reports([*rows, beside], ISSUER, NET_INCOME, [Q1, H1]), beside.record_id)
    # Read for the other issuer, the same rows are its own and tie.
    theirs = [changed(row, entity_id="ANOTHER-ISSUER") for row in rows]
    assert interim_tie_holds(tie_interim_reports(theirs, "ANOTHER-ISSUER", NET_INCOME, [Q1, H1]))


def test_a_foreign_row_is_named_even_when_no_named_report_states_the_figure():
    rows = cumulative_reports()
    half = figure_of(rows, H1)
    name, record = half.metric_id.replace(NET_INCOME, OCF), half.record_id.replace(NET_INCOME, OCF)
    foreign = changed(half, entity_id="ANOTHER-ISSUER", metric_id=name, record_id=record)
    tie = tie_interim_reports([*rows, foreign], ISSUER, OCF, [Q1, H1])
    assert tie.no_figure == (H1, Q1)
    assert_rejected(tie, "issuer other than the snapshot's own", foreign.record_id)


def test_an_interim_figure_not_labelled_as_typed_from_the_report_is_not_read_and_is_named():
    rows = cumulative_reports()
    half = figure_of(rows, H1)
    provider = changed(half, capture="provider_api", category="provider")
    tie = tie_interim_reports(replaced(rows, half, provider), ISSUER, NET_INCOME, [Q1, H1])
    assert_rejected(tie, "not labelled 'issuer_report'", half.record_id)


# Any content gives a result


@pytest.mark.parametrize(("issuer", "figure", "reports", "total"), [
    (ISSUER, NET_INCOME, [], None), (ISSUER, NET_INCOME, [], H1), (None, NET_INCOME, [Q1, H1], None),
    (ISSUER, "no_such_figure", [Q1, H1], ANNUAL), (ISSUER, "rounding_unit", [Q1, H1], None),
    (ISSUER, NET_INCOME, ["", "annual", "@", Q1], "half_year.not-a-date"), (ISSUER, NET_INCOME, [H1], H1),
    (ISSUER, "owc_inventories", [ANNUAL], None), (ISSUER, "shares_outstanding.ordinary", [ANNUAL, Q1], None),
    (ISSUER, NET_INCOME, [Q1, H1, NINE_MONTHS, ANNUAL], ANNUAL),
])
def test_any_snapshot_content_and_any_naming_gives_a_result_and_never_an_exception(issuer, figure, reports, total):
    snapshot = snapshot_of(Y3, anchors=[*anchors_of(Y3), *cumulative_reports()])
    rows = [row for table in snapshot.tables for row in table.rows]
    # The anchors alone can tie; with the provider's house lines beside them every tie is rejected.
    anchors = [row for table in snapshot.tables if table.table_id == "anchors" for row in table.rows]
    assert interim_tie_holds(tie_interim_reports(anchors, ISSUER, NET_INCOME, [Q1, H1]))
    for supplied in (anchors, anchors[::-1], rows, rows[::-1], []):
        tie = tie_interim_reports(supplied, issuer, figure, reports, total=total)
        assert tie == tie_interim_reports(list(supplied), issuer, figure, reports, total=total)
        assert isinstance(interim_tie_holds(tie), bool)
        assert interim_tie_holds(tie) or tie.code is None or tie.faults or tie.code == FAIL
        # Only reports that state a basis against one another can tie.
        assert not interim_tie_holds(tie) or tie.basis is not None


def test_dates_at_the_ends_of_the_calendar_give_a_result():
    first = report("quarterly", date.min, date(1, 3, 31), net_income="14")
    last = report("quarterly", date(9999, 10, 1), date.max, net_income="15")
    tie = tie_interim_reports([*first, *last], ISSUER, NET_INCOME, ["quarterly.0001-03-31", "quarterly.9999-12-31"])
    assert_rejected(tie, "gap")


# The annual status


def run_of(snapshot, assumptions):
    """Evaluate the annual method with the installed lifecycle and the rule that states its status."""
    model = AnnualFcf()
    return evaluate_run(
        model.describe(), snapshot, assumptions, run_id="0" * 32, owner_id="owner-1",
        created_at=datetime(2026, 4, 1, 9, 0, tzinfo=UTC),
        rules=(Rule(STATUS_RULE.rule_id, RULE_INPUTS, RULE_OUTPUTS, status_outcome),),
        calculate=lambda inputs, assumption_set, eligible: model.calculate(inputs, assumption_set),
        reference=None, candidate_class=CandidateResultV2, output_class=OutputResultV2, run_class=ModelRunV2,
    )


def interim_anchors_of(year, *, tying=True):
    """Interim anchors of the fiscal year: a cumulative pair that ties, or two quarters with a gap between them."""
    start = year.period_start
    stamp = {"entity_id": ISSUER, "fiscal_period": year.label}
    text = ('rounding_unit = "XTS million"\n[[figure]]\nname = "net_income"\nvalue = "{}"\nunit = "XTS million"\n'
            'report = "Synthetic interim report"\npage = 3\n')
    first = parse_anchor_file(text.format(14), period_start=start, period_end=start.replace(month=3, day=31),
                              report_type="quarterly", **stamp)
    later = (
        parse_anchor_file(text.format(29), period_start=start, period_end=start.replace(month=6, day=30),
                          report_type="half_year", **stamp)
        if tying else parse_anchor_file(text.format(15), period_start=start.replace(month=7),
                                        period_end=start.replace(month=9, day=30), report_type="quarterly", **stamp)
    )
    return [*first, *later]


@pytest.mark.parametrize("year", data.ACTUAL_YEARS, ids=lambda year: year.label)
@pytest.mark.parametrize("tying", [True, False], ids=["interim reports that tie", "interim reports with a gap"])
def test_the_annual_method_returns_the_same_outputs_with_and_without_interim_anchors(year, tying):
    assumptions = assumptions_of(year)
    interim = interim_anchors_of(year, tying=tying)
    without = run_of(snapshot_of(year), assumptions)
    with_interim = run_of(snapshot_of(year, anchors=[*anchors_of(year), *interim]), assumptions)
    assert {output.output_id: output.value for output in without.outputs}["validation_status"] == D(1)
    assert with_interim.outputs == without.outputs
    assert with_interim.checks == without.checks
    assert with_interim.trace == without.trace
    # The interim reports are judged apart from the year, on the same rows.
    names = sorted({row.source_record_id for row in interim})
    rows = [row for table in snapshot_of(year, anchors=[*anchors_of(year), *interim]).tables for row in table.rows
            if table.table_id == "anchors"]
    assert interim_tie_holds(tie_interim_reports(rows, ISSUER, NET_INCOME, names)) is tying


def test_a_year_without_annual_anchors_is_not_validated_by_interim_anchors_that_tie():
    interim = interim_anchors_of(Y3)
    run = run_of(snapshot_of(Y3, anchors=interim), assumptions_of(Y3))
    bare = run_of(snapshot_of(Y3, anchors=[]), assumptions_of(Y3))
    assert {output.output_id: output.value for output in run.outputs}["validation_status"] == D(0)
    assert run.outputs == bare.outputs


def test_interim_ties_add_no_output_to_the_annual_method():
    assert not [name for name in OUTPUT_IDS if "interim" in name or "quarter" in name or "half_year" in name]
    assert {name_of(row) for row in interim_anchors_of(Y3)} == {"net_income", "rounding_unit"}


# The support module


def test_the_module_imports_neither_the_parser_nor_the_method_nor_the_verification_package():
    tree = ast.parse(Path(ties_module.__file__).read_text(encoding="utf-8"))
    imported = [(node.level, node.module or "") for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
    assert not [node for node in ast.walk(tree) if isinstance(node, ast.Import)]
    modules = {module for _, module in imported}
    assert not modules & {"anchor_file", "annual_fcf", "annual_fcf_status", "equity_fcf_yield", "fcf_valuation"}
    assert not any("verification" in module or "validation" in module or "service" in module for module in modules)


def test_no_module_of_the_annual_method_imports_the_interim_ties():
    folder = Path(ties_module.__file__).parent
    for name in ("annual_fcf.py", "annual_fcf_lines.py", "annual_fcf_reports.py", "annual_fcf_status.py",
                 "report_checks.py", "report_line_checks.py", "report_ocf_comparison.py", "anchor_file.py"):
        assert "interim_ties" not in (folder / name).read_text(encoding="utf-8"), name
