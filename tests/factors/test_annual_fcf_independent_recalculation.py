"""The independent reference recalculates what `issuer_annual_fcf@1` calculates, by another route.

"Verified" means that two calculations agree: the method differences the totals of
operating working capital, and the reference adds the cash effect of every account's
change and of every named movement, line by line. The lifecycle compares each output
exactly, without a tolerance. These tests run the example's three actual and five
projected years with the reference bound, alter one output at a time in a test double
and expect the comparison to refuse it, check that the two routes agree on which report
a year is read from, and rerun the method with only the identifiers replaced.

"Verified" is not "validated": no year here ties to its report anchors, and the report
checks stay withheld. The reference shares the snapshot and the contracts with the
method and imports nothing from the method package, which the last tests prove.

Tables come from the shared builder under `.kiro/specs/equity-analysis-storybook/input-mapping.md`.
"""

import ast
import subprocess
import sys
from datetime import UTC, date, datetime
from decimal import Decimal as D
from pathlib import Path

import pytest
import qopenbb_data.modeling.verification.issuer.annual_fcf_reference as reference_module
from fixtures import issuer_example_data as data
from fixtures import issuer_example_tables as tables
from qopenbb_data.modeling.contracts.inputs import AssumptionSet
from qopenbb_data.modeling.contracts.v2 import InputSnapshotV2, ModelRunV2, ObservationV2, OutputResultV2
from qopenbb_data.modeling.models.issuer.annual_fcf import OUTPUT_IDS, AnnualFcf
from qopenbb_data.modeling.models.protocol_v2 import CandidateResultV2
from qopenbb_data.modeling.validation.lifecycle import evaluate_run
from qopenbb_data.modeling.verification.issuer.annual_fcf_reference import annual_fcf_reference
from qopenbb_data.modeling.verification.reference import Reference

IDENTITY = tables.EXAMPLE_IDENTITY
Y1, Y2, Y3 = data.ACTUAL_YEARS
P1 = data.PROJECTED_YEARS[0]
ALL_YEARS = (*data.ACTUAL_YEARS, *data.PROJECTED_YEARS)
# The residuals, the codes and the status of the report checks; the reference recalculates them from task 6.6 on.
CHECKED = ("line_check_residual", "line_check_code", "operating_cash_flow_residual", "operating_cash_flow_code",
           "validation_status")
RECALCULATED = tuple(name for name in OUTPUT_IDS if name not in CHECKED)
MISMATCHED = "Independent comparison mismatched"
PACKAGE = "qopenbb_data.modeling"


def name_of(row):
    return row.metric_id.partition("@")[0]


def changed(row, context=None, **fields):
    """The row with fields or parts of its financial context changed, rebuilt through the contract."""
    document = row.model_dump() | fields
    document["context"] |= context or {}
    return ObservationV2.model_validate(document)


def renamed(row, name, **fields):
    """The row as another house line of the same report and date."""
    old = name_of(row)
    return changed(row, metric_id=row.metric_id.replace(old, name, 1), record_id=row.record_id.replace(old, name, 1),
                   **fields)


def lines_of(year, **restated):
    """The year's house line rows as the builder states them, with `restated` lines changed or added."""
    if year.projected:
        assert not restated
        return list(tables.projected_line_rows(IDENTITY, year))
    return list(tables.house_line_rows(IDENTITY, year, restated={name: D(str(value)) for name, value in restated.items()}))


def snapshot_of(rows, year):
    """The year's builder snapshot with its house line table replaced, rebuilt through the contract."""
    built = tables.projected_year_snapshot if year.projected else tables.actual_year_snapshot
    document = built(IDENTITY, year).model_dump()
    for item in document["tables"]:
        if item["table_id"] == "house_lines":
            item["rows"] = [row.model_dump() for row in sorted(rows, key=lambda row: row.record_id)]
    return InputSnapshotV2.model_validate(document)


def assumptions_of(year, *, not_stating=(), stating=(), version=None):
    """The year's assumption set without the statement of absence of each line in `not_stating`,
    with one for each line in `stating`, and bound to the report `version` when one is given."""
    built = tables.projected_year_assumptions if year.projected else tables.actual_year_assumptions
    document = built(year).model_dump()
    dropped = {f"stated_absent.{name}" for name in not_stating}
    kept = [item for item in document["assumptions"] if item["assumption_id"] not in dropped]
    document["assumptions"] = [*kept, *(
        {"assumption_id": f"stated_absent.{name}", "value_type": "boolean", "value": True, "origin": "user_supplied",
         "rationale": "The report has no such line", "author": data.AUTHOR}
        for name in stating
    )]
    return AssumptionSet.model_validate(document | ({"version": version} if version else {}))


