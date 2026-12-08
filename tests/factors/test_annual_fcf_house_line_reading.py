"""`issuer_annual_fcf@1` states its inputs and reads one year's house lines under the accepted mapping.

`.kiro/specs/equity-analysis-storybook/input-mapping.md` fixes the kind, the legitimate
sign and the presence of every house line. These tests take the example's tables from
the shared builder and check two things. The reading gives each line in statement sign
with its cash effect, converted once and never flipped. A table the method cannot read
truthfully withholds every output with a reason that names the line.

The FCF arithmetic, the report checks and the projected-year rules are later behaviors
with their own test files, and the choice of the year's report has its own already. Until the arithmetic exists the method
withholds every output and says so.
"""

from datetime import UTC, date, datetime
from decimal import Decimal as D

import pytest
from fixtures import issuer_example_data as data
from fixtures import issuer_example_tables as tables
from qopenbb_data.modeling.contracts.inputs import AssumptionSet
from qopenbb_data.modeling.contracts.v2 import InputSnapshotV2, ModelRunV2, ObservationV2, OutputResultV2
from qopenbb_data.modeling.models.issuer.annual_fcf import AnnualFcf
from qopenbb_data.modeling.models.issuer.annual_fcf_lines import (
    ACTUAL_STATED,
    LINE_RULES,
    PROJECTED,
    RESERVED_NAMES,
    SHOWN,
    STATED,
    VALUE,
    read_year,
)
from qopenbb_data.modeling.models.protocol_v2 import CandidateResultV2
from qopenbb_data.modeling.validation.lifecycle import evaluate_run

IDENTITY = tables.EXAMPLE_IDENTITY
Y1, Y2, Y3 = data.ACTUAL_YEARS
P1 = data.PROJECTED_YEARS[0]
# The output list the mapping proposes, in the order of its table.
MAPPED_OUTPUTS = (
    "net_income", "net_income_nci", "da_ppe", "da_intangibles", "da_right_of_use",
    "noncash_stock_compensation", "noncash_stock_compensation_cash_settled", "noncash_deferred_tax",
    "noncash_impairment", "noncash_other_named_items", "owc_movement_acquired", "owc_movement_disposed",
    "owc_movement_translation", "owc_movement_reclassified", "owc_change", "stock_compensation_cash_paid",
    "derived_operating_cash_flow", "capex_ppe", "capex_intangibles", "lease_principal", "fcf",
    "fcf_after_stock_compensation_cost", "net_borrowing", "closing_operating_working_capital",
    "asset_sale_proceeds", "acquisitions", "business_disposals", "discontinued_operations",
    "line_check_residual", "line_check_code", "owc_write_down", "operating_cash_flow_residual",
    "operating_cash_flow_code", "validation_status",
)


def lines_of(year, **restated):
    """The year's house line rows as the builder states them, with `restated` lines changed or added."""
    return list(tables.house_line_rows(IDENTITY, year, restated={name: D(value) for name, value in restated.items()}))


def named(rows, name):
    return [row for row in rows if row.metric_id.partition("@")[0] == name]


def without(rows, *names):
    return [row for row in rows if row.metric_id.partition("@")[0] not in names]


def restating(row, **context):
    """The row with fields of its financial context changed, rebuilt through the contract."""
    document = row.model_dump()
    document["context"] |= context
    return ObservationV2.model_validate(document)


def snapshot_of(rows, year=Y1, *, ordered=True, nullable=False):
    """The year's builder snapshot with its house line table replaced, rebuilt through the contract."""
    built = tables.projected_year_snapshot if year.projected else tables.actual_year_snapshot
    document = built(IDENTITY, year).model_dump()
    for item in document["tables"]:
        if item["table_id"] == "house_lines":
            item["rows"] = [row.model_dump() for row in (sorted(rows, key=lambda row: row.record_id) if ordered else rows)]
            item["nullable"] = nullable
    return InputSnapshotV2.model_validate(document)


def twin(row, **changed):
    """A second row of the same line: another publication time keeps the table key distinct."""
    document = row.model_dump() | {"record_id": row.record_id + ".twin", "published_at": datetime(2024, 3, 1, tzinfo=UTC)}
    return ObservationV2.model_validate(document | changed)


def stating_absent(year, *names, value=True):
    """The year's assumption set with further lines stated absent."""
    built = tables.projected_year_assumptions if year.projected else tables.actual_year_assumptions
    document = built(year).model_dump()
    document["assumptions"] = [*document["assumptions"], *(
        {"assumption_id": f"stated_absent.{name}", "value_type": "boolean", "value": value, "origin": "user_supplied",
         "rationale": "The report has no such line", "author": data.AUTHOR}
        for name in names
    )]
    return AssumptionSet.model_validate(document)


def not_stating(year, name):
    """The year's assumption set without the statement that the report has no such line."""
    document = tables.actual_year_assumptions(year).model_dump()
    document["assumptions"] = [item for item in document["assumptions"] if item["assumption_id"] != f"stated_absent.{name}"]
    return AssumptionSet.model_validate(document)


def faults_of(rows, year=Y1, assumptions=None):
    return read_year(snapshot_of(rows, year), assumptions or tables.actual_year_assumptions(year)).faults


def only_fault(rows, year=Y1, assumptions=None):
    (fault,) = faults_of(rows, year, assumptions)
    return fault


