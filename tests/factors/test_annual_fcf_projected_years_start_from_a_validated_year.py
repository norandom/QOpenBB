"""Projected years one to five run through `issuer_annual_fcf@1`, and year one starts from a validated year.

A projected year is calculated by the same method as an actual year, from supplied
projected statement lines. Its FCF is "calculated" from an analyst's projection: it has no
report to tie to, so it states no validation status and no report check. What a projected
year adds to the reading of an actual year is tested here:

- the projection has one assumption identity, carried by the line names, the source of
  every row and the assumption set, and it states its source or analyst owner;
- the input states that projected net income excludes interest on excess cash, because the
  valuation adds excess cash itself;
- year one, the year that opens on the last actual fiscal year end, starts only from a
  validated last actual year whose closing net operating working capital equals the total
  of year one's opening balances. That total is how a changed account set is detected.

Each of these withholds the projected year with its reason. Net borrowing stays outside FCF:
a year without it keeps its FCF and has no net borrowing figure, and the valuation then
names the year. Years two to five are not compared with the year before.

Tables come from the shared builder under `.kiro/specs/equity-analysis-storybook/input-mapping.md`.
The figures are those of `.kiro/specs/equity-analysis-storybook/annual-fcf-net-income-example.md`.
"""

import hashlib
import json
import random
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal as D

import pytest
from fixtures import issuer_example_data as data
from fixtures import issuer_example_tables as tables
from qopenbb_data.modeling.contracts.inputs import AssumptionSet
from qopenbb_data.modeling.contracts.v2 import InputSnapshotV2, ModelRunV2, ObservationV2, OutputResultV2
from qopenbb_data.modeling.models.issuer.annual_fcf import OUTPUT_IDS, AnnualFcf
from qopenbb_data.modeling.models.protocol_v2 import CandidateResultV2
from qopenbb_data.modeling.validation.lifecycle import evaluate_run
from qopenbb_data.modeling.verification.issuer.annual_fcf_reference import annual_fcf_reference

IDENTITY = tables.EXAMPLE_IDENTITY
Y1, Y2, Y3 = data.ACTUAL_YEARS
P1, P2, P3, P4, P5 = data.PROJECTED_YEARS
OWNER, STATEMENT = "projection_owner", "projected_net_income_excludes_interest_on_excess_cash"
STATUS, CLOSING = "validation_status", "closing_operating_working_capital"
NOT_VALIDATED = "Forecast year one needs a validated last actual year"
# The example document's projected lines as it prints them, in magnitudes: net income, D&A, stock
# compensation, deferred tax, closing working capital, capex, lease principal, net borrowing; then
# what it derives from them: operating cash flow, FCF and FCF after stock-compensation cost.
EXAMPLE = {
    "FY2026": ((63, 36, 5, 1, 117, 42, 3, 0), (100, 55, 50)),
    "FY2027": ((66, 37, 6, 1, 122, 44, 3, 10), (105, 58, 52)),
    "FY2028": ((70, 39, 6, 1, 128, 46, 3, 0), (110, 61, 55)),
    "FY2029": ((73, 41, 6, 1, 134, 49, 3, -10), (115, 63, 57)),
    "FY2030": ((77, 43, 7, 1, 140, 51, 3, 0), (122, 68, 61)),
}
# The runs of the three actual years as HEAD 6d3bc17 gave them, before projected years had rules
# of their own: the SHA-256 of the whole saved run, outputs, trace, checks and evidence.
ACTUAL_RUNS_BEFORE = {
    "FY2023": "fd474546359bd9c9a3666a1d0338159ec10ec3c9d6da2d985e9e8a8c07195597",
    "FY2024": "989de703218fad8145fc3a7adfb585f087ab96bd8d7ffcf2d8a5bce2486e3415",
    "FY2025": "a8a8555ac1134893bc87432898d0f85de5544150788dfe2ba727a7aac11a80c0",
}


def name_of(row):
    return row.metric_id.partition("@")[0]


def changed(row, context=None, **fields):
    """The row with fields or parts of its financial context changed, rebuilt through the contract."""
    document = row.model_dump() | fields
    document["context"] |= context or {}
    return ObservationV2.model_validate(document)


def lines_of(year):
    return list(tables.projected_line_rows(IDENTITY, year))


