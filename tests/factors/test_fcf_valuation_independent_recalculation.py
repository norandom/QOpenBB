"""The independent reference recalculates what `issuer_fcf_valuation@1` calculates, by another route.

"Verified" means that two calculations agree. The method discounts each year's equity cash
flow and the terminal value in closed form, by a power of one plus the cost of equity. The
reference rolls value back from the end of year five one year at a time: the value at the
end of a year is the value at the end of the next year plus that year's cash flow, over one
plus the cost of equity. It also states the year-six cash flow its own way, as year five's
lines repeated plus growth on what grows.

Sums and products are compared exactly. The terminal value, the two present values and the
equity value rest on a division and are compared within the tolerance the reference
declares (decision 64). These tests run the example with the reference bound, change the
discount step, a term or one output in a test double and expect the comparison to refuse it,
pin the tolerance from both sides, run the cases of the design and a grid of rates, show
what the saved evidence states when the method withholds, and rerun the valuation with only
the identifiers replaced.

"Verified" is not "validated": that word is for a fiscal year that ties to its report
anchors, and no anchor is read here. The reference shares the snapshot and the contracts
with the method and imports nothing from the method package, which the last tests prove.

Tables come from the shared builder under `.kiro/specs/equity-analysis-storybook/input-mapping.md`.
"""

import ast
import subprocess
import sys
from datetime import UTC, datetime
from decimal import ROUND_HALF_EVEN, Context, localcontext
from decimal import Decimal as D
from pathlib import Path

import pytest
import qopenbb_data.modeling.verification.issuer.fcf_valuation_reference as reference_module
from fixtures import issuer_example_data as data
from fixtures import issuer_example_tables as tables
from qopenbb_data.modeling.contracts.checks import Tolerance
from qopenbb_data.modeling.contracts.inputs import AssumptionSet
from qopenbb_data.modeling.contracts.v2 import InputSnapshotV2, ModelRunV2, OutputResultV2
from qopenbb_data.modeling.models.issuer.fcf_valuation import OUTPUT_IDS, FcfValuation
from qopenbb_data.modeling.models.protocol_v2 import CandidateResultV2
from qopenbb_data.modeling.validation.lifecycle import evaluate_run
from qopenbb_data.modeling.verification.issuer.fcf_valuation_reference import fcf_valuation_reference
from qopenbb_data.modeling.verification.reference import Reference

IDENTITY = tables.EXAMPLE_IDENTITY
YEAR_TABLES = tuple(f"annual_fcf_year_{number}" for number in range(1, 6))
FCFE = tuple(f"equity_cash_flow_year_{number}" for number in range(1, 6))
YEAR_SIX = "year_six_equity_cash_flow"
# Sums and products: compared exactly.
EXACT = (*FCFE, YEAR_SIX)
# Figures that rest on a division: compared within the declared tolerance.
QUOTIENTS = ("terminal_value", "present_value_explicit_years", "present_value_terminal_value", "equity_value")
MONEY = (*EXACT, *QUOTIENTS)
NOTES = ("excess_cash_note", "preferred_equity_note")
# What rests on the terminal value.
TERMINAL = ("terminal_value", "present_value_terminal_value", "equity_value")
# What uses a rate: everything but the five equity cash flows and the notes.
RATED = (YEAR_SIX, *QUOTIENTS)
MISMATCHED = "Independent comparison mismatched"
NO_FIGURE = "Independent calculation has insufficient evidence"
PACKAGE = "qopenbb_data.modeling"
FLAT = {"leverage_policy": {"value": "debt_held_flat"}}
# One part in 1E30 of the recalculated figure (owner decision 71).
TOLERANCE = D("1E-30")
# The year-five lines that recur in year six, in the statement sign of the mapping.
RECURRING = (
    "net_income", "da_ppe", "da_intangibles", "da_right_of_use", "noncash_stock_compensation",
    "noncash_stock_compensation_cash_settled", "noncash_deferred_tax", "noncash_impairment",
    "noncash_other_named_items", "stock_compensation_cash_paid", "capex_ppe", "capex_intangibles", "lease_principal",
)
OWC = "closing_operating_working_capital"


# Variants of the builder's snapshot and assumptions, each rebuilt through the contract.


def row_of(by_table, year, line):
    return next(row for row in by_table[YEAR_TABLES[year - 1]]["rows"] if row["metric_id"] == f"issuer_annual_fcf.{line}")


def restated(year, line, value=None, context=None, **fields):
    """Change one predecessor row: its value, parts of its financial context, or other fields."""
    def change(by_table):
        row = row_of(by_table, year, line)
        if value is not None:
            row["value"] = D(str(value))
        row["context"] |= context or {}
        row |= fields
    return change


def dropped(year, line):
    def change(by_table):
        table = by_table[YEAR_TABLES[year - 1]]
        table["rows"] = [row for row in table["rows"] if row["metric_id"] != f"issuer_annual_fcf.{line}"]
    return change


def of_listing(listing, years=range(1, 6)):
    """Every row of the given years' tables stated for another listing."""
    def change(by_table):
        for year in years:
            for row in by_table[YEAR_TABLES[year - 1]]["rows"]:
                row["entity_id"] = listing
    return change


def snapshot_of(*changes, identity=IDENTITY):
    document = tables.valuation_snapshot(identity).model_dump()
    by_table = {table["table_id"]: table for table in document["tables"]}
    for change in changes:
        change(by_table)
    return InputSnapshotV2.model_validate(document)