def run_of(snapshot, assumptions):
    """Evaluate the method with the installed lifecycle, without rules or a reference: neither exists yet."""
    model = AnnualFcf()
    return evaluate_run(
        model.describe(), snapshot, assumptions, run_id="0" * 32, owner_id="owner-1",
        created_at=datetime(2026, 4, 1, 9, 0, tzinfo=UTC), rules=(),
        calculate=lambda inputs, assumption_set, eligible: model.calculate(inputs, assumption_set),
        candidate_class=CandidateResultV2, output_class=OutputResultV2, run_class=ModelRunV2,
    )


# The method identity and its inputs


def test_the_descriptor_states_the_identity_the_grain_the_tables_and_the_mapped_outputs():
    descriptor = AnnualFcf().describe()
    assert (descriptor.model_id, descriptor.method_version) == tables.ANNUAL_FCF == ("issuer_annual_fcf", "1")
    assert (descriptor.input_schema_id, descriptor.input_schema_version) == (tables.ANNUAL_FCF_SCHEMA, "2")
    # One actual or one projected year: the two slices of convention 14.
    assert descriptor.period_types == ("fiscal_year", "scenario_year")
    assert descriptor.input_ids == tuple(item.table_id for item in tables.actual_year_snapshot(IDENTITY, Y1).tables)
    assert tuple(output.output_id for output in descriptor.outputs) == MAPPED_OUTPUTS
    assert {*tables.VALUATION_OUTPUTS, *tables.YIELD_OUTPUTS, *tables.LAST_ACTUAL_YEAR_OUTPUTS} <= set(MAPPED_OUTPUTS)


def test_every_output_has_the_unit_its_context_carries_and_reads_the_house_lines():
    for output in AnnualFcf().describe().outputs:
        assert output.unit == tables.output_context(Y1, output.output_id).unit
        assert output.value_type == "decimal"
        checked = output.output_id in ("line_check_residual", "line_check_code", "operating_cash_flow_residual",
                                       "operating_cash_flow_code", "validation_status")
        # The report checks read the anchors as well; every other output reads the house lines only.
        assert output.required_input_ids == (("house_lines", "anchors") if checked else ("house_lines",))
    units = {output.output_id: output.unit for output in AnnualFcf().describe().outputs}
    assert {name for name, unit in units.items() if unit == "code"} == {
        "validation_status", "line_check_code", "operating_cash_flow_code",
    }


def test_the_line_table_states_the_kind_and_the_legitimate_sign_the_mapping_gives_each_line():
    signs = {"non_negative": 1, "non_positive": -1, "either": 0}
    for name, rule in LINE_RULES.items():
        assert rule.kind == data.kind_of(name), name
        assert rule.signs == signs[data.allowed_signs(name)], name
    lines = (*data.REQUIRED_LINES, *data.ROW_OR_STATED_ABSENT, *data.SHOWN_ONLY, "net_borrowing")
    assert set(LINE_RULES) == set(lines) - {data.OTHER_NAMED_ITEMS}
    # The aggregate name is an output and a statement, never a house line.
    assert data.OTHER_NAMED_ITEMS not in LINE_RULES
    presence = {name: rule.presence for name, rule in LINE_RULES.items()}
    stated = set(data.ROW_OR_STATED_ABSENT) - {"net_income_nci", data.OTHER_NAMED_ITEMS}
    assert presence == {
        **dict.fromkeys(data.REQUIRED_LINES, VALUE), **dict.fromkeys(stated, STATED), "net_income_nci": ACTUAL_STATED,
        **dict.fromkeys(data.SHOWN_ONLY, SHOWN), "net_borrowing": PROJECTED,
    }


def test_shown_only_lines_and_net_borrowing_have_no_cash_effect_and_every_other_line_but_the_minority_profit_has():
    outside_fcf = {name for name, rule in LINE_RULES.items() if rule.effect == 0}
    assert outside_fcf == {*data.SHOWN_ONLY, "net_borrowing", "net_income_nci"}
    # An increase of an operating asset uses cash, an increase of an operating liability releases it.
    for name in data.OPERATING_ACCOUNTS:
        assert LINE_RULES[name].effect == (1 if name in data.OPERATING_LIABILITIES else -1), name
    # Outside the balances a printed figure is its own cash effect: no line is turned round.
    assert all(rule.effect == 1 for rule in LINE_RULES.values() if rule.effect and rule.kind != "balance")


def test_the_required_groups_are_depreciation_and_amortization_the_operating_balances_and_capex():
    members = {}
    for name, rule in LINE_RULES.items():
        if rule.group:
            members.setdefault(rule.group, []).append(name)
    assert members == {
        "depreciation and amortization": list(data.DA_LINES), "operating balances": list(data.OPERATING_ACCOUNTS),
        "capital spending": list(data.CAPEX_LINES),
    }


# Reading the example


