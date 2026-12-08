"""`issuer_annual_fcf@1` calculates FCF, its signed adjustments and the items shown beside it.

The method adds the year's house lines in the sign the issuer's statements print: net
income, plus D&A and each named non-cash item, less the increase in net operating working
capital net of the named non-cash movements, plus the negative cash paid for cash-settled
awards, gives derived operating cash flow; plus the negative gross capex and lease
principal gives FCF. These tests run the example's three actual and five projected years
through the installed lifecycle and check every output's value, sign, unit and context,
the cases the design names (cash-settled awards, a named movement, a write-down, leases,
discontinued operations, a loss, negative and zero FCF), what a fault of the reading
withholds, and the trace from each figure to its statement rows.

No independent reference is bound here, so a calculated output is "unverified": the
reference and the word "verified" belong to the recalculation. The report checks and the
word "validated" have their own tests; here the example's actual years simply tie, and
a projected year has no report to tie to.

Tables come from the shared builder under `.kiro/specs/equity-analysis-storybook/input-mapping.md`.
"""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal as D
from pathlib import Path

import pytest
import qopenbb_data.modeling.models.issuer.annual_fcf as method_module
from fixtures import issuer_example_data as data
from fixtures import issuer_example_tables as tables
from qopenbb_data.modeling.contracts.inputs import AssumptionSet
from qopenbb_data.modeling.contracts.v2 import InputSnapshotV2, ModelRunV2, ObservationV2, OutputResultV2
from qopenbb_data.modeling.models.issuer.annual_fcf import OUTPUT_IDS, AnnualFcf
from qopenbb_data.modeling.models.protocol_v2 import CandidateResultV2
from qopenbb_data.modeling.validation.lifecycle import evaluate_run

IDENTITY = tables.EXAMPLE_IDENTITY
Y1, Y2, Y3 = data.ACTUAL_YEARS
P1, P2, P3, P4, P5 = data.PROJECTED_YEARS
ALL_YEARS = (*data.ACTUAL_YEARS, *data.PROJECTED_YEARS)
# The residuals, the codes and the status of the report checks, which have their own tests.
CHECKED = ("line_check_residual", "line_check_code", "operating_cash_flow_residual", "operating_cash_flow_code",
           "validation_status")
CODES = ("line_check_code", "operating_cash_flow_code", "validation_status")
SHOWN_ONLY = ("asset_sale_proceeds", "acquisitions", "business_disposals", "discontinued_operations", "owc_write_down")
# The lines that enter FCF, as the mapping's sum states them.
ADDED = (
    "net_income", "da_ppe", "da_intangibles", "da_right_of_use", "noncash_stock_compensation",
    "noncash_stock_compensation_cash_settled", "noncash_deferred_tax", "noncash_impairment", "noncash_other_named_items",
    "stock_compensation_cash_paid", "capex_ppe", "capex_intangibles", "lease_principal",
)


def name_of(row):
    return row.metric_id.partition("@")[0]


def changed(row, context=None, **fields):
    """The row with fields or parts of its financial context changed, rebuilt through the contract."""
    document = row.model_dump() | fields
    document["context"] |= context or {}
    return ObservationV2.model_validate(document)


def lines_of(year, **restated):
    """The year's house line rows as the builder states them, with `restated` lines changed or added."""
    if year.projected:
        assert not restated
        return list(tables.projected_line_rows(IDENTITY, year))
    return list(tables.house_line_rows(IDENTITY, year, restated={name: D(str(value)) for name, value in restated.items()}))


def snapshot_of(rows, year, *, ordered=True):
    """The year's builder snapshot with its house line table replaced, rebuilt through the contract."""
    built = tables.projected_year_snapshot if year.projected else tables.actual_year_snapshot
    document = built(IDENTITY, year).model_dump()
    for item in document["tables"]:
        if item["table_id"] == "house_lines":
            item["rows"] = [row.model_dump() for row in (sorted(rows, key=lambda row: row.record_id) if ordered else rows)]
    return InputSnapshotV2.model_validate(document)


def assumptions_of(year, *, not_stating=(), stating=()):
    """The year's assumption set, without the statement of absence of each line in `not_stating`
    and with one for each line in `stating`."""
    built = tables.projected_year_assumptions if year.projected else tables.actual_year_assumptions
    document = built(year).model_dump()
    dropped = {f"stated_absent.{name}" for name in not_stating}
    kept = [item for item in document["assumptions"] if item["assumption_id"] not in dropped]
    document["assumptions"] = [*kept, *(
        {"assumption_id": f"stated_absent.{name}", "value_type": "boolean", "value": True, "origin": "user_supplied",
         "rationale": "The report has no such line", "author": data.AUTHOR}
        for name in stating
    )]
    return AssumptionSet.model_validate(document)


def run_of(snapshot, assumptions):
    """Evaluate the method with the installed lifecycle, without rules or a reference: neither exists yet."""
    model = AnnualFcf()
    return evaluate_run(
        model.describe(), snapshot, assumptions, run_id="0" * 32, owner_id="owner-1",
        created_at=datetime(2026, 4, 1, 9, 0, tzinfo=UTC), rules=(),
        calculate=lambda inputs, assumption_set, eligible: model.calculate(inputs, assumption_set),
        candidate_class=CandidateResultV2, output_class=OutputResultV2, run_class=ModelRunV2,
    )