def stated(*, without=(), **changed):
    """The valuation's assumptions without those named, and with fields of others changed or new ones added."""
    document = tables.valuation_assumptions().model_dump()
    kept = {item["assumption_id"]: item for item in document["assumptions"] if item["assumption_id"] not in without}
    for name, fields in changed.items():
        new = {"assumption_id": name, "origin": "user_supplied", "rationale": "Stated by the analyst", "author": data.AUTHOR}
        kept[name] = kept.get(name, new) | fields
    document["assumptions"] = list(kept.values())
    return AssumptionSet.model_validate(document)


def decimal(value, **fields):
    return {"value_type": "decimal", "value": D(str(value))} | fields


def rates(cost, growth, **changed):
    return stated(cost_of_equity=decimal(cost), terminal_growth=decimal(growth), **changed)


def run_of(snapshot=None, assumptions=None, *, method=None):
    """Evaluate the method with the installed lifecycle and its independent reference bound."""
    model = method or FcfValuation()
    return evaluate_run(
        model.describe(), snapshot or snapshot_of(), assumptions or stated(), run_id="0" * 32, owner_id="owner-1",
        created_at=datetime(2026, 4, 1, 9, 0, tzinfo=UTC), rules=(),
        calculate=lambda inputs, assumption_set, eligible: model.calculate(inputs, assumption_set),
        reference=fcf_valuation_reference(), candidate_class=CandidateResultV2, output_class=OutputResultV2,
        run_class=ModelRunV2,
    )


def outputs_of(run):
    return {output.output_id: output for output in run.outputs}


def values_of(run):
    return {output.output_id: output.value for output in run.outputs}


def statuses_of(run):
    return {output.output_id: output.status for output in run.outputs}


def evidence_of(run):
    return {item.output_id: item for item in run.verification}


def is_verified(run):
    """Whether every output of the valuation is shown and agrees with the recalculation."""
    return set(statuses_of(run).values()) == {"verified"} and {
        item.status for item in run.verification} == {"match"}


def recalculated(output_id, snapshot=None, assumptions=None):
    """The reference's own figure, asked directly as the lifecycle asks it."""
    return fcf_valuation_reference().calculations[output_id](snapshot or snapshot_of(), assumptions or stated())


def shown(value):
    """A figure at the 38 significant digits a result can state."""
    return Context(prec=38, rounding=ROUND_HALF_EVEN).plus(value)


def wide(calculate):
    """Evaluate at a precision far beyond the result's 38 digits."""
    with localcontext() as context:
        context.prec = 120
        return calculate()


class Changed:
    """Test double: the method with some of its output values replaced after the calculation.

    `change` receives the honest values by output and returns the replaced ones.
    """

    def __init__(self, change):
        self.change = change

    def describe(self):
        return FcfValuation().describe()

    def calculate(self, inputs, assumptions):
        result = FcfValuation().calculate(inputs, assumptions)
        replaced = self.change({output.output_id: output.value for output in result.outputs})
        outputs = tuple(
            output.model_copy(update={"value": replaced[output.output_id]}) if output.output_id in replaced else output
            for output in result.outputs
        )
        return CandidateResultV2(outputs=outputs, trace=result.trace)


def altered(output_id, alter):
    return Changed(lambda values: {output_id: alter(values[output_id])})


# A valuation in which every term of year six is non-zero, so that each sign can be turned:
# year five also has cash-settled awards with the cash paid for them, an impairment and
# another named item, a gain. Its recurring lines add to 76, so year six is
# 76 x 1.02 - 0.02 x 140 + 0.02 x 100 = 76.72.
EVERY_TERM = {"noncash_stock_compensation_cash_settled": 3, "noncash_impairment": 2, "noncash_other_named_items": -1,
              "stock_compensation_cash_paid": -2}


def every_term_snapshot():
    return snapshot_of(*(restated(5, line, value) for line, value in EVERY_TERM.items()))


@pytest.fixture(scope="module")
def example():
    return run_of()


# The example verifies


def test_every_output_of_the_example_valuation_is_verified_by_the_independent_recalculation(example):
    values = values_of(example)
    assert [values[name] for name in FCFE] == [D(55), D(68), D(61), D(53), D(68)]
    assert values[YEAR_SIX] == D("74.68")
    assert [values[name].quantize(D("0.01")) for name in QUOTIENTS] == [
        D("1066.86"), D("236.54"), D("693.38"), D("939.92")]
    assert (values["excess_cash_note"], values["preferred_equity_note"]) == (
        "excess cash: analyst estimate of cash above operating needs", "preferred equity: none")
    assert tuple(values) == OUTPUT_IDS == (*MONEY, *NOTES)
    assert set(statuses_of(example).values()) == {"verified"}
    assert {item.status for item in example.verification} == {"match"}
    assert is_verified(example)


def test_sums_are_compared_exactly_and_quotients_within_the_declared_tolerance(example):
    evidence = evidence_of(example)
    assert all("using exact equality" in evidence[name].explanation for name in EXACT)
    assert all("using absolute 0 at scale 0, relative 1E-30" in evidence[name].explanation for name in QUOTIENTS)
    assert all("exact equality" in evidence[name].explanation for name in NOTES)
    # The evidence states both figures and the unit (requirement 6.5).
    figure = values_of(example)["terminal_value"]
    assert f"Observed {figure}, expected {figure} in currency" in evidence["terminal_value"].explanation


