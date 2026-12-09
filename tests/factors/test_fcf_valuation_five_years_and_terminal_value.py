"""`issuer_fcf_valuation@1` values five projected years and a terminal value at the cost of equity.

The equity cash flow of a projected year is its FCF plus its net borrowing, in statement
sign, paid out in full and discounted from the end of the year to the last actual fiscal
year end. The year-six cash flow grows year five's lines by g, deducts g times the closing
operating working capital and adds the terminal net borrowing the leverage policy gives.
The terminal value is that cash flow over the cost of equity less g. The equity value is
the two present values, plus excess cash only from an explicit input, less the value of
noncontrolling interests and preferred equity.

These tests run the example through the installed lifecycle on the builder's valuation
snapshot, whose five tables hold the annual FCF results as predecessor rows, and check
each figure, its sign, unit, context and trace, each leverage policy, and each case in
which the valuation, or one figure of it, is withheld with its reason.

No independent reference is bound here, so a calculated output is "unverified": the word
"verified" belongs to the recalculation. Nothing here is "validated" either: that word is
for a fiscal year that ties to its report anchors.

Tables come from the shared builder under `.kiro/specs/equity-analysis-storybook/input-mapping.md`.
"""

from datetime import UTC, date, datetime
from decimal import Decimal as D
from decimal import localcontext
from pathlib import Path

import pytest
import qopenbb_data.modeling.models.issuer.fcf_valuation as method_module
import qopenbb_data.modeling.models.issuer.fcf_valuation_inputs as inputs_module
import qopenbb_data.modeling.models.issuer.fcf_valuation_outputs as outputs_module
from fixtures import issuer_example_data as data
from fixtures import issuer_example_tables as tables
from qopenbb_data.modeling.contracts.inputs import AssumptionSet
from qopenbb_data.modeling.contracts.v2 import InputSnapshotV2, ModelRunV2, OutputResultV2
from qopenbb_data.modeling.models.issuer.fcf_valuation import OUTPUT_IDS, FcfValuation
from qopenbb_data.modeling.models.protocol_v2 import CandidateResultV2
from qopenbb_data.modeling.validation.lifecycle import evaluate_run

IDENTITY = tables.EXAMPLE_IDENTITY
P1, P2, P3, P4, P5 = data.PROJECTED_YEARS
YEAR_TABLES = tuple(f"annual_fcf_year_{number}" for number in range(1, 6))
FCFE = tuple(f"equity_cash_flow_year_{number}" for number in range(1, 6))
MONEY = (*FCFE, "year_six_equity_cash_flow", "terminal_value", "present_value_explicit_years",
         "present_value_terminal_value", "equity_value")
NOTES = ("excess_cash_note", "preferred_equity_note")
# What rests on the terminal value, and what does not.
TERMINAL = ("terminal_value", "present_value_terminal_value", "equity_value")
CENT = D("0.01")
VALUATION_DATE = date(2025, 12, 31)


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


def added(year, rows):
    def change(by_table):
        table = by_table[YEAR_TABLES[year - 1]]
        table["rows"] = sorted([*table["rows"], *(row.model_dump() for row in rows)], key=lambda row: row["record_id"])
    return change


def moved(year, start, end, label):
    """Every row of the year's table restated to another fiscal period."""
    def change(by_table):
        for row in by_table[YEAR_TABLES[year - 1]]["rows"]:
            flow = row["context"]["quantity"] == "flow"
            row["context"] |= {"period_end": end, "fiscal_period": label} | ({"period_start": start} if flow else {})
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


def run_of(snapshot=None, assumptions=None):
    """Evaluate the method with the installed lifecycle, without rules or a reference: neither exists yet."""
    model = FcfValuation()
    return evaluate_run(
        model.describe(), snapshot or snapshot_of(), assumptions or stated(), run_id="0" * 32, owner_id="owner-1",
        created_at=datetime(2026, 4, 1, 9, 0, tzinfo=UTC), rules=(),
        calculate=lambda inputs, assumption_set, eligible: model.calculate(inputs, assumption_set),
        candidate_class=CandidateResultV2, output_class=OutputResultV2, run_class=ModelRunV2,
    )


def outputs_of(run):
    return {output.output_id: output for output in run.outputs}


def values_of(run):
    return {output.output_id: output.value for output in run.outputs}


def trace_of(run, output_id):
    (entry,) = [entry for entry in run.trace if entry.output_id == output_id]
    return entry


def record_ids(year, *lines):
    snapshot = snapshot_of()
    rows = next(table.rows for table in snapshot.tables if table.table_id == YEAR_TABLES[year - 1])
    return {row.record_id for row in rows if row.metric_id.removeprefix("issuer_annual_fcf.") in lines}


def total(*amounts):
    """An exact sum: the default context of 28 digits would round a 38-digit figure."""
    with localcontext() as wide:
        wide.prec = 120
        return sum(amounts, D(0))


def by_the_example(cash_flows, year_six, *, cost=D("0.09"), growth=D("0.02"), excess=D(30), claims=D(20)):
    """The example document's route, at a precision far beyond the result's 38 digits."""
    with localcontext() as wide:
        wide.prec = 120
        terminal = year_six / (cost - growth)
        explicit = sum((cash / (1 + cost) ** year for year, cash in enumerate(cash_flows, 1)), D(0))
        discounted = terminal / (1 + cost) ** 5
        return terminal, explicit, discounted, explicit + discounted + excess - claims