def run_of(snapshot, assumptions, *, method=None):
    """Evaluate the method with the installed lifecycle and its independent reference bound."""
    model = method or AnnualFcf()
    return evaluate_run(
        model.describe(), snapshot, assumptions, run_id="0" * 32, owner_id="owner-1",
        created_at=datetime(2026, 4, 1, 9, 0, tzinfo=UTC), rules=(),
        calculate=lambda inputs, assumption_set, eligible: model.calculate(inputs, assumption_set),
        reference=annual_fcf_reference(), candidate_class=CandidateResultV2, output_class=OutputResultV2,
        run_class=ModelRunV2,
    )


def example_run(year, identity=IDENTITY, **options):
    built = tables.projected_year_snapshot if year.projected else tables.actual_year_snapshot
    return run_of(built(identity, year), assumptions_of(year), **options)


def variant_run(year, *, not_stating=(), method=None, **restated):
    """The year with lines changed or added; a line that gets a row loses its statement of absence."""
    return run_of(snapshot_of(lines_of(year, **restated), year), assumptions_of(year, not_stating=not_stating),
                  method=method)


def values(run):
    return {output.output_id: output.value for output in run.outputs}


def statuses(run):
    return {output.output_id: output.status for output in run.outputs}


def output_of(run, output_id):
    return next(output for output in run.outputs if output.output_id == output_id)


def evidence_of(run, output_id):
    return next(item for item in run.verification if item.output_id == output_id)


def year_is_verified(run):
    """Whether every calculated figure of the year agrees with the recalculation: FCF and each figure the method states.

    An output the method itself withholds (a shown item that is not supplied) has no value
    to compare and is no disagreement. The outputs of the report checks are not calculated
    figures and have no recalculation yet, so they are judged by their own test below.
    """
    compared = [item.status for item in run.verification if item.output_id in RECALCULATED]
    stated = {output.status for output in run.outputs if output.value is not None and output.output_id in RECALCULATED}
    return output_of(run, "fcf").status == "verified" and stated == {"verified"} and "mismatch" not in compared


class Altered:
    """Test double: the method with the value of one output altered after the calculation."""

    def __init__(self, output_id, alter):
        self.output_id, self.alter = output_id, alter

    def describe(self):
        return AnnualFcf().describe()

    def calculate(self, inputs, assumptions):
        result = AnnualFcf().calculate(inputs, assumptions)
        outputs = tuple(
            output.model_copy(update={"value": self.alter(output.value)}) if output.output_id == self.output_id else output
            for output in result.outputs
        )
        return CandidateResultV2(outputs=outputs, trace=result.trace)


# A year in which every recalculated output is non-zero, so that each sign can be turned: year two
# with cash-settled awards, all four named movements, another named item, the shown items, a
# write-down and a net borrowing row.
EVERY_TERM = {
    "noncash_stock_compensation_cash_settled": 3, "stock_compensation_cash_paid": -2,
    "owc_movement_disposed": -5, "owc_movement_translation": -3, "owc_movement_reclassified": 2,
    "noncash_gain_on_sale_of_equipment": -2, "asset_sale_proceeds": 2, "acquisitions": -40,
    "business_disposals": 15, "discontinued_operations": 7, "owc_write_down": 1, "net_borrowing": 4,
}
EVERY_TERM_STATED = ("noncash_stock_compensation_cash_settled", "stock_compensation_cash_paid", "owc_movement_disposed",
                     "owc_movement_translation", "owc_movement_reclassified", "noncash_other_named_items")


def every_term_run(method=None):
    return variant_run(Y2, not_stating=EVERY_TERM_STATED, method=method, **EVERY_TERM)


# The example verifies


@pytest.mark.parametrize("year", ALL_YEARS, ids=lambda year: year.label)
def test_every_calculated_output_of_an_example_year_is_verified_by_the_independent_recalculation(year):
    run = example_run(year)
    expected = {name: value for name, value in data.EXPECTED_OUTPUTS[year.label].items() if name != "validation_status"}
    assert set(expected) <= set(RECALCULATED)
    assert {name: value for name, value in values(run).items() if value is not None and name in RECALCULATED} == expected
    assert {statuses(run)[name] for name in expected} == {"verified"}
    assert {evidence_of(run, name).status for name in expected} == {"match"}
    assert all("exact equality" in evidence_of(run, name).explanation for name in expected)
    assert year_is_verified(run)
    # What the method withholds has no value to compare: the lines the year does not supply.
    for name in set(RECALCULATED) - set(expected):
        assert (statuses(run)[name], evidence_of(run, name).status) == ("withheld", "unavailable"), name


@pytest.mark.parametrize("year", data.ACTUAL_YEARS, ids=lambda year: year.label)
def test_the_outputs_of_the_report_checks_are_stated_and_unverified_until_they_are_recalculated(year):
    # Task 6.6 extends the reference to the line checks, the comparison, the codes and the status,
    # and replaces this test: the five outputs then verify like every calculated figure.
    run = example_run(year)
    assert {name: values(run)[name] for name in CHECKED} == {
        "line_check_residual": D(0), "line_check_code": D(0), "operating_cash_flow_residual": D(0),
        "operating_cash_flow_code": D(0), "validation_status": D(1)}
    for name in CHECKED:
        assert (statuses(run)[name], evidence_of(run, name).status) == ("unverified", "unavailable"), name
        assert evidence_of(run, name).explanation == "Compatible independent calculation is unavailable"
    assert not set(CHECKED) & set(annual_fcf_reference().calculations)