def test_year_one_reads_every_line_in_statement_sign_with_its_cash_effect():
    reading = read_year(tables.actual_year_snapshot(IDENTITY, Y1), tables.actual_year_assumptions(Y1))
    assert reading.faults == ()
    assert (reading.report_id, reading.currency, reading.scale) == ("annual.2023-12-31", "XTS", 6)
    supplied = {name: (line.value, line.cash_effect) for name, line in reading.lines.items() if line.record_ids}
    assert supplied == {
        "net_income": (D(50), D(50)), "net_income_nci": (D(2), None),
        "da_ppe": (D(24), D(24)), "da_intangibles": (D(4), D(4)), "da_right_of_use": (D(2), D(2)),
        "noncash_stock_compensation": (D(4), D(4)), "noncash_deferred_tax": (D(1), D(1)),
        # A balance reads its closing figure; its cash effect is that of the change over the year.
        "owc_trade_receivables": (D(110), D(-10)), "owc_inventories": (D(64), D(-4)),
        "owc_trade_payables": (D(76), D(6)),
        # Payments stay negative as printed: the cash effect of a flow is the flow.
        "capex_ppe": (D(-30), D(-30)), "capex_intangibles": (D(-5), D(-5)), "lease_principal": (D(-2), D(-2)),
    }
    assert {name: reading.lines[name].opening for name in data.OPERATING_ACCOUNTS if reading.lines[name].record_ids} == {
        "owc_trade_receivables": D(100), "owc_inventories": D(60), "owc_trade_payables": D(70),
    }
    assert {name: line.rule.kind for name, line in reading.lines.items()} == {
        name: data.kind_of(name) for name in reading.lines
    }
    # Converted once: the effects of the lines add up to the example's FCF of year one.
    assert sum(line.cash_effect for line in reading.lines.values() if line.cash_effect is not None) == D(40)


def test_every_line_cites_the_rows_it_was_read_from():
    snapshot = tables.actual_year_snapshot(IDENTITY, Y1)
    reading = read_year(snapshot, tables.actual_year_assumptions(Y1))
    rows = next(item.rows for item in snapshot.tables if item.table_id == "house_lines")
    cited = [record_id for line in reading.lines.values() for record_id in line.record_ids]
    assert sorted(cited) == sorted(row.record_id for row in rows)
    assert len(reading.lines["owc_inventories"].record_ids) == 2 and len(reading.lines["net_income"].record_ids) == 1


def test_a_line_stated_absent_is_read_as_zero_and_cites_no_row():
    reading = read_year(tables.actual_year_snapshot(IDENTITY, Y1), tables.actual_year_assumptions(Y1))
    absent = {name for name, line in reading.lines.items() if not line.record_ids}
    assert absent == set(Y1.stated_absent) - {data.OTHER_NAMED_ITEMS}
    assert all(reading.lines[name].value == 0 and reading.lines[name].cash_effect == 0 for name in absent)
    assert reading.lines["owc_prepaid"].opening == 0 and reading.lines["noncash_impairment"].opening is None


@pytest.mark.parametrize("year", data.ACTUAL_YEARS, ids=lambda year: year.label)
def test_the_three_actual_years_read_without_a_fault_and_their_effects_add_up_to_the_example(year):
    reading = read_year(tables.actual_year_snapshot(IDENTITY, year), tables.actual_year_assumptions(year))
    assert reading.faults == ()
    effects = [line.cash_effect for line in reading.lines.values() if line.cash_effect is not None]
    assert sum(effects) == data.EXPECTED_OUTPUTS[year.label]["fcf"]


def test_a_named_movement_and_a_named_non_cash_item_are_read_as_their_own_lines():
    second = read_year(tables.actual_year_snapshot(IDENTITY, Y2), tables.actual_year_assumptions(Y2))
    # Working capital acquired with a business is taken out of the balance change, so it adds to cash.
    acquired = second.lines["owc_movement_acquired"]
    assert (acquired.rule.kind, acquired.value, acquired.cash_effect) == ("movement", D(12), D(12))
    third = read_year(tables.actual_year_snapshot(IDENTITY, Y3), tables.actual_year_assumptions(Y3))
    item = third.lines["noncash_loss_on_disposal_of_equipment"]
    assert (item.rule.kind, item.value, item.cash_effect) == ("expense", D(1), D(1))
    assert item.record_ids == ("line.noncash_loss_on_disposal_of_equipment@annual.2025-12-31.2025-12-31",)
    # Shown beside FCF: read as supplied, without a cash effect.
    assert (third.lines["asset_sale_proceeds"].value, third.lines["asset_sale_proceeds"].cash_effect) == (D(2), None)


def test_a_projected_year_needs_no_minority_profit_and_reads_net_borrowing_outside_fcf():
    reading = read_year(tables.projected_year_snapshot(IDENTITY, P1), tables.projected_year_assumptions(P1))
    assert reading.faults == () and reading.report_id == data.ASSUMPTION_IDENTITY
    assert "net_income_nci" not in reading.lines
    assert (reading.lines["net_borrowing"].value, reading.lines["net_borrowing"].cash_effect) == (D(0), None)


# Signs and kinds


@pytest.mark.parametrize(("name", "value", "direction"), [
    ("capex_ppe", 30, "positive"), ("lease_principal", 2, "positive"), ("da_ppe", -24, "negative"),
    ("noncash_stock_compensation", -4, "negative"),
])
def test_a_one_direction_line_with_the_other_sign_withholds_and_is_not_flipped(name, value, direction):
    snapshot = snapshot_of(lines_of(Y1, **{name: value}))
    reading = read_year(snapshot, tables.actual_year_assumptions(Y1))
    (fault,) = reading.faults
    assert fault == (f"House line '{name}' is {value} and this {LINE_RULES[name].kind} is never {direction}; "
                     "the sign is not flipped")
    # The line is not read at all: no figure with a corrected sign exists anywhere.
    assert name not in reading.lines