@pytest.fixture(scope="module")
def example():
    return run_of()


# The descriptor


def test_the_method_declares_its_identity_schema_tables_and_outputs_as_the_mapping_states():
    descriptor = FcfValuation().describe()
    assert (descriptor.model_id, descriptor.method_version) == ("issuer_fcf_valuation", "1")
    assert (descriptor.input_schema_id, descriptor.input_schema_version) == (tables.VALUATION_SCHEMA, "2")
    assert descriptor.period_types == ("scenario_year",)
    # One table per forecast year: two forecast results of one output would share the table key.
    assert descriptor.input_ids == YEAR_TABLES
    assert tuple(output.output_id for output in descriptor.outputs) == OUTPUT_IDS == (*MONEY, *NOTES)
    units = {output.output_id: (output.unit, output.value_type) for output in descriptor.outputs}
    assert all(units[name] == ("currency", "decimal") for name in MONEY)
    assert all(units[name] == ("note", "text") for name in NOTES)
    needs = {output.output_id: output.required_input_ids for output in descriptor.outputs}
    assert [needs[name] for name in FCFE] == [(table,) for table in YEAR_TABLES]
    assert all(needs[name] == YEAR_TABLES for name in MONEY[5:])
    assert descriptor.parameters == () and descriptor.rules == ()


def test_the_method_reads_exactly_the_lines_the_builder_puts_into_the_valuation_tables():
    assert set(inputs_module.LINES) == set(tables.VALUATION_OUTPUTS)
    assert inputs_module.YEAR_TABLES == YEAR_TABLES


# The example


def test_the_example_gives_the_equity_cash_flows_and_the_year_six_cash_flow_exactly(example):
    values = values_of(example)
    assert [values[name] for name in FCFE] == [D(55), D(68), D(61), D(53), D(68)]
    assert values["year_six_equity_cash_flow"] == D("74.68")
    assert all(output.status == "unverified" for output in example.outputs)


def test_the_example_gives_the_terminal_value_the_present_values_and_the_equity_value(example):
    values = values_of(example)
    shown = [values[name].quantize(CENT) for name in MONEY[6:]]
    assert shown == [D("1066.86"), D("236.54"), D("693.38"), D("939.92")]
    expected = by_the_example([D(55), D(68), D(61), D(53), D(68)], D("74.68"))
    for name, figure in zip(MONEY[6:], expected, strict=True):
        assert abs(values[name] - figure) < D("1e-30"), name


def test_a_quotient_is_stated_to_the_38_significant_digits_the_result_can_carry(example):
    values = values_of(example)
    for name in ("terminal_value", "present_value_explicit_years", "present_value_terminal_value"):
        assert len(values[name].as_tuple().digits) == 38, name
    # Each figure is built from the figures shown, so a reader reproduces it from the result alone.
    with localcontext() as wide:
        wide.prec = 120
        terminal = values["year_six_equity_cash_flow"] / D("0.07")
        discounted = values["terminal_value"] / D("1.09") ** 5
        explicit = sum((values[name] / D("1.09") ** year for year, name in enumerate(FCFE, 1)), D(0))
        assert abs(values["terminal_value"] - terminal) <= D("5e-35")
        assert abs(values["present_value_terminal_value"] - discounted) <= D("5e-36")
        assert abs(values["present_value_explicit_years"] - explicit) <= D("5e-36")
        # The equity value is the sum of shown figures and stated inputs, here within 38 digits and so exact.
        assert values["equity_value"] == (values["present_value_explicit_years"]
                                          + values["present_value_terminal_value"] + D(30) - D(20))


def test_every_value_is_a_decimal_and_no_float_enters_the_method(example):
    assert all(type(values_of(example)[name]) is D for name in MONEY)
    for module in (method_module, inputs_module, outputs_module):
        assert "float" not in Path(module.__file__).read_text(encoding="utf-8")


def test_each_output_states_currency_scale_period_and_the_valuation_date(example):
    outputs = outputs_of(example)
    for name in MONEY:
        context = outputs[name].context
        assert (context.unit, context.currency, context.scale) == ("currency", "XTS", 6), name
    for name, year in zip(FCFE, data.PROJECTED_YEARS, strict=True):
        context = outputs[name].context
        assert (context.quantity, context.period_start, context.period_end, context.fiscal_period) == (
            "flow", year.period_start, year.period_end, year.label)
        # The equity cash flow is after interest, which is why the cost of equity discounts it.
        assert context.basis == "after_interest"
    six = outputs["year_six_equity_cash_flow"].context
    assert (six.quantity, six.period_start, six.period_end, six.basis) == (
        "flow", date(2031, 1, 1), date(2031, 12, 31), "after_interest")
    terminal = outputs["terminal_value"].context
    assert (terminal.quantity, terminal.period_end, terminal.fiscal_period) == ("stock", P5.period_end, P5.label)
    # The equity value is shown as of the last actual fiscal year end, without roll-forward.
    assert tables.valuation_assumptions().effective_date == VALUATION_DATE
    for name in ("present_value_explicit_years", "present_value_terminal_value", "equity_value"):
        context = outputs[name].context
        assert (context.quantity, context.period_start, context.period_end) == ("stock", None, VALUATION_DATE), name
    for name in NOTES:
        context = outputs[name].context
        assert (context.unit, context.currency, context.scale, context.period_end) == ("note", None, 0, VALUATION_DATE)