def without(rows, *names):
    return [row for row in rows if name_of(row) not in names]


def with_value(rows, name, value, *, opening=False):
    """The rows with one line's figure replaced; for an operating account its opening or its closing balance."""
    dates = sorted({row.observation_date for row in rows if name_of(row) == name})
    day = dates[0] if opening else dates[-1]
    return [changed(row, value=D(str(value))) if name_of(row) == name and row.observation_date == day else row
            for row in rows]


def parents(*, status=D(1), closing=D(112), year=Y3, withheld=None):
    """The last actual year's two predecessor rows; a `withheld` output is the null row of a withheld parent."""
    rows = tables.annual_fcf_rows(IDENTITY, year, table_id="last_actual_year", output_ids=(CLOSING, STATUS))
    nulls = tables.annual_fcf_rows(IDENTITY, year, table_id="last_actual_year", output_ids=withheld or (),
                                   withheld_reason="The year could not be read")
    stated = {CLOSING: closing, STATUS: status}
    kept = [changed(row, value=stated[row.metric_id.partition(".")[2]]) for row in rows
            if row.metric_id.partition(".")[2] not in (withheld or ())]
    return [*kept, *nulls]


def snapshot_of(year, lines=None, last_actual=None, *, identity=IDENTITY, ordered=True):
    """The projected year's builder snapshot with its house lines and its predecessor rows replaced."""
    document = tables.projected_year_snapshot(identity, year).model_dump()
    replaced = {"house_lines": lines, "last_actual_year": last_actual}
    for item in document["tables"]:
        rows = replaced.get(item["table_id"])
        if rows is not None:
            rows = sorted(rows, key=lambda row: row.record_id) if ordered else rows
            item["rows"] = [row.model_dump() for row in rows]
            # Only a nullable table takes the null row of a withheld parent output.
            item["nullable"] = any(row.value is None for row in rows)
    return InputSnapshotV2.model_validate(document)


def assumptions_of(year, *, dropping=(), stating=(), **fields):
    """The projected set without the items in `dropping`, with the items in `stating`, and with `fields` replaced."""
    document = tables.projected_year_assumptions(year).model_dump()
    replaced = {item["assumption_id"] for item in stating} | set(dropping)
    document["assumptions"] = [item for item in document["assumptions"] if item["assumption_id"] not in replaced]
    document["assumptions"] += list(stating)
    return AssumptionSet.model_validate(document | fields)


def stated(assumption_id, value, value_type, *, origin="user_supplied", author=data.AUTHOR):
    author = author if origin == "user_supplied" else None
    return {"assumption_id": assumption_id, "value_type": value_type, "value": value, "origin": origin,
            "rationale": "Stated for the test", "author": author}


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


def run(year=P1, lines=None, last_actual=None, **assumptions):
    return run_of(snapshot_of(year, lines, last_actual), assumptions_of(year, **assumptions))


def values(result):
    return {output.output_id: output.value for output in result.outputs}


def output_of(result, output_id):
    return next(output for output in result.outputs if output.output_id == output_id)


def withheld_reason(result):
    """The one reason of a year that is withheld as a whole: no output has a value and all state the same reason."""
    assert isinstance(result, ModelRunV2)
    assert set(values(result).values()) == {None}
    assert {output.status for output in result.outputs} == {"withheld"}
    (reason,) = {output.reason for output in result.outputs}
    # Nothing verifies a year that states no figure.
    assert "match" not in {item.status for item in result.verification}
    return reason


def fcf_is_verified(result):
    return (output_of(result, "fcf").status, next(
        item.status for item in result.verification if item.output_id == "fcf")) == ("verified", "match")


# The example: five projected years through the same method


