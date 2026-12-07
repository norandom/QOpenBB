"""`issuer_annual_fcf@1` takes every figure of a fiscal year from one report.

A later report restates a year in its comparative column, usually without that year's
opening balances. Mixing its figures with the original report's would difference a
closing balance of one basis against an opening balance of another and show a working
capital release that never happened. These tests check that the reading chooses the
latest supplied report that shows the year (a flow of the year, an operating account and
both balances of every operating account it supplies), keeps every other report's version apart, and withholds a
year no report shows on one basis. They also check that the rows are the snapshot's own year
and issuer, as the snapshot records its slice.

Tables come from the shared builder under `.kiro/specs/equity-analysis-storybook/input-mapping.md`.
"""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal as D

import pytest
from fixtures import issuer_example_data as data
from fixtures import issuer_example_tables as tables
from qopenbb_data.modeling.contracts.inputs import AssumptionSet
from qopenbb_data.modeling.contracts.v2 import InputSnapshotV2, ModelRunV2, ObservationV2, OutputResultV2
from qopenbb_data.modeling.models.issuer.annual_fcf import AnnualFcf
from qopenbb_data.modeling.models.issuer.annual_fcf_lines import read_year
from qopenbb_data.modeling.models.protocol_v2 import CandidateResultV2
from qopenbb_data.modeling.validation.lifecycle import evaluate_run

IDENTITY = tables.EXAMPLE_IDENTITY
Y1, Y2, Y3 = data.ACTUAL_YEARS
P1 = data.PROJECTED_YEARS[0]
ORIGINAL, LATER = "annual.2024-12-31", "annual.2025-12-31"
SLICE_FIELDS = ("entity_id", "fiscal_period", "period_end")


def report(kind, year, published=None):
    return tables.Report(kind=kind, period_end=year.period_end, title=f"Synthetic {kind} report", published=published)


def version(year, of, *, opening=True, **restated):
    """The year's house lines as the report `of` states them, with `restated` flows changed."""
    return list(tables.house_line_rows(IDENTITY, year, report=of, opening=opening,
                                       restated={name: D(value) for name, value in restated.items()}))


def named(rows, name):
    return [row for row in rows if row.metric_id.partition("@")[0] == name]


def changed(row, context=None, **fields):
    """The row with fields or parts of its financial context changed, rebuilt through the contract."""
    document = row.model_dump() | fields
    document["context"] |= context or {}
    return ObservationV2.model_validate(document)


def replacing(rows, old, new):
    return [new if row is old else row for row in rows]


def snapshot_of(rows, year=Y2, *, ordered=True, without_slice=()):
    """The year's builder snapshot with its house line table replaced, rebuilt through the contract."""
    built = tables.projected_year_snapshot if year.projected else tables.actual_year_snapshot
    document = built(IDENTITY, year).model_dump()
    document["provenance"]["query"] = [item for item in document["provenance"]["query"] if item[0] not in without_slice]
    for item in document["tables"]:
        if item["table_id"] == "house_lines":
            item["rows"] = [row.model_dump() for row in (sorted(rows, key=lambda row: row.record_id) if ordered else rows)]
    return InputSnapshotV2.model_validate(document)


def statements_about(year, report_id):
    """The year's stated absences, bound to the report whose identity is the set's version."""
    return AssumptionSet.model_validate(tables.actual_year_assumptions(year).model_dump() | {"version": report_id})


def reading_of(rows, year=Y2, report_id=None):
    assumptions = statements_about(year, report_id) if report_id else tables.actual_year_assumptions(year)
    return read_year(snapshot_of(rows, year), assumptions)


def latest_of(rows, year=Y2):
    """The report read when the stated absences name no supplied report, so that none is complete.

    The order of the reports alone then decides, and the missing statements withhold the year.
    """
    reading = reading_of(rows, year, report_id="annual.1999-12-31")
    assert len(reading.faults) == len(year.stated_absent)
    return reading.report_id


def only_fault(rows, year=Y2):
    (fault,) = reading_of(rows, year).faults
    return fault


def named_in(fault):
    """The lines a fault names after its colon."""
    return fault.rpartition(": ")[2].split(", ")


def cash_effects(reading):
    return sum(line.cash_effect for line in reading.lines.values() if line.cash_effect is not None)


# Another report's version of the year


def test_a_restated_prior_year_row_from_a_later_report_is_kept_apart_as_a_prior_version():
    later = tables.house_line_rows(IDENTITY, Y2, report=tables.annual_report(Y3), restated={"net_income": D(57)},
                                   opening=False)
    reading = read_year(tables.actual_year_snapshot(IDENTITY, Y2, other_versions=later), tables.actual_year_assumptions(Y2))
    # The later report shows the year without its opening balances, so the year is read from its own report.
    assert reading.faults == () and reading.report_id == ORIGINAL
    assert reading.lines["net_income"].value == Y2.flows["net_income"] != D(57)
    assert cash_effects(reading) == D(59)
    # The other version is returned as supplied, row for row, and no line cites one of its rows.
    assert list(reading.other_versions) == [LATER]
    assert reading.other_versions[LATER] == tuple(sorted(later, key=lambda row: row.record_id))
    (restated,) = named(reading.other_versions[LATER], "net_income")
    assert restated.value == D(57)
    cited = {record_id for line in reading.lines.values() for record_id in line.record_ids}
    assert cited and all(ORIGINAL in record_id for record_id in cited)
    assert cited.isdisjoint(row.record_id for row in later)