@pytest.mark.parametrize(("year", "expected"), [(Y1, (77, 40, 36)), (Y2, (99, 59, 54)), (Y3, (97, 54, 49))],
                         ids=lambda item: getattr(item, "label", None))
def test_the_three_actual_years_verify_with_the_examples_operating_cash_flow_and_fcf(year, expected):
    run = example_run(year)
    names = ("derived_operating_cash_flow", "fcf", "fcf_after_stock_compensation_cost")
    assert tuple(values(run)[name] for name in names) == tuple(D(value) for value in expected)
    assert [statuses(run)[name] for name in names] == ["verified"] * 3


def test_the_reference_recalculates_every_output_but_the_report_checks_and_compares_exactly():
    reference = annual_fcf_reference()
    assert isinstance(reference, Reference)
    assert reference.version == AnnualFcf().describe().reference_version
    assert set(reference.calculations) == set(RECALCULATED)
    # Sums are exact: no output has a tolerance.
    assert dict(reference.tolerances) == {}


def test_verified_is_not_validated():
    # Without anchors the arithmetic still agrees with the recalculation, and the year does not tie to its report.
    unanchored = run_of(tables.actual_year_snapshot(IDENTITY, Y3, anchored=False), assumptions_of(Y3))
    assert year_is_verified(unanchored) and values(unanchored)["fcf"] == D(54)
    assert values(unanchored)["validation_status"] == D(0)
    # A year that ties to its anchors is validated, and that alone verifies no figure: FCF altered
    # after the calculation is contradicted by the recalculation while the status still reads 1.
    altered = example_run(Y3, method=Altered("fcf", lambda value: value + 1))
    assert values(altered)["validation_status"] == D(1)
    assert (output_of(altered, "fcf").status, output_of(altered, "fcf").reason) == ("withheld", MISMATCHED)
    assert not year_is_verified(altered)
    # The status itself is validated and not verified: no independent recalculation of it exists yet.
    assert statuses(example_run(Y3))["validation_status"] == "unverified"


def test_a_year_with_every_line_supplied_and_every_recalculated_output_non_zero_verifies():
    run = every_term_run()
    figures = values(run)
    assert all(figures[name] != 0 for name in RECALCULATED)
    assert (figures["owc_change"], figures["derived_operating_cash_flow"], figures["fcf"],
            figures["fcf_after_stock_compensation_cost"]) == (D(4), D(92), D(52), D(47))
    assert {statuses(run)[name] for name in RECALCULATED} == {"verified"}


# An altered output is refused


@pytest.mark.parametrize("year", data.ACTUAL_YEARS, ids=lambda year: year.label)
@pytest.mark.parametrize("unit", [D(1), D(-1), D("1E-20")], ids=["one-more", "one-less", "a-small-fraction"])
def test_fcf_altered_by_one_unit_in_a_test_double_leaves_the_year_unverified(year, unit):
    honest = example_run(year)
    run = example_run(year, method=Altered("fcf", lambda value: value + unit))
    assert values(honest)["fcf"] + unit != values(honest)["fcf"]
    fcf = output_of(run, "fcf")
    # The lifecycle does not show a figure its recalculation contradicts.
    assert (fcf.status, fcf.value, fcf.reason) == ("withheld", None, MISMATCHED)
    evidence = evidence_of(run, "fcf")
    assert evidence.status == "mismatch"
    assert f"expected {values(honest)['fcf']} in currency, using exact equality" in evidence.explanation
    assert year_is_verified(honest) and not year_is_verified(run)


@pytest.mark.parametrize("output_id", RECALCULATED)
def test_each_output_altered_by_one_unit_is_refused_and_the_others_stay_verified(output_id):
    run = every_term_run(Altered(output_id, lambda value: value + 1))
    altered = output_of(run, output_id)
    assert (altered.status, altered.value, altered.reason) == ("withheld", None, MISMATCHED)
    assert evidence_of(run, output_id).status == "mismatch"
    assert not year_is_verified(run)
    assert {statuses(run)[name] for name in RECALCULATED if name != output_id} == {"verified"}


@pytest.mark.parametrize("output_id", RECALCULATED)
def test_each_term_with_its_sign_turned_in_a_copy_of_the_result_is_refused(output_id):
    honest = every_term_run()
    run = every_term_run(Altered(output_id, lambda value: -value))
    assert values(honest)[output_id] != 0
    turned = output_of(run, output_id)
    assert (turned.status, turned.value, turned.reason) == ("withheld", None, MISMATCHED)
    assert evidence_of(run, output_id).status == "mismatch"
    assert year_is_verified(honest) and not year_is_verified(run)