@pytest.mark.parametrize("year", data.PROJECTED_YEARS, ids=lambda year: year.label)
def test_a_projected_year_of_the_example_gives_every_figure_of_the_example_document_and_verifies(year):
    (income, amortised, stock, deferred, closing, capex, lease, borrowing), (operating, fcf, after) = EXAMPLE[year.label]
    result = run(year)
    figures = values(result)
    assert figures["net_income"] == D(income)
    assert figures["da_ppe"] + figures["da_intangibles"] + figures["da_right_of_use"] == D(amortised)
    assert (figures["noncash_stock_compensation"], figures["noncash_deferred_tax"]) == (D(stock), D(deferred))
    assert figures[CLOSING] == D(closing)
    # Payments keep the statement sign: the example prints their magnitudes.
    assert figures["capex_ppe"] + figures["capex_intangibles"] == D(-capex)
    assert figures["lease_principal"] == D(-lease)
    assert figures["net_borrowing"] == D(borrowing)
    assert (figures["derived_operating_cash_flow"], figures["fcf"], figures["fcf_after_stock_compensation_cost"]) == (
        D(operating), D(fcf), D(after))
    # The same sum as for an actual year, and net borrowing is no part of it.
    assert figures["fcf"] == D(income + amortised + stock + deferred - capex - lease) - figures["owc_change"]
    stated_figures = {output.output_id for output in result.outputs if output.value is not None}
    assert {output_of(result, name).status for name in stated_figures} == {"verified"}
    assert fcf_is_verified(result)


def test_the_five_projected_years_give_the_examples_fcf_in_order():
    assert [values(run(year))["fcf"] for year in data.PROJECTED_YEARS] == [D(55), D(58), D(61), D(63), D(68)]


@pytest.mark.parametrize("year", data.PROJECTED_YEARS, ids=lambda year: year.label)
def test_a_projected_year_is_calculated_and_never_validated(year):
    result = run(year)
    for name in ("validation_status", "line_check_residual", "line_check_code", "operating_cash_flow_residual",
                 "operating_cash_flow_code"):
        output = output_of(result, name)
        assert (output.value, output.status) == (None, "withheld")
        assert "projected year has no report to tie to" in output.reason
    # No status row can read as validated: the status has no value, and FCF is still shown.
    assert values(result)["fcf"] is not None


def test_only_year_one_opens_on_the_last_actual_fiscal_year_end_and_reads_the_last_actual_year():
    effective = tables.projected_year_assumptions(P1).effective_date
    assert effective == Y3.period_end
    assert [year.opening_date == effective for year in data.PROJECTED_YEARS] == [True, False, False, False, False]
    for year in data.PROJECTED_YEARS[1:]:
        (table,) = [item for item in tables.projected_year_snapshot(IDENTITY, year).tables
                    if item.table_id == "last_actual_year"]
        assert table.rows == ()


# Year one starts only from a validated last actual year


@pytest.mark.parametrize(("last_actual", "expected"), [
    (parents(status=D(0)), "the status of the last actual year FY2025 is 0, calculated, not validated"),
    (parents(status=D(2)), "the status of the last actual year FY2025 is 2, which reads as not validated"),
    (parents(withheld=(STATUS,)),
     "the status of the last actual year FY2025 has no value (The year could not be read)"),
    (parents(withheld=(STATUS, CLOSING)),
     "the status of the last actual year FY2025 has no value (The year could not be read)"),
    ([row for row in parents() if row.metric_id.endswith(CLOSING)],
     "table 'last_actual_year' holds no 'issuer_annual_fcf.validation_status'"),
    ([], "table 'last_actual_year' holds no 'issuer_annual_fcf.validation_status'"),
], ids=["status-0", "another-status-value", "status-withheld", "whole-year-withheld", "no-status-row", "empty-table"])
def test_year_one_from_a_last_actual_year_that_is_not_validated_is_withheld_with_that_reason(last_actual, expected):
    reason = withheld_reason(run(P1, last_actual=last_actual))
    assert f"{NOT_VALIDATED}: {expected}" in reason


def test_a_withheld_closing_working_capital_of_the_last_actual_year_withholds_year_one():
    reason = withheld_reason(run(P1, last_actual=parents(withheld=(CLOSING,))))
    assert ("Forecast year one starts from the last actual year's closing net operating working capital: "
            "'issuer_annual_fcf.closing_operating_working_capital' of FY2025 has no value "
            "(The year could not be read)") in reason


def test_year_one_without_the_closing_working_capital_row_is_withheld():
    reason = withheld_reason(run(P1, last_actual=[row for row in parents() if row.metric_id.endswith(STATUS)]))
    assert ("Forecast year one starts from the last actual year's closing net operating working capital: "
            "table 'last_actual_year' holds no 'issuer_annual_fcf.closing_operating_working_capital'") in reason