def test_a_year_from_one_report_has_no_prior_version():
    reading = read_year(tables.actual_year_snapshot(IDENTITY, Y2), tables.actual_year_assumptions(Y2))
    assert reading.faults == () and reading.other_versions == {}


def test_every_figure_comes_from_the_chosen_report_and_none_from_the_other():
    rows = [*version(Y2, report("annual", Y2)), *version(Y2, report("annual", Y3), net_income=57, capex_ppe=-31)]
    reading = reading_of(rows, report_id=LATER)
    assert reading.faults == () and reading.report_id == LATER
    assert (reading.lines["net_income"].value, reading.lines["capex_ppe"].value) == (D(57), D(-31))
    # Opening balances included: each operating account cites two rows of the chosen report.
    supplied = [line for line in reading.lines.values() if line.record_ids]
    assert all(LATER in record_id for line in supplied for record_id in line.record_ids)
    assert all(len(line.record_ids) == 2 for line in supplied if line.rule.kind == "balance")
    assert list(reading.other_versions) == [ORIGINAL] and len(reading.other_versions[ORIGINAL]) == len(rows) // 2


# The year needs a same-basis opening balance


def test_a_year_no_report_shows_with_its_opening_balances_is_withheld_for_the_missing_same_basis_opening_balance():
    later_only = version(Y2, report("annual", Y3), opening=False)
    reading = reading_of(later_only)
    (fault,) = reading.faults
    assert "same-basis opening balance" in fault and LATER in fault
    assert all(f"'{name}'" in fault for name in Y2.balances)
    assert reading.lines == {} and reading.report_id is None


def test_two_reports_that_each_lack_the_opening_balances_withhold_and_both_are_named():
    rows = [*version(Y2, report("annual", Y2), opening=False), *version(Y2, report("annual", Y3), opening=False)]
    fault = only_fault(rows)
    assert "same-basis opening balance" in fault and ORIGINAL in fault and LATER in fault


def test_a_later_report_with_both_balances_of_some_accounts_and_one_balance_of_another_does_not_show_the_year():
    later = version(Y2, report("annual", Y3), net_income=57)
    opening = min(named(later, "owc_inventories"), key=lambda row: row.observation_date)
    partial = [row for row in later if row is not opening]
    reading = reading_of([*version(Y2, report("annual", Y2)), *partial])
    # The year is read from the latest report that shows it; the later one is kept apart whole.
    assert reading.faults == () and reading.report_id == ORIGINAL
    assert reading.lines["net_income"].value == Y2.flows["net_income"] and cash_effects(reading) == D(59)
    assert reading.other_versions == {LATER: tuple(sorted(partial, key=lambda row: row.record_id))}
    # Alone it shows no year, and the account it shows on one date is named.
    fault = only_fault(partial)
    assert "same-basis opening balance" in fault and "one balance date only for 'owc_inventories'" in fault


def test_a_report_that_shows_balances_and_no_flow_does_not_show_the_year():
    balances = [row for row in version(Y2, report("annual", Y3)) if row.context.basis == "balance"]
    assert reading_of([*version(Y2, report("annual", Y2)), *balances]).report_id == ORIGINAL
    assert "no flow of the year" in only_fault(balances)


def test_a_single_restated_flow_row_from_a_later_report_leaves_the_year_read_from_its_own_report():
    # One row shows no balance pair, so the later report does not show the year.
    (income,) = named(version(Y2, report("annual", Y3), net_income=57), "net_income")
    reading = reading_of([*version(Y2, report("annual", Y2)), income])
    assert reading.faults == () and reading.report_id == ORIGINAL
    assert reading.lines["net_income"].value == Y2.flows["net_income"] and cash_effects(reading) == D(59)
    assert reading.other_versions == {LATER: (income,)}


def test_restated_flows_alone_from_every_report_withhold_for_the_missing_same_basis_opening_balance():
    flows = [row for of in (Y2, Y3) for row in version(Y2, report("annual", of)) if row.context.basis != "balance"]
    fault = only_fault(flows)
    assert "same-basis opening balance" in fault and f"{ORIGINAL} shows no operating balance" in fault and LATER in fault


# Which report is the latest


@pytest.mark.parametrize(("original", "later", "chosen"), [
    # The publication date decides, also against the report cycle.
    (date(2026, 2, 15), date(2026, 2, 1), ORIGINAL),
    (date(2025, 3, 1), date(2026, 2, 1), LATER),
])
def test_with_publication_dates_the_report_published_later_is_the_latest(original, later, chosen):
    rows = [*version(Y2, report("annual", Y2, original)), *version(Y2, report("annual", Y3, later))]
    assert latest_of(rows) == chosen
    reading = reading_of(rows, report_id=chosen)
    assert reading.faults == () and reading.report_id == chosen
    assert list(reading.other_versions) == [ORIGINAL if chosen == LATER else LATER]


def test_without_publication_dates_the_report_with_the_later_period_end_is_the_latest():
    rows = [*version(Y2, report("annual", Y2)), *version(Y2, report("annual", Y3))]
    assert latest_of(rows) == LATER
    reading = reading_of(rows, report_id=LATER)
    assert reading.faults == () and reading.report_id == LATER and list(reading.other_versions) == [ORIGINAL]