def example_run(year):
    built = tables.projected_year_snapshot if year.projected else tables.actual_year_snapshot
    return run_of(built(IDENTITY, year), assumptions_of(year))


def variant_run(year, *, not_stating=(), **restated):
    """The year with lines changed or added; a line that gets a row loses its statement of absence."""
    return run_of(snapshot_of(lines_of(year, **restated), year), assumptions_of(year, not_stating=not_stating))


def values(run):
    return {output.output_id: output.value for output in run.outputs}


def output_of(run, output_id):
    return next(output for output in run.outputs if output.output_id == output_id)


def trace_of(run, output_id):
    (entry,) = [entry for entry in run.trace if entry.output_id == output_id]
    return entry


def built_from(run, output_id, parent):
    """Whether the output is withheld only because the output it is built from is withheld."""
    output = output_of(run, output_id)
    expected = f"Output '{output_id}' is withheld because it is built from output '{parent}', which is withheld"
    return (output.status, output.value, output.reason, output.trace_ids) == ("withheld", None, expected, ())


def totals(run):
    figures = values(run)
    return tuple(figures[name] for name in ("derived_operating_cash_flow", "fcf", "fcf_after_stock_compensation_cost"))


# The example


@pytest.mark.parametrize(("year", "expected"), [(Y1, (77, 40, 36)), (Y2, (99, 59, 54)), (Y3, (97, 54, 49))],
                         ids=lambda item: getattr(item, "label", None))
def test_an_actual_year_of_the_example_gives_its_operating_cash_flow_fcf_and_fcf_after_stock_compensation_cost(year, expected):
    run = example_run(year)
    assert isinstance(run, ModelRunV2)
    assert totals(run) == tuple(D(value) for value in expected)


@pytest.mark.parametrize(("year", "fcf", "borrowing"), [(P1, 55, 0), (P2, 58, 10), (P3, 61, 0), (P4, 63, -10), (P5, 68, 0)],
                         ids=lambda item: getattr(item, "label", None))
def test_a_projected_year_of_the_example_gives_its_fcf_and_carries_net_borrowing_unchanged(year, fcf, borrowing):
    figures = values(example_run(year))
    assert figures["fcf"] == D(fcf)
    # Net borrowing is passed through for the valuation and never enters FCF.
    assert figures["net_borrowing"] == D(borrowing) == year.flows["net_borrowing"]
    # A projected year needs no profit attributable to noncontrolling interests, and none is invented.
    assert figures["net_income_nci"] is None


@pytest.mark.parametrize("year", ALL_YEARS, ids=lambda year: year.label)
def test_every_calculated_output_equals_the_builders_expected_figure(year):
    run = example_run(year)
    expected = dict(data.EXPECTED_OUTPUTS[year.label])
    if not year.projected:
        # Each actual year of the example ties to its anchors: no residual, both codes pass, status 1.
        expected |= dict.fromkeys(CHECKED[:4], D(0))
        assert expected["validation_status"] == D(1)
    calculated = {name: value for name, value in values(run).items() if value is not None}
    assert calculated == expected
    assert {output.status for output in run.outputs if output.value is not None} == {"unverified"}


@pytest.mark.parametrize("year", ALL_YEARS, ids=lambda year: year.label)
def test_every_calculated_output_states_the_unit_and_context_of_the_mapping(year):
    run = example_run(year)
    for output in run.outputs:
        if output.value is None:
            continue
        expected = tables.output_context(year, output.output_id)
        assert output.context == expected, output.output_id
        # A tie code and the status are dimensionless; every other figure is an amount of the year.
        stated = ("code", None, 0) if output.output_id in CODES else ("currency", data.CURRENCY, data.SCALE)
        assert (output.unit, output.context.currency, output.context.scale) == stated
        assert output.context.fiscal_period == year.label and output.context.period_end == year.period_end
    contexts = {output.output_id: output.context for output in run.outputs if output.value is not None}
    # The year-end balance is a stock; every other figure is a flow over the fiscal year.
    assert {name for name, context in contexts.items() if context.quantity == "stock"} == {"closing_operating_working_capital"}
    assert contexts["closing_operating_working_capital"].period_start is None
    assert all(context.period_start == year.period_start for name, context in contexts.items()
               if name != "closing_operating_working_capital")
    # In an output context the basis is no kind: it is the tag that pairs FCF with the cost of equity.
    assert {name for name, context in contexts.items() if context.basis is not None} == {"fcf", "fcf_after_stock_compensation_cost"}
    assert contexts["fcf"].basis == contexts["fcf_after_stock_compensation_cost"].basis == "after_interest"


def test_every_output_keeps_the_statement_sign_of_the_mapping():
    first, second, third = (values(example_run(year)) for year in (Y1, Y2, Y3))
    # Payments are negative and are added; charges are positive and are added.
    assert (first["capex_ppe"], first["capex_intangibles"], first["lease_principal"]) == (D(-30), D(-5), D(-2))
    assert (first["da_ppe"], first["noncash_stock_compensation"], first["net_income_nci"]) == (D(24), D(4), D(2))
    # An increase in net operating working capital is positive and is deducted; a decrease is negative.
    assert (first["owc_change"], second["owc_change"], third["owc_change"]) == (D(8), D(-2), D(4))
    # A movement is positive when it increases net operating working capital.
    assert second["owc_movement_acquired"] == D(12)
    # Operating assets less operating liabilities, net asset positive.
    assert (first["closing_operating_working_capital"], third["closing_operating_working_capital"]) == (D(98), D(112))
    assert third["noncash_other_named_items"] == D(1) and third["asset_sale_proceeds"] == D(2)