def test_the_year_six_period_after_a_leap_day_year_end_ends_on_28_february():
    # Fiscal years ending in February, valued as of 28 February 2027; year five ends on 29 February 2032.
    starts = [date(year, 3, 1) for year in range(2027, 2032)]
    ends = [date(2028, 2, 29), date(2029, 2, 28), date(2030, 2, 28), date(2031, 2, 28), date(2032, 2, 29)]
    change = [moved(number, start, end, f"FY{end.year}")
              for number, (start, end) in enumerate(zip(starts, ends, strict=True), 1)]
    run = run_of(snapshot_of(*change), stated().model_copy(update={"effective_date": date(2027, 2, 28)}))
    six = outputs_of(run)["year_six_equity_cash_flow"].context
    assert (six.period_start, six.period_end) == (date(2032, 3, 1), date(2033, 2, 28))


# Statement sign


def test_a_repayment_is_a_negative_net_borrowing_and_lowers_the_equity_cash_flow(example):
    # Year two draws 10 and year four repays it: 58 + 10 and 63 - 10.
    values = values_of(example)
    assert data.EXPECTED_OUTPUTS[P4.label]["net_borrowing"] == D(-10)
    assert (values[FCFE[1]], values[FCFE[3]]) == (D(68), D(53))
    entry = trace_of(example, FCFE[3])
    assert {item.name: item.value for item in entry.substitutions} == {"fcf": D(63), "net_borrowing": D(-10)}


def test_repayments_lower_the_debt_the_terminal_year_borrows_against():
    # Debt at the end of year five is 100 + 0 + 10 - 30 - 10 + 0 = 70, so year six borrows 0.02 x 70.
    run = run_of(snapshot_of(restated(3, "net_borrowing", -30)))
    values = values_of(run)
    assert values[FCFE[2]] == D(31)
    assert values["year_six_equity_cash_flow"] == D("74.68") - D(2) + D("1.4")
    terms = {item.name: item.value for item in trace_of(run, "year_six_equity_cash_flow").substitutions}
    assert (terms["debt_at_end_of_year_five"], terms["terminal_net_borrowing"]) == (D(70), D("1.4"))


def test_cash_paid_for_cash_settled_awards_in_year_five_is_deducted_in_year_six():
    # The payment is a negative flow and is added like the other cash items (decision 43):
    # (77 + 43 + 7 + 1 - 4 - 51 - 3) x 1.02 - 0.02 x 140 + 2.
    run = run_of(snapshot_of(restated(5, "stock_compensation_cash_paid", -4)))
    assert values_of(run)["year_six_equity_cash_flow"] == D("74.68") - D(4) * D("1.02") == D("70.60")
    terms = {item.name: item.value for item in trace_of(run, "year_six_equity_cash_flow").substitutions}
    assert terms["stock_compensation_cash_paid"] == D(-4)


@pytest.mark.parametrize(("line", "value", "effect"), [
    ("noncash_stock_compensation_cash_settled", 5, "5.10"), ("noncash_impairment", 3, "3.06"),
    ("noncash_other_named_items", -2, "-2.04")])
def test_each_named_non_cash_item_of_year_five_recurs_in_year_six_in_statement_sign(line, value, effect):
    run = run_of(snapshot_of(restated(5, line, value)))
    assert values_of(run)["year_six_equity_cash_flow"] == D("74.68") + D(effect)


def test_the_year_six_cash_flow_grows_working_capital_by_g_times_its_closing_balance():
    run = run_of(snapshot_of(restated(5, "closing_operating_working_capital", 240)))
    assert values_of(run)["year_six_equity_cash_flow"] == D("74.68") - D("0.02") * D(100)


# The leverage policy


def test_debt_held_flat_borrows_nothing_in_the_terminal_year_and_needs_no_debt_figure():
    flat = {"leverage_policy": {"value": "debt_held_flat"}}
    run = run_of(assumptions=stated(without=("debt_at_valuation_date",), **flat))
    values = values_of(run)
    assert values["year_six_equity_cash_flow"] == D("72.68")
    expected = by_the_example([D(55), D(68), D(61), D(53), D(68)], D("72.68"))
    for name, figure in zip(MONEY[6:], expected, strict=True):
        assert abs(values[name] - figure) < D("1e-30"), name
    entry = trace_of(run, "year_six_equity_cash_flow")
    assert {item.name: item.value for item in entry.substitutions}["terminal_net_borrowing"] == D(0)
    assert "debt_at_valuation_date" not in entry.assumption_ids and "leverage_policy" in entry.assumption_ids
    # A debt figure supplied under this policy is not used and not cited.
    supplied = run_of(assumptions=stated(**flat))
    assert values_of(supplied) == values
    assert "debt_at_valuation_date" not in trace_of(supplied, "equity_value").assumption_ids


# Excess cash, noncontrolling interests and preferred equity