def test_a_validated_year_before_the_last_actual_year_does_not_start_the_forecast():
    # The rows are those of FY2024, validated, while the projection starts from FY2025.
    reason = withheld_reason(run(P1, last_actual=parents(year=Y2, closing=D(112))))
    assert (f"{NOT_VALIDATED}: 'issuer_annual_fcf.validation_status' in table 'last_actual_year' is of the year "
            "ending 2024-12-31 and the last actual fiscal year ends 2025-12-31") in reason


def test_a_status_that_is_no_verified_annual_fcf_result_does_not_start_the_forecast():
    typed = [changed(row, category="raw", capture="issuer_report") if row.metric_id.endswith(STATUS) else row
             for row in parents()]
    reason = withheld_reason(run(P1, last_actual=typed))
    assert (f"{NOT_VALIDATED}: 'issuer_annual_fcf.validation_status' in table 'last_actual_year' is not a verified "
            "annual FCF result") in reason


def test_two_status_rows_do_not_start_the_forecast():
    (status,) = [row for row in parents() if row.metric_id.endswith(STATUS)]
    second = changed(status, record_id=status.record_id + ".second", value=D(0),
                     published_at=datetime(2026, 3, 1, tzinfo=UTC))
    reason = withheld_reason(run(P1, last_actual=[*parents(), second]))
    assert f"{NOT_VALIDATED}: table 'last_actual_year' holds 2 rows of 'issuer_annual_fcf.validation_status'" in reason


def test_every_reason_of_the_start_is_returned_together():
    reason = withheld_reason(run(P1, last_actual=parents(status=D(0), closing=D(110))))
    assert NOT_VALIDATED in reason and "closed with 110" in reason


def test_the_year_that_opens_on_the_effective_date_is_year_one_whichever_year_it_is():
    # Year two, bound to a set that names its own opening date as the last actual year end, is a
    # year one without a last actual year.
    reason = withheld_reason(run(P2, effective_date=P2.opening_date))
    assert f"{NOT_VALIDATED}: table 'last_actual_year' holds no 'issuer_annual_fcf.validation_status'" in reason


@pytest.mark.parametrize("year", data.PROJECTED_YEARS[1:], ids=lambda year: year.label)
def test_years_two_to_five_need_no_last_actual_year_and_are_not_compared_with_the_year_before(year):
    # Continuity after year one is the supplier's: an opening balance that differs from the closing
    # balance of the year before changes the year's working-capital change and nothing else.
    lines = with_value(lines_of(year), "owc_inventories", year.balances["owc_inventories"][0] + 4, opening=True)
    result = run(year, lines=lines)
    assert values(result)["fcf"] == data.EXPECTED_OUTPUTS[year.label]["fcf"] + 4
    assert fcf_is_verified(result)


def test_a_sixth_projected_year_is_calculated_like_any_year_after_year_one():
    # The method calculates one year and counts no years: which five years a valuation reads, in
    # which order and without a gap, is checked where the five are read together, in the valuation.
    sixth = replace(P5, label="FY2031", period_start=date(2031, 1, 1), period_end=date(2031, 12, 31))
    result = run_of(tables.projected_year_snapshot(IDENTITY, sixth), tables.projected_year_assumptions(sixth))
    # Year five's lines again, with opening balances that no longer follow from the year before.
    assert values(result)["fcf"] == D(68) and fcf_is_verified(result)


# The account set of the history


def test_year_one_with_an_account_of_the_history_left_out_is_withheld_with_the_accounts_named():
    lines = without(lines_of(P1), "owc_inventories")
    reason = withheld_reason(run(P1, lines=lines, stating=[stated("stated_absent.owc_inventories", True, "boolean")]))
    assert reason == (
        "Forecast year one opens with net operating working capital of 40 (owc_trade_receivables 125, "
        "owc_trade_payables 85) and the last actual year FY2025 closed with 112; the projection does not start from "
        "the account set and the balances of the history")


