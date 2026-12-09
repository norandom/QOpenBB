"""Forecast year one is withheld when a row of table `last_actual_year` belongs to another listing.

Year one starts from the last actual year's validation status and closing net operating
working capital, which reach it as predecessor rows. A predecessor row names a listing as its
entity, so the status and the closing balance of another listing are not this issuer's own year,
whatever they agree with (owner decision 95, which extends decision 53 to these rows). Before
this rule such rows started year one, and its FCF of 55 was verified.

Each case runs the year through the installed lifecycle with the reference bound and states:
year one withheld with the row named and FCF hidden; the reference gives no figure; and a
method without the check shows an FCF that stays unverified. An actual year reads no
predecessor and is unchanged. The account-set check is not touched (decision 96).

Tables come from the shared builder under `.kiro/specs/equity-analysis-storybook/input-mapping.md`.
"Verified" is not "validated": a projected year has no report to tie to.
"""

from decimal import Decimal as D

import pytest
import qopenbb_data.modeling.models.issuer.annual_fcf_projection as projection_module
from fixtures import issuer_example_tables as tables
from qopenbb_data.modeling.contracts.v2 import InputSnapshotV2
from test_annual_fcf_projected_years_independent_recalculation import REFERENCE, recalculated
from test_annual_fcf_projected_years_start_from_a_validated_year import (
    CLOSING,
    IDENTITY,
    P1,
    STATUS,
    Y3,
    actual_run,
    assumptions_of,
    changed,
    output_of,
    parents,
    run,
    run_of,
    snapshot_of,
    values,
    withheld_reason,
)

OTHER, THIRD = "SYNB.TEST", "SYNC.TEST"
PARENT = "issuer_annual_fcf."
START = "Forecast year one starts only from the snapshot's own last actual year"


def of_another_listing(rows, *lines, listing=OTHER):
    """The predecessor rows with those named by their line stated for another listing."""
    return [changed(row, entity_id=listing) if row.metric_id.removeprefix(PARENT) in lines else row for row in rows]


def unread_row():
    """A predecessor row under a line that year one does not read, here FCF, of another listing."""
    (row,) = tables.annual_fcf_rows(IDENTITY, Y3, table_id="last_actual_year", output_ids=("fcf",))
    return changed(row, entity_id=OTHER)


# The rows of table `last_actual_year` in each case, and the rows the reason names as `(line, listing)`.
LAST_ACTUAL = {
    "only-the-status-of-another-listing": (of_another_listing(parents(), STATUS), [(STATUS, OTHER)]),
    "only-the-closing-of-another-listing": (of_another_listing(parents(), CLOSING), [(CLOSING, OTHER)]),
    "both-of-another-listing": (of_another_listing(parents(), STATUS, CLOSING), [(STATUS, OTHER), (CLOSING, OTHER)]),
    "the-status-of-one-and-the-closing-of-another": (
        of_another_listing(of_another_listing(parents(), STATUS), CLOSING, listing=THIRD),
        [(STATUS, OTHER), (CLOSING, THIRD)]),
    "a-row-under-a-line-year-one-does-not-read": ([*parents(), unread_row()], [("fcf", OTHER)]),
}
CASES = list(LAST_ACTUAL)


def named(line, listing):
    return (f"{START}: '{PARENT}{line}' in table 'last_actual_year' is a row of the listing '{listing}' "
            f"and not of the snapshot's own listing '{IDENTITY.listing_id}'")


@pytest.mark.parametrize("case", CASES)
def test_year_one_is_withheld_with_each_row_of_another_listing_named(case):
    last_actual, rows = LAST_ACTUAL[case]
    result = run(P1, last_actual=last_actual)
    # `withheld_reason` states that no output has a value, so FCF is hidden with the rest of the year.
    reason = withheld_reason(result)
    for line, listing in rows:
        assert named(line, listing) in reason
    assert START in reason
    # The reason of a withheld year is one text; the own listing is named with every foreign row.
    assert reason.count(START) == len(rows)


@pytest.mark.parametrize("case", CASES)
def test_the_reference_gives_no_figure_for_a_year_one_started_from_another_listings_rows(case):
    # Decision 67: a forecast that rests on another listing's year has no figure to store.
    last_actual = LAST_ACTUAL[case][0]
    snapshot, assumptions = snapshot_of(P1, None, last_actual), assumptions_of(P1)
    assert all(calculate(snapshot, assumptions) is None for calculate in REFERENCE.calculations.values())
    assert recalculated(P1, last_actual=last_actual) is None


def test_year_one_from_the_snapshots_own_two_rows_verifies_at_fcf_55():
    result = run(P1)
    assert (output_of(result, "fcf").status, values(result)["fcf"]) == ("verified", 55)
    assert START not in {output.reason for output in result.outputs}


@pytest.mark.parametrize("case", CASES)
def test_a_method_without_the_check_shows_an_fcf_that_stays_unverified(case, monkeypatch):
    # The double: the same method with the listing check removed. The reference still gives no
    # figure, so the FCF it shows is not verified; the test that states the withholding fails.
    monkeypatch.setattr(projection_module, "_listing_faults", lambda held, listing: [])
    result = run(P1, last_actual=LAST_ACTUAL[case][0])
    fcf = output_of(result, "fcf")
    assert (fcf.status, fcf.value) == ("unverified", 55)
    evidence = next(item for item in result.verification if item.output_id == "fcf")
    assert evidence.status == "unavailable"


def test_a_snapshot_that_records_no_listing_does_not_start_the_forecast():
    # Without a recorded listing no predecessor row can be the snapshot's own.
    document = snapshot_of(P1).model_dump()
    document["provenance"]["query"] = [pair for pair in document["provenance"]["query"] if pair[0] != "listing_id"]
    result = run_of(InputSnapshotV2.model_validate(document), assumptions_of(P1))
    assert set(values(result).values()) == {None}
    assert all("the snapshot records no listing of its own" in output.reason for output in result.outputs)
    snapshot = InputSnapshotV2.model_validate(document)
    assert all(calculate(snapshot, assumptions_of(P1)) is None for calculate in REFERENCE.calculations.values())


def test_an_actual_year_reads_no_predecessor_and_is_unchanged_by_rows_of_another_listing():
    # An actual year's `last_actual_year` table is empty; rows put there are read by no rule of the year.
    plain, beside = actual_run(Y3), actual_run(Y3, of_another_listing(parents(), STATUS, CLOSING))
    assert plain.outputs == beside.outputs and plain.trace == beside.trace
    assert (values(plain)["fcf"], values(plain)["validation_status"]) == (D(54), D(1))
