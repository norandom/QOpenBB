"""The example runs through the three methods in order, and every result is verified.

This is the integration check of the calculation core (design section 7, task 10.1). The three
methods are not registered yet (task 11), so each is run through the installed lifecycle with
its own rules and its own reference, saved in a run store, and read by the next through the rows
`PredecessorResolver` builds from the saved run, which is the shape the accepted input mapping
fixes for a predecessor row. The anchors and the share counts come from the anchor-file parser
reading the synthetic files, and every other row from the shared builder.

The order is the dependency: three actual years with their anchors, five projected years of
which year one starts from the last actual year, the valuation on the five projected years and
the yield on the latest actual year. Each result must reach "verified", which means the
independent recalculation agrees; "validated" is the separate status of a year that ties to its
report anchors. The handoff notes of the reviews of tasks 7 and 9.3 are asserted here: the
forecast is bound to the valuation date by the chain (decision 94), the status row is the
parent's own output, the yield reads a null or missing status as not validated, a year without
net borrowing withholds the valuation, and a row of another listing or issuer leaves no figure
in any of the three methods (decisions 53, 67, 72 and 95).

Tables come from the shared builder under `.kiro/specs/equity-analysis-storybook/input-mapping.md`.
"""

from datetime import UTC, date, datetime
from decimal import Decimal as D

import pytest
from fixtures import issuer_example_chain as chain
from fixtures import issuer_example_data as data
from fixtures import issuer_example_tables as tables
from qopenbb_data.modeling.models.issuer.annual_fcf_status import STATUS_RULE
from qopenbb_data.modeling.models.issuer.fcf_valuation import OUTPUT_IDS as VALUATION_OUTPUTS
from qopenbb_data.modeling.models.issuer.equity_fcf_yield_outputs import DIFFERENCE, OUTPUT_IDS as YIELD_OUTPUTS, YIELD
from qopenbb_data.modeling.service.predecessor_rows import PredecessorRefused
from qopenbb_data.modeling.verification.issuer.annual_fcf_reference import annual_fcf_reference
from qopenbb_data.modeling.verification.issuer.fcf_valuation_reference import fcf_valuation_reference
from qopenbb_data.modeling.verification.issuer.equity_fcf_yield_reference import equity_fcf_yield_reference

Y1, Y2, Y3 = data.ACTUAL_YEARS
P1, P2, P3, P4, P5 = data.PROJECTED_YEARS
STATUS, CLOSING, FCF = "validation_status", "closing_operating_working_capital", "fcf"
REPORT_CHECKS = (STATUS, "line_check_residual", "line_check_code", "operating_cash_flow_residual",
                 "operating_cash_flow_code")
YEAR_TABLES = tuple(f"annual_fcf_year_{number}" for number in range(1, 6))
OTHER_LISTING, OTHER_ISSUER = "SYNB.TEST", "SYNTHETIC-ISSUER-B"
NO_FIGURE = "Independent calculation has insufficient evidence"
VALUATION_DATE = date(2025, 12, 31)


def stated(run):
    """The outputs of a run that state a figure."""
    return {output.output_id for output in run.outputs if output.value is not None}


def evidence_of(run, output_id):
    return next(item for item in run.verification if item.output_id == output_id)


def table_of(run, table_id):
    return next(table for table in run.inputs.tables if table.table_id == table_id)


def is_verified(run):
    """Whether every figure a run states agrees with the independent recalculation."""
    shown = stated(run)
    return bool(shown) and {output.status for output in run.outputs if output.output_id in shown} == {"verified"} \
        and {evidence_of(run, name).status for name in shown} == {"match"}


def withheld_for_a_foreign_row(run, reference):
    """Every output the method withholds has no reference figure, and every other output is verified."""
    for output in run.outputs:
        figure = reference.calculations[output.output_id](run.inputs, run.assumptions)
        if output.status == "withheld":
            assert (output.value, figure) == (None, None), output.output_id
        else:
            assert (output.status, figure is not None) == ("verified", True), output.output_id


@pytest.fixture(scope="module")
def example(tmp_path_factory):
    return chain.Chain(tmp_path_factory.mktemp("example-chain")).all()


# The chain in order