@pytest.mark.parametrize("interim", ["quarterly", "half_year"])
def test_an_annual_report_ranks_after_an_interim_report_of_the_same_period_end(interim):
    rows = [*version(Y2, report(interim, Y2), net_income=57), *version(Y2, report("annual", Y2))]
    assert latest_of(rows) == ORIGINAL
    reading = reading_of(rows)
    assert reading.faults == () and reading.report_id == ORIGINAL
    assert reading.lines["net_income"].value == Y2.flows["net_income"]
    assert list(reading.other_versions) == [f"{interim}.2024-12-31"]


def test_an_interim_report_of_a_later_period_end_ranks_after_an_annual_report():
    rows = [*version(Y2, report("annual", Y2)), *version(Y2, tables.Report("half_year", date(2025, 6, 30), "Half-year report"))]
    assert latest_of(rows) == "half_year.2025-06-30"


def test_equal_publication_dates_leave_the_order_to_the_report_cycle():
    same = date(2026, 2, 1)
    rows = [*version(Y2, report("annual", Y2, same)), *version(Y2, report("annual", Y3, same))]
    assert latest_of(rows) == LATER


def test_a_publication_date_on_one_report_only_leaves_the_order_to_the_report_cycle():
    rows = [*version(Y2, report("annual", Y2, date(2026, 3, 1))), *version(Y2, report("annual", Y3))]
    assert latest_of(rows) == LATER


def test_a_report_with_dated_and_undated_rows_counts_as_undated_and_the_report_cycle_orders():
    original = version(Y2, report("annual", Y2, date(2026, 3, 20)))
    later = version(Y2, report("annual", Y3, date(2026, 3, 1)))
    # Every row dated: the original was published later and is the latest.
    assert latest_of([*original, *later]) == ORIGINAL
    (capex,) = named(original, "capex_ppe")
    mixed = replacing(original, capex, changed(capex, published_at=None))
    assert latest_of([*mixed, *later]) == LATER


def test_two_interim_reports_of_one_period_end_cannot_be_ordered_and_withhold():
    rows = [*version(Y2, report("quarterly", Y2)), *version(Y2, report("half_year", Y2))]
    reading = reading_of(rows)
    (fault,) = reading.faults
    assert "half_year.2024-12-31" in fault and "quarterly.2024-12-31" in fault and "cannot be ordered" in fault
    assert reading.lines == {} and reading.report_id is None
    # A withheld year still returns the versions it was supplied.
    assert set(reading.other_versions) == {"half_year.2024-12-31", "quarterly.2024-12-31"}


def renamed(rows, report_id):
    """The rows under another report identity in the line name; their other fields are unchanged."""
    return [changed(row, metric_id=f"{row.metric_id.partition('@')[0]}@{report_id}", record_id=f"{row.record_id}.{report_id}")
            for row in rows]


@pytest.mark.parametrize("report_id", ["restated", "monthly.2025-12-31", "annual.2025", "annual.31-12-2025"])
def test_a_report_identity_that_states_no_known_type_and_period_end_withholds_with_the_report_named(report_id):
    other = renamed(version(Y2, report("annual", Y3)), report_id)
    reading = reading_of([*version(Y2, report("annual", Y2)), *other])
    assert reading.faults == (
        f"House lines name a report whose identity is not of the form '<report type>.<period end>': '{report_id}'",)
    assert reading.lines == {} and reading.report_id is None and set(reading.other_versions) == {ORIGINAL, report_id}
    # Alone in the table it withholds as well: an actual year is read from a report.
    assert f"'{report_id}'" in only_fault(other)


@pytest.mark.parametrize("report_id", ["annual.2023-12-31", "half_year.2024-06-30"])
def test_a_report_that_ends_before_the_fiscal_year_end_cannot_show_the_year_and_withholds(report_id):
    earlier = [changed(row, {"frequency": report_id.partition(".")[0]})
               for row in renamed(version(Y2, report("annual", Y2), net_income=57), report_id)]
    reading = reading_of([*version(Y2, report("annual", Y2)), *earlier])
    (fault,) = reading.faults
    assert "ends before the snapshot's fiscal year end 2024-12-31" in fault and named_in(fault) == [report_id]
    assert reading.lines == {} and reading.report_id is None


def test_a_projected_year_names_an_assumption_identity_and_no_report():
    reading = read_year(tables.projected_year_snapshot(IDENTITY, P1), tables.projected_year_assumptions(P1))
    assert reading.faults == () and reading.report_id == data.ASSUMPTION_IDENTITY


def test_a_report_whose_rows_state_two_publication_dates_withholds_with_the_report_named():
    rows = version(Y2, report("annual", Y2, date(2025, 3, 1)))
    (capex,) = named(rows, "capex_ppe")
    twice = replacing(rows, capex, changed(capex, published_at=datetime(2025, 3, 2, tzinfo=UTC)))
    reading = reading_of(twice)
    (fault,) = reading.faults
    assert "more than one publication date" in fault and named_in(fault) == [ORIGINAL]
    assert reading.lines == {} and reading.report_id is None
    # Beside another dated report it withholds too, and the report cycle does not decide in its place.
    fault = only_fault([*twice, *version(Y2, report("annual", Y3, date(2026, 2, 1)))])
    assert "more than one publication date" in fault and named_in(fault) == [ORIGINAL]


# Stated absences belong to the chosen report


