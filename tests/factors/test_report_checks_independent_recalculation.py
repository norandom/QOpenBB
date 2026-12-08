"""The independent reference recalculates the report checks of `issuer_annual_fcf@1` from the anchors.

The method states five figures of an actual year's report checks: the largest line residual
with the worst line code, the residual of the operating cash flow comparison with its code,
and the validation status. The reference recomputes all five from the `anchors` and
`house_lines` rows and the assumptions, by its own statement of the rules, and the lifecycle
compares each exactly. A status that the recalculation contradicts is withheld, so a year
never shows "validated" on the method's word alone.

"Verified" here says that the two routes agree on a status, a code or a residual. It does
not say the year ties to its report: a status of 0 is verified as much as a status of 1.

The tests run the example's years, flip each condition of the status singly, alter the
method's outputs in a test double, and search several thousand perturbed years for a case
in which the two routes state different figures.

The search costs about 105 s at `-n0`, most of it the method's own run time. It is split into
four parametrized seeds so that xdist can spread it over its workers.

Tables come from the shared builder under `.kiro/specs/equity-analysis-storybook/input-mapping.md`.
"""

import ast
import random
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from pathlib import Path

import pytest
import qopenbb_data.modeling.verification.issuer.annual_fcf_checks_reference as checks_reference
from fixtures import issuer_example_data as data
from fixtures import issuer_example_tables as tables
from pydantic import ValidationError
from qopenbb_data.modeling.contracts.inputs import AssumptionSet
from qopenbb_data.modeling.contracts.v2 import InputSnapshotV2
from qopenbb_data.modeling.models.issuer.annual_fcf import AnnualFcf
from qopenbb_data.modeling.verification.issuer.annual_fcf_reference import annual_fcf_reference
from test_annual_fcf_independent_recalculation import (
    CHECKED,
    MISMATCHED,
    PACKAGE,
    Altered,
    evidence_of,
    full_version,
    imported_modules,
    output_of,
    run_of,
    statuses,
    values,
    version,
    year_is_verified,
)
from test_operating_cash_flow_comparison_with_named_items import dividends_row, stating
from test_report_line_checks_and_rounding_band import (
    anchors_of,
    assumptions_of,
    changed,
    foreign,
    lines_of,
    name_of,
    relabelled,
    renamed,
    rescaled,
    snapshot_of,
)

IDENTITY = tables.EXAMPLE_IDENTITY
Y1, Y2, Y3 = data.ACTUAL_YEARS
P1 = data.PROJECTED_YEARS[0]
LINE_RESIDUAL, LINE_CODE, OCF_RESIDUAL, OCF_CODE, STATUS = CHECKED
REPORTED, FINANCE_COST = "reported_operating_cash_flow", "finance_cost_added_back"
TAX_EXPENSE, TAXES_PAID, UNIT = "current_tax_expense", "income_taxes_paid", "rounding_unit"
ACQUIRED, OTHER_ITEMS = "owc_movement_acquired", "noncash_other_named_items"
TIED = (D(0), D(0), D(0), D(0), D(1))
LATER = datetime(2026, 3, 1, tzinfo=UTC)


def checks_run(year, *, lines=None, anchors=None, assumptions=None, reverse=False, method=None):
    snapshot = snapshot_of(year, lines=lines, anchors=anchors, reverse=reverse)
    return run_of(snapshot, assumptions or assumptions_of(year), method=method)


def checked(run):
    return tuple(values(run)[name] for name in CHECKED)


def recalculated(year, *, lines=None, anchors=None, assumptions=None, reverse=False):
    """The five figures as the reference alone states them, without the method."""
    snapshot = snapshot_of(year, lines=lines, anchors=anchors, reverse=reverse)
    calculations = annual_fcf_reference().calculations
    return tuple(calculations[name](snapshot, assumptions or assumptions_of(year)) for name in CHECKED)


def agreed(year, **case):
    """The five figures of the case, once the lifecycle has verified each figure the method states."""
    run = checks_run(year, **case)
    for name in CHECKED:
        expected = ("withheld", "unavailable") if values(run)[name] is None else ("verified", "match")
        assert (statuses(run)[name], evidence_of(run, name).status) == expected, name
    assert checked(run) == recalculated(year, **case)
    return checked(run)


def without_the_acquisition_note():
    """Year two as a supplier gives it who overlooked the note on the acquired working capital of 12."""
    lines = [row for row in lines_of(Y2) if name_of(row) != ACQUIRED]
    return {"lines": lines, "anchors": anchors_of(Y2, without=(ACQUIRED,)), "assumptions": stating(Y2, ACQUIRED)}


def again(row, **fields):
    """A second row of the same figure: the table key tells the two apart by the publication time."""
    return changed(row, record_id=row.record_id + ".again", published_at=LATER, **fields)


def anchor_of(year, name):
    return next(row for row in anchors_of(year) if name_of(row) == name)


def line_of(year, name):
    return next(row for row in lines_of(year) if name_of(row) == name)


def shown(year, value, *, basis="flow", name="asset_sale_proceeds"):
    """A line shown beside FCF with its anchor, both built from the year's capex rows."""
    line = renamed(changed(line_of(year, "capex_ppe"), value=D(str(value)), context={"basis": basis}), name)
    return line, renamed(changed(anchor_of(year, "capex_ppe"), value=D(str(value))), name)


# The example verifies with its statuses


@pytest.mark.parametrize("year", data.ACTUAL_YEARS, ids=lambda year: year.label)
def test_the_checks_and_the_status_of_each_example_year_are_verified(year):
    run = checks_run(year)
    assert checked(run) == TIED
    for name in CHECKED:
        assert (statuses(run)[name], evidence_of(run, name).status) == ("verified", "match"), name
        assert "exact equality" in evidence_of(run, name).explanation
    assert year_is_verified(run)
    assert recalculated(year) == TIED


def test_the_reference_binds_the_five_check_outputs_without_a_tolerance():
    reference = annual_fcf_reference()
    assert set(CHECKED) <= set(reference.calculations)
    assert tuple(checks_reference.CHECK_OUTPUTS) == CHECKED
    # Codes and the status are compared exactly, and so are the residuals: they are sums and differences.
    assert dict(reference.tolerances) == {}