@pytest.mark.parametrize("year", ALL_YEARS, ids=lambda year: year.label)
def test_fcf_is_the_plain_sum_of_its_outputs_in_statement_sign(year):
    figures = values(example_run(year))
    derived = sum(figures[name] for name in ADDED[:10]) - figures["owc_change"]
    assert figures["derived_operating_cash_flow"] == derived
    assert figures["fcf"] == sum(figures[name] for name in ADDED) - figures["owc_change"]
    assert figures["fcf_after_stock_compensation_cost"] == figures["fcf"] - figures["noncash_stock_compensation"]


def test_a_line_stated_absent_is_zero_and_a_shown_item_not_supplied_is_withheld_as_not_supplied():
    run = example_run(Y1)
    figures = values(run)
    assert "noncash_impairment" in Y1.stated_absent and figures["noncash_impairment"] == D(0)
    assert figures["owc_movement_translation"] == figures["stock_compensation_cash_paid"] == D(0)
    for name in SHOWN_ONLY:
        output = output_of(run, name)
        assert (output.status, output.value, output.context) == ("withheld", None, None)
        assert output.reason == f"House line '{name}' is not supplied"
    # Net borrowing is supplied for projected years; an actual year without the row has no such figure.
    assert output_of(run, "net_borrowing").reason == "House line 'net_borrowing' is not supplied"


@pytest.mark.parametrize("year", data.PROJECTED_YEARS, ids=lambda year: year.label)
def test_a_projected_year_has_no_report_check_and_no_status(year):
    run = example_run(year)
    for name in CHECKED:
        output = output_of(run, name)
        assert (output.status, output.value, output.context, output.trace_ids) == ("withheld", None, None, ())
        assert "projected year has no report" in output.reason
    # No projected year reads as validated: the status has no value at all.
    assert values(run)["validation_status"] is None


# Named movements and working capital


def test_acquired_working_capital_is_taken_out_of_the_balance_change():
    figures = values(example_run(Y2))
    opening = sum(first for first, _ in Y2.balances.values()) - 2 * Y2.balances["owc_trade_payables"][0]
    assert figures["closing_operating_working_capital"] - opening == D(10)
    assert figures["owc_change"] == D(10) - D(12) == D(-2)
    # Without the named movement the same balances would read as an increase of 10 and FCF of 47.
    unexplained = values(variant_run(Y2, owc_movement_acquired=0))
    assert (unexplained["owc_change"], unexplained["fcf"]) == (D(10), D(47))


def test_a_negative_named_movement_is_netted_with_its_sign():
    # Translation lowered net operating working capital by 3 without cash, so the cash increase is 8 + 3.
    figures = values(variant_run(Y1, not_stating=("owc_movement_translation",), owc_movement_translation=-3))
    assert (figures["owc_movement_translation"], figures["owc_change"]) == (D(-3), D(11))
    assert (figures["derived_operating_cash_flow"], figures["fcf"]) == (D(74), D(37))


@pytest.mark.parametrize(("movement", "amount", "expected"), [
    # A disposal took 5 of working capital out without cash, so the cash increase is 8 + 5.
    ("owc_movement_disposed", -5, (13, 72, 35)),
    # A reclassification added 2 without cash, so the cash increase is 8 - 2.
    ("owc_movement_reclassified", 2, (6, 79, 42)),
])
def test_each_named_movement_is_taken_out_of_the_balance_change(movement, amount, expected):
    figures = values(variant_run(Y1, not_stating=(movement,), **{movement: amount}))
    assert figures[movement] == D(amount)
    assert (figures["owc_change"], figures["derived_operating_cash_flow"], figures["fcf"]) == tuple(
        D(value) for value in expected)


def test_an_operating_liability_reduces_net_operating_working_capital():
    rows = lines_of(Y1)
    (closing,) = [row for row in rows if name_of(row) == "owc_trade_payables" and row.observation_date == Y1.period_end]
    more_payables = [changed(closing, value=D(80)) if row is closing else row for row in rows]
    figures = values(run_of(snapshot_of(more_payables, Y1), assumptions_of(Y1)))
    # Payables of 80 instead of 76 release 4 more cash: the balance is printed positive and is a liability,
    # so net operating working capital closes at 94 instead of 98 and rises by 4 instead of 8.
    assert (figures["closing_operating_working_capital"], figures["owc_change"], figures["fcf"]) == (D(94), D(4), D(44))


def test_a_working_capital_write_down_is_shown_and_never_added_back():
    # The write-down is already inside the inventory change and, through its expense, in net income.
    run = variant_run(Y3, owc_write_down=1)
    assert values(run)["owc_write_down"] == D(1)
    assert totals(run) == totals(example_run(Y3)) == (D(97), D(54), D(49))


# Stock compensation


