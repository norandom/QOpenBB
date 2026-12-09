"""The independent reference recalculates what `issuer_equity_fcf_yield@1` calculates and withholds.

"Verified" means that two calculations agree. The method reads the market side and the
annual FCF results into its own records and divides decimals at a wide precision. The
reference states the rules of design section 6 again from the snapshot rows alone and
calculates with exact fractions, each quotient rounded once to the 38 significant digits a
result states. It also decides for itself which of the design's reasons withhold the yield,
so a yield the method should have withheld finds no figure to agree with.

These tests run the example with the reference bound, then every snapshot the two method
test files evaluate, then a search over perturbed snapshots. They change the method in test
doubles (each reason left out, the factor of 100, the share, the year, the status, the
rounding order, the currency comparison) and expect that none stays verified. They state
for which faults the reference gives no figure (decision 67), and which faults only the
method judges. A share class name holds no dot (decision 97): both routes refuse a class
named with one, and the search names such classes. Where the lifecycle cannot tell a
changed reference apart, the reference is asked for its own figure.

The last part is requirement 4.3 on a controlled fixture of two dated yields: the change of
the yield is attributed to the numerator, the equity market value or both, from the
method's own outputs. Only verified figures are attributed, and a change is attributed by
which of the two inputs moved. Real issuers have one dated yield, so this is not populated
for them.

"Verified" is not "validated": that word is a fiscal year's status against its report
anchors, which the yield reads as an input.

Tables come from the shared builder under `.kiro/specs/equity-analysis-storybook/input-mapping.md`.
"""

import ast
import random
import subprocess
import sys
from contextlib import ExitStack
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from decimal import Context
from decimal import Decimal as D
from fractions import Fraction
from importlib.util import resolve_name
from itertools import combinations
from pathlib import Path
from unittest import mock

import pytest
import qopenbb_data.modeling.models.issuer.equity_fcf_yield as method_module
import qopenbb_data.modeling.models.issuer.equity_fcf_yield_numerator as numerator_module
import qopenbb_data.modeling.verification.issuer.equity_fcf_yield_market_reference as market_reference_module
import qopenbb_data.modeling.verification.issuer.equity_fcf_yield_reference as reference_module
import test_equity_fcf_yield_and_every_withholding_reason as yield_tests
import test_equity_market_value_from_price_and_anchored_shares as market_tests
from fixtures import issuer_example_tables as tables
from qopenbb_data.modeling.contracts.checks import Tolerance
from qopenbb_data.modeling.contracts.inputs import Assumption, EvaluationCutoff
from qopenbb_data.modeling.contracts.v2 import ModelRunV2, OutputResultV2
from qopenbb_data.modeling.models.issuer.equity_fcf_yield import EquityFcfYield
from qopenbb_data.modeling.models.protocol_v2 import CandidateResultV2
from qopenbb_data.modeling.validation.lifecycle import evaluate_run
from qopenbb_data.modeling.verification.issuer.equity_fcf_yield_reference import (
    applicable_reasons,
    equity_fcf_yield_reference,
)
from qopenbb_data.modeling.verification.reference import Reference
from test_equity_fcf_yield_and_every_withholding_reason import (
    CASES,
    DIFFER,
    FCF_WITHHELD,
    FY2024,
    FY2026,
    INCOMPLETE,
    NOT_VALIDATED,
    OUTSIDE,
    PARENT_FCF,
    PHRASES,
    SHARE,
    UNDEFINED,
    YIELD,
    numerator,
    results,
)
from test_equity_market_value_from_price_and_anchored_shares import (
    DIFFERENCE,
    IDENTITY,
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
    snapshot_of,
    stated,
)

OUTPUT_IDS = (*MARKET_OUTPUTS, SHARE, PARENT_FCF, YIELD)
NUMERATOR_OUTPUTS = (SHARE, PARENT_FCF)
QUOTIENTS = (SHARE, PARENT_FCF, YIELD)
FIGURES = (MARKET_VALUE, DIFFERENCE, *QUOTIENTS)
MISMATCHED = "Independent comparison mismatched"
NO_FIGURE = "Independent calculation has insufficient evidence"
PACKAGE = "qopenbb_data.modeling"
EXAMPLE_NOTE = ("ordinary: 100 shares at scale 6 as of 2025-12-31, from report annual.2025-12-31; "
                "later buybacks or issuance are not reflected")
# What the method withholds for a limit of the trace contract alone. The reference does not judge it.
ONLY_THE_METHOD_JUDGES = ("more than the 80", "its term 'market_value.")


# Runs with the reference bound, and what the method said before its reasons were joined


def run_of(snapshot=None, assumptions=None, *, method=None, created_at=datetime(2026, 4, 1, 9, 0, tzinfo=UTC)):
    """Evaluate the method with the installed lifecycle and its independent reference bound."""
    model = method or EquityFcfYield()
    return evaluate_run(
        model.describe(), snapshot or snapshot_of(), assumptions or stated(), run_id="0" * 32, owner_id="owner-1",
        created_at=created_at, rules=(),
        calculate=lambda inputs, assumption_set, eligible: model.calculate(inputs, assumption_set),
        reference=equity_fcf_yield_reference(), candidate_class=CandidateResultV2, output_class=OutputResultV2,
        run_class=ModelRunV2,
    )


def values_of(run):
    return {output.output_id: output.value for output in run.outputs}


def statuses_of(run):
    return {output.output_id: output.status for output in run.outputs}


def evidence_of(run):
    return {item.output_id: item for item in run.verification}


def is_verified(run):
    """Whether every output is shown and agrees with the recalculation."""
    return set(statuses_of(run).values()) == {"verified"} and {item.status for item in run.verification} == {"match"}


def recalculated(output_id, snapshot=None, assumptions=None):
    """The reference's own figure, asked directly as the lifecycle asks it."""
    return equity_fcf_yield_reference().calculations[output_id](snapshot or snapshot_of(), assumptions or stated())


def leading_phrases(snapshot=None, assumptions=None, *, method=None):
    """The design phrases the method's reasons for a withheld yield start with.

    The reasons are taken as the method lists them, before they are joined into one text:
    a carried parent reason or a detail can quote another phrase, so the joined text is
    neither split nor searched.
    """
    listed = []
    join = method_module.listed

    def recording(reasons):
        listed.append(tuple(reasons))
        return join(reasons)

    with mock.patch.object(method_module, "listed", recording):
        result = (method or EquityFcfYield()).calculate(snapshot or snapshot_of(), assumptions or stated())
    candidate = next(output for output in result.outputs if output.output_id == YIELD)
    if candidate.value is not None:
        return frozenset()
    # The yield lists its reasons last, after the market side and the numerator.
    assert join(listed[-1]) == candidate.reason
    return frozenset(phrase for reason in listed[-1] for phrase in PHRASES if reason.startswith(phrase))


def disagreements(snapshot, assumptions, *, tolerated=()):
    """Where the method and the reference part on one snapshot; empty when they agree throughout.

    They agree when every figure the method states is verified, the reference states no
    figure where the method withholds, and both name the same design phrases.
    """
    run = run_of(snapshot, assumptions)
    found = []
    evidence = evidence_of(run)
    for output in run.outputs:
        pair = (output.status, evidence[output.output_id].status)
        if pair not in (("verified", "match"), ("withheld", "unavailable")):
            found.append((output.output_id, *pair, evidence[output.output_id].explanation, output.reason))
    if any(text in (item[-1] or "") for item in found for text in tolerated):
        # A limit only the method judges: its outputs are withheld and the evidence states the reference's figures.
        found = []
    said, expected = leading_phrases(snapshot, assumptions), applicable_reasons(snapshot, assumptions)
    if said != expected:
        found.append(("phrases", sorted(said), sorted(expected)))
    return found


class Mutant:
    """Test double: the method with functions of its modules replaced for the calculation.

    `patches` are triples of module, name and replacement, undone after each calculation.
    """

    def __init__(self, *patches):
        self.patches = patches

    def describe(self):
        return EquityFcfYield().describe()

    def calculate(self, inputs, assumptions):
        with ExitStack() as stack:
            for module, name, replacement in self.patches:
                stack.enter_context(mock.patch.object(module, name, replacement))
            return EquityFcfYield().calculate(inputs, assumptions)


class Changed:
    """Test double: the method with some of its output values replaced after the calculation.

    `change` receives the honest values by output and returns the replaced ones.
    """

    def __init__(self, change):
        self.change = change

    def describe(self):
        return EquityFcfYield().describe()

    def calculate(self, inputs, assumptions):
        result = EquityFcfYield().calculate(inputs, assumptions)
        replaced = self.change({output.output_id: output.value for output in result.outputs})
        outputs = tuple(
            output.model_copy(update={"value": replaced[output.output_id]}) if output.output_id in replaced else output
            for output in result.outputs
        )
        return CandidateResultV2(outputs=outputs, trace=result.trace)


def leaving_out(drop):
    """The method without the reasons `drop` accepts: every place a reason of the yield comes from."""
    read_market, read_numerator = method_module.read_market, method_module.read_numerator
    other_currency, value_reason = method_module._other_currency, method_module._market_value_reason

    def market(inputs, assumptions):
        reading = read_market(inputs, assumptions)
        return replace(reading, reasons=tuple(reason for reason in reading.reasons if not drop(reason)))

    def year(inputs):
        read = read_numerator(inputs)
        status = None if read.not_validated is None or drop(read.not_validated) else read.not_validated
        return replace(read, reasons=tuple(reason for reason in read.reasons if not drop(reason)), not_validated=status)

    def priced(read, reading):
        return tuple(reason for reason in other_currency(read, reading) if not drop(reason))

    def nonpositive(market_value):
        reason = value_reason(market_value)
        return None if reason is None or drop(reason) else reason

    return Mutant((method_module, "read_market", market), (method_module, "read_numerator", year),
                  (method_module, "_other_currency", priced), (method_module, "_market_value_reason", nonpositive))


def without(phrase):
    return leaving_out(lambda reason: reason.startswith(phrase))


@pytest.fixture(scope="module")
def example():
    return run_of()


# The example verifies


def test_every_output_of_the_example_yield_is_verified_by_the_independent_recalculation(example):
    values = values_of(example)
    assert tuple(values) == OUTPUT_IDS
    # 7.60 x 100 million shares; the provider states 765; 57 / 60 of FCF of 54; 51.3 / 760.
    assert (values[MARKET_VALUE], values[DIFFERENCE]) == (D(760), D(5))
    assert values[NOTE] == EXAMPLE_NOTE
    assert (values[SHARE], values[PARENT_FCF], values[YIELD]) == (D("0.95"), D("51.3"), D("6.75"))
    assert set(statuses_of(example).values()) == {"verified"}
    assert {item.status for item in example.verification} == {"match"}
    assert is_verified(example)


def test_the_reference_gives_the_examples_figures_from_the_rows_alone():
    assert [recalculated(name) for name in OUTPUT_IDS] == [
        D(760), EXAMPLE_NOTE, D(5), D("0.95"), D("51.3"), D("6.75")]
    assert all(type(recalculated(name)) is D for name in FIGURES)


def test_the_reference_recalculates_every_output_and_declares_the_tolerance_of_each_quotient():
    reference = equity_fcf_yield_reference()
    assert isinstance(reference, Reference)
    assert reference.version == EquityFcfYield().describe().reference_version
    assert tuple(reference.calculations) == OUTPUT_IDS
    # Decision 64: the tolerance of a division is declared with the reference binding. Both routes round
    # once, half-even, to the same 38 significant digits (decision 63), so the bound is zero.
    assert reference.tolerances == {
        SHARE: Tolerance(unit="ratio", scale=0, absolute=D(0), relative=D(0)),
        PARENT_FCF: Tolerance(unit="currency", scale=0, absolute=D(0), relative=D(0)),
        YIELD: Tolerance(unit="percent", scale=0, absolute=D(0), relative=D(0)),
    }
    assert reference.availability_check_ids == frozenset()