def test_the_example_s_failing_year_verifies_as_calculated_not_validated():
    case = without_the_acquisition_note()
    run = checks_run(Y2, **case)
    assert agreed(Y2, **case) == (D(0), D(0), D(12), D(2), D(0))
    # Not validated and fully verified: FCF of 47 and the residual of 12 stay shown.
    assert (values(run)["fcf"], statuses(run)["fcf"]) == (D(47), "verified")
    assert year_is_verified(run)


def test_a_year_within_rounding_verifies_with_code_one_and_stays_validated():
    assert agreed(Y1, anchors=anchors_of(Y1, reported_operating_cash_flow=82)) == (D(0), D(0), D(2), D(1), D(1))


@pytest.mark.parametrize("year", data.ACTUAL_YEARS, ids=lambda year: year.label)
def test_a_year_without_anchors_verifies_with_status_zero_and_no_invented_code(year):
    assert agreed(year, anchors=[]) == (None, None, None, None, D(0))
    run = checks_run(year, anchors=[])
    assert (statuses(run)[STATUS], evidence_of(run, STATUS).status) == ("verified", "match")
    assert year_is_verified(run) and values(run)["fcf"] is not None


@pytest.mark.parametrize(("year", "figures"), [(Y1, 16), (Y2, 18), (Y3, 17)], ids=lambda item: getattr(item, "label", None))
def test_both_routes_count_the_rounded_figures_of_the_comparison_as_the_example_does(year, figures):
    # Half a unit per rounded figure: 8, 9 and 8.5 are within rounding, and the smallest amount more fails.
    reported, bound = anchor_of(year, REPORTED).value, D("0.5") * figures
    at = agreed(year, anchors=anchors_of(year, **{REPORTED: reported + bound}))
    beyond = agreed(year, anchors=anchors_of(year, **{REPORTED: reported + bound + D("0.000001")}))
    assert at == (D(0), D(0), bound, D(1), D(1))
    assert beyond == (D(0), D(0), bound + D("0.000001"), D(2), D(0))
    below = agreed(year, anchors=anchors_of(year, **{REPORTED: reported - bound - D("0.000001")}))
    assert below[2:] == (-bound - D("0.000001"), D(2), D(0))


def test_a_line_and_its_anchor_are_two_figures_so_a_line_passes_or_fails():
    assert agreed(Y1, lines=lines_of(Y1, capex_ppe=-31)) == (D(1), D(0), D(0), D(0), D(1))
    assert agreed(Y1, lines=lines_of(Y1, capex_ppe="-31.000001")) == (D("1.000001"), D(2), D(0), D(0), D(0))
    # The largest absolute residual is stated, and one line without an anchor leaves the worst code open.
    lines = lines_of(Y1, capex_ppe=-34, lease_principal=-9)
    assert agreed(Y1, lines=lines)[:2] == (D(7), D(2))
    assert agreed(Y1, lines=lines, anchors=anchors_of(Y1, without=("da_ppe",)))[:2] == (D(7), None)


@pytest.mark.parametrize(("name", "moved"), [(REPORTED, 1), (FINANCE_COST, -1), (TAX_EXPENSE, -1), (TAXES_PAID, -1)])
def test_each_named_item_moves_the_recalculated_residual_by_its_sign_in_the_identity(name, moved):
    anchors = anchors_of(Y1, **{name: anchor_of(Y1, name).value + 1})
    assert recalculated(Y1, anchors=anchors)[2] == D(moved)
    assert agreed(Y1, anchors=anchors)[2] == D(moved)


def test_dividends_received_in_investing_are_added_and_count_as_one_more_rounded_figure():
    anchors = [*anchors_of(Y1), dividends_row(Y1, 3)]
    assert agreed(Y1, anchors=anchors) == (D(0), D(0), D(3), D(1), D(1))
    # Seventeen figures now: 8.5 is within rounding where sixteen figures allowed 8.
    wider = [*anchors_of(Y1, **{REPORTED: "85.5"}), dividends_row(Y1, 3)]
    assert agreed(Y1, anchors=wider)[2:] == (D("8.5"), D(1), D(1))


def test_an_item_stated_absent_counts_zero_and_is_no_rounded_figure():
    case = {"anchors": anchors_of(Y1, without=(FINANCE_COST,)), "assumptions": stating(Y1, FINANCE_COST)}
    assert agreed(Y1, **case) == (D(0), D(0), D(3), D(1), D(1))
    # Fifteen figures: 7.5 is the bound.
    case["anchors"] = anchors_of(Y1, without=(FINANCE_COST,), **{REPORTED: "84.500001"})
    assert agreed(Y1, **case)[2:] == (D("7.500001"), D(2), D(0))


def test_amounts_at_different_scales_are_compared_exactly_by_both_routes():
    # The year supplied in single units against anchors printed in millions.
    lines = [rescaled(row, 0) for row in lines_of(Y1, capex_ppe="-30.5")]
    assert agreed(Y1, lines=lines) == (D(500000), D(0), D(0), D(0), D(1))
    thousands = [rescaled(row, 3) for row in anchors_of(Y1, **{REPORTED: "80.002"})]
    # The same amounts printed in thousands with the unit still one million: two thousand passes.
    assert agreed(Y1, anchors=thousands) == (D(0), D(0), D("0.002"), D(0), D(1))
    # A report rounded to thousands: two thousand is beyond one unit and within half a unit for each of 16 figures.
    rounded = [changed(row, value=D(1)) if name_of(row) == UNIT else row for row in thousands]
    assert agreed(Y1, anchors=rounded) == (D(0), D(0), D("0.002"), D(1), D(1))
    beyond = [changed(row, value=row.value + 9) if name_of(row) == REPORTED else row for row in rounded]
    assert agreed(Y1, anchors=beyond)[2:] == (D("0.011"), D(2), D(0))


# Each condition of the status, flipped singly


def _later_report(year):
    report = tables.Report(kind="annual", period_end=Y3.period_end, title="Synthetic later report")
    document = assumptions_of(year).model_dump() | {"version": report.report_id}
    return {"lines": list(tables.house_line_rows(IDENTITY, year, report=report)),
            "anchors": list(tables.anchor_rows(IDENTITY, year, report=report)),
            "assumptions": AssumptionSet.model_validate(document)}