def test_cash_settled_awards_are_added_back_as_expense_and_deducted_when_paid():
    cash_settled = ("noncash_stock_compensation_cash_settled", "stock_compensation_cash_paid")
    run = variant_run(Y1, not_stating=cash_settled, noncash_stock_compensation_cash_settled=3,
                      stock_compensation_cash_paid=-2)
    figures = values(run)
    assert (figures["noncash_stock_compensation_cash_settled"], figures["stock_compensation_cash_paid"]) == (D(3), D(-2))
    # The expense of 3 is added back and the payment of 2 deducted, both before operating cash flow.
    assert (figures["derived_operating_cash_flow"], figures["fcf"]) == (D(78), D(41))
    # The cash-settled cost is in FCF when paid, so only the equity-settled expense of 4 is deducted.
    assert figures["fcf_after_stock_compensation_cost"] == D(37)
    paid = f"line.stock_compensation_cash_paid@{tables.annual_report(Y1).report_id}.{Y1.period_end.isoformat()}"
    assert paid in trace_of(run, "derived_operating_cash_flow").source_record_ids
    assert paid in trace_of(run, "fcf").source_record_ids


def test_fcf_after_stock_compensation_cost_equals_fcf_when_the_report_has_no_stock_compensation():
    rows = [row for row in lines_of(Y1) if name_of(row) != "noncash_stock_compensation"]
    figures = values(run_of(snapshot_of(rows, Y1), assumptions_of(Y1, stating=("noncash_stock_compensation",))))
    assert figures["noncash_stock_compensation"] == D(0)
    assert figures["fcf"] == figures["fcf_after_stock_compensation_cost"] == D(36)


# Leases, capex and the shown items


def test_finance_lease_principal_is_deducted():
    assert totals(variant_run(Y1, lease_principal=-5)) == (D(77), D(37), D(33))


def test_an_issuer_with_operating_leases_only_adds_nothing_back_and_a_row_that_is_no_house_line_is_refused():
    # Operating leases only: the report has no right-of-use depreciation and no lease principal, both
    # stated absent, and the lease cost stays in net income.
    rows = [row for row in lines_of(Y1) if name_of(row) not in ("da_right_of_use", "lease_principal")]
    stated = assumptions_of(Y1, stating=("da_right_of_use", "lease_principal"))
    assert totals(run_of(snapshot_of(rows, Y1), stated)) == (D(75), D(40), D(36))
    # The method has no line for the lease cost: a row under a name that is no house line withholds
    # the year. This proves the refusal of an unknown name, not a rule about lease cost itself.
    (income,) = [row for row in rows if name_of(row) == "net_income"]
    cost = changed(income, metric_id=income.metric_id.replace("net_income", "operating_lease_cost"),
                   record_id=income.record_id.replace("net_income", "operating_lease_cost"), value=D(6),
                   context={"basis": "expense"})
    run = run_of(snapshot_of([*rows, cost], Y1), stated)
    assert values(run)["fcf"] is None and "'operating_lease_cost' is not a house line" in output_of(run, "fcf").reason
    # Under a non-cash name the cost is refused by name (decision 60): FCF stays 40 and is never 46.
    reserved = changed(cost, metric_id=cost.metric_id.replace("operating_lease_cost", "noncash_operating_lease_cost"),
                       record_id=cost.record_id.replace("operating_lease_cost", "noncash_operating_lease_cost"))
    for assumptions in (stated, assumptions_of(Y1, stating=("da_right_of_use", "lease_principal"),
                                               not_stating=("noncash_other_named_items",))):
        run = run_of(snapshot_of([*rows, reserved], Y1), assumptions)
        assert values(run)["fcf"] is None
        assert ("'noncash_operating_lease_cost' names a cost that stays in net income or is paid in cash"
                in output_of(run, "fcf").reason)


def test_asset_sale_proceeds_are_shown_and_capex_stays_gross():
    figures = values(example_run(Y3))
    assert (figures["asset_sale_proceeds"], figures["capex_ppe"], figures["fcf"]) == (D(2), D(-35), D(54))
    without = [row for row in lines_of(Y3) if name_of(row) != "asset_sale_proceeds"]
    assert totals(run_of(snapshot_of(without, Y3), assumptions_of(Y3))) == (D(97), D(54), D(49))


def test_acquisitions_disposals_and_discontinued_operations_are_shown_and_never_enter_fcf():
    run = variant_run(Y1, acquisitions=-40, business_disposals=15, discontinued_operations=7)
    figures = values(run)
    assert (figures["acquisitions"], figures["business_disposals"], figures["discontinued_operations"]) == (D(-40), D(15), D(7))
    assert totals(run) == (D(77), D(40), D(36))


def test_a_shown_only_line_with_the_other_sign_is_shown_as_supplied_and_never_withholds_fcf():
    run = variant_run(Y3, asset_sale_proceeds=-2)
    assert values(run)["asset_sale_proceeds"] == D(-2) and values(run)["fcf"] == D(54)


# Results that are not withholdings


def test_negative_fcf_is_a_result():
    run = variant_run(Y1, capex_ppe=-80)
    assert totals(run) == (D(77), D(-10), D(-14))
    assert output_of(run, "fcf").status == "unverified"


def test_a_genuine_zero_fcf_is_a_result():
    run = variant_run(Y1, capex_ppe=-70)
    fcf = output_of(run, "fcf")
    assert (fcf.value, fcf.status) == (D(0), "unverified") and fcf.context is not None


def test_a_loss_year_keeps_its_negative_net_income_and_its_fcf():
    figures = values(variant_run(Y1, net_income=-20, net_income_nci=-1))
    assert (figures["net_income"], figures["net_income_nci"]) == (D(-20), D(-1))
    assert (figures["derived_operating_cash_flow"], figures["fcf"], figures["fcf_after_stock_compensation_cost"]) == (
        D(7), D(-30), D(-34))


