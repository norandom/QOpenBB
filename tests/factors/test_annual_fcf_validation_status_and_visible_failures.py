"""Each actual year carries its validation status, and a year that does not tie keeps every figure visible.

`issuer_annual_fcf@1` runs the report checks inside the method. A fiscal year is "validated"
(status 1) only when the anchors of its own annual report are supplied and every line check
and the operating cash flow comparison passes or is within rounding. Otherwise it is
"calculated, not validated" (status 0). The status, the largest line residual with the worst
line code, and the residual of the comparison with its code are outputs, so they reach every
result built on the year as predecessor rows.

The report checks never withhold FCF or any calculated figure: a failed or unanchored year
shows its FCF and its residuals, and the reasons are the text of one check outcome of warning
severity. Only a fault of the reading withholds the year (decision 62). A projected year has
no report and therefore no status, residual or code.

"Validated" (the year ties to its report anchors) is never "verified" (an independent
recalculation agrees). The reference recalculates the checks as well, so with it bound a
status of 0 is verified as much as a status of 1.

Tables come from the shared builder under `.kiro/specs/equity-analysis-storybook/input-mapping.md`.
"""

import ast
from datetime import UTC, date, datetime
from decimal import Decimal as D
from pathlib import Path

import pytest
import qopenbb_data.modeling.models.issuer.annual_fcf_status as status_module
from fixtures import issuer_example_data as data
from fixtures import issuer_example_tables as tables
from qopenbb_data.modeling.contracts.equity_evidence import EvidenceBundle, ListingProfile
from qopenbb_data.modeling.contracts.inputs import FinancialContext
from qopenbb_data.modeling.contracts.results import VerificationEvidence
from qopenbb_data.modeling.contracts.v2 import ModelRunV2, OutputResultV2, ResolvedSource
from qopenbb_data.modeling.models.issuer.annual_fcf import OUTPUT_IDS, AnnualFcf
from qopenbb_data.modeling.models.issuer.annual_fcf_status import (
    CHECKED,
    RULE_INPUTS,
    RULE_OUTPUTS,
    STATUS_RULE,
    status_outcome,
)
from qopenbb_data.modeling.models.protocol_v2 import CandidateResultV2
from qopenbb_data.modeling.models.registry import ModelRegistry
from qopenbb_data.modeling.service.evidence_resolver import SliceTable
from qopenbb_data.modeling.service.issuer_bootstrap import installed_issuer_methods
from qopenbb_data.modeling.service.ports import Principal
from qopenbb_data.modeling.service.predecessor_rows import PredecessorResolver
from qopenbb_data.modeling.service.run_store import FileRunStore
from qopenbb_data.modeling.validation.lifecycle import evaluate_run
from qopenbb_data.modeling.validation.rules import Rule
from qopenbb_data.modeling.verification.issuer.annual_fcf_reference import annual_fcf_reference
from test_operating_cash_flow_comparison_with_named_items import stating
from test_report_line_checks_and_rounding_band import (
    anchors_of,
    assumptions_of,
    changed,
    foreign,
    lines_of,
    name_of,
    snapshot_of,
)

IDENTITY = tables.EXAMPLE_IDENTITY
Y1, Y2, Y3 = data.ACTUAL_YEARS
P1 = data.PROJECTED_YEARS[0]
LINE_RESIDUAL, LINE_CODE = "line_check_residual", "line_check_code"
OCF_RESIDUAL, OCF_CODE, STATUS = "operating_cash_flow_residual", "operating_cash_flow_code", "validation_status"
CODES = (LINE_CODE, OCF_CODE, STATUS)
CALCULATED = tuple(name for name in OUTPUT_IDS if name not in CHECKED)
VALIDATED, NOT_VALIDATED = D(1), D(0)
# The rule is declared by the method and bound where the method is run; registration is task 11.
RULE = Rule(STATUS_RULE.rule_id, RULE_INPUTS, RULE_OUTPUTS, status_outcome)
ACQUIRED = "owc_movement_acquired"
REQUIRED_ONLY_AS_ANCHORS = ("rounding_unit", "reported_operating_cash_flow", "finance_cost_added_back",
                            "current_tax_expense", "income_taxes_paid")
OWNER = Principal(subject="owner-1")


def run_of(snapshot, assumptions, *, reference=None, rules=(RULE,)):
    """Evaluate the method with the installed lifecycle and the rule that states why a year is not validated."""
    model = AnnualFcf()
    return evaluate_run(
        model.describe(), snapshot, assumptions, run_id="0" * 32, owner_id=OWNER.subject,
        created_at=datetime(2026, 4, 1, 9, 0, tzinfo=UTC), rules=rules,
        calculate=lambda inputs, assumption_set, eligible: model.calculate(inputs, assumption_set),
        reference=reference, candidate_class=CandidateResultV2, output_class=OutputResultV2, run_class=ModelRunV2,
    )


def year_run(year, *, lines=None, anchors=None, assumptions=None, reverse=False, **options):
    snapshot = snapshot_of(year, lines=lines, anchors=anchors, reverse=reverse)
    return run_of(snapshot, assumptions or assumptions_of(year), **options)


def values(run):
    return {output.output_id: output.value for output in run.outputs}


def output_of(run, output_id):
    return next(output for output in run.outputs if output.output_id == output_id)


def trace_of(run, output_id):
    (entry,) = [entry for entry in run.trace if entry.output_id == output_id]
    return entry


def outcome_of(run):
    (outcome,) = run.checks
    return outcome


def checked(run):
    figures = values(run)
    return tuple(figures[name] for name in CHECKED)


def calculated(run):
    figures = values(run)
    return {name: figures[name] for name in CALCULATED}