def _shown_case(value, **options):
    line, anchor = shown(Y1, value, **options)
    return {"lines": [*lines_of(Y1), line], "anchors": [*anchors_of(Y1), anchor]}


def _shown_twice():
    line, anchor = shown(Y1, 2)
    return {"lines": [*lines_of(Y1), line, again(line)], "anchors": [*anchors_of(Y1), anchor]}


def _unstatable_derived():
    lines = [changed(row, value=D("1E-38")) if name_of(row) == "net_income" else row for row in lines_of(Y1)]
    return {"lines": lines, "anchors": anchors_of(Y1, net_income="1E-38", **{REPORTED: 30})}


# What one flipped condition leaves of the five figures; the status is 0 in every case.
FLIPS = {
    "read from another report than its own annual report": (lambda: _later_report(Y2), TIED[:4]),
    "an anchor of another issuer in the table": (
        lambda: {"anchors": [*anchors_of(Y1), foreign(again(anchor_of(Y1, "da_ppe")))]}, TIED[:4]),
    "an anchor under a provider label in the table": (
        lambda: {"anchors": [*anchors_of(Y1), relabelled(again(anchor_of(Y1, UNIT)))]}, TIED[:4]),
    "the rounding unit under a provider label": (
        lambda: {"anchors": [relabelled(row) if name_of(row) == UNIT else row for row in anchors_of(Y1)]},
        (D(0), None, D(0), None)),
    "no rounding unit": (lambda: {"anchors": anchors_of(Y1, without=(UNIT,))}, (D(0), None, D(0), None)),
    "no reported operating cash flow": (lambda: {"anchors": anchors_of(Y1, without=(REPORTED,))}, (D(0), D(0), None, None)),
    "no finance cost and no statement": (
        lambda: {"anchors": anchors_of(Y1, without=(FINANCE_COST,))}, (D(0), D(0), None, None)),
    "no current tax expense and no statement": (
        lambda: {"anchors": anchors_of(Y1, without=(TAX_EXPENSE,))}, (D(0), D(0), None, None)),
    "no income taxes paid and no statement": (
        lambda: {"anchors": anchors_of(Y1, without=(TAXES_PAID,))}, (D(0), D(0), None, None)),
    "a supplied line without its anchor": (lambda: {"anchors": anchors_of(Y1, without=("da_ppe",))}, (D(0), None, D(0), D(0))),
    "a line stated absent and anchored": (
        lambda: {"anchors": [*anchors_of(Y1), renamed(changed(anchor_of(Y1, "da_ppe"), value=D(0)), "noncash_impairment")]},
        TIED[:4]),
    "a named item stated absent beside its anchor": (lambda: {"assumptions": stating(Y1, FINANCE_COST)}, TIED[:4]),
    "reported operating cash flow stated absent beside its anchor": (lambda: {"assumptions": stating(Y1, REPORTED)}, TIED[:4]),
    "the rounding unit stated absent beside its anchor": (lambda: {"assumptions": stating(Y1, UNIT)}, TIED[:4]),
    "a named non-cash item anchored while none is stated": (
        lambda: {"anchors": [*anchors_of(Y1), renamed(changed(anchor_of(Y1, "da_ppe"), value=D(0)), "noncash_gain_on_sale")]},
        TIED[:4]),
    "a line anchor at another scale than the rounding unit": (
        lambda: {"anchors": [rescaled(row, 3) if name_of(row) == "da_ppe" else row for row in anchors_of(Y1)]}, TIED[:4]),
    "the rounding unit at another scale than the anchors": (
        lambda: {"anchors": [rescaled(row, 3) if name_of(row) == UNIT else row for row in anchors_of(Y1)]},
        (D(0), D(0), None, None)),
    "a named item at another scale than the rounding unit": (
        lambda: {"anchors": [rescaled(row, 3) if name_of(row) == TAX_EXPENSE else row for row in anchors_of(Y1)]},
        (D(0), D(0), None, None)),
    "a shown-only line of another kind": (lambda: _shown_case(2, basis="expense"), (D(0), None, D(0), D(0))),
    "a shown-only line with the wrong sign": (lambda: _shown_case(-2), (D(0), None, D(0), D(0))),
    "a shown-only line supplied twice": (_shown_twice, TIED[:4]),
    "a line beyond the band": (lambda: {"lines": lines_of(Y1, capex_ppe=-26)}, (D(4), D(2), D(0), D(0))),
    "the comparison beyond the band": (
        lambda: {"anchors": anchors_of(Y1, **{REPORTED: "88.000001"})}, (D(0), D(0), D("8.000001"), D(2))),
    "a derived operating cash flow the result cannot state": (_unstatable_derived, (D(0), D(0), None, None)),
}


TRANSLATION = "owc_movement_translation"


def _place(row, year):
    """A figure's place in the year: its line, and for a balance whether it opens or closes the year."""
    if row.context.quantity != "stock":
        return name_of(row)
    return f"{name_of(row)}:{'closing' if row.observation_date == year.period_end else 'opening'}"


def _unstatable_sum(added, further=(), not_stating=()):
    """Year one with one sum on the way to derived operating cash flow that the result cannot state.

    9E+20 and 1E-20 are each a figure the contract states; a sum that holds both has 41 digits.
    `added` goes to a line and to its anchor alike, and each `further` line (name, kind, value) comes
    with its anchor, so every line ties. Derived operating cash flow itself stays 77.
    """
    def moved(rows):
        return [changed(row, value=row.value + D(added.get(_place(row, Y1), "0"))) for row in rows]

    lines, anchors = moved(lines_of(Y1)), moved(anchors_of(Y1))
    for name, kind, value in further:
        item = {"value": D(value), "context": {"basis": kind}}
        lines.append(renamed(changed(line_of(Y1, "capex_ppe"), **item), name))
        anchors.append(renamed(changed(anchor_of(Y1, "capex_ppe"), **item), name))
    document = assumptions_of(Y1).model_dump()
    dropped = {f"stated_absent.{name}" for name in not_stating}
    document["assumptions"] = [item for item in document["assumptions"] if item["assumption_id"] not in dropped]
    return {"lines": lines, "anchors": anchors, "assumptions": AssumptionSet.model_validate(document)}