def test_a_non_cash_gain_printed_negative_is_deducted_as_its_own_named_line():
    run = variant_run(Y1, not_stating=("noncash_other_named_items",), noncash_gain_on_sale_of_equipment=-2,
                      noncash_unwinding_of_provisions=1)
    figures = values(run)
    assert (figures["noncash_other_named_items"], figures["fcf"]) == (D(-1), D(39))
    # One output for an open set of items; each stays its own line in the trace.
    terms = {term.name: term.value for term in trace_of(run, "noncash_other_named_items").substitutions}
    assert terms == {"noncash_gain_on_sale_of_equipment": D(-2), "noncash_unwinding_of_provisions": D(1)}


# Faults of the reading

LATER = tables.Report(kind="half_year", period_end=date(2026, 6, 30), title="Synthetic half-year report")


def _other_issuer(rows):
    return [changed(row, entity_id="ANOTHER-ISSUER") for row in rows]


def _other_currency(rows):
    return [changed(row, context={"currency": "XXX"}) if name_of(row) == "net_income" else row for row in rows]


def _other_period(rows):
    return [changed(row, context={"period_start": date(2025, 7, 1)}) if name_of(row) == "capex_ppe" else row for row in rows]


def _no_opening(rows):
    return [row for row in rows if row.observation_date == Y3.period_end]


def _later_full_report(rows):
    return [*rows, *tables.house_line_rows(IDENTITY, Y3, report=LATER)]


FAULTS = {
    "a one-direction line with the other sign": (lambda rows: lines_of(Y3, capex_ppe=35), ("'capex_ppe'", "never positive")),
    "rows in two currencies": (_other_currency, ("differ in currency or scale", "net_income")),
    "a required line without a value": (
        lambda rows: [row for row in rows if name_of(row) != "net_income"], ("'net_income' has no value",)),
    "an optional line simply absent": (
        lambda rows: [row for row in rows if name_of(row) != "lease_principal"],
        ("'lease_principal' has neither a row nor the statement",)),
    "a provider lump": (lambda rows: lines_of(Y3, noncash_other_named_items=3), ("provider lump",)),
    "a row and a stated absence together": (
        lambda rows: lines_of(Y3, noncash_impairment=1), ("'noncash_impairment' has both a row and the statement",)),
    "an unknown line": (lambda rows: lines_of(Y3, other_operating_items=4), ("'other_operating_items' is not a house line",)),
    "no same-basis opening balance": (_no_opening, ("same-basis opening balance", "annual.2025-12-31")),
    "rows of another issuer": (_other_issuer, ("issuer other than the snapshot's own",)),
    "a flow of another period": (_other_period, ("not the snapshot's fiscal year FY2025", "capex_ppe")),
    "a later full report whose absences are not stated": (_later_full_report, (LATER.report_id, "is later than")),
}


@pytest.mark.parametrize("case", FAULTS)
def test_a_fault_of_the_reading_withholds_every_output_with_the_reason_naming_its_cause(case):
    build, named = FAULTS[case]
    run = run_of(snapshot_of(build(lines_of(Y3)), Y3), assumptions_of(Y3))
    assert tuple(output.output_id for output in run.outputs) == OUTPUT_IDS
    assert {output.status for output in run.outputs} == {"withheld"}
    (reason,) = {output.reason for output in run.outputs}
    assert all(text in reason for text in named), reason
    # Nothing is calculated in any currency and nothing is traced.
    assert {output.context for output in run.outputs} == {None} and run.trace == ()
    # The stricter reading: the supplied asset sale proceeds are withheld with the year as well,
    # because a year that cannot be read may not be this year's, this issuer's or this report's.
    assert values(run)["asset_sale_proceeds"] is None


def test_a_faulty_net_borrowing_row_withholds_only_its_own_output():
    rows = lines_of(Y1, net_borrowing=10)
    faulty = [changed(row, context={"basis": "expense"}) if name_of(row) == "net_borrowing" else row for row in rows]
    run = run_of(snapshot_of(faulty, Y1), assumptions_of(Y1))
    borrowing = output_of(run, "net_borrowing")
    assert borrowing.status == "withheld" and "'net_borrowing'" in borrowing.reason and "'expense'" in borrowing.reason
    # Net borrowing of an actual year is ignored by the method and by the report checks, so the year still ties.
    expected = data.EXPECTED_OUTPUTS["FY2023"] | dict.fromkeys(CHECKED[:4], D(0))
    assert {name: value for name, value in values(run).items() if value is not None} == expected


def test_a_duplicated_shown_only_row_withholds_only_its_own_output():
    rows = lines_of(Y3)
    (proceeds,) = [row for row in rows if name_of(row) == "asset_sale_proceeds"]
    twin = changed(proceeds, record_id=proceeds.record_id + ".twin", published_at=datetime(2026, 3, 1, tzinfo=UTC))
    run = run_of(snapshot_of([*rows, twin], Y3), assumptions_of(Y3))
    shown = output_of(run, "asset_sale_proceeds")
    assert shown.status == "withheld" and shown.reason == "House line 'asset_sale_proceeds' has 2 rows where one is expected"
    assert totals(run) == (D(97), D(54), D(49))


def test_net_borrowing_in_an_actual_year_is_shown_as_supplied_and_never_enters_fcf():
    figures = values(variant_run(Y1, net_borrowing=10))
    assert (figures["net_borrowing"], figures["fcf"]) == (D(10), D(40))