def test_stated_absences_bind_to_one_report_and_say_nothing_about_another_version():
    rows = [*version(Y2, report("annual", Y2)), *version(Y2, report("annual", Y3), net_income=57)]
    # The statements make the report they name complete, and the complete report is the one read.
    reading = reading_of(rows, report_id=LATER)
    assert reading.faults == () and reading.report_id == LATER and reading.lines["net_income"].value == D(57)
    # Naming the earlier one reads it too, and the later full report is then not passed over silently.
    reading = reading_of(rows, report_id=ORIGINAL)
    assert reading.report_id == ORIGINAL and reading.lines["net_income"].value == Y2.flows["net_income"]
    assert len(reading.faults) == 1 and "absent lines are not stated" in reading.faults[0]
    # Statements about a report that was not supplied reach neither: the latest is read and its lines are open.
    reading = reading_of(rows, report_id="annual.2026-12-31")
    assert reading.report_id == LATER and len(reading.faults) == len(Y2.stated_absent)
    assert all("neither a row nor the statement" in fault for fault in reading.faults)


# The latest complete report (decision 54)


def test_a_later_partial_report_leaves_the_year_read_from_the_complete_original():
    later = version(Y2, report("annual", Y3), net_income=57)
    partial = [*named(later, "net_income"), *named(later, "owc_inventories")]
    assert len(partial) == 3
    reading = reading_of([*version(Y2, report("annual", Y2)), *partial])
    # The partial report shows the year (a flow and both balances of its one account) and is the
    # later one, but it leaves lines open, so the complete original is read and nothing is mixed.
    assert reading.faults == () and reading.report_id == ORIGINAL
    assert reading.lines["net_income"].value == Y2.flows["net_income"] and cash_effects(reading) == D(59)
    assert reading.other_versions == {LATER: tuple(sorted(partial, key=lambda row: row.record_id))}


def test_two_incomplete_reports_give_the_missing_lines_of_the_latest_one():
    original = [row for row in version(Y2, report("annual", Y2)) if not row.metric_id.startswith("lease_principal@")]
    later = [row for row in version(Y2, report("annual", Y3))
             if not row.metric_id.startswith(("capex_intangibles@", "da_ppe@"))]
    reading = reading_of([*original, *later], report_id=LATER)
    assert reading.report_id == LATER and list(reading.other_versions) == [ORIGINAL]
    assert len(reading.faults) == 2 and all("neither a row nor the statement" in fault for fault in reading.faults)
    assert "'da_ppe'" in reading.faults[0] and "'capex_intangibles'" in reading.faults[1]
    assert not any("lease_principal" in fault for fault in reading.faults)


@pytest.mark.parametrize(("restated", "reason"), [
    ({"capex_ppe": 30}, "never positive"),
    # A line with both a row and a statement is no gap either.
    ({"noncash_stock_compensation_cash_settled": 4}, "both a row and the statement"),
])
def test_a_later_complete_report_with_a_fault_of_the_reading_is_chosen_and_withholds(restated, reason):
    rows = [*version(Y2, report("annual", Y2)), *version(Y2, report("annual", Y3), **restated)]
    reading = reading_of(rows, report_id=LATER)
    (fault,) = reading.faults
    assert reading.report_id == LATER and reason in fault and list(reading.other_versions) == [ORIGINAL]


@pytest.mark.parametrize(("restated", "reason"), [
    ({"capex_ppe": 30}, "never positive"),
    ({"noncash_stock_compensation_cash_settled": 4}, "both a row and the statement"),
])
def test_a_fault_of_the_reading_does_not_make_the_earlier_complete_report_incomplete(restated, reason):
    # The statements name the earlier report, so the later full report has open lines and is not
    # complete. Were the faulty earlier report incomplete too, the later one would be read instead.
    rows = [*version(Y2, report("annual", Y2), **restated), *version(Y2, report("annual", Y3), net_income=57)]
    reading = reading_of(rows, report_id=ORIGINAL)
    # The later full report is named as passed over (decision 57) beside the fault of the reading.
    passed_over, fault = reading.faults
    assert LATER in passed_over and "absent lines are not stated" in passed_over
    assert reason in fault and reading.report_id == ORIGINAL and list(reading.other_versions) == [LATER]


# A later full report is never passed over silently (decision 57)


def test_a_later_full_report_whose_absent_lines_are_not_stated_withholds_with_that_report_named():
    rows = [*version(Y2, report("annual", Y2)), *version(Y2, report("annual", Y3), net_income=57)]
    reading = reading_of(rows, report_id=ORIGINAL)
    assert reading.faults == (
        f"Report {LATER} is later than {ORIGINAL} and shows the year, but its absent lines are not stated; "
        "state them for that report or remove it",)
    # The chosen report is still read and the other version is still returned.
    assert reading.report_id == ORIGINAL and cash_effects(reading) == D(59) and list(reading.other_versions) == [LATER]
    # With the statements naming the later report, it is read without a fault.
    assert reading_of(rows, report_id=LATER).faults == ()


@pytest.mark.parametrize("missing", [("net_income",), ("capex_ppe", "capex_intangibles"), ("da_ppe", "da_intangibles", "da_right_of_use")])
def test_a_later_report_that_lacks_a_required_line_or_group_is_a_partial_version_and_no_fault(missing):
    later = [row for row in version(Y2, report("annual", Y3), lease_principal=-3)
             if row.metric_id.partition("@")[0] not in missing]
    reading = reading_of([*version(Y2, report("annual", Y2)), *later])
    assert reading.faults == () and reading.report_id == ORIGINAL and list(reading.other_versions) == [LATER]