def without_the_acquisition_note(year=Y2):
    """Year two as a supplier gives it who overlooked the note on the acquired working capital of 12."""
    lines = [row for row in lines_of(year) if name_of(row) != ACQUIRED]
    return year_run(year, lines=lines, anchors=anchors_of(year, without=(ACQUIRED,)), assumptions=stating(year, ACQUIRED))


def relabelled(row, capture="provider_api", category="provider"):
    return changed(row, capture=capture, category=category)


def of_report(row, report_id, frequency):
    """The anchor row as a figure of another report: its identity and its report type."""
    old = row.metric_id.partition("@")[2]
    return changed(row, context={"frequency": frequency}, metric_id=row.metric_id.replace(old, report_id),
                   record_id=row.record_id.replace(old, report_id))


# A validated year


@pytest.mark.parametrize(("year", "fcf"), [(Y1, 40), (Y2, 59), (Y3, 54)], ids=lambda item: getattr(item, "label", None))
def test_each_example_year_is_validated_with_both_codes_zero_and_its_residuals_shown(year, fcf):
    run = year_run(year)
    assert checked(run) == (D(0), D(0), D(0), D(0), VALIDATED)
    assert values(run)["fcf"] == fcf
    assert {name: value for name, value in values(run).items() if value is not None} == (
        data.EXPECTED_OUTPUTS[year.label] | dict(zip(CHECKED, checked(run), strict=True)))
    outcome = outcome_of(run)
    assert (outcome.rule_id, outcome.severity, outcome.status) == (STATUS_RULE.rule_id, "warning", "pass")
    assert outcome.output_ids == (STATUS,) and set(outcome.input_ids) == {"anchors", "house_lines"}
    assert f"annual.{year.period_end}" in outcome.observed
    assert output_of(run, STATUS).check_ids == (STATUS_RULE.rule_id,)


@pytest.mark.parametrize("year", data.ACTUAL_YEARS, ids=lambda year: year.label)
def test_the_status_the_codes_and_the_residuals_state_the_unit_and_context_of_the_mapping(year):
    run = year_run(year)
    for name in CHECKED:
        output = output_of(run, name)
        assert output.context == tables.output_context(year, name), name
        assert output.value_type == "decimal" and output.context.quantity == "flow"
        assert (output.context.fiscal_period, output.context.period_start, output.context.period_end) == (
            year.label, year.period_start, year.period_end)
    for name in CODES:
        context = output_of(run, name).context
        assert (output_of(run, name).unit, context.unit, context.currency, context.scale) == ("code", "code", None, 0)
    for name in (LINE_RESIDUAL, OCF_RESIDUAL):
        context = output_of(run, name).context
        assert (output_of(run, name).unit, context.currency, context.scale) == ("currency", data.CURRENCY, data.SCALE)


def test_the_descriptor_declares_the_five_check_outputs_and_one_warning_rule_and_is_registered():
    descriptor = AnnualFcf().describe()
    units = {output.output_id: (output.unit, output.value_type, output.required_input_ids) for output in descriptor.outputs}
    assert tuple(output.output_id for output in descriptor.outputs) == OUTPUT_IDS
    assert {units[name] for name in CODES} == {("code", "decimal", ("house_lines", "anchors"))}
    assert {units[name] for name in (LINE_RESIDUAL, OCF_RESIDUAL)} == {("currency", "decimal", ("house_lines", "anchors"))}
    assert descriptor.rules == (STATUS_RULE,)
    assert (STATUS_RULE.stage, STATUS_RULE.severity, STATUS_RULE.exception_policy_version) == ("postcondition", "warning", None)
    # No output requires the rule: a year that does not tie keeps every figure.
    assert all(output.required_check_ids == () for output in descriptor.outputs)
    registry, bindings = installed_issuer_methods()
    annual_key = ("issuer_annual_fcf", "1")
    assert annual_key in bindings
    assert annual_key in {(item.model_id, item.method_version) for item in registry.descriptors()}
    assert bindings[annual_key].rules[0].rule_id == STATUS_RULE.rule_id
    for key in (("issuer_annual_fcf", "1"), ("issuer_fcf_valuation", "1"), ("issuer_equity_fcf_yield", "1")):
        declared = {rule.rule_id for rule in registry.resolve(*key).describe().rules}
        bound = {rule.rule_id for rule in bindings[key].rules}
        assert bound == declared


# A year within rounding


def test_a_year_within_rounding_is_validated_and_shows_code_one_with_its_residual():
    # Sixteen rounded figures: up to 8 is within rounding, and 2 is more than the one unit that passes.
    run = year_run(Y1, anchors=anchors_of(Y1, reported_operating_cash_flow=82))
    assert checked(run) == (D(0), D(0), D(2), D(1), VALIDATED)
    assert outcome_of(run).status == "pass"
    # A pass is code 0, so a reader tells the two apart.
    assert values(year_run(Y1))[OCF_CODE] == D(0) != values(run)[OCF_CODE]
    assert calculated(run) == calculated(year_run(Y1))


def test_a_residual_beyond_the_band_by_the_smallest_amount_is_not_validated():
    run = year_run(Y1, anchors=anchors_of(Y1, reported_operating_cash_flow="88.000001"))
    assert checked(run)[2:] == (D("8.000001"), D(2), NOT_VALIDATED)
    assert checked(year_run(Y1, anchors=anchors_of(Y1, reported_operating_cash_flow=88)))[2:] == (D(8), D(1), VALIDATED)


# A year without anchors