def test_products_are_compared_exactly_and_quotients_within_the_declared_bound_of_zero(example):
    evidence = evidence_of(example)
    assert all("using exact equality" in evidence[name].explanation for name in (MARKET_VALUE, DIFFERENCE))
    assert all("using absolute 0 at scale 0, relative 0" in evidence[name].explanation for name in QUOTIENTS)
    assert "exact equality" in evidence[NOTE].explanation
    # The evidence states both figures and the unit (requirement 6.5).
    assert "Observed 6.75, expected 6.75 in percent" in evidence[YIELD].explanation


def test_verified_is_not_validated(example):
    # A year that is "calculated, not validated" has no yield, and its parent FCF is still verified.
    run = run_of(snapshot_of(numerator(validation_status=0)))
    statuses, evidence = statuses_of(run), evidence_of(run)
    assert {statuses[name] for name in (*MARKET_OUTPUTS, *NUMERATOR_OUTPUTS)} == {"verified"}
    assert (statuses[YIELD], evidence[YIELD].status, evidence[YIELD].explanation) == (
        "withheld", "unavailable", NO_FIGURE)
    assert applicable_reasons(snapshot_of(numerator(validation_status=0)), stated()) == {NOT_VALIDATED}


# Figures by the reference's own statement


@pytest.mark.parametrize(("fcf", "parent_fcf", "expected"), [(-38, "-36.1", "-4.75"), (0, "0", "0")])
def test_negative_and_zero_fcf_give_verified_negative_and_zero_yields(fcf, parent_fcf, expected):
    run = run_of(snapshot_of(numerator(fcf=fcf)))
    assert (values_of(run)[PARENT_FCF], values_of(run)[YIELD]) == (D(parent_fcf), D(expected))
    assert is_verified(run)
    assert recalculated(YIELD, snapshot_of(numerator(fcf=fcf))) == D(expected)


def test_parent_fcf_is_recalculated_from_the_rows_and_each_quotient_is_rounded_once():
    snapshot = snapshot_of(numerator(fcf=3, net_income=3, net_income_nci=2))
    # One third does not terminate: 38 threes. FCF of 3 times one third is exactly 1, not 0.99...9.
    assert recalculated(SHARE, snapshot) == D("0." + "3" * 38)
    assert recalculated(PARENT_FCF, snapshot) == D(1)
    assert is_verified(run_of(snapshot))


def test_the_yield_is_recalculated_from_the_shown_parent_fcf_and_market_value_in_single_units():
    snapshot = snapshot_of(numerator(net_income=7, net_income_nci=1, fcf=1))
    share = recalculated(SHARE, snapshot)
    assert share == recalculated(PARENT_FCF, snapshot) == D("0.85714285714285714285714285714285714286")
    # 100 x the shown parent FCF / 760: a reader reproduces the yield from the two shown figures.
    exact = 100 * Fraction(share) * 10**6 / (760 * 10**6)
    stated_yield = recalculated(YIELD, snapshot)
    assert stated_yield == D("0.11278195488721804511278195488721804511")
    assert abs(Fraction(stated_yield) - exact) <= Fraction(1, 2 * 10**38)
    assert is_verified(run_of(snapshot))


def test_a_quotient_exactly_half_way_between_two_last_places_is_rounded_to_the_even_digit():
    # Half of an odd FCF of 38 digits has 39: the half lies exactly between two last places.
    for last_digit, rounded_to in (("1", "0"), ("3", "2")):
        snapshot = snapshot_of(numerator(fcf="3" + "0" * 36 + last_digit, net_income=2, net_income_nci=1))
        assert recalculated(PARENT_FCF, snapshot) == D("15" + "0" * 35 + rounded_to)
        assert statuses_of(run_of(snapshot))[PARENT_FCF] == "verified"


def test_a_quotient_below_the_smallest_amount_a_result_states_is_not_rounded_to_zero():
    snapshot = snapshot_of(numerator(fcf="0." + "0" * 37 + "1", net_income=2, net_income_nci=1))
    # Half of 1E-38 has no figure; the share of one half is stated and verified.
    assert recalculated(PARENT_FCF, snapshot) is None and recalculated(YIELD, snapshot) is None
    assert recalculated(SHARE, snapshot) == D("0.5")
    assert not disagreements(snapshot, stated())


def test_the_market_value_is_recalculated_per_class_at_the_scale_of_the_largest_share_count():
    snapshot = snapshot_of(holding("share_counts", count_row(value=100_000_000, scale=0), count_row("preference", 20),
                                   count_row("founder", 10)),
                           adding("market", price_row("preference", "5.00")))
    assumptions = stated(listed__preference=LISTED, listed__founder=UNLISTED,
                         conversion_ratio__founder__preference=decimal("0.5"))
    # 100 x 7.60 + 20 x 5.00 + 10 x 0.5 x 5.00, in millions; the provider states 765.
    assert recalculated(MARKET_VALUE, snapshot, assumptions) == D(885)
    assert recalculated(DIFFERENCE, snapshot, assumptions) == D(-120)
    assert recalculated(NOTE, snapshot, assumptions) == (
        "founder: 10 shares at scale 6 as of 2025-12-31, from report annual.2025-12-31; "
        "ordinary: 100000000 shares at scale 0 as of 2025-12-31, from report annual.2025-12-31; "
        "preference: 20 shares at scale 6 as of 2025-12-31, from report annual.2025-12-31; "
        "later buybacks or issuance are not reflected")
    assert is_verified(run_of(snapshot, assumptions))


def test_the_latest_completed_fiscal_year_is_recalculated_and_an_older_year_never_stands_in():
    both = snapshot_of(numerator(results(FY2024), results()))
    assert recalculated(PARENT_FCF, both) == D("51.3") and is_verified(run_of(both))
    older = snapshot_of(numerator(results(FY2024)))
    assert recalculated(PARENT_FCF, older) not in (None, D("51.3")) and is_verified(run_of(older))
    withheld = snapshot_of(numerator(results(FY2024), results(fcf=None)))
    assert [recalculated(name, withheld) for name in QUOTIENTS] == [None, None, None]
    assert applicable_reasons(withheld, stated()) == {FCF_WITHHELD}


def test_the_recalculation_does_not_depend_on_the_order_of_the_rows_or_of_the_assumptions():
    changes = (numerator(results(FY2024), results()),
               holding("share_counts", count_row(), count_row("preference", 20)),
               adding("market", price_row("preference", "5.00")))

    def reverse(by_table):
        for table in by_table.values():
            table["rows"] = list(reversed(table["rows"]))
    assumptions = stated(listed__preference=LISTED)
    turned = assumptions.model_copy(update={"assumptions": tuple(reversed(assumptions.assumptions))})
    first = [recalculated(name, snapshot_of(*changes), assumptions) for name in OUTPUT_IDS]
    assert first == [recalculated(name, snapshot_of(*changes, reverse), turned) for name in OUTPUT_IDS]
    assert None not in first and is_verified(run_of(snapshot_of(*changes, reverse), turned))


def test_a_rerun_with_only_the_issuer_and_listing_replaced_verifies_with_the_same_figures(example):
    other = tables.Identity(bundle_id="bundle-other", frozen_at=IDENTITY.frozen_at, cutoff=IDENTITY.cutoff,
                            entity_id="SYNTHETIC-ISSUER-B", listing_id="SYNB.TEST")
    run = run_of(snapshot_of(identity=other))
    assert is_verified(run) and values_of(run) == values_of(example)


# Every snapshot the two method test files evaluate


def _argument_sets(test):
    """The keyword arguments of each parametrized call of a test function; one empty set without marks."""
    sets = [{}]
    for mark in getattr(test, "pytestmark", ()):
        if mark.name != "parametrize":
            continue
        names, rows = mark.args
        names = [name.strip() for name in names.split(",")] if isinstance(names, str) else list(names)
        # A row wrapped by `pytest.param` holds its values; a plain row is the values.
        rows = [row.values if type(row).__name__ == "ParameterSet" else row for row in rows]
        rows = [(row,) if len(names) == 1 else tuple(row) for row in rows]
        sets = [given | dict(zip(names, row, strict=True)) for given in sets for row in rows]
    return sets


@pytest.fixture(scope="module")
def harvested():
    """Every snapshot and assumption set a test of the two method files hands to the lifecycle.

    The tests are called as plain functions with the lifecycle call of their shared runner
    recorded. A test that needs a fixture other than the example run is passed over.
    """
    seen, passed_over = {}, []
    evaluate = market_tests.evaluate_run

    def recording(descriptor, inputs, assumptions, **arguments):
        seen.setdefault((inputs.fingerprint(), assumptions.fingerprint()), (inputs, assumptions))
        return evaluate(descriptor, inputs, assumptions, **arguments)

    with mock.patch.object(market_tests, "evaluate_run", recording):
        unverified_example = market_tests.run_of()
        for module in (market_tests, yield_tests):
            for name, test in sorted(vars(module).items()):
                if not name.startswith("test_") or getattr(test, "__module__", None) != module.__name__:
                    continue
                parameters = test.__code__.co_varnames[:test.__code__.co_argcount]
                for given in _argument_sets(test):
                    if set(parameters) - set(given) - {"example"}:
                        passed_over.append(name)
                        continue
                    test(**given, **({"example": unverified_example} if "example" in parameters else {}))
    return tuple(seen.values()), sorted(set(passed_over))


def test_every_variant_of_the_two_method_test_files_agrees_with_the_recalculation(harvested):
    variants, passed_over = harvested
    # No test of the two files takes a fixture other than the example run, so none is passed over.
    assert len(variants) >= 220 and passed_over == [], (len(variants), passed_over)
    parted = [(found, snapshot.fingerprint()) for snapshot, assumptions in variants
              if (found := disagreements(snapshot, assumptions, tolerated=ONLY_THE_METHOD_JUDGES))]
    assert not parted, parted[:3]


def test_every_variant_that_shows_figures_is_verified(harvested):
    variants, _ = harvested
    shown = 0
    for snapshot, assumptions in variants:
        candidate = EquityFcfYield().calculate(snapshot, assumptions)
        stated_ids = [output.output_id for output in candidate.outputs if output.value is not None]
        if not stated_ids:
            continue
        statuses = statuses_of(run_of(snapshot, assumptions))
        assert {statuses[name] for name in stated_ids} == {"verified"}, (statuses, snapshot.fingerprint())
        shown += 1
    assert shown >= 200


# Every reason the yield is withheld, decided by the reference


def case_inputs(*names, context=None):
    """The snapshot and assumptions in which every named case of the method's reason table holds at once."""
    changed, counts, prices, statements = {"context": context}, [count_row()], [price_row(), provider_row()], {}
    for name in names:
        _, rows, more_counts, more_prices, said_of_classes = CASES[name]
        changed |= rows
        counts += more_counts
        prices += more_prices
        statements |= said_of_classes
    return (snapshot_of(numerator(**changed), holding("share_counts", *counts), holding("market", *prices)),
            stated(**statements))


@pytest.mark.parametrize("names", [subset for size in range(len(CASES) + 1) for subset in combinations(CASES, size)],
                         ids="+".join)
def test_the_reference_names_the_reasons_of_every_combination_of_cases(names):
    snapshot, assumptions = case_inputs(*names)
    expected = frozenset(CASES[name][0] for name in names)
    assert applicable_reasons(snapshot, assumptions) == expected == leading_phrases(snapshot, assumptions)
    # A figure for the yield only when no reason applies.
    assert (recalculated(YIELD, snapshot, assumptions) is None) == bool(names)
    assert not disagreements(snapshot, assumptions)


