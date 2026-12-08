"""`issuer_equity_fcf_yield@1` computes the yield and returns every reason it is withheld.

The equity yield is 100 times parent FCF divided by the equity market value on the
observation date. Parent FCF is the FCF of the latest completed fiscal year, before
stock-compensation cost, after interest and before net borrowing, times the parent share
(net income less the profit attributable to noncontrolling interests) / net income. In the
example's year three that is 54 x 57 / 60 = 51.3, and 51.3 / 760 = 6.75 percent.

These tests run the method through the installed lifecycle on the builder's yield snapshot.
They check the example, a negative and a zero yield, every withholding reason alone, in
pairs and all at once, that parent FCF stays shown when only the denominator or the
validation status withholds the yield, which fiscal year is read, and the dates the figures
state.

Two words are kept apart. "Validated" is the fiscal year's status from the annual FCF
method: the year ties to anchors typed from the issuer's annual report. No independent
reference is bound here, so a calculated output is "unverified"; "verified" belongs to the
recalculation and is not judged in this file.

Tables come from the shared builder under `.kiro/specs/equity-analysis-storybook/input-mapping.md`.
"""

import ast
from datetime import date
from decimal import Context, localcontext
from decimal import Decimal as D
from itertools import combinations
from pathlib import Path

import pytest
import qopenbb_data.modeling.models.issuer.equity_fcf_yield as method_module
from fixtures import issuer_example_data as data
from fixtures import issuer_example_tables as tables
from qopenbb_data.modeling.contracts.v2.results import OutputContext
from qopenbb_data.modeling.models.issuer.equity_fcf_yield import EquityFcfYield
from qopenbb_data.modeling.models.issuer.equity_fcf_yield_outputs import listed as join_reasons
from test_equity_market_value_from_price_and_anchored_shares import (
    DIFFERENCE,
    IDENTITY,
    LAST,
    LISTED,
    MARKET_OUTPUTS,
    MARKET_VALUE,
    MISSING,
    NO_RATIO,
    NONPOSITIVE,
    NOTE,
    OBSERVED,
    UNLISTED,
    adding,
    count_row,
    decimal,
    holding,
    outputs_of,
    price_row,
    provider_row,
    run_of,
    snapshot_of,
    stated,
    trace_of,
    withheld_for,
)

SHARE, PARENT_FCF, YIELD = "parent_share", "parent_fcf", "equity_fcf_yield"
NUMERATOR_OUTPUTS = (SHARE, PARENT_FCF)
FCF_WITHHELD, NOT_VALIDATED = "FCF withheld", "year not validated"
UNDEFINED, OUTSIDE = "noncontrolling share undefined", "noncontrolling share outside 0 to 1"
INCOMPLETE, DIFFER = "period incomplete", "currencies differ"
# The words of design section 6, one per reason a yield is withheld.
PHRASES = (FCF_WITHHELD, NOT_VALIDATED, MISSING, NONPOSITIVE, NO_RATIO, DIFFER, UNDEFINED, OUTSIDE, INCOMPLETE)
PARENT = "issuer_annual_fcf."
PARENT_REASON = "line 'capex_ppe' is neither supplied nor stated absent"
FY2024, FY2026 = data.ACTUAL_YEARS[1], data.PROJECTED_YEARS[0]


# Annual FCF results as the predecessor rows of table `annual_fcf`


def results(year=LAST, *, outputs=tables.YIELD_OUTPUTS, without=(), label=None, start=None, end=None, tag="",
            context=None, identity=IDENTITY, **changed):
    """The year's annual FCF results as row documents, with values, period or context changed.

    A keyword names an output and gives its value; `None` makes it the null row of a withheld
    parent. `context` maps an output to the context fields it changes. `tag` keeps the record
    IDs of a second version of one year apart.
    """
    rows = []
    for built in tables.annual_fcf_rows(identity, year, table_id="annual_fcf", output_ids=outputs):
        row = built.model_dump()
        line = row["metric_id"].removeprefix(PARENT)
        if line in without:
            continue
        period = {"fiscal_period": label, "period_start": start, "period_end": end}
        row["context"] |= {name: value for name, value in period.items() if value is not None}
        row["context"] |= (context or {}).get(line, {})
        if end is not None and not year.projected:
            row["observation_date"] = end
        if line in changed:
            value = changed[line]
            row |= {"value": None if value is None else D(str(value)),
                    "withheld_reason": PARENT_REASON if value is None else None}
        row["record_id"] += tag
        rows.append(row)
    return rows


def numerator(*rows_of_years, **changed):
    """Replace table `annual_fcf` by the rows given, or by the latest year's rows with changes."""
    rows = [row for rows in rows_of_years for row in rows] if rows_of_years else results(**changed)
    return holding("annual_fcf", *rows)


def yield_of(*changes, assumptions=None):
    return outputs_of(run_of(snapshot_of(*changes), assumptions))


def said(output, *phrases):
    """The output is withheld for exactly the reasons whose words are given, and for no other of the design's."""
    assert withheld_for(output, *phrases)
    others = [phrase for phrase in PHRASES if phrase not in phrases and phrase in output.reason]
    assert not others, output.reason
    return True


def numerator_shown(outputs, share="0.95", parent_fcf="51.3"):
    return (outputs[SHARE].value, outputs[PARENT_FCF].value) == (D(share), D(parent_fcf))


@pytest.fixture(scope="module")
def example():
    return run_of()


# The descriptor


def test_the_method_declares_the_parent_share_parent_fcf_and_the_yield_after_the_market_outputs():
    descriptor = EquityFcfYield().describe()
    assert tuple(output.output_id for output in descriptor.outputs) == (*MARKET_OUTPUTS, SHARE, PARENT_FCF, YIELD)
    declared = {output.output_id: output for output in descriptor.outputs}
    assert [(declared[name].unit, declared[name].value_type) for name in (SHARE, PARENT_FCF, YIELD)] == [
        ("ratio", "decimal"), ("currency", "decimal"), ("percent", "decimal")]
    # Parent FCF is shown without a denominator, so it needs the annual FCF table alone.
    assert declared[SHARE].required_input_ids == declared[PARENT_FCF].required_input_ids == ("annual_fcf",)
    assert declared[YIELD].required_input_ids == ("annual_fcf", "market", "share_counts")
    # The method states every reason itself; a declared dependency would replace the list by one sentence.
    assert all(declared[name].required_output_ids == () for name in (SHARE, PARENT_FCF, YIELD))


# The example: year three


def test_the_example_year_three_yield_is_parent_fcf_over_the_equity_market_value(example):
    outputs = outputs_of(example)
    # (60 - 3) / 60 of consolidated FCF of 54 belongs to the parent's shareholders.
    assert (outputs[SHARE].value, outputs[PARENT_FCF].value) == (D("0.95"), D("51.3"))
    assert outputs[MARKET_VALUE].value == D(760)
    assert outputs[YIELD].value == D("6.75") and type(outputs[YIELD].value) is D
    assert all(outputs[name].status == "unverified" for name in (SHARE, PARENT_FCF, YIELD))