@pytest.mark.parametrize("year", data.ACTUAL_YEARS, ids=lambda year: year.label)
def test_a_year_without_anchors_is_calculated_not_validated_and_keeps_every_calculated_figure(year):
    run = run_of(tables.actual_year_snapshot(IDENTITY, year, anchored=False), assumptions_of(year))
    assert values(run)[STATUS] == NOT_VALIDATED
    assert calculated(run) == calculated(year_run(year))
    assert values(run)["fcf"] is not None and values(run)["derived_operating_cash_flow"] is not None
    # Nothing was compared, so no residual and no code is invented.
    for name in (LINE_RESIDUAL, LINE_CODE, OCF_RESIDUAL, OCF_CODE):
        output = output_of(run, name)
        assert (output.status, output.value, output.trace_ids) == ("withheld", None, ()), name
    assert "could be compared with an anchor" in output_of(run, LINE_RESIDUAL).reason
    assert "were not judged" in output_of(run, LINE_CODE).reason and "net_income" in output_of(run, LINE_CODE).reason
    assert "'reported_operating_cash_flow' has no anchor" in output_of(run, OCF_CODE).reason
    assert output_of(run, OCF_RESIDUAL).reason == output_of(run, OCF_CODE).reason
    outcome = outcome_of(run)
    assert (outcome.status, outcome.severity) == ("fail", "warning")
    assert outcome.observed.startswith("The minimum anchor set of the annual report lacks: rounding_unit, net_income")
    assert all(name in outcome.observed for name in REQUIRED_ONLY_AS_ANCHORS)
    assert "calculated, not validated" in outcome.explanation


# A failed check and its visible residual


def test_year_two_without_its_acquisition_note_fails_the_comparison_by_twelve_and_keeps_fcf_of_47():
    run = without_the_acquisition_note()
    figures = values(run)
    assert (figures["owc_change"], figures["derived_operating_cash_flow"], figures["fcf"]) == (D(10), D(87), D(47))
    # Every supplied line still agrees with its anchor: only the cross-statement check sees the gap.
    assert checked(run) == (D(0), D(0), D(12), D(2), NOT_VALIDATED)
    assert {output.status for output in run.outputs if output.output_id in ("fcf", *CHECKED)} == {"unverified"}
    outcome = outcome_of(run)
    assert outcome.status == "fail"
    assert outcome.observed == ("The operating cash flow comparison leaves a residual of 12, which is beyond the "
                                "rounding band (code 2)")
    # With the note the same year ties and no line absorbs anything.
    assert checked(year_run(Y2)) == (D(0), D(0), D(0), D(0), VALIDATED)


def test_a_line_that_differs_from_its_anchor_fails_the_line_check_and_the_year_keeps_its_fcf():
    run = year_run(Y1, lines=lines_of(Y1, net_income=52))
    # The anchor prints 50: the residual is the anchor less the line, and the output its size. The
    # comparison misses by the same 2, which is within the band of its sixteen rounded figures.
    assert checked(run) == (D(2), D(2), D(-2), D(1), NOT_VALIDATED)
    assert (values(run)["net_income"], values(run)["fcf"]) == (D(52), D(42))
    assert outcome_of(run).observed == "Line 'net_income' differs from its anchor by -2 and fails its check (code 2)"
    residuals = {term.name: term.value for term in trace_of(run, LINE_RESIDUAL).intermediate_values}
    assert residuals["net_income"] == D(-2) and residuals["da_ppe"] == D(0)
    assert residuals["owc_inventories at 2022-12-31"] == residuals["owc_inventories at 2023-12-31"] == D(0)


def test_one_missing_anchor_leaves_the_worst_code_null_and_the_largest_residual_of_the_compared_lines():
    run = year_run(Y1, lines=lines_of(Y1, da_ppe=25), anchors=anchors_of(Y1, without=("capex_ppe",)))
    line_residual, line_code, _, _, status = checked(run)
    assert (line_residual, line_code, status) == (D(1), None, NOT_VALIDATED)
    reason = output_of(run, LINE_CODE).reason
    assert reason == ("The line checks have no worst code, which reads as a failed check: 1 of 16 supplied figures "
                      "were not judged: capex_ppe")
    assert outcome_of(run).observed == "The minimum anchor set of the annual report lacks: capex_ppe"
    assert "capex_ppe" not in {term.name for term in trace_of(run, LINE_RESIDUAL).intermediate_values}


def test_without_a_rounding_unit_the_residuals_are_shown_and_no_code_is_given():
    run = year_run(Y1, lines=lines_of(Y1, net_income=52), anchors=anchors_of(Y1, without=("rounding_unit",)))
    assert checked(run) == (D(2), None, D(-2), None, NOT_VALIDATED)
    assert "the anchors state no usable rounding unit" in output_of(run, OCF_CODE).reason
    observed = outcome_of(run).observed
    assert observed.count("no usable rounding unit") == 1 and "rounding_unit" in observed


def test_a_residual_the_result_cannot_state_is_withheld_alone_and_never_rounded():
    lines = [changed(row, value=D("1E-38")) if name_of(row) == "net_income" else row for row in lines_of(Y1)]
    run = year_run(Y1, lines=lines, anchors=anchors_of(Y1, net_income="1E+37"))
    output = output_of(run, LINE_RESIDUAL)
    assert (output.status, output.value) == ("withheld", None)
    assert "cannot be stated exactly as a financial decimal" in output.reason
    assert (values(run)[LINE_CODE], values(run)[STATUS]) == (D(2), NOT_VALIDATED)
    assert values(run)["net_income"] == D("1E-38")


# The reasons