_RECEIVABLES, _INVENTORIES = "owc_trade_receivables", "owc_inventories"
UNSTATABLE_SUMS = {
    # Two movements take the amounts out of the change again, so only the one total has 41 digits.
    "an opening working capital the result cannot state": lambda: _unstatable_sum(
        {f"{_RECEIVABLES}:opening": "9E+20", f"{_INVENTORIES}:opening": "1E-20"},
        further=((ACQUIRED, "movement", "-9E+20"), (TRANSLATION, "movement", "-1E-20")), not_stating=(ACQUIRED, TRANSLATION)),
    "a closing working capital the result cannot state": lambda: _unstatable_sum(
        {f"{_RECEIVABLES}:closing": "9E+20", f"{_INVENTORIES}:closing": "1E-20"},
        further=((ACQUIRED, "movement", "9E+20"), (TRANSLATION, "movement", "1E-20")), not_stating=(ACQUIRED, TRANSLATION)),
    "a change in working capital the result cannot state": lambda: _unstatable_sum(
        {f"{_RECEIVABLES}:opening": "9E+20", f"{_INVENTORIES}:closing": "1E-20", "net_income": "-9E+20",
         "noncash_deferred_tax": "1E-20"}),
    "a sum of other named items the result cannot state": lambda: _unstatable_sum(
        {"net_income": "-9E+20", "noncash_deferred_tax": "-1E-20"},
        further=(("noncash_item_one", "expense", "9E+20"), ("noncash_item_two", "expense", "1E-20")), not_stating=(OTHER_ITEMS,)),
}
FLIPS |= {label: (build, (D(0), D(0), None, None)) for label, build in UNSTATABLE_SUMS.items()}


def _with(name, context=None, **fields):
    """Year one's anchors with one row's field or part of its financial context changed."""
    return {"anchors": [changed(row, context, **fields) if name_of(row) == name else row for row in anchors_of(Y1)]}


def _a_day_before(row, field):
    return (getattr(row.context, field) - timedelta(days=1)).isoformat()


def _awards_paid(value, reported):
    """Year one with cash paid for awards of `value` supplied and anchored: one line more behind the derived figure."""
    line, anchor = (renamed(changed(row, value=D(value)), "stock_compensation_cash_paid")
                    for row in (line_of(Y1, "capex_ppe"), anchor_of(Y1, "capex_ppe")))
    return {"lines": [*lines_of(Y1), line], "anchors": [*anchors_of(Y1, **{REPORTED: reported}), anchor],
            "assumptions": stating(Y1, without=("stock_compensation_cash_paid",))}


MORE_FLIPS = {
    "the rounding unit of a period ending a day earlier": (
        lambda: _with(UNIT, {"period_end": _a_day_before(anchor_of(Y1, UNIT), "period_end")}), (D(0), None, D(0), None)),
    "the rounding unit dated a day before the balance date": (
        lambda: _with(UNIT, observation_date=anchor_of(Y1, UNIT).observation_date - timedelta(days=1)),
        (D(0), None, D(0), None)),
    "the rounding unit of a quarterly report": (lambda: _with(UNIT, {"frequency": "quarterly"}), (D(0), None, D(0), None)),
    "a named item that is a rate": (lambda: _with(TAX_EXPENSE, {"quantity": "rate"}), (D(0), D(0), None, None)),
    "a named item of a period starting a day earlier": (
        lambda: _with(TAX_EXPENSE, {"period_start": _a_day_before(anchor_of(Y1, TAX_EXPENSE), "period_start")}),
        (D(0), D(0), None, None)),
    "a named item of a period ending a day earlier": (
        lambda: _with(TAX_EXPENSE, {"period_end": _a_day_before(anchor_of(Y1, TAX_EXPENSE), "period_end")}),
        (D(0), D(0), None, None)),
    "a named item dated a day before the balance date": (
        lambda: _with(TAX_EXPENSE, observation_date=anchor_of(Y1, TAX_EXPENSE).observation_date - timedelta(days=1)),
        (D(0), D(0), None, None)),
    "a rounding unit that is a ratio in the year's currency": (
        lambda: _with(UNIT, {"unit": "ratio"}), (D(0), None, D(0), None)),
    "a negative rounding unit": (lambda: _with(UNIT, value=D(-1)), (D(0), None, D(0), None)),
    "reported operating cash flow stated absent and not anchored": (
        lambda: {"anchors": anchors_of(Y1, without=(REPORTED,)), "assumptions": stating(Y1, REPORTED)},
        (D(0), D(0), None, None)),
}
FLIPS |= MORE_FLIPS


def _in_units_of(unit, **printed):
    """Year one's anchors rounded to `unit` millions, with the named figures printed as given."""
    return {"anchors": [changed(row, value=D(unit)) if name_of(row) == UNIT else row for row in anchors_of(Y1, **printed)]}


# Decision 87: a code that cannot be stated validates nothing, however small the residual behind it.
FLIPS |= {
    # 9E+33 millions are 9E+39 single currency units, a larger amount than the result can state.
    "a rounding unit too large for the result to state": (lambda: _in_units_of("9E+33"), (D(0), None, D(0), None)),
}


def test_the_year_of_every_flip_is_validated_before_the_flip():
    assert agreed(Y1) == agreed(Y2) == TIED
    assert agreed(Y1, **_shown_case(2)) == TIED


@pytest.mark.parametrize("label", FLIPS)
def test_each_condition_of_the_status_flipped_singly_gives_status_zero_in_both_routes(label):
    build, others = FLIPS[label]
    year = Y2 if "another report" in label else Y1
    case = build()
    assert agreed(year, **case) == (*others, D(0))
    # The reference states the status on its own, and the lifecycle verifies the method's.
    assert recalculated(year, **case)[4] == D(0)
    assert statuses(checks_run(year, **case))[STATUS] == "verified"


def test_a_year_is_validated_only_with_both_codes_stated_and_tied():
    # 1E+31 millions are 1E+37 single currency units, the largest power of ten the result states: both
    # codes are stated and tied. One power more and neither code is stated, so the year is not validated.
    assert agreed(Y1, **_in_units_of("1E+31")) == TIED
    assert recalculated(Y1, **_in_units_of("1E+32")) == (D(0), None, D(0), None, D(0))
    assert agreed(Y1, **_in_units_of("1E+32")) == (D(0), None, D(0), None, D(0))


