"""`issuer_equity_fcf_yield@1` builds the equity market value from price and anchored shares.

The equity market value is the closing price on the observation date times the shares
outstanding anchored from the issuer's latest report, per share class, summed over the
classes. A listed class is valued at its own closing price. An unlisted class is valued
at a supplied conversion ratio times the price of a listed class, and without the ratio
the market value is withheld with that reason. The provider's market capitalization is
only compared with the house figure and never enters it. The share counts keep the
balance date and the report they were typed from, so a reader sees that later buybacks
or issuance are not reflected.

These tests run the method through the installed lifecycle on the builder's yield
snapshot and check the example (7.60 x 100 million shares = 760 million), two listed
classes, an unlisted class with and without its ratio, exact arithmetic across scales,
every case in which the market value is withheld, and the provider comparison. A share
class name holds no dot (decision 97): a class named with a dot is refused wherever
it is named, in a share count, a price, a listed statement or a ratio name.

No independent reference is bound here, so a calculated output is "unverified": the word
"verified" belongs to the recalculation. "Validated" is a fiscal year's status and is not
judged here at all.

Tables come from the shared builder under `.kiro/specs/equity-analysis-storybook/input-mapping.md`.
"""

import ast
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal as D
from decimal import localcontext
from pathlib import Path

import pytest
import qopenbb_data.modeling.models.issuer.equity_fcf_yield as method_module
from fixtures import issuer_example_data as data
from fixtures import issuer_example_tables as tables
from qopenbb_data.modeling.contracts.inputs import AssumptionSet
from qopenbb_data.modeling.contracts.v2 import InputSnapshotV2, ModelRunV2, OutputResultV2
from qopenbb_data.modeling.contracts.v2.results import OutputContext
from qopenbb_data.modeling.models.issuer.equity_fcf_yield import EquityFcfYield
from qopenbb_data.modeling.models.protocol_v2 import CandidateResultV2
from qopenbb_data.modeling.validation.lifecycle import evaluate_run

IDENTITY = tables.EXAMPLE_IDENTITY
LAST = data.ACTUAL_YEARS[-1]
OBSERVED = IDENTITY.cutoff.observation_date
LATEST_REPORT = "annual.2025-12-31"
MARKET_VALUE, NOTE = "equity_market_value", "share_count_note"
DIFFERENCE = "provider_market_capitalization_difference"
MARKET_OUTPUTS = (MARKET_VALUE, NOTE, DIFFERENCE)
ORDINARY = data.SHARE_CLASS
MISSING, NO_RATIO = "market value missing", "unlisted share class without a conversion ratio"
NONPOSITIVE = "market value nonpositive"
REQUIRED_WITHHELD = "A required output was withheld"


# Variants of the builder's snapshot and assumptions, each rebuilt through the contract.


def count_row(share_class=ORDINARY, value=100, *, scale=6, report=LATEST_REPORT, as_of=date(2025, 12, 31),
              published=None, **fields):
    """A share-count anchor row in the builder's shape, for another class, report, balance date or scale."""
    (row,) = (item.model_dump() for item in tables.share_count_rows(IDENTITY, LAST))
    metric = f"shares_outstanding.{share_class}@{report}"
    row["context"] |= {"scale": scale, "period_end": as_of, "frequency": report.partition(".")[0]}
    stamp = None if published is None else datetime.combine(published, datetime.min.time(), tzinfo=UTC)
    return row | {"metric_id": metric, "record_id": f"anchor.{metric}.{as_of.isoformat()}", "value": D(str(value)),
                  "observation_date": as_of, "source_record_id": report, "published_at": stamp} | fields


def price_row(share_class=ORDINARY, value="7.60", *, currency=data.CURRENCY, observed=OBSERVED, scale=0, **fields):
    """A closing-price row in the builder's shape, for another class, price, currency or date."""
    row = next(item.model_dump() for item in tables.market_rows(IDENTITY) if item.metric_id.startswith("closing_price."))
    metric = f"closing_price.{share_class}"
    row["context"] |= {"currency": currency, "period_end": observed, "scale": scale}
    return row | {"metric_id": metric, "record_id": f"market.{metric}.{observed.isoformat()}",
                  "value": D(str(value)), "observation_date": observed} | fields


def provider_row(value=765, **context):
    row = next(item.model_dump() for item in tables.market_rows(IDENTITY)
               if item.metric_id == "provider_market_capitalization")
    row["context"] |= context
    return row | {"value": D(str(value))}


def holding(table_id, *rows):
    """Replace the rows of one table."""
    def change(by_table):
        by_table[table_id]["rows"] = sorted(rows, key=lambda row: row["record_id"])
    return change


def adding(table_id, *rows):
    def change(by_table):
        table = by_table[table_id]
        table["rows"] = sorted([*table["rows"], *rows], key=lambda row: row["record_id"])
    return change


def snapshot_of(*changes, identity=IDENTITY):
    document = tables.yield_snapshot(identity).model_dump()
    by_table = {table["table_id"]: table for table in document["tables"]}
    for change in changes:
        change(by_table)
    return InputSnapshotV2.model_validate(document)


def stated(*, without=(), report=None, **changed):
    """The yield's assumptions without those named, with others changed or added. A `__` in a keyword is a dot.

    `report` binds the statements to another report than the builder's latest, by the set's version.
    """
    document = tables.yield_assumptions().model_dump()
    if report is not None:
        document["version"] = f"share-classes.{report}"
    kept = {item["assumption_id"]: item for item in document["assumptions"] if item["assumption_id"] not in without}
    for keyword, fields in changed.items():
        name = keyword.replace("__", ".")
        new = {"assumption_id": name, "origin": "user_supplied", "rationale": "Stated by the analyst", "author": data.AUTHOR}
        kept[name] = kept.get(name, new) | fields
    document["assumptions"] = list(kept.values())
    return AssumptionSet.model_validate(document)


def boolean(value):
    return {"value_type": "boolean", "value": value}


def decimal(value):
    return {"value_type": "decimal", "value": D(str(value))}


LISTED, UNLISTED = boolean(True), boolean(False)


def run_of(snapshot=None, assumptions=None):
    """Evaluate the method with the installed lifecycle, without rules or a reference: neither exists yet."""
    model = EquityFcfYield()
    return evaluate_run(
        model.describe(), snapshot or snapshot_of(), assumptions or stated(), run_id="0" * 32, owner_id="owner-1",
        created_at=datetime(2026, 4, 1, 9, 0, tzinfo=UTC), rules=(),
        calculate=lambda inputs, assumption_set, eligible: model.calculate(inputs, assumption_set),
        candidate_class=CandidateResultV2, output_class=OutputResultV2, run_class=ModelRunV2,
    )