def test_every_reason_a_year_is_not_validated_is_named_in_one_outcome():
    anchors = [foreign(row) if name_of(row) == "da_ppe" else row
               for row in anchors_of(Y3, without=("income_taxes_paid",), capex_ppe=-30)]
    run = year_run(Y3, lines=lines_of(Y3, asset_sale_proceeds=-2), anchors=anchors)
    assert values(run)[STATUS] == NOT_VALIDATED and values(run)["fcf"] == D(54)
    observed = outcome_of(run).observed
    for text in (
        "Anchors of an issuer other than the snapshot's own are not read: anchor.da_ppe@annual.2025-12-31.2025-12-31",
        "The minimum anchor set of the annual report lacks: da_ppe, income_taxes_paid",
        "Line 'capex_ppe' differs from its anchor by 5 and fails its check (code 2)",
        "House line 'asset_sale_proceeds' is -2 and this flow is never negative",
        "The operating cash flow comparison is not judged: Anchor figure 'income_taxes_paid' has no anchor",
    ):
        assert text in observed, text


def test_a_long_list_of_reasons_stays_within_the_length_of_a_description_and_counts_what_it_leaves_out():
    long_name = "noncash_" + "x" * 60
    extra = [changed(lines_of(Y1)[0], metric_id=f"{long_name}{index}@annual.2023-12-31",
                     record_id=f"line.{long_name}{index}@annual.2023-12-31.2023-12-31",
                     context={"basis": "expense"}, value=D(1)) for index in range(60)]
    assumptions = stating(Y1, without=("noncash_other_named_items",))
    run = year_run(Y1, lines=[*lines_of(Y1), *extra], anchors=[], assumptions=assumptions)
    outcome = outcome_of(run)
    assert outcome.status == "fail" and len(outcome.observed) <= 4096 and " more" in outcome.observed
    assert values(run)[STATUS] == NOT_VALIDATED and values(run)["fcf"] == D(100)


# A year the reading withholds, and a projected year


def test_a_fault_of_the_reading_withholds_the_status_with_the_year_and_raises_nothing():
    run = year_run(Y3, lines=lines_of(Y3, capex_ppe=35))
    assert {output.status for output in run.outputs} == {"withheld"}
    (reason,) = {output.reason for output in run.outputs}
    assert "'capex_ppe'" in reason and "never positive" in reason
    # A null status reads as not validated, and the outcome says why the year does not tie.
    assert values(run)[STATUS] is None and run.trace == ()
    outcome = outcome_of(run)
    assert outcome.status == "fail" and "'capex_ppe'" in outcome.observed


@pytest.mark.parametrize("year", data.PROJECTED_YEARS, ids=lambda year: year.label)
def test_a_projected_year_has_no_status_residual_or_code_and_keeps_its_fcf(year):
    run = run_of(tables.projected_year_snapshot(IDENTITY, year), tables.projected_year_assumptions(year))
    assert values(run)["fcf"] == data.EXPECTED_OUTPUTS[year.label]["fcf"]
    for name in CHECKED:
        output = output_of(run, name)
        assert (output.status, output.value, output.context, output.trace_ids) == ("withheld", None, None, ()), name
        assert output.reason == ("A projected year has no report to tie to, so it has no line check, no operating "
                                 "cash flow comparison and no validation status")
    outcome = outcome_of(run)
    assert outcome.status == "not_applicable" and "projected year" in outcome.explanation


# No year is validated without its annual anchors


def _no_annual_anchor_sets(year):
    """Anchor tables in which no figure is the issuer's own, labelled, annual-report figure of the year."""
    rows = anchors_of(year)
    half_year, later = f"half_year.{year.period_end}", f"annual.{year.period_end.year + 1}-12-31"
    return {
        "removed": [],
        "another issuer's": [foreign(row) for row in rows],
        "labelled as provider rows": [relabelled(row) for row in rows],
        "labelled as a reviewed filing": [relabelled(row, "reviewed_filing", "raw") for row in rows],
        "labelled as projections": [relabelled(row, "analyst_projection", "estimate") for row in rows],
        "another annual report's": [of_report(row, later, "annual") for row in rows],
        "interim only": [of_report(row, half_year, "half_year") for row in rows],
        "interim only, still called annual": [of_report(row, half_year, "annual") for row in rows],
        "quarterly only": [of_report(row, f"quarterly.{year.period_end}", "quarterly") for row in rows],
    }


def _statements(year):
    """Assumption sets that state anchor-only figures absent, alone and together."""
    absences = [(), *((name,) for name in REQUIRED_ONLY_AS_ANCHORS), REQUIRED_ONLY_AS_ANCHORS,
                (*REQUIRED_ONLY_AS_ANCHORS, "dividends_received_investing")]
    return [stating(year, *names) for names in absences]


@pytest.mark.parametrize("year", data.ACTUAL_YEARS, ids=lambda year: year.label)
def test_no_combination_of_anchor_tables_and_stated_absences_shows_validated_without_annual_anchors(year):
    expected = calculated(year_run(year))
    searched = 0
    for label, anchors in _no_annual_anchor_sets(year).items():
        for assumptions in _statements(year):
            run = year_run(year, anchors=anchors, assumptions=assumptions)
            assert values(run)[STATUS] == NOT_VALIDATED, label
            assert outcome_of(run).status == "fail", label
            # The year is unanchored, not unreadable: every calculated figure stays.
            assert calculated(run) == expected, label
            searched += 1
    assert searched == 9 * 8


@pytest.mark.parametrize("year", data.ACTUAL_YEARS, ids=lambda year: year.label)
def test_no_single_anchor_can_be_removed_foreign_mislabelled_or_another_report_s_and_leave_the_year_validated(year):
    rows = anchors_of(year)
    half_year = f"half_year.{year.period_end}"
    changes = {"removed": lambda row: None, "foreign": foreign, "mislabelled": relabelled,
               "interim": lambda row: of_report(row, half_year, "half_year")}
    for index, row in enumerate(rows):
        for label, change in changes.items():
            # Shares outstanding are no part of a year's status, so the year ties without them.
            optional = name_of(row).startswith("shares_outstanding.") and label in ("removed", "interim")
            replaced = [item for item in (*rows[:index], change(row), *rows[index + 1:]) if item is not None]
            status = values(year_run(year, anchors=replaced))[STATUS]
            assert status == (VALIDATED if optional else NOT_VALIDATED), (row.record_id, label)