REASONS_ALONE = {
    "fcf-null": (FCF_WITHHELD, (numerator(fcf=None),), {}),
    "net-income-missing": (FCF_WITHHELD, (numerator(without=("net_income",)),), {}),
    "noncontrolling-profit-null": (FCF_WITHHELD, (numerator(net_income_nci=None),), {}),
    "status-zero": (NOT_VALIDATED, (numerator(validation_status=0),), {}),
    "status-two": (NOT_VALIDATED, (numerator(validation_status=2),), {}),
    "status-null": (NOT_VALIDATED, (numerator(validation_status=None),), {}),
    "status-missing": (NOT_VALIDATED, (numerator(without=("validation_status",)),), {}),
    "status-one-at-scale-three": (NOT_VALIDATED, (numerator(context={"validation_status": {"scale": 3}}),), {}),
    "status-one-that-is-no-code": (NOT_VALIDATED, (numerator(context={"validation_status": {"unit": "ratio"}}),), {}),
    "two-status-rows": (NOT_VALIDATED, (numerator(results(), [
        row | {"published_at": "2026-02-01T00:00:00Z"} for row in results(outputs=("validation_status",), tag=".again")]),), {}),
    "class-without-a-price": (MISSING, (holding("market", provider_row()),), {}),
    "class-without-a-statement": (MISSING, (), {"without": ("listed.ordinary",)}),
    "statement-without-a-count": (MISSING, (), {"listed__preference": LISTED}),
    "price-without-a-count": (MISSING, (adding("market", price_row("preference", "5.00")),), {}),
    "no-share-count": (MISSING, (holding("share_counts"),), {}),
    "zero-shares": (NONPOSITIVE, (holding("share_counts", count_row(value=0)),), {}),
    "unlisted-without-a-ratio": (NO_RATIO, (holding("share_counts", count_row(), count_row("founder", 10)),),
                                 {"listed__founder": UNLISTED}),
    "classes-in-two-currencies": (DIFFER, (holding("share_counts", count_row(), count_row("preference", 20)), adding(
        "market", price_row("preference", "5.00", currency="XXX"))), {"listed__preference": LISTED}),
    "price-in-another-currency-than-fcf": (DIFFER, (holding("market", price_row(currency="XXX"), provider_row()),), {}),
    "rows-of-the-year-in-two-currencies": (DIFFER, (numerator(context={"net_income": {"currency": "XXX"}}),), {}),
    "net-income-zero": (UNDEFINED, (numerator(net_income=0),), {}),
    "net-income-negative": (UNDEFINED, (numerator(net_income=-5),), {}),
    "noncontrolling-profit-negative": (OUTSIDE, (numerator(net_income_nci=-4),), {}),
    "noncontrolling-profit-above-net-income": (OUTSIDE, (numerator(net_income_nci=61),), {}),
    "year-ends-after-the-observation-date": (INCOMPLETE, (numerator(
        label="FY2026", start=date(2026, 1, 1), end=date(2026, 12, 31)),), {}),
    "period-that-is-no-fiscal-year": (INCOMPLETE, (numerator(label="H2-2025", start=date(2025, 7, 1)),), {}),
}


def alone(case):
    phrase, changes, statements = REASONS_ALONE[case]
    return phrase, snapshot_of(*changes), stated(**statements)


@pytest.mark.parametrize("case", REASONS_ALONE, ids=list(REASONS_ALONE))
def test_each_reason_alone_is_decided_by_the_reference_and_leaves_no_figure_for_the_yield(case):
    phrase, snapshot, assumptions = alone(case)
    assert applicable_reasons(snapshot, assumptions) == {phrase} == leading_phrases(snapshot, assumptions)
    assert recalculated(YIELD, snapshot, assumptions) is None
    run = run_of(snapshot, assumptions)
    assert (statuses_of(run)[YIELD], evidence_of(run)[YIELD].status) == ("withheld", "unavailable")
    assert not disagreements(snapshot, assumptions)


def test_a_price_row_of_another_day_still_names_a_class_without_a_share_count():
    snapshot = snapshot_of(adding("market", price_row("bearer", "4.00", observed=OBSERVED - timedelta(days=1))))
    assert applicable_reasons(snapshot, stated()) == {MISSING} and recalculated(MARKET_VALUE, snapshot) is None
    assert not disagreements(snapshot, stated())


def rows_of(snapshot, table_id):
    return next(table["rows"] for table in snapshot.model_dump()["tables"] if table["table_id"] == table_id)


# The cases in which a method that leaves the reason out can still build a figure: another class is left
# to add, or the division is defined. A market value of nothing has its own test below.
OMITTED = [name for name in REASONS_ALONE if name not in (
    "class-without-a-price", "class-without-a-statement", "no-share-count", "zero-shares", "net-income-zero")]


@pytest.mark.parametrize("case", OMITTED)
def test_a_reason_the_method_omits_leaves_the_run_unverified(case):
    phrase, snapshot, assumptions = alone(case)
    mutant = without(phrase)
    if phrase == FCF_WITHHELD:
        # No figure can be built from a line that is not there: the double lets the year before stand in.
        snapshot = snapshot_of(numerator(results(FY2024), rows_of(snapshot, "annual_fcf")))
        older = method_module.read_numerator(snapshot_of(numerator(results(FY2024))))
        mutant = Mutant((method_module, "read_numerator", lambda inputs: older))
    run = run_of(snapshot, assumptions, method=mutant)
    outputs, evidence = outputs_of(run), evidence_of(run)
    # The double shows a yield. The reference has decided the reason itself and has no figure to agree with.
    assert leading_phrases(snapshot, assumptions, method=mutant) == frozenset()
    assert (outputs[YIELD].status, evidence[YIELD].status, evidence[YIELD].explanation) == (
        "unverified", "unavailable", NO_FIGURE)
    assert outputs[YIELD].value is not None and not is_verified(run)
    assert applicable_reasons(snapshot, assumptions) == {phrase}


class DividingByNothing:
    """Test double: the method stating a market value of zero and a yield of zero on it.

    The two candidates take their context and trace from the example, so only the recalculation is missing.
    """

    def describe(self):
        return EquityFcfYield().describe()

    def calculate(self, inputs, assumptions):
        result = EquityFcfYield().calculate(inputs, assumptions)
        honest = EquityFcfYield().calculate(snapshot_of(), stated())
        shown = {output.output_id: output.model_copy(update={"value": D(0)})
                 for output in honest.outputs if output.output_id in (MARKET_VALUE, YIELD)}
        outputs = tuple(shown.get(output.output_id, output) for output in result.outputs)
        return CandidateResultV2(outputs=outputs, trace=(*result.trace, *(
            entry for entry in honest.trace if entry.output_id in shown)))


def test_a_yield_stated_on_a_nonpositive_market_value_is_not_verified():
    snapshot = snapshot_of(holding("share_counts", count_row(value=0)))
    run = run_of(snapshot, method=DividingByNothing())
    outputs, evidence = outputs_of(run), evidence_of(run)
    for name in (MARKET_VALUE, YIELD):
        assert (outputs[name].value, outputs[name].status) == (D(0), "unverified")
        assert (evidence[name].status, evidence[name].explanation) == ("unavailable", NO_FIGURE)
    assert applicable_reasons(snapshot, stated()) == {NONPOSITIVE}


def test_the_share_is_undefined_from_net_income_alone():
    for changed in ({"without": ("net_income_nci",)}, {"net_income_nci": None}, {"fcf": None}):
        snapshot = snapshot_of(numerator(net_income=-5, **changed))
        assert applicable_reasons(snapshot, stated()) == {FCF_WITHHELD, UNDEFINED}
        assert not disagreements(snapshot, stated())


def test_the_range_of_the_share_is_judged_only_for_flows_of_one_currency_and_interval():
    for fields in ({"currency": "XXX"}, {"period_start": date(2025, 7, 1)}):
        snapshot = snapshot_of(numerator(net_income_nci=-4, context={"net_income_nci": fields}))
        assert OUTSIDE not in applicable_reasons(snapshot, stated())
        assert [recalculated(name, snapshot) for name in QUOTIENTS] == [None, None, None]
        assert not disagreements(snapshot, stated())


def test_currencies_differ_is_decided_from_the_fcf_row_and_every_price_that_can_value_a_class():
    founder = holding("share_counts", count_row(), count_row("founder", 10))
    ratio = {"listed__founder": UNLISTED, "conversion_ratio__founder__ordinary": decimal("0.5")}
    xxx = holding("market", price_row(currency="XXX"), provider_row())
    cases = {
        # No market value is built, and the price that was read is in another currency than FCF.
        "beside-a-class-that-cannot-be-valued": ((founder, xxx), {"listed__founder": UNLISTED}, {NO_RATIO, DIFFER}),
        # A withheld FCF row still states its currency.
        "a-null-fcf-row": ((numerator(fcf=None), xxx), {}, {FCF_WITHHELD, DIFFER}),
        # The own price row of a class stated unlisted values nothing.
        "own-price-of-an-unlisted-class": ((founder, adding("market", price_row("founder", "5.00", currency="YYY"))),
                                           ratio, set()),
        # The price of a class without a statement or a count is compared; the yield is withheld in any case.
        "price-of-a-class-without-a-count": ((adding("market", price_row("preference", "5.00", currency="YYY")),), {},
                                             {MISSING, DIFFER}),
        "price-of-another-day": ((adding("market", price_row(value="9", currency="ZZZ",
                                                              observed=OBSERVED - timedelta(days=1))),), {}, set()),
        "price-of-another-issuer": ((adding("market", price_row("preference", "5.00", currency="YYY",
                                                                 entity_id="OTHER-ISSUER")),), {}, set()),
        "price-that-is-not-read": ((adding("market", price_row("preference", "0", currency="YYY")),), {}, {MISSING}),
    }
    for name, (changes, statements, expected) in cases.items():
        snapshot, assumptions = snapshot_of(*changes), stated(**statements)
        assert applicable_reasons(snapshot, assumptions) == expected, name
        assert not disagreements(snapshot, assumptions), name


# Changes of the method that must not stay verified


def refused(run, *names):
    """The lifecycle does not show the named figures, which the recalculation contradicts."""
    outputs, evidence = outputs_of(run), evidence_of(run)
    for name in names:
        assert (outputs[name].status, outputs[name].value, outputs[name].reason) == ("withheld", None, MISMATCHED)
        assert evidence[name].status == "mismatch"
    return not is_verified(run)


def round38(value):
    """An exact fraction at the 38 significant digits a result states, half-even."""
    digits = 0 if value == 0 else len(str(abs(value.numerator))) - len(str(abs(value.denominator)))
    while value != 0 and abs(value) >= Fraction(10) ** (digits + 1):
        digits += 1
    while value != 0 and abs(value) < Fraction(10) ** digits:
        digits -= 1
    last = max(digits - 37, -38)
    units = round(value / Fraction(10) ** last)
    return D((int(units < 0), tuple(int(digit) for digit in str(abs(units))), last)) if value else D(0)


@pytest.mark.parametrize(("change", "names"), [
    (lambda values: {YIELD: values[YIELD] / 100}, (YIELD,)),
    (lambda values: {YIELD: values[YIELD] * 100}, (YIELD,)),
    # The noncontrolling share instead of the parent share: 3 / 60.
    (lambda values: {SHARE: D("0.05"), PARENT_FCF: D("2.7"), YIELD: round38(Fraction(270, 760))}, QUOTIENTS),
    # The noncontrolling profit added instead of deducted: 63 / 60.
    (lambda values: {SHARE: D("1.05"), PARENT_FCF: D("56.7"), YIELD: round38(Fraction(5670, 760))}, QUOTIENTS),
    # Consolidated FCF over the market value, without the parent share.
    (lambda values: {PARENT_FCF: D(54), YIELD: round38(Fraction(5400, 760))}, (PARENT_FCF, YIELD)),
    # The provider's capitalization as the denominator.
    (lambda values: {MARKET_VALUE: D(765), YIELD: round38(Fraction(5130, 765))}, (MARKET_VALUE, YIELD)),
    (lambda values: {DIFFERENCE: -values[DIFFERENCE]}, (DIFFERENCE,)),
], ids=["without-the-100", "100-twice", "noncontrolling-share", "share-sign", "consolidated-fcf",
        "provider-capitalization", "difference-turned"])