def test_a_comparison_residual_the_result_cannot_state_leaves_no_code_and_no_validated_year():
    # A unit of ten billion millions covers a residual of 80, which is stated: code 0 and a validated year.
    assert agreed(Y1, **_in_units_of("1E+10", **{REPORTED: 0})) == (D(0), D(0), D(-80), D(0), D(1))
    # 1E-38 less 80 has 40 digits. The unit would cover it as well, but the result cannot state it.
    case = _in_units_of("1E+10", **{REPORTED: "1E-38"})
    assert recalculated(Y1, **case) == (D(0), D(0), D("-79.99999999999999999999999999999999999999"), None, D(0))
    run = checks_run(Y1, **case)
    assert checked(run) == (D(0), D(0), None, None, D(0))
    assert [statuses(run)[name] for name in CHECKED] == ["verified", "verified", "withheld", "withheld", "verified"]
    assert [evidence_of(run, name).status for name in (OCF_RESIDUAL, OCF_CODE)] == ["unavailable", "unavailable"]


def test_another_report_s_version_of_the_year_changes_no_check_while_the_annual_report_is_read():
    # A later report restates net income in its comparative column without the opening balances: a
    # partial version, kept apart. The year is still read from its own annual report and ties to it.
    later = tables.Report(kind="annual", period_end=Y3.period_end, title="Synthetic annual report of the next year")
    assert agreed(Y2, lines=[*lines_of(Y2), *version(Y2, later, opening=False, net_income="57")]) == TIED


def test_a_later_complete_report_is_read_by_both_routes_and_the_year_is_then_not_validated():
    # The later report supplies every line, so both routes read the year from it (decision 35). The
    # anchors are the annual report's: no line of the later report has an anchor, and nothing is judged.
    later = tables.Report(kind="annual", period_end=Y3.period_end, title="Synthetic annual report of the next year")
    lines = [*lines_of(Y2), *full_version(Y2, later, net_income="57")]
    assert agreed(Y2, lines=lines) == (None, None, None, None, D(0))
    assert values(checks_run(Y2, lines=lines))["net_income"] == D(57)


def test_cash_paid_for_awards_is_one_more_rounded_figure_behind_the_derived_figure_in_both_routes():
    # The comparison ties at a reported 78 and n = 16 + 1 = 17, so the within-rounding bound moves from 8 to 8.5.
    assert agreed(Y1, **_awards_paid(-2, "78")) == TIED
    assert agreed(Y1, **_awards_paid(-2, "86.5")) == (D(0), D(0), D("8.5"), D(1), D(1))
    assert agreed(Y1, **_awards_paid(-2, "86.500001")) == (D(0), D(0), D("8.500001"), D(2), D(0))


def test_a_named_non_cash_anchor_without_the_statement_of_none_is_no_contradiction_in_both_routes():
    # Year three names its other items and so carries no statement of none: an anchor under a further named
    # item contradicts nothing (decision 74) and the year still ties.
    anchor = renamed(changed(anchor_of(Y3, "da_ppe"), value=D(0)), "noncash_gain_on_sale")
    assert agreed(Y3, anchors=[*anchors_of(Y3), anchor]) == TIED


def test_a_tax_refund_a_finance_credit_and_a_tax_credit_are_legitimate_signs_in_both_routes():
    # Each of the three items takes either sign (mapping, "Kind, sign and presence of each line").
    # Reported operating cash flow is moved with the item, so the year still ties: 80 - 77 - 3 - 18 + 18 = 0.
    assert agreed(Y1, anchors=anchors_of(Y1, **{TAXES_PAID: 18, REPORTED: 116})) == TIED
    assert agreed(Y1, anchors=anchors_of(Y1, **{FINANCE_COST: -3, REPORTED: 74})) == TIED
    assert agreed(Y1, anchors=anchors_of(Y1, **{TAX_EXPENSE: -18, REPORTED: 44})) == TIED


def test_negative_dividends_received_are_no_figure_of_the_report_in_both_routes():
    # Dividends received in investing are never negative: the comparison is not judged and the year not validated.
    assert agreed(Y1, anchors=[*anchors_of(Y1), dividends_row(Y1, -3)]) == (D(0), D(0), None, None, D(0))
    assert agreed(Y1, anchors=[*anchors_of(Y1), dividends_row(Y1, 0)]) == TIED


def test_a_line_anchor_dated_a_day_before_the_balance_date_is_no_anchor_of_the_line_in_both_routes():
    dated = anchor_of(Y1, "capex_ppe").observation_date - timedelta(days=1)
    anchors = [changed(row, observation_date=dated) if name_of(row) == "capex_ppe" else row for row in anchors_of(Y1)]
    assert agreed(Y1, anchors=anchors) == (D(0), None, D(0), D(0), D(0))


def test_one_line_labelled_a_projection_leaves_the_year_without_a_recalculated_check():
    # Decision 67: a year with a projected row is no report year, so the reference states no figure to set beside the withheld ones.
    lines = [changed(row, capture="analyst_projection", category="estimate") if name_of(row) == "capex_ppe" else row for row in lines_of(Y1)]
    assert recalculated(Y1, lines=lines) == (None,) * 5
    assert all(values(checks_run(Y1, lines=lines))[name] is None for name in CHECKED)


def test_a_stated_absence_the_checks_do_not_admit_changes_nothing_when_it_contradicts_no_anchor():
    # Dividends in investing and a line shown beside FCF take no statement (decision 75).
    assert agreed(Y1, assumptions=stating(Y1, "dividends_received_investing", "asset_sale_proceeds")) == TIED


# A figure that disagrees with the reference is not shown


def test_a_status_of_validated_forced_on_a_year_without_anchors_is_refused():
    run = checks_run(Y3, anchors=[], method=Altered(STATUS, lambda value: D(1)))
    status = output_of(run, STATUS)
    assert (status.status, status.value, status.reason) == ("withheld", None, MISMATCHED)
    assert evidence_of(run, STATUS).status == "mismatch"
    assert "Observed 1, expected 0 in code, using exact equality" in evidence_of(run, STATUS).explanation
    assert not year_is_verified(run)
    # The calculation itself is untouched and stays verified.
    assert (values(run)["fcf"], statuses(run)["fcf"]) == (D(54), "verified")