def test_the_example_states_how_excess_cash_was_determined_and_that_there_is_no_preferred_equity(example):
    values = values_of(example)
    assert values["excess_cash_note"] == "excess cash: analyst estimate of cash above operating needs"
    assert values["preferred_equity_note"] == "preferred equity: none"
    assert trace_of(example, "excess_cash_note").assumption_ids == ("excess_cash",)
    assert trace_of(example, "preferred_equity_note").assumption_ids == ("preferred_equity_none",)


def test_without_an_excess_cash_input_nothing_is_added_and_the_result_says_so(example):
    run = run_of(assumptions=stated(without=("excess_cash",)))
    values = values_of(run)
    assert values["excess_cash_note"] == "no excess cash input: nothing added"
    assert values["equity_value"] == total(values_of(example)["equity_value"], D(-30))
    assert "excess_cash" not in trace_of(run, "equity_value").assumption_ids


def test_preferred_equity_is_deducted_when_the_issuer_has_any(example):
    run = run_of(assumptions=stated(without=("preferred_equity_none",), preferred_equity=decimal(15)))
    values = values_of(run)
    assert values["preferred_equity_note"] == "preferred equity deducted"
    assert values["equity_value"] == total(values_of(example)["equity_value"], D(-15))
    terms = {item.name: item.value for item in trace_of(run, "equity_value").substitutions}
    assert terms["preferred_equity"] == D(15) and terms["noncontrolling_interest_value"] == D(20)


def test_the_value_of_noncontrolling_interests_is_deducted(example):
    run = run_of(assumptions=stated(noncontrolling_interest_value=decimal(0)))
    assert values_of(run)["equity_value"] == total(values_of(example)["equity_value"], D(20))


# The whole valuation is withheld


def other_year_rows():
    """Year four's FCF result placed beside year five's, told apart by a publication time."""
    return tables.annual_fcf_rows(IDENTITY, P4, table_id=YEAR_TABLES[4], output_ids=("fcf",),
                                  published_at=datetime(2026, 3, 1, tzinfo=UTC))


WITHHELD = {
    "fewer than five years": (
        [lambda by_table: by_table[YEAR_TABLES[2]].update(rows=[])], {},
        ["Projected year 3 is not supplied", "annual_fcf_year_3"]),
    "a second year in one table": (
        [added(5, other_year_rows())], {}, ["annual_fcf_year_5", "2 rows of 'fcf'"]),
    "a year that does not follow the one before": (
        [moved(3, date(2029, 1, 1), date(2029, 12, 31), "FY2029")], {},
        ["Projected year 3 (FY2029) starts on 2029-01-01", "end of projected year 2", "2027-12-31"]),
    "a first year that does not follow the valuation date": (
        [], {"effective_date": date(2024, 12, 31)},
        ["Projected year 1 (FY2026) starts on 2026-01-01", "valuation date", "2024-12-31"]),
    "a year without net borrowing": (
        [dropped(4, "net_borrowing")], {}, ["Projected year 4", "'net_borrowing'"]),
    "a year without FCF": ([dropped(2, "fcf")], {}, ["Projected year 2", "'fcf'"]),
    "a year without a line year six needs": (
        [dropped(5, "lease_principal")], {}, ["Projected year 5", "'lease_principal'"]),
    "an earlier year without one of its lines": (
        [dropped(1, "net_income")], {}, ["Projected year 1", "'net_income'"]),
    "a line the valuation does not read": (
        [added(2, tables.annual_fcf_rows(IDENTITY, P2, table_id=YEAR_TABLES[1], output_ids=("owc_change",)))], {},
        ["annual_fcf_year_2", "issuer_annual_fcf.owc_change", "does not read"]),
    "a row that is not a verified annual FCF result": (
        [restated(2, "fcf", category="provider", capture="provider_api")], {},
        ["issuer_annual_fcf.fcf", "projected year 2", "not a verified annual FCF result"]),
    "a mixed scale": (
        [restated(2, "fcf", context={"scale": 3})], {}, ["one currency and scale", "XTS at scale 3", "XTS at scale 6"]),
    "a mixed currency": (
        [restated(4, "net_borrowing", context={"currency": "XXX"})], {}, ["one currency and scale", "XXX at scale 6"]),
    "a line of another fiscal period": (
        [restated(2, "net_borrowing", context={"fiscal_period": "FY2028"})], {},
        ["'net_borrowing'", "projected year 2", "FY2027"]),
    "a closing balance of another date": (
        [restated(5, "closing_operating_working_capital", context={"period_end": date(2030, 6, 30)})], {},
        ["'closing_operating_working_capital'", "projected year 5"]),
    "a cash flow whose basis does not pair with the cost of equity": (
        [restated(3, "fcf", context={"basis": "before_interest"})], {},
        ["FCF of projected year 3", "'before_interest'", "cost of equity"]),
    "a cash flow without a basis tag": (
        [restated(1, "fcf", context={"basis": None})], {}, ["FCF of projected year 1", "cost of equity"]),
    "a flow stated as a balance": (
        [restated(2, "net_borrowing", context={"quantity": "stock"})], {}, ["'net_borrowing'", "projected year 2", "a flow"]),
    "a flow over another interval": (
        [restated(3, "capex_ppe", context={"period_start": date(2028, 7, 1)})], {}, ["'capex_ppe'", "projected year 3"]),
    "a row that is not a currency amount": (
        [restated(2, "fcf", context={"unit": "ratio"})], {}, ["one currency and scale", "unit 'ratio'"]),
    "a result of another method": (
        [restated(2, "fcf", metric_id="other_method.fcf")], {},
        ["annual_fcf_year_2", "'other_method.fcf'", "does not read", "Projected year 2 supplies no 'fcf'"]),
    "rows of another listing": (
        [restated(2, "fcf", entity_id="OTHER.TEST")], {},
        ["Rows of the projected years belong to listing 'OTHER.TEST'", "the snapshot's own listing 'SYNA.TEST'"]),
}