def test_the_reference_recalculates_every_output_and_declares_the_tolerance_of_the_quotients_only():
    reference = fcf_valuation_reference()
    assert isinstance(reference, Reference)
    assert reference.version == FcfValuation().describe().reference_version
    assert set(reference.calculations) == set(OUTPUT_IDS)
    # Decision 64: the tolerance lives with the reference binding. It is relative, because an
    # amount has no fixed magnitude or scale that an absolute bound could be stated in.
    assert dict(reference.tolerances) == dict.fromkeys(
        QUOTIENTS, Tolerance(unit="currency", scale=0, absolute=D(0), relative=TOLERANCE))
    assert FcfValuation().describe().parameters == ()


def test_the_reference_gives_the_examples_figures_by_rolling_back_one_year_at_a_time(example):
    # The example document's own check: start at the terminal value and step back through the five years.
    def rolled():
        value = D("74.68") / D("0.07")
        for cash in (D(68), D(53), D(61), D(68), D(55)):
            value = (cash + value) / D("1.09")
        return value
    both = wide(lambda: recalculated("present_value_explicit_years") + recalculated("present_value_terminal_value"))
    assert abs(both - wide(rolled)) < D("1e-33")
    assert recalculated("equity_value") == shown(wide(lambda: both + 30 - 20))
    assert {name: recalculated(name) for name in OUTPUT_IDS} == values_of(example)


def test_verified_is_not_validated(example):
    # No output of the valuation is a validation status, and the reference reads no report anchor.
    assert is_verified(example)
    assert not [name for name in OUTPUT_IDS if "validat" in name]
    assert {table.table_id for table in example.inputs.tables} == set(YEAR_TABLES)


# A changed discount step is refused


def discounted_one_year_more(values):
    """The terminal value discounted six years instead of five, and the equity value built on it."""
    wrong = shown(wide(lambda: values["terminal_value"] / D("1.09") ** 6))
    equity = shown(wide(lambda: values["equity_value"] - values["present_value_terminal_value"] + wrong))
    return {"present_value_terminal_value": wrong, "equity_value": equity}


def paid_at_the_start_of_each_year(values):
    """Each year's cash flow discounted one year less, as if paid at the start of its year."""
    wrong = shown(wide(lambda: values["present_value_explicit_years"] * D("1.09")))
    equity = shown(wide(lambda: values["equity_value"] - values["present_value_explicit_years"] + wrong))
    return {"present_value_explicit_years": wrong, "equity_value": equity}


def discounted_at_another_rate(values):
    """Year three's cash flow discounted at 10 percent instead of 9 for its three years."""
    step = wide(lambda: values[FCFE[2]] / D("1.10") ** 3 - values[FCFE[2]] / D("1.09") ** 3)
    return {name: shown(wide(lambda name=name: values[name] + step))
            for name in ("present_value_explicit_years", "equity_value")}


@pytest.mark.parametrize(("change", "refused"), [
    (discounted_one_year_more, ("present_value_terminal_value", "equity_value")),
    (paid_at_the_start_of_each_year, ("present_value_explicit_years", "equity_value")),
    (discounted_at_another_rate, ("present_value_explicit_years", "equity_value")),
], ids=["terminal-value-six-years", "start-of-year-payment", "one-year-at-another-rate"])
def test_a_changed_discount_step_in_a_test_double_leaves_the_run_unverified(change, refused, example):
    run = run_of(method=Changed(change))
    outputs, evidence = outputs_of(run), evidence_of(run)
    for name in refused:
        # The lifecycle does not show a figure its recalculation contradicts.
        assert (outputs[name].status, outputs[name].value, outputs[name].reason) == ("withheld", None, MISMATCHED)
        assert evidence[name].status == "mismatch"
        assert f"expected {values_of(example)[name]} in currency" in evidence[name].explanation
    assert not is_verified(run)
    assert {outputs[name].status for name in OUTPUT_IDS if name not in refused} == {"verified"}


def test_a_terminal_value_over_the_cost_of_equity_alone_is_refused(example):
    # Without growth in the denominator: 74.68 / 0.09.
    run = run_of(method=altered("terminal_value", lambda value: shown(wide(lambda: D("74.68") / D("0.09")))))
    assert outputs_of(run)["terminal_value"].reason == MISMATCHED and not is_verified(run)


# The tolerance is pinned from both sides


@pytest.mark.parametrize("output_id", QUOTIENTS)
@pytest.mark.parametrize("direction", [1, -1], ids=["above", "below"])
def test_a_quotient_altered_by_just_more_than_the_tolerance_is_refused_and_by_just_less_is_accepted(
        output_id, direction, example):
    honest = values_of(example)[output_id]
    for share, accepted in (("1.0001", False), ("0.9999", True)):
        step = direction * D(share) * TOLERANCE
        run = run_of(method=altered(output_id, lambda value, step=step: shown(wide(lambda: value * (1 + step)))))
        output = outputs_of(run)[output_id]
        if accepted:
            assert (output.status, evidence_of(run)[output_id].status) == ("verified", "match"), share
            assert output.value != honest
        else:
            assert (output.status, output.value, output.reason) == ("withheld", None, MISMATCHED), share
            assert evidence_of(run)[output_id].status == "mismatch"
        assert {status for name, status in statuses_of(run).items() if name != output_id} == {"verified"}