def test_a_pass_forced_on_a_failed_comparison_is_refused():
    run = checks_run(Y2, method=Altered(OCF_CODE, lambda value: D(0)), **without_the_acquisition_note())
    code = output_of(run, OCF_CODE)
    assert (code.status, code.value, code.reason) == ("withheld", None, MISMATCHED)
    assert "Observed 0, expected 2 in code" in evidence_of(run, OCF_CODE).explanation
    assert not year_is_verified(run)
    assert (values(run)[OCF_RESIDUAL], statuses(run)[OCF_RESIDUAL]) == (D(12), "verified")


@pytest.mark.parametrize("output_id", CHECKED)
@pytest.mark.parametrize("unit", [D(1), D(-1), D("1E-20")], ids=["one-more", "one-less", "a-small-fraction"])
def test_each_check_output_altered_in_a_test_double_is_refused_and_the_others_stay_verified(output_id, unit):
    # A year within rounding, so that no figure of the checks is zero by accident alone.
    case = {"lines": lines_of(Y1, capex_ppe=-31), "anchors": anchors_of(Y1, reported_operating_cash_flow=82)}
    honest = checks_run(Y1, **case)
    assert checked(honest) == (D(1), D(0), D(2), D(1), D(1)) and year_is_verified(honest)
    run = checks_run(Y1, method=Altered(output_id, lambda value: value + unit), **case)
    altered = output_of(run, output_id)
    assert (altered.status, altered.value, altered.reason) == ("withheld", None, MISMATCHED)
    assert evidence_of(run, output_id).status == "mismatch"
    assert not year_is_verified(run)
    assert {statuses(run)[name] for name in CHECKED if name != output_id} == {"verified"}


def test_a_status_forced_on_a_year_that_is_not_validated_for_a_fault_alone_is_refused():
    # Both codes are 0 and only an anchor of another issuer keeps the year from validating.
    anchors = [*anchors_of(Y1), foreign(again(anchor_of(Y1, "da_ppe")))]
    run = checks_run(Y1, anchors=anchors, method=Altered(STATUS, lambda value: D(1)))
    assert checked(run) == (D(0), D(0), D(0), D(0), None)
    assert output_of(run, STATUS).reason == MISMATCHED and not year_is_verified(run)


# What the reference gives no figure for


def test_a_projected_year_has_no_recalculated_check_and_none_to_compare():
    snapshot, assumptions = tables.projected_year_snapshot(IDENTITY, P1), tables.projected_year_assumptions(P1)
    calculations = annual_fcf_reference().calculations
    assert [calculations[name](snapshot, assumptions) for name in CHECKED] == [None] * 5
    run = run_of(snapshot, assumptions)
    for name in CHECKED:
        assert (statuses(run)[name], values(run)[name], evidence_of(run, name).status) == ("withheld", None, "unavailable")
    assert year_is_verified(run)


def test_house_lines_of_another_issuer_have_no_recalculated_check():
    # Decision 67: no figure is stated from rows that are not the snapshot's own issuer's.
    lines = [changed(row, entity_id="ANOTHER-ISSUER") for row in lines_of(Y1)]
    assert recalculated(Y1, lines=lines) == (None,) * 5
    assert {evidence_of(checks_run(Y1, lines=lines), name).status for name in CHECKED} == {"unavailable"}


def test_a_residual_the_method_withholds_is_not_compared_and_the_figures_beside_it_verify():
    # 2 less 1E-38 has 39 digits: the result cannot state that residual, so the method withholds it alone.
    run = checks_run(Y1, lines=lines_of(Y1, net_income_nci="1E-38"))
    assert (values(run)[LINE_RESIDUAL], statuses(run)[LINE_RESIDUAL]) == (None, "withheld")
    assert output_of(run, LINE_RESIDUAL).reason != MISMATCHED
    # The recalculated residual cannot be stated either, so there is nothing to compare.
    assert evidence_of(run, LINE_RESIDUAL).status == "unavailable"
    assert (values(run)[LINE_CODE], statuses(run)[LINE_CODE]) == (D(2), "verified")
    assert (values(run)[STATUS], statuses(run)[STATUS]) == (D(0), "verified")


# Only identifiers change when the identifiers are replaced, and row order changes nothing


def _for_identity(identity, year, *, without=(), unanchored=()):
    """The year's snapshot for an identity, without the lines `without` and without the anchors of either list."""
    document = tables.actual_year_snapshot(identity, year).model_dump()
    for item in document["tables"]:
        dropped = (*without, *unanchored) if item["table_id"] == "anchors" else without
        item["rows"] = [row for row in item["rows"] if row["metric_id"].partition("@")[0] not in dropped]
    return InputSnapshotV2.model_validate(document)


@pytest.mark.parametrize(("without", "unanchored", "expected"), [
    ((), (), TIED), ((ACQUIRED,), (), (D(0), D(0), D(12), D(2), D(0))), ((), ("da_ppe",), (D(0), None, D(0), D(0), D(0))),
], ids=["validated", "comparison-fails", "anchor-missing"])
def test_a_rerun_with_only_the_identifiers_replaced_gives_the_same_verified_checks(without, unanchored, expected):
    other = tables.Identity(bundle_id="bundle-synthetic-issuer-b", frozen_at=IDENTITY.frozen_at, cutoff=IDENTITY.cutoff,
                            entity_id="SYNTHETIC-ISSUER-B", listing_id="SYNB.TEST")
    assumptions = stating(Y2, *without)
    first, second = (run_of(_for_identity(identity, Y2, without=without, unanchored=unanchored), assumptions)
                     for identity in (IDENTITY, other))
    assert checked(second) == expected
    assert {row.entity_id for table in second.inputs.tables for row in table.rows} == {other.entity_id}
    assert first.outputs == second.outputs and first.trace == second.trace
    fingerprint = {"input_fingerprint"}
    assert [item.model_dump(exclude=fingerprint) for item in first.verification] == [
        item.model_dump(exclude=fingerprint) for item in second.verification]
    stated = [name for name in CHECKED if values(second)[name] is not None]
    assert STATUS in stated and {statuses(second)[name] for name in stated} == {"verified"}