def test_a_projected_year_without_net_borrowing_keeps_its_fcf_and_has_no_net_borrowing_output():
    rows = [row for row in lines_of(P2) if name_of(row) != "net_borrowing"]
    run = run_of(snapshot_of(rows, P2), assumptions_of(P2))
    assert values(run)["fcf"] == D(58)
    assert output_of(run, "net_borrowing").reason == "House line 'net_borrowing' is not supplied"


# The trace


def record_ids(rows, *, leaving_out=()):
    return {row.record_id for row in rows if name_of(row) not in leaving_out}


@pytest.mark.parametrize("year", ALL_YEARS, ids=lambda year: year.label)
def test_every_calculated_output_has_one_trace_entry_that_cites_rows_of_the_house_line_table(year):
    run = example_run(year)
    supplied = record_ids(lines_of(year))
    for output in run.outputs:
        if output.value is None:
            assert output.trace_ids == ()
            continue
        entry = trace_of(run, output.output_id)
        assert output.trace_ids == (entry.trace_id,)
        if output.output_id in CHECKED:
            # A report check also cites the anchors it read; its trace is tested with the status.
            continue
        assert entry.input_ids == ("house_lines",)
        assert set(entry.source_record_ids) <= supplied
        assert len(set(entry.source_record_ids)) == len(entry.source_record_ids), output.output_id
        # A figure is traced to a row or to the statement that the report has no such line.
        assert entry.source_record_ids or entry.assumption_ids, output.output_id


def test_fcf_cites_every_row_it_was_calculated_from_and_no_row_of_a_line_outside_it():
    run = example_run(Y3)
    rows = lines_of(Y3)
    entering = record_ids(rows, leaving_out=("net_income_nci", "asset_sale_proceeds"))
    assert set(trace_of(run, "fcf").source_record_ids) == entering
    assert set(trace_of(run, "fcf_after_stock_compensation_cost").source_record_ids) == entering
    operating = record_ids(rows, leaving_out=("net_income_nci", "asset_sale_proceeds", "capex_ppe", "capex_intangibles",
                                              "lease_principal"))
    assert set(trace_of(run, "derived_operating_cash_flow").source_record_ids) == operating
    # The terms of FCF are readable in statement sign.
    terms = {term.name: term.value for term in trace_of(run, "fcf").substitutions}
    assert terms == {"derived_operating_cash_flow": D(97), "capex_ppe": D(-35), "capex_intangibles": D(-5),
                     "lease_principal": D(-3)}


def test_a_repeated_line_cites_its_own_row_and_a_line_stated_absent_cites_its_statement():
    run = example_run(Y1)
    (capex,) = [row for row in lines_of(Y1) if name_of(row) == "capex_ppe"]
    assert trace_of(run, "capex_ppe").source_record_ids == (capex.record_id,)
    absent = trace_of(run, "noncash_impairment")
    assert absent.source_record_ids == () and absent.assumption_ids == ("stated_absent.noncash_impairment",)
    # An operating account the report does not have is zero in the year-end total by its statement.
    assert trace_of(run, "closing_operating_working_capital").assumption_ids == (
        "stated_absent.owc_prepaid", "stated_absent.owc_accruals", "stated_absent.owc_contract_liabilities")
    # "No other named item" is a statement too, and the aggregate of none is traced to it.
    assert trace_of(run, "noncash_other_named_items").assumption_ids == ("stated_absent.noncash_other_named_items",)
    assert "stated_absent.noncash_impairment" in trace_of(run, "fcf").assumption_ids


def test_working_capital_cites_both_balances_for_the_change_and_the_closing_balances_for_the_year_end():
    run = example_run(Y2)
    rows = lines_of(Y2)
    balances = [row for row in rows if name_of(row) in Y2.balances]
    (acquired,) = [row for row in rows if name_of(row) == "owc_movement_acquired"]
    assert set(trace_of(run, "owc_change").source_record_ids) == {row.record_id for row in balances} | {acquired.record_id}
    closing = {row.record_id for row in balances if row.observation_date == Y2.period_end}
    assert set(trace_of(run, "closing_operating_working_capital").source_record_ids) == closing
    # The change is the difference of the totals, less the named movements.
    terms = {term.name: term.value for term in trace_of(run, "owc_change").substitutions}
    assert (terms["opening_operating_working_capital"], terms["closing_operating_working_capital"]) == (D(98), D(108))
    assert terms["owc_movement_acquired"] == D(12)


def test_another_reports_version_is_listed_in_the_trace_by_report_identity_and_never_cited():
    later = tables.house_line_rows(IDENTITY, Y2, report=tables.annual_report(Y3), restated={"net_income": D(57)},
                                   opening=False)
    run = run_of(tables.actual_year_snapshot(IDENTITY, Y2, other_versions=later), assumptions_of(Y2))
    assert totals(run) == (D(99), D(59), D(54)) and values(run) == values(example_run(Y2))
    (kept_apart,) = trace_of(run, "fcf").transformations
    assert kept_apart.transformation_id == "other_report_versions_kept_apart"
    assert "annual.2025-12-31 (15 rows)" in kept_apart.description and "never mixed" in kept_apart.description
    assert all(entry.transformations == () for entry in run.trace if entry.output_id != "fcf")
    cited = {record_id for entry in run.trace for record_id in entry.source_record_ids}
    assert cited.isdisjoint(row.record_id for row in later)
    # A year with one report lists none.
    assert trace_of(example_run(Y2), "fcf").transformations == ()