def outputs_of(run):
    return {output.output_id: output for output in run.outputs}


def trace_of(run, output_id):
    (entry,) = [entry for entry in run.trace if entry.output_id == output_id]
    return entry


def market_value_of(*changes, assumptions=None):
    return outputs_of(run_of(snapshot_of(*changes), assumptions))[MARKET_VALUE]


def withheld_for(output, *named):
    """The output shows no figure and its reason names every text given."""
    assert output.status == "withheld" and output.value is None
    assert all(text in output.reason for text in named), output.reason
    return True


def market_outputs_withheld_for(run, *named):
    """Every market output is withheld: the house figure and the note for the reasons named, the comparison with them."""
    outputs = outputs_of(run)
    assert withheld_for(outputs[MARKET_VALUE], *named) and withheld_for(outputs[NOTE], *named)
    # The comparison declares the market value as required, so the lifecycle states why it is withheld.
    return withheld_for(outputs[DIFFERENCE], REQUIRED_WITHHELD)


def in_single_units(output):
    return output.value.scaleb(output.context.scale)


TWO_CLASSES = (
    holding("share_counts", count_row(), count_row("preference", 20)),
    adding("market", price_row("preference", "5.00")),
)
FOUNDER = holding("share_counts", count_row(), count_row("founder", 10))


@pytest.fixture(scope="module")
def example():
    return run_of()


# The descriptor


def test_the_method_declares_its_identity_grain_tables_and_market_value_outputs():
    descriptor = EquityFcfYield().describe()
    assert (descriptor.model_id, descriptor.method_version) == ("issuer_equity_fcf_yield", "1")
    assert (descriptor.input_schema_id, descriptor.input_schema_version) == (tables.YIELD_SCHEMA, "2")
    assert descriptor.entity_types == ("issuer",)
    # One yield per observation date: the price is the closing price of that date.
    assert descriptor.period_types == ("cutoff_date",)
    assert descriptor.input_ids == ("annual_fcf", "market", "share_counts")
    declared = {output.output_id: output for output in descriptor.outputs}
    assert set(MARKET_OUTPUTS) <= set(declared)
    assert (declared[MARKET_VALUE].unit, declared[MARKET_VALUE].value_type) == ("currency", "decimal")
    assert (declared[DIFFERENCE].unit, declared[DIFFERENCE].value_type) == ("currency", "decimal")
    assert (declared[NOTE].unit, declared[NOTE].value_type) == ("note", "text")
    # The market value reads price and share counts only; the provider figure is not among its needs.
    assert all(declared[name].required_input_ids == ("market", "share_counts") for name in MARKET_OUTPUTS)
    # The comparison rests on the house figure, so it is withheld whenever that figure is (decision 83).
    assert declared[DIFFERENCE].required_output_ids == (MARKET_VALUE,)
    assert declared[MARKET_VALUE].required_output_ids == declared[NOTE].required_output_ids == ()
    assert descriptor.parameters == () and descriptor.rules == ()


def test_the_builder_snapshot_holds_exactly_the_tables_the_method_declares():
    assert tuple(table.table_id for table in tables.yield_snapshot(IDENTITY).tables) == EquityFcfYield().describe().input_ids


# The example: one listed class


def test_the_example_market_value_is_the_closing_price_times_the_anchored_shares(example):
    output = outputs_of(example)[MARKET_VALUE]
    # 7.60 per share times 100 million shares.
    assert output.value == D(760) and type(output.value) is D
    assert output.status == "unverified"
    assert in_single_units(output) == D(760_000_000)


def test_the_market_value_states_its_currency_scale_and_the_observation_date(example):
    # The date of the denominator is the observation date, whose closing price values the shares.
    assert outputs_of(example)[MARKET_VALUE].context == OutputContext(
        unit="currency", currency="XTS", scale=6, quantity="stock", period_end=date(2026, 3, 31))


def test_the_share_count_carries_the_balance_date_and_the_report_it_was_typed_from(example):
    note = outputs_of(example)[NOTE]
    assert note.value == ("ordinary: 100 shares at scale 6 as of 2025-12-31, from report annual.2025-12-31; "
                          "later buybacks or issuance are not reflected")
    assert note.context.period_end == date(2025, 12, 31) and note.context.unit == "note"
    (count,) = tables.share_count_rows(IDENTITY, LAST)
    assert trace_of(example, NOTE).source_record_ids == (count.record_id,)


def test_the_trace_states_shares_price_and_the_value_of_each_class(example):
    entry = trace_of(example, MARKET_VALUE)
    terms = {term.name: term for term in entry.substitutions}
    shares, price = terms["shares_outstanding.ordinary"], terms["closing_price.ordinary"]
    assert (shares.value, shares.unit, shares.scale, shares.period_end) == (D(100), "shares", 6, date(2025, 12, 31))
    assert (price.value, price.unit, price.currency, price.scale) == (D("7.60"), "currency_per_share", "XTS", 0)
    (per_class,) = entry.intermediate_values
    assert (per_class.name, per_class.value, per_class.currency, per_class.scale) == (
        "market_value.ordinary", D(760), "XTS", 6)
    assert set(entry.source_record_ids) == {"anchor.shares_outstanding.ordinary@annual.2025-12-31.2025-12-31",
                                            "market.closing_price.ordinary.2026-03-31"}
    assert entry.assumption_ids == ("listed.ordinary",)
    assert entry.input_ids == ("market", "share_counts")


def test_a_withheld_annual_fcf_parent_is_admitted_and_leaves_the_market_value_shown(example):
    null_rows = [row.model_dump() for row in tables.annual_fcf_rows(
        IDENTITY, LAST, table_id="annual_fcf", output_ids=tables.YIELD_OUTPUTS,
        withheld_reason="FCF withheld: line 'capex_ppe' is missing")]
    run = run_of(snapshot_of(holding("annual_fcf", *null_rows)))
    assert outputs_of(run)[MARKET_VALUE].value == D(760)
    # The market outputs do not depend on the annual FCF table; the yield built on it is judged in its own file.
    assert [outputs_of(run)[name] for name in MARKET_OUTPUTS] == [outputs_of(example)[name] for name in MARKET_OUTPUTS]


# The provider's market capitalization


def test_the_provider_capitalization_is_compared_and_its_difference_shown(example):
    difference = outputs_of(example)[DIFFERENCE]
    # 765 from the provider against 760 from price and anchored shares.
    assert difference.value == D(5)
    assert difference.context == outputs_of(example)[MARKET_VALUE].context
    entry = trace_of(example, DIFFERENCE)
    assert {term.name: term.value for term in entry.substitutions} == {
        "provider_market_capitalization": D(765), "equity_market_value": D(760)}
    assert "market.provider_market_capitalization.2026-03-31" in entry.source_record_ids