# The cases of the design verify by the other route


def test_cash_settled_awards_added_back_and_deducted_when_paid_verify():
    cash_settled = ("noncash_stock_compensation_cash_settled", "stock_compensation_cash_paid")
    run = variant_run(Y1, not_stating=cash_settled, noncash_stock_compensation_cash_settled=3,
                      stock_compensation_cash_paid=-2)
    figures = values(run)
    assert (figures["derived_operating_cash_flow"], figures["fcf"], figures["fcf_after_stock_compensation_cost"]) == (
        D(78), D(41), D(37))
    assert year_is_verified(run)
    # Deducting the cash-settled expense as well would count the cost twice; the reference refuses it.
    twice = variant_run(Y1, not_stating=cash_settled, noncash_stock_compensation_cash_settled=3,
                        stock_compensation_cash_paid=-2,
                        method=Altered("fcf_after_stock_compensation_cost", lambda value: value - 3))
    assert output_of(twice, "fcf_after_stock_compensation_cost").reason == MISMATCHED


@pytest.mark.parametrize(("movement", "amount", "expected"), [
    ("owc_movement_acquired", 12, (-4, 89, 52)),
    ("owc_movement_disposed", -5, (13, 72, 35)),
    ("owc_movement_translation", -3, (11, 74, 37)),
    ("owc_movement_reclassified", 2, (6, 79, 42)),
])
def test_each_named_movement_is_a_cash_effect_of_its_own_and_verifies(movement, amount, expected):
    run = variant_run(Y1, not_stating=(movement,), **{movement: amount})
    figures = values(run)
    assert figures[movement] == D(amount)
    assert (figures["owc_change"], figures["derived_operating_cash_flow"], figures["fcf"]) == tuple(
        D(value) for value in expected)
    assert year_is_verified(run)
    # A method that left the movement inside the balance change would report the change of the balances alone.
    ignored = variant_run(Y1, not_stating=(movement,), **{movement: amount},
                          method=Altered("owc_change", lambda value: value + amount))
    assert values(ignored)["owc_change"] is None and output_of(ignored, "owc_change").reason == MISMATCHED


def test_a_write_down_stays_inside_its_accounts_change_and_an_add_back_is_refused():
    run = variant_run(Y3, owc_write_down=1)
    assert (values(run)["owc_write_down"], values(run)["fcf"]) == (D(1), D(54))
    assert year_is_verified(run)
    added_back = variant_run(Y3, owc_write_down=1, method=Altered("fcf", lambda value: value + 1))
    assert output_of(added_back, "fcf").reason == MISMATCHED


def test_a_loss_year_verifies_with_its_negative_net_income_and_fcf():
    run = variant_run(Y1, net_income=-20, net_income_nci=-1)
    figures = values(run)
    assert (figures["net_income"], figures["net_income_nci"], figures["fcf"]) == (D(-20), D(-1), D(-30))
    assert year_is_verified(run)


def test_negative_and_zero_fcf_verify_as_results():
    negative, zero = variant_run(Y1, capex_ppe=-80), variant_run(Y1, capex_ppe=-70)
    assert (values(negative)["fcf"], values(zero)["fcf"]) == (D(-10), D(0))
    assert year_is_verified(negative) and year_is_verified(zero)


def test_amounts_of_33_digits_are_recalculated_exactly():
    # The default decimal context keeps 28 digits and would round these sums.
    run = variant_run(Y1, net_income="12345678901234567890123.123456789", capex_ppe="-9999999999999999999999.000000001")
    figures = values(run)
    assert figures["derived_operating_cash_flow"] == D("12345678901234567890150.123456789")
    assert figures["fcf"] == D("2345678901234567890144.123456788")
    assert year_is_verified(run)
    # One unit in the last of the 33 digits is a disagreement, not a rounding difference.
    off = variant_run(Y1, net_income="12345678901234567890123.123456789", capex_ppe="-9999999999999999999999.000000001",
                      method=Altered("fcf", lambda value: value + D("0.000000001")))
    assert output_of(off, "fcf").reason == MISMATCHED


def test_an_operating_liability_releases_cash_when_it_grows_and_a_stated_absence_counts_zero():
    rows = lines_of(Y1)
    (closing,) = [row for row in rows if name_of(row) == "owc_trade_payables" and row.observation_date == Y1.period_end]
    more_payables = [changed(closing, value=D(80)) if row is closing else row for row in rows]
    run = run_of(snapshot_of(more_payables, Y1), assumptions_of(Y1))
    assert (values(run)["closing_operating_working_capital"], values(run)["owc_change"], values(run)["fcf"]) == (
        D(94), D(4), D(44))
    assert year_is_verified(run)
    without = [row for row in lines_of(Y1) if name_of(row) != "noncash_stock_compensation"]
    stated = run_of(snapshot_of(without, Y1), assumptions_of(Y1, stating=("noncash_stock_compensation",)))
    assert values(stated)["fcf"] == values(stated)["fcf_after_stock_compensation_cost"] == D(36)
    assert year_is_verified(stated)