@pytest.mark.parametrize("case", WITHHELD)
def test_a_fault_in_the_projected_years_withholds_the_whole_valuation_with_its_reason(case):
    changes, fields, named = WITHHELD[case]
    run = run_of(snapshot_of(*changes), stated().model_copy(update=fields))
    for output in run.outputs:
        assert (output.value, output.status, output.context) == (None, "withheld", None), output.output_id
        assert all(text in output.reason for text in named), output.reason


def test_a_withheld_predecessor_withholds_the_valuation_and_repeats_the_parent_reason():
    def withheld(by_table):
        by_table[YEAR_TABLES[1]]["nullable"] = True
        row_of(by_table, 2, "fcf").update(value=None, withheld_reason="House line 'capex_ppe' is not supplied")
    run = run_of(snapshot_of(withheld))
    for output in run.outputs:
        assert output.status == "withheld"
        assert "Line 'fcf' of projected year 2 is withheld" in output.reason
        assert "House line 'capex_ppe' is not supplied" in output.reason


STATED = {
    "no cost of equity": (dict(without=("cost_of_equity",)), ["'cost_of_equity'", "not supplied", "no built-in default"]),
    "no terminal growth": (dict(without=("terminal_growth",)), ["'terminal_growth'", "not supplied"]),
    "no leverage policy": (dict(without=("leverage_policy",)), ["'leverage_policy'", "not supplied"]),
    "an unknown leverage policy": (
        dict(leverage_policy={"value": "debt_to_value_constant"}),
        ["Leverage policy 'debt_to_value_constant' is unknown", "debt_grows_with_terminal_growth", "debt_held_flat"]),
    "no debt under growth with g": (dict(without=("debt_at_valuation_date",)), ["'debt_at_valuation_date'", "not supplied"]),
    "no value of noncontrolling interests": (
        dict(without=("noncontrolling_interest_value",)), ["'noncontrolling_interest_value'", "not supplied"]),
    "no statement on preferred equity": (
        dict(without=("preferred_equity_none",)), ["Preferred equity", "'preferred_equity'", "'preferred_equity_none'"]),
    "preferred equity stated twice": (dict(preferred_equity=decimal(15)), ["Preferred equity", "once"]),
    "preferred equity stated none as false": (dict(preferred_equity_none={"value": False}), ["Preferred equity", "once"]),
    "no currency of the amounts": (dict(without=("valuation_currency",)), ["'valuation_currency'", "not supplied"]),
    "no scale of the amounts": (dict(without=("valuation_scale",)), ["'valuation_scale'", "not supplied"]),
    "amounts in another currency": (
        dict(valuation_currency={"value": "XXX"}), ["monetary assumptions", "XXX at scale 6", "XTS at scale 6"]),
    "amounts at another scale": (
        dict(valuation_scale={"value": 3}), ["monetary assumptions", "XTS at scale 3", "XTS at scale 6"]),
    "a cost of equity of zero": (dict(cost_of_equity=decimal(0)), ["cost of equity", "positive", "0"]),
    "a negative cost of equity": (
        dict(cost_of_equity=decimal("-0.01"), terminal_growth=decimal("-0.02")), ["cost of equity", "positive", "-0.01"]),
    "a rate that is not stated as a ratio": (
        dict(cost_of_equity=decimal(9, unit="percent")), ["'cost_of_equity'", "ratio"]),
    "a rate of the wrong type": (
        dict(terminal_growth={"value_type": "text", "value": "two percent"}), ["'terminal_growth'", "decimal"]),
    "a built-in default": (
        dict(terminal_growth=decimal("0.02", origin="method_default", author=None)), ["'terminal_growth'", "owner"]),
    "a negative amount": (
        dict(noncontrolling_interest_value=decimal(-30)), ["'noncontrolling_interest_value'", "negative (-30)"]),
    "a currency of the wrong type": (
        dict(valuation_scale={"value_type": "text", "value": "six"}), ["'valuation_scale'", "an integer value"]),
    "growth of minus 100 percent": (dict(terminal_growth=decimal(-1)), ["terminal growth", "above -1", "is -1"]),
    "growth below minus 100 percent": (dict(terminal_growth=decimal(-2)), ["terminal growth", "above -1", "is -2"]),
}


@pytest.mark.parametrize("case", STATED)
def test_a_missing_or_unusable_stated_input_withholds_the_whole_valuation_and_names_it(case):
    arguments, named = STATED[case]
    run = run_of(assumptions=stated(**arguments))
    for output in run.outputs:
        assert (output.value, output.status, output.context) == (None, "withheld", None), output.output_id
        assert all(text in output.reason for text in named), output.reason


def test_every_fault_is_returned_and_not_only_the_first():
    run = run_of(snapshot_of(dropped(4, "net_borrowing"), dropped(2, "fcf")), stated(without=("cost_of_equity",)))
    reason = outputs_of(run)["equity_value"].reason
    assert all(text in reason for text in ("'cost_of_equity'", "Projected year 4", "Projected year 2"))