def test_a_negative_operating_balance_withholds_with_the_account_named():
    rows = lines_of(Y1)
    opening = min(named(rows, "owc_inventories"), key=lambda row: row.observation_date)
    changed = [*without(rows, "owc_inventories"), *(
        ObservationV2.model_validate(row.model_dump() | {"value": D(-60)}) if row is opening else row
        for row in named(rows, "owc_inventories")
    )]
    fault = only_fault(changed)
    assert "'owc_inventories'" in fault and "never negative" in fault


@pytest.mark.parametrize(("name", "value"), [
    ("net_income", -50), ("noncash_deferred_tax", -1), ("noncash_impairment_reversal", -3),
])
def test_a_two_direction_line_is_read_in_either_sign(name, value):
    # A further named item is supplied instead of the statement that the report has none.
    assumptions = tables.actual_year_assumptions(Y1) if name in Y1.flows else not_stating(Y1, data.OTHER_NAMED_ITEMS)
    reading = read_year(snapshot_of(lines_of(Y1, **{name: value})), assumptions)
    assert reading.faults == ()
    assert (reading.lines[name].value, reading.lines[name].cash_effect) == (D(value), D(value))


def test_a_row_whose_declared_kind_is_not_the_kind_of_its_line_withholds_with_the_line_named():
    rows = lines_of(Y1)
    (capex,) = named(rows, "capex_ppe")
    fault = only_fault([*without(rows, "capex_ppe"), restating(capex, basis="expense")])
    assert "'capex_ppe'" in fault and "'expense'" in fault and "'flow'" in fault


def test_a_shown_only_line_never_withholds_whatever_its_sign_or_declared_kind():
    wrong_sign = read_year(snapshot_of(lines_of(Y3, asset_sale_proceeds=-2), Y3), tables.actual_year_assumptions(Y3))
    assert wrong_sign.faults == ()
    # Shown as supplied; whether the year is validated is the report checks' question.
    assert wrong_sign.lines["asset_sale_proceeds"].value == D(-2)
    rows = lines_of(Y3)
    (proceeds,) = named(rows, "asset_sale_proceeds")
    wrong_kind = [*without(rows, "asset_sale_proceeds"), restating(proceeds, basis="expense")]
    assert faults_of(wrong_kind, Y3) == ()
    assert faults_of(without(rows, "asset_sale_proceeds"), Y3) == ()


def test_the_cash_effect_of_an_amount_with_more_digits_than_the_default_decimal_context_is_exact():
    rows = lines_of(Y1, net_income="12345678901234567890123.123456789")
    (closing,) = [row for row in named(rows, "owc_trade_receivables") if row.observation_date == Y1.period_end]
    wide = ObservationV2.model_validate(closing.model_dump() | {"value": D("12345678901234567890123.123456789")})
    reading = read_year(snapshot_of([wide if row is closing else row for row in rows]), tables.actual_year_assumptions(Y1))
    assert reading.faults == ()
    # 33 significant digits: the default context of 28 would round the difference and the product.
    assert reading.lines["owc_trade_receivables"].cash_effect == D("-12345678901234567890023.123456789")
    assert reading.lines["net_income"].cash_effect == D("12345678901234567890123.123456789")


def test_net_borrowing_in_an_actual_year_is_read_and_never_enters_the_cash_effects():
    reading = read_year(snapshot_of(lines_of(Y1, net_borrowing=10)), tables.actual_year_assumptions(Y1))
    assert reading.faults == ()
    assert (reading.lines["net_borrowing"].value, reading.lines["net_borrowing"].cash_effect) == (D(10), None)


def test_a_wrong_kind_on_the_minority_profit_withholds_because_the_line_enters_the_yield():
    rows = lines_of(Y1)
    (minority,) = named(rows, "net_income_nci")
    fault = only_fault([*without(rows, "net_income_nci"), restating(minority, basis="flow")])
    assert "'net_income_nci'" in fault and "'flow'" in fault and "'profit'" in fault
    # A loss attributable to noncontrolling interests is a legitimate figure.
    assert faults_of(lines_of(Y1, net_income_nci=-2)) == ()


def test_a_faulty_net_borrowing_row_never_withholds_and_is_recorded_for_its_own_output():
    rows = lines_of(Y1, net_borrowing=10)
    (borrowing,) = named(rows, "net_borrowing")
    reading = read_year(snapshot_of([*without(rows, "net_borrowing"), restating(borrowing, basis="expense")]),
                        tables.actual_year_assumptions(Y1))
    assert reading.faults == () and "net_borrowing" not in reading.lines
    assert set(reading.unread) == {"net_borrowing"}
    assert "'net_borrowing'" in reading.unread["net_borrowing"] and "'expense'" in reading.unread["net_borrowing"]
    assert sum(line.cash_effect for line in reading.lines.values() if line.cash_effect is not None) == D(40)
    # A sound year records nothing.
    assert read_year(tables.actual_year_snapshot(IDENTITY, Y1), tables.actual_year_assumptions(Y1)).unread == {}


# Projected and reported lines


def test_a_year_that_mixes_projected_and_reported_lines_withholds():
    projected = list(tables.projected_line_rows(IDENTITY, P1))
    (income,) = named(projected, "net_income")
    reported = ObservationV2.model_validate(income.model_dump() | {"capture": "provider_api", "category": "provider"})
    document = tables.projected_year_snapshot(IDENTITY, P1).model_dump()
    for item in document["tables"]:
        if item["table_id"] == "house_lines":
            item["rows"] = [row.model_dump() for row in (*without(projected, "net_income"), reported)]
    reading = read_year(InputSnapshotV2.model_validate(document), tables.projected_year_assumptions(P1))
    # The fewer lines are named: here the one reported line among the projected ones.
    assert ("The year mixes projected and reported lines (reported: net_income); "
            "a year is either projected or actual") in reading.faults