def test_parent_fcf_states_its_fiscal_year_currency_scale_and_basis(example):
    outputs = outputs_of(example)
    year = {"period_start": date(2025, 1, 1), "period_end": date(2025, 12, 31), "fiscal_period": "FY2025"}
    assert outputs[PARENT_FCF].context == OutputContext(
        unit="currency", currency="XTS", scale=6, quantity="flow", basis="after_interest", **year)
    assert outputs[SHARE].context == OutputContext(unit="ratio", currency=None, scale=0, quantity="rate", **year)


def test_the_yield_is_dated_at_the_observation_date_of_its_denominator(example):
    outputs = outputs_of(example)
    # The denominator date is the date of the closing price and of the market value.
    assert outputs[YIELD].context == OutputContext(
        unit="percent", currency=None, scale=0, quantity="rate", period_end=date(2026, 3, 31))
    assert outputs[YIELD].context.period_end == outputs[MARKET_VALUE].context.period_end == OBSERVED
    # The share count is older than the price: its balance date travels in the note, kept apart.
    assert outputs[NOTE].context.period_end == date(2025, 12, 31) and "as of 2025-12-31" in outputs[NOTE].value


def test_the_trace_of_the_yield_states_the_fcf_year_and_the_date_of_the_market_value(example):
    entry = trace_of(example, YIELD)
    terms = {term.name: term for term in entry.substitutions}
    parent, market = terms[PARENT_FCF], terms[MARKET_VALUE]
    assert (parent.value, parent.currency, parent.scale) == (D("51.3"), "XTS", 6)
    assert (parent.period_start, parent.period_end) == (date(2025, 1, 1), date(2025, 12, 31))
    assert (market.value, market.currency, market.scale, market.period_end) == (D(760), "XTS", 6, OBSERVED)
    assert entry.input_ids == ("annual_fcf", "market", "share_counts")
    read = {row["metric_id"]: row["record_id"] for row in results()}
    assert {read[PARENT + line] for line in ("fcf", "net_income", "net_income_nci")} <= set(entry.source_record_ids)
    assert {"anchor.shares_outstanding.ordinary@annual.2025-12-31.2025-12-31",
            "market.closing_price.ordinary.2026-03-31"} <= set(entry.source_record_ids)
    assert "share count" in entry.expression and "observation date" in entry.expression


def test_the_traces_of_the_numerator_state_fcf_net_income_and_the_noncontrolling_profit(example):
    share = {term.name: term.value for term in trace_of(example, SHARE).substitutions}
    assert share == {"net_income": D(60), "net_income_nci": D(3)}
    entry = trace_of(example, PARENT_FCF)
    assert {term.name: term.value for term in entry.substitutions} == {
        "fcf": D(54), "net_income": D(60), "net_income_nci": D(3)}
    assert all(term.period_end == date(2025, 12, 31) and term.currency == "XTS" for term in entry.substitutions)
    assert entry.input_ids == ("annual_fcf",) and len(entry.source_record_ids) == 3


def test_no_provider_capitalization_reaches_parent_fcf_the_yield_or_their_traces(example):
    (provider,) = [row for row in tables.market_rows(IDENTITY) if row.metric_id == "provider_market_capitalization"]
    for output_id in (SHARE, PARENT_FCF, YIELD):
        assert provider.record_id not in trace_of(example, output_id).source_record_ids
    changed = yield_of(holding("market", price_row(), provider_row(1)))
    assert changed[YIELD].value == D("6.75") and changed[DIFFERENCE].value == D(-759)


# Negative and zero FCF


@pytest.mark.parametrize(("fcf", "parent_fcf", "expected"), [(-38, "-36.1", "-4.75"), (0, "0", "0")])
def test_negative_and_zero_fcf_give_negative_and_zero_yields(fcf, parent_fcf, expected):
    outputs = yield_of(numerator(fcf=fcf))
    assert outputs[PARENT_FCF].value == D(parent_fcf)
    assert outputs[YIELD].value == D(expected) and outputs[YIELD].status == "unverified"


@pytest.mark.parametrize(("nci", "share", "expected"), [(0, "1", "54"), (60, "0", "0")])
def test_a_parent_share_of_one_and_of_zero_is_inside_the_range(nci, share, expected):
    outputs = yield_of(numerator(net_income_nci=nci))
    assert (outputs[SHARE].value, outputs[PARENT_FCF].value) == (D(share), D(expected))
    assert outputs[YIELD].status == "unverified"


# Each reason alone


def test_a_withheld_parent_returns_fcf_withheld_with_the_parents_own_reason():
    outputs = yield_of(numerator(fcf=None))
    assert said(outputs[YIELD], FCF_WITHHELD, PARENT_REASON, "'fcf'", "FY2025")
    assert said(outputs[PARENT_FCF], FCF_WITHHELD, PARENT_REASON) and said(outputs[SHARE], FCF_WITHHELD)
    assert outputs[MARKET_VALUE].value == D(760)


def test_a_wholly_withheld_parent_year_is_also_a_year_that_is_not_validated():
    rows = results(fcf=None, net_income=None, net_income_nci=None, validation_status=None)
    outputs = yield_of(numerator(rows))
    assert said(outputs[YIELD], FCF_WITHHELD, NOT_VALIDATED, "'fcf', 'net_income', 'net_income_nci'")
    # One parent reason is stated once, with the lines it withholds.
    assert outputs[YIELD].reason.count(PARENT_REASON) == 2


def test_a_missing_result_row_withholds_the_numerator_and_names_the_line():
    outputs = yield_of(numerator(without=("net_income_nci",)))
    assert said(outputs[YIELD], FCF_WITHHELD, "no 'net_income_nci'", "FY2025")
    assert said(outputs[PARENT_FCF], FCF_WITHHELD)


def test_an_empty_annual_fcf_table_withholds_the_yield_and_leaves_the_market_value_shown():
    outputs = yield_of(holding("annual_fcf"))
    assert said(outputs[YIELD], FCF_WITHHELD, NOT_VALIDATED, "holds no annual FCF result")
    assert outputs[MARKET_VALUE].value == D(760)


@pytest.mark.parametrize(("status", "named"), [
    (0, "is 0"), (2, "is 2"), ("0.5", "is 0.5"), (-1, "is -1"), (None, "is null"),
])
def test_a_status_other_than_one_withholds_the_yield_and_leaves_parent_fcf_shown(status, named):
    outputs = yield_of(numerator(validation_status=status))
    assert said(outputs[YIELD], NOT_VALIDATED, named, "FY2025")
    # FCF stays visible: the year is calculated, only not validated against the annual report.
    assert numerator_shown(outputs) and outputs[MARKET_VALUE].value == D(760)


def test_a_missing_status_row_reads_as_not_validated():
    outputs = yield_of(numerator(without=("validation_status",)))
    assert said(outputs[YIELD], NOT_VALIDATED, "no 'validation_status'") and numerator_shown(outputs)