# One figure is withheld, and what is built from it


@pytest.mark.parametrize("growth", ["0.09", "0.12"], ids=["g equal to the cost of equity", "g above the cost of equity"])
def test_growth_at_or_above_the_cost_of_equity_withholds_the_terminal_value_and_what_rests_on_it(growth, example):
    run = run_of(assumptions=stated(terminal_growth=decimal(growth)))
    outputs = outputs_of(run)
    assert "is not below the cost of equity of 0.09" in outputs["terminal_value"].reason
    assert f"growth of {growth}" in outputs["terminal_value"].reason
    for name in TERMINAL:
        assert (outputs[name].value, outputs[name].status) == (None, "withheld"), name
    assert "built from output 'terminal_value'" in outputs["present_value_terminal_value"].reason
    assert "built from output 'present_value_terminal_value'" in outputs["equity_value"].reason
    # The explicit years do not depend on g and stay shown.
    kept = (*FCFE, "present_value_explicit_years")
    assert {name: outputs[name].value for name in kept} == {name: values_of(example)[name] for name in kept}
    assert outputs["year_six_equity_cash_flow"].value is not None


def test_the_equity_value_is_shown_when_the_present_values_differ_in_magnitude():
    run = run_of(assumptions=stated(cost_of_equity=decimal("0.08"), terminal_growth=decimal("0.03")))
    values = values_of(run)
    assert values["present_value_terminal_value"] > 1000 > values["present_value_explicit_years"]
    expected = by_the_example([D(55), D(68), D(61), D(53), D(68)], D("75.02"), cost=D("0.08"), growth=D("0.03"))[3]
    assert abs(values["equity_value"] - expected) < D("1e-30")
    # The sum of the shown present values and the stated claims, at the 38 digits a result carries (decision 63).
    with localcontext() as wide:
        wide.prec = 120
        exact = values["present_value_explicit_years"] + values["present_value_terminal_value"] + D(30) - D(20)
    assert len(values["equity_value"].as_tuple().digits) <= 38
    assert abs(values["equity_value"] - exact) <= D("5e-35")


@pytest.mark.parametrize("cost", ["0.06", "0.07", "0.08", "0.09", "0.10", "0.11", "0.12"])
def test_the_equity_value_is_never_withheld_over_a_grid_of_ordinary_rates(cost):
    for growth in ("0", "0.005", "0.01", "0.015", "0.02", "0.025", "0.03", "0.035", "0.04"):
        run = run_of(assumptions=stated(cost_of_equity=decimal(cost), terminal_growth=decimal(growth)))
        withheld = [output.output_id for output in run.outputs if output.value is None]
        assert withheld == [], (cost, growth, outputs_of(run)["equity_value"].reason)


def test_a_quotient_too_small_to_state_is_withheld_and_not_shown_as_zero():
    # Year six is 1E-38, the smallest amount a row can state; over a spread of 9 it is below that.
    lines = [line for line in inputs_module.RECURRING if line != "net_income"]
    changes = [restated(5, line, 0) for line in (*lines, "closing_operating_working_capital")]
    run = run_of(snapshot_of(*changes, restated(5, "net_income", "1E-38")),
                 stated(cost_of_equity=decimal(9), terminal_growth=decimal(0), leverage_policy={"value": "debt_held_flat"}))
    outputs = outputs_of(run)
    assert outputs["year_six_equity_cash_flow"].value == D("1E-38")
    assert "cannot be stated exactly" in outputs["terminal_value"].reason
    assert [name for name in MONEY if outputs[name].value is None] == list(TERMINAL)


def test_an_excess_cash_basis_too_long_for_the_note_withholds_the_note_and_is_not_cut(example):
    basis = "b" * 4090
    run = run_of(assumptions=stated(excess_cash={"rationale": basis}))
    outputs = outputs_of(run)
    assert outputs["excess_cash_note"].value is None
    named = ("Output 'excess_cash_note'", "4103 characters", "4096", "assumption 'excess_cash'")
    assert all(text in outputs["excess_cash_note"].reason for text in named)
    # The amount is still added: only the note cannot be stated.
    assert outputs["equity_value"].value == values_of(example)["equity_value"]
    assert outputs["preferred_equity_note"].value == "preferred equity: none"


def test_a_cash_flow_the_result_cannot_state_is_withheld_alone_with_what_is_built_from_it(example):
    # 9E+37 + 9E+37 has a magnitude the result contract cannot state; nothing is rounded to fit (decision 61).
    huge = D(9).scaleb(37)
    run = run_of(snapshot_of(restated(2, "fcf", huge), restated(2, "net_borrowing", huge)),
                 stated(leverage_policy={"value": "debt_held_flat"}))
    outputs = outputs_of(run)
    assert "cannot be stated exactly" in outputs[FCFE[1]].reason and FCFE[1] in outputs[FCFE[1]].reason
    assert f"built from output '{FCFE[1]}'" in outputs["present_value_explicit_years"].reason
    assert "built from output 'present_value_explicit_years'" in outputs["equity_value"].reason
    shown = [name for name in MONEY if outputs[name].value is not None]
    assert shown == [FCFE[0], *FCFE[2:], "year_six_equity_cash_flow", "terminal_value", "present_value_terminal_value"]
    assert outputs["terminal_value"].value == values_of(run_of(assumptions=stated(
        leverage_policy={"value": "debt_held_flat"})))["terminal_value"]