def test_a_changed_formula_in_a_test_double_is_refused(change, names):
    assert refused(run_of(method=Changed(change)), *names)


def test_parent_fcf_from_the_rounded_share_is_refused():
    snapshot = snapshot_of(numerator(fcf=3, net_income=3, net_income_nci=2))

    def shortcut(values):
        parent_fcf = Context(prec=60).multiply(3, values[SHARE])
        return {PARENT_FCF: parent_fcf, YIELD: round38(100 * Fraction(parent_fcf) / 760)}
    run = run_of(snapshot, method=Changed(shortcut))
    # The yield of the shortcut rounds to the same 38 digits here; parent FCF does not.
    assert refused(run, PARENT_FCF)
    assert "Observed 0." + "9" * 38 + ", expected 1 in currency" in evidence_of(run)[PARENT_FCF].explanation


def test_a_yield_from_the_unrounded_parent_fcf_is_refused():
    # Two thirds of FCF of 1 over a market value of 7: 100 x 2 / 3 / 7 and 100 x the shown parent FCF / 7
    # differ in the 38th digit.
    snapshot = snapshot_of(numerator(fcf=1, net_income=3, net_income_nci=1),
                           holding("market", price_row(value="0.07"), provider_row()))
    unrounded = round38(Fraction(200, 21))
    assert unrounded == D("9.5238095238095238095238095238095238095")
    assert recalculated(YIELD, snapshot) == D("9.5238095238095238095238095238095238096")
    assert is_verified(run_of(snapshot))
    assert refused(run_of(snapshot, method=Changed(lambda values: {YIELD: unrounded})), YIELD)


@pytest.mark.parametrize("output_id", FIGURES)
def test_a_figure_altered_in_its_last_place_is_refused_because_the_bound_is_zero(output_id, example):
    step = D(1).scaleb(values_of(example)[output_id].as_tuple().exponent - 30)
    run = run_of(method=Changed(lambda values: {output_id: Context(prec=60).add(values[output_id], step)}))
    assert refused(run, output_id)


def test_a_share_count_note_with_another_wording_is_refused():
    run = run_of(method=Changed(lambda values: {NOTE: values[NOTE].replace("100 shares", "101 shares")}))
    assert outputs_of(run)[NOTE].status == "withheld" and evidence_of(run)[NOTE].status == "mismatch"


def test_a_method_that_reads_an_older_year_beside_the_latest_is_refused():
    snapshot = snapshot_of(numerator(results(FY2024), results()))
    older_only = snapshot_of(numerator(results(FY2024)))
    older = method_module.read_numerator(older_only)
    run = run_of(snapshot, method=Mutant((method_module, "read_numerator", lambda inputs: older)))
    assert refused(run, *QUOTIENTS)
    # The figures the double states are the reference's own for the older year alone: agreement with the
    # reference is judged on the snapshot of the run, so they are not verified here.
    stated_by_double = EquityFcfYield().calculate(older_only, stated())
    assert {output.output_id: output.value for output in stated_by_double.outputs if output.output_id in QUOTIENTS} == {
        name: recalculated(name, older_only) for name in QUOTIENTS}


@pytest.mark.parametrize("changed", [
    {"validation_status": 0}, {"validation_status": 2}, {"validation_status": "0.5"}, {"validation_status": -1},
    {"validation_status": None}, {"context": {"validation_status": {"scale": 3}}},
    {"context": {"validation_status": {"unit": "ratio"}}},
], ids=["zero", "two", "a-half", "minus-one", "null", "scale-three", "no-code"])
def test_a_method_that_reads_any_status_row_as_validated_is_not_verified(changed):
    snapshot = snapshot_of(numerator(**changed))
    mutant = Mutant((numerator_module, "_status_reason", lambda label, found: None if found else "year not validated"))
    run = run_of(snapshot, method=mutant)
    assert outputs_of(run)[YIELD].value == D("6.75") and outputs_of(run)[YIELD].status == "unverified"
    assert evidence_of(run)[YIELD].explanation == NO_FIGURE


def test_a_method_that_infers_the_status_from_the_other_rows_is_not_verified():
    snapshot = snapshot_of(numerator(without=("validation_status",)))
    run = run_of(snapshot, method=Mutant((numerator_module, "_status_reason", lambda label, found: None)))
    assert outputs_of(run)[YIELD].status == "unverified" and not is_verified(run)


def test_a_method_that_compares_the_own_price_of_an_unlisted_class_parts_from_the_reference():
    snapshot = snapshot_of(holding("share_counts", count_row(), count_row("founder", 10)),
                           adding("market", price_row("founder", "5.00", currency="YYY")))
    assumptions = stated(listed__founder=UNLISTED, conversion_ratio__founder__ordinary=decimal("0.5"))
    assert is_verified(run_of(snapshot, assumptions))
    read_market = method_module.read_market
    widened = Mutant((method_module, "read_market", lambda inputs, said: replace(
        read_market(inputs, said), currencies=("XTS", "YYY"))))
    run = run_of(snapshot, assumptions, method=widened)
    # The double withholds a yield that the reference states: the saved evidence says so.
    assert leading_phrases(snapshot, assumptions, method=widened) == {DIFFER} != applicable_reasons(snapshot, assumptions)
    assert (statuses_of(run)[YIELD], evidence_of(run)[YIELD].status) == ("withheld", "mismatch")
    assert "Calculated value was withheld, expected 6.4285714285714285714285714285714285714 in percent" in (
        evidence_of(run)[YIELD].explanation)


def test_a_method_that_compares_no_price_with_the_currency_of_fcf_is_not_verified():
    snapshot = snapshot_of(holding("market", price_row(currency="XXX"), provider_row()))
    run = run_of(snapshot, method=Mutant((method_module, "_other_currency", lambda read, reading: ())))
    # The market value in XXX and parent FCF in XTS are each verified; their quotient is not.
    assert {statuses_of(run)[name] for name in (MARKET_VALUE, PARENT_FCF)} == {"verified"}
    assert (outputs_of(run)[YIELD].status, evidence_of(run)[YIELD].explanation) == ("unverified", NO_FIGURE)


def test_a_share_outside_the_range_that_a_28_digit_comparison_misses_is_not_verified():
    # Net income and its noncontrolling part differ in the 30th digit: the share is below zero.
    snapshot = snapshot_of(numerator(net_income="1.0000000000000000000000000000",
                                     net_income_nci="1.00000000000000000000000000001"))
    assert applicable_reasons(snapshot, stated()) == {OUTSIDE}
    assert [recalculated(name, snapshot) for name in QUOTIENTS] == [None, None, None]
    assert {statuses_of(run_of(snapshot))[name] for name in QUOTIENTS} <= {"unverified", "withheld"}


# Faults without a design phrase: the reference gives no figure (decision 67)

OTHER_LISTING = [row | {"entity_id": "OTHER.TEST", "record_id": row["record_id"] + ".other"} for row in results(FY2024)]
NUMERATOR_FAULTS = {
    "rows-of-another-listing": numerator([row | {"entity_id": "OTHER.TEST"} for row in results()]),
    "one-row-of-another-listing": numerator(results(), OTHER_LISTING),
    "rows-under-the-issuer": numerator([row | {"entity_id": IDENTITY.entity_id} for row in results()]),
    "a-line-the-yield-does-not-read": numerator(results(), results(outputs=("fcf_after_stock_compensation_cost",))),
    "a-row-that-is-no-house-result": numerator([
        row | ({"category": "raw", "capture": "provider_api"} if row["metric_id"].endswith(".fcf") else {})
        for row in results()]),
    "a-row-without-a-fiscal-period": numerator(results(), [
        row | {"context": row["context"] | {"fiscal_period": None}, "record_id": row["record_id"] + ".stray",
               "observation_date": date(2025, 12, 30)} for row in results(outputs=("fcf",))]),
    "two-rows-of-one-line": numerator(results(), [
        row | {"published_at": "2026-02-01T00:00:00Z"} for row in results(outputs=("fcf",), tag=".again", fcf=99)]),
    "two-periods-that-end-on-one-date": numerator(results(), [
        row | {"observation_date": date(2025, 12, 30)} for row in results(label="FY2025A", tag=".again")]),
    "fcf-that-is-no-flow": numerator(context={"fcf": {"quantity": "stock", "period_start": None}}),
    "a-line-without-a-currency": numerator(context={"net_income_nci": {"unit": "shares", "currency": None}}),
    "a-line-over-another-interval": numerator(context={"net_income": {"period_start": date(2025, 7, 1)}}),
    "fcf-before-interest": numerator(context={"fcf": {"basis": "before_interest"}}),
}
MARKET_FAULTS = {
    "count-of-another-issuer": ((adding("share_counts", count_row("preference", 20, entity_id="OTHER-ISSUER")),), {}),
    "count-not-typed-from-the-report": ((holding("share_counts", count_row(capture="provider_api")),), {}),
    "count-that-is-no-balance-of-shares": ((holding("share_counts", count_row() | {"context": count_row()["context"] | {
        "basis": None}}),), {}),
    "negative-count": ((holding("share_counts", count_row(value=-1)),), {}),
    "two-counts-of-one-class": ((adding("share_counts", count_row(value=99, as_of=date(2025, 12, 30))),), {}),
    "report-of-an-unknown-type": ((holding("share_counts", count_row(report="monthly.2025-12-31")),), {}),
    "two-reports-neither-later": ((holding("share_counts", count_row(report="half_year.2025-12-31"),
                                           count_row(report="quarterly.2025-12-31")),), {}),
    "report-ends-after-the-observation-date": ((holding("share_counts", count_row(
        report="annual.2026-06-30", as_of=date(2025, 12, 31))),), {"report": "annual.2026-06-30"}),
    "count-dated-after-the-observation-date": ((holding("share_counts", count_row(as_of=date(2026, 4, 30))),), {}),
    "class-only-an-earlier-report-counts": ((adding("share_counts", count_row(
        "preference", 20, report="annual.2024-12-31", as_of=date(2024, 12, 31))),), {}),
    "statements-bound-to-another-report": ((), {"report": "annual.2024-12-31"}),
    "price-of-another-issuer": ((adding("market", price_row("preference", "5.00", entity_id="OTHER-ISSUER")),), {}),
    "two-prices-of-one-class": ((adding("market", price_row(
        value="8", record_id="market.closing_price.ordinary.again", published_at=datetime(2026, 3, 31, tzinfo=UTC))),), {}),
    "price-typed-from-a-report": ((holding("market", price_row(capture="issuer_report", category="raw"),
                                           provider_row()),), {}),
    "price-of-zero": ((holding("market", price_row(value=0), provider_row()),), {}),
    "price-that-is-no-price-per-share": ((holding("market", price_row() | {"context": price_row()["context"] | {
        "unit": "currency"}}, provider_row()),), {}),
    "listed-statement-that-is-no-boolean": ((), {"listed__ordinary": {"value_type": "text", "value": "yes"}}),
    "ratio-of-zero": ((holding("share_counts", count_row(), count_row("founder", 10)),), {
        "listed__founder": UNLISTED, "conversion_ratio__founder__ordinary": decimal(0)}),
    "ratio-to-a-class-not-stated-listed": ((holding("share_counts", count_row(), count_row("founder", 10)),), {
        "listed__founder": UNLISTED, "conversion_ratio__founder__bearer": decimal(1)}),
    "two-ratios-of-one-class": ((holding("share_counts", count_row(), count_row("preference", 20), count_row("founder", 10)),
                                 adding("market", price_row("preference", "5.00"))), {
        "listed__founder": UNLISTED, "listed__preference": LISTED, "conversion_ratio__founder__ordinary": decimal(1),
        "conversion_ratio__founder__preference": decimal(1)}),
}
# A share class name holds no dot (decision 97). Each case: the change of the tables, the statements, and what
# the method's reason names: the class, or the assumption when only a ratio name shows the dot.
DOTTED = {
    "share-count-row-with-a-dot": ((holding("share_counts", count_row(), count_row("a.b", 20)),), {},
                                   ("'shares_outstanding.a.b@annual.2025-12-31'", "'a.b'")),
    "price-row-with-a-dot": ((adding("market", price_row("a.b", "5.00")),), {}, ("'closing_price.a.b'", "'a.b'")),
    # A price row that is refused is compared with nothing, also when it is in another currency than FCF.
    "price-row-in-another-currency-with-a-dot": ((adding("market", price_row("a.b", "5.00", currency="YYY")),), {},
                                                  ("'closing_price.a.b'", "'a.b'")),
    "price-row-of-another-day-with-a-dot": ((adding("market", price_row(
        "a.b", "4.00", observed=OBSERVED - timedelta(days=1))),), {}, ("'closing_price.a.b'", "'a.b'")),
    "listed-statement-with-a-dot": ((), {"listed__a__b": LISTED}, ("'listed.a.b'", "'a.b'")),
    # A class named with a dot in its count, its statement and its price would be valued like any other class.
    "a-class-named-with-a-dot-in-count-statement-and-price": (
        (holding("share_counts", count_row(), count_row("a.b", 20)), adding("market", price_row("a.b", "5.00"))),
        {"listed__a__b": LISTED},
        ("'shares_outstanding.a.b@annual.2025-12-31'", "'listed.a.b'", "'closing_price.a.b'", "'a.b'")),
    # The ratio names classes that nothing else names: it is refused by its name alone.
    "ratio-name-with-a-dot-that-values-nothing": ((), {"conversion_ratio__a__b__c": decimal(2)},
                                                  ("'conversion_ratio.a.b.c'",)),
    "ratio-name-with-a-dot": ((holding("share_counts", count_row(), count_row("a", 10)),),
                              {"listed__a": UNLISTED, "conversion_ratio__a__b__c": decimal(2)},
                              ("'conversion_ratio.a.b.c'",)),
    # `a` into `b.c` through `conversion_ratio.a.b.c` would value both classes like any pair of classes.
    "ratio-name-that-would-value-two-dotted-classes": (
        (holding("share_counts", count_row(), count_row("a", 10), count_row("b.c", 5)),
         adding("market", price_row("b.c", "5.00"))),
        {"listed__a": UNLISTED, "listed__b__c": LISTED, "conversion_ratio__a__b__c": decimal(2)},
        ("'conversion_ratio.a.b.c'", "'b.c'")),
}
MARKET_FAULTS.update({fault: (changes, statements) for fault, (changes, statements, _) in DOTTED.items()})


