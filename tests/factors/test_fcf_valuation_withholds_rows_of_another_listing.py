"""`issuer_fcf_valuation@1` withholds every output when a year table holds a row of another listing.

The five year tables hold verified annual FCF results as predecessor rows, and a predecessor
row names a listing as its entity. The valuation adds five years of one issuer's cash flows,
so a row of another listing is not that issuer's year, whatever it agrees with (owner
decision 72, which extends decision 53 to the valuation). The listing the rows must name is
the snapshot's own, which the snapshot records in its provenance. Before this rule the method
refused only rows of more than one listing, and a valuation whose rows were all of one other
listing stated figures that nothing verified.

The reference gives no figure for such rows (decision 67), so the saved evidence states none.
Each case here is run through the installed lifecycle with the reference bound and states:
every output withheld with the listing found and the snapshot's own named; no reference
figure; and a method without the check shows figures that stay unverified.

Tables come from the shared builder under `.kiro/specs/equity-analysis-storybook/input-mapping.md`.
"Verified" is not "validated": no anchor is read here.
"""

from decimal import Decimal as D

import pytest
import qopenbb_data.modeling.models.issuer.fcf_valuation_inputs as inputs_module
from qopenbb_data.modeling.contracts.v2 import InputSnapshotV2
from qopenbb_data.modeling.models.issuer.fcf_valuation import OUTPUT_IDS
from test_fcf_valuation_independent_recalculation import (
    IDENTITY,
    NO_FIGURE,
    dropped,
    evidence_of,
    of_listing,
    recalculated,
    restated,
    run_of,
    snapshot_of,
    stated,
    statuses_of,
    values_of,
)

OTHER, THIRD = "SYNB.TEST", "SYNC.TEST"
OWN = f"the snapshot's own listing '{IDENTITY.listing_id}'"
BELONG = "Rows of the projected years belong to"


def both(*changes):
    """Two changes of the year tables applied together."""
    return lambda by_table: [change(by_table) for change in changes]


# How the year tables come to hold rows that are not the snapshot's own listing, and what the
# reason then names: the listing found and the snapshot's own.
FOREIGN = {
    "every-row-of-another-listing": (of_listing(OTHER), [f"{BELONG} listing '{OTHER}'", OWN]),
    "one-row-of-another-listing-beside-the-own": (restated(2, "fcf", entity_id=OTHER),
                                                  [f"{BELONG} listing '{OTHER}'", OWN]),
    "rows-of-two-other-listings": (
        both(of_listing(OTHER, years=(1, 2, 3)), of_listing(THIRD, years=(4, 5))),
        [f"{BELONG} listing '{OTHER}' and listing '{THIRD}'", OWN]),
    "a-foreign-row-in-a-year-that-is-otherwise-unreadable": (
        both(restated(2, "fcf", entity_id=OTHER), dropped(2, "net_borrowing")),
        [f"{BELONG} listing '{OTHER}'", OWN, "Projected year 2 supplies no 'net_borrowing'"]),
    "a-foreign-row-under-a-line-the-valuation-does-not-read": (
        restated(2, "fcf", metric_id="issuer_annual_fcf.asset_sale_proceeds", entity_id=OTHER),
        [f"{BELONG} listing '{OTHER}'", OWN, "does not read"]),
}
CASES = list(FOREIGN)


@pytest.mark.parametrize("case", CASES)
def test_every_valuation_output_is_withheld_with_the_listing_found_and_the_snapshots_own_named(case):
    change, named = FOREIGN[case]
    run = run_of(snapshot_of(change), stated())
    assert {output.output_id for output in run.outputs} == set(OUTPUT_IDS)
    for output in run.outputs:
        assert (output.value, output.status, output.context) == (None, "withheld", None), output.output_id
        assert all(text in output.reason for text in named), output.reason


@pytest.mark.parametrize("case", CASES)
def test_the_reference_gives_no_figure_for_a_year_table_with_a_row_of_another_listing(case):
    # Decision 67: a figure built on another listing's rows is not stored, so none is stated.
    snapshot = snapshot_of(FOREIGN[case][0])
    assert all(recalculated(name, snapshot, stated()) is None for name in OUTPUT_IDS)
    evidence = evidence_of(run_of(snapshot, stated()))
    assert {item.status for item in evidence.values()} == {"unavailable"}
    assert {item.explanation for item in evidence.values()} == {NO_FIGURE}


def test_a_valuation_whose_rows_are_all_of_the_snapshots_own_listing_shows_its_figures():
    run = run_of(snapshot_of(), stated())
    assert set(statuses_of(run).values()) == {"verified"}
    assert values_of(run)["equity_value"].quantize(D("0.01")) == D("939.92")
    assert BELONG not in {output.reason for output in run.outputs}


def test_a_snapshot_that_records_no_listing_withholds_every_output_and_leaves_the_reference_no_figure():
    document = snapshot_of().model_dump()
    document["provenance"]["query"] = [pair for pair in document["provenance"]["query"] if pair[0] != "listing_id"]
    snapshot = InputSnapshotV2.model_validate(document)
    run = run_of(snapshot, stated())
    assert {output.status for output in run.outputs} == {"withheld"}
    assert all("the snapshot records no listing of its own" in output.reason for output in run.outputs)
    assert all(recalculated(name, snapshot, stated()) is None for name in OUTPUT_IDS)


@pytest.mark.parametrize("case", ["every-row-of-another-listing", "one-row-of-another-listing-beside-the-own"])
def test_a_method_without_the_check_shows_figures_that_stay_unverified(case, monkeypatch):
    # The double: the same reading with the listing check removed. The reference still gives no
    # figure, so nothing the method shows is verified; the test that states the withholding fails.
    monkeypatch.setattr(inputs_module, "_listing_faults", lambda tables, listing: [])
    run = run_of(snapshot_of(FOREIGN[case][0]), stated())
    assert set(values_of(run).values()) != {None}
    assert set(statuses_of(run).values()) == {"unverified"}
    assert {item.status for item in run.verification} == {"unavailable"}