def test_a_year_read_from_another_report_than_its_own_annual_report_is_never_validated():
    # A later annual report shows year two in its comparative columns. How such a year is anchored
    # is open (decision 48), so anchors under the later report's identity do not validate it.
    later = tables.Report(kind="annual", period_end=Y3.period_end, title="Synthetic later report")
    interim = tables.Report(kind="half_year", period_end=Y2.period_end, title="Synthetic interim report")
    for report in (later, interim):
        lines = list(tables.house_line_rows(IDENTITY, Y2, report=report))
        anchors = [changed(row, context={"frequency": report.kind}) for row in tables.anchor_rows(IDENTITY, Y2, report=report)]
        document = assumptions_of(Y2).model_dump() | {"version": report.report_id}
        run = year_run(Y2, lines=lines, anchors=anchors, assumptions=type(assumptions_of(Y2)).model_validate(document))
        assert values(run)["fcf"] == D(59), report.report_id
        assert checked(run) == (D(0), D(0), D(0), D(0), NOT_VALIDATED), report.report_id
        assert outcome_of(run).observed == (
            f"The year is read from report '{report.report_id}' and not from its own annual report "
            "'annual.2024-12-31'; a fiscal year is validated against the anchors of its own annual report only")


def test_only_the_values_one_and_zero_are_ever_stated_as_a_status():
    runs = [year_run(Y1), without_the_acquisition_note(), year_run(Y3, lines=lines_of(Y3, capex_ppe=35)),
            run_of(tables.actual_year_snapshot(IDENTITY, Y1, anchored=False), assumptions_of(Y1)),
            run_of(tables.projected_year_snapshot(IDENTITY, P1), tables.projected_year_assumptions(P1))]
    assert [values(run)[STATUS] for run in runs] == [VALIDATED, NOT_VALIDATED, None, NOT_VALIDATED, None]


# Dates: fiscal period, period end, report type, and the publication date only when supplied


def _cited_rows(run, output_id):
    rows = {row.record_id: row for table in run.inputs.tables for row in table.rows}
    return [rows[record_id] for record_id in trace_of(run, output_id).source_record_ids]


@pytest.mark.parametrize("published", [None, date(2026, 2, 20)], ids=["no-date-supplied", "date-supplied"])
def test_every_figure_carries_its_fiscal_year_and_report_and_the_publication_date_only_when_supplied(published):
    report = tables.Report(kind="annual", period_end=Y3.period_end, title=data.report_title(Y3), published=published)
    run = run_of(tables.actual_year_snapshot(IDENTITY, Y3, report=report), assumptions_of(Y3))
    stamp = None if published is None else datetime(2026, 2, 20, tzinfo=UTC)
    shown = [output for output in run.outputs if output.value is not None]
    assert {output.output_id for output in shown} >= {"fcf", *CHECKED}
    for output in shown:
        assert (output.context.fiscal_period, output.context.period_end) == ("FY2025", Y3.period_end)
        cited = _cited_rows(run, output.output_id)
        # A zero by stated absence cites its statement, which is bound to the report by the set's version.
        assert cited or trace_of(run, output.output_id).assumption_ids, output.output_id
        assert {row.metric_id.partition("@")[2] for row in cited} <= {"annual.2025-12-31"}, output.output_id
        assert {row.context.frequency for row in cited} <= {"annual"}, output.output_id
        assert {row.published_at for row in cited} <= {stamp}, output.output_id
    assert run.assumptions.version == "annual.2025-12-31"
    # A status rests on anchors typed from the report, so it always cites rows of both tables.
    assert {row.record_id.partition(".")[0] for row in _cited_rows(run, STATUS)} == {"line", "anchor"}


def test_a_publication_date_changes_no_value_status_or_context():
    report = tables.Report(kind="annual", period_end=Y3.period_end, title=data.report_title(Y3), published=date(2026, 2, 20))
    dated = run_of(tables.actual_year_snapshot(IDENTITY, Y3, report=report), assumptions_of(Y3))
    undated = year_run(Y3)
    assert dated.outputs == undated.outputs and dated.trace == undated.trace and dated.checks == undated.checks


# The trace of the checks


def test_the_line_checks_trace_holds_one_residual_per_checked_figure_and_cites_each_line_with_its_anchor():
    run = year_run(Y2)
    entry = trace_of(run, LINE_RESIDUAL)
    lines, anchors = lines_of(Y2), anchors_of(Y2)
    labels = {name_of(row) if data.kind_of(name_of(row)) != "balance" else f"{name_of(row)} at {row.observation_date}"
              for row in lines}
    assert {term.name for term in entry.intermediate_values} == labels
    assert {(term.unit, term.currency, term.scale) for term in entry.intermediate_values} == {("currency", "XTS", 6)}
    checked_anchors = {row.record_id for row in anchors if name_of(row) in {name_of(line) for line in lines}}
    assert set(entry.source_record_ids) == {row.record_id for row in lines} | checked_anchors
    assert set(entry.input_ids) == {"house_lines", "anchors"}
    codes = trace_of(run, LINE_CODE)
    assert {term.name: term.value for term in codes.intermediate_values} == dict.fromkeys(labels, D(0))
    assert {(term.name, term.value, term.scale) for term in codes.substitutions} == {("rounding_unit", D(1000000), 0)}
    assert "anchor.rounding_unit@annual.2024-12-31.2024-12-31" in codes.source_record_ids