def named_items_run(count):
    items = {f"noncash_named_item_{index:03d}": 1 for index in range(count)}
    return variant_run(Y1, not_stating=("noncash_other_named_items",), **items)


def test_a_figure_with_more_rows_than_a_trace_entry_can_cite_is_withheld_and_never_shown_untraced():
    # FCF of the first year cites 15 rows of its own lines, so 241 named items fill the entry exactly.
    full = named_items_run(241)
    assert values(full)["fcf"] == D(40 + 241) and len(trace_of(full, "fcf").source_record_ids) == 256
    over = named_items_run(242)
    figures = values(over)
    assert figures["noncash_other_named_items"] == D(242) and figures["capex_ppe"] == D(-30)
    # Derived operating cash flow cites three rows fewer (capex and lease principal) and is still shown.
    assert figures["derived_operating_cash_flow"] == D(77 + 242)
    fcf = output_of(over, "fcf")
    assert fcf.value is None and "cannot be traced" in fcf.reason and "'fcf'" in fcf.reason and "257 rows" in fcf.reason
    # The figure after stock-compensation cost is never shown without the FCF it is built from.
    assert built_from(over, "fcf_after_stock_compensation_cost", "fcf")
    # The aggregate cites one row per named item.
    assert values(named_items_run(256))["noncash_other_named_items"] == D(256)
    aggregate = output_of(named_items_run(257), "noncash_other_named_items")
    assert aggregate.value is None and "257 rows" in aggregate.reason


def test_a_long_list_of_other_versions_stays_within_the_length_of_a_description_and_counts_what_it_leaves_out():
    (income,) = [row for row in lines_of(Y2) if name_of(row) == "net_income"]
    # 200 later quarterly reports, each restating one line: none shows the year, so each is kept apart.
    ends = [Y2.period_end + timedelta(days=offset) for offset in range(1, 201)]
    later = [
        changed(income, metric_id=f"net_income@quarterly.{end.isoformat()}", source_record_id=f"quarterly.{end.isoformat()}",
                record_id=f"line.net_income@quarterly.{end.isoformat()}.{Y2.period_end.isoformat()}",
                context={"frequency": "quarterly"})
        for end in ends
    ]
    run = run_of(tables.actual_year_snapshot(IDENTITY, Y2, other_versions=later), assumptions_of(Y2))
    assert totals(run) == (D(99), D(59), D(54))
    (kept_apart,) = trace_of(run, "fcf").transformations
    listed = [end for end in ends if f"quarterly.{end.isoformat()} (1 rows)" in kept_apart.description]
    assert 0 < len(listed) < 200 and kept_apart.description.endswith(f"; and {200 - len(listed)} more")
    # Prefix and count included, the text fits a description, and the cut is used rather than avoided.
    assert 3900 < len(kept_apart.description) <= 4096


# Order and arithmetic


@pytest.mark.parametrize("year", (Y2, Y3, P1), ids=lambda year: year.label)
def test_the_outputs_and_the_trace_do_not_depend_on_the_order_of_the_rows(year):
    rows = lines_of(year)
    ordered = run_of(snapshot_of(rows, year), assumptions_of(year))
    backward = run_of(snapshot_of(sorted(rows, key=lambda row: row.record_id, reverse=True), year, ordered=False),
                      assumptions_of(year))
    interleaved = run_of(snapshot_of(rows[1::2] + rows[::2], year, ordered=False), assumptions_of(year))
    assert ordered.outputs == backward.outputs == interleaved.outputs
    assert ordered.trace == backward.trace == interleaved.trace


def test_fractional_amounts_are_added_exactly_and_no_figure_is_rounded_or_a_float():
    # 0.1 + 0.2 is not 0.3 in binary floating point; the decimal sum is exact.
    run = variant_run(Y1, net_income="0.1", da_ppe="0.2", noncash_deferred_tax="0.0000000001")
    figures = values(run)
    assert figures["derived_operating_cash_flow"] == D("2.3000000001")
    assert figures["fcf"] == D("-34.6999999999")
    for year_run in (run, example_run(Y3), example_run(P4)):
        assert all(type(output.value) is D for output in year_run.outputs if output.value is not None)
        assert all(type(term.value) is D for entry in year_run.trace
                   for term in (*entry.substitutions, *entry.intermediate_values))


def test_sums_of_amounts_with_more_digits_than_the_default_decimal_context_are_exact():
    # 33 significant digits per amount: the default context of 28 digits would round the sums.
    run = variant_run(Y1, net_income="12345678901234567890123.123456789", capex_ppe="-9999999999999999999999.000000001")
    figures = values(run)
    assert figures["net_income"] == D("12345678901234567890123.123456789")
    assert figures["derived_operating_cash_flow"] == D("12345678901234567890150.123456789")
    assert figures["fcf"] == D("2345678901234567890144.123456788")
    assert figures["fcf_after_stock_compensation_cost"] == D("2345678901234567890140.123456788")
    terms = {term.name: term.value for term in trace_of(run, "fcf").substitutions}
    assert terms["derived_operating_cash_flow"] == D("12345678901234567890150.123456789")


