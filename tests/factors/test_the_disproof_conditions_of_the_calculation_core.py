"""The four disproof conditions of design section 7, each on the example run through the three methods.

A condition that fails sends the design back to review, so these tests state the condition and
not a repair: none of them changes a method. They run on the chain of
`issuer_example_chain.py`: three actual years, five projected years, the valuation and the yield,
each saved and read by the next as predecessor rows.

1. No output other than its identifiers changes when only the issuer identifier changes. The
   whole chain is run a second time with the issuer, the symbol and the listing replaced.
2. No provider aggregate, provider-calculated field or provider market capitalization reaches a
   house output. The provider's capitalization is compared only; a calculated field, or the
   provider's lump under its reserved name, is refused with the line named. The refusal is by
   name: a row under any other `noncash_<named item>` name is a named item, and an actual year
   that supplies it without an anchor is calculated, not validated, with FCF shown.
3. No year shows "validated" without its annual anchors: a year with no anchors and a year whose
   anchors are another issuer's are calculated, not validated, with FCF still shown, and the
   yield on such a year is withheld.
4. Derived operating cash flow with the named items ties to the reported figure on the example.

"Verified" is the independent recalculation and "validated" the status against report anchors.
Tables come from the shared builder under `.kiro/specs/equity-analysis-storybook/input-mapping.md`.
"""

import json
from decimal import Decimal as D

import pytest
from fixtures import issuer_example_chain as chain
from fixtures import issuer_example_data as data
from fixtures import issuer_example_tables as tables
from fixtures.issuer_example_rows import Identity
from qopenbb_data.modeling.models.issuer.annual_fcf_status import STATUS_RULE
from qopenbb_data.modeling.models.issuer.equity_fcf_yield_outputs import DIFFERENCE, OUTPUT_IDS as YIELD_OUTPUTS
from qopenbb_data.modeling.models.issuer.equity_fcf_yield_outputs import YIELD
from qopenbb_data.modeling.verification.issuer.annual_fcf_reference import annual_fcf_reference

Y1, Y2, Y3 = data.ACTUAL_YEARS
STATUS, FCF = "validation_status", "fcf"
OTHER_ISSUER = "SYNTHETIC-ISSUER-B"
# The other issuer of the rerun: the same dates, the same figures, other identifiers.
OTHER = Identity(bundle_id="bundle-synthetic-issuer-b", frozen_at=tables.EXAMPLE_IDENTITY.frozen_at,
                 cutoff=tables.EXAMPLE_IDENTITY.cutoff, entity_id=OTHER_ISSUER, listing_id="SYNB.TEST")
EXAMPLE, RERUN = tables.EXAMPLE_IDENTITY, OTHER
IDENTIFIERS = {EXAMPLE.entity_id: RERUN.entity_id, EXAMPLE.listing_id: RERUN.listing_id,
               EXAMPLE.bundle_id: RERUN.bundle_id, "SYNA": "SYNB"}
# What a result states about a run's inputs: two hashes. A predecessor row's record ID and source
# are hashes as well, and they cover the listing the row names.
FINGERPRINTS = {"input_fingerprint", "output_fingerprint"}
ROW_HASHES = {"record_id", "source_record_id"}


def table_of(run, table_id):
    return next(table for table in run.inputs.tables if table.table_id == table_id)


def evidence_of(run, output_id):
    return next(item for item in run.verification if item.output_id == output_id)


def named_trace(run):
    """The trace with each cited row named by what it states: a predecessor row's record ID hashes the listing."""
    rows = {row.record_id: (row.metric_id, row.observation_date.isoformat())
            for table in run.inputs.tables for row in table.rows}
    return [entry.model_dump(mode="json") | {"source_record_ids": [rows[record_id]
                                                                   for record_id in entry.source_record_ids]}
            for entry in run.trace]


def inputs_without_row_hashes(run):
    """The run's inputs as text, without the two hashes a predecessor row carries.

    Rows are then ordered by what they state. The builder and the resolver order the rows of a
    table by record ID, and a predecessor row's record ID hashes the listing, so two rows of one
    table can change places when only the listing changes.
    """
    document = run.inputs.model_dump(mode="json")
    for table in document["tables"]:
        for row in table["rows"]:
            if row["category"] == "house_verified":
                for name in ROW_HASHES:
                    del row[name]
        table["rows"].sort(key=lambda row: (row["metric_id"], row["observation_date"], str(row["published_at"])))
    return json.dumps(document, sort_keys=True)