@pytest.mark.parametrize(("account", "owc_change", "fcf"), [
    ("owc_trade_receivables", 15, 33), ("owc_inventories", 21, 27), ("owc_prepaid", 25, 23),
    ("owc_trade_payables", -3, 51), ("owc_accruals", -9, 57), ("owc_contract_liabilities", -9, 57),
])
def test_each_operating_account_is_a_cash_effect_on_its_own_side_and_verifies(account, owc_change, fcf):
    # Year one with the account at 13 opening and 30 closing: an asset absorbs 17, a liability releases 17.
    opening, closing = sorted((row for row in lines_of(Y1) if name_of(row) == "owc_trade_receivables"),
                              key=lambda row: row.observation_date)
    rows = [row for row in lines_of(Y1) if name_of(row) != account]
    rows += [renamed(opening, account, value=D(13)), renamed(closing, account, value=D(30))]
    snapshot, assumptions = snapshot_of(rows, Y1), assumptions_of(Y1, not_stating=(account,))
    run = run_of(snapshot, assumptions)
    assert (values(run)["owc_change"], values(run)["fcf"]) == (D(owc_change), D(fcf))
    assert year_is_verified(run)
    calculations = annual_fcf_reference().calculations
    assert (calculations["owc_change"](snapshot, assumptions), calculations["fcf"](snapshot, assumptions)) == (
        D(owc_change), D(fcf))


def test_sums_whose_partial_totals_need_more_than_38_digits_are_recalculated_exactly():
    # Net income of 37 digits plus fractions that cancel: every output is statable, but adding line
    # by line passes through totals of 39 digits, which a context of 38 digits would round.
    income = "1234567890123456789012345678901234567"
    run = variant_run(Y1, net_income=income, da_ppe="0.04", da_intangibles="0.04", noncash_deferred_tax="-0.08")
    figures = values(run)
    # Year one's other lines: less 2 down to operating cash flow, less 37 of capex and lease principal.
    assert figures["derived_operating_cash_flow"] == D("1234567890123456789012345678901234565")
    assert figures["fcf"] == D("1234567890123456789012345678901234528")
    assert year_is_verified(run)


def test_net_borrowing_and_the_shown_items_are_recalculated_as_supplied_and_never_enter_fcf():
    projected = example_run(data.PROJECTED_YEARS[1])
    assert (values(projected)["net_borrowing"], statuses(projected)["net_borrowing"]) == (D(10), "verified")
    assert values(projected)["fcf"] == D(58)
    shown = variant_run(Y1, acquisitions=-40, business_disposals=15, discontinued_operations=7, asset_sale_proceeds=-2)
    assert values(shown)["fcf"] == D(40) and year_is_verified(shown)
    # A shown-only line is recalculated as supplied, whatever its sign (decision 47).
    assert (values(shown)["asset_sale_proceeds"], statuses(shown)["asset_sale_proceeds"]) == (D(-2), "verified")


# The two routes read the same report


LATER = tables.Report(kind="annual", period_end=Y3.period_end, title="Synthetic annual report of the next year")


def version(year, of, *, opening=True, **restated):
    return list(tables.house_line_rows(IDENTITY, year, report=of, opening=opening,
                                       restated={name: D(value) for name, value in restated.items()}))


def full_version(year, of, **restated):
    """A report's version of the year that supplies every line, so that it needs no statement of absence."""
    absent_flows = {name: 0 for name in year.stated_absent
                    if name not in data.OPERATING_ACCOUNTS and name != data.OTHER_NAMED_ITEMS}
    rows = version(year, of, **(absent_flows | {"noncash_unwinding_of_provisions": 0} | restated))
    receivables = [row for row in rows if name_of(row) == "owc_trade_receivables"]
    empty = [renamed(row, name, value=D(0)) for name in year.stated_absent if name in data.OPERATING_ACCOUNTS
             for row in receivables]
    return [*rows, *empty]


def test_a_later_partial_restatement_is_kept_apart_by_both_routes():
    later = version(Y2, LATER, net_income=57)
    partial = [row for row in later if name_of(row) in ("net_income", "owc_inventories")]
    run = run_of(snapshot_of([*version(Y2, tables.annual_report(Y2)), *partial], Y2), assumptions_of(Y2))
    assert (values(run)["net_income"], values(run)["fcf"]) == (D(56), D(59))
    assert year_is_verified(run)


def test_the_report_its_statements_of_absence_complete_is_read_by_both_routes():
    rows = [*version(Y2, tables.annual_report(Y2)), *version(Y2, LATER, net_income=57)]
    run = run_of(snapshot_of(rows, Y2), assumptions_of(Y2, version=LATER.report_id))
    assert (values(run)["net_income"], values(run)["fcf"]) == (D(57), D(60))
    assert year_is_verified(run)