def test_a_status_of_one_that_is_no_code_at_scale_zero_does_not_validate():
    for fields in ({"scale": 3}, {"unit": "ratio"}):
        outputs = yield_of(numerator(context={"validation_status": fields}))
        assert said(outputs[YIELD], NOT_VALIDATED) and numerator_shown(outputs)


def test_the_status_is_never_inferred_from_other_rows():
    # Tie codes of zero beside a status of 0 validate nothing: only the status row is read.
    outputs = yield_of(numerator(validation_status=0))
    assert said(outputs[YIELD], NOT_VALIDATED)


def test_a_missing_market_value_still_shows_parent_fcf(example):
    run = run_of(snapshot_of(holding("market", provider_row())))
    outputs = outputs_of(run)
    assert said(outputs[YIELD], MISSING, "no closing price")
    assert numerator_shown(outputs)
    # The FCF figures and their evidence are those of the run with a market value.
    for output_id in NUMERATOR_OUTPUTS:
        assert outputs[output_id] == outputs_of(example)[output_id]
        assert trace_of(run, output_id) == trace_of(example, output_id)
    assert not [entry for entry in run.trace if entry.output_id == YIELD]


def test_a_nonpositive_market_value_withholds_the_yield_alone():
    outputs = yield_of(holding("share_counts", count_row(value=0)))
    assert said(outputs[YIELD], NONPOSITIVE) and numerator_shown(outputs)


def test_an_unlisted_class_without_a_ratio_withholds_the_yield_and_names_the_class():
    outputs = yield_of(holding("share_counts", count_row(), count_row("founder", 10)),
                       assumptions=stated(listed__founder=UNLISTED))
    assert said(outputs[YIELD], NO_RATIO, "'founder'") and numerator_shown(outputs)


def test_an_unlisted_class_with_its_ratio_enters_the_denominator():
    outputs = yield_of(holding("share_counts", count_row(), count_row("founder", 10)), assumptions=stated(
        listed__founder=UNLISTED, conversion_ratio__founder__ordinary=decimal("0.5")))
    # 760 + 10 x 0.5 x 7.60 = 798 million.
    assert outputs[MARKET_VALUE].value == D(798)
    assert outputs[YIELD].value == D("6.4285714285714285714285714285714285714")


def test_fcf_in_another_currency_than_the_market_value_withholds_the_yield_alone():
    outputs = yield_of(holding("market", price_row(currency="XXX"), provider_row()))
    assert said(outputs[YIELD], DIFFER, "XTS", "XXX")
    assert numerator_shown(outputs) and outputs[MARKET_VALUE].value == D(760)


def test_share_classes_priced_in_two_currencies_withhold_the_yield():
    outputs = yield_of(holding("share_counts", count_row(), count_row("preference", 20)),
                       adding("market", price_row("preference", "5.00", currency="XXX")),
                       assumptions=stated(listed__preference=LISTED))
    assert said(outputs[YIELD], DIFFER) and numerator_shown(outputs)


@pytest.mark.parametrize("net_income", [0, -5])
def test_a_loss_year_leaves_the_noncontrolling_share_undefined(net_income):
    outputs = yield_of(numerator(net_income=net_income, net_income_nci=0))
    assert said(outputs[YIELD], UNDEFINED, "FY2025", "zero or negative")
    assert said(outputs[SHARE], UNDEFINED) and said(outputs[PARENT_FCF], UNDEFINED)
    assert outputs[MARKET_VALUE].value == D(760)


@pytest.mark.parametrize("nci", [-4, 61])
def test_a_noncontrolling_profit_below_zero_or_above_net_income_is_outside_the_range(nci):
    outputs = yield_of(numerator(net_income_nci=nci))
    assert said(outputs[YIELD], OUTSIDE, "FY2025") and said(outputs[PARENT_FCF], OUTSIDE)


def test_a_year_that_ends_after_the_observation_date_is_incomplete():
    outputs = yield_of(numerator(label="FY2026", start=date(2026, 1, 1), end=date(2026, 12, 31)))
    assert said(outputs[YIELD], INCOMPLETE, "FY2026", "2026-12-31", "after the observation date 2026-03-31")
    assert said(outputs[PARENT_FCF], INCOMPLETE) and said(outputs[SHARE], INCOMPLETE)


def test_a_period_that_is_not_a_full_fiscal_year_by_its_label_is_incomplete():
    outputs = yield_of(numerator(label="H2-2025"))
    assert said(outputs[YIELD], INCOMPLETE, "'H2-2025'", "does not begin with FY")


def test_a_year_that_ends_on_the_observation_date_is_complete():
    outputs = yield_of(numerator(label="FY2026", start=date(2025, 4, 1), end=OBSERVED))
    assert outputs[YIELD].value == D("6.75") and outputs[PARENT_FCF].context.period_end == OBSERVED


# Reasons in combination

FOUNDER_COUNT, PREFERENCE_COUNT, BEARER_COUNT = count_row("founder", 10), count_row("preference", 20), count_row("bearer", 5)
# Each case: its words, the change of the annual FCF rows, the share counts and prices it adds, its statements.
CASES = {
    "fcf-withheld": (FCF_WITHHELD, {"fcf": None}, (), (), {}),
    "not-validated": (NOT_VALIDATED, {"validation_status": 0}, (), (), {}),
    "loss-year": (UNDEFINED, {"net_income": -5}, (), (), {}),
    "period-incomplete": (INCOMPLETE, {"label": "FY2026", "start": date(2026, 1, 1), "end": date(2026, 12, 31)},
                          (), (), {}),
    "market-value-missing": (MISSING, {}, (BEARER_COUNT,), (), {"listed__bearer": LISTED}),
    "unlisted-without-ratio": (NO_RATIO, {}, (FOUNDER_COUNT,), (), {"listed__founder": UNLISTED}),
    "currencies-differ": (DIFFER, {}, (PREFERENCE_COUNT,), (price_row("preference", "5.00", currency="XXX"),),
                          {"listed__preference": LISTED}),
}


def combined(*names, context=None):
    """The outputs of a run in which every named case holds at once; `context` adds a fault of a result row."""
    changed, counts, prices, statements = {"context": context}, [count_row()], [price_row(), provider_row()], {}
    for name in names:
        _, rows, more_counts, more_prices, said_of_classes = CASES[name]
        changed |= rows
        counts += more_counts
        prices += more_prices
        statements |= said_of_classes
    return yield_of(numerator(**changed), holding("share_counts", *counts), holding("market", *prices),
                    assumptions=stated(**statements))


@pytest.mark.parametrize("name", CASES, ids=list(CASES))
def test_each_reason_is_returned_alone(name):
    assert said(combined(name)[YIELD], CASES[name][0])