def test_the_recalculated_checks_do_not_depend_on_the_order_of_the_rows():
    line, anchor = shown(Y1, 2)
    cases = [
        {},
        {"lines": lines_of(Y1, net_income=52, da_ppe=20), "anchors": anchors_of(Y1, without=("capex_ppe", TAXES_PAID))},
        {"anchors": [foreign(row) if index % 3 == 0 else relabelled(row) if index % 3 == 1 else row
                     for index, row in enumerate(anchors_of(Y1))]},
        {"anchors": [*anchors_of(Y1), again(anchor_of(Y1, "da_ppe"), value=D(99)), again(anchor_of(Y1, REPORTED))]},
        {"lines": [*lines_of(Y1), line, again(line, value=D(5))], "anchors": [*anchors_of(Y1), anchor]},
    ]
    for case in cases:
        assert recalculated(Y1, **case) == recalculated(Y1, reverse=True, **case)
        assert checks_run(Y1, **case).outputs == checks_run(Y1, reverse=True, **case).outputs


# A search for a year on which the two routes state different figures

DELTAS = ("0.4", "1", "1.000001", "2", "7.5", "8", "8.5", "9", "12", "-0.4", "-1", "-1.000001", "-2", "-8", "-8.5",
          "-9", "-12")
KINDS = ("balance", "profit", "expense", "flow", "movement", None)
STATEMENTS = (UNIT, REPORTED, FINANCE_COST, TAX_EXPENSE, TAXES_PAID, "dividends_received_investing", OTHER_ITEMS,
              "noncash_impairment", ACQUIRED, "asset_sale_proceeds", "net_income_nci", "da_ppe", "owc_prepaid",
              "stock_compensation_cash_paid", "noncash_item_one")
SHOWN = {"asset_sale_proceeds": "flow", "acquisitions": "flow", "business_disposals": "flow",
         "discontinued_operations": "profit", "owc_write_down": "expense"}


# The example's rows and documents per year, built once: a row is immutable, and each case copies the lists.
EXAMPLE = {year.label: (tuple(lines_of(year)), tuple(anchors_of(year)), assumptions_of(year).model_dump(),
                        tables.actual_year_snapshot(IDENTITY, year).model_dump()) for year in data.ACTUAL_YEARS}


class Case:
    """One perturbed year: its rows and statements, changed in place by the perturbations below."""

    def __init__(self, year, rng):
        self.year, self.rng = year, rng
        lines, anchors, assumptions, _ = EXAMPLE[year.label]
        self.lines, self.anchors, self.assumptions = list(lines), list(anchors), dict(assumptions)
        if rng.random() < 0.04:
            # The whole year under another report's identity, statements included.
            later = _later_report(year)
            self.lines, self.anchors, self.assumptions = later["lines"], later["anchors"], later["assumptions"].model_dump()
        self.assumptions["assumptions"] = list(self.assumptions["assumptions"])

    def swap(self, rows, change):
        index = self.rng.randrange(len(rows))
        rows[index] = change(rows[index])

    def add(self, line, anchor, *, anchored=True, unstate=()):
        self.lines.append(line)
        if anchored:
            self.anchors.append(anchor)
        dropped = {f"stated_absent.{name}" for name in unstate}
        self.assumptions["assumptions"] = [
            item for item in self.assumptions["assumptions"] if item["assumption_id"] not in dropped]

    def state(self, name):
        self.assumptions["assumptions"].append(
            {"assumption_id": f"stated_absent.{name}", "value_type": "boolean", "value": True,
             "origin": "user_supplied", "rationale": "The report has no such line", "author": data.AUTHOR})

    def built(self):
        """The snapshot and the assumption set of the case, each rebuilt through its contract."""
        document = dict(EXAMPLE[self.year.label][3])
        supplied = {"house_lines": self.lines, "anchors": self.anchors}
        document["tables"] = [
            item | {"rows": sorted(supplied.get(item["table_id"], ()), key=lambda row: row.record_id)}
            for item in document["tables"]]
        return InputSnapshotV2.model_validate(document), AssumptionSet.model_validate(self.assumptions)


def _nudge(row, rng):
    return changed(row, value=row.value + D(rng.choice(DELTAS)))


def _new_line(case, rng):
    year, choice = case.year, rng.randrange(5)
    capex, anchor = line_of(year, "capex_ppe"), anchor_of(year, "capex_ppe")
    anchored = rng.random() < 0.8
    if choice == 0:
        name = rng.choice(tuple(SHOWN))
        value = D(rng.choice(("2", "-2", "0")))
        basis = SHOWN[name] if rng.random() < 0.8 else "balance"
        case.add(renamed(changed(capex, value=value, context={"basis": basis}), name),
                 renamed(changed(anchor, value=value, context={"basis": SHOWN[name]}), name), anchored=anchored)
    elif choice == 1:
        value = D(rng.choice(("3", "-3", "0")))
        named = {"value": value, "context": {"basis": "expense"}}
        case.add(renamed(changed(capex, **named), "noncash_item_one"), renamed(changed(anchor, **named), "noncash_item_one"),
                 anchored=anchored, unstate=(OTHER_ITEMS,) if rng.random() < 0.9 else ())
    elif choice == 2:
        value = D(rng.choice(("-2", "0")))
        case.add(renamed(changed(capex, value=value), "stock_compensation_cash_paid"),
                 renamed(changed(anchor, value=value), "stock_compensation_cash_paid"), anchored=anchored,
                 unstate=("stock_compensation_cash_paid",))
    elif choice == 3:
        case.add(renamed(capex, "net_borrowing"), renamed(anchor, "net_borrowing"), anchored=anchored)
    else:
        case.anchors.append(dividends_row(year, rng.choice((0, 3, -3, "0.5"))))


def _as_stock(row):
    return changed(row, context={"quantity": "stock", "period_start": None})


def _a_day_earlier(row):
    day = row.observation_date - timedelta(days=1)
    return changed(row, observation_date=day, context={"period_end": day})


def _unstatable(case, rng):
    case.lines = [changed(row, value=D("1E-38")) if name_of(row) == "net_income" else row for row in case.lines]
    case.anchors = [changed(row, value=D("1E-38")) if name_of(row) == "net_income" else row for row in case.anchors]