def test_one_projected_line_in_a_reported_year_is_named_as_the_projected_one():
    rows = lines_of(Y1)
    (capex,) = named(rows, "capex_ppe")
    estimate = ObservationV2.model_validate(capex.model_dump() | {"capture": "analyst_projection", "category": "estimate"})
    fault = only_fault([*without(rows, "capex_ppe"), estimate])
    assert "(projected: capex_ppe)" in fault


@pytest.mark.parametrize("year", data.PROJECTED_YEARS, ids=lambda year: year.label)
def test_every_projected_year_of_the_example_is_read_as_projected(year):
    reading = read_year(tables.projected_year_snapshot(IDENTITY, year), tables.projected_year_assumptions(year))
    assert reading.faults == () and reading.unread == {}


def test_award_cash_paid_a_cash_settled_expense_and_a_translation_movement_keep_their_printed_sign_as_cash_effect():
    supplied = {"stock_compensation_cash_paid": -3, "noncash_stock_compensation_cash_settled": 5,
                "owc_movement_translation": -4}
    assumptions = tables.actual_year_assumptions(Y1)
    for name in supplied:
        document = assumptions.model_dump()
        document["assumptions"] = [item for item in document["assumptions"] if item["assumption_id"] != f"stated_absent.{name}"]
        assumptions = AssumptionSet.model_validate(document)
    reading = read_year(snapshot_of(lines_of(Y1, **supplied)), assumptions)
    assert reading.faults == ()
    assert {name: reading.lines[name].cash_effect for name in supplied} == {name: D(value) for name, value in supplied.items()}


# Rows that are not one figure of one issuer's line


def test_a_flow_line_with_two_rows_withholds_with_the_line_named():
    rows = lines_of(Y1)
    (capex,) = named(rows, "capex_ppe")
    assert only_fault([*rows, twin(capex)]) == "House line 'capex_ppe' has 2 rows where one is expected"


def test_two_balances_of_one_account_on_one_date_withhold_with_the_account_named():
    rows = lines_of(Y1)
    opening, closing = sorted(named(rows, "owc_inventories"), key=lambda row: row.observation_date)
    same_date = twin(opening, observation_date=closing.observation_date, context=closing.context.model_dump())
    fault = only_fault([row for row in rows if row is not opening] + [same_date])
    assert "'owc_inventories'" in fault and "opening and one closing" in fault


def test_a_third_balance_of_one_account_withholds_with_the_account_named():
    rows = lines_of(Y1)
    opening = min(named(rows, "owc_inventories"), key=lambda row: row.observation_date)
    mid_year = date(2023, 6, 30)
    third = twin(opening, observation_date=mid_year, context=opening.context.model_dump() | {"period_end": mid_year})
    fault = only_fault([*rows, third])
    assert fault == "Operating balance 'owc_inventories' needs one opening and one closing row and has 3"


def test_an_account_with_two_misread_rows_names_the_same_fault_in_any_row_order():
    opening, closing = sorted(named(lines_of(Y1), "owc_inventories"), key=lambda row: row.observation_date)
    wrong_sign = ObservationV2.model_validate(opening.model_dump() | {"value": D(-60)})
    rows = [*without(lines_of(Y1), "owc_inventories"), wrong_sign, restating(closing, basis="flow")]
    faults = {read_year(snapshot_of(order, ordered=False), tables.actual_year_assumptions(Y1)).faults
              for order in (rows, rows[::-1], [*rows[-2:], *rows[:-2]], [rows[-1], *rows[:-2], rows[-2]])}
    # The opening balance is the earlier row, so its fault is the one named.
    assert faults == {("House line 'owc_inventories' is -60 and this balance is never negative; the sign is not flipped",)}


def test_the_reading_and_its_faults_do_not_depend_on_the_order_of_the_rows():
    faulty = without(lines_of(Y1, capex_ppe=30, restructuring_provision=7), "lease_principal")
    (income,) = named(faulty, "net_income")
    faulty = [*without(faulty, "net_income"), restating(income, currency="XXX")]
    for rows in (lines_of(Y1), faulty):
        forward = read_year(snapshot_of(rows), tables.actual_year_assumptions(Y1))
        backward = read_year(snapshot_of(sorted(rows, key=lambda row: row.record_id, reverse=True), ordered=False),
                             tables.actual_year_assumptions(Y1))
        assert backward == forward and list(backward.lines) == list(forward.lines)
    assert len(forward.faults) == 4


def test_a_row_that_names_no_report_withholds_with_the_line_named():
    rows = lines_of(Y1)
    (capex,) = named(rows, "capex_ppe")
    unnamed = ObservationV2.model_validate(capex.model_dump() | {"metric_id": "capex_ppe"})
    reading = read_year(snapshot_of([*without(rows, "capex_ppe"), unnamed]), tables.actual_year_assumptions(Y1))
    assert reading.faults == ("House lines name no report after '@': capex_ppe",) and reading.lines == {}