def test_year_one_with_an_account_the_history_does_not_have_is_withheld_with_the_accounts_named():
    receivables = sorted((row for row in lines_of(P1) if name_of(row) == "owc_trade_receivables"),
                         key=lambda row: row.observation_date)
    prepaid = [changed(row, metric_id=row.metric_id.replace("owc_trade_receivables", "owc_prepaid"),
                       record_id=row.record_id.replace("owc_trade_receivables", "owc_prepaid"), value=D(value))
               for row, value in zip(receivables, (5, 6), strict=True)]
    reason = withheld_reason(run(P1, lines=[*lines_of(P1), *prepaid], dropping=("stated_absent.owc_prepaid",)))
    assert ("opens with net operating working capital of 117 (owc_trade_receivables 125, owc_inventories 72, "
            "owc_prepaid 5, owc_trade_payables 85) and the last actual year FY2025 closed with 112") in reason


@pytest.mark.parametrize(("account", "opening"), [("owc_trade_receivables", 126), ("owc_trade_payables", 80)])
def test_year_one_with_another_opening_balance_than_the_history_closed_with_is_withheld(account, opening):
    reason = withheld_reason(run(P1, lines=with_value(lines_of(P1), account, opening, opening=True)))
    assert "the last actual year FY2025 closed with 112; the projection does not start from" in reason


def test_a_changed_closing_figure_of_the_last_actual_year_withholds_year_one():
    assert "opens with net operating working capital of 112" in withheld_reason(run(P1, last_actual=parents(closing=D(111))))


def test_an_account_set_that_changes_within_an_unchanged_total_is_not_detected():
    # The predecessor carries the total only (input mapping, "What year one requires"): a balance
    # moved from one account to another leaves the total, and FCF, as they were.
    lines = with_value(with_value(lines_of(P1), "owc_trade_receivables", 120, opening=True),
                       "owc_inventories", 77, opening=True)
    result = run(P1, lines=lines)
    assert values(result)["fcf"] == D(55) and fcf_is_verified(result)


def closing_as(value, **context):
    """The predecessor rows with the closing figure restated: another value, scale or currency."""
    return [changed(row, context=context, value=D(str(value))) if row.metric_id.endswith(CLOSING) else row
            for row in parents()]


@pytest.mark.parametrize(("value", "scale"), [("112000", 3), ("112000000", 0), ("0.112", 9), ("112.000", 6)])
def test_the_closing_figure_is_compared_in_single_units_whatever_scale_it_is_stated_at(value, scale):
    # Decision 92: 112 million is 112,000 thousand; the two are one amount and year one starts.
    result = run(P1, last_actual=closing_as(value, scale=scale))
    assert values(result)["fcf"] == D(55) and fcf_is_verified(result)


def test_unequal_figures_at_two_scales_withhold_year_one_with_both_figures_and_scales_named():
    reason = withheld_reason(run(P1, last_actual=closing_as(112, scale=3)))
    assert reason == (
        "Forecast year one opens with net operating working capital of 112 at scale 6 (owc_trade_receivables 125, "
        "owc_inventories 72, owc_trade_payables 85) and the last actual year FY2025 closed with 112 at scale 3; the "
        "projection does not start from the account set and the balances of the history")


def test_a_closing_figure_in_another_currency_withholds_year_one():
    reason = withheld_reason(run(P1, last_actual=closing_as(112, currency="XTT")))
    assert reason == ("Forecast year one starts from the last actual year's closing net operating working capital: "
                      "the figure of FY2025 is stated in XTT and the projected year in XTS; figures in two currencies "
                      "are not compared")


# No forecast skips the start check (decision 91)


@pytest.mark.parametrize(("year", "effective"), [(P1, P1.period_end), (P1, date(2026, 1, 1)), (P3, P5.period_end)],
                         ids=["year-one-at-its-own-end", "one-day-late", "year-three"])
def test_a_projected_year_that_opens_before_the_effective_date_is_withheld(year, effective):
    reason = withheld_reason(run(year, effective_date=effective))
    assert reason == (
        f"The projected year opens on {year.opening_date}, before the last actual fiscal year end {effective} that "
        "its assumption set states; a forecast starts from the last actual year or follows it")


@pytest.mark.parametrize("last_actual", [parents(), parents(status=D(0)), parents(withheld=(STATUS,))[:1]],
                         ids=["validated", "not-validated", "one-row"])