@pytest.mark.parametrize(("provider", "expected"), [(900, 140), (760, 0), (1, -759)])
def test_a_provider_capitalization_that_differs_leaves_the_market_value_unchanged(example, provider, expected):
    run = run_of(snapshot_of(holding("market", price_row(), provider_row(provider))))
    assert outputs_of(run)[DIFFERENCE].value == D(expected)
    # Disproof condition 2: the provider's figure reaches neither the house figure nor its evidence.
    assert outputs_of(run)[MARKET_VALUE] == outputs_of(example)[MARKET_VALUE]
    assert trace_of(run, MARKET_VALUE) == trace_of(example, MARKET_VALUE)
    assert outputs_of(run)[NOTE] == outputs_of(example)[NOTE]


def test_the_market_value_cites_no_provider_capitalization(example):
    entry = trace_of(example, MARKET_VALUE)
    assert not [name for name in entry.source_record_ids if "provider_market_capitalization" in name]
    assert not [term.name for term in (*entry.substitutions, *entry.intermediate_values) if "provider" in term.name]


def test_the_provider_capitalization_is_compared_across_scales(example):
    run = run_of(snapshot_of(holding("market", price_row(), provider_row(765_000, scale=3))))
    assert outputs_of(run)[DIFFERENCE].value == D(5)


@pytest.mark.parametrize(("rows", "named"), [
    ((), "no provider market capitalization"),
    ((provider_row(currency="XXX"),), "XXX"),
    ((provider_row(unit="shares", currency=None),), "currency"),
    ((provider_row() | {"observation_date": OBSERVED - timedelta(days=1),
                        "record_id": "market.provider_market_capitalization.2026-03-30"},), "2026-03-31"),
], ids=["absent", "another-currency", "not-an-amount", "another-date"])
def test_a_provider_capitalization_that_cannot_be_compared_withholds_only_the_comparison(example, rows, named):
    run = run_of(snapshot_of(holding("market", price_row(), *rows)))
    assert withheld_for(outputs_of(run)[DIFFERENCE], named)
    assert outputs_of(run)[MARKET_VALUE] == outputs_of(example)[MARKET_VALUE]


def test_two_provider_capitalizations_on_the_observation_date_are_not_compared(example):
    again = provider_row(770) | {"record_id": "market.provider_market_capitalization.again",
                                 "published_at": datetime(2026, 3, 31, tzinfo=UTC)}
    run = run_of(snapshot_of(adding("market", again)))
    assert withheld_for(outputs_of(run)[DIFFERENCE], "holds 2 provider market capitalization")
    assert outputs_of(run)[MARKET_VALUE] == outputs_of(example)[MARKET_VALUE]


# Share classes


def test_two_listed_classes_are_each_valued_at_their_own_closing_price():
    run = run_of(snapshot_of(*TWO_CLASSES), stated(listed__preference=LISTED))
    # 100 x 7.60 + 20 x 5.00.
    assert outputs_of(run)[MARKET_VALUE].value == D(860)
    values = {term.name: term.value for term in trace_of(run, MARKET_VALUE).intermediate_values}
    assert values == {"market_value.ordinary": D(760), "market_value.preference": D(100)}
    assert outputs_of(run)[NOTE].value.startswith("ordinary: 100 shares at scale 6 as of 2025-12-31, from report "
                                                  "annual.2025-12-31; preference: 20 shares at scale 6")


def test_an_unlisted_class_is_valued_at_its_ratio_times_the_listed_class_price():
    assumptions = stated(listed__founder=UNLISTED, conversion_ratio__founder__ordinary=decimal("0.5"))
    run = run_of(snapshot_of(FOUNDER), assumptions)
    # 100 x 7.60 + 10 x 0.5 x 7.60.
    assert outputs_of(run)[MARKET_VALUE].value == D(798)
    entry = trace_of(run, MARKET_VALUE)
    terms = {term.name: (term.value, term.unit) for term in entry.substitutions}
    assert terms["conversion_ratio.founder.ordinary"] == (D("0.5"), "ratio")
    assert {term.name: term.value for term in entry.intermediate_values}["market_value.founder"] == D(38)
    assert set(entry.assumption_ids) == {"listed.ordinary", "listed.founder", "conversion_ratio.founder.ordinary"}


def test_an_unlisted_class_without_its_ratio_withholds_the_market_value_and_names_the_class():
    run = run_of(snapshot_of(FOUNDER), stated(listed__founder=UNLISTED))
    assert withheld_for(outputs_of(run)[MARKET_VALUE], NO_RATIO, "'founder'")
    # No partial sum of the other class is shown, and nothing is compared with the provider's figure.
    assert withheld_for(outputs_of(run)[DIFFERENCE], REQUIRED_WITHHELD)
    assert not [entry for entry in run.trace if entry.output_id == MARKET_VALUE]


def test_a_price_of_a_class_stated_unlisted_is_not_read():
    assumptions = stated(listed__founder=UNLISTED, conversion_ratio__founder__ordinary=decimal(2))
    output = market_value_of(FOUNDER, adding("market", price_row("founder", "99")), assumptions=assumptions)
    # Whether a class is listed is stated, so the ratio values it: 760 + 10 x 2 x 7.60.
    assert output.value == D(912)


@pytest.mark.parametrize(("assumptions", "named"), [
    ({"conversion_ratio__founder__preference": decimal(1)}, "'preference'"),
    ({"conversion_ratio__founder__founder": decimal(1)}, "'founder'"),
    ({"conversion_ratio__founder__ordinary": decimal(0)}, "positive"),
    ({"conversion_ratio__founder__ordinary": decimal(-1)}, "positive"),
    ({"conversion_ratio__founder__ordinary": {"value_type": "text", "value": "half"}}, "decimal"),
    ({"conversion_ratio__founder__ordinary": decimal(1) | {"origin": "method_default"}}, "supplied by its owner"),
], ids=["to-an-unknown-class", "to-itself", "zero", "negative", "not-a-number", "a-default"])
def test_a_conversion_ratio_that_cannot_value_the_class_withholds_the_market_value(assumptions, named):
    output = market_value_of(FOUNDER, assumptions=stated(listed__founder=UNLISTED, **assumptions))
    assert withheld_for(output, "'founder'", named)