@pytest.mark.parametrize("output_id", QUOTIENTS)
def test_a_quotient_stated_at_20_significant_digits_in_a_test_double_is_refused(output_id, example):
    # The bound holds a method to the stating rule of decision 63 down to the 30th digit.
    short = Context(prec=20, rounding=ROUND_HALF_EVEN)
    run = run_of(method=altered(output_id, short.plus))
    output = outputs_of(run)[output_id]
    assert len(short.plus(values_of(example)[output_id]).as_tuple().digits) == 20
    assert (output.status, output.value, output.reason) == ("withheld", None, MISMATCHED)
    assert evidence_of(run)[output_id].status == "mismatch"
    assert {status for name, status in statuses_of(run).items() if name != output_id} == {"verified"}


@pytest.mark.parametrize("output_id", EXACT)
@pytest.mark.parametrize("unit", [D(1), D("-1E-20"), D("1E-35")], ids=["one-more", "a-small-fraction-less", "last-digit"])
def test_a_sum_altered_by_any_amount_is_refused_because_it_has_no_tolerance(output_id, unit, example):
    run = run_of(method=altered(output_id, lambda value: wide(lambda: value + unit)))
    output = outputs_of(run)[output_id]
    assert (output.status, output.value, output.reason) == ("withheld", None, MISMATCHED)
    assert f"expected {values_of(example)[output_id]} in currency, using exact equality" in (
        evidence_of(run)[output_id].explanation)
    assert not is_verified(run)


@pytest.mark.parametrize("output_id", NOTES)
def test_a_note_with_another_wording_is_refused(output_id):
    run = run_of(method=altered(output_id, lambda text: text + " (estimated)"))
    assert outputs_of(run)[output_id].reason == MISMATCHED
    assert evidence_of(run)[output_id].status == "mismatch"


# Each term of year six


def test_a_valuation_with_every_term_of_year_six_non_zero_verifies():
    run = run_of(every_term_snapshot())
    assert values_of(run)[YEAR_SIX] == D("76.72")
    assert is_verified(run)


def year_six_terms():
    """What each term adds to the example's year-six cash flow with every term non-zero: g is 2 percent."""
    year_five = {row["metric_id"].removeprefix("issuer_annual_fcf."): row["value"]
                 for row in every_term_snapshot().model_dump()["tables"][4]["rows"]}
    terms = {line: year_five[line] * D("1.02") for line in RECURRING}
    return terms | {OWC: -D("0.02") * year_five[OWC], "terminal_net_borrowing": D("0.02") * D(100)}


def test_the_terms_of_year_six_add_to_the_cash_flow_the_method_and_the_reference_state():
    terms = year_six_terms()
    assert all(value != 0 for value in terms.values()) and len(terms) == 15
    assert sum(terms.values(), D(0)) == D("76.72") == recalculated(YEAR_SIX, every_term_snapshot())


@pytest.mark.parametrize("term", [*RECURRING, OWC, "terminal_net_borrowing"])
def test_each_term_of_year_six_with_its_sign_turned_is_refused(term):
    contribution = year_six_terms()[term]
    run = run_of(every_term_snapshot(), method=altered(YEAR_SIX, lambda value: value - 2 * contribution))
    turned = outputs_of(run)[YEAR_SIX]
    assert (turned.status, turned.value, turned.reason) == ("withheld", None, MISMATCHED)
    assert "expected 76.72 in currency, using exact equality" in evidence_of(run)[YEAR_SIX].explanation
    assert not is_verified(run)


@pytest.mark.parametrize("term", [*RECURRING, OWC, "terminal_net_borrowing"])
def test_each_term_of_year_six_left_out_is_refused(term):
    contribution = year_six_terms()[term]
    run = run_of(every_term_snapshot(), method=altered(YEAR_SIX, lambda value: value - contribution))
    assert outputs_of(run)[YEAR_SIX].reason == MISMATCHED


@pytest.mark.parametrize("year", range(1, 6))
def test_an_equity_cash_flow_without_its_net_borrowing_is_refused(year):
    # Years two and four borrow and repay 10; a borrowing of 7 is stated for the year under test.
    snapshot = snapshot_of(restated(year, "net_borrowing", 7))
    assert is_verified(run_of(snapshot))
    run = run_of(snapshot, method=altered(FCFE[year - 1], lambda value: value - 7))
    assert outputs_of(run)[FCFE[year - 1]].reason == MISMATCHED


# The cases of the design verify by the other route


def test_debt_held_flat_borrows_nothing_in_the_terminal_year_and_verifies():
    # Without the debt figure too: held flat, it is neither needed nor used.
    run = run_of(assumptions=stated(without=("debt_at_valuation_date",), **FLAT))
    assert values_of(run)[YEAR_SIX] == D("72.68")
    assert is_verified(run)
    # A method that still borrowed g times the debt would state 74.68.
    borrowed = run_of(assumptions=stated(**FLAT), method=altered(YEAR_SIX, lambda value: value + 2))
    assert outputs_of(borrowed)[YEAR_SIX].reason == MISMATCHED