def test_a_full_report_published_before_the_report_the_statements_name_is_no_later_report():
    rows = [*version(Y2, report("annual", Y2, date(2026, 2, 15))), *version(Y2, report("annual", Y3, date(2026, 2, 1)))]
    reading = reading_of(rows, report_id=ORIGINAL)
    assert reading.faults == () and reading.report_id == ORIGINAL
    # Dated on one side only, the report cycle orders the two and the later period end is later.
    undated = [*version(Y2, report("annual", Y2, date(2026, 2, 15))), *version(Y2, report("annual", Y3))]
    (fault,) = reading_of(undated, report_id=ORIGINAL).faults
    assert f"Report {LATER} is later than {ORIGINAL}" in fault


def test_of_three_full_versions_only_the_one_later_than_the_chosen_is_named():
    middle = tables.Report("half_year", date(2025, 6, 30), "Half-year report")
    rows = [*version(Y2, report("annual", Y2)), *version(Y2, middle), *version(Y2, report("annual", Y3))]
    reading = reading_of(rows, report_id=middle.report_id)
    (fault,) = reading.faults
    assert fault.startswith(f"Report {LATER} is later than {middle.report_id} and shows the year")
    assert ORIGINAL not in fault and reading.report_id == middle.report_id
    assert list(reading.other_versions) == [ORIGINAL, LATER]


def test_a_full_report_that_cannot_be_ordered_against_the_chosen_one_withholds_with_both_named():
    rows = [*version(Y2, report("quarterly", Y2)), *version(Y2, report("half_year", Y2))]
    reading = reading_of(rows, report_id="quarterly.2024-12-31")
    assert reading.faults == (
        "Report half_year.2024-12-31 cannot be ordered against quarterly.2024-12-31 and shows the year, but its "
        "absent lines are not stated; state them for that report or remove it",)
    assert reading.report_id == "quarterly.2024-12-31"


# A projected year holds one assumption identity (decision 59)


@pytest.mark.parametrize("bound", [data.ASSUMPTION_IDENTITY, "base.v2"])
def test_two_assumption_identities_in_a_projected_year_withhold_with_both_named(bound):
    rows = list(tables.projected_line_rows(IDENTITY, P1))
    second = renamed(rows, "base.v2")
    assumptions = AssumptionSet.model_validate(tables.projected_year_assumptions(P1).model_dump() | {"version": bound})
    reading = read_year(snapshot_of([*rows, *second], P1), assumptions)
    assert reading.faults == (
        "Projected house lines name more than one assumption identity, and a projected year holds one: "
        "'base.v1', 'base.v2'",)
    assert reading.lines == {} and reading.report_id is None and set(reading.other_versions) == {"base.v1", "base.v2"}


# The length of the fiscal year (decision 56)


def spanning(rows, start, year=Y2):
    """The rows with their flows starting on `start` and their opening balances dated the day before."""
    opening = start - timedelta(days=1)
    return [
        changed(row, {"period_start": start}) if row.context.period_start is not None
        else changed(row, {"period_end": opening}, observation_date=opening, record_id=row.record_id + ".moved")
        if row.observation_date < year.period_end else row
        for row in rows
    ]


@pytest.mark.parametrize(("start", "days"), [(date(2023, 1, 1), 731), (date(2024, 7, 5), 180), (date(2024, 1, 18), 349),
                                              (date(2023, 12, 17), 381)])
def test_flows_that_do_not_cover_one_fiscal_year_withhold_with_the_period_named(start, days):
    assert (Y2.period_end - start).days + 1 == days
    fault = only_fault(spanning(version(Y2, report("annual", Y2)), start))
    assert fault == (f"House lines cover {days} days from {start.isoformat()} to 2024-12-31; "
                     "a fiscal year covers 350 to 380 days")


@pytest.mark.parametrize(("start", "days"), [
    (date(2024, 1, 1), 366),  # a leap calendar year
    (date(2023, 12, 27), 371),  # a 53-week year
    (date(2024, 1, 17), 350), (date(2023, 12, 18), 380),
])
def test_a_leap_year_a_53_week_year_and_the_bounds_are_read(start, days):
    assert (Y2.period_end - start).days + 1 == days
    reading = reading_of(spanning(version(Y2, report("annual", Y2)), start))
    assert reading.faults == () and cash_effects(reading) == D(59)


def test_a_projected_year_of_two_years_withholds_too():
    rows = spanning(tables.projected_line_rows(IDENTITY, P1), date(2025, 1, 1), P1)
    faults = read_year(snapshot_of(rows, P1), tables.projected_year_assumptions(P1)).faults
    assert faults == ("House lines cover 730 days from 2025-01-01 to 2026-12-31; a fiscal year covers 350 to 380 days",)


def test_statements_about_a_prior_version_do_not_reach_the_chosen_report():
    # Bound to the later report, which lacks the opening balances and is not chosen.
    rows = [*version(Y2, report("annual", Y2)), *version(Y2, report("annual", Y3), opening=False)]
    reading = reading_of(rows, report_id=LATER)
    assert reading.report_id == ORIGINAL and len(reading.faults) == len(Y2.stated_absent)


# The rows are the snapshot's own fiscal year


def test_a_flow_of_another_fiscal_period_withholds_with_the_line_named():
    rows = version(Y2, report("annual", Y2))
    (capex,) = named(rows, "capex_ppe")
    fault = only_fault(replacing(rows, capex, changed(capex, {"fiscal_period": "FY2023"})))
    assert named_in(fault) == ["capex_ppe"] and "FY2024" in fault