def test_a_year_six_term_the_result_cannot_state_withholds_the_year_six_cash_flow():
    # The terminal net borrowing is exact, 0.02 x debt, and here needs more digits than a trace value has.
    debt = D("100." + "1" * 35)
    run = run_of(assumptions=stated(debt_at_valuation_date=decimal(debt), terminal_growth=decimal("0.0123456789")))
    outputs = outputs_of(run)
    assert "cannot be stated exactly" in outputs["year_six_equity_cash_flow"].reason
    assert [name for name in MONEY if outputs[name].value is None] == ["year_six_equity_cash_flow", *TERMINAL]


def test_a_negative_debt_at_the_end_of_year_five_withholds_the_year_six_cash_flow_under_growth_with_g():
    # 100 + 10 - 130 - 10 is a net lending position, which the policy "debt grows with g" does not describe.
    run = run_of(snapshot_of(restated(3, "net_borrowing", -130)))
    outputs = outputs_of(run)
    assert "Debt at the end of year five is negative (-30)" in outputs["year_six_equity_cash_flow"].reason
    # A debt of exactly zero is accepted and borrows nothing: 100 + 10 - 100 - 10 (decision 66).
    repaid = run_of(snapshot_of(restated(3, "net_borrowing", -100)))
    assert values_of(repaid)["year_six_equity_cash_flow"] == D("72.68")
    terms = {item.name: item.value for item in trace_of(repaid, "year_six_equity_cash_flow").substitutions}
    assert (terms["debt_at_end_of_year_five"], terms["terminal_net_borrowing"]) == (D(0), D(0))
    assert [name for name in MONEY if outputs[name].value is None] == ["year_six_equity_cash_flow", *TERMINAL]
    flat = run_of(snapshot_of(restated(3, "net_borrowing", -130)), stated(leverage_policy={"value": "debt_held_flat"}))
    assert values_of(flat)["year_six_equity_cash_flow"] == D("72.68")


# Trace


def test_each_output_cites_the_predecessor_rows_and_the_assumptions_it_was_built_from(example):
    for number, name in enumerate(FCFE, 1):
        entry = trace_of(example, name)
        assert set(entry.source_record_ids) == record_ids(number, "fcf", "net_borrowing")
        assert entry.input_ids == (YEAR_TABLES[number - 1],) and entry.assumption_ids == ()
    six = trace_of(example, "year_six_equity_cash_flow")
    borrowed = set().union(*(record_ids(number, "net_borrowing") for number in range(1, 6)))
    year_five = record_ids(5, *(line for line in tables.VALUATION_OUTPUTS if line not in ("fcf", "net_borrowing")))
    assert set(six.source_record_ids) == year_five | borrowed and len(year_five) == 14
    assert set(six.assumption_ids) == {"terminal_growth", "leverage_policy", "debt_at_valuation_date"}
    assert six.input_ids == YEAR_TABLES
    terminal = trace_of(example, "terminal_value")
    assert set(terminal.source_record_ids) == set(six.source_record_ids)
    assert set(terminal.assumption_ids) == set(six.assumption_ids) | {"cost_of_equity"}
    explicit = trace_of(example, "present_value_explicit_years")
    assert set(explicit.source_record_ids) == set().union(*(record_ids(n, "fcf", "net_borrowing") for n in range(1, 6)))
    assert explicit.assumption_ids == ("cost_of_equity",)
    equity = trace_of(example, "equity_value")
    assert set(equity.source_record_ids) == set(explicit.source_record_ids) | set(terminal.source_record_ids)
    assert set(equity.assumption_ids) == set(terminal.assumption_ids) | {
        "excess_cash", "noncontrolling_interest_value", "preferred_equity_none"}
    for name in MONEY:
        assert outputs_of(example)[name].trace_ids == (f"trace-{name}",)


def test_the_trace_states_each_term_with_its_unit(example):
    terminal = {item.name: item for item in trace_of(example, "terminal_value").substitutions}
    assert terminal["year_six_equity_cash_flow"].value == D("74.68")
    assert (terminal["cost_of_equity"].value, terminal["cost_of_equity"].unit, terminal["cost_of_equity"].currency) == (
        D("0.09"), "ratio", None)
    money = terminal["year_six_equity_cash_flow"]
    assert (money.unit, money.currency, money.scale) == ("currency", "XTS", 6)
    six = {item.name: item.value for item in trace_of(example, "year_six_equity_cash_flow").substitutions}
    assert (six["debt_at_valuation_date"], six["debt_at_end_of_year_five"], six["terminal_net_borrowing"]) == (
        D(100), D(100), D(2))
    assert [six[f"net_borrowing_year_{number}"] for number in range(1, 6)] == [D(0), D(10), D(0), D(-10), D(0)]


# Independence of row order and of the identifiers