@pytest.mark.parametrize(("original", "later", "net_income"), [
    # Without publication dates the report cycle orders: the later period end is the latest.
    (None, None, 57),
    # With both dates the later publication is the latest, also against the report cycle.
    (date(2026, 2, 15), date(2026, 2, 1), 56),
    (date(2025, 3, 1), date(2026, 2, 1), 57),
    # A date on one report only leaves the order to the report cycle.
    (date(2026, 3, 1), None, 57),
], ids=["report-cycle", "published-later-against-the-cycle", "published-later-with-the-cycle", "one-date-only"])
def test_of_two_complete_reports_both_routes_read_the_latest(original, later, net_income):
    first = tables.Report(kind="annual", period_end=Y2.period_end, title="Synthetic annual report", published=original)
    second = tables.Report(kind="annual", period_end=Y3.period_end, title="Synthetic later report", published=later)
    rows = [*full_version(Y2, first), *full_version(Y2, second, net_income=57)]
    run = run_of(snapshot_of(rows, Y2), assumptions_of(Y2, not_stating=Y2.stated_absent))
    assert values(run)["net_income"] == D(net_income) and values(run)["fcf"] == D(net_income + 3)
    assert year_is_verified(run)


def test_an_annual_report_ranks_after_an_interim_report_of_the_same_period_end_in_both_routes():
    interim = tables.Report(kind="half_year", period_end=Y2.period_end, title="Synthetic half-year report")
    rows = [*full_version(Y2, interim, net_income=57), *full_version(Y2, tables.annual_report(Y2))]
    run = run_of(snapshot_of(rows, Y2), assumptions_of(Y2, not_stating=Y2.stated_absent))
    assert values(run)["net_income"] == D(56) and year_is_verified(run)


# A year the method withholds


def test_a_year_withheld_for_a_line_simply_absent_is_not_recalculated_either():
    rows = [row for row in lines_of(Y3) if name_of(row) != "lease_principal"]
    snapshot, assumptions = snapshot_of(rows, Y3), assumptions_of(Y3)
    run = run_of(snapshot, assumptions)
    assert set(statuses(run).values()) == {"withheld"} and set(values(run).values()) == {None}
    assert "'lease_principal' has neither a row nor the statement" in output_of(run, "fcf").reason
    # Zero is a statement, not a default: the reference has no figure for the year either.
    assert {item.status for item in run.verification} == {"unavailable"}
    assert all(calculate(snapshot, assumptions) is None for calculate in annual_fcf_reference().calculations.values())
    assert not year_is_verified(run)


def _other_issuer(rows):
    return [changed(row, entity_id="ANOTHER-ISSUER") for row in rows]


def _other_period(rows):
    return [changed(row, context={"period_start": date(2025, 7, 1)}) if name_of(row) == "capex_ppe" else row for row in rows]


def _later_full_report(rows):
    return [*rows, *version(Y3, tables.Report(kind="half_year", period_end=date(2026, 6, 30), title="Half-year report"))]


def _other_label(rows):
    return [changed(row, context={"fiscal_period": "FY2024"}) for row in rows]


@pytest.mark.parametrize("fault", [_other_issuer, _other_label], ids=["another-issuer", "another-fiscal-period"])
def test_rows_of_another_issuer_or_fiscal_period_have_no_reference_figure(fault):
    # Decision 67: the snapshot records its issuer and fiscal period, and the reference reads them too.
    snapshot, assumptions = snapshot_of(fault(lines_of(Y3)), Y3), assumptions_of(Y3)
    assert all(calculate(snapshot, assumptions) is None for calculate in annual_fcf_reference().calculations.values())
    run = run_of(snapshot, assumptions)
    assert set(statuses(run).values()) == {"withheld"} and set(values(run).values()) == {None}
    assert {item.status for item in run.verification} == {"unavailable"}
    assert evidence_of(run, "fcf").explanation == "Independent calculation has insufficient evidence"


def test_one_row_of_another_issuer_in_a_prior_version_leaves_the_year_without_a_reference_figure():
    later = version(Y2, LATER, net_income=57)
    (stray,) = [changed(row, entity_id="ANOTHER-ISSUER") for row in later if name_of(row) == "net_income"]
    assert recalculated([*lines_of(Y2), stray], Y2) is None


@pytest.mark.parametrize("fault", [_other_period, _later_full_report],
                         ids=["another-period-start", "a-later-full-report-without-statements"])
def test_a_year_the_method_withholds_for_a_fault_the_reference_does_not_judge_stays_withheld(fault):
    # The reference adds the rows of the year's report and does not judge the period start or a report
    # that was passed over. The lifecycle never shows a figure the method withheld: the outputs keep
    # the method's reason, and the saved evidence states the figure the reference could add.
    run = run_of(snapshot_of(fault(lines_of(Y3)), Y3), assumptions_of(Y3))
    assert set(statuses(run).values()) == {"withheld"} and set(values(run).values()) == {None}
    assert all(output.reason != MISMATCHED for output in run.outputs)
    assert not year_is_verified(run)
    evidence = evidence_of(run, "fcf")
    assert (evidence.status, evidence.explanation) == ("mismatch", "Calculated value was withheld, expected 54 in currency")
    assert {evidence_of(run, name).status for name in CHECKED} == {"unavailable"}