@pytest.mark.parametrize("period", [
    {"period_start": date(2023, 1, 1), "period_end": date(2023, 12, 31)},
    {"period_start": date(2024, 7, 1)},
    {"period_end": date(2025, 3, 31)},
])
def test_a_flow_over_another_period_withholds_with_the_line_named(period):
    rows = version(Y2, report("annual", Y2))
    (capex,) = named(rows, "capex_ppe")
    moved = {"observation_date": period["period_end"]} if "period_end" in period else {}
    fault = only_fault(replacing(rows, capex, changed(capex, period, **moved)))
    assert named_in(fault) == ["capex_ppe"] and "2024-01-01 to 2024-12-31" in fault


def undated_flows(rows):
    """Every line that is not a balance restated as a stock without a period start."""
    return [row if row.context.basis == "balance" else changed(row, {"quantity": "stock", "period_start": None})
            for row in rows]


def test_flows_that_state_no_period_start_withhold_with_the_lines_named():
    rows = version(Y2, report("annual", Y2))
    reading = reading_of(undated_flows(rows))
    (fault,) = reading.faults
    assert "state no period start" in fault and "opening date of the snapshot's fiscal year FY2024 is unknown" in fault
    assert named_in(fault) == sorted(Y2.flows)


def test_opening_balances_moved_to_another_date_still_withhold_when_no_flow_states_a_period_start():
    rows = version(Y2, report("annual", Y2))
    early = date(2020, 12, 31)
    moved = [changed(row, {"period_end": early}, observation_date=early, record_id=row.record_id + ".moved")
             if row.context.basis == "balance" and row.observation_date < Y2.period_end else row for row in rows]
    faults = reading_of(undated_flows(moved)).faults
    assert len(faults) == 1 and "state no period start" in faults[0]
    # With the flows stating the year, the same balances are named for their date.
    fault = only_fault(moved)
    assert "balance date" in fault and named_in(fault) == sorted(Y2.balances)


def test_one_flow_without_a_period_start_is_named_alone():
    rows = version(Y2, report("annual", Y2))
    (capex,) = named(rows, "capex_ppe")
    fault = only_fault(replacing(rows, capex, changed(capex, {"quantity": "stock", "period_start": None})))
    assert "state no period start" in fault and named_in(fault) == ["capex_ppe"]