def test_the_comparison_s_trace_holds_the_terms_the_rounded_figures_and_the_gap_before_the_named_items():
    run = without_the_acquisition_note()
    entry = trace_of(run, OCF_RESIDUAL)
    assert {term.name: term.value for term in entry.substitutions} == {
        "reported_operating_cash_flow": D(102), "derived_operating_cash_flow": D(87), "finance_cost_added_back": D(3),
        "current_tax_expense": D(20), "income_taxes_paid": D(-20), "dividends_received_investing": D(0)}
    detail = {term.name: (term.value, term.unit) for term in entry.intermediate_values}
    assert detail == {"reported_less_derived_before_named_items": (D(15), "currency"), "rounded_figures": (D(17), "count")}
    named = {f"anchor.{name}@annual.2024-12-31.2024-12-31"
             for name in ("reported_operating_cash_flow", "finance_cost_added_back", "current_tax_expense", "income_taxes_paid")}
    derived = set(trace_of(run, "derived_operating_cash_flow").source_record_ids)
    assert set(entry.source_record_ids) == named | derived
    code = trace_of(run, OCF_CODE)
    assert {term.name: term.value for term in code.substitutions} == {
        "operating_cash_flow_residual": D(12), "rounding_unit": D(1000000), "rounded_figures": D(17)}


def test_the_status_s_trace_states_both_codes_and_cites_every_row_the_checks_read():
    run = year_run(Y3)
    entry = trace_of(run, STATUS)
    assert {term.name: term.value for term in entry.intermediate_values} == {
        LINE_CODE: D(0), OCF_CODE: D(0), "missing_anchors": D(0), "faults": D(0)}
    cited = set(entry.source_record_ids)
    assert cited >= set(trace_of(run, LINE_RESIDUAL).source_record_ids) | set(trace_of(run, OCF_CODE).source_record_ids)
    # Share counts are not part of a year's status and are not cited.
    assert not any("shares_outstanding" in record_id for record_id in cited)


# The lifecycle with the independent reference of the calculation


@pytest.mark.parametrize("year", data.ACTUAL_YEARS, ids=lambda year: year.label)
def test_with_the_reference_bound_every_calculated_figure_and_every_check_output_is_verified(year):
    run = year_run(year, reference=annual_fcf_reference())
    statuses = {output.output_id: output.status for output in run.outputs}
    stated = [name for name in CALCULATED if values(run)[name] is not None]
    assert {statuses[name] for name in stated} == {"verified"} and "fcf" in stated
    # "Validated" is not "verified": the year ties to its anchors, and the recalculation agrees that it does.
    assert values(run)[STATUS] == VALIDATED
    assert {statuses[name] for name in CHECKED} == {"verified"}
    evidence = {item.output_id: item for item in run.verification}
    assert {evidence[name].status for name in CHECKED} == {"match"}


def test_a_year_that_is_not_validated_still_has_its_fcf_verified():
    lines = [row for row in lines_of(Y2) if name_of(row) != ACQUIRED]
    run = year_run(Y2, lines=lines, anchors=anchors_of(Y2, without=(ACQUIRED,)), assumptions=stating(Y2, ACQUIRED),
                   reference=annual_fcf_reference())
    fcf = output_of(run, "fcf")
    assert (fcf.status, fcf.value, values(run)[STATUS]) == ("verified", D(47), NOT_VALIDATED)


def test_without_the_rule_bound_the_figures_are_the_same_and_the_outcome_is_unknown():
    bound, unbound = year_run(Y2), year_run(Y2, rules=())
    assert values(bound) == values(unbound) and bound.trace == unbound.trace
    assert outcome_of(unbound).status == "unknown" and output_of(unbound, STATUS).check_ids == ()


# The status as a predecessor row


def _bundle():
    ready = [{"statement": name, "status": "ready", "reason": None}
             for name in ("balance_sheet", "income_statement", "cash_flow")]
    profile = ListingProfile(
        listing_id=IDENTITY.listing_id, entity_id=IDENTITY.entity_id, symbol="SYNA", exchange="XTST",
        share_class=data.SHARE_CLASS, session_timezone="UTC", trading_currency=data.CURRENCY,
        reporting_currency=data.CURRENCY, perimeter="issuer_consolidated", accounting_standard="ifrs",
        fiscal_year_end=Y3.period_end, readiness=ready,
    )
    return EvidenceBundle(
        bundle_id=IDENTITY.bundle_id, owner_id=OWNER.subject, acquisition_id="acquisition-synthetic-issuer-a",
        decision_basis="stamped_at_freeze", decision_at=IDENTITY.cutoff.decision_at,
        evaluated_at=IDENTITY.cutoff.evaluated_at, frozen_at=IDENTITY.frozen_at, listings=[profile],
    )