def test_two_conversion_ratios_of_one_class_withhold_the_market_value():
    assumptions = stated(listed__founder=UNLISTED, listed__preference=LISTED,
                         conversion_ratio__founder__ordinary=decimal(1),
                         conversion_ratio__founder__preference=decimal(1))
    output = market_value_of(holding("share_counts", count_row(), count_row("preference", 20), count_row("founder", 10)),
                             adding("market", price_row("preference", "5.00")), assumptions=assumptions)
    assert withheld_for(output, "'founder'", "conversion_ratio.founder.ordinary", "conversion_ratio.founder.preference")


# A share class name holds no dot (decision 97): the ratio of an unlisted class is found by the prefix
# `conversion_ratio.<class>.`, so a name with a dot would read two ways. The yield is judged here only
# for carrying the market side's reason.
YIELD = "equity_fcf_yield"


@pytest.mark.parametrize(("changes", "assumptions", "named"), [
    ((holding("share_counts", count_row(), count_row("a.b", 20)),), {},
     ("'shares_outstanding.a.b@annual.2025-12-31'", "'a.b'")),
    ((adding("market", price_row("a.b", "5.00")),), {}, ("'closing_price.a.b'", "'a.b'")),
    ((adding("market", price_row("a.b", "4.00", observed=OBSERVED - timedelta(days=1))),), {},
     ("'closing_price.a.b'", "'a.b'")),
    ((), {"listed__a__b": LISTED}, ("'listed.a.b'", "'a.b'")),
], ids=["share-count-row", "price-row", "price-row-of-another-day", "listed-statement"])
def test_a_share_class_named_with_a_dot_is_refused_and_named_wherever_it_is_named(changes, assumptions, named):
    run = run_of(snapshot_of(*changes), stated(**assumptions))
    # The refusal is a reason of the market side: no market figure, no note, nothing compared, no yield.
    assert market_outputs_withheld_for(run, *named, "with a dot")
    assert withheld_for(outputs_of(run)[YIELD], *named, "with a dot")


def test_a_ratio_name_with_a_dot_is_refused_naming_the_assumption_and_no_class():
    snapshot = snapshot_of(holding("share_counts", count_row(), count_row("a", 10)))
    run = run_of(snapshot, stated(listed__a=UNLISTED, conversion_ratio__a__b__c=decimal(2)))
    assert market_outputs_withheld_for(run, "'conversion_ratio.a.b.c'", "with a dot")
    assert withheld_for(outputs_of(run)[YIELD], "'conversion_ratio.a.b.c'", "with a dot")
    reason = outputs_of(run)[MARKET_VALUE].reason
    # `a` into `b.c` or `a.b` into `c`: the name does not say which class holds the dot, so no class is named.
    assert "'a.b'" not in reason and "'b.c'" not in reason


def test_a_ratio_name_that_would_read_for_two_classes_is_refused_with_both_dotted_classes_named():
    names = ("a", "a.b", "c", "b.c")
    snapshot = snapshot_of(holding("share_counts", *(count_row(name, 10) for name in names)),
                           holding("market", price_row("c", "1"), price_row("b.c", "100")))
    # `conversion_ratio.a.b.c` reads as class `a` into `b.c` and as class `a.b` into `c`.
    assumptions = stated(without=("listed.ordinary",), listed__a=UNLISTED, listed__a__b=UNLISTED, listed__c=LISTED,
                         listed__b__c=LISTED, conversion_ratio__a__b__c=decimal(2))
    run = run_of(snapshot, assumptions)
    # Each dotted class is refused where it is named, and the ratio by its name: no pair of classes is read from it.
    assert market_outputs_withheld_for(run, "'a.b'", "'b.c'", "'conversion_ratio.a.b.c'", "with a dot")
    assert "more than one share class" not in outputs_of(run)[MARKET_VALUE].reason


def test_a_dotted_class_is_refused_although_a_ratio_would_value_it():
    snapshot = snapshot_of(holding("share_counts", count_row("a", 10), count_row("a.b", 20)),
                           holding("market", price_row("a", "5.00")))
    assumptions = stated(without=("listed.ordinary",), listed__a=LISTED, listed__a__b=UNLISTED,
                         conversion_ratio__a__b__a=decimal(2))
    # `a` is listed, so `conversion_ratio.a.b.a` would value `a.b` at 2 x 5.00 beside `a`: 250.
    run = run_of(snapshot, assumptions)
    assert market_outputs_withheld_for(run, "'shares_outstanding.a.b@annual.2025-12-31'", "'listed.a.b'", "with a dot")
    assert "'conversion_ratio.a.b.a'" in outputs_of(run)[MARKET_VALUE].reason


def test_a_ratio_name_with_a_dot_is_refused_beside_a_second_ratio_of_the_class():
    names = ("a", "a.b", "c", "b.c")
    snapshot = snapshot_of(holding("share_counts", *(count_row(name, 10) for name in names)),
                           holding("market", price_row("c", "1"), price_row("b.c", "100")))
    assumptions = stated(without=("listed.ordinary",), listed__a=UNLISTED, listed__a__b=UNLISTED, listed__c=LISTED,
                         listed__b__c=LISTED, conversion_ratio__a__b__c=decimal(2), conversion_ratio__a__c=decimal(3))
    run = run_of(snapshot, assumptions)
    # The ratio with a dot is refused by its own name, and the second ratio of class `a` does not hide it.
    assert market_outputs_withheld_for(run, "'conversion_ratio.a.b.c'", "with a dot", "conversion_ratio.a.c")
    assert "read as two pairs" not in outputs_of(run)[MARKET_VALUE].reason


# Market value missing


def test_a_class_with_a_statement_and_no_share_count_withholds_with_market_value_missing():
    output = market_value_of(assumptions=stated(listed__preference=LISTED))
    assert withheld_for(output, MISSING, "'preference'", "no share count")


def test_a_class_with_a_price_and_no_share_count_withholds_with_market_value_missing():
    output = market_value_of(adding("market", price_row("preference", "5.00")))
    assert withheld_for(output, MISSING, "'preference'", "no share count")


def test_an_empty_share_count_table_withholds_with_market_value_missing():
    run = run_of(snapshot_of(holding("share_counts")))
    assert withheld_for(outputs_of(run)[MARKET_VALUE], MISSING, "'share_counts'", "'ordinary'")
    assert withheld_for(outputs_of(run)[NOTE], MISSING)
    run = run_of(snapshot_of(holding("share_counts"), holding("market")), stated(without=("listed.ordinary",)))
    assert withheld_for(outputs_of(run)[MARKET_VALUE], MISSING, "'share_counts'")