def test_rows_that_are_not_currency_amounts_withhold():
    rows = [restating(row, unit="shares", currency=None) for row in lines_of(Y1)]
    reading = read_year(snapshot_of(rows), tables.actual_year_assumptions(Y1))
    assert reading.faults == ("House lines of the year state no currency amount",)
    assert (reading.currency, reading.scale) == (None, None)


def test_a_row_of_another_issuer_withholds_with_the_line_named():
    rows = lines_of(Y1)
    (capex,) = named(rows, "capex_ppe")
    foreign = ObservationV2.model_validate(capex.model_dump() | {"entity_id": "SYNTHETIC-ISSUER-B"})
    fault = only_fault([*without(rows, "capex_ppe"), foreign])
    assert fault == "House lines of the year are rows of more than one issuer: capex_ppe"


def test_a_shown_only_line_with_two_rows_is_recorded_as_unread_and_never_withholds():
    rows = lines_of(Y3)
    (proceeds,) = named(rows, "asset_sale_proceeds")
    reading = read_year(snapshot_of([*rows, twin(proceeds)], Y3), tables.actual_year_assumptions(Y3))
    assert reading.faults == () and "asset_sale_proceeds" not in reading.lines
    assert reading.unread == {"asset_sale_proceeds": "House line 'asset_sale_proceeds' has 2 rows where one is expected"}
    assert sum(line.cash_effect for line in reading.lines.values() if line.cash_effect is not None) == D(54)


def test_a_shown_only_line_in_another_currency_still_withholds_through_the_years_currency_and_scale():
    rows = lines_of(Y3)
    (proceeds,) = named(rows, "asset_sale_proceeds")
    fault = only_fault([*without(rows, "asset_sale_proceeds"), restating(proceeds, currency="XXX")], Y3)
    assert "differ in currency or scale" in fault and "asset_sale_proceeds in XXX at scale 6" in fault


# Currency and scale


@pytest.mark.parametrize(("context", "stated"), [({"currency": "XXX"}, "XXX at scale 6"), ({"scale": 3}, "XTS at scale 3")])
def test_rows_of_one_year_that_differ_in_currency_or_scale_withhold_with_the_line_named(context, stated):
    rows = lines_of(Y1)
    (capex,) = named(rows, "capex_ppe")
    reading = read_year(snapshot_of([*without(rows, "capex_ppe"), restating(capex, **context)]),
                        tables.actual_year_assumptions(Y1))
    (fault,) = reading.faults
    assert "differ in currency or scale" in fault and f"capex_ppe in {stated}" in fault and "XTS at scale 6" in fault
    # No currency is invented for a year whose rows contradict each other.
    assert (reading.currency, reading.scale) == (None, None)


# Presence


def test_a_year_without_net_income_withholds_and_a_stated_absence_does_not_replace_it():
    rows = without(lines_of(Y1), "net_income")
    assert only_fault(rows) == "Required house line 'net_income' has no value"
    assert only_fault(rows, assumptions=stating_absent(Y1, "net_income")) == "Required house line 'net_income' has no value"


@pytest.mark.parametrize("name", [
    "lease_principal", "noncash_stock_compensation", "noncash_deferred_tax", "net_income_nci", "da_intangibles",
    "capex_intangibles", "owc_trade_payables",
])
def test_a_line_that_is_simply_absent_withholds_and_is_not_read_as_zero(name):
    reading = read_year(snapshot_of(without(lines_of(Y1), name)), tables.actual_year_assumptions(Y1))
    (fault,) = reading.faults
    assert f"'{name}'" in fault and "neither a row nor the statement" in fault and f"stated_absent.{name}" in fault
    assert name not in reading.lines


def test_the_same_line_stated_absent_is_read_as_zero():
    rows = without(lines_of(Y1), "lease_principal")
    reading = read_year(snapshot_of(rows), stating_absent(Y1, "lease_principal"))
    assert reading.faults == () and reading.lines["lease_principal"].cash_effect == 0


def test_a_statement_of_absence_is_defined_only_for_a_line_that_needs_a_row_or_a_statement():
    # Net borrowing: a projected year without the row keeps its FCF and has no such line, stated or not.
    rows = without(tables.projected_line_rows(IDENTITY, P1), "net_borrowing")
    projected = read_year(snapshot_of(rows, P1), stating_absent(P1, "net_borrowing"))
    assert projected.faults == () and "net_borrowing" not in projected.lines
    # A shown-only item is shown as not supplied, never as a zero.
    shown = read_year(snapshot_of(lines_of(Y1)), stating_absent(Y1, "asset_sale_proceeds"))
    assert shown.faults == () and "asset_sale_proceeds" not in shown.lines
    # Net income cannot be stated absent: no zero profit is invented beside the withholding.
    starting = read_year(snapshot_of(without(lines_of(Y1), "net_income")), stating_absent(Y1, "net_income"))
    assert starting.faults == ("Required house line 'net_income' has no value",) and "net_income" not in starting.lines


def test_the_minority_profit_stated_absent_is_zero_in_an_actual_year_and_no_line_in_a_projected_year():
    actual = read_year(snapshot_of(without(lines_of(Y1), "net_income_nci")), stating_absent(Y1, "net_income_nci"))
    line = actual.lines["net_income_nci"]
    assert actual.faults == () and (line.value, line.cash_effect, line.record_ids) == (D(0), None, ())
    # A projected year needs no such profit, so a statement about it creates nothing.
    projected = read_year(tables.projected_year_snapshot(IDENTITY, P1), stating_absent(P1, "net_income_nci"))
    assert projected.faults == () and "net_income_nci" not in projected.lines