@pytest.mark.parametrize("year", [P2, P5], ids=lambda year: year.label)
def test_a_later_projected_year_that_carries_rows_of_a_last_actual_year_is_withheld(year, last_actual):
    reason = withheld_reason(run(year, last_actual=last_actual))
    assert reason == (
        f"The projected year opens on {year.opening_date}, after the last actual fiscal year end 2025-12-31, and "
        f"table 'last_actual_year' holds {len(last_actual)} rows; only forecast year one, which opens on that date, "
        "reads the last actual year")


def test_year_one_moved_off_the_effective_date_does_not_escape_the_start_check():
    # The supplier names a day earlier as the last actual year end: the year is then a later year
    # that still carries its predecessor rows, validated or not.
    for status in (D(0), D(1)):
        reason = withheld_reason(run(P1, last_actual=parents(status=status), effective_date=date(2025, 12, 30)))
        assert "after the last actual fiscal year end 2025-12-30, and table 'last_actual_year' holds 2 rows" in reason


# The assumption identity and its owner


def test_an_assumption_set_under_another_identity_than_the_lines_withholds_the_year():
    reason = withheld_reason(run(P2, version="upside.v1"))
    assert ("Projected house lines name the assumption identity 'base.v1' and the assumption set states 'upside.v1'; "
            "a projection has one identity") in reason


def test_a_line_whose_source_is_not_the_assumption_identity_withholds_the_year():
    lines = [changed(row, source_record_id="another.v9") if name_of(row) == "capex_ppe" else row for row in lines_of(P3)]
    assert withheld_reason(run(P3, lines=lines)) == (
        "Projected house lines state another source than the assumption identity 'base.v1' they name: capex_ppe")


def test_lines_that_name_no_assumption_identity_withhold_the_year():
    lines = [changed(row, metric_id=name_of(row)) for row in lines_of(P2)]
    assert "House lines name no report after '@'" in withheld_reason(run(P2, lines=lines))


def test_a_projection_without_its_owner_withholds_the_year():
    assert withheld_reason(run(P4, dropping=(OWNER,))) == (
        "The projection states no source or analyst owner: assumption 'projection_owner' is not supplied")


@pytest.mark.parametrize("item", [stated(OWNER, "A house default", "text", origin="method_default"),
                                  stated(OWNER, D(1), "decimal")], ids=["no-author", "not-a-text"])
def test_an_owner_that_is_no_authored_text_withholds_the_year(item):
    assert withheld_reason(run(P4, stating=[item])) == (
        "Assumption 'projection_owner' must be a text supplied by the owner of the projection as its author")


def test_a_statement_authored_by_someone_other_than_the_owner_is_accepted():
    # Decision 93: the owner and the author of a statement must each exist and need not be the same person.
    item = stated(STATEMENT, True, "boolean", author="analyst-b")
    assert item["author"] != tables.projected_year_assumptions(P1).assumptions[0].author
    result = run(P1, stating=[item])
    assert values(result)["fcf"] == D(55) and fcf_is_verified(result)
    owner = stated(OWNER, "Another desk's base case", "text", author="analyst-c")
    assert fcf_is_verified(run(P1, stating=[owner]))


def test_a_projection_that_does_not_state_how_it_treats_interest_on_excess_cash_withholds_the_year():
    assert withheld_reason(run(P5, dropping=(STATEMENT,))) == (
        "The input does not state that projected net income excludes interest on excess cash: assumption "
        "'projected_net_income_excludes_interest_on_excess_cash' is not supplied, and the valuation adds excess "
        "cash itself")


@pytest.mark.parametrize("item", [stated(STATEMENT, False, "boolean"), stated(STATEMENT, "yes", "text"),
                                  stated(STATEMENT, True, "boolean", origin="method_default")],
                         ids=["false", "not-a-boolean", "no-author"])
def test_a_statement_on_excess_cash_that_is_not_true_and_authored_withholds_the_year(item):
    assert withheld_reason(run(P5, stating=[item])) == (
        "Assumption 'projected_net_income_excludes_interest_on_excess_cash' must be stated true by its author: "
        "projected net income that includes interest on excess cash would count that cash twice in the valuation")