def with_identifiers_replaced(text):
    for was, now in IDENTIFIERS.items():
        text = text.replace(was, now)
    return text


def results_of(run):
    return json.dumps(run.model_dump(mode="json", exclude={"inputs"}), sort_keys=True)


@pytest.fixture(scope="module")
def example(tmp_path_factory):
    return chain.Chain(tmp_path_factory.mktemp("disproof-chain")).all()


# 1. Only the identifiers change when only the issuer identifier changes


def test_no_output_reason_status_or_trace_changes_when_only_the_issuer_symbol_and_listing_change(example, tmp_path):
    rerun = chain.Chain(tmp_path / "rerun", RERUN, symbol="SYNB").all()
    assert rerun.bundle.listing(RERUN.listing_id).symbol == "SYNB"
    assert set(map(str, example.runs)) == set(map(str, rerun.runs))
    for key in sorted(example.runs, key=str):
        ours, theirs = example.runs[key], rerun.runs[key]
        # Every output with its figure, context, status and reason; and every check outcome.
        assert ours.outputs == theirs.outputs, key
        assert ours.checks == theirs.checks, key
        # Every trace entry, once each cited row is named by what it states.
        assert named_trace(ours) == named_trace(theirs), key
        # The evidence of each output, apart from the two hashes of the inputs and of what cites them.
        ours_evidence = [{name: item for name, item in entry.model_dump().items() if name not in FINGERPRINTS}
                         for entry in ours.verification]
        theirs_evidence = [{name: item for name, item in entry.model_dump().items() if name not in FINGERPRINTS}
                           for entry in theirs.verification]
        assert ours_evidence == theirs_evidence, key
        # No identifier of either issuer is stated in any result of either chain.
        for identifier in (*IDENTIFIERS, *IDENTIFIERS.values()):
            assert identifier not in results_of(ours), (key, identifier)
            assert identifier not in results_of(theirs), (key, identifier)
    # In the inputs, only the identifiers differ: the same rows with the identifiers replaced.
    for key in sorted(example.runs, key=str):
        ours = with_identifiers_replaced(inputs_without_row_hashes(example.runs[key]))
        assert json.loads(ours) == json.loads(inputs_without_row_hashes(rerun.runs[key])), key


# 2. No provider figure reaches a house output


def test_a_changed_provider_capitalization_changes_only_the_comparison_output(example):
    changed = [row.model_copy(update={"value": D(800)}) if row.metric_id == "provider_market_capitalization"
               else row for row in tables.market_rows(example.identity)]
    run = example.yield_(market=changed, keep=False)
    base = example.runs[chain.YIELD]
    assert {name for name in YIELD_OUTPUTS if chain.output_of(run, name) != chain.output_of(base, name)} == {DIFFERENCE}
    assert (chain.values_of(run)[DIFFERENCE], chain.values_of(base)[DIFFERENCE]) == (40, 5)
    # The market value, the parent FCF and the yield are what they were, with the trace that states them.
    figures = chain.values_of(run)
    assert (figures["equity_market_value"], figures["parent_fcf"], figures[YIELD]) == (D(760), D("51.3"), D("6.75"))
    ours = {entry.trace_id: entry for entry in run.trace if entry.output_id != DIFFERENCE}
    theirs = {entry.trace_id: entry for entry in base.trace if entry.output_id != DIFFERENCE}
    assert ours == theirs
    # No other method of the chain reads a market row.
    for key, saved in example.runs.items():
        if key != chain.YIELD:
            assert not any(row.metric_id.startswith(("closing_price.", "provider_market_capitalization"))
                           for table in saved.inputs.tables for row in table.rows)


@pytest.mark.parametrize("line", ["free_cash_flow", "operating_cash_flow", "noncash_other_named_items"])
def test_a_provider_calculated_field_or_the_providers_lump_supplied_as_a_house_line_never_enters_an_output(tmp_path, line):
    # The provider's own figures: two it calculates and its aggregate of other non-cash items. Each
    # arrives under a name the mapping refuses: one that is no house line, or the name of the output
    # and the statement, which is never the name of an input row.
    started = chain.Chain(tmp_path / line)
    run = started.actual(Y3, lines=tables.house_line_rows(started.identity, Y3, restated={line: D(999)}), keep=False)
    (supplied,) = [row for row in table_of(run, "house_lines").rows if row.metric_id.startswith(f"{line}@")]
    assert (supplied.capture, supplied.category, supplied.value) == ("provider_api", "provider", 999)
    assert set(chain.values_of(run).values()) == {None}
    assert {output.status for output in run.outputs} == {"withheld"}
    assert all(f"'{line}'" in output.reason for output in run.outputs)
    # The reference gives no figure either, and no stated value, in an output or a trace, is the provider's.
    assert all(calculate(run.inputs, run.assumptions) is None
               for calculate in annual_fcf_reference().calculations.values())
    assert D(999) not in {value for entry in run.trace for value in (
        *(item.value for item in entry.substitutions), *(item.value for item in entry.intermediate_values))}