@pytest.mark.parametrize("pair", list(combinations(CASES, 2)), ids="+".join)
def test_two_reasons_are_both_returned(pair):
    outputs = combined(*pair)
    assert said(outputs[YIELD], *(CASES[name][0] for name in pair))
    # A reason of the market side alone leaves parent FCF shown, and one of the numerator the market value.
    numerator_sound = all(not CASES[name][1] or name == "not-validated" for name in pair)
    market_sound = all(not CASES[name][2] for name in pair)
    assert (outputs[PARENT_FCF].status != "withheld") == numerator_sound
    assert (outputs[MARKET_VALUE].status != "withheld") == market_sound


def test_every_reason_that_applies_is_returned_at_once():
    outputs = combined(*CASES)
    assert said(outputs[YIELD], *(words for words, *_ in CASES.values()))
    # Each side keeps to its own reasons: the market value says nothing of FCF and parent FCF nothing of prices.
    assert said(outputs[MARKET_VALUE], MISSING, NO_RATIO, DIFFER)
    assert said(outputs[PARENT_FCF], FCF_WITHHELD, UNDEFINED, INCOMPLETE)


def test_a_nonpositive_market_value_combines_with_the_reasons_of_the_numerator():
    outputs = yield_of(numerator(validation_status=0, net_income_nci=-4), holding("share_counts", count_row(value=0)))
    assert said(outputs[YIELD], NOT_VALIDATED, OUTSIDE, NONPOSITIVE)


def test_a_market_value_in_another_currency_combines_with_a_year_that_is_not_validated():
    outputs = yield_of(numerator(validation_status=0), holding("market", price_row(currency="XXX"), provider_row()))
    assert said(outputs[YIELD], NOT_VALIDATED, DIFFER) and numerator_shown(outputs)


# A fault of the FCF row, or a withheld noncontrolling profit, hides no reason of the share

FCF_ROW_FAULTS = {
    "basis": ({"fcf": {"basis": "before_interest"}}, "before_interest"),
    "currency": ({"fcf": {"currency": "XXX"}}, DIFFER),
    "no-flow": ({"fcf": {"quantity": "stock", "period_start": None}}, "Line 'fcf'"),
}


@pytest.mark.parametrize("fault", FCF_ROW_FAULTS, ids=list(FCF_ROW_FAULTS))
def test_a_fault_of_the_fcf_row_hides_neither_a_loss_year_nor_a_share_outside_the_range(fault):
    context, named = FCF_ROW_FAULTS[fault]
    assert said(combined("loss-year", context=context)[YIELD], UNDEFINED, named)
    assert said(yield_of(numerator(net_income_nci=-4, context=context))[YIELD], OUTSIDE, named)


@pytest.mark.parametrize("fault", FCF_ROW_FAULTS, ids=list(FCF_ROW_FAULTS))
@pytest.mark.parametrize("other", ["not-validated", "period-incomplete", "market-value-missing", "unlisted-without-ratio"])
def test_a_loss_year_beside_a_fault_of_the_fcf_row_combines_with_the_other_reasons(fault, other):
    context, named = FCF_ROW_FAULTS[fault]
    assert said(combined("loss-year", other, context=context)[YIELD], UNDEFINED, CASES[other][0], named)


@pytest.mark.parametrize("changed", [{"without": ("net_income_nci",)}, {"net_income_nci": None}], ids=["missing", "null"])
def test_a_loss_year_is_returned_beside_a_withheld_noncontrolling_profit(changed):
    outputs = yield_of(numerator(net_income=-5, **changed))
    assert said(outputs[YIELD], FCF_WITHHELD, UNDEFINED) and said(outputs[PARENT_FCF], FCF_WITHHELD, UNDEFINED)


def test_the_range_of_the_share_is_not_judged_across_two_currencies_or_intervals():
    for fields in ({"currency": "XXX"}, {"period_start": date(2025, 7, 1)}):
        outputs = yield_of(numerator(net_income_nci=-4, context={"net_income_nci": fields}))
        # The fault already returned says why nothing is compared.
        assert withheld_for(outputs[YIELD]) and OUTSIDE not in outputs[YIELD].reason


# The currency of FCF against every closing price that can value a class (decision 88)


def test_fcf_in_another_currency_than_the_price_is_returned_beside_a_class_that_cannot_be_valued():
    outputs = yield_of(holding("share_counts", count_row(), count_row("founder", 10)),
                       holding("market", price_row(currency="XXX"), provider_row()),
                       assumptions=stated(listed__founder=UNLISTED))
    # No market value is built, and the price that was read is still in another currency than FCF.
    assert said(outputs[YIELD], NO_RATIO, DIFFER, "XTS", "XXX") and numerator_shown(outputs)


def test_a_withheld_fcf_row_that_states_its_currency_is_still_compared_with_the_price():
    outputs = yield_of(numerator(fcf=None), holding("market", price_row(currency="XXX"), provider_row()))
    assert said(outputs[YIELD], FCF_WITHHELD, DIFFER, "XTS", "XXX")
    assert said(outputs[PARENT_FCF], FCF_WITHHELD)


def test_one_price_among_several_in_another_currency_than_fcf_is_named():
    outputs = yield_of(holding("share_counts", count_row(), count_row("preference", 20)),
                       holding("market", price_row(currency="XXX"), price_row("preference", "5.00", currency="XXX")),
                       assumptions=stated(listed__preference=LISTED))
    # The classes agree with each other, so a market value is built; it is not in the currency of FCF.
    assert outputs[MARKET_VALUE].context.currency == "XXX" and said(outputs[YIELD], DIFFER, "XTS", "XXX")


def test_a_price_row_of_an_unlisted_class_values_nothing_and_withholds_no_yield():
    outputs = yield_of(holding("share_counts", count_row(), count_row("founder", 10)),
                       holding("market", price_row(), price_row("founder", "5.00", currency="XXX"), provider_row()),
                       assumptions=stated(listed__founder=UNLISTED, conversion_ratio__founder__ordinary=decimal("0.5")))
    # The founder shares are valued at half the ordinary price: 100 x 7.60 + 10 x 0.5 x 7.60 = 798 in XTS,
    # the currency of FCF.
    assert outputs[MARKET_VALUE].value == D(798) and outputs[MARKET_VALUE].context.currency == "XTS"
    assert numerator_shown(outputs) and outputs[YIELD].value == D("6.4285714285714285714285714285714285714")


def test_every_other_currency_among_the_prices_is_named():
    outputs = yield_of(holding("share_counts", count_row(), count_row("preference", 20)),
                       holding("market", price_row(currency="XXX"), price_row("preference", "5.00", currency="YYY")),
                       assumptions=stated(listed__preference=LISTED))
    assert said(outputs[YIELD], DIFFER, "FCF is stated in XTS and a closing price that was read in XXX, YYY")


@pytest.mark.parametrize("line", ["net_income", "net_income_nci"])
def test_a_line_that_is_no_flow_in_a_currency_gives_no_reason_of_the_share(line):
    changed = {"net_income": -5} if line == "net_income" else {"net_income_nci": -4}
    outputs = yield_of(numerator(context={line: {"quantity": "stock"}}, **changed))
    assert said(outputs[YIELD], f"Line '{line}'") and said(outputs[PARENT_FCF], f"Line '{line}'")