def test_a_sum_the_result_cannot_state_stays_withheld_and_the_lines_beside_it_verify():
    largest = "9" * 38
    run = variant_run(Y1, net_income=largest, da_ppe=largest)
    for name in ("derived_operating_cash_flow", "fcf", "fcf_after_stock_compensation_cost"):
        assert (statuses(run)[name], values(run)[name]) == ("withheld", None)
        # The recalculated sum cannot be stated either, so there is nothing to compare.
        assert evidence_of(run, name).status == "unavailable"
    for name in ("net_income", "da_ppe", "capex_ppe", "owc_change", "closing_operating_working_capital"):
        assert statuses(run)[name] == "verified"
    assert not year_is_verified(run)


# The reference holds its own statement of signs, kinds and presence


def recalculated(rows, year=Y3, output_id="fcf", **assumptions):
    return annual_fcf_reference().calculations[output_id](snapshot_of(rows, year), assumptions_of(year, **assumptions))


def test_the_reference_recalculates_the_example_from_the_snapshot_alone():
    assert recalculated(lines_of(Y1), Y1) == D(40)
    assert recalculated(lines_of(Y2), Y2, "owc_change") == D(-2)
    assert recalculated(lines_of(Y3), Y3, "closing_operating_working_capital") == D(112)
    assert recalculated(lines_of(P1), P1) == D(55)
    assert type(recalculated(lines_of(Y3))) is D


def _lump(rows):
    return lines_of(Y3, noncash_other_named_items=3)


def _reserved(rows):
    return lines_of(Y3, noncash_operating_lease_cost=6)


def _other_kind(rows):
    return [changed(row, context={"basis": "expense"}) if name_of(row) == "capex_ppe" else row for row in rows]


def _other_currency(rows):
    return [changed(row, context={"currency": "XXX"}) if name_of(row) == "net_income" else row for row in rows]


def _no_opening(rows):
    return [row for row in rows if row.observation_date == Y3.period_end]


@pytest.mark.parametrize("build", [
    lambda rows: lines_of(Y3, capex_ppe=35),
    lambda rows: lines_of(Y3, da_ppe=-26),
    lambda rows: lines_of(Y3, lease_principal=3),
    _other_kind, _lump, _reserved, _other_currency, _no_opening,
    lambda rows: lines_of(Y3, other_operating_items=4),
    lambda rows: lines_of(Y3, noncash_impairment=1),
    lambda rows: [row for row in rows if name_of(row) != "net_income"],
    lambda rows: [row for row in rows if name_of(row) != "noncash_deferred_tax"],
], ids=["positive-capex", "negative-depreciation", "positive-lease-principal", "another-kind", "provider-lump",
        "cash-cost-under-a-non-cash-name", "two-currencies", "no-opening-balance", "unknown-line",
        "row-and-statement", "no-net-income", "line-simply-absent"])
def test_the_reference_has_no_figure_for_a_year_it_cannot_read_by_its_own_statement(build):
    # No sign is turned, no kind is corrected and no absent line is read as zero, by the reference's own rules.
    assert recalculated(build(lines_of(Y3))) is None
    assert recalculated(build(lines_of(Y3)), output_id="net_income") is None


def test_the_reference_has_no_figure_when_a_required_group_is_stated_absent_as_a_whole():
    rows = [row for row in lines_of(Y3) if not name_of(row).startswith("capex_")]
    assert recalculated(rows, stating=("capex_ppe", "capex_intangibles")) is None


def test_the_reference_does_not_read_the_statement_of_one_report_for_another():
    assert recalculated(lines_of(Y3), version="annual.1999-12-31") is None


def test_two_complete_reports_with_the_same_place_give_no_reference_figure():
    half = tables.Report(kind="half_year", period_end=Y3.period_end, title="Synthetic half-year report")
    quarter = tables.Report(kind="quarterly", period_end=Y3.period_end, title="Synthetic quarterly report")
    rows = [*full_version(Y2, half, net_income=57), *full_version(Y2, quarter, net_income=58)]
    snapshot, assumptions = snapshot_of(rows, Y2), assumptions_of(Y2, not_stating=Y2.stated_absent)
    assert all(calculate(snapshot, assumptions) is None for calculate in annual_fcf_reference().calculations.values())
    run = run_of(snapshot, assumptions)
    assert set(values(run).values()) == {None}
    assert {item.status for item in run.verification} == {"unavailable"}