def test_a_class_with_a_share_count_and_no_listed_statement_withholds_with_market_value_missing():
    output = market_value_of(assumptions=stated(without=("listed.ordinary",)))
    assert withheld_for(output, MISSING, "'ordinary'", "'listed.ordinary'")


@pytest.mark.parametrize("fields", [
    {"value_type": "text", "value": "yes"}, boolean(True) | {"origin": "method_default", "author": None},
], ids=["not-a-boolean", "a-default"])
def test_a_listed_statement_that_is_not_a_boolean_stated_by_its_owner_withholds_the_market_value(fields):
    assert withheld_for(market_value_of(assumptions=stated(listed__ordinary=fields)), "'listed.ordinary'", "boolean")


def test_a_listed_class_without_a_price_withholds_with_market_value_missing():
    output = market_value_of(holding("market", provider_row()))
    assert withheld_for(output, MISSING, "'ordinary'", "no closing price on 2026-03-31")


def test_a_price_of_another_day_is_not_the_closing_price_on_the_observation_date():
    yesterday = OBSERVED - timedelta(days=1)
    output = market_value_of(holding("market", price_row(observed=yesterday), provider_row()))
    assert withheld_for(output, MISSING, "'ordinary'", "no closing price on 2026-03-31")
    # Beside the price of the observation date, an earlier price is not read.
    output = market_value_of(adding("market", price_row(value="1.00", observed=yesterday)))
    assert output.value == D(760)


def test_every_reason_is_returned_and_not_only_the_first():
    assumptions = stated(listed__founder=UNLISTED, listed__preference=LISTED)
    output = market_value_of(FOUNDER, holding("market", provider_row()), assumptions=assumptions)
    assert withheld_for(output, NO_RATIO, "'founder'", "'preference'", "no share count", "'ordinary'", "no closing price")


# Currency and unit of the price


def test_classes_priced_in_two_currencies_are_not_added():
    snapshot = snapshot_of(TWO_CLASSES[0], adding("market", price_row("preference", "5.00", currency="XXX")))
    run = run_of(snapshot, stated(listed__preference=LISTED))
    assert withheld_for(outputs_of(run)[MARKET_VALUE], "currencies differ", "XTS", "XXX")


def test_the_market_value_takes_the_currency_of_its_price():
    # Whether this currency is the currency of FCF is judged where the yield divides the two.
    output = market_value_of(holding("market", price_row(currency="XXX"), provider_row()))
    assert (output.value, output.context.currency) == (D(760), "XXX")
    run = run_of(snapshot_of(holding("market", price_row(currency="XXX"), provider_row())))
    assert withheld_for(outputs_of(run)[DIFFERENCE], "XTS", "XXX")


@pytest.mark.parametrize(("row", "named"), [
    (price_row(currency=None), "currency"),
    (price_row() | {"context": price_row()["context"] | {"unit": "currency"}}, "currency_per_share"),
    (price_row(value="-7.60"), "negative"),
], ids=["no-currency", "not-a-price-per-share", "negative"])
def test_a_price_row_that_is_no_price_per_share_in_a_currency_withholds_the_market_value(row, named):
    assert withheld_for(market_value_of(holding("market", row)), "'closing_price.ordinary'", named)


# Nonpositive market value


def test_a_nonpositive_market_value_is_withheld_with_its_reason():
    # A report can state that no share of a class is outstanding, so a count of zero is read.
    run = run_of(snapshot_of(holding("share_counts", count_row(value=0))))
    assert withheld_for(outputs_of(run)[MARKET_VALUE], NONPOSITIVE)
    assert withheld_for(outputs_of(run)[DIFFERENCE], REQUIRED_WITHHELD)
    # The share counts were read without fault and stay shown.
    assert outputs_of(run)[NOTE].status == "unverified"


def test_a_negative_share_count_withholds_the_market_value_and_names_the_row():
    snapshot = snapshot_of(holding("share_counts", count_row(), count_row("preference", -20)),
                           adding("market", price_row("preference", "5.00")))
    output = outputs_of(run_of(snapshot, stated(listed__preference=LISTED)))[MARKET_VALUE]
    # Added to the other class it would give a positive total that hides the wrong sign.
    assert withheld_for(output, "shares_outstanding.preference@annual.2025-12-31", "negative")


def test_a_closing_price_of_zero_is_a_fault_that_names_its_class():
    run = run_of(snapshot_of(holding("market", price_row(value="0"), provider_row())))
    # A fault of the reading, unlike a count of zero: every market output is withheld (decision 62).
    assert market_outputs_withheld_for(run, "'closing_price.ordinary'", "share class 'ordinary'", "is zero")


@pytest.mark.parametrize(("capture", "category"), [("issuer_report", "raw"), ("analyst_projection", "estimate")])
def test_a_closing_price_under_another_label_than_a_market_source_is_not_read(capture, category):
    row = price_row(capture=capture, category=category)
    output = market_value_of(holding("market", row, provider_row()))
    assert withheld_for(output, "'closing_price.ordinary'", f"labelled '{capture}'", "'provider_api' or 'reviewed_filing'")


def test_a_closing_price_from_a_reviewed_filing_is_read(example):
    run = run_of(snapshot_of(holding("market", price_row(capture="reviewed_filing", category="raw"), provider_row())))
    assert outputs_of(run)[MARKET_VALUE] == outputs_of(example)[MARKET_VALUE]


# Scales and digits


@pytest.mark.parametrize(("value", "scale", "expected"), [
    ("100", 6, "760"), ("100000", 3, "760000"), ("100000000", 0, "760000000"), ("0.1", 9, "0.76"),
], ids=["million", "thousand", "units", "billion"])
def test_a_share_count_at_any_scale_gives_the_same_market_value_exactly(value, scale, expected):
    output = market_value_of(holding("share_counts", count_row(value=value, scale=scale)))
    assert (output.value, output.context.scale) == (D(expected), scale)
    assert in_single_units(output) == D(760_000_000)


def test_a_price_at_another_scale_is_brought_to_single_currency_units():
    output = market_value_of(holding("market", price_row(value="0.0076", scale=3)))
    assert (output.value, output.context.scale) == (D(760), 6)


def test_classes_counted_at_different_scales_are_added_in_single_units():
    snapshot = snapshot_of(holding("share_counts", count_row(), count_row("preference", 20_000_000, scale=0)),
                           TWO_CLASSES[1])
    run = run_of(snapshot, stated(listed__preference=LISTED))
    output = outputs_of(run)[MARKET_VALUE]
    # Stated at the largest scale of the share counts: 760 + 100, in millions.
    assert (output.value, output.context.scale) == (D(860), 6)
    values = {term.name: (term.value, term.scale) for term in trace_of(run, MARKET_VALUE).intermediate_values}
    assert values["market_value.preference"] == (D(100), 6)