# Every design phrase survives the length of a reason (decision 89)

LONG = "line 'capex_ppe' is missing " + "x" * 3962
PARENT_RUN = "(shortened; the full reason is in the parent run)"


def long_rows(reasons, **changed):
    """The year's rows with the withheld reason of each named line replaced."""
    return [row | ({"withheld_reason": reasons[row["metric_id"].rpartition(".")[2]]}
                   if row["value"] is None and row["metric_id"].rpartition(".")[2] in reasons else {})
            for row in results(**changed)]


@pytest.mark.parametrize(("changed", "share_words"), [({"net_income": -5}, UNDEFINED), ({"net_income_nci": -4}, OUTSIDE)],
                         ids=["loss-year", "outside"])
def test_a_long_parent_reason_crowds_out_no_reason_of_the_share_the_period_or_the_market_value(changed, share_words):
    rows = long_rows({"fcf": LONG}, fcf=None, validation_status=0, label="FY2026", start=date(2026, 1, 1),
                     end=date(2026, 12, 31), **changed)
    outputs = yield_of(numerator(rows), holding("share_counts", count_row(value=0)))
    reason = outputs[YIELD].reason
    assert len(reason) <= 4096 and PARENT_RUN in reason
    assert said(outputs[YIELD], FCF_WITHHELD, NOT_VALIDATED, share_words, INCOMPLETE, NONPOSITIVE)
    # The reasons that carry no parent reason are short and stay whole.
    assert "and a yield needs a positive denominator" in reason and "after the observation date" in reason
    assert reason.count("(shortened") == 1


def test_two_long_parent_reasons_are_both_shortened_and_both_say_where_the_full_reason_is():
    status_reason = "the report check failed " + "y" * 3990
    rows = long_rows({"fcf": LONG, "validation_status": status_reason}, fcf=None, validation_status=None)
    reason = yield_of(numerator(rows))[YIELD].reason
    assert len(reason) <= 4096 and said(yield_of(numerator(rows))[YIELD], FCF_WITHHELD, NOT_VALIDATED)
    assert reason.count(PARENT_RUN) == 2 and "the report check failed" in reason and "line 'capex_ppe' is missing" in reason
    # A shortened reason keeps at least 160 characters before its note.
    assert all(len(part) >= 160 + len(PARENT_RUN) for part in reason.split("; ") if PARENT_RUN in part)


def test_a_long_parent_reason_is_shortened_so_that_every_phrase_is_returned():
    long_reason = "line 'capex_ppe' is missing " + "x" * 3962
    rows = [row | ({"withheld_reason": long_reason} if row["value"] is None else {})
            for row in results(fcf=None, validation_status=0)]
    outputs = yield_of(numerator(rows), holding("market", provider_row()))
    reason = outputs[YIELD].reason
    assert len(long_reason) == 3990 and len(reason) <= 4096
    assert said(outputs[YIELD], FCF_WITHHELD, NOT_VALIDATED, MISSING, "line 'capex_ppe' is missing")
    assert "the full reason is in the parent run" in reason
    # Parent FCF alone has room for less than the whole of it as well, and says so.
    assert said(outputs[PARENT_FCF], FCF_WITHHELD) and len(outputs[PARENT_FCF].reason) <= 4096


def test_many_reasons_of_the_market_side_crowd_out_no_phrase():
    names = [f"class{number:03d}" for number in range(200)]
    statements = {f"listed__{name}": LISTED for name in names} | {"listed__founder": UNLISTED}
    outputs = yield_of(numerator(validation_status=0, net_income=-5, label="FY2026", start=date(2026, 1, 1),
                                 end=date(2026, 12, 31)),
                       holding("share_counts", *(count_row(name, 1) for name in names), count_row("founder", 10)),
                       adding("market", price_row("zeta", "5.00", currency="XXX")),
                       assumptions=stated(**statements))
    reason = outputs[YIELD].reason
    assert len(reason) <= 4096 and " more" in reason
    # The unlisted class and the other currency come after two hundred classes without a price.
    assert said(outputs[YIELD], UNDEFINED, INCOMPLETE, NOT_VALIDATED, MISSING, NO_RATIO, DIFFER)
    assert said(outputs[MARKET_VALUE], MISSING, NO_RATIO) and len(outputs[MARKET_VALUE].reason) <= 4096


# Which fiscal year is read


def test_a_year_that_ends_on_the_observation_date_is_read_before_an_earlier_completed_year():
    latest = results(label="FY2026", start=date(2025, 4, 1), end=OBSERVED, tag=".latest", fcf=108)
    outputs = yield_of(numerator(results(), latest))
    assert outputs[PARENT_FCF].context.fiscal_period == "FY2026" and outputs[PARENT_FCF].value == D("102.6")


def test_of_two_completed_years_the_later_is_read():
    outputs = yield_of(numerator(results(FY2024), results()))
    assert outputs[PARENT_FCF].context.fiscal_period == "FY2025" and outputs[YIELD].value == D("6.75")
    # FY2024 alone: FCF 59, net income 57 of which 1 is attributable to noncontrolling interests.
    earlier = yield_of(numerator(results(FY2024)))
    assert earlier[PARENT_FCF].context.fiscal_period == "FY2024"
    assert earlier[PARENT_FCF].context.period_end == date(2024, 12, 31)
    assert earlier[PARENT_FCF].value != D("51.3") and earlier[YIELD].status == "unverified"


def test_a_projected_year_in_the_table_is_passed_over_for_the_latest_completed_year():
    projected = results(FY2026, outputs=("fcf", "net_income"))
    outputs = yield_of(numerator(results(), projected))
    assert outputs[YIELD].value == D("6.75")
    assert outputs[PARENT_FCF].context.fiscal_period == "FY2025"
    assert outputs[PARENT_FCF].context.period_end == date(2025, 12, 31)


def test_an_interim_period_in_the_table_is_passed_over_for_the_latest_completed_year():
    interim = results(label="H1-2026", start=date(2026, 1, 1), end=date(2026, 3, 31), tag=".interim", fcf=20)
    outputs = yield_of(numerator(results(), interim))
    assert outputs[YIELD].value == D("6.75") and outputs[PARENT_FCF].context.fiscal_period == "FY2025"


def test_the_latest_completed_year_is_not_passed_over_when_its_fcf_is_withheld():
    outputs = yield_of(numerator(results(FY2024), results(fcf=None)))
    # An older year never stands in for the latest one.
    assert said(outputs[YIELD], FCF_WITHHELD, "FY2025") and "FY2024" not in outputs[YIELD].reason