def test_repayments_lower_the_debt_the_terminal_year_borrows_against_and_verify():
    # Debt at the end of year five is 100 + 10 - 40 - 10 = 60, so year six borrows 1.2 and not 2.
    run = run_of(snapshot_of(restated(3, "net_borrowing", -40)))
    values = values_of(run)
    assert (values[FCFE[2]], values[YEAR_SIX]) == (D(21), D("73.88"))
    assert is_verified(run)
    # A debt repaid in full borrows nothing (decision 66).
    repaid = run_of(snapshot_of(restated(3, "net_borrowing", -100)))
    assert values_of(repaid)[YEAR_SIX] == D("72.68") and is_verified(repaid)


@pytest.mark.parametrize(("growth", "year_six"), [("0", "74"), ("-0.02", "73.32"), ("-0.999", "139.934")],
                         ids=["zero-growth", "negative-growth", "growth-just-above-minus-100-percent"])
def test_zero_and_negative_growth_verify(growth, year_six):
    # Zero growth repeats year five: 77 + 43 + 7 + 1 - 51 - 3 = 74. A business shrinking by 2 percent releases
    # working capital and repays debt: 74 x 0.98 + 0.02 x 140 - 0.02 x 100 = 73.32.
    policy = FLAT if growth == "-0.999" else {}
    run = run_of(assumptions=rates("0.09", growth, **policy))
    assert values_of(run)[YEAR_SIX] == D(year_six)
    assert is_verified(run)


def test_the_rate_pair_of_8_and_3_percent_verifies_with_present_values_of_different_magnitude():
    run = run_of(assumptions=rates("0.08", "0.03"))
    values = values_of(run)
    assert values[YEAR_SIX] == D("75.02")
    assert values["present_value_terminal_value"] > 1000 > values["present_value_explicit_years"]
    assert is_verified(run)


def test_negative_cash_flows_and_a_negative_equity_value_verify():
    changes = [restated(year, "fcf", -90) for year in range(1, 6)]
    run = run_of(snapshot_of(*changes, restated(5, "net_income", -80)),
                 stated(noncontrolling_interest_value=decimal(500), **FLAT))
    values = values_of(run)
    assert values[FCFE[0]] == D(-90) and values[YEAR_SIX] < 0 and values["equity_value"] < 0
    assert is_verified(run)


def test_without_excess_cash_nothing_is_added_and_with_preferred_equity_it_is_deducted(example):
    run = run_of(assumptions=stated(without=("excess_cash", "preferred_equity_none"), preferred_equity=decimal(45)))
    values = values_of(run)
    assert (values["excess_cash_note"], values["preferred_equity_note"]) == (
        "no excess cash input: nothing added", "preferred equity deducted")
    assert values["equity_value"] == wide(lambda: values_of(example)["equity_value"] - 30 - 45)
    assert is_verified(run)
    # Each claim left out of the equity value is refused.
    for claim in (30, -20):
        forgotten = run_of(method=altered("equity_value", lambda value, claim=claim: value - claim))
        assert outputs_of(forgotten)["equity_value"].reason == MISMATCHED


@pytest.mark.parametrize("cost", ["0.06", "0.07", "0.08", "0.09", "0.10", "0.11", "0.12", "0.0731", "0.3333333333"])
def test_a_grid_of_rate_pairs_verifies_everywhere_without_a_mismatch_from_rounding(cost):
    for growth in ("-0.01", "0", "0.005", "0.01", "0.015", "0.02", "0.025", "0.03", "0.035", "0.04", "0.0123456789"):
        run = run_of(assumptions=rates(cost, growth, **FLAT))
        assert is_verified(run), (cost, growth, statuses_of(run))


@pytest.mark.parametrize("cost", ["0.0000001", "0.001", "1", "9", "250"])
def test_extreme_costs_of_equity_verify(cost):
    run = run_of(assumptions=rates(cost, "0", **FLAT))
    assert is_verified(run), statuses_of(run)


def test_amounts_of_many_digits_verify_exactly():
    # 38 digits in a cash flow, and a year five whose lines differ by 27 orders of magnitude.
    changes = (restated(2, "fcf", "12345678901234567890.123456789012345"),
               restated(2, "net_borrowing", "0.000000000000000001"),
               restated(5, "net_income", "77.000000000000000000000000001"),
               restated(4, "fcf", "-0.000000000000000000000000000000000001"))
    run = run_of(snapshot_of(*changes), stated(**FLAT))
    values = values_of(run)
    assert values[FCFE[1]] == D("12345678901234567890.123456789012345001")
    # Held flat, year six is 74.000000000000000000000000001 x 1.02 - 0.02 x 140.
    assert values[YEAR_SIX] == D("72.68000000000000000000000000102")
    assert values[FCFE[3]] == D("-10.000000000000000000000000000000000001")
    assert is_verified(run)
    last_digit = run_of(snapshot_of(*changes), stated(**FLAT), method=altered(FCFE[1], lambda value: value + D("1E-18")))
    assert outputs_of(last_digit)[FCFE[1]].reason == MISMATCHED


def test_amounts_at_another_scale_and_magnitude_verify(example):
    # The tolerance is relative, so it means the same for amounts in units as for amounts in millions.
    def scaled(by_table):
        for table in by_table.values():
            for row in table["rows"]:
                row["value"] = row["value"] * D(1_000_000)
                row["context"]["scale"] = 0
    amounts = {name: decimal(value) for name, value in (
        ("debt_at_valuation_date", 100_000_000), ("noncontrolling_interest_value", 20_000_000),
        ("excess_cash", 30_000_000))}
    run = run_of(snapshot_of(scaled), stated(valuation_scale={"value": 0}, **amounts))
    assert values_of(run)[YEAR_SIX] == D(74_680_000)
    assert values_of(run)["equity_value"] == wide(lambda: values_of(example)["equity_value"] * 1_000_000)
    assert is_verified(run)