def test_every_missing_statement_of_a_projection_is_named():
    lines = [changed(row, source_record_id="another.v9") if name_of(row) == "capex_ppe" else row for row in lines_of(P1)]
    reason = withheld_reason(run(P1, lines=lines, last_actual=parents(status=D(0)), dropping=(OWNER, STATEMENT)))
    for part in ("state another source than the assumption identity 'base.v1'", "'projection_owner' is not supplied",
                 "'projected_net_income_excludes_interest_on_excess_cash' is not supplied", NOT_VALIDATED):
        assert part in reason
    # Under another identity the set's statements of absence are another projection's, so the lines
    # they covered are named as well.
    other = withheld_reason(run(P1, dropping=(OWNER,), version="upside.v1"))
    for part in ("the assumption set states 'upside.v1'", "'projection_owner' is not supplied", "has neither a row"):
        assert part in other


# Net borrowing and lease principal of each year


def test_a_projected_year_without_net_borrowing_keeps_its_fcf_and_states_no_net_borrowing():
    result = run(P2, lines=without(lines_of(P2), "net_borrowing"))
    assert values(result)["fcf"] == D(58) and fcf_is_verified(result)
    borrowing = output_of(result, "net_borrowing")
    assert (borrowing.value, borrowing.status, borrowing.reason) == (
        None, "withheld", "House line 'net_borrowing' is not supplied")


def test_net_borrowing_cannot_be_stated_absent():
    result = run(P2, lines=without(lines_of(P2), "net_borrowing"),
                 stating=[stated("stated_absent.net_borrowing", True, "boolean")])
    assert output_of(result, "net_borrowing").value is None


def test_a_projected_year_without_its_lease_principal_is_withheld_with_the_line_named():
    reason = withheld_reason(run(P3, lines=without(lines_of(P3), "lease_principal")))
    assert "House line 'lease_principal' has neither a row nor the statement 'stated_absent.lease_principal'" in reason


def test_a_projected_year_that_states_it_has_no_lease_counts_zero_lease_principal():
    result = run(P3, lines=without(lines_of(P3), "lease_principal"),
                 stating=[stated("stated_absent.lease_principal", True, "boolean")])
    assert (values(result)["lease_principal"], values(result)["fcf"]) == (D(0), D(64))


# A year is projected as a whole


def test_one_projected_line_under_another_label_withholds_the_year():
    lines = [changed(row, capture="provider_api", category="provider") if name_of(row) == "net_income" else row
             for row in lines_of(P1)]
    assert "The year mixes projected and reported lines (reported: net_income)" in withheld_reason(run(P1, lines=lines))


def test_projected_lines_all_under_another_label_are_no_projection_and_no_report():
    lines = [changed(row, capture="provider_api", category="provider") for row in lines_of(P1)]
    assert "House lines name a report whose identity is not of the form" in withheld_reason(run(P1, lines=lines))


def test_an_actual_row_inside_a_projected_year_withholds_the_year():
    (reported,) = [row for row in tables.house_line_rows(IDENTITY, Y3) if name_of(row) == "asset_sale_proceeds"]
    moved = changed(reported, observation_date=P1.period_end, record_id=reported.record_id + ".moved", context={
        "period_start": P1.period_start, "period_end": P1.period_end, "fiscal_period": P1.label})
    reason = withheld_reason(run(P1, lines=[*lines_of(P1), moved]))
    assert "The year mixes projected and reported lines (reported: asset_sale_proceeds@annual.2025-12-31)" in reason


# Actual years are untouched


def actual_run(year, last_actual=(), *, last_actual_nullable=None):
    document = tables.actual_year_snapshot(IDENTITY, year).model_dump()
    for item in document["tables"]:
        if item["table_id"] == "last_actual_year":
            item["rows"] = [row.model_dump() for row in last_actual]
            if last_actual_nullable is not None:
                item["nullable"] = last_actual_nullable
    return run_of(InputSnapshotV2.model_validate(document), tables.actual_year_assumptions(year))


@pytest.mark.parametrize("year", data.ACTUAL_YEARS, ids=lambda year: year.label)
def test_the_run_of_an_actual_year_is_what_it_was_before_projected_years_had_rules(year):
    # Owner decision 111 declared `last_actual_year` nullable in the builder; keep the 6d3bc17
    # snapshot shape (`nullable=False`) to verify the full-run pin verbatim, and confirm the
    # default decision-111 run still yields identical outputs, trace and checks.
    before = actual_run(year, last_actual_nullable=False)
    document = json.dumps(before.model_dump(mode="json"), sort_keys=True)
    assert hashlib.sha256(document.encode()).hexdigest() == ACTUAL_RUNS_BEFORE[year.label]
    current = actual_run(year)
    assert (current.outputs, current.trace, current.checks) == (before.outputs, before.trace, before.checks)