@pytest.mark.parametrize(("year", "fcf"), [(Y1, 40), (Y2, 59), (Y3, 54)], ids=lambda item: getattr(item, "label", item))
def test_each_actual_year_is_verified_and_validated_with_both_tie_codes_stated_and_tied(example, year, fcf):
    run = example.runs[chain.ACTUAL, year.label]
    assert is_verified(run)
    figures = chain.values_of(run)
    assert figures[FCF] == fcf
    # "Validated" (decision 87): the status is 1 only when both tie codes are stated and tied.
    assert (figures[STATUS], figures["line_check_code"], figures["operating_cash_flow_code"]) == (1, 0, 0)
    assert figures["operating_cash_flow_residual"] == 0
    assert [(check.rule_id, check.status) for check in run.checks] == [(STATUS_RULE.rule_id, "pass")]
    # The anchors are the parser's rows of the year's synthetic file, not the builder's ready-made rows.
    assert table_of(run, "anchors").rows == chain.parsed_anchors(example.identity, year)
    assert table_of(run, "last_actual_year").rows == ()


@pytest.mark.parametrize(("year", "fcf"), [(P1, 55), (P2, 58), (P3, 61), (P4, 63), (P5, 68)],
                         ids=lambda item: getattr(item, "label", item))
def test_each_projected_year_is_verified_at_the_examples_fcf_and_states_no_status_or_report_check(example, year, fcf):
    run = example.runs[chain.PROJECTED, year.label]
    assert is_verified(run)
    assert chain.values_of(run)[FCF] == fcf
    # A projection has no report, so its status and report checks are null and it is never "validated".
    for name in REPORT_CHECKS:
        output = chain.output_of(run, name)
        assert (output.value, output.status) == (None, "withheld")
        assert "A projected year has no report to tie to" in output.reason
    assert [(check.rule_id, check.status) for check in run.checks] == [(STATUS_RULE.rule_id, "not_applicable")]


def test_the_valuation_is_verified_on_the_five_projected_years_resolved_from_their_saved_runs(example):
    run = example.runs[chain.VALUATION]
    assert is_verified(run) and stated(run) == set(VALUATION_OUTPUTS)
    figures = chain.values_of(run)
    assert figures["equity_value"].quantize(D("0.01")) == D("939.92")
    assert [figures[f"equity_cash_flow_year_{number}"] for number in range(1, 6)] == [D(55), D(68), D(61), D(53), D(68)]
    # The equity value is dated at the last actual fiscal year end, which is the valuation date (decision 24).
    assert chain.output_of(run, "equity_value").context.period_end == VALUATION_DATE
    for number, year in enumerate(data.PROJECTED_YEARS, 1):
        rows = table_of(run, YEAR_TABLES[number - 1]).rows
        saved = example.runs[chain.PROJECTED, year.label]
        # One table per year, holding the lines the mapping lists, as the resolver built them from the saved run.
        assert {row.metric_id for row in rows} == {f"issuer_annual_fcf.{line}" for line in tables.VALUATION_OUTPUTS}
        assert {(row.category, row.capture, row.entity_id) for row in rows} == {
            ("house_verified", None, example.identity.listing_id)}
        assert {row.source_record_id for row in rows} == {
            chain.fingerprint_of(saved, line) for line in tables.VALUATION_OUTPUTS}
        # A forecast parent is dated at the child's cutoff; its fiscal year travels in its context.
        assert {row.observation_date for row in rows} == {example.identity.cutoff.observation_date}
        assert {row.context.fiscal_period for row in rows} == {year.label}