PERTURBATIONS = (
    lambda case, rng: case.swap(case.anchors, lambda row: _nudge(row, rng)),
    lambda case, rng: case.swap(case.anchors, lambda row: _nudge(row, rng)),
    lambda case, rng: case.swap(case.lines, lambda row: _nudge(row, rng)),
    lambda case, rng: case.swap(case.anchors, lambda row: changed(row, value=-row.value)),
    lambda case, rng: case.anchors.pop(rng.randrange(len(case.anchors))),
    lambda case, rng: case.swap(case.anchors, foreign),
    lambda case, rng: case.swap(case.anchors, relabelled),
    lambda case, rng: case.anchors.append(foreign(again(rng.choice(case.anchors)))),
    lambda case, rng: case.anchors.append(again(rng.choice(case.anchors))),
    lambda case, rng: case.swap(case.anchors, lambda row: rescaled(row, rng.choice((0, 3, 9)))),
    lambda case, rng: setattr(case, "anchors", [rescaled(row, 3) for row in case.anchors]),
    lambda case, rng: setattr(case, "lines", [rescaled(row, rng.choice((0, 3))) for row in case.lines]),
    lambda case, rng: setattr(case, "anchors", [
        changed(row, value=D(rng.choice(("0.5", "2", "10", "0", "-1", "9E+33", "1E+10")))) if name_of(row) == UNIT else row
        for row in case.anchors]),
    lambda case, rng: case.swap(case.anchors, lambda row: changed(row, context={"basis": rng.choice(KINDS)})),
    lambda case, rng: case.swap(case.anchors, lambda row: changed(row, context={"fiscal_period": "FY2020"})),
    lambda case, rng: case.swap(case.anchors, lambda row: changed(row, context={"frequency": "half_year"})),
    lambda case, rng: case.swap(case.anchors, lambda row: changed(row, context={"currency": "XXX"})),
    lambda case, rng: case.swap(case.anchors, lambda row: changed(
        row, metric_id=row.metric_id.replace("annual.", "half_year."), record_id=row.record_id.replace("annual.", "half_year."))),
    lambda case, rng: case.swap(case.anchors, _as_stock),
    lambda case, rng: case.swap(case.anchors, _a_day_earlier),
    lambda case, rng: setattr(case, "anchors", [
        changed(row, context={"currency": "XXX"}) if row.context.unit == "currency" else row for row in case.anchors]),
    lambda case, rng: setattr(case, "anchors", [
        changed(row, context={"period_start": case.year.period_start, "quantity": "flow"}) if name_of(row) == UNIT else row
        for row in case.anchors]),
    lambda case, rng: case.state(rng.choice(STATEMENTS)),
    lambda case, rng: case.assumptions["assumptions"].pop(rng.randrange(len(case.assumptions["assumptions"]))),
    _new_line,
    _new_line,
    _unstatable,
)


def _both_routes(snapshot, assumptions):
    stated = {item.output_id: item.value for item in AnnualFcf().calculate(snapshot, assumptions).outputs}
    calculations = annual_fcf_reference().calculations
    return tuple((stated[name], calculations[name](snapshot, assumptions)) for name in CHECKED)


@pytest.mark.parametrize("seed", [20261208, 20261209, 20261210, 20261211])
def test_no_perturbed_year_is_found_on_which_the_method_and_the_reference_state_different_checks(seed):
    # Four seeds of 1,300 admitted years each: 5,200 perturbed years in all.
    rng = random.Random(seed)
    searched, compared, disagreements = 0, 0, []
    seen = {name: set() for name in CHECKED}
    while searched < 1300:
        case = Case(rng.choice(data.ACTUAL_YEARS), rng)
        applied = [rng.randrange(len(PERTURBATIONS)) for _ in range(rng.choice((1, 1, 2, 2, 3, 4)))]
        try:
            for index in applied:
                PERTURBATIONS[index](case, rng)
            snapshot, assumptions = case.built()
        except (ValidationError, ValueError, IndexError):
            # Not a snapshot the contract admits, such as two rows with one table key.
            continue
        searched += 1
        # The reference raises for no snapshot the contract admits: an exception fails the test here.
        for name, (method, reference) in zip(CHECKED, _both_routes(snapshot, assumptions), strict=True):
            if method is None:
                continue
            compared += 1
            seen[name].add(method)
            # A reference that gives no figure where the method states one is a disagreement too.
            if method != reference:
                disagreements.append((case.year.label, applied, name, method, reference))
    assert disagreements == []
    # The search is not vacuous: both statuses, every code and non-zero residuals of either sign were compared.
    assert compared > 2 * searched
    assert seen[STATUS] == {D(0), D(1)} and seen[LINE_CODE] == {D(0), D(2)} and seen[OCF_CODE] == {D(0), D(1), D(2)}
    assert any(value > 0 for value in seen[OCF_RESIDUAL]) and any(value < 0 for value in seen[OCF_RESIDUAL])
    assert len(seen[LINE_RESIDUAL]) > 5


def test_anchor_tables_with_unusual_content_raise_nothing_and_never_validate():
    unit = anchor_of(Y1, UNIT)
    odd = [
        [changed(row, metric_id=name_of(row)) for row in anchors_of(Y1)],
        [changed(unit, metric_id="@annual.2023-12-31", record_id="anchor.nameless")],
        [changed(row, metric_id=f"{name_of(row)}@") for row in anchors_of(Y1)],
        [changed(row, context={"scale": 18}) for row in anchors_of(Y1)],
        [changed(row, value=D("9" * 38)) for row in anchors_of(Y1)],
    ]
    for anchors in odd:
        figures = recalculated(Y1, anchors=anchors)
        assert figures[4] == D(0)


# The support module of the reference does not import the method


def test_the_checks_reference_imports_nothing_from_the_method_package():
    path = Path(checks_reference.__file__)
    imported = imported_modules(path, checks_reference.__name__)
    assert f"{PACKAGE}.contracts.v2.inputs" in imported
    assert not [name for name in imported if name.startswith(f"{PACKAGE}.models")]
    # It does not reach the method through the reference module either, which imports it.
    assert not [name for name in imported if name.startswith(f"{PACKAGE}.verification")]
    tree = ast.parse(path.read_text(encoding="utf-8"))
    called = {node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", "")
              for node in ast.walk(tree) if isinstance(node, ast.Call)}
    assert called.isdisjoint({"__import__", "import_module", "exec", "eval"})