@pytest.mark.parametrize("fault", NUMERATOR_FAULTS, ids=list(NUMERATOR_FAULTS))
def test_a_fault_of_the_annual_fcf_rows_leaves_the_numerator_and_the_yield_without_a_reference_figure(fault):
    snapshot = snapshot_of(NUMERATOR_FAULTS[fault])
    assert [recalculated(name, snapshot) for name in QUOTIENTS] == [None, None, None]
    # The market side is read from its own tables and keeps its figures.
    assert [recalculated(name, snapshot) for name in MARKET_OUTPUTS] == [D(760), EXAMPLE_NOTE, D(5)]
    run = run_of(snapshot)
    assert {(statuses_of(run)[name], evidence_of(run)[name].status) for name in QUOTIENTS} == {("withheld", "unavailable")}
    assert {statuses_of(run)[name] for name in MARKET_OUTPUTS} == {"verified"}
    assert not disagreements(snapshot, stated())


@pytest.mark.parametrize("fault", MARKET_FAULTS, ids=list(MARKET_FAULTS))
def test_a_fault_of_the_market_side_leaves_the_market_outputs_and_the_yield_without_a_reference_figure(fault):
    changes, statements = MARKET_FAULTS[fault]
    snapshot, assumptions = snapshot_of(*changes), stated(**statements)
    assert [recalculated(name, snapshot, assumptions) for name in (*MARKET_OUTPUTS, YIELD)] == [None] * 4
    # Parent FCF needs no denominator and keeps its figure.
    assert [recalculated(name, snapshot, assumptions) for name in NUMERATOR_OUTPUTS] == [D("0.95"), D("51.3")]
    run = run_of(snapshot, assumptions)
    assert {(statuses_of(run)[name], evidence_of(run)[name].status)
            for name in (*MARKET_OUTPUTS, YIELD)} == {("withheld", "unavailable")}
    assert {statuses_of(run)[name] for name in NUMERATOR_OUTPUTS} == {"verified"}
    assert not disagreements(snapshot, assumptions)


@pytest.mark.parametrize("fault", DOTTED, ids=list(DOTTED))
def test_a_share_class_named_with_a_dot_is_refused_with_it_named_and_leaves_the_reference_no_figure(fault):
    changes, statements, named = DOTTED[fault]
    snapshot, assumptions = snapshot_of(*changes), stated(**statements)
    run = run_of(snapshot, assumptions)
    outputs = outputs_of(run)
    # The method withholds its four outputs for a reason of the market side that names the class, or the
    # assumption when only a ratio name shows the dot. The lifecycle words the comparison's own reason.
    assert {outputs[name].status for name in (*MARKET_OUTPUTS, YIELD)} == {"withheld"}
    assert all(text in outputs[name].reason for name in (MARKET_VALUE, NOTE, YIELD) for text in (*named, "with a dot"))
    candidate = {output.output_id: output for output in EquityFcfYield().calculate(snapshot, assumptions).outputs}
    assert all(text in candidate[DIFFERENCE].reason for text in (*named, "with a dot"))
    # The reference gives no figure for the four outputs (decision 67). Parent share and parent FCF need no
    # denominator: they keep their figures and are verified, as for every other reason of the market side.
    assert [recalculated(name, snapshot, assumptions) for name in (*MARKET_OUTPUTS, YIELD)] == [None] * 4
    assert [recalculated(name, snapshot, assumptions) for name in NUMERATOR_OUTPUTS] == [D("0.95"), D("51.3")]
    assert {statuses_of(run)[name] for name in NUMERATOR_OUTPUTS} == {"verified"}
    assert not disagreements(snapshot, assumptions)


def test_a_ratio_name_with_a_dot_names_no_class_in_the_reason():
    # `a` into `b.c` or `a.b` into `c`: the name does not say which class holds the dot, so only the assumption is named.
    _, statements, _ = DOTTED["ratio-name-with-a-dot"]
    reason = outputs_of(run_of(snapshot_of(holding("share_counts", count_row(), count_row("a", 10))),
                               stated(**statements)))[YIELD].reason
    assert "'conversion_ratio.a.b.c'" in reason and "with a dot" in reason
    assert "'a.b'" not in reason and "'b.c'" not in reason


def test_a_ratio_whose_two_class_names_hold_no_dot_is_not_refused():
    # One dot separates the two classes of a ratio name; only a second dot names a class with a dot.
    snapshot = snapshot_of(holding("share_counts", count_row(), count_row("founder", 10)))
    assumptions = stated(listed__founder=UNLISTED, conversion_ratio__founder__ordinary=decimal("0.5"))
    run = run_of(snapshot, assumptions)
    assert is_verified(run) and values_of(run)[MARKET_VALUE] == D(798)


def test_a_report_whose_counts_state_two_publication_dates_is_ordered_by_the_report_cycle():
    counts = holding("share_counts", count_row(published=date(2026, 2, 1)), count_row("preference", 20, published=date(2026, 2, 20)),
                     count_row(value=90, report="half_year.2025-06-30", as_of=date(2025, 6, 30), published=date(2026, 3, 1)),
                     count_row("preference", 18, report="half_year.2025-06-30", as_of=date(2025, 6, 30), published=date(2026, 3, 1)))
    snapshot, assumptions = snapshot_of(counts, adding("market", price_row("preference", "5.00"))), stated(listed__preference=LISTED)
    assert recalculated(MARKET_VALUE, snapshot, assumptions) == D(860) and is_verified(run_of(snapshot, assumptions))


def test_two_counts_of_a_class_that_nothing_names_leave_no_market_figure():
    snapshot = snapshot_of(adding("share_counts", count_row("bonus", 1), count_row("bonus", 2, as_of=date(2025, 12, 30))))
    assert [recalculated(name, snapshot) for name in (*MARKET_OUTPUTS, YIELD)] == [None] * 4
    assert not disagreements(snapshot, stated())


@pytest.mark.parametrize("fault", ["one-row-of-another-listing", "fcf-before-interest", "a-line-over-another-interval"])
def test_a_method_that_passes_over_a_fault_of_the_annual_fcf_rows_is_not_verified(fault):
    snapshot = snapshot_of(NUMERATOR_FAULTS[fault])
    run = run_of(snapshot, method=leaving_out(lambda reason: True))
    assert {outputs_of(run)[name].status for name in QUOTIENTS} == {"unverified"}
    assert {evidence_of(run)[name].explanation for name in QUOTIENTS} == {NO_FIGURE}


@pytest.mark.parametrize("fault", ["report-ends-after-the-observation-date", "statements-bound-to-another-report",
                                   "class-only-an-earlier-report-counts", "count-dated-after-the-observation-date",
                                   "a-class-named-with-a-dot-in-count-statement-and-price",
                                   "ratio-name-that-would-value-two-dotted-classes"])
def test_a_method_that_passes_over_a_fault_of_the_market_side_is_not_verified(fault):
    changes, statements = MARKET_FAULTS[fault]
    run = run_of(snapshot_of(*changes), stated(**statements), method=leaving_out(lambda reason: True))
    stated_ids = [name for name in (*MARKET_OUTPUTS, YIELD) if outputs_of(run)[name].value is not None]
    assert stated_ids and {outputs_of(run)[name].status for name in stated_ids} == {"unverified"}
    assert not is_verified(run)


def test_the_provider_capitalization_is_compared_only_when_one_amount_in_the_same_currency_is_supplied():
    cases = {
        "absent": holding("market", price_row()),
        "two": adding("market", provider_row(900) | {"record_id": "market.provider_market_capitalization.again",
                                                     "published_at": datetime(2026, 3, 31, tzinfo=UTC)}),
        "another-currency": holding("market", price_row(), provider_row(currency="XXX")),
        "no-amount": holding("market", price_row(), provider_row(unit="shares", currency=None)),
        "too-large-to-state": holding("market", price_row(), provider_row("9" * 38, scale=18)),
    }
    for name, change in cases.items():
        snapshot = snapshot_of(change)
        assert recalculated(DIFFERENCE, snapshot) is None, name
        assert recalculated(MARKET_VALUE, snapshot) == D(760) and recalculated(YIELD, snapshot) == D("6.75"), name
        assert not disagreements(snapshot, stated()), name
    scaled = snapshot_of(holding("market", price_row(), provider_row(765_000, scale=3)))
    assert recalculated(DIFFERENCE, scaled) == D(5) and is_verified(run_of(scaled))