def test_the_result_does_not_depend_on_the_order_of_the_rows_or_of_the_assumptions(example):
    def reverse(by_table):
        for table in by_table.values():
            table["rows"] = list(reversed(table["rows"]))
    document = tables.valuation_assumptions().model_dump()
    document["assumptions"] = list(reversed(document["assumptions"]))
    run = run_of(snapshot_of(reverse), AssumptionSet.model_validate(document))
    assert values_of(run) == values_of(example)
    for name in MONEY:
        assert set(trace_of(run, name).source_record_ids) == set(trace_of(example, name).source_record_ids)


def test_another_issuer_and_listing_change_nothing_but_the_identifiers(example):
    other = tables.Identity(bundle_id="bundle-other", frozen_at=IDENTITY.frozen_at, cutoff=IDENTITY.cutoff,
                            entity_id="SYNTHETIC-ISSUER-B", listing_id="SYNB.TEST")
    run = run_of(snapshot_of(identity=other))
    assert values_of(run) == values_of(example)
    assert [output.context for output in run.outputs] == [output.context for output in example.outputs]


# Bounds of what is stated


FLAT = {"leverage_policy": {"value": "debt_held_flat"}}


def test_growth_just_above_minus_100_percent_is_valued():
    # Decision 65 bounds growth at minus 100 percent itself: (77 + 43 + 7 + 1 - 51 - 3) x 0.001 + 0.999 x 140.
    run = run_of(assumptions=stated(terminal_growth=decimal("-0.999"), **FLAT))
    values = values_of(run)
    assert values["year_six_equity_cash_flow"] == D("139.934")
    expected = by_the_example([D(55), D(68), D(61), D(53), D(68)], D("139.934"), growth=D("-0.999"))
    for name, figure in zip(MONEY[6:], expected, strict=True):
        assert abs(values[name] - figure) < D("1e-30"), name


def test_a_small_quotient_the_result_can_state_is_shown_and_an_exact_zero_is_zero():
    lines = [line for line in inputs_module.RECURRING if line != "net_income"]
    changes = [restated(5, line, 0) for line in (*lines, "closing_operating_working_capital")]
    rates = stated(cost_of_equity=decimal(3), terminal_growth=decimal(0), **FLAT)
    # 7E-38 / 3 is 2.33E-38: stated at the last place a result has, and not withheld.
    small = run_of(snapshot_of(*changes, restated(5, "net_income", "7E-38")), rates)
    assert values_of(small)["terminal_value"] == D("2E-38")
    # A year-six cash flow of exactly zero has a terminal value of zero, which is a calculated figure.
    zero = values_of(run_of(snapshot_of(*changes, restated(5, "net_income", 0)), rates))
    assert (zero["terminal_value"], zero["present_value_terminal_value"]) == (D(0), D(0))
    assert zero["equity_value"] is not None


def test_a_reason_prints_an_amount_in_plain_digits():
    # 100 + 10 - 100.00000013 - 10: a small amount is where a decimal would otherwise print an exponent.
    debt = outputs_of(run_of(snapshot_of(restated(3, "net_borrowing", "-100.00000013"))))
    assert "is negative (-0.00000013)" in debt["year_six_equity_cash_flow"].reason
    huge = D(9).scaleb(37)
    flow = outputs_of(run_of(snapshot_of(restated(2, "fcf", huge), restated(2, "net_borrowing", huge)), stated(**FLAT)))
    assert "because 180000000000000000000000000000000000000 cannot" in flow["equity_cash_flow_year_2"].reason
    growth = outputs_of(run_of(assumptions=stated(terminal_growth=decimal("-1E+1"))))
    assert "and is -10" in growth["equity_value"].reason


def test_rows_that_share_a_unit_other_than_currency_withhold_the_valuation():
    def in_shares(by_table):
        for table in by_table.values():
            for row in table["rows"]:
                row["context"] |= {"unit": "shares"}
    run = run_of(snapshot_of(in_shares))
    for output in run.outputs:
        assert output.status == "withheld"
        assert all(text in output.reason for text in ("one currency and scale", "unit 'shares'")), output.reason


def test_a_trace_term_the_result_cannot_state_withholds_a_figure_whose_own_value_it_could_state():
    # With g of zero the year-six cash flow is year five's lines, 74, and borrows nothing. Its trace
    # must still state the debt at the end of year five, 1E+37 + 1E-38, which no trace value holds.
    run = run_of(snapshot_of(restated(2, "net_borrowing", D(1).scaleb(37))),
                 stated(terminal_growth=decimal(0), debt_at_valuation_date=decimal("1E-38")))
    outputs = outputs_of(run)
    reason = outputs["year_six_equity_cash_flow"].reason
    assert "its term 'debt_at_end_of_year_five' of" in reason and "cannot be stated exactly" in reason
    assert [name for name in MONEY if outputs[name].value is None] == ["year_six_equity_cash_flow", *TERMINAL]
    assert outputs[FCFE[1]].value == total(D(1).scaleb(37), D(58))


def test_a_long_list_of_faults_stays_within_the_length_of_a_reason_and_counts_the_rest():
    kept = "fcf"
    changes = [dropped(year, line) for year in range(1, 6) for line in tables.VALUATION_OUTPUTS if line != kept]
    run = run_of(snapshot_of(*changes))
    reason = outputs_of(run)["equity_value"].reason
    assert len(reason) <= 4096 and "Projected year 1 supplies no 'net_income'" in reason
    listed = reason.count("supplies no")
    assert 0 < listed < 75 and reason.endswith(f"; and {75 - listed} more")