def test_only_a_projected_year_in_the_table_is_incomplete_and_named():
    outputs = yield_of(numerator(results(FY2026, outputs=("fcf", "net_income"))))
    assert withheld_for(outputs[YIELD], INCOMPLETE, "FY2026", "2026-12-31")
    assert withheld_for(outputs[PARENT_FCF], INCOMPLETE)


def test_the_fiscal_year_is_read_from_the_context_and_never_from_the_observation_date():
    rows = [row | {"observation_date": date(2026, 3, 31)} for row in results()]
    outputs = yield_of(numerator(rows))
    assert outputs[YIELD].value == D("6.75") and outputs[PARENT_FCF].context.period_end == date(2025, 12, 31)


def test_two_periods_that_end_on_one_date_are_not_ordered_by_the_method():
    # The table key holds the observation date, which the method does not read; it keeps the two versions apart.
    again = [row | {"observation_date": date(2025, 12, 30)} for row in results(label="FY2025A", tag=".again")]
    outputs = yield_of(numerator(results(), again))
    assert withheld_for(outputs[YIELD], "FY2025", "FY2025A", "2025-12-31") and withheld_for(outputs[PARENT_FCF])


# Rows the numerator does not read


def test_results_of_another_listing_are_not_read_and_withhold_the_yield():
    rows = [row | {"entity_id": "OTHER.TEST"} for row in results()]
    outputs = yield_of(numerator(rows))
    assert withheld_for(outputs[YIELD], "listing other than the snapshot's own", "OTHER.TEST")
    assert withheld_for(outputs[PARENT_FCF], "OTHER.TEST") and outputs[MARKET_VALUE].value == D(760)


def test_one_result_of_another_listing_beside_the_own_rows_withholds_the_numerator():
    foreign = [row | {"entity_id": "OTHER.TEST", "record_id": row["record_id"] + ".other"}
               for row in results(FY2024)]
    outputs = yield_of(numerator(results(), foreign))
    assert withheld_for(outputs[YIELD], "OTHER.TEST") and withheld_for(outputs[SHARE], "OTHER.TEST")


def test_results_under_the_issuer_identifier_are_not_the_listings_rows():
    # The annual FCF rows belong to the listing; the issuer filter of the market rows does not apply to them.
    rows = [row | {"entity_id": IDENTITY.entity_id} for row in results()]
    assert withheld_for(yield_of(numerator(rows))[YIELD], "listing other than the snapshot's own")


def test_a_result_the_yield_does_not_read_withholds_the_numerator_and_is_named():
    extra = results(outputs=("fcf_after_stock_compensation_cost",))
    outputs = yield_of(numerator(results(), extra))
    assert withheld_for(outputs[YIELD], "issuer_annual_fcf.fcf_after_stock_compensation_cost", "does not read")
    assert withheld_for(outputs[PARENT_FCF], "does not read")


def test_a_result_that_is_not_house_verified_is_not_read_and_is_named():
    rows = [row | ({"category": "raw", "capture": "provider_api"} if row["metric_id"].endswith(".fcf") else {})
            for row in results()]
    outputs = yield_of(numerator(rows))
    assert withheld_for(outputs[YIELD], "'issuer_annual_fcf.fcf'", "not a result of the annual FCF method")
    assert withheld_for(outputs[PARENT_FCF], "not a result of the annual FCF method")


def test_a_result_without_a_fiscal_period_beside_the_years_rows_withholds_the_numerator():
    stray = [row | {"context": row["context"] | {"fiscal_period": None}, "record_id": row["record_id"] + ".stray",
                    "observation_date": date(2025, 12, 30)} for row in results(outputs=("fcf",))]
    outputs = yield_of(numerator(results(), stray))
    assert withheld_for(outputs[YIELD], "states no fiscal period")
    assert withheld_for(outputs[PARENT_FCF], "states no fiscal period")


def test_two_rows_of_one_line_in_the_year_withhold_the_numerator():
    again = [row | {"published_at": "2026-02-01T00:00:00Z"} for row in results(outputs=("fcf",), tag=".again", fcf=99)]
    outputs = yield_of(numerator(results(), again))
    assert withheld_for(outputs[YIELD], "2 rows of 'fcf'", "FY2025") and withheld_for(outputs[PARENT_FCF])


def test_fcf_that_is_not_after_interest_is_never_paired_with_the_equity_market_value():
    outputs = yield_of(numerator(context={"fcf": {"basis": "before_interest"}}))
    assert withheld_for(outputs[YIELD], "before_interest", "after interest")
    assert withheld_for(outputs[PARENT_FCF], "before_interest")


def test_results_in_two_currencies_withhold_the_numerator():
    outputs = yield_of(numerator(context={"net_income": {"currency": "XXX"}}))
    assert withheld_for(outputs[YIELD], DIFFER, "XTS", "XXX") and withheld_for(outputs[PARENT_FCF], DIFFER)


@pytest.mark.parametrize("fields", [
    {"unit": "shares", "currency": None}, {"period_start": date(2025, 7, 1)},
    {"quantity": "stock", "period_start": None},
], ids=["no-currency", "another-interval", "a-stock"])
def test_a_result_that_is_no_amount_over_the_fiscal_year_withholds_the_numerator(fields):
    outputs = yield_of(numerator(context={"net_income_nci": fields}))
    assert withheld_for(outputs[YIELD], "'net_income_nci'", "FY2025") and withheld_for(outputs[PARENT_FCF])


# Units, scale and precision


def test_fcf_at_another_scale_than_the_market_value_is_brought_to_single_units():
    # 54,000 thousand is the example's 54 million: the yield is unchanged and parent FCF keeps its scale.
    scaled = {line: {"scale": 3} for line in ("fcf", "net_income", "net_income_nci")}
    outputs = yield_of(numerator(context=scaled, fcf=54_000, net_income=60_000, net_income_nci=3_000))
    assert (outputs[PARENT_FCF].value, outputs[PARENT_FCF].context.scale) == (D(51_300), 3)
    assert outputs[YIELD].value == D("6.75") and outputs[MARKET_VALUE].context.scale == 6


def test_net_income_and_its_noncontrolling_part_at_different_scales_give_the_same_share():
    outputs = yield_of(numerator(context={"net_income_nci": {"scale": 3}}, net_income_nci=3_000))
    assert numerator_shown(outputs) and outputs[YIELD].value == D("6.75")


def test_a_quotient_is_stated_at_38_significant_digits():
    outputs = yield_of(numerator(net_income=7, net_income_nci=1, fcf=1))
    # 6 / 7 of 1 does not terminate.
    assert outputs[SHARE].value == D("0.85714285714285714285714285714285714286")
    assert outputs[PARENT_FCF].value == outputs[SHARE].value
    # 100 x the shown parent FCF / 760, so a reader reproduces the yield from the shown figures.
    assert outputs[YIELD].value == D("0.11278195488721804511278195488721804511")
    assert all(len(outputs[name].value.as_tuple().digits) == 38 for name in (SHARE, PARENT_FCF, YIELD))