def test_the_yield_is_verified_on_the_latest_actual_year_the_price_and_the_parsed_share_counts(example):
    run = example.runs[chain.YIELD]
    assert is_verified(run) and stated(run) == set(YIELD_OUTPUTS)
    figures = chain.values_of(run)
    assert (figures["equity_market_value"], figures["parent_share"], figures["parent_fcf"], figures[YIELD]) == (
        D(760), D("0.95"), D("51.3"), D("6.75"))
    # The provider's capitalization is compared and never used: 765 less 760.
    assert figures[DIFFERENCE] == 5
    results = table_of(run, "annual_fcf").rows
    saved = example.runs[chain.ACTUAL, Y3.label]
    assert {row.metric_id for row in results} == {f"issuer_annual_fcf.{line}" for line in tables.YIELD_OUTPUTS}
    assert {(row.category, row.entity_id, row.observation_date) for row in results} == {
        ("house_verified", example.identity.listing_id, Y3.period_end)}
    assert {row.source_record_id for row in results} == {chain.fingerprint_of(saved, line) for line in tables.YIELD_OUTPUTS}
    counts = table_of(run, "share_counts").rows
    assert counts == chain.share_count_rows(chain.parsed_anchors(example.identity, Y3))
    assert {row.capture for row in counts} == {"issuer_report"}
    assert run.assumptions.version == f"share-classes.annual.{Y3.period_end.isoformat()}"
    (price,) = [row for row in table_of(run, "market").rows if row.metric_id.startswith("closing_price.")]
    assert (price.capture, price.observation_date) == ("provider_api", example.identity.cutoff.observation_date)


# What year one reads, and what the chain binds


def test_year_one_reads_the_last_actual_years_status_and_closing_balance_as_rows_of_the_saved_run(example):
    last, first = example.runs[chain.ACTUAL, Y3.label], example.runs[chain.PROJECTED, P1.label]
    rows = table_of(first, "last_actual_year").rows
    assert {row.metric_id for row in rows} == {f"issuer_annual_fcf.{line}" for line in tables.LAST_ACTUAL_YEAR_OUTPUTS}
    for row in rows:
        line = row.metric_id.partition(".")[2]
        parent = chain.output_of(last, line)
        # The row is the parent's own output: its value, its context and the fingerprint of that output.
        assert (row.value, row.category, row.capture, row.withheld_reason) == (parent.value, "house_verified", None, None)
        assert row.context.model_dump() == parent.context.model_dump()
        assert row.source_record_id == chain.fingerprint_of(last, line)
        assert (row.entity_id, row.observation_date) == (example.identity.listing_id, Y3.period_end)
    # The status year one starts from is the parent's own output, and it is 1.
    by_line = {row.metric_id.partition(".")[2]: row.value for row in rows}
    assert (by_line[STATUS], by_line[CLOSING]) == (1, 112)
    for year in data.PROJECTED_YEARS[1:]:
        assert table_of(example.runs[chain.PROJECTED, year.label], "last_actual_year").rows == ()


def test_the_five_projected_years_share_one_assumption_set_effective_on_the_valuation_date(example):
    # Decision 94: the chain binds the forecast to the valuation date, which is the last actual year's end.
    sets = {example.runs[chain.PROJECTED, year.label].assumptions for year in data.PROJECTED_YEARS}
    assert {(item.version, item.effective_date) for item in sets} == {(data.ASSUMPTION_IDENTITY, VALUATION_DATE)}
    assert example.runs[chain.VALUATION].assumptions.effective_date == VALUATION_DATE
    assert chain.output_of(example.runs[chain.ACTUAL, Y3.label], FCF).context.period_end == VALUATION_DATE
    # Only year one opens on that date, and it carried both predecessor rows (decision 95).
    opening = [year.label for year in data.PROJECTED_YEARS if year.opening_date == VALUATION_DATE]
    assert opening == [P1.label]
    assert len(table_of(example.runs[chain.PROJECTED, P1.label], "last_actual_year").rows) == 2


def test_year_one_does_not_cite_its_predecessor_rows_so_its_row_carries_no_date_of_the_last_actual_year(tmp_path):
    # The date of a predecessor row is the latest publication time among the rows the parent output
    # cites. Year one's FCF cites its projected lines only, so the row states none of the last actual
    # year's publication time: the chain does not carry that time past year one.
    dated = chain.Chain(tmp_path / "dated")
    published = date(2026, 2, 20)
    for year in data.ACTUAL_YEARS:
        dated.actual(year, published=published)
    first = dated.projected(P1)
    held = table_of(first, "last_actual_year").rows
    assert {row.published_at for row in held} == {datetime(2026, 2, 20, tzinfo=UTC)}
    assert not set(chain.cited(first, FCF)) & {row.record_id for row in held}
    (row,) = dated.predecessors(P1, tables.valuation_slice(dated.identity), "annual_fcf_year_1", (FCF,))
    assert row.published_at is None
    assert is_verified(first)