def test_a_null_row_is_no_statement_about_the_report_and_its_line_counts_as_not_supplied():
    rows = lines_of(Y1)
    (lease,) = named(rows, "lease_principal")
    null = ObservationV2.model_validate(lease.model_dump() | {"value": None})
    reading = read_year(snapshot_of([*without(rows, "lease_principal"), null], nullable=True),
                        tables.actual_year_assumptions(Y1))
    (fault,) = reading.faults
    assert "'lease_principal'" in fault and "neither a row nor the statement" in fault


def test_a_statement_with_the_value_false_does_not_state_a_line_absent():
    rows = without(lines_of(Y1), "lease_principal")
    reading = read_year(snapshot_of(rows), stating_absent(Y1, "lease_principal", value=False))
    (fault,) = reading.faults
    assert "'lease_principal'" in fault and "neither a row nor the statement" in fault
    assert "lease_principal" not in reading.lines


def test_a_non_cash_name_without_an_item_is_not_a_named_item():
    fault = only_fault(lines_of(Y1, noncash_=1))
    assert "'noncash_'" in fault and "not a house line" in fault


def test_a_year_that_neither_supplies_another_named_item_nor_states_it_has_none_withholds():
    fault = only_fault(lines_of(Y1), assumptions=not_stating(Y1, data.OTHER_NAMED_ITEMS))
    assert "noncash_<named item>" in fault and f"stated_absent.{data.OTHER_NAMED_ITEMS}" in fault


@pytest.mark.parametrize(("name", "value"), [("noncash_impairment", 3), ("owc_movement_acquired", 12)])
def test_a_line_with_both_a_row_and_a_stated_absence_withholds(name, value):
    assert name in Y1.stated_absent
    fault = only_fault(lines_of(Y1, **{name: value}))
    assert f"'{name}'" in fault and "both a row and the statement" in fault


def test_another_named_item_beside_the_statement_that_the_report_has_none_withholds():
    fault = only_fault(lines_of(Y1, noncash_gain_on_lease_modification=-1))
    assert "both a row and the statement" in fault and "noncash_gain_on_lease_modification" in fault


@pytest.mark.parametrize(("members", "group"), [
    (data.CAPEX_LINES, "capital spending"), (data.DA_LINES, "depreciation and amortization"),
    (("owc_trade_receivables", "owc_inventories", "owc_trade_payables"), "operating balances"),
])
def test_a_required_group_whose_members_are_all_stated_absent_withholds_with_the_group_named(members, group):
    fault = only_fault(without(lines_of(Y1), *members), assumptions=stating_absent(Y1, *members))
    assert fault == f"Required group '{group}' has no member with a value"


def test_a_required_group_is_satisfied_by_one_member_and_zero_counts_as_a_value():
    rows = without(lines_of(Y1, capex_ppe=0), "capex_intangibles")
    reading = read_year(snapshot_of(rows), stating_absent(Y1, "capex_intangibles"))
    assert reading.faults == () and reading.lines["capex_ppe"].cash_effect == 0


def test_an_operating_account_with_one_balance_only_withholds_with_the_account_named():
    rows = lines_of(Y1)
    opening = min(named(rows, "owc_inventories"), key=lambda row: row.observation_date)
    fault = only_fault([row for row in rows if row is not opening])
    assert "'owc_inventories'" in fault and "opening and one closing" in fault


def test_statements_about_another_report_say_nothing_about_this_one():
    other = tables.actual_year_assumptions(Y1).model_dump() | {"version": "annual.2024-12-31"}
    faults = faults_of(lines_of(Y1), assumptions=AssumptionSet.model_validate(other))
    assert len(faults) == len(Y1.stated_absent)
    assert all("neither a row nor the statement" in fault for fault in faults)


# Names the method does not read


def test_a_provider_lump_of_other_non_cash_items_is_refused():
    fault = only_fault(lines_of(Y1, **{data.OTHER_NAMED_ITEMS: 3}))
    assert f"'{data.OTHER_NAMED_ITEMS}'" in fault and "provider lump" in fault
    # The lump is no named item either: with a named item's statement missing it would still be refused.
    assert data.OTHER_NAMED_ITEMS not in read_year(
        snapshot_of(lines_of(Y1, **{data.OTHER_NAMED_ITEMS: 3})), tables.actual_year_assumptions(Y1)).lines


@pytest.mark.parametrize("name", [
    "noncash_operating_lease_cost", "noncash_lease_cost", "noncash_interest_expense", "noncash_interest_paid",
    "noncash_finance_cost", "noncash_current_tax_expense", "noncash_income_taxes_paid",
])
def test_a_cash_cost_or_a_cost_that_stays_in_net_income_is_refused_under_a_non_cash_name(name):
    # Decision 60: operating lease cost stays in net income, and interest and current tax are cash costs.
    assert name in RESERVED_NAMES
    fault = only_fault(lines_of(Y1, **{name: 6}))
    assert fault == (f"House line '{name}' names a cost that stays in net income or is paid in cash; "
                     "it is not a non-cash item and is not added back")
    # Like the lump it is no named item: it is not read, and it does not answer for the statement
    # that the report has no other named item.
    reading = read_year(snapshot_of(lines_of(Y1, **{name: 6})), tables.actual_year_assumptions(Y1))
    assert name not in reading.lines
    (fault, missing) = faults_of(lines_of(Y1, **{name: 6}), assumptions=not_stating(Y1, data.OTHER_NAMED_ITEMS))
    assert f"'{name}'" in fault and "'noncash_<named item>' has neither a row nor the statement" in missing