def test_parent_fcf_is_built_from_the_rows_and_not_from_the_rounded_share():
    # 1/3 rounds down at 38 digits. Times 3 the rounded share gives 0.99...9 with 38 nines; the rows give 1.
    outputs = yield_of(numerator(fcf=3, net_income=3, net_income_nci=2))
    assert outputs[SHARE].value == D("0." + "3" * 38)
    assert outputs[PARENT_FCF].value == D(1)


# The bounds of the share are judged exactly, not at the 28 digits of the default decimal context

ONE_29 = "1.0000000000000000000000000000"  # one, written with 29 digits


def test_a_noncontrolling_profit_above_net_income_by_one_part_in_1e29_is_outside_the_range():
    # The exact share is -1E-29. Rounded to 28 digits the two figures are equal and the share would read as zero.
    outputs = yield_of(numerator(net_income=ONE_29, net_income_nci="1.00000000000000000000000000001"))
    assert said(outputs[YIELD], OUTSIDE) and said(outputs[PARENT_FCF], OUTSIDE) and said(outputs[SHARE], OUTSIDE)


def test_a_noncontrolling_profit_below_zero_by_one_part_in_1e29_is_outside_the_range():
    # The exact share is 1 + 1E-29, above one.
    outputs = yield_of(numerator(net_income=1, net_income_nci="-0.00000000000000000000000000001"))
    assert said(outputs[YIELD], OUTSIDE) and said(outputs[PARENT_FCF], OUTSIDE)
    with_many_digits = yield_of(numerator(net_income=ONE_29 + "1", net_income_nci="-0." + "0" * 37 + "1"))
    assert said(with_many_digits[YIELD], OUTSIDE)


@pytest.mark.parametrize(("nci", "share", "parent_fcf"), [
    (ONE_29, "0", "0"), ("0." + "0" * 28, "1", "54"), ("0", "1", "54"),
], ids=["share-zero", "share-one-many-digits", "share-one"])
def test_a_share_exactly_at_zero_or_one_is_still_shown_with_many_digit_inputs(nci, share, parent_fcf):
    outputs = yield_of(numerator(net_income=ONE_29, net_income_nci=nci))
    assert (outputs[SHARE].value, outputs[PARENT_FCF].value) == (D(share), D(parent_fcf))
    assert outputs[YIELD].status == "unverified"


def test_38_digit_figures_one_unit_apart_are_judged_exactly_at_any_scale():
    income, above = "1" + "0" * 37, "1" + "0" * 36 + "1"  # 1E+37 and 1E+37 + 1
    assert said(yield_of(numerator(net_income=income, net_income_nci=above))[YIELD], OUTSIDE)
    inside = yield_of(numerator(net_income=above, net_income_nci=income))
    # One unit in 1E+37 + 1 belongs to the parent: a share of 1E-37, small and inside the range.
    assert inside[SHARE].value == D("1E-37")
    assert inside[YIELD].status == "unverified"
    # The same two figures at scales 18 apart: 1E+37 million-trillionths against 1E+19 + 1E-18 single units.
    scaled = yield_of(numerator(net_income=income, net_income_nci="10000000000000000000.000000000000000001",
                                context={"net_income": {"scale": -18}, "net_income_nci": {"scale": 0}}))
    assert said(scaled[YIELD], OUTSIDE)


def test_a_net_income_of_one_part_in_1e38_is_no_loss_year():
    outputs = yield_of(numerator(net_income="0." + "0" * 37 + "1", net_income_nci=0,
                                 context={"net_income": {"scale": -18}}))
    assert outputs[SHARE].value == D(1) and UNDEFINED not in (outputs[YIELD].reason or "")


def test_many_digit_figures_divide_without_a_float():
    fcf, income, nci = "12345678901234567890.123456789", "98765432109876543210.987654321", "1234567890.123456789"
    outputs = yield_of(numerator(fcf=fcf, net_income=income, net_income_nci=nci))
    stated = Context(prec=38)  # a result states 38 significant digits
    with localcontext(Context(prec=120)):
        share = (D(income) - D(nci)) / D(income)
        parent_fcf = stated.create_decimal(D(fcf) * (D(income) - D(nci)) / D(income))
        expected = stated.create_decimal(100 * parent_fcf / 760)
    assert outputs[SHARE].value == stated.create_decimal(share)
    assert (outputs[PARENT_FCF].value, outputs[YIELD].value) == (parent_fcf, expected)
    assert all(type(outputs[name].value) is D for name in (SHARE, PARENT_FCF, YIELD))


def test_a_yield_too_small_to_state_is_withheld_alone_and_nothing_is_rounded_to_zero():
    tiny = {line: {"scale": -18} for line in ("fcf", "net_income", "net_income_nci")}
    outputs = yield_of(numerator(context=tiny, fcf="0.00000000000000000001"),
                       holding("share_counts", count_row(value=10**12, scale=18)))
    assert outputs[PARENT_FCF].status == "unverified" and outputs[MARKET_VALUE].status == "unverified"
    assert withheld_for(outputs[YIELD], f"Output '{YIELD}'", "cannot be stated exactly")


def test_a_parent_fcf_the_result_cannot_state_is_withheld_with_the_yield_and_the_share_stays_shown():
    tiny = {"fcf": {"scale": -18}}
    outputs = yield_of(numerator(context=tiny, fcf="0." + "0" * 37 + "1", net_income=7, net_income_nci=1))
    assert outputs[SHARE].status == "unverified"
    assert withheld_for(outputs[PARENT_FCF], f"Output '{PARENT_FCF}'", "cannot be stated exactly")
    assert withheld_for(outputs[YIELD], f"'{PARENT_FCF}'")


# Independence of row order and of the identifiers


def test_the_result_does_not_depend_on_the_order_of_the_rows():
    changes = (numerator(results(FY2024), results()),)

    def reverse(by_table):
        for table in by_table.values():
            table["rows"] = list(reversed(table["rows"]))
    first, second = run_of(snapshot_of(*changes)), run_of(snapshot_of(*changes, reverse))
    assert outputs_of(first)[YIELD].value == D("6.75")
    assert second.outputs == first.outputs and second.trace == first.trace


def test_reasons_do_not_depend_on_the_order_of_the_rows():
    def reverse(by_table):
        for table in by_table.values():
            table["rows"] = list(reversed(table["rows"]))
    change = numerator(fcf=None, net_income=None, validation_status=0)
    first, second = yield_of(change), yield_of(change, reverse)
    assert first == second and said(first[YIELD], FCF_WITHHELD, NOT_VALIDATED)


def test_another_issuer_and_listing_change_nothing_but_the_identifiers(example):
    other = tables.Identity(bundle_id="bundle-other", frozen_at=IDENTITY.frozen_at, cutoff=IDENTITY.cutoff,
                            entity_id="SYNTHETIC-ISSUER-B", listing_id="SYNB.TEST")
    run = run_of(snapshot_of(identity=other))
    assert run.outputs == example.outputs
    # A predecessor record ID is a hash that covers the listing, so only the cited record IDs differ.
    assert [entry.model_copy(update={"source_record_ids": ()}) for entry in run.trace] == [
        entry.model_copy(update={"source_record_ids": ()}) for entry in example.trace]