def test_the_yield_treats_a_null_or_a_missing_status_as_not_validated(tmp_path):
    # The mapping: a null status and a missing status row both read as "calculated, not validated".
    started = chain.Chain(tmp_path / "status")
    started.actual(Y3)
    rows = started.predecessors(Y3, tables.yield_slice(started.identity), "annual_fcf", tables.YIELD_OUTPUTS,
                                nullable=True)
    null = [row.model_copy(update={"value": None, "withheld_reason": "The year could not be read"})
            if row.metric_id.endswith(STATUS) else row for row in rows]
    missing = [row for row in rows if not row.metric_id.endswith(STATUS)]
    expected = {
        "null": f"year not validated: the validation status of {Y3.label} is null: The year could not be read",
        "missing": f"year not validated: table 'annual_fcf' supplies no '{STATUS}' for {Y3.label}",
    }
    for case, held in (("null", null), ("missing", missing)):
        run = started.yield_(annual_fcf=held, keep=False)
        output = chain.output_of(run, YIELD)
        assert (output.value, output.status) == (None, "withheld")
        assert output.reason.startswith(expected[case]), output.reason
        # FCF stays visible without a validated year: the market value and the parent FCF are still stated.
        figures = chain.values_of(run)
        assert (figures["equity_market_value"], figures["parent_fcf"], figures["parent_share"]) == (D(760), D("51.3"), D("0.95"))
        assert all(evidence_of(run, name).status == "match" for name in ("equity_market_value", "parent_fcf"))


def test_a_projected_year_without_net_borrowing_keeps_its_fcf_and_withholds_the_valuation_with_the_year_named(tmp_path):
    started = chain.Chain(tmp_path / "no-net-borrowing")
    for year in data.ACTUAL_YEARS:
        started.actual(year)
    started.projected(P1)
    second = started.projected(P2, lines=chain.without_line(tables.projected_line_rows(started.identity, P2), "net_borrowing"))
    net_borrowing = chain.output_of(second, "net_borrowing")
    # The mapping: the year keeps its FCF and withholds net borrowing with its own reason.
    assert (chain.values_of(second)[FCF], net_borrowing.value, net_borrowing.status) == (58, None, "withheld")
    assert net_borrowing.reason
    assert is_verified(second)
    # Decision 111: the valuation year table is nullable, so resolving all 16 valuation outputs
    # admits the withheld output as a null house_verified row carrying the parent's exact reason.
    resolved = started.predecessors(P2, tables.valuation_slice(started.identity), YEAR_TABLES[1], tables.VALUATION_OUTPUTS)
    assert len(resolved) == len(tables.VALUATION_OUTPUTS)
    (null_row,) = [row for row in resolved if row.metric_id == "issuer_annual_fcf.net_borrowing"]
    assert (null_row.category, null_row.capture, null_row.value, null_row.withheld_reason) == (
        "house_verified", None, None, net_borrowing.reason)
    # Refusal still holds when a withheld output targets a non-nullable table or omits withheld_reason.
    with pytest.raises(PredecessorRefused) as refused_table:
        started.predecessors(P2, tables.valuation_slice(started.identity), YEAR_TABLES[1],
                             tables.VALUATION_OUTPUTS, nullable=False)
    assert refused_table.value.code == "parent_withheld"
    with pytest.raises(PredecessorRefused) as refused_reason:
        started.predecessors(P2, tables.valuation_slice(started.identity), YEAR_TABLES[1],
                             tables.VALUATION_OUTPUTS, nullable=True, carry_withheld=False)
    assert refused_reason.value.code == "parent_withheld"
    for year in data.PROJECTED_YEARS[2:]:
        started.projected(year)
    valuation = started.valuation()
    assert set(chain.values_of(valuation).values()) == {None}
    assert {output.status for output in valuation.outputs} == {"withheld"}
    expected_prefix = f"Line 'net_borrowing' of projected year 2 is withheld: {net_borrowing.reason}"
    assert all(expected_prefix in output.reason for output in valuation.outputs)
    # The reference could not read the year either, so no figure is stored and none is a mismatch.
    assert {evidence_of(valuation, name).explanation for name in VALUATION_OUTPUTS} == {NO_FIGURE}