def test_many_digits_are_multiplied_exactly_and_never_rounded():
    shares, price = D("123456789.123456789"), D("7.123456789")
    output = market_value_of(holding("share_counts", count_row(value=shares)), holding("market", price_row(value=price)))
    with localcontext() as wide:
        wide.prec = 120
        assert output.value == shares * price == D("879439102.629629622750190521")


def test_a_market_value_the_result_cannot_state_is_withheld_and_the_share_counts_stay_shown():
    shares, price = D("1234567890123456789.123456789"), D("1.234567890123456789")
    run = run_of(snapshot_of(holding("share_counts", count_row(value=shares)), holding("market", price_row(value=price))))
    assert withheld_for(outputs_of(run)[MARKET_VALUE], "cannot be stated exactly")
    assert withheld_for(outputs_of(run)[DIFFERENCE], REQUIRED_WITHHELD)
    assert outputs_of(run)[NOTE].status == "unverified"


def test_every_value_is_a_decimal_and_no_float_enters_the_method(example):
    assert all(type(output.value) is D for output in example.outputs if output.value_type == "decimal")
    source = "".join(Path(method_module.__file__).with_name(name).read_text(encoding="utf-8") for name in MODULES)
    assert "float" not in source


# Whose share counts are read, and from which report


def test_share_counts_of_another_issuer_are_not_read_and_are_named():
    foreign = count_row("preference", 20, entity_id="SYNTHETIC-ISSUER-Z")
    run = run_of(snapshot_of(adding("share_counts", foreign), TWO_CLASSES[1]), stated(listed__preference=LISTED))
    assert withheld_for(outputs_of(run)[MARKET_VALUE], "issuer other than the snapshot's own", foreign["record_id"])
    assert withheld_for(outputs_of(run)[NOTE], foreign["record_id"])


def test_a_share_count_that_is_not_labelled_as_the_issuer_report_is_not_read_and_is_named():
    mislabelled = count_row() | {"capture": "provider_api", "category": "provider"}
    output = market_value_of(holding("share_counts", mislabelled))
    assert withheld_for(output, "not labelled 'issuer_report'", mislabelled["record_id"])


def test_a_price_of_another_issuer_is_not_read_and_is_named():
    foreign = price_row(entity_id="SYNTHETIC-ISSUER-Z")
    assert withheld_for(market_value_of(holding("market", foreign)), "issuer other than the snapshot's own",
                        foreign["record_id"])


def test_of_two_reports_the_latest_supplies_the_share_count_and_its_date_is_shown():
    earlier = count_row(value=90, report="annual.2024-12-31", as_of=date(2024, 12, 31))
    run = run_of(snapshot_of(adding("share_counts", earlier)))
    assert outputs_of(run)[MARKET_VALUE].value == D(760)
    assert "as of 2025-12-31, from report annual.2025-12-31" in outputs_of(run)[NOTE].value
    assert earlier["record_id"] not in trace_of(run, MARKET_VALUE).source_record_ids
    later = count_row(value=110, report="quarterly.2026-03-31", as_of=date(2026, 3, 31))
    run = run_of(snapshot_of(adding("share_counts", later)), stated(report="quarterly.2026-03-31"))
    # The report ends exactly on the observation date, which is no look-ahead. 110 x 7.60: the first-quarter report is later than the annual report.
    assert outputs_of(run)[MARKET_VALUE].value == D(836)
    assert "110 shares at scale 6 as of 2026-03-31, from report quarterly.2026-03-31" in outputs_of(run)[NOTE].value
    assert outputs_of(run)[NOTE].context.period_end == date(2026, 3, 31)


def test_an_annual_report_ranks_after_an_interim_report_of_the_same_period_end():
    interim = count_row(value=90, report="quarterly.2025-12-31")
    assert market_value_of(adding("share_counts", interim)).value == D(760)


def test_publication_dates_order_the_reports_when_every_report_states_one():
    rows = (count_row(published=date(2026, 2, 1)),
            count_row(value=90, report="annual.2024-12-31", as_of=date(2024, 12, 31), published=date(2026, 3, 1)))
    run = run_of(snapshot_of(holding("share_counts", *rows)), stated(report="annual.2024-12-31"))
    # The later publication is the issuer's latest statement, also against the report cycle: 90 x 7.60.
    assert outputs_of(run)[MARKET_VALUE].value == D(684)
    assert "from report annual.2024-12-31" in outputs_of(run)[NOTE].value
    undated = (rows[0], count_row(value=90, report="annual.2024-12-31", as_of=date(2024, 12, 31)))
    assert market_value_of(holding("share_counts", *undated)).value == D(760)


def test_two_interim_reports_of_one_period_end_are_not_ordered_by_the_method():
    rows = (count_row(report="quarterly.2025-06-30", as_of=date(2025, 6, 30)),
            count_row(value=90, report="half_year.2025-06-30", as_of=date(2025, 6, 30)))
    output = market_value_of(holding("share_counts", *rows))
    assert withheld_for(output, "half_year.2025-06-30", "quarterly.2025-06-30", "neither is later")


def test_a_class_only_an_earlier_report_counts_withholds_the_market_value_and_is_named():
    earlier = count_row("preference", 20, report="annual.2024-12-31", as_of=date(2024, 12, 31))
    run = run_of(snapshot_of(adding("share_counts", earlier)))
    # No statement and no price name the class: only the earlier report knows it (decision 85).
    assert market_outputs_withheld_for(run, "'preference'", "annual.2024-12-31", "latest report annual.2025-12-31")
    # A class both reports count is no fault, and neither is a class the latest report adds.
    both = count_row(value=90, report="annual.2024-12-31", as_of=date(2024, 12, 31))
    assert market_value_of(adding("share_counts", both)).value == D(760)


@pytest.mark.parametrize("version", ["annual.2025-12-31", "v1.annual.2025-12-31", "share-classes", "v1"])
def test_a_statement_set_whose_version_does_not_name_the_latest_report_exactly_withholds(version):
    document = tables.yield_assumptions().model_dump() | {"version": version}
    run = run_of(assumptions=AssumptionSet.model_validate(document))
    assert market_outputs_withheld_for(run, f"'{version}'", "'share-classes.annual.2025-12-31'")