# What the evidence states when the method withholds


def test_rows_of_another_listing_than_the_snapshots_own_have_no_reference_figure():
    # Decision 67: rows that agree with each other can still be another issuer's, so no figure is stored.
    snapshot = snapshot_of(of_listing("SYNB.TEST"))
    assert all(recalculated(name, snapshot) is None for name in OUTPUT_IDS)
    run = run_of(snapshot)
    assert {item.status for item in run.verification} == {"unavailable"}
    assert {item.explanation for item in run.verification} == {NO_FIGURE}
    # Decision 72: the method withholds every output, because the rows are not of the snapshot's own listing.
    assert set(statuses_of(run).values()) == {"withheld"}
    assert set(values_of(run).values()) == {None}
    one_year = snapshot_of(of_listing("SYNB.TEST", years=(3,)))
    assert all(recalculated(name, one_year) is None for name in OUTPUT_IDS)
    assert set(values_of(run_of(one_year)).values()) == {None}


@pytest.mark.parametrize("change", [
    dropped(4, "net_borrowing"), dropped(5, "lease_principal"), dropped(1, "fcf"),
    restated(2, "net_income", context={"currency": "XXX"}),
    lambda by_table: by_table[YEAR_TABLES[2]].update(rows=[]),
], ids=["no-net-borrowing", "no-line-of-year-five", "no-fcf", "two-currencies", "a-year-missing"])
def test_a_valuation_the_reference_cannot_read_by_its_own_statement_has_no_reference_figure(change):
    snapshot = snapshot_of(change)
    assert all(recalculated(name, snapshot) is None for name in OUTPUT_IDS)
    run = run_of(snapshot)
    assert set(values_of(run).values()) == {None} and set(statuses_of(run).values()) == {"withheld"}
    assert {item.status for item in run.verification} == {"unavailable"}


@pytest.mark.parametrize("growth", ["0.09", "0.12"], ids=["g equal to the cost of equity", "g above the cost of equity"])
def test_growth_at_or_above_the_cost_of_equity_has_no_reference_figure_for_what_rests_on_the_terminal_value(growth):
    run = run_of(assumptions=rates("0.09", growth))
    statuses, evidence = statuses_of(run), evidence_of(run)
    for name in TERMINAL:
        assert recalculated(name, assumptions=rates("0.09", growth)) is None
        assert (statuses[name], evidence[name].status, evidence[name].explanation) == (
            "withheld", "unavailable", NO_FIGURE)
    # The explicit years do not rest on the terminal value and stay verified.
    assert {statuses[name] for name in OUTPUT_IDS if name not in TERMINAL} == {"verified"}


@pytest.mark.parametrize(("cost", "growth"), [("0", "-0.5"), ("-0.01", "-0.5"), ("0.09", "-1"), ("0.09", "-1.5")],
                         ids=["cost-zero", "cost-negative", "growth-minus-100-percent", "growth-below-minus-100-percent"])
def test_a_rate_out_of_bounds_has_no_reference_figure_for_what_uses_a_rate(cost, growth):
    # Decision 65. The method withholds the whole valuation; the reference judges the rates and no more.
    assumptions = rates(cost, growth)
    run = run_of(assumptions=assumptions)
    assert set(values_of(run).values()) == {None}
    evidence = evidence_of(run)
    assert {evidence[name].status for name in RATED} == {"unavailable"}
    assert all(recalculated(name, assumptions=assumptions) is None for name in RATED)
    # Decision 67: a figure that needs no rate is stated in the evidence as a mismatch, and is not shown.
    assert {evidence[name].status for name in (*FCFE, *NOTES)} == {"mismatch"}
    assert "Calculated value was withheld, expected 55 in currency" in evidence[FCFE[0]].explanation


def test_an_excess_cash_input_that_is_no_amount_adds_nothing_readable_to_the_reference_either():
    assumptions = stated(excess_cash={"value_type": "text", "value": "thirty"})
    assert recalculated("equity_value", assumptions=assumptions) is None
    run = run_of(assumptions=assumptions)
    assert set(values_of(run).values()) == {None}
    assert evidence_of(run)["equity_value"].status == "unavailable"


def test_a_snapshot_that_records_no_listing_has_no_reference_figure():
    document = tables.valuation_snapshot(IDENTITY).model_dump()
    document["provenance"]["query"] = [pair for pair in document["provenance"]["query"] if pair[0] != "listing_id"]
    snapshot = InputSnapshotV2.model_validate(document)
    assert all(recalculated(name, snapshot) is None for name in OUTPUT_IDS)