def test_a_negative_operating_balance_and_a_positive_award_payment_have_no_reference_figure():
    rows = lines_of(Y3)
    (closing,) = [row for row in rows if name_of(row) == "owc_inventories" and row.observation_date == Y3.period_end]
    assert recalculated([changed(closing, value=D(-1)) if row is closing else row for row in rows]) is None
    paid = ("stock_compensation_cash_paid",)
    assert recalculated(lines_of(Y3, stock_compensation_cash_paid=2), not_stating=paid) is None
    assert recalculated(lines_of(Y3, stock_compensation_cash_paid=-2), not_stating=paid) == D(52)


@pytest.mark.parametrize("name", [
    "noncash_operating_lease_cost", "noncash_lease_cost", "noncash_interest_expense", "noncash_interest_paid",
    "noncash_finance_cost", "noncash_current_tax_expense", "noncash_income_taxes_paid", "noncash_",
])
def test_every_reserved_name_leaves_the_year_without_a_reference_figure(name):
    assert recalculated(lines_of(Y3, **{name: 6})) is None


def test_a_named_item_beside_the_statement_of_none_has_no_reference_figure():
    assert any(name_of(row) == "noncash_loss_on_disposal_of_equipment" for row in lines_of(Y3))
    assert recalculated(lines_of(Y3), stating=("noncash_other_named_items",)) is None


# Only identifiers change when the identifiers are replaced


@pytest.mark.parametrize("year", ALL_YEARS, ids=lambda year: year.label)
def test_a_rerun_with_only_the_issuer_listing_and_bundle_replaced_is_identical_apart_from_identifiers(year):
    other = tables.Identity(
        bundle_id="bundle-synthetic-issuer-b", frozen_at=IDENTITY.frozen_at, cutoff=IDENTITY.cutoff,
        entity_id="SYNTHETIC-ISSUER-B", listing_id="SYNB.TEST",
    )
    first, second = example_run(year), example_run(year, identity=other)
    assert second.inputs.provenance.bundle_id == other.bundle_id
    assert {row.entity_id for item in second.inputs.tables if item.table_id == "house_lines" for row in item.rows} == {
        other.entity_id}
    # Values, contexts, statuses, reasons and the trace with its cited rows are the same.
    assert first.outputs == second.outputs and first.trace == second.trace and first.checks == second.checks
    assert first.descriptor == second.descriptor and first.assumptions == second.assumptions
    # The evidence differs only in the fingerprint of the inputs, which hold the identifiers.
    fingerprint = {"input_fingerprint"}
    assert [item.model_dump(exclude=fingerprint) for item in first.verification] == [
        item.model_dump(exclude=fingerprint) for item in second.verification]
    assert first.inputs.fingerprint() != second.inputs.fingerprint()
    result = "".join(item.model_dump_json() for item in (*second.outputs, *second.trace))
    for identifier in (IDENTITY.entity_id, IDENTITY.listing_id, IDENTITY.bundle_id, other.entity_id, other.listing_id,
                       other.bundle_id):
        assert identifier not in result
    assert year_is_verified(second)


# The reference does not import the method


def imported_modules(path, module):
    """The absolute names of the modules a source file imports, relative imports resolved."""
    package = module.split(".")[:-1]
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"), filename=str(path))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = package[:len(package) - node.level + 1] if node.level else []
            source = ".".join([*base, *([node.module] if node.module else [])])
            names.add(source)
            names.update(f"{source}.{alias.name}" for alias in node.names)
    return names


def test_the_reference_module_imports_nothing_from_the_method_package():
    path = Path(reference_module.__file__)
    imported = imported_modules(path, reference_module.__name__)
    assert f"{PACKAGE}.contracts.inputs" in imported and f"{PACKAGE}.verification.reference" in imported
    assert not [name for name in imported if name.startswith(f"{PACKAGE}.models")]
    # No import by name at run time either.
    tree = ast.parse(path.read_text(encoding="utf-8"))
    called = {node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", "")
              for node in ast.walk(tree) if isinstance(node, ast.Call)}
    assert called.isdisjoint({"__import__", "import_module", "exec", "eval"})


def test_loading_the_reference_loads_no_module_of_the_method_package():
    script = (
        "import sys\n"
        f"import {reference_module.__name__}\n"
        f"print(*sorted(name for name in sys.modules if name.startswith('{PACKAGE}.models.issuer')))\n"
    )
    root = Path(reference_module.__file__).parents[4]
    done = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, check=True,
                          env={"PYTHONPATH": str(root)}, timeout=120)
    assert done.stdout.strip() == ""


def test_the_import_check_finds_an_import_of_the_method_package(tmp_path):
    path = tmp_path / "reference.py"
    path.write_text("from ...models.issuer.annual_fcf_lines import LINE_RULES\nfrom ...models import issuer\n",
                    encoding="utf-8")
    found = imported_modules(path, reference_module.__name__)
    assert f"{PACKAGE}.models.issuer.annual_fcf_lines" in found and f"{PACKAGE}.models.issuer" in found