def test_of_three_reports_a_class_only_the_middle_one_counts_withholds_and_names_that_report():
    rows = (count_row(value=80, report="annual.2023-12-31", as_of=date(2023, 12, 31)),
            count_row(value=90, report="annual.2024-12-31", as_of=date(2024, 12, 31)),
            count_row("preference", 20, report="annual.2024-12-31", as_of=date(2024, 12, 31)))
    run = run_of(snapshot_of(adding("share_counts", *rows)))
    assert market_outputs_withheld_for(run, "Report annual.2024-12-31 counts share class 'preference'")
    assert "annual.2023-12-31" not in outputs_of(run)[MARKET_VALUE].reason


def test_a_withheld_market_value_leaves_no_trace_of_itself_or_of_the_comparison():
    run = run_of(snapshot_of(holding("share_counts", count_row(value=0))))
    assert withheld_for(outputs_of(run)[MARKET_VALUE], NONPOSITIVE)
    # The provider's figure is supplied and comparable, yet nothing is compared with a withheld house figure.
    assert not [entry for entry in run.trace if entry.output_id in (MARKET_VALUE, DIFFERENCE)]
    assert outputs_of(run)[DIFFERENCE].trace_ids == () and outputs_of(run)[MARKET_VALUE].trace_ids == ()
    run = run_of(snapshot_of(holding("market", provider_row())))
    assert market_outputs_withheld_for(run, MISSING)
    assert not [entry for entry in run.trace if entry.output_id in MARKET_OUTPUTS]


def test_statements_bound_to_another_report_than_the_latest_withhold_the_market_value(example):
    assert tables.yield_assumptions().version == "share-classes.annual.2025-12-31"
    assert outputs_of(example)[MARKET_VALUE].value == D(760)
    run = run_of(assumptions=stated(report="annual.2024-12-31"))
    assert market_outputs_withheld_for(run, "'share-classes.annual.2024-12-31'", "'share-classes.annual.2025-12-31'")
    # The statements follow the report the counts are read from, not the report they were written for.
    later = count_row(value=110, report="quarterly.2026-03-31", as_of=date(2026, 3, 31))
    assert withheld_for(market_value_of(adding("share_counts", later)), "'share-classes.quarterly.2026-03-31'")


def test_a_report_that_ends_after_the_observation_date_withholds_every_market_output():
    later = count_row(value=110, report="quarterly.2026-06-30", as_of=date(2026, 3, 31))
    run = run_of(snapshot_of(holding("share_counts", later)), stated(report="quarterly.2026-06-30"))
    # The count could not have been known on the observation date (decision 84).
    assert market_outputs_withheld_for(run, "quarterly.2026-06-30", "2026-06-30", "after the observation date 2026-03-31")


def test_a_share_count_dated_after_the_observation_date_withholds_every_market_output():
    run = run_of(snapshot_of(holding("share_counts", count_row(as_of=date(2026, 4, 1)))))
    assert market_outputs_withheld_for(run, "'shares_outstanding.ordinary@annual.2025-12-31'", "2026-04-01",
                                       "after the observation date 2026-03-31")


def test_a_share_count_dated_on_the_observation_date_is_read():
    run = run_of(snapshot_of(holding("share_counts", count_row(as_of=OBSERVED))))
    assert outputs_of(run)[MARKET_VALUE].value == D(760)
    assert outputs_of(run)[NOTE].context.period_end == OBSERVED


def test_a_class_counted_only_in_an_earlier_report_is_not_mixed_into_the_latest():
    earlier = count_row("preference", 20, report="annual.2024-12-31", as_of=date(2024, 12, 31))
    snapshot = snapshot_of(adding("share_counts", earlier), TWO_CLASSES[1])
    output = outputs_of(run_of(snapshot, stated(listed__preference=LISTED)))[MARKET_VALUE]
    assert withheld_for(output, MISSING, "'preference'", "annual.2025-12-31")


# Independence of row order and of the identifiers


def test_the_result_does_not_depend_on_the_order_of_the_rows_or_of_the_assumptions():
    assumptions = stated(listed__preference=LISTED, listed__founder=UNLISTED,
                         conversion_ratio__founder__ordinary=decimal("0.5"))
    changes = (holding("share_counts", count_row(), count_row("preference", 20), count_row("founder", 10)),
               TWO_CLASSES[1])
    first = run_of(snapshot_of(*changes), assumptions)

    def reverse(by_table):
        for table in by_table.values():
            table["rows"] = list(reversed(table["rows"]))
    document = assumptions.model_dump()
    document["assumptions"] = list(reversed(document["assumptions"]))
    second = run_of(snapshot_of(*changes, reverse), AssumptionSet.model_validate(document))
    assert outputs_of(first)[MARKET_VALUE].value == D(898)
    assert second.outputs == first.outputs and second.trace == first.trace


def test_another_issuer_and_listing_change_nothing_but_the_identifiers(example):
    other = tables.Identity(bundle_id="bundle-other", frozen_at=IDENTITY.frozen_at, cutoff=IDENTITY.cutoff,
                            entity_id="SYNTHETIC-ISSUER-B", listing_id="SYNB.TEST")
    run = run_of(snapshot_of(identity=other))
    assert run.outputs == example.outputs
    # Record IDs of market rows and anchors hold no issuer identifier, so that evidence is identical as well.
    # A predecessor record ID is a hash that covers the listing; the traces citing one are compared in the yield's file.
    assert ([entry for entry in run.trace if entry.output_id in MARKET_OUTPUTS]
            == [entry for entry in example.trace if entry.output_id in MARKET_OUTPUTS])


# No snapshot content raises


def _many_classes(count):
    names = [f"class{number:03d}" for number in range(count)]
    changes = (holding("share_counts", *(count_row(name, 1) for name in names)),
               holding("market", *(price_row(name, "1") for name in names)))
    return changes, {f"listed__{name}": LISTED for name in names}


HOSTILE = {
    "empty-market-table": ((holding("market"),), {}),
    "count-in-a-currency": ((holding("share_counts", count_row() | {"context": count_row()["context"] | {
        "unit": "currency", "currency": "XTS"}}),), {}),
    "count-that-is-a-flow": ((holding("share_counts", count_row() | {"context": count_row()["context"] | {
        "quantity": "flow", "period_start": date(2025, 1, 1)}}),), {}),
    "count-without-a-kind": ((holding("share_counts", count_row() | {"context": count_row()["context"] | {
        "basis": None}}),), {}),
    "two-counts-of-one-class": ((adding("share_counts", count_row(value=99, as_of=date(2025, 12, 30))),), {}),
    "two-prices-of-one-class": ((adding("market", price_row(
        value="8", record_id="market.closing_price.ordinary.again", published_at=datetime(2026, 3, 31, tzinfo=UTC))),), {}),
    "count-without-a-class": ((holding("share_counts", count_row("")),), {}),
    "count-without-a-report": ((holding("share_counts", count_row() | {"metric_id": "shares_outstanding.ordinary"}),), {}),
    "report-without-a-period-end": ((holding("share_counts", count_row(report="annual.latest")),), {}),
    "report-of-an-unknown-type": ((holding("share_counts", count_row(report="monthly.2025-12-31")),), {}),
    "another-figure-among-the-counts": ((adding("share_counts", count_row() | {
        "metric_id": "rounding_unit@annual.2025-12-31", "record_id": "anchor.rounding_unit"}),), {}),
    "more-classes-than-a-trace-states": _many_classes(120),
}