def test_a_present_value_exactly_half_way_between_two_last_places_is_refused_as_a_mismatch():
    # At a cost of equity of 20 percent, 19E-38 / 1.2 - 12E-38 / 1.44 is exactly 7.5E-38. Neither term has a
    # finite expansion, so the closed form lands just below the half and states 7E-38; the roll-back is exact
    # at every step and states 8E-38, half-even. One unit of the last place is far outside one part in 1E30
    # of so small a figure, so the honest figure is withheld; nothing wrong is shown.
    zeroed = [restated(5, line, 0) for line in (*RECURRING, OWC)]
    flows = [restated(year, "net_borrowing", 0) for year in range(1, 6)]
    flows += [restated(1, "fcf", "19E-38"), restated(2, "fcf", "-12E-38"), *(restated(year, "fcf", 0) for year in (3, 4, 5))]
    snapshot = snapshot_of(*zeroed, *flows)
    assumptions = rates("0.2", 0, noncontrolling_interest_value=decimal(0), **FLAT)
    assert recalculated("present_value_explicit_years", snapshot, assumptions) == D("8E-38")
    run = run_of(snapshot, assumptions)
    refused = outputs_of(run)["present_value_explicit_years"]
    assert (refused.status, refused.value, refused.reason) == ("withheld", None, MISMATCHED)
    assert "Observed 7E-38, expected 8E-38" in evidence_of(run)["present_value_explicit_years"].explanation
    # No output declares the outputs it is built from, so the equity value built on it still verifies.
    assert statuses_of(run)["equity_value"] == "verified"


def test_a_negative_debt_at_the_end_of_year_five_has_no_reference_figure_for_year_six():
    # Decision 66: 100 + 10 - 130 - 10 is a net lending position under the policy "debt grows with g".
    snapshot = snapshot_of(restated(3, "net_borrowing", -130))
    run = run_of(snapshot)
    statuses, evidence = statuses_of(run), evidence_of(run)
    for name in (YEAR_SIX, *TERMINAL):
        assert recalculated(name, snapshot) is None
        assert (statuses[name], evidence[name].status) == ("withheld", "unavailable")
    assert {statuses[name] for name in (*FCFE, "present_value_explicit_years", *NOTES)} == {"verified"}
    assert is_verified(run_of(snapshot, stated(**FLAT)))


@pytest.mark.parametrize(("assumptions", "without_figure"), [
    (stated(without=("cost_of_equity",)), RATED),
    (stated(without=("terminal_growth",)), RATED),
    (stated(cost_of_equity={"value_type": "text", "value": "nine percent"}), RATED),
    (stated(without=("leverage_policy",)), (YEAR_SIX, *TERMINAL)),
    (stated(leverage_policy={"value": "debt_follows_a_target"}), (YEAR_SIX, *TERMINAL)),
    (stated(without=("debt_at_valuation_date",)), (YEAR_SIX, *TERMINAL)),
    (stated(without=("noncontrolling_interest_value",)), ("equity_value",)),
    (stated(without=("preferred_equity_none",)), ("equity_value", "preferred_equity_note")),
    (stated(preferred_equity=decimal(5)), ("equity_value", "preferred_equity_note")),
    (stated(preferred_equity_none={"value": False}), ("equity_value", "preferred_equity_note")),
], ids=["no-cost-of-equity", "no-growth", "a-rate-in-words", "no-policy", "unknown-policy", "no-debt",
        "no-noncontrolling-value", "preferred-not-stated", "preferred-stated-twice", "preferred-none-false"])
def test_a_missing_input_has_no_built_in_default_in_the_reference_either(assumptions, without_figure):
    run = run_of(assumptions=assumptions)
    assert set(values_of(run).values()) == {None}
    for name in OUTPUT_IDS:
        assert (recalculated(name, assumptions=assumptions) is None) == (name in without_figure), name
    assert {evidence_of(run)[name].status for name in without_figure} == {"unavailable"}


def test_a_fault_only_the_method_judges_leaves_the_references_figure_in_the_evidence_as_a_mismatch():
    # Decision 67. FCF of year two without the basis tag `after_interest`: the reference adds the rows it is given.
    run = run_of(snapshot_of(restated(2, "fcf", context={"basis": None})))
    assert set(values_of(run).values()) == {None} and set(statuses_of(run).values()) == {"withheld"}
    assert "basis" in outputs_of(run)[FCFE[1]].reason
    evidence = evidence_of(run)
    assert {item.status for item in run.verification} == {"mismatch"}
    assert "Calculated value was withheld, expected 68 in currency" in evidence[FCFE[1]].explanation
    assert "Calculated text was withheld although the independent value is available" in (
        evidence["preferred_equity_note"].explanation)


def test_a_figure_the_result_cannot_state_has_no_reference_figure_and_the_others_verify():
    # 9E+37 + 9E+37 is beyond what a result states (decision 61); nothing is rounded to fit.
    huge = D(9).scaleb(37)
    snapshot = snapshot_of(restated(2, "fcf", huge), restated(2, "net_borrowing", huge))
    run = run_of(snapshot, stated(**FLAT))
    statuses, evidence = statuses_of(run), evidence_of(run)
    withheld = (FCFE[1], "present_value_explicit_years", "equity_value")
    for name in withheld:
        assert recalculated(name, snapshot, stated(**FLAT)) is None
        assert (statuses[name], evidence[name].status) == ("withheld", "unavailable")
    assert {statuses[name] for name in OUTPUT_IDS if name not in withheld} == {"verified"}