@pytest.mark.parametrize("published", [None, date(2026, 2, 20)], ids=["no-date-supplied", "date-supplied"])
def test_the_status_reaches_the_yield_as_the_predecessor_row_of_the_mapping(tmp_path, published):
    root = tmp_path / "runs"
    (root / "v2").mkdir(mode=0o700, parents=True)
    report = tables.Report(kind="annual", period_end=Y3.period_end, title=data.report_title(Y3), published=published)
    run = run_of(tables.actual_year_snapshot(IDENTITY, Y3, report=report), assumptions_of(Y3), reference=annual_fcf_reference())
    assert {output_of(run, name).status for name in tables.YIELD_OUTPUTS} == {"verified"}
    run_id = FileRunStore(root / "v2", ModelRunV2).save(run, OWNER)
    prints = {name: VerificationEvidence.fingerprint_output(output_of(run, name), run.trace, run.checks)
              for name in tables.YIELD_OUTPUTS}
    references = tuple(
        tables.predecessor_reference(IDENTITY, Y3, table_id="annual_fcf", output_id=name, run_id=run_id, fingerprint=prints[name])
        for name in tables.YIELD_OUTPUTS)
    bundle = _bundle()
    source = ResolvedSource(bundle_id=bundle.bundle_id, slice=tables.yield_slice(IDENTITY), predecessors=references)
    resolver = PredecessorResolver(FileRunStore(root), FileRunStore(root / "v2", ModelRunV2), ModelRegistry((AnnualFcf(),)))
    plan = SliceTable(table_id="annual_fcf", predecessors=True, nullable=True)
    admitted = tuple(item.row for item in resolver(bundle, source, OWNER, (plan,)))
    stamp = None if published is None else datetime(2026, 2, 20, tzinfo=UTC)
    assert admitted == tables.annual_fcf_rows(IDENTITY, Y3, table_id="annual_fcf", output_ids=tables.YIELD_OUTPUTS,
                                              fingerprints=prints, published_at=stamp)
    (status,) = [row for row in admitted if row.metric_id == "issuer_annual_fcf.validation_status"]
    assert (status.value, status.category, status.capture, status.withheld_reason) == (VALIDATED, "house_verified", None, None)
    assert status.context == FinancialContext.model_validate(tables.output_context(Y3, STATUS).model_dump())
    assert (status.context.fiscal_period, status.context.period_end, status.observation_date) == (
        "FY2025", Y3.period_end, Y3.period_end)


# Only identifiers change when the identifiers are replaced, and row order changes nothing


def _other_identity():
    return tables.Identity(bundle_id="bundle-synthetic-issuer-b", frozen_at=IDENTITY.frozen_at, cutoff=IDENTITY.cutoff,
                           entity_id="SYNTHETIC-ISSUER-B", listing_id="SYNB.TEST")


@pytest.mark.parametrize("anchored", [True, False], ids=["validated", "without-anchors"])
@pytest.mark.parametrize("year", data.ACTUAL_YEARS, ids=lambda year: year.label)
def test_a_rerun_with_only_the_identifiers_replaced_gives_the_same_status_checks_and_trace(year, anchored):
    other = _other_identity()
    first, second = (run_of(tables.actual_year_snapshot(identity, year, anchored=anchored), assumptions_of(year),
                            reference=annual_fcf_reference()) for identity in (IDENTITY, other))
    assert {row.entity_id for table in second.inputs.tables for row in table.rows} == {other.entity_id}
    assert first.outputs == second.outputs and first.trace == second.trace and first.checks == second.checks
    assert values(second)[STATUS] == (VALIDATED if anchored else NOT_VALIDATED)
    result = "".join(item.model_dump_json() for item in (*second.outputs, *second.trace, *second.checks))
    for identifier in (IDENTITY.entity_id, IDENTITY.listing_id, IDENTITY.bundle_id, other.entity_id, other.listing_id,
                       other.bundle_id):
        assert identifier not in result


def test_the_status_the_residuals_the_trace_and_the_reasons_do_not_depend_on_the_order_of_the_rows():
    cases = [
        {},
        {"lines": lines_of(Y1, net_income=52, da_ppe=20), "anchors": anchors_of(Y1, without=("capex_ppe", "income_taxes_paid"))},
        {"anchors": [foreign(row) if index % 3 == 0 else relabelled(row) if index % 3 == 1 else row
                     for index, row in enumerate(anchors_of(Y1))]},
    ]
    for case in cases:
        ordered, backward = year_run(Y1, **case), year_run(Y1, reverse=True, **case)
        assert ordered.outputs == backward.outputs and ordered.trace == backward.trace
        assert ordered.checks == backward.checks


# Cases the review added


def test_an_anchor_under_another_label_keeps_the_year_from_validating_whatever_report_it_names():
    rows = anchors_of(Y1)
    interim = relabelled(of_report(rows[0], f"half_year.{Y1.period_end}", "half_year"))
    run = year_run(Y1, anchors=[*rows, interim])
    # Every figure of the year's own report still ties; the table holds a figure that is not the issuer's report's.
    assert checked(run) == (D(0), D(0), D(0), D(0), NOT_VALIDATED)
    assert outcome_of(run).observed == f"Anchors that are not labelled 'issuer_report' are not read: {interim.record_id}"
    assert calculated(run) == calculated(year_run(Y1))


def test_a_year_whose_derived_operating_cash_flow_cannot_be_stated_is_never_validated():
    lines = [changed(row, value=D("1E-38")) if name_of(row) == "net_income" else row for row in lines_of(Y1)]
    run = year_run(Y1, lines=lines, anchors=anchors_of(Y1, net_income="1E-38", reported_operating_cash_flow=30))
    # 27 plus 1E-38 has 40 significant digits: the calculation withholds it, and the checks compare nothing in its place.
    assert values(run)["derived_operating_cash_flow"] is None and values(run)["fcf"] is None
    assert checked(run) == (D(0), D(0), None, None, NOT_VALIDATED)
    assert outcome_of(run).observed == (
        "The operating cash flow comparison is not judged: the year has no derived operating cash flow")


def _named_items(count):
    line, anchor = lines_of(Y1)[0], anchors_of(Y1)[0]

    def named(row, prefix, index):
        return changed(row, metric_id=f"noncash_item{index}@annual.2023-12-31",
                       record_id=f"{prefix}.noncash_item{index}@annual.2023-12-31.2023-12-31",
                       context={"basis": "expense"}, value=D(0))
    return ([named(line, "line", index) for index in range(count)], [named(anchor, "anchor", index) for index in range(count)])