# 3. No year is validated without its annual anchors


@pytest.mark.parametrize("anchors", ["none", "another-issuer"])
def test_a_year_without_its_own_anchors_is_calculated_not_validated_with_fcf_shown_and_its_yield_withheld(tmp_path,
                                                                                                           anchors):
    started = chain.Chain(tmp_path / anchors)
    parsed = chain.parsed_anchors(started.identity, Y3)
    rows = None if anchors == "none" else [chain.stated_for(row, OTHER_ISSUER) for row in parsed]
    run = started.actual(Y3, anchors=rows)
    figures = chain.values_of(run)
    # Calculated and not validated: the status is 0 and FCF is still shown and verified.
    assert (figures[STATUS], figures[FCF]) == (0, 54)
    assert chain.output_of(run, FCF).status == "verified" and evidence_of(run, FCF).status == "match"
    assert [(check.rule_id, check.status) for check in run.checks] == [(STATUS_RULE.rule_id, "fail")]
    # The status travels to the yield, which is withheld with that reason while FCF stays visible.
    yield_run = started.yield_()
    output = chain.output_of(yield_run, YIELD)
    assert (output.value, output.status) == (None, "withheld")
    assert output.reason.startswith("year not validated"), output.reason
    assert (chain.values_of(yield_run)["parent_fcf"], chain.values_of(yield_run)["equity_market_value"]) == (
        D("51.3"), D(760))


def test_a_named_non_cash_row_without_an_anchor_is_added_back_and_leaves_the_year_not_validated(tmp_path):
    # The limit of condition 2's test: the refusal of the provider's lump is by name. A row under any
    # other `noncash_<named item>` name is a named item; without an anchor the year is calculated, not
    # validated (decisions 1 and 9), its FCF carries it, and its yield is withheld.
    started = chain.Chain(tmp_path / "unanchored-named-item")
    run = started.actual(Y3, lines=tables.house_line_rows(started.identity, Y3, restated={"noncash_other_items": D(77)}))
    figures = chain.values_of(run)
    assert (figures[STATUS], figures[FCF], figures["noncash_other_named_items"]) == (0, 131, 78)
    assert chain.output_of(run, FCF).status == "verified"
    output = chain.output_of(started.yield_(), YIELD)
    assert (output.value, output.status) == (None, "withheld") and output.reason.startswith("year not validated")


# 4. Derived operating cash flow with the named items ties to the reported figure


@pytest.mark.parametrize(("year", "reported", "derived", "finance", "tax", "paid", "without_items"), [
    (Y1, 80, 77, 3, 18, -18, 3), (Y2, 102, 99, 3, 20, -20, 3), (Y3, 99, 97, 4, 22, -24, 2),
], ids=lambda item: getattr(item, "label", item))
def test_derived_operating_cash_flow_with_the_named_items_ties_to_the_reported_figure(
        example, year, reported, derived, finance, tax, paid, without_items):
    run = example.runs[chain.ACTUAL, year.label]
    figures = chain.values_of(run)
    # Residual 0 and code 0 for each of the three actual years.
    assert (figures["operating_cash_flow_residual"], figures["operating_cash_flow_code"]) == (0, 0)
    assert figures["derived_operating_cash_flow"] == derived
    # The identity of the mapping in statement sign, from the year's anchor rows and its derived figure.
    anchors = {row.metric_id.partition("@")[0]: row.value for row in table_of(run, "anchors").rows}
    residual = (anchors["reported_operating_cash_flow"] - derived - anchors["finance_cost_added_back"]
                - anchors["current_tax_expense"] - anchors["income_taxes_paid"]
                + anchors.get("dividends_received_investing", 0))
    assert residual == 0
    assert reported - derived == without_items
    assert (anchors["reported_operating_cash_flow"], anchors["finance_cost_added_back"], anchors["current_tax_expense"],
            anchors["income_taxes_paid"]) == (reported, finance, tax, paid)