def test_a_quotient_below_the_smallest_amount_a_result_states_has_no_reference_figure():
    zeroed = [restated(5, line, 0) for line in (*RECURRING[1:], OWC)]
    assumptions = rates(9, 0, **FLAT)
    # Year six is 1E-38; over a spread of 9 it is below the last place a result has.
    snapshot = snapshot_of(*zeroed, restated(5, "net_income", "1E-38"))
    assert recalculated(YEAR_SIX, snapshot, assumptions) == D("1E-38")
    assert all(recalculated(name, snapshot, assumptions) is None for name in TERMINAL)
    run = run_of(snapshot, assumptions)
    assert {evidence_of(run)[name].status for name in TERMINAL} == {"unavailable"}
    assert {statuses_of(run)[name] for name in OUTPUT_IDS if name not in TERMINAL} == {"verified"}
    # 7E-38 / 3 is stated at the last place, 2E-38, by both routes; an exact zero is a figure.
    small = run_of(snapshot_of(*zeroed, restated(5, "net_income", "7E-38")), rates(3, 0, **FLAT))
    assert (values_of(small)["terminal_value"], statuses_of(small)["terminal_value"]) == (D("2E-38"), "verified")
    assert evidence_of(small)["present_value_terminal_value"].status == "unavailable"
    zero = run_of(snapshot_of(*zeroed, restated(5, "net_income", 0)), rates(3, 0, **FLAT))
    assert values_of(zero)["terminal_value"] == D(0) and is_verified(zero)


def test_an_excess_cash_basis_too_long_for_a_note_is_not_compared_and_the_figures_verify():
    assumptions = stated(excess_cash=decimal(30, rationale="a" * 4090))
    run = run_of(assumptions=assumptions)
    statuses, evidence = statuses_of(run), evidence_of(run)
    assert (statuses["excess_cash_note"], evidence["excess_cash_note"].status) == ("withheld", "unavailable")
    assert recalculated("excess_cash_note", assumptions=assumptions) is None
    assert {statuses[name] for name in OUTPUT_IDS if name != "excess_cash_note"} == {"verified"}


# Only identifiers change when the identifiers are replaced


def test_a_rerun_with_only_the_issuer_listing_and_bundle_replaced_is_identical_apart_from_identifiers(example):
    other = tables.Identity(
        bundle_id="bundle-synthetic-issuer-b", frozen_at=IDENTITY.frozen_at, cutoff=IDENTITY.cutoff,
        entity_id="SYNTHETIC-ISSUER-B", listing_id="SYNB.TEST",
    )
    second = run_of(snapshot_of(identity=other))
    assert second.inputs.provenance.bundle_id == other.bundle_id
    assert {row.entity_id for table in second.inputs.tables for row in table.rows} == {other.listing_id}
    # Values, contexts, statuses and reasons are the same.
    assert example.outputs == second.outputs and example.checks == second.checks
    assert example.descriptor == second.descriptor and example.assumptions == second.assumptions
    # A trace cites predecessor rows, whose record IDs are a digest of the parent run and so of the listing.
    cited = {"source_record_ids"}
    assert [entry.model_dump(exclude=cited) for entry in example.trace] == [
        entry.model_dump(exclude=cited) for entry in second.trace]
    # The evidence differs only in the fingerprints of what holds the identifiers.
    fingerprints = {"input_fingerprint", "output_fingerprint"}
    assert [item.model_dump(exclude=fingerprints) for item in example.verification] == [
        item.model_dump(exclude=fingerprints) for item in second.verification]
    assert example.inputs.fingerprint() != second.inputs.fingerprint()
    result = "".join(item.model_dump_json() for item in (*second.outputs, *second.trace, *second.verification))
    for identifier in (IDENTITY.entity_id, IDENTITY.listing_id, IDENTITY.bundle_id, other.entity_id, other.listing_id,
                       other.bundle_id):
        assert identifier not in result
    assert is_verified(second)


def test_the_recalculation_does_not_depend_on_the_order_of_the_rows_or_of_the_assumptions(example):
    def reverse(by_table):
        for table in by_table.values():
            table["rows"] = list(reversed(table["rows"]))
    document = stated().model_dump()
    document["assumptions"] = list(reversed(document["assumptions"]))
    run = run_of(snapshot_of(reverse), AssumptionSet.model_validate(document))
    assert values_of(run) == values_of(example) and is_verified(run)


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
    # It shares no helper with the annual FCF reference or any other module of its own folder either.
    assert not [name for name in imported if name.startswith(f"{PACKAGE}.verification.issuer")]
    # No import by name at run time either.
    tree = ast.parse(path.read_text(encoding="utf-8"))
    called = {node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", "")
              for node in ast.walk(tree) if isinstance(node, ast.Call)}
    assert called.isdisjoint({"__import__", "import_module", "exec", "eval"})


def test_loading_the_reference_loads_no_module_of_the_method_package():
    script = (
        "import sys\n"
        f"import {reference_module.__name__} as module\n"
        "module.fcf_valuation_reference()\n"
        f"print(*sorted(name for name in sys.modules if name.startswith('{PACKAGE}.models.issuer')))\n"
    )
    root = Path(reference_module.__file__).parents[4]
    done = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, check=True,
                          env={"PYTHONPATH": str(root)}, timeout=120)
    assert done.stdout.strip() == ""


def test_the_import_check_finds_an_import_of_the_method_package(tmp_path):
    path = tmp_path / "reference.py"
    path.write_text("from ...models.issuer.fcf_valuation_inputs import RECURRING\nfrom ...models import issuer\n",
                    encoding="utf-8")
    found = imported_modules(path, reference_module.__name__)
    assert f"{PACKAGE}.models.issuer.fcf_valuation_inputs" in found and f"{PACKAGE}.models.issuer" in found