def test_a_tying_year_whose_checks_rest_on_more_rows_than_a_trace_cites_has_no_status_and_keeps_its_fcf():
    assumptions = stating(Y1, without=("noncash_other_named_items",))
    lines, anchors = _named_items(109)
    within = year_run(Y1, lines=[*lines_of(Y1), *lines], anchors=[*anchors_of(Y1), *anchors], assumptions=assumptions)
    assert (values(within)[STATUS], values(within)["fcf"]) == (VALIDATED, D(40))
    lines, anchors = _named_items(110)
    beyond = year_run(Y1, lines=[*lines_of(Y1), *lines], anchors=[*anchors_of(Y1), *anchors], assumptions=assumptions)
    # 126 supplied figures and their anchors are 257 rows with the rounding unit and the named items.
    assert (values(beyond)[STATUS], values(beyond)["fcf"]) == (None, D(40))
    assert "rests on 257 rows" in output_of(beyond, STATUS).reason
    assert (values(beyond)[LINE_RESIDUAL], values(beyond)[LINE_CODE]) == (D(0), D(0))
    assert outcome_of(beyond).status == "pass"


def test_the_code_trace_cites_the_rounding_unit_that_was_read_and_no_unit_row_that_was_not():
    (unit,) = [row for row in anchors_of(Y1) if name_of(row) == "rounding_unit"]
    unread = [foreign(changed(unit, record_id=unit.record_id + ".foreign")),
              relabelled(changed(unit, record_id=unit.record_id + ".provider",
                                 published_at=datetime(2024, 3, 1, tzinfo=UTC)))]
    run = year_run(Y1, anchors=[*anchors_of(Y1), *unread])
    # The unit of the year's own report still judges every line; the other two rows are faults and are not evidence.
    assert checked(run) == (D(0), D(0), D(0), D(0), NOT_VALIDATED)
    for name in (LINE_CODE, OCF_CODE, STATUS):
        cited = {record_id for record_id in trace_of(run, name).source_record_ids if "rounding_unit" in record_id}
        assert cited == {unit.record_id}, name


# Both codes are stated and tied, or the year is not validated (decision 87)


def test_a_rounding_unit_too_large_to_state_withholds_both_codes_and_the_year_is_not_validated():
    # A unit of 9E+33 millions is 9E+39 single units, which a financial decimal cannot state: every
    # residual lies inside such a band, but neither code can be shown with the unit it was judged in.
    run = year_run(Y1, anchors=anchors_of(Y1, rounding_unit="9E+33"))
    assert checked(run) == (D(0), None, D(0), None, NOT_VALIDATED)
    for name in (LINE_CODE, OCF_CODE):
        assert "its term 'rounding_unit' of" in output_of(run, name).reason, name
        assert "cannot be stated exactly as a financial decimal" in output_of(run, name).reason, name
    outcome = outcome_of(run)
    assert outcome.status == "fail"
    assert "Output 'line_check_code' is withheld" in outcome.observed
    assert "Output 'operating_cash_flow_code' is withheld" in outcome.observed
    assert calculated(run) == calculated(year_run(Y1)) and values(run)["fcf"] == D(40)
    assert {term.name for term in trace_of(run, STATUS).intermediate_values} == {"missing_anchors", "faults"}


def test_a_comparison_code_withheld_alone_keeps_the_year_from_validating_while_the_line_code_is_stated():
    # Derived operating cash flow of 1E-38 leaves a residual of 2 less 1E-38: inside the band and 39 digits long.
    def restated(rows):
        values_of = {"net_income": D("1E-38"), "noncash_deferred_tax": D(-26)}
        return [changed(row, value=values_of[name_of(row)]) if name_of(row) in values_of else row for row in rows]

    run = year_run(Y1, lines=restated(lines_of(Y1)), anchors=restated(anchors_of(Y1, reported_operating_cash_flow=5)))
    assert values(run)["derived_operating_cash_flow"] == D("1E-38")
    line_residual, line_code, residual, code, status = checked(run)
    assert (line_residual, line_code, residual, code, status) == (D(0), D(0), None, None, NOT_VALIDATED)
    assert "cannot be stated exactly as a financial decimal" in output_of(run, OCF_CODE).reason
    assert outcome_of(run).status == "fail"
    assert "Output 'operating_cash_flow_code' is withheld" in outcome_of(run).observed
    assert "line_check_code" not in outcome_of(run).observed


def test_a_line_code_withheld_alone_already_keeps_the_year_from_validating():
    run = year_run(Y1, anchors=anchors_of(Y1, without=("capex_ppe",)))
    assert checked(run) == (D(0), None, D(0), D(0), NOT_VALIDATED)


@pytest.mark.parametrize("year", data.ACTUAL_YEARS, ids=lambda year: year.label)
def test_with_both_codes_stated_and_tied_the_example_years_and_a_year_within_rounding_stay_validated(year):
    assert checked(year_run(year)) == (D(0), D(0), D(0), D(0), VALIDATED)
    reported = next(row.value for row in anchors_of(year) if name_of(row) == "reported_operating_cash_flow") + 2
    assert checked(year_run(year, anchors=anchors_of(year, reported_operating_cash_flow=reported)))[2:] == (
        D(2), D(1), VALIDATED)


# The support module


def test_the_status_module_imports_neither_the_method_module_nor_the_verification_package():
    tree = ast.parse(Path(status_module.__file__).read_text(encoding="utf-8"))
    imported = [(node.level, node.module or "") for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
    assert not [node for node in ast.walk(tree) if isinstance(node, ast.Import)]
    modules = {module for _, module in imported}
    assert "annual_fcf" not in modules and "anchor_file" not in modules
    assert not any("verification" in module or "validation" in module or "service" in module for module in modules)