def test_another_identity_withholds_with_the_same_reasons():
    other = tables.Identity(bundle_id="bundle-other", frozen_at=IDENTITY.frozen_at, cutoff=IDENTITY.cutoff,
                            entity_id="SYNTHETIC-ISSUER-B", listing_id="SYNB.TEST")

    def lose(by_table):
        for row in by_table["annual_fcf"]["rows"]:
            if row["metric_id"] == PARENT + "net_income":
                row["value"] = D(-5)
    first = run_of(snapshot_of(lose, holding("market")))
    second = run_of(snapshot_of(lose, holding("market"), identity=other))
    assert first.outputs == second.outputs and said(outputs_of(first)[YIELD], UNDEFINED, MISSING)


UNREAD = ("da_ppe", "capex_ppe", "owc_change", "derived_operating_cash_flow", "lease_principal",
          "fcf_after_stock_compensation_cost")


def test_the_order_of_the_reasons_does_not_depend_on_the_identifiers():
    other = tables.Identity(bundle_id="bundle-other", frozen_at=IDENTITY.frozen_at, cutoff=IDENTITY.cutoff,
                            entity_id="SYNTHETIC-ISSUER-B", listing_id="SYNB.TEST")
    reasons = []
    for identity in (IDENTITY, other):
        # A predecessor record ID is a hash that covers the listing, so record order differs between the two.
        rows = [*results(identity=identity), *results(identity=identity, outputs=UNREAD)]
        run = run_of(snapshot_of(numerator(rows), identity=identity))
        reasons.append(outputs_of(run)[YIELD].reason)
    assert reasons[0] == reasons[1] and reasons[0].count("does not read") == len(UNREAD)
    named = [reasons[0].index(f"issuer_annual_fcf.{line}'") for line in sorted(UNREAD)]
    assert named == sorted(named)


# No snapshot content raises


def _without_period(*names):
    return [row | {"context": row["context"] | dict.fromkeys(names)} for row in results()]


HOSTILE = {
    "no-fiscal-period": numerator(_without_period("fiscal_period")),
    "no-period-end": numerator([row | {"context": row["context"] | {
        "period_start": None, "period_end": None, "quantity": "unknown"}} for row in results()]),
    "status-without-a-period": numerator([row | {"context": {"unit": "code"}} if row["metric_id"].endswith(
        "validation_status") else row for row in results()]),
    "lines-of-another-method": numerator([row | {"metric_id": row["metric_id"].replace(
        "issuer_annual_fcf", "issuer_fcf_valuation")} for row in results()]),
    "only-a-status": numerator(outputs=("validation_status",)),
    "null-net-income": numerator(net_income=None),
    "everything-null": numerator(fcf=None, net_income=None, net_income_nci=None, validation_status=None),
    "a-yield-too-large-to-state": numerator(context={"fcf": {"scale": 18}}, fcf="9" * 38),
    "income-below-its-noncontrolling-part": numerator(context={"net_income": {"scale": -18}},
                                                      net_income="0." + "0" * 37 + "1", net_income_nci=1),
    "scales-far-apart": numerator(context={"fcf": {"scale": 18}, "net_income": {"scale": -18}},
                                  fcf="9" * 38, net_income="0." + "0" * 37 + "3", net_income_nci=0),
}


@pytest.mark.parametrize("case", HOSTILE, ids=list(HOSTILE))
def test_annual_fcf_rows_the_method_cannot_use_withhold_the_yield_and_raise_nothing(case):
    outputs = yield_of(HOSTILE[case])
    assert set(outputs) == {*MARKET_OUTPUTS, SHARE, PARENT_FCF, YIELD}
    assert withheld_for(outputs[YIELD]) and outputs[YIELD].reason.strip()
    assert len(outputs[YIELD].reason) <= 4096
    assert outputs[MARKET_VALUE].value == D(760)


def test_a_long_list_of_reasons_stays_within_the_length_of_a_reason():
    names = [f"class{number:03d}" for number in range(200)]
    outputs = yield_of(numerator(fcf=None, validation_status=0),
                       holding("share_counts", *(count_row(name, 1) for name in names)),
                       assumptions=stated(**{f"listed__{name}": LISTED for name in names}))
    reason = outputs[YIELD].reason
    # The reasons of the numerator come first, so the market side's many reasons never crowd them out.
    assert len(reason) <= 4096 and " more" in reason and FCF_WITHHELD in reason and NOT_VALIDATED in reason


# The modules


def test_the_numerator_module_imports_neither_another_method_nor_the_verification_package():
    tree = ast.parse(Path(method_module.__file__).with_name("equity_fcf_yield_numerator.py").read_text(encoding="utf-8"))
    imported = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            imported += [f"{'.' * node.level}{node.module or ''}.{alias.name}" for alias in node.names]
    assert imported, "the module imports its contracts"
    # The annual FCF results arrive as rows; the method that calculated them is never called.
    banned = ("verification", "anchor_file", "annual_fcf", "report_", "fcf_valuation", "fixture_sum", "factors")
    assert not [name for name in imported if any(word in name for word in banned)]
    # The reading does not depend on the arithmetic or on how figures are stated.
    assert not [name for name in imported if name.startswith((".equity_fcf_yield.", ".equity_fcf_yield_outputs."))]


# The cutting preference of the reason joiner (decision 89), judged on the joiner itself.

def test_one_long_reason_without_a_design_phrase_is_shortened_and_not_left_out():
    reason = join_reasons(("Market rows of an issuer other than the snapshot's own are not read: " + "r" * 5000,))
    assert reason.startswith("Market rows of an issuer") and reason.endswith(" ... (shortened)") and len(reason) <= 4096


def test_of_two_reasons_under_one_phrase_the_first_is_the_one_always_kept():
    reason = join_reasons(("market value missing: first " + "x" * 3000, "market value missing: second " + "y" * 3000))
    assert "first" in reason and "second" not in reason and reason.endswith("; and 1 more")


def test_a_carried_parent_reason_is_shortened_before_a_longer_reason_of_the_market_side():
    market = "market value missing: " + "m" * 3500
    reason = join_reasons(("FCF withheld: the annual FCF method withholds 'fcf' of FY2025: " + "p" * 3000, market))
    assert market in reason and reason.count(PARENT_RUN) == 1 and reason.count("(shortened") == 1
    assert len(reason) <= 4096


def test_of_two_carried_reasons_the_longer_is_shortened_first():
    withheld = "FCF withheld: the annual FCF method withholds 'fcf' of FY2025: " + "p" * 1000
    reason = join_reasons((withheld, "year not validated: the validation status of FY2025 is null: " + "s" * 3500))
    assert withheld in reason and reason.count(PARENT_RUN) == 1 and "year not validated" in reason