@pytest.mark.parametrize("case", HOSTILE, ids=list(HOSTILE))
def test_snapshot_content_the_method_cannot_read_withholds_the_market_value_and_raises_nothing(case):
    changes, assumptions = HOSTILE[case]
    run = run_of(snapshot_of(*changes), stated(**assumptions))
    assert set(MARKET_OUTPUTS) <= set(outputs_of(run))
    assert withheld_for(outputs_of(run)[MARKET_VALUE])
    assert outputs_of(run)[MARKET_VALUE].reason.strip()


def test_a_long_list_of_reasons_stays_within_the_length_of_a_reason():
    changes, assumptions = _many_classes(200)
    run = run_of(snapshot_of(changes[0]), stated(**assumptions))
    reason = outputs_of(run)[MARKET_VALUE].reason
    assert len(reason) <= 4096 and " more" in reason


def test_a_share_count_note_too_long_for_a_text_output_is_withheld_alone():
    names = [f"class{number:03d}{'x' * 54}" for number in range(40)]
    run = run_of(snapshot_of(holding("share_counts", *(count_row(name, 1) for name in names)),
                             holding("market", *(price_row(name, "1") for name in names))),
                 stated(without=("listed.ordinary",), **{f"listed__{name}": LISTED for name in names}))
    assert withheld_for(outputs_of(run)[NOTE], "characters")
    # 40 classes of one million shares at a price of 1.
    assert outputs_of(run)[MARKET_VALUE].value == D(40)


# Limits, and each unreadable row with its own fault


def _classes(count):
    names = [f"class{number:03d}" for number in range(count)]
    snapshot = snapshot_of(holding("share_counts", *(count_row(name, 1) for name in names)),
                           holding("market", *(price_row(name, "1") for name in names)))
    assumptions = stated(without=("listed.ordinary",), **{f"listed__{name}": LISTED for name in names})
    return outputs_of(run_of(snapshot, assumptions))


def test_eighty_classes_are_valued_and_one_more_withholds_with_the_limit_named():
    assert _classes(80)[MARKET_VALUE].value == D(80)
    assert withheld_for(_classes(81)[MARKET_VALUE], "81 share classes", "more than the 80")


NAMED = {
    "count-in-a-currency": "not a balance of shares outstanding",
    "count-that-is-a-flow": "not a balance of shares outstanding",
    "count-without-a-kind": "not a balance of shares outstanding",
    "two-counts-of-one-class": "states 2 share counts of class 'ordinary'",
    "two-prices-of-one-class": "holds 2 rows of 'closing_price.ordinary'",
    "count-without-a-class": "which is no share count of a class from a report",
    "count-without-a-report": "'shares_outstanding.ordinary', which is no share count of a class from a report",
    "report-without-a-period-end": "'annual.latest', which is not a report type",
    "report-of-an-unknown-type": "'monthly.2025-12-31', which is not a report type",
    "another-figure-among-the-counts": "'rounding_unit@annual.2025-12-31', which is no share count",
}


@pytest.mark.parametrize("case", NAMED, ids=list(NAMED))
def test_each_unreadable_row_is_named_with_its_own_fault(case):
    changes, assumptions = HOSTILE[case]
    assert withheld_for(market_value_of(*changes, assumptions=stated(**assumptions)), NAMED[case])


def test_the_market_value_is_stated_at_the_largest_scale_whichever_class_comes_first():
    snapshot = snapshot_of(holding("share_counts", count_row(value=100_000_000, scale=0), count_row("preference", 20)),
                           TWO_CLASSES[1])
    output = outputs_of(run_of(snapshot, stated(listed__preference=LISTED)))[MARKET_VALUE]
    assert (output.value, output.context.scale) == (D(860), 6)


def test_a_difference_the_result_cannot_state_is_withheld_alone(example):
    run = run_of(snapshot_of(holding("market", price_row(), provider_row("9" * 38, scale=18))))
    assert withheld_for(outputs_of(run)[DIFFERENCE], "cannot be stated exactly")
    assert outputs_of(run)[MARKET_VALUE] == outputs_of(example)[MARKET_VALUE]


def test_the_note_is_dated_at_the_latest_balance_date_among_its_counts():
    snapshot = snapshot_of(holding("share_counts", count_row(as_of=date(2026, 1, 31)), count_row("preference", 20)),
                           TWO_CLASSES[1])
    note = outputs_of(run_of(snapshot, stated(listed__preference=LISTED)))[NOTE]
    assert note.context.period_end == date(2026, 1, 31)


def test_a_class_value_the_trace_cannot_state_withholds_the_market_value_though_the_sum_fits():
    snapshot = snapshot_of(
        holding("share_counts", count_row(value="0.1", scale=0), count_row("preference", "0.1", scale=0)),
        holding("market", price_row(value="0." + "0" * 37 + "1"), price_row("preference", "0." + "9" * 38)))
    output = outputs_of(run_of(snapshot, stated(listed__preference=LISTED)))[MARKET_VALUE]
    # The two class values add to exactly 0.1; neither fits a trace term.
    assert withheld_for(output, "its term 'market_value.", "cannot be stated exactly")


# The modules


MODULES = ("equity_fcf_yield.py", "equity_fcf_yield_inputs.py", "equity_fcf_yield_outputs.py")


@pytest.mark.parametrize("module", MODULES)
def test_the_yield_imports_neither_the_verification_package_nor_the_parser_nor_another_method(module):
    tree = ast.parse(Path(method_module.__file__).with_name(module).read_text(encoding="utf-8"))
    imported = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            imported += [f"{'.' * node.level}{node.module or ''}.{alias.name}" for alias in node.names]
    assert imported, "the module imports its contracts"
    # Share counts and annual FCF results arrive as rows; no parser, checker or other method is called.
    banned = ("verification", "anchor_file", "annual_fcf", "report_", "fcf_valuation", "fixture_sum", "factors")
    assert not [name for name in imported if any(word in name for word in banned)]