def test_a_sum_beyond_the_magnitude_of_a_financial_decimal_is_withheld_and_the_supplied_lines_stay_shown():
    largest = "9" * 38
    run = variant_run(Y1, net_income=largest, da_ppe=largest)
    figures = values(run)
    # Each line is admissible and is shown; their sum has 39 integer digits and is not.
    assert figures["net_income"] == figures["da_ppe"] == D(largest)
    assert (figures["capex_ppe"], figures["owc_change"], figures["closing_operating_working_capital"]) == (D(-30), D(8), D(98))
    operating = output_of(run, "derived_operating_cash_flow")
    assert (operating.status, operating.value) == ("withheld", None)
    assert operating.reason.startswith("Output 'derived_operating_cash_flow' is withheld because ")
    # The exact figure is named, never a rounded one.
    assert "200000000000000000000000000000000000001 cannot be stated exactly as a financial decimal" in operating.reason
    assert built_from(run, "fcf", "derived_operating_cash_flow")
    assert built_from(run, "fcf_after_stock_compensation_cost", "fcf")


def test_an_exact_sum_of_more_than_38_significant_digits_is_withheld_and_never_rounded():
    run = variant_run(Y1, net_income="100000000000000000000", da_ppe="0.00000000000000000001")
    figures = values(run)
    assert (figures["net_income"], figures["da_ppe"]) == (D("1E+20"), D("1E-20"))
    operating = output_of(run, "derived_operating_cash_flow")
    assert operating.value is None
    assert "100000000000000000003.00000000000000000001 cannot be stated exactly" in operating.reason
    assert built_from(run, "fcf", "derived_operating_cash_flow")
    assert built_from(run, "fcf_after_stock_compensation_cost", "fcf")


def test_working_capital_is_differenced_from_the_totals_and_never_from_the_per_account_cash_effects():
    # The per-account route is the independent reference's; the method must not share it.
    assert "cash_effect" not in Path(method_module.__file__).read_text(encoding="utf-8")


def test_a_figure_built_from_a_withheld_figure_is_withheld_with_the_figure_it_depends_on_named():
    # Net income of 1E+38 less 10 puts derived operating cash flow at 1E+38 plus 17, which no financial
    # decimal states. Capex and lease principal of 37 would bring FCF back to a statable 1E+38 less 20,
    # but a reader must not see FCF, or FCF after stock-compensation cost, without the figure it rests on.
    run = variant_run(Y1, net_income="9" * 37 + "0")
    operating = output_of(run, "derived_operating_cash_flow")
    assert operating.value is None and "its term" not in operating.reason
    assert "because 100000000000000000000000000000000000017 cannot be stated exactly" in operating.reason
    assert built_from(run, "fcf", "derived_operating_cash_flow")
    assert built_from(run, "fcf_after_stock_compensation_cost", "fcf")
    figures = values(run)
    assert figures["net_income"] == D("9" * 37 + "0") and figures["capex_ppe"] == D(-30)
    assert (figures["owc_change"], figures["closing_operating_working_capital"]) == (D(8), D(98))
    assert {entry.output_id for entry in run.trace}.isdisjoint(
        ("derived_operating_cash_flow", "fcf", "fcf_after_stock_compensation_cost"))


def with_balances(rows, name, opening, closing):
    """The rows with the opening and the closing balance of one operating account replaced."""
    return [
        changed(row, value=D(closing if row.observation_date == Y1.period_end else opening)) if name_of(row) == name else row
        for row in rows
    ]


def test_a_statable_figure_whose_trace_term_cannot_be_stated_is_withheld_with_the_term_named():
    # Receivables of 1E+37 at both dates and inventories of 1E-38 written off to zero: the opening
    # total needs 76 digits and cannot be stated, while the closing total and the change of
    # -1E-38 can. The trace of the change would have to state the opening total.
    rows = with_balances(lines_of(Y1), "owc_trade_receivables", "1" + "0" * 37, "1" + "0" * 37)
    rows = with_balances(rows, "owc_inventories", "0." + "0" * 37 + "1", "0")
    rows = with_balances(rows, "owc_trade_payables", "70", "70")
    run = run_of(snapshot_of(rows, Y1), assumptions_of(Y1))
    net = "9" * 35 + "30"  # 1E+37 less payables of 70
    assert values(run)["closing_operating_working_capital"] == D(net)
    change = output_of(run, "owc_change")
    assert (change.value, change.status) == (None, "withheld")
    assert change.reason.startswith(
        "Output 'owc_change' is withheld because its term 'opening_operating_working_capital' of "
        f"{net}.{'0' * 37}1 cannot be stated exactly as a financial decimal")
    # Everything built on the change is withheld with it.
    assert built_from(run, "derived_operating_cash_flow", "owc_change")
    assert built_from(run, "fcf", "derived_operating_cash_flow")
    assert all(entry.output_id != "owc_change" for entry in run.trace)


def test_a_sum_that_spans_the_whole_range_of_an_input_amount_is_exact_in_all_77_digits():
    # The largest and the smallest amount the input contract admits: 39 integer digits and 38 fractional places.
    run = variant_run(Y1, net_income="9" * 38, da_ppe="0." + "0" * 37 + "1")
    assert values(run)["da_ppe"] == D("1E-38")
    reason = output_of(run, "derived_operating_cash_flow").reason
    assert "100000000000000000000000000000000000002.00000000000000000000000000000000000001 cannot be stated" in reason
    assert built_from(run, "fcf", "derived_operating_cash_flow")


def test_a_withheld_aggregate_of_named_items_withholds_the_operating_cash_flow_built_from_it():
    run = named_items_run(257)
    assert built_from(run, "derived_operating_cash_flow", "noncash_other_named_items")
    assert built_from(run, "fcf", "derived_operating_cash_flow")