# Rows of another listing or issuer


def test_house_lines_of_another_issuer_leave_the_annual_fcf_method_no_figure(tmp_path):
    started = chain.Chain(tmp_path / "another-issuer")
    lines = [chain.stated_for(row, OTHER_ISSUER) for row in tables.house_line_rows(started.identity, Y3)]
    run = started.actual(Y3, lines=lines, keep=False)
    assert set(chain.values_of(run).values()) == {None}
    assert all(output.status == "withheld" and "an issuer other than the snapshot's own" in output.reason
               for output in run.outputs)
    assert all(calculate(run.inputs, run.assumptions) is None
               for calculate in annual_fcf_reference().calculations.values())


def test_a_last_actual_year_row_of_another_listing_leaves_year_one_no_figure(tmp_path):
    started = chain.Chain(tmp_path / "another-listing-start")
    started.actual(Y3)
    held = started.predecessors(Y3, tables.projected_slice(started.identity, P1), "last_actual_year",
                                tables.LAST_ACTUAL_YEAR_OUTPUTS)
    run = started.projected(P1, last_actual=[chain.stated_for(row, OTHER_LISTING) for row in held], keep=False)
    assert set(chain.values_of(run).values()) == {None}
    assert all(OTHER_LISTING in output.reason for output in run.outputs)
    assert all(calculate(run.inputs, run.assumptions) is None
               for calculate in annual_fcf_reference().calculations.values())


def test_a_year_table_row_of_another_listing_leaves_the_valuation_no_figure(tmp_path):
    started = chain.Chain(tmp_path / "another-listing-valuation").all()
    table_id = YEAR_TABLES[0]
    rows = started.predecessors(P1, tables.valuation_slice(started.identity), table_id, tables.VALUATION_OUTPUTS)
    one = [chain.stated_for(row, OTHER_LISTING) if row.metric_id.endswith(f".{FCF}") else row for row in rows]
    run = started.valuation(year_tables={table_id: tuple(one)}, keep=False)
    assert set(chain.values_of(run).values()) == {None}
    assert all(f"listing '{OTHER_LISTING}'" in output.reason for output in run.outputs)
    assert all(calculate(run.inputs, run.assumptions) is None
               for calculate in fcf_valuation_reference().calculations.values())


@pytest.mark.parametrize("table", ["annual_fcf", "market", "share_counts"])
def test_a_row_of_another_listing_or_issuer_leaves_the_yield_no_figure_for_what_it_withholds(tmp_path, table):
    started = chain.Chain(tmp_path / f"another-{table}")
    started.actual(Y3)
    # Each variant names one row that is not the snapshot's own; the rows carry the listing or the issuer.
    foreign = {"annual_fcf": OTHER_LISTING, "market": OTHER_ISSUER, "share_counts": OTHER_ISSUER}[table]
    if table == "annual_fcf":
        rows = started.predecessors(Y3, tables.yield_slice(started.identity), "annual_fcf", tables.YIELD_OUTPUTS,
                                    nullable=True)
        changed = [chain.stated_for(row, foreign) for row in rows]
    elif table == "market":
        changed = [chain.stated_for(row, foreign) for row in tables.market_rows(started.identity)]
    else:
        changed = [chain.stated_for(row, foreign)
                   for row in chain.share_count_rows(chain.parsed_anchors(started.identity, Y3))]
    run = started.yield_(**{table: changed}, keep=False)
    withheld_for_a_foreign_row(run, equity_fcf_yield_reference())
    reason = chain.output_of(run, YIELD).reason
    # The yield is withheld, and the reason names the rows as another listing's or another issuer's:
    # the listing with its count of rows, or each row of the issuer's market and share-count tables.
    assert chain.output_of(run, YIELD).status == "withheld"
    assert ("of a listing other than the snapshot's own" if table == "annual_fcf"
            else "of an issuer other than the snapshot's own") in reason
    if table == "annual_fcf":
        assert f"{OTHER_LISTING} ({len(changed)} rows)" in reason
    else:
        assert all(row.record_id in reason for row in changed)