def test_an_actual_year_needs_no_statement_of_a_projection_and_reads_no_last_actual_year():
    # An actual year states neither an owner of a projection nor a predecessor; rows of a year
    # that is not validated in the predecessor table change nothing.
    plain, beside = actual_run(Y3), actual_run(Y3, parents(status=D(0), closing=D(1)))
    assert plain.outputs == beside.outputs and plain.trace == beside.trace
    assert values(plain)["fcf"] == D(54) and values(plain)["validation_status"] == D(1)


def test_one_projected_row_in_an_actual_year_withholds_it_as_before():
    (income,) = [row for row in lines_of(P1) if name_of(row) == "net_income"]
    moved = changed(income, observation_date=Y3.period_end, record_id=income.record_id + ".moved", context={
        "period_start": Y3.period_start, "period_end": Y3.period_end, "fiscal_period": Y3.label})
    document = tables.actual_year_snapshot(IDENTITY, Y3).model_dump()
    for item in document["tables"]:
        if item["table_id"] == "house_lines":
            item["rows"] = [*item["rows"], moved.model_dump()]
    result = run_of(InputSnapshotV2.model_validate(document), tables.actual_year_assumptions(Y3))
    assert withheld_reason(result) == ("The year mixes projected and reported lines (projected: net_income@base.v1); "
                                       "a year is either projected or actual")


# The same rows give the same result


@pytest.mark.parametrize("seed", range(5))
@pytest.mark.parametrize("last_actual", [None, parents(status=D(0), closing=D(110))], ids=["example", "refused-start"])
def test_the_order_of_the_rows_changes_nothing(seed, last_actual):
    rng = random.Random(seed)
    lines, held = lines_of(P1), list(last_actual or parents())
    first = run_of(snapshot_of(P1, lines, held), assumptions_of(P1))
    rng.shuffle(lines)
    rng.shuffle(held)
    document = tables.projected_year_assumptions(P1).model_dump()
    document["assumptions"] = rng.sample(document["assumptions"], len(document["assumptions"]))
    second = run_of(snapshot_of(P1, lines, held, ordered=False), AssumptionSet.model_validate(document))
    assert first.outputs == second.outputs and first.trace == second.trace


@pytest.mark.parametrize("year", data.PROJECTED_YEARS, ids=lambda year: year.label)
@pytest.mark.parametrize("refused", [False, True], ids=["example", "owner-missing"])
def test_a_projected_rerun_with_only_the_identifiers_replaced_is_identical_apart_from_identifiers(year, refused):
    other = tables.Identity(bundle_id="bundle-synthetic-issuer-b", frozen_at=IDENTITY.frozen_at, cutoff=IDENTITY.cutoff,
                            entity_id="SYNTHETIC-ISSUER-B", listing_id="SYNB.TEST")
    assumptions = assumptions_of(year, dropping=(OWNER,) if refused else ())
    first = run_of(tables.projected_year_snapshot(IDENTITY, year), assumptions)
    second = run_of(tables.projected_year_snapshot(other, year), assumptions)
    assert first.outputs == second.outputs and first.trace == second.trace and first.checks == second.checks
    assert first.inputs.fingerprint() != second.inputs.fingerprint()
    result = "".join(item.model_dump_json() for item in (*second.outputs, *second.trace))
    for identifier in (IDENTITY.entity_id, IDENTITY.listing_id, IDENTITY.bundle_id, other.entity_id, other.listing_id,
                       other.bundle_id):
        assert identifier not in result
    assert (values(second)["fcf"] is None) == refused


def test_every_output_of_a_withheld_projected_year_is_listed_with_the_reason():
    result = run(P1, last_actual=parents(status=D(0)))
    assert tuple(output.output_id for output in result.outputs) == OUTPUT_IDS
    assert withheld_reason(result) == (
        f"{NOT_VALIDATED}: the status of the last actual year FY2025 is 0, calculated, not validated")