def test_of_two_period_starts_stated_equally_often_the_earlier_is_the_years_and_the_later_lines_are_named():
    rows = version(Y2, report("annual", Y2))
    flows = sorted((row for row in rows if row.context.period_start is not None), key=lambda row: row.record_id)
    if len(flows) % 2:
        # A further shown-only line makes the number of flows even; it may be absent or supplied.
        rows = version(Y2, report("annual", Y2), business_disposals=1)
        flows = sorted((row for row in rows if row.context.period_start is not None), key=lambda row: row.record_id)
    half = flows[: len(flows) // 2]
    assert len(half) * 2 == len(flows)
    later_start = [changed(row, {"period_start": date(2024, 1, 2)}) if row in half else row for row in rows]
    fault = only_fault(later_start)
    assert "2024-01-01 to 2024-12-31" in fault
    assert named_in(fault) == sorted(row.metric_id.partition("@")[0] for row in half)


def test_a_balance_that_names_another_fiscal_period_withholds_with_the_account_named():
    rows = version(Y2, report("annual", Y2))
    closing = max(named(rows, "owc_inventories"), key=lambda row: row.observation_date)
    fault = only_fault(replacing(rows, closing, changed(closing, {"fiscal_period": "FY2023"})))
    assert "fiscal period other than the snapshot's FY2024" in fault and named_in(fault) == ["owc_inventories"]


@pytest.mark.parametrize(("name", "context", "fields"), [
    # A flow observed on a day that is not the end of the period it covers.
    ("capex_ppe", {}, {"observation_date": date(2024, 12, 30)}),
    # A balance whose context names another day than its balance date.
    ("owc_inventories", {"period_end": date(2024, 12, 30)}, {}),
])
def test_a_row_dated_on_another_day_than_the_period_end_it_states_withholds_with_the_line_named(name, context, fields):
    rows = version(Y2, report("annual", Y2))
    row = max(named(rows, name), key=lambda row: row.observation_date)
    fault = only_fault(replacing(rows, row, changed(row, context, **fields)))
    assert fault == f"House lines are dated on another day than the period end they state: {name}"


@pytest.mark.parametrize(("which", "moved"), [(min, date(2023, 12, 30)), (max, date(2024, 12, 30))])
def test_a_balance_dated_off_the_opening_and_closing_date_withholds_with_the_account_named(which, moved):
    rows = version(Y2, report("annual", Y2))
    balance = which(named(rows, "owc_inventories"), key=lambda row: row.observation_date)
    fault = only_fault(replacing(rows, balance, changed(balance, {"period_end": moved}, observation_date=moved)))
    assert named_in(fault) == ["owc_inventories"] and "2023-12-31" in fault and "2024-12-31" in fault


def test_the_rows_of_another_year_withhold_in_this_years_snapshot():
    faults = reading_of(version(Y1, report("annual", Y1)), Y2).faults
    assert any("net_income" in fault and "FY2024" in fault for fault in faults)
    assert any("owc_inventories" in fault and "balance date" in fault for fault in faults)


def test_a_prior_version_of_another_year_withholds_too():
    later = version(Y2, report("annual", Y3), opening=False)
    (income,) = named(later, "net_income")
    reading = reading_of([*version(Y2, report("annual", Y2)), *replacing(later, income, changed(income, {"fiscal_period": "FY2025"}))])
    (fault,) = reading.faults
    assert named_in(fault) == [f"net_income@{LATER}"] and "FY2024" in fault
    # The year's own report is still read; the fault withholds the year.
    assert reading.report_id == ORIGINAL


def test_every_projected_year_matches_its_own_slice():
    for year in data.PROJECTED_YEARS:
        reading = read_year(tables.projected_year_snapshot(IDENTITY, year), tables.projected_year_assumptions(year))
        assert reading.faults == () and reading.other_versions == {}


@pytest.mark.parametrize("field", SLICE_FIELDS)
def test_a_snapshot_that_does_not_record_its_slice_withholds(field):
    snapshot = snapshot_of(version(Y2, report("annual", Y2)), without_slice=(field,))
    (fault,) = read_year(snapshot, tables.actual_year_assumptions(Y2)).faults
    assert "records no" in fault and "slice" in fault


@pytest.mark.parametrize(("kind", "stated"), [("annual", "quarterly"), ("quarterly", "annual"), ("half_year", None)])
def test_a_row_whose_frequency_is_not_the_type_of_the_report_it_names_withholds_with_the_line_named(kind, stated):
    rows = version(Y2, report(kind, Y2))
    (capex,) = named(rows, "capex_ppe")
    (fault,) = reading_of(replacing(rows, capex, changed(capex, {"frequency": stated})),
                          report_id=f"{kind}.2024-12-31").faults
    assert named_in(fault) == ["capex_ppe"] and "frequency" in fault and "type of the report" in fault


def test_a_prior_version_that_contradicts_its_report_type_withholds_and_names_the_report():
    later = [changed(row, {"frequency": "half_year"}) for row in version(Y2, report("annual", Y3), opening=False)]
    fault = only_fault([*version(Y2, report("annual", Y2)), *later])
    assert "type of the report" in fault and f"net_income@{LATER}" in named_in(fault)
    assert not any(ORIGINAL in name for name in named_in(fault))


# The rows are the snapshot's own issuer's


def other_issuer(rows):
    return [changed(row, entity_id="SYNTHETIC-ISSUER-B") for row in rows]


def test_house_lines_of_another_issuer_withhold_although_they_agree_with_each_other():
    fault = only_fault(other_issuer(version(Y2, report("annual", Y2))))
    assert "issuer other than the snapshot's own" in fault and "net_income" in fault and "capex_ppe" in fault
    # The reason names no identifier, so a rerun for another issuer differs in identifiers only.
    assert "SYNTHETIC" not in fault


def test_the_snapshots_own_lines_are_not_named_when_most_rows_are_another_issuers():
    rows = version(Y2, report("annual", Y2))
    (income,) = named(rows, "net_income")
    fault = only_fault([income, *other_issuer(row for row in rows if row is not income)])
    assert "more than one issuer" in fault and "capex_ppe" in named_in(fault) and "net_income" not in named_in(fault)


def test_a_prior_version_of_another_issuer_withholds_and_names_the_report():
    later = other_issuer(version(Y2, report("annual", Y3), opening=False))
    fault = only_fault([*version(Y2, report("annual", Y2)), *later])
    assert "more than one issuer" in fault and f"net_income@{LATER}" in named_in(fault)
    assert not any(ORIGINAL in name for name in named_in(fault))


# Independence from the order of the rows


def test_the_choice_and_the_other_versions_do_not_depend_on_the_order_of_the_rows():
    rows = [*version(Y2, report("quarterly", Y2), net_income=57), *version(Y2, report("annual", Y2)),
            *version(Y2, report("annual", Y3), net_income=58, opening=False)]
    forward = read_year(snapshot_of(rows), tables.actual_year_assumptions(Y2))
    backward = read_year(snapshot_of(sorted(rows, key=lambda row: row.record_id, reverse=True), ordered=False),
                         tables.actual_year_assumptions(Y2))
    interleaved = read_year(snapshot_of(sorted(rows, key=lambda row: row.record_id[::-1]), ordered=False),
                            tables.actual_year_assumptions(Y2))
    assert forward == backward == interleaved and forward.report_id == ORIGINAL and forward.faults == ()
    assert list(forward.other_versions) == list(backward.other_versions) == [LATER, "quarterly.2024-12-31"]
    assert list(forward.lines) == list(backward.lines) == list(interleaved.lines)


# Through the installed lifecycle


def run_of(snapshot, assumptions):
    model = AnnualFcf()
    return evaluate_run(
        model.describe(), snapshot, assumptions, run_id="0" * 32, owner_id="owner-1",
        created_at=datetime(2026, 4, 1, 9, 0, tzinfo=UTC), rules=(),
        calculate=lambda inputs, assumption_set, eligible: model.calculate(inputs, assumption_set),
        candidate_class=CandidateResultV2, output_class=OutputResultV2, run_class=ModelRunV2,
    )


def test_a_year_without_a_same_basis_opening_balance_withholds_every_output_with_that_reason():
    run = run_of(snapshot_of(version(Y2, report("annual", Y3), opening=False)), tables.actual_year_assumptions(Y2))
    assert {output.status for output in run.outputs} == {"withheld"}
    (reason,) = {output.reason for output in run.outputs}
    assert "same-basis opening balance" in reason


def test_a_year_with_a_prior_version_is_read_without_a_fault():
    later = version(Y2, report("annual", Y3), opening=False, net_income=57)
    run = run_of(tables.actual_year_snapshot(IDENTITY, Y2, other_versions=later), tables.actual_year_assumptions(Y2))
    # The year is calculated from its own report: FCF is the example's 59, not the 60 the later report's 57 would give.
    fcf = next(output for output in run.outputs if output.output_id == "fcf")
    assert (fcf.value, fcf.status) == (D(59), "unverified")
    assert not any(LATER in output.reason for output in run.outputs if output.reason)


# Further cases of the review


def with_named_item(rows, report_id):
    """The rows with a further named non-cash item of the report, a row of its own."""
    (impairment,) = named(rows, "noncash_impairment")
    item = changed(impairment, metric_id=f"noncash_gain_on_remeasurement@{report_id}",
                   record_id=impairment.record_id.replace("noncash_impairment", "noncash_gain_on_remeasurement"),
                   value=D(0))
    return [*rows, item]


def test_a_later_full_report_with_a_named_non_cash_item_is_not_passed_over_either():
    # The later report names an item of its own, so the statement that it has no other named
    # item is not open for it; its other absent lines are, and it is named.
    later = with_named_item(version(Y2, report("annual", Y3), net_income=57), LATER)
    reading = reading_of([*version(Y2, report("annual", Y2)), *later], report_id=ORIGINAL)
    (fault,) = reading.faults
    assert fault.startswith(f"Report {LATER} is later than {ORIGINAL}") and reading.report_id == ORIGINAL


@pytest.mark.parametrize("refused", ["noncash_other_named_items", "noncash_operating_lease_cost"])
def test_a_later_full_report_with_a_refused_non_cash_row_is_not_passed_over_either(refused):
    # A provider lump or a reserved cost name is refused by the reading and is no named item. The
    # later report still shows the year in full and lacks only its statements, so it is named.
    rows = version(Y2, report("annual", Y3), net_income=57)
    (impairment,) = named(rows, "noncash_impairment")
    row = changed(impairment, metric_id=f"{refused}@{LATER}",
                  record_id=impairment.record_id.replace("noncash_impairment", refused), value=D(3))
    reading = reading_of([*version(Y2, report("annual", Y2)), *rows, row], report_id=ORIGINAL)
    assert reading.faults == (
        f"Report {LATER} is later than {ORIGINAL} and shows the year, but its absent lines are not stated; "
        "state them for that report or remove it",)
    assert reading.report_id == ORIGINAL and list(reading.other_versions) == [LATER]


def test_a_named_item_beside_the_statement_of_none_does_not_make_the_earlier_report_incomplete():
    # The earlier report has a named item and the statement that it has none. That is a fault
    # of the reading and no gap, so the report is still the one chosen.
    original = with_named_item(version(Y2, report("annual", Y2)), ORIGINAL)
    reading = reading_of([*original, *version(Y2, report("annual", Y3), net_income=57)], report_id=ORIGINAL)
    passed_over, fault = reading.faults
    assert LATER in passed_over and "absent lines are not stated" in passed_over
    assert "both a row and the statement 'stated_absent.noncash_other_named_items'" in fault
    assert reading.report_id == ORIGINAL


def test_of_three_full_versions_the_pairwise_order_follows_the_dates_of_each_pair():
    # The chosen report and one other are dated, a third is not. Each pair is ordered on its own.
    dated = [*version(Y2, report("annual", Y2, date(2025, 6, 1))), *version(Y2, report("annual", Y3, date(2025, 3, 1)))]
    middle = tables.Report("half_year", date(2025, 6, 30), "Half-year report")
    rows = [*dated, *version(Y2, middle)]
    (fault,) = reading_of(rows, report_id=ORIGINAL).faults
    assert fault.startswith(f"Report {middle.report_id} is later than {ORIGINAL}")
    (fault,) = reading_of(rows, report_id=LATER).faults
    assert fault.startswith(f"Report {ORIGINAL} is later than {LATER}")


# A table is projected or reported as a whole


def projected_row(row, identity=data.ASSUMPTION_IDENTITY):
    """The row as an analyst's projection under an assumption identity."""
    return changed(row, metric_id=f"{row.metric_id.partition('@')[0]}@{identity}", record_id=row.record_id + ".projected",
                   capture="analyst_projection", category="estimate")


def test_a_full_reported_version_beside_one_projected_row_withholds_the_whole_table():
    rows = version(Y2, report("annual", Y2))
    (income,) = named(rows, "net_income")
    reading = reading_of([*rows, projected_row(income)])
    assert reading.faults == (
        "The year mixes projected and reported lines (projected: net_income@base.v1); "
        "a year is either projected or actual",)
    # Nothing is read, and every supplied version is returned.
    assert reading.lines == {} and reading.report_id is None
    assert set(reading.other_versions) == {ORIGINAL, data.ASSUMPTION_IDENTITY}


def test_one_projected_row_does_not_switch_off_the_checks_of_a_reported_table():
    restated = renamed(version(Y2, report("annual", Y2)), "restated")
    (income,) = named(restated, "net_income")
    reading = reading_of([*restated, projected_row(income)])
    (fault,) = reading.faults
    assert "mixes projected and reported lines (projected: net_income@base.v1)" in fault
    assert reading.lines == {} and reading.report_id is None