def test_a_provider_figure_that_states_a_currency_but_is_no_amount_is_not_compared():
    snapshot = snapshot_of(holding("market", price_row(), provider_row(unit="currency_per_share")))
    assert recalculated(DIFFERENCE, snapshot) is None and recalculated(MARKET_VALUE, snapshot) == D(760)
    assert not disagreements(snapshot, stated())


def test_a_figure_the_result_cannot_state_has_no_reference_figure():
    tiny = {line: {"scale": -18} for line in ("fcf", "net_income", "net_income_nci")}
    snapshot = snapshot_of(numerator(context=tiny, fcf="0.00000000000000000001"),
                           holding("share_counts", count_row(value=10**12, scale=18)))
    # The yield is below 1E-38: it is not rounded to zero, and the other figures verify.
    assert recalculated(YIELD, snapshot) is None and applicable_reasons(snapshot, stated()) == frozenset()
    assert not disagreements(snapshot, stated())
    large = snapshot_of(holding("share_counts", count_row(value="9" * 38, scale=18)))
    assert recalculated(MARKET_VALUE, large) is None and recalculated(NOTE, large) is not None
    assert not disagreements(large, stated())


def test_a_market_value_with_more_than_38_decimal_places_has_no_reference_figure():
    snapshot = snapshot_of(holding("share_counts", count_row(value="0." + "0" * 37 + "1", scale=0)))
    assert recalculated(MARKET_VALUE, snapshot) is None and not disagreements(snapshot, stated())


def test_a_limit_of_the_trace_that_only_the_method_judges_leaves_the_references_figure_as_a_mismatch():
    names = [f"class{number:03d}" for number in range(81)]
    snapshot = snapshot_of(holding("share_counts", *(count_row(name, 1) for name in names)),
                           holding("market", *(price_row(name, "1") for name in names)))
    assumptions = stated(without=("listed.ordinary",), **{f"listed__{name}": LISTED for name in names})
    run = run_of(snapshot, assumptions)
    # The method withholds beyond 80 classes, which one trace can state. No figure is shown, and the
    # saved evidence states the figure the reference added (decision 67).
    assert recalculated(MARKET_VALUE, snapshot, assumptions) == D(81)
    assert (statuses_of(run)[MARKET_VALUE], evidence_of(run)[MARKET_VALUE].status) == ("withheld", "mismatch")
    assert "Calculated value was withheld, expected 81 in currency" in evidence_of(run)[MARKET_VALUE].explanation
    assert statuses_of(run)[YIELD] == "withheld" and applicable_reasons(snapshot, assumptions) == frozenset()


def test_a_note_too_long_for_a_text_output_has_no_reference_figure():
    # A text the lifecycle cannot hold is marked unavailable on its own, so the reference is asked directly.
    names = [f"class{number:03d}{'x' * 54}" for number in range(40)]
    snapshot = snapshot_of(holding("share_counts", *(count_row(name, 1) for name in names)),
                           holding("market", *(price_row(name, "1") for name in names)))
    assumptions = stated(without=("listed.ordinary",), **{f"listed__{name}": LISTED for name in names})
    assert recalculated(NOTE, snapshot, assumptions) is None
    # 40 classes of one million shares at a price of 1: the counts are sound and their sum is shown.
    assert recalculated(MARKET_VALUE, snapshot, assumptions) == D(40)
    assert not disagreements(snapshot, assumptions)


def test_a_yield_above_what_a_result_can_state_has_no_reference_figure():
    # A quotient the lifecycle cannot compare is marked unavailable on its own, so the reference is asked directly.
    scales = {line: {"scale": 0} for line in ("fcf", "net_income", "net_income_nci")}
    huge = snapshot_of(numerator(fcf="1" + "0" * 36, net_income=1, net_income_nci=0, context=scales),
                       holding("share_counts", count_row(value="0." + "0" * 37 + "1", scale=-18)),
                       holding("market", price_row(value="1"), provider_row()))
    # A market value of 1E-38 at scale -18: 100 x 1E+36 / 1E-56 is far above 1E+38.
    assert recalculated(YIELD, huge) is None and recalculated(MARKET_VALUE, huge) is not None
    assert not disagreements(huge, stated())


# A search for a snapshot on which the method and the reference part

SWITCHES = ("fcf-withheld", "not-validated", "share", "incomplete", "missing", "no-ratio", "differ")
# Every subset of the switches, and the snapshot without any of them several times more: it shows the yield.
SUBSETS = [subset for size in range(len(SWITCHES) + 1) for subset in combinations(SWITCHES, size)] + [()] * 7
SEEDS = range(40)
LINES = ("fcf", "net_income", "net_income_nci")
FCF_ROW_FAULTS = ({"basis": "before_interest"}, {"quantity": "stock"}, {"unit": "ratio", "currency": None},
                  {"period_start": date(2025, 7, 1)})


def _numerator_of(active, rng):
    """The rows of table `annual_fcf` of one variant."""
    values = {"fcf": D(54), "net_income": D(60), "net_income_nci": D(3)}
    draw = rng.random()
    if draw < 0.35:
        values["fcf"] = D(rng.choice(["-38", "0", "54", "123456789.123456789", "-0.000001", "7", "1"]))
    if draw > 0.55:
        values["net_income"] = D(rng.choice(["60", "61", "7", "1234567.891", "3"]))
        values["net_income_nci"] = min(D(rng.choice(["0", "1", "3", "2.5"])), values["net_income"])
    context = {line: {"scale": rng.choice([0, 3, 6, 9]) if rng.random() < 0.2 else 6} for line in LINES}
    without, period = [], {}
    if "fcf-withheld" in active:
        for line in rng.choice([("fcf",), ("net_income",), ("net_income_nci",), LINES, ("fcf", "net_income_nci")]):
            if rng.random() < 0.5:
                values[line] = None
            else:
                without.append(line)
    if "not-validated" in active:
        kind = rng.choice(["0", "2", "0.5", "-1", "null", "missing", "scale", "unit"])
        if kind == "missing":
            without.append("validation_status")
        elif kind in ("scale", "unit"):
            context["validation_status"] = {"scale": 3} if kind == "scale" else {"unit": "ratio"}
        else:
            values["validation_status"] = None if kind == "null" else kind
    if "share" in active:
        kind = rng.choice(["zero", "loss", "below", "above"])
        if kind in ("zero", "loss"):
            values["net_income"] = D(0) if kind == "zero" else D(-5)
        else:
            values["net_income_nci"] = D("-0.0001") if kind == "below" else (values["net_income"] or D(60)) + D("0.0001")
            context["net_income_nci"]["scale"] = context["net_income"]["scale"]
    if "incomplete" in active:
        kind = rng.choice(["after", "label", "both"])
        if kind != "label":
            period |= {"label": "FY2026", "start": date(2026, 1, 1), "end": date(2026, 12, 31)}
        if kind != "after":
            period["label"] = rng.choice(["H2-2025", "Q4 2025", "fy2025", "TTM"])
    if "differ" in active and rng.random() < 0.5:
        for line in rng.choice([LINES, ("fcf",), ("net_income_nci",), ("net_income",)]):
            context[line]["currency"] = "XXX"
    if rng.random() < 0.2:
        context["fcf"] |= rng.choice(FCF_ROW_FAULTS)
    rows = results(without=tuple(without), context=context, **period, **values)
    draw = rng.random()
    if draw < 0.15 and not period:
        rows += results(FY2024)
    elif draw < 0.25 and not period:
        rows += results(FY2026, outputs=("fcf", "net_income"))
    elif draw < 0.30:
        rows += OTHER_LISTING
    elif draw < 0.35:
        rows += results(outputs=("fcf_after_stock_compensation_cost",))
    return rows


def _market_of(active, rng):
    """The share counts, the market rows and the statements on the classes of one variant."""
    scale = rng.choice([0, 3, 6])
    counts, prices, statements = [count_row(value=100 * 10 ** (6 - scale), scale=scale)], [price_row()], {}
    provider = rng.choice(["one", "one", "one", "absent", "two", "currency", "scale"])
    if provider != "absent":
        prices.append(provider_row(765_000, scale=3) if provider == "scale" else provider_row(
            **({"currency": "XXX"} if provider == "currency" else {})))
    if provider == "two":
        prices.append(provider_row(900) | {"record_id": "market.provider_market_capitalization.again",
                                           "published_at": datetime(2026, 3, 31, tzinfo=UTC)})
    if "missing" in active:
        kind = rng.choice(["bearer", "no-price", "zero-shares", "zero-shares", "no-statement", "price-only",
                           "statement-only"])
        if kind == "bearer":
            counts.append(count_row("bearer", 5))
            statements["listed__bearer"] = LISTED
        elif kind == "no-price":
            prices = prices[1:]
        elif kind == "zero-shares":
            counts[0] = count_row(value=0)
        elif kind == "no-statement":
            statements["without"] = ("listed.ordinary",)
        elif kind == "price-only":
            prices.append(price_row("bearer", "4.00", currency=rng.choice(["XTS", "YYY"])))
        else:
            statements["listed__bearer"] = LISTED
    if "no-ratio" in active:
        counts.append(count_row("founder", 10))
        statements["listed__founder"] = UNLISTED
    elif rng.random() < 0.25:
        counts.append(count_row("founder", 10))
        statements |= {"listed__founder": UNLISTED, "conversion_ratio__founder__ordinary": decimal("0.5")}
        if rng.random() < 0.6:
            prices.append(price_row("founder", "5.00", currency=rng.choice(["XTS", "YYY"])))
    if "differ" in active:
        if rng.random() < 0.5:
            counts.append(count_row("preference", 20))
            prices.append(price_row("preference", "5.00", currency="XXX"))
            statements["listed__preference"] = LISTED
        else:
            prices = [price_row(currency="XXX") if row["metric_id"] == "closing_price.ordinary" else row for row in prices]
    if rng.random() < 0.1:
        prices.append(price_row("ordinary", "9.00", currency="ZZZ", observed=OBSERVED - timedelta(days=1)))
    draw = rng.random()
    if draw < 0.04:
        counts.append(count_row(value=90, report="annual.2024-12-31", as_of=date(2024, 12, 31)))
    elif draw < 0.07:
        counts.append(count_row("bonus", 1, report="half_year.2025-06-30", as_of=date(2025, 6, 30)))
    elif draw < 0.09:
        counts[0] = counts[0] | {"capture": "provider_api"}
    elif draw < 0.11:
        prices = [row | ({"capture": "issuer_report", "category": "raw"} if row["metric_id"].startswith("closing")
                         else {}) for row in prices]
    elif draw < 0.13:
        statements["report"] = "annual.2024-12-31"
    elif draw < 0.15:
        prices.append(price_row("preference", "5.00", currency="YYY", entity_id="OTHER-ISSUER",
                                record_id="market.closing_price.preference.of-another-issuer"))
    # A variant without a switch shows the yield and keeps its undotted names; with a switch it can also
    # name a class with a dot (decision 97).
    if active and rng.random() < 0.35:
        _dotted(rng, counts, prices, statements)
    return counts, prices, statements