def test_the_reserved_names_are_the_seven_of_the_owner_decision():
    assert len(RESERVED_NAMES) == 7 and all(name.startswith("noncash_") for name in RESERVED_NAMES)
    assert RESERVED_NAMES.isdisjoint(LINE_RULES)


def test_a_named_non_cash_item_that_resembles_a_reserved_name_is_still_read_and_added_back():
    # Accretion of interest on a provision is a non-cash charge the report can name.
    reading = read_year(snapshot_of(lines_of(Y1, noncash_interest_accretion=2)),
                        not_stating(Y1, data.OTHER_NAMED_ITEMS))
    assert reading.faults == ()
    assert (reading.lines["noncash_interest_accretion"].value, reading.lines["noncash_interest_accretion"].cash_effect) == (
        D(2), D(2))
    run = run_of(snapshot_of(lines_of(Y1, noncash_interest_accretion=2)), not_stating(Y1, data.OTHER_NAMED_ITEMS))
    figures = {output.output_id: output.value for output in run.outputs}
    assert (figures["noncash_other_named_items"], figures["fcf"]) == (D(2), D(42))


def test_an_unknown_line_name_withholds_unless_it_names_a_non_cash_item():
    fault = only_fault(lines_of(Y1, restructuring_provision=7))
    assert "'restructuring_provision'" in fault and "not a house line" in fault


def test_every_fault_of_a_year_is_reported_with_its_line():
    rows = without(lines_of(Y1, capex_ppe=30, restructuring_provision=7), "lease_principal")
    faults = faults_of(rows)
    assert len(faults) == 3
    assert [name for name in ("capex_ppe", "restructuring_provision", "lease_principal")
            if any(f"'{name}'" in fault for fault in faults)] == ["capex_ppe", "restructuring_provision", "lease_principal"]


# One report: the choice among several is tested in test_annual_fcf_one_report_per_year.py


def test_a_table_with_two_reports_versions_of_the_year_is_read_from_one_and_never_mixed():
    later = tables.house_line_rows(IDENTITY, Y2, report=tables.annual_report(Y3), restated={"net_income": D(57)}, opening=False)
    snapshot = tables.actual_year_snapshot(IDENTITY, Y2, other_versions=later)
    reading = read_year(snapshot, tables.actual_year_assumptions(Y2))
    assert reading.faults == () and reading.report_id == "annual.2024-12-31"
    assert reading.lines["net_income"].value == Y2.flows["net_income"]
    assert all("annual.2024-12-31" in record_id for line in reading.lines.values() for record_id in line.record_ids)


def test_an_empty_house_line_table_withholds():
    reading = read_year(snapshot_of([]), tables.actual_year_assumptions(Y1))
    assert reading.faults == ("Table 'house_lines' holds no house line of the year",)


# Through the installed lifecycle


def test_a_year_that_cannot_be_read_withholds_every_output_with_the_reason_naming_the_line():
    run = run_of(snapshot_of(lines_of(Y1, capex_ppe=30)), tables.actual_year_assumptions(Y1))
    assert isinstance(run, ModelRunV2)
    assert tuple(output.output_id for output in run.outputs) == MAPPED_OUTPUTS
    assert {output.status for output in run.outputs} == {"withheld"}
    assert {output.value for output in run.outputs} == {None} and {output.context for output in run.outputs} == {None}
    (reason,) = {output.reason for output in run.outputs}
    assert "'capex_ppe'" in reason and "never positive" in reason


def test_several_faults_are_all_named_in_the_withholding_reason():
    rows = without(lines_of(Y1, capex_ppe=30), "lease_principal")
    (reason,) = {output.reason for output in run_of(snapshot_of(rows), tables.actual_year_assumptions(Y1)).outputs}
    assert "'capex_ppe'" in reason and "'lease_principal'" in reason


def test_a_long_list_of_faults_stays_within_the_length_of_a_reason_and_counts_what_it_leaves_out():
    unknown = {f"unmapped_provider_field_{index:03d}_{'x' * 40}": 1 for index in range(120)}
    snapshot = snapshot_of(lines_of(Y1, **unknown))
    faults = read_year(snapshot, tables.actual_year_assumptions(Y1)).faults
    assert len(faults) == 120 and len("; ".join(faults)) > 4096
    (reason,) = {output.reason for output in run_of(snapshot, tables.actual_year_assumptions(Y1)).outputs}
    assert len(reason) <= 4096
    named_faults = [fault for fault in faults if fault in reason]
    assert 0 < len(named_faults) < 120 and reason.endswith(f"; and {120 - len(named_faults)} more")


def test_a_readable_year_is_calculated_and_no_reason_of_it_names_a_fault_of_the_reading():
    run = run_of(tables.actual_year_snapshot(IDENTITY, Y1), tables.actual_year_assumptions(Y1))
    fcf = next(output for output in run.outputs if output.output_id == "fcf")
    assert (fcf.value, fcf.status) == (D(40), "unverified")
    # What a readable year withholds is a line it does not supply or a check that is not calculated here.
    reasons = {output.reason for output in run.outputs if output.status == "withheld"}
    assert reasons and all("is not supplied" in reason or "report checks" in reason for reason in reasons)