def _dotted(rng, counts, prices, statements):
    """Name a class with a dot where a class is named (decision 97), alone or beside what would value it."""
    kind = rng.choice(["count", "count-in-an-earlier-report", "count-statement-price", "statement", "price",
                       "price-of-another-day", "ratio", "ratio-for-no-class", "ratio-and-the-listed-class"])
    if kind == "count":
        counts.append(count_row("a.b", 20))
    elif kind == "count-in-an-earlier-report":
        counts.append(count_row("a.b", 20, report="annual.2024-12-31", as_of=date(2024, 12, 31)))
    elif kind == "count-statement-price":
        counts.append(count_row("a.b", 20))
        statements["listed__a__b"] = rng.choice([LISTED, UNLISTED])
        prices.append(price_row("a.b", "4.00", currency=rng.choice(["XTS", "YYY"])))
    elif kind == "statement":
        statements["listed__a__b"] = rng.choice([LISTED, UNLISTED])
    elif kind in ("price", "price-of-another-day"):
        other_day = {"observed": OBSERVED - timedelta(days=1)} if kind == "price-of-another-day" else {}
        prices.append(price_row("a.b", "4.00", currency=rng.choice(["XTS", "YYY"]), **other_day))
    else:
        statements["conversion_ratio__a__b__c"] = decimal("2")
        if kind != "ratio-for-no-class":
            counts.append(count_row("a", 10))
            statements["listed__a"] = UNLISTED
        if kind == "ratio-and-the-listed-class":
            statements["listed__b__c"] = LISTED
            counts.append(count_row("b.c", 5))
            prices.append(price_row("b.c", "4.00"))


def variant(active, rng):
    rows = _numerator_of(active, rng)
    counts, prices, statements = _market_of(active, rng)
    changes = [numerator(rows), holding("share_counts", *counts), holding("market", *prices)]
    if rng.random() < 0.3:
        def reverse(by_table):
            for table in by_table.values():
                table["rows"] = list(reversed(table["rows"]))
        changes.append(reverse)
    return snapshot_of(*changes), stated(**statements)


@pytest.mark.parametrize("seed", SEEDS)
def test_the_method_and_the_reference_agree_on_135_perturbed_snapshots_per_seed(seed):
    rng = random.Random(9300 + seed)
    parted, yields, phrases = [], 0, set()
    for active in SUBSETS:
        snapshot, assumptions = variant(active, rng)
        found = disagreements(snapshot, assumptions)
        if found:
            parted.append((active, found))
        yields += recalculated(YIELD, snapshot, assumptions) is not None
        phrases |= applicable_reasons(snapshot, assumptions)
    assert not parted, parted[:2]
    # The search is not empty: some variants show a yield, and nearly every design phrase occurs in each seed.
    assert yields >= 1 and len(phrases) >= len(PHRASES) - 1


def test_the_first_seeds_of_the_search_reach_every_design_phrase():
    phrases = set()
    for seed in range(4):
        rng = random.Random(9300 + seed)
        for active in SUBSETS:
            phrases |= applicable_reasons(*variant(active, rng))
    assert phrases == set(PHRASES)


def test_the_search_covers_more_than_5000_snapshots():
    assert len(SEEDS) * len(SUBSETS) == 5400


def _dotted_places(snapshot, assumptions):
    """The places in which a variant names a class with a dot (decision 97)."""
    found = set()
    for row in (row for table in snapshot.tables for row in table.rows):
        name = row.metric_id.partition("@")[0]
        for place, prefix in (("share-count row", "shares_outstanding."), ("price row", "closing_price.")):
            if name.startswith(prefix) and "." in name.removeprefix(prefix):
                found.add(place)
    for item in assumptions.assumptions:
        name = item.assumption_id
        if name.startswith("listed.") and "." in name.removeprefix("listed."):
            found.add("listed statement")
        if name.startswith("conversion_ratio.") and name.removeprefix("conversion_ratio.").count(".") > 1:
            found.add("ratio name")
    return found


def test_the_search_names_a_class_with_a_dot_in_each_place_a_class_is_named():
    places = set()
    for seed in range(4):
        rng = random.Random(9300 + seed)
        for active in SUBSETS:
            places |= _dotted_places(*variant(active, rng))
    assert places == {"share-count row", "price row", "listed statement", "ratio name"}


def _with_a_dotted_name(snapshot, assumptions, number):
    """Name a class with a dot in one carrier of a variant already built: a count row, a price row, a statement or a ratio."""
    name = f"probe{number}.x"
    document = snapshot.model_dump()
    table = next(table for table in document["tables"] if table["table_id"] == "share_counts")
    market = next(table for table in document["tables"] if table["table_id"] == "market")
    kind = number % 4
    if kind == 0:
        table["rows"] = (*table["rows"], count_row(name, 20))
    elif kind == 1:
        market["rows"] = (*market["rows"], price_row(name, "4.00"))
    elif kind == 2:
        said = {"assumption_id": f"listed.{name}", "origin": "user_supplied", "rationale": "Stated by the analyst",
                "author": "analyst-a", "value_type": "boolean", "value": True}
        assumptions = assumptions.model_copy(update={"assumptions": (*assumptions.assumptions, Assumption.model_validate(said))})
    else:
        # A ratio name whose two class names hold a dot reads two ways, so it is refused by its name.
        said = {"assumption_id": "conversion_ratio.ordinary.b.c", "origin": "user_supplied", "rationale": "Stated",
                "author": "analyst-a", "value_type": "decimal", "value": D(2)}
        assumptions = assumptions.model_copy(update={"assumptions": (*assumptions.assumptions, Assumption.model_validate(said))})
    return type(snapshot).model_validate(document), assumptions


DOTTED_SEEDS = SEEDS[:4]


@pytest.mark.parametrize("seed", DOTTED_SEEDS)
def test_the_method_and_the_reference_agree_when_every_variant_of_the_search_names_a_class_with_a_dot(seed):
    # Decision 97 on every variant of the search: a class named with a dot is refused wherever it is named,
    # and both routes still agree and leave no figure for the four outputs of the market side.
    rng = random.Random(9300 + seed)
    for active in SUBSETS:
        snapshot, assumptions = variant(active, rng)
        dotted, said = _with_a_dotted_name(snapshot, assumptions, rng.randrange(10_000))
        assert _dotted_places(dotted, said), active
        assert not disagreements(dotted, said), active
        assert [recalculated(name, dotted, said) for name in (*MARKET_OUTPUTS, YIELD)] == [None] * 4, active
        reason = outputs_of(run_of(dotted, said))[MARKET_VALUE].reason
        assert "with a dot" in reason and ("probe" in reason or "conversion_ratio.ordinary.b.c" in reason), reason


def test_four_seeds_name_a_class_with_a_dot_in_each_place_a_class_is_named():
    # The refusal is a rule about names, so the four carriers are what the search must reach; the other
    # seeds repeat the same 135 switch patterns with other random numbers, which a name rule does not read.
    places = set()
    for seed in DOTTED_SEEDS:
        rng = random.Random(9300 + seed)
        for active in SUBSETS:
            snapshot, assumptions = variant(active, rng)
            places |= _dotted_places(*_with_a_dotted_name(snapshot, assumptions, rng.randrange(10_000)))
    assert places == {"share-count row", "price row", "listed statement", "ratio name"}


def test_a_dotted_count_row_takes_no_part_in_choosing_the_latest_report():
    # The refused row is no count of an earlier report's class, so it neither makes that report later nor
    # says that the latest report leaves a class behind (decisions 55, 84 and 85).
    snapshot = snapshot_of(adding("share_counts", count_row("a.b", 20, report="annual.2024-12-31", as_of=date(2024, 12, 31))),
                           adding("share_counts", count_row("b.c", 5, published=date(2026, 3, 1))))
    outputs = outputs_of(run_of(snapshot))
    reason = outputs[MARKET_VALUE].reason
    assert outputs[MARKET_VALUE].status == "withheld"
    assert "'shares_outstanding.a.b@annual.2024-12-31'" in reason and "'shares_outstanding.b.c@annual.2025-12-31'" in reason
    assert "follow the latest report" not in reason and "neither is later" not in reason
    assert applicable_reasons(snapshot, stated()) == frozenset()


def test_two_periods_that_end_on_the_latest_date_say_only_that_the_year_is_not_validated():
    # Decision 101: the yield says "year not validated" with the fault named and not also "FCF withheld".
    snapshot = snapshot_of(numerator(results(), [
        row | {"observation_date": date(2025, 12, 30)} for row in results(label="FY2025A", tag=".again")]))
    assert applicable_reasons(snapshot, stated()) == {NOT_VALIDATED} == leading_phrases(snapshot, stated())
    output = outputs_of(run_of(snapshot))[YIELD]
    # The yield shows no figure, and its one design phrase is "year not validated" with the period named.
    assert (output.value, output.status) == (None, "withheld")
    assert "year not validated" in output.reason and "FY2025A" in output.reason
    assert "FCF withheld" not in output.reason


def test_a_price_row_with_a_dot_in_another_currency_is_refused_and_is_not_compared_with_the_currency_of_fcf():
    # Decision 102: a refused price row values nothing, so its currency is not compared with the currency of FCF
    # (decision 88). "currencies differ" is absent beside the refusal that names the class, in both routes; the
    # class still has a price and no share count, so the market value is missing.
    changes, statements, named = DOTTED["price-row-in-another-currency-with-a-dot"]
    snapshot, assumptions = snapshot_of(*changes), stated(**statements)
    assert applicable_reasons(snapshot, assumptions) == {MISSING}
    assert leading_phrases(snapshot, assumptions) == {MISSING}
    reason = outputs_of(run_of(snapshot, assumptions))[YIELD].reason
    assert all(text in reason for text in (*named, "with a dot"))
    assert DIFFER not in reason
    # The same price row under a class name without a dot is read, so its currency is compared.
    undotted = snapshot_of(adding("market", price_row("preference", "5.00", currency="YYY")))
    assert applicable_reasons(undotted, stated()) == {MISSING, DIFFER}
    assert DIFFER in outputs_of(run_of(undotted))[YIELD].reason


# The change of the yield between two dates (requirement 4.3)


@dataclass(frozen=True)
class Attribution:
    """Why the yield changed between two dates, in percentage points. The three effects add to `change`."""

    change: Fraction
    numerator_effect: Fraction  # the change of parent FCF at the earlier market value
    market_value_effect: Fraction  # the change of the market value at the earlier parent FCF
    joint_effect: Fraction  # the remainder: both changing at once, and the rounding of the two stated yields
    attributed_to: str  # "numerator", "equity market value", "both" or "neither"
    fiscal_periods: tuple[str, str]
    period_ends: tuple[date, date]
    market_dates: tuple[date, date]


@dataclass(frozen=True)
class NotAttributed:
    reason: str


def _single(output):
    return Fraction(output.value) * Fraction(10) ** output.context.scale


def attribute(earlier, later):
    """Attribute the change of the yield between two runs of the method from their own outputs.

    With parent FCF N and the equity market value D in single currency units, the yield
    is 100 x N / D. Its change from date 0 to date 1 splits into the effect of the numerator
    at the earlier market value, 100 x (N1 - N0) / D0, the effect of the market value at
    the earlier numerator, 100 x N0 x (1 / D1 - 1 / D0), and the remainder. A change is
    attributed by what moved, the numerator or the market value or both. Only verified
    figures are attributed: a shown figure that the recalculation did not confirm is no fact.
    """
    for when, outputs in (("earlier", earlier), ("later", later)):
        if outputs[YIELD].value is None:
            return NotAttributed(f"the yield of the {when} date is withheld: {outputs[YIELD].reason}")
    for when, outputs in (("earlier", earlier), ("later", later)):
        unverified = [name for name in (PARENT_FCF, MARKET_VALUE, YIELD) if outputs[name].status != "verified"]
        if unverified:
            return NotAttributed(f"{', '.join(unverified)} of the {when} date is not verified")
    if {outputs[name].context.currency for outputs in (earlier, later) for name in (PARENT_FCF, MARKET_VALUE)} != {
            earlier[PARENT_FCF].context.currency}:
        return NotAttributed("the two yields are stated in different currencies")
    n0, n1 = _single(earlier[PARENT_FCF]), _single(later[PARENT_FCF])
    d0, d1 = _single(earlier[MARKET_VALUE]), _single(later[MARKET_VALUE])
    change = Fraction(later[YIELD].value) - Fraction(earlier[YIELD].value)
    numerator_effect = 100 * (n1 - n0) / d0
    market_value_effect = 100 * n0 * (1 / d1 - 1 / d0)
    # A class is named by its inputs having moved, not by its first-order effect: with an earlier
    # parent FCF of zero the market value effect is zero although the price moved.
    moved = {"numerator": n1 != n0, "equity market value": d1 != d0}
    named = [name for name, has_moved in moved.items() if has_moved]
    return Attribution(
        change, numerator_effect, market_value_effect, change - numerator_effect - market_value_effect,
        "both" if len(named) == 2 else named[0] if named else "neither",
        (earlier[PARENT_FCF].context.fiscal_period, later[PARENT_FCF].context.fiscal_period),
        (earlier[PARENT_FCF].context.period_end, later[PARENT_FCF].context.period_end),
        (earlier[MARKET_VALUE].context.period_end, later[MARKET_VALUE].context.period_end),
    )


def identity_on(observed):
    """The example's issuer and listing on another observation date."""
    decided = datetime.combine(observed, time(16, 0), tzinfo=UTC)
    return tables.Identity(
        bundle_id=f"bundle-synthetic-issuer-a-{observed}", frozen_at=decided + timedelta(minutes=5),
        cutoff=EvaluationCutoff(observation_date=observed, decision_at=decided, evaluated_at=decided,
                                session_timezone="UTC"),
        entity_id=IDENTITY.entity_id, listing_id=IDENTITY.listing_id)


def priced(value):
    """The closing price of the observation date changed, in the rows the builder dates."""
    def change(by_table):
        for row in by_table["market"]["rows"]:
            if row["metric_id"].startswith("closing_price."):
                row["value"] = D(value)
    return change


def dated_yield(observed, *changes, assumptions=None):
    """The verified outputs of the method on one observation date."""
    run = run_of(snapshot_of(*changes, identity=identity_on(observed)), assumptions,
                 created_at=datetime.combine(observed + timedelta(days=1), time(9, 0), tzinfo=UTC))
    return outputs_of(run)


# The fiscal year 2026 as its annual report states it a year later: FCF 60, the same profit, the same 100
# million shares in the report of that year.
FY2026_RESULTS = numerator(results(label="FY2026", start=date(2026, 1, 1), end=date(2026, 12, 31), fcf=60))
FY2026_COUNT = holding("share_counts", count_row(report="annual.2026-12-31", as_of=date(2026, 12, 31)))
FY2026_STATED = {"report": "annual.2026-12-31"}
LATER_IN_THE_YEAR, A_YEAR_LATER = date(2026, 6, 30), date(2027, 3, 31)


@pytest.fixture(scope="module")
def first_date():
    outputs = dated_yield(OBSERVED)
    assert outputs[YIELD].value == D("6.75") and outputs[YIELD].status == "verified"
    return outputs


def test_a_change_of_price_alone_is_attributed_to_the_equity_market_value(first_date):
    later = dated_yield(LATER_IN_THE_YEAR, priced("9.50"))
    # The same fiscal year and 100 million shares at 9.50: 51.3 / 950 = 5.4 percent.
    assert (later[MARKET_VALUE].value, later[PARENT_FCF].value, later[YIELD].value) == (D(950), D("51.3"), D("5.4"))
    assert later[YIELD].status == "verified"
    found = attribute(first_date, later)
    assert (found.change, found.numerator_effect, found.market_value_effect, found.joint_effect) == (
        Fraction("-1.35"), 0, Fraction("-1.35"), 0)
    assert found.attributed_to == "equity market value"
    assert found.fiscal_periods == ("FY2025", "FY2025")
    assert found.market_dates == (OBSERVED, LATER_IN_THE_YEAR)


def test_a_new_fiscal_year_at_an_unchanged_price_is_attributed_to_the_numerator(first_date):
    later = dated_yield(A_YEAR_LATER, FY2026_RESULTS, FY2026_COUNT, assumptions=stated(**FY2026_STATED))
    # Parent FCF of 60 x 57 / 60 = 57 over the unchanged 760: 7.5 percent.
    assert (later[MARKET_VALUE].value, later[PARENT_FCF].value, later[YIELD].value) == (D(760), D(57), D("7.5"))
    assert later[YIELD].status == "verified"
    found = attribute(first_date, later)
    assert (found.change, found.numerator_effect, found.market_value_effect, found.joint_effect) == (
        Fraction("0.75"), Fraction("0.75"), 0, 0)
    assert found.attributed_to == "numerator"
    assert found.fiscal_periods == ("FY2025", "FY2026")
    assert found.period_ends == (date(2025, 12, 31), date(2026, 12, 31))
    assert found.market_dates == (OBSERVED, A_YEAR_LATER)


def test_a_new_fiscal_year_and_a_new_price_are_attributed_to_both_with_their_joint_effect(first_date):
    later = dated_yield(A_YEAR_LATER, FY2026_RESULTS, FY2026_COUNT, priced("8.00"), assumptions=stated(**FY2026_STATED))
    assert (later[MARKET_VALUE].value, later[PARENT_FCF].value, later[YIELD].value) == (D(800), D(57), D("7.125"))
    found = attribute(first_date, later)
    # 100 x 5.7 / 760, then 100 x 51.3 x (1 / 800 - 1 / 760), then 100 x 5.7 x (1 / 800 - 1 / 760).
    assert (found.numerator_effect, found.market_value_effect, found.joint_effect) == (
        Fraction("0.75"), Fraction("-0.3375"), Fraction("-0.0375"))
    assert found.change == Fraction("0.375") == found.numerator_effect + found.market_value_effect + found.joint_effect
    assert found.attributed_to == "both"


def test_a_new_price_beside_a_zero_earlier_parent_fcf_is_attributed_to_both():
    earlier, later = dated_yield(OBSERVED, numerator(fcf=0)), dated_yield(LATER_IN_THE_YEAR, priced("9.50"))
    found = attribute(earlier, later)
    # The yield rises from 0 to 5.4 although the market value rose: without the new price it would be 6.75.
    assert (found.numerator_effect, found.market_value_effect, found.joint_effect) == (Fraction("6.75"), 0, Fraction("-1.35"))
    assert found.attributed_to == "both"


def test_an_unverified_yield_is_not_attributed(first_date):
    # The double reads any status row as validated, so it shows a yield the reference gives no figure for.
    run = run_of(snapshot_of(numerator(validation_status=0), identity=identity_on(LATER_IN_THE_YEAR)),
                 method=Mutant((numerator_module, "_status_reason", lambda label, found: None)))
    assert outputs_of(run)[YIELD].status == "unverified"
    assert isinstance(attribute(first_date, outputs_of(run)), NotAttributed)


def test_the_three_effects_add_to_the_change_of_the_stated_yields_when_a_yield_does_not_terminate(first_date):
    later = dated_yield(A_YEAR_LATER, numerator(results(label="FY2026", start=date(2026, 1, 1), end=date(2026, 12, 31),
                                                        fcf=61, net_income=7, net_income_nci=1)),
                        FY2026_COUNT, priced("7.70"), assumptions=stated(**FY2026_STATED))
    assert later[YIELD].status == "verified"
    found = attribute(first_date, later)
    assert found.numerator_effect + found.market_value_effect + found.joint_effect == found.change
    assert found.change == Fraction(later[YIELD].value) - Fraction("6.75")
    # The remainder is the joint term but for the rounding of the later yield at its 38th digit.
    n0, n1, d0, d1 = Fraction("51.3"), Fraction(later[PARENT_FCF].value), 760, 770
    assert abs(found.joint_effect - 100 * (n1 - n0) * (Fraction(1, d1) - Fraction(1, d0))) <= Fraction(1, 10**37)
    assert found.attributed_to == "both"


def test_two_equal_yields_are_attributed_to_neither(first_date):
    found = attribute(first_date, dated_yield(LATER_IN_THE_YEAR))
    assert (found.change, found.attributed_to) == (0, "neither")


@pytest.mark.parametrize(("changes", "words"), [
    ((numerator(validation_status=0),), NOT_VALIDATED),
    ((holding("share_counts", count_row(value=0)),), NONPOSITIVE),
    ((numerator(fcf=None),), FCF_WITHHELD),
], ids=["not-validated", "no-denominator", "fcf-withheld"])
def test_a_withheld_yield_on_either_date_gives_no_attribution_and_says_why(first_date, changes, words):
    withheld = dated_yield(LATER_IN_THE_YEAR, *changes)
    for pair, when in (((first_date, withheld), "later"), ((withheld, first_date), "earlier")):
        found = attribute(*pair)
        assert isinstance(found, NotAttributed)
        assert found.reason.startswith(f"the yield of the {when} date is withheld: {words}")


def test_yields_in_two_currencies_are_not_attributed(first_date):
    xxx = {line: {"currency": "XXX"} for line in LINES}

    def in_xxx(by_table):
        for row in by_table["market"]["rows"]:
            row["context"]["currency"] = "XXX"
    later = dated_yield(LATER_IN_THE_YEAR, numerator(context=xxx), in_xxx)
    assert later[YIELD].value == D("6.75")
    assert attribute(first_date, later) == NotAttributed("the two yields are stated in different currencies")


# The modules


def imported_modules(path, package):
    """Every module a source file imports, with relative imports resolved against its package."""
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            source = resolve_name("." * node.level + (node.module or ""), package)
            names.add(source)
            names.update(f"{source}.{alias.name}" for alias in node.names)
    return names


@pytest.mark.parametrize("module", [reference_module, market_reference_module], ids=["reference", "market-support"])
def test_the_reference_modules_import_nothing_from_the_method_package(module):
    path = Path(module.__file__)
    imported = imported_modules(path, module.__name__.rpartition(".")[0])
    assert f"{PACKAGE}.contracts.v2.inputs" in imported
    assert not [name for name in imported if name.startswith(f"{PACKAGE}.models")]
    # The only module of its own folder a reference module reads is the yield's market support.
    own_folder = {name for name in imported if name.startswith(f"{PACKAGE}.verification.issuer.")}
    assert {name.split(".")[4] for name in own_folder} <= {"equity_fcf_yield_market_reference"}
    tree = ast.parse(path.read_text(encoding="utf-8"))
    called = {node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", "")
              for node in ast.walk(tree) if isinstance(node, ast.Call)}
    assert called.isdisjoint({"__import__", "import_module", "exec", "eval"})


def test_loading_the_reference_loads_no_module_of_the_method_package():
    script = (
        "import sys\n"
        f"import {reference_module.__name__} as module\n"
        "module.equity_fcf_yield_reference()\n"
        f"print(*sorted(name for name in sys.modules if name.startswith('{PACKAGE}.models.issuer')))\n"
    )
    root = Path(reference_module.__file__).parents[4]
    done = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, check=True,
                          env={"PYTHONPATH": str(root)}, timeout=120)
    assert done.stdout.strip() == ""


def test_the_import_check_finds_an_import_of_the_method_package(tmp_path):
    path = tmp_path / "reference.py"
    path.write_text("from ...models.issuer.equity_fcf_yield_inputs import MISSING\nfrom ...models import issuer\n",
                    encoding="utf-8")
    found = imported_modules(path, reference_module.__name__.rpartition(".")[0])
    assert f"{PACKAGE}.models.issuer.equity_fcf_yield_inputs" in found and f"{PACKAGE}.models.issuer" in found


def test_the_reasons_the_reference_names_are_the_words_of_design_section_6():
    assert {reference_module.FCF_WITHHELD, reference_module.NOT_VALIDATED, reference_module.UNDEFINED,
            reference_module.OUTSIDE, reference_module.INCOMPLETE, market_reference_module.MISSING,
            market_reference_module.NONPOSITIVE, market_reference_module.NO_RATIO,
            market_reference_module.DIFFER} == set(PHRASES)
