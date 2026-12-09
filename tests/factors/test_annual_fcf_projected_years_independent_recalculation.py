"""The independent reference recalculates projected years by its own statement of their rules.

A projected year is "verified" when the reference, which imports nothing from the method
package, reaches the same figures from the same snapshot. The reference restates what a
projection must carry before it gives a figure: one assumption identity, its owner, the
statement on interest on excess cash and, for year one, a validated last actual year whose
closing net operating working capital equals the total of year one's opening balances. A
projection that fails one of these has no reference figure, so a method that showed its FCF
would not be verified.

These tests state the reference's answer for each rule, search perturbed projected
snapshots for a disagreement between the two routes, run method doubles that skip a rule
and expect them to stay unverified, and feed both routes malformed tables to show that
neither raises.

Tables come from the shared builder under `.kiro/specs/equity-analysis-storybook/input-mapping.md`.
"""

import ast
import random
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal as D
from pathlib import Path

import pytest
import qopenbb_data.modeling.models.issuer.annual_fcf as method_module
import qopenbb_data.modeling.models.issuer.annual_fcf_projection as projection_module
import qopenbb_data.modeling.verification.issuer.annual_fcf_projection_reference as projection_reference
import qopenbb_data.modeling.verification.issuer.annual_fcf_report_reference as report_reference
from fixtures import issuer_example_data as data
from pydantic import ValidationError
from qopenbb_data.modeling.contracts.inputs import AssumptionSet
from qopenbb_data.modeling.contracts.v2 import ModelRunV2
from qopenbb_data.modeling.models.issuer.annual_fcf import OUTPUT_IDS, AnnualFcf
from qopenbb_data.modeling.verification.issuer.annual_fcf_reference import annual_fcf_reference
from test_annual_fcf_projected_years_start_from_a_validated_year import (
    CLOSING,
    OWNER,
    STATEMENT,
    STATUS,
    assumptions_of,
    changed,
    lines_of,
    name_of,
    output_of,
    parents,
    run,
    run_of,
    snapshot_of,
    stated,
    values,
    withheld_reason,
    with_value,
    without,
)

Y1, Y2, Y3 = data.ACTUAL_YEARS
P1, P2, P3, P4, P5 = data.PROJECTED_YEARS
REFERENCE = annual_fcf_reference()
# The figures both routes state for a projected year: the sums and what the valuation reads.
COMPARED = ("fcf", "fcf_after_stock_compensation_cost", "derived_operating_cash_flow", "owc_change", CLOSING,
            "net_borrowing", "net_income", "lease_principal")
SEARCH_SEEDS, PER_SEED = 40, 60


def recalculated(year=P1, lines=None, last_actual=None, output_id="fcf", **assumptions):
    return REFERENCE.calculations[output_id](snapshot_of(year, lines, last_actual), assumptions_of(year, **assumptions))


# The reference's own statement of the rules


@pytest.mark.parametrize(("year", "fcf"), tuple(zip(data.PROJECTED_YEARS, (55, 58, 61, 63, 68), strict=True)),
                         ids=lambda item: getattr(item, "label", None))
def test_the_reference_recalculates_the_fcf_of_each_projected_year_from_the_snapshot_alone(year, fcf):
    assert recalculated(year) == D(fcf)
    assert recalculated(year, output_id="net_borrowing") == year.flows["net_borrowing"]
    # No report check is recalculated for a year without a report.
    assert recalculated(year, output_id="validation_status") is None


@pytest.mark.parametrize("last_actual", [
    parents(status=D(0)), parents(status=D(2)), parents(withheld=(STATUS,)), parents(withheld=(CLOSING,)),
    [row for row in parents() if row.metric_id.endswith(CLOSING)],
    [row for row in parents() if row.metric_id.endswith(STATUS)], [],
    parents(year=Y2, closing=D(112)), parents(closing=D(111)),
], ids=["status-0", "status-2", "status-withheld", "closing-withheld", "no-status-row", "no-closing-row", "empty-table",
        "an-earlier-year", "another-closing-figure"])
def test_the_reference_has_no_figure_for_a_year_one_that_does_not_start_from_a_validated_year(last_actual):
    # Decision 67: these are rules of the design the reference states itself, so it gives no figure.
    snapshot, assumptions = snapshot_of(P1, None, last_actual), assumptions_of(P1)
    assert all(calculate(snapshot, assumptions) is None for calculate in REFERENCE.calculations.values())


def test_the_reference_has_no_figure_for_a_predecessor_that_is_no_verified_result_or_is_stated_twice():
    typed = [changed(row, category="raw", capture="issuer_report") for row in parents()]
    assert recalculated(P1, last_actual=typed) is None
    (status,) = [row for row in parents() if row.metric_id.endswith(STATUS)]
    second = changed(status, record_id=status.record_id + ".second", published_at=datetime(2026, 3, 1, tzinfo=UTC))
    assert recalculated(P1, last_actual=[*parents(), second]) is None


def closing_as(value, **context):
    return [changed(row, context=context, value=D(str(value))) if row.metric_id.endswith(CLOSING) else row
            for row in parents()]


def test_the_reference_compares_the_closing_figure_in_single_units_and_never_across_currencies():
    # Decision 92.
    for value, scale in (("112000", 3), ("112000000", 0), ("0.112", 9)):
        assert recalculated(P1, last_actual=closing_as(value, scale=scale)) == D(55)
    assert recalculated(P1, last_actual=closing_as(112, scale=3)) is None
    assert recalculated(P1, last_actual=closing_as(112, currency="XTT")) is None


def test_the_reference_has_no_figure_for_a_year_one_with_another_account_set_or_opening_balance():
    absent = [stated("stated_absent.owc_inventories", True, "boolean")]
    assert recalculated(P1, lines=without(lines_of(P1), "owc_inventories"), stating=absent) is None
    assert recalculated(P1, lines=with_value(lines_of(P1), "owc_trade_payables", 80, opening=True)) is None
    # The total is what the predecessor carries: a balance moved between accounts is not seen.
    moved = with_value(with_value(lines_of(P1), "owc_trade_receivables", 120, opening=True),
                       "owc_inventories", 77, opening=True)
    assert recalculated(P1, lines=moved) == D(55)


@pytest.mark.parametrize("assumptions", [
    {"version": "upside.v1"}, {"dropping": (OWNER,)}, {"dropping": (STATEMENT,)},
    {"stating": [stated(OWNER, "A house default", "text", origin="method_default")]},
    {"stating": [stated(OWNER, D(1), "decimal")]}, {"stating": [stated(STATEMENT, False, "boolean")]},
    {"stating": [stated(STATEMENT, True, "boolean", origin="method_default")]},
], ids=["another-identity", "no-owner", "no-statement", "owner-without-author", "owner-not-a-text", "statement-false",
        "statement-without-author"])
@pytest.mark.parametrize("year", [P1, P4], ids=lambda year: year.label)
def test_the_reference_has_no_figure_for_a_projection_without_its_identity_owner_or_statement(year, assumptions):
    assert recalculated(year, **assumptions) is None


def test_a_house_default_owner_or_statement_that_names_an_author_withholds_the_year():
    # The contract lets a method default name an author; decisions 90 and 93 need the owner's own statement.
    for assumption_id, value, value_type in ((OWNER, "A house default", "text"), (STATEMENT, True, "boolean")):
        item = stated(assumption_id, value, value_type, origin="method_default") | {"author": data.AUTHOR}
        assert values(run(P2, stating=[item]))["fcf"] is None
        assert recalculated(P2, stating=[item]) is None
        assert f"Assumption '{assumption_id}'" in withheld_reason(run(P2, stating=[item]))


def test_the_reference_has_no_figure_for_a_line_whose_source_is_not_the_assumption_identity():
    lines = [changed(row, source_record_id="another.v9") if name_of(row) == "capex_ppe" else row for row in lines_of(P3)]
    assert recalculated(P3, lines=lines) is None


def test_the_reference_has_no_figure_for_a_set_under_another_identity_when_every_line_is_supplied():
    # With every line supplied, no statement of absence is keyed to the set's version, so only the
    # identity rule tells the two identities apart.
    absent = [item.assumption_id.removeprefix("stated_absent.") for item in assumptions_of(P2).assumptions
              if item.assumption_id.startswith("stated_absent.")]
    lines = lines_of(P2)
    income = next(row for row in lines if name_of(row) == "net_income")
    receivables = [row for row in lines if name_of(row) == "owc_trade_receivables"]
    extra = []
    for line in absent:
        name = "noncash_interest_accretion" if line == "noncash_other_named_items" else line
        balance = data.kind_of(name) == "balance"
        context = None if balance else {"basis": data.kind_of(name)}
        extra += [changed(row, context, metric_id=row.metric_id.replace(name_of(row), name, 1),
                          record_id=row.record_id.replace(name_of(row), name, 1), value=D(0))
                  for row in (receivables if balance else [income])]
    dropping = tuple(f"stated_absent.{line}" for line in absent)
    assert recalculated(P2, lines=[*lines, *extra], dropping=dropping) == D(58)
    assert recalculated(P2, lines=[*lines, *extra], dropping=dropping, version="upside.v1") is None


def test_the_reference_reads_year_one_from_the_opening_balance_date_and_not_from_the_year_label():
    assert recalculated(P2, effective_date=P2.opening_date) is None
    assert recalculated(P2) == D(58)


@pytest.mark.parametrize("case", [
    {"year": P1, "effective_date": P1.period_end}, {"year": P3, "effective_date": P5.period_end},
    {"year": P2, "last_actual": parents()}, {"year": P5, "last_actual": parents(status=D(0))},
    {"year": P1, "effective_date": date(2025, 12, 30)},
], ids=["year-one-before-the-effective-date", "year-three-before-the-effective-date", "year-two-with-a-predecessor",
        "year-five-with-a-predecessor", "year-one-moved-off-the-effective-date"])
def test_the_reference_has_no_figure_for_a_forecast_that_would_skip_the_start_check(case):
    # Decision 91: a year that opens before the effective date, or a later year that carries
    # rows of a last actual year, is not recalculated.
    options = dict(case)
    year = options.pop("year")
    assert recalculated(year, last_actual=options.pop("last_actual", None), **options) is None


# A method that skips a rule is not verified


FAULTS = {
    "status-0": {"last_actual": parents(status=D(0))},
    "no-predecessor": {"last_actual": []},
    "another-account-set": {"lines": without(lines_of(P1), "owc_inventories"),
                            "stating": [stated("stated_absent.owc_inventories", True, "boolean")]},
    "another-closing-figure": {"last_actual": parents(closing=D(110))},
    "another-identity": {"version": "upside.v1"},
    "no-owner": {"dropping": (OWNER,)},
    "no-statement": {"dropping": (STATEMENT,)},
    "opens-before-the-effective-date": {"effective_date": P1.period_end},
    "moved-off-the-effective-date": {"last_actual": parents(status=D(0)), "effective_date": date(2025, 12, 30)},
    "later-year-with-a-predecessor": {"year": P2, "last_actual": parents(status=D(0))},
}


@pytest.mark.parametrize("fault", FAULTS)
def test_a_method_that_skips_the_rules_of_a_projection_states_fcf_that_is_not_verified(fault, monkeypatch):
    case = dict(FAULTS[fault])
    year = case.pop("year", P1)
    snapshot = snapshot_of(year, case.pop("lines", None), case.pop("last_actual", None))
    assumptions = assumptions_of(year, **case)
    honest = run_of(snapshot, assumptions)
    assert values(honest)["fcf"] is None
    # The double: the same method without the rules of a projected year.
    monkeypatch.setattr(method_module, "projection_faults", lambda *arguments: ())
    result = run_of(snapshot, assumptions)
    assert isinstance(result, ModelRunV2)
    fcf = output_of(result, "fcf")
    evidence = next(item for item in result.verification if item.output_id == "fcf")
    assert fcf.status != "verified"
    assert (evidence.status, evidence.explanation) == ("unavailable", "Independent calculation has insufficient evidence")
    assert "verified" not in {output.status for output in result.outputs}


class Altered:
    """Test double: the method with the FCF of a projected year altered after the calculation."""

    def describe(self):
        return AnnualFcf().describe()

    def calculate(self, inputs, assumptions):
        result = AnnualFcf().calculate(inputs, assumptions)
        outputs = tuple(output.model_copy(update={"value": output.value + 1}) if output.output_id == "fcf" else output
                        for output in result.outputs)
        return type(result)(outputs=outputs, trace=result.trace)


@pytest.mark.parametrize("year", data.PROJECTED_YEARS, ids=lambda year: year.label)
def test_a_projected_fcf_altered_by_one_unit_is_refused(year):
    result = run_of(snapshot_of(year), assumptions_of(year), method=Altered())
    fcf = output_of(result, "fcf")
    assert (fcf.status, fcf.value) == ("withheld", None)
    assert next(item.status for item in result.verification if item.output_id == "fcf") == "mismatch"


# Search for a disagreement between the method and the reference


def _earlier(rows, name):
    return min(row.observation_date for row in rows if name_of(row) == name)


def _prepaid(rng, lines):
    receivables = sorted((row for row in lines if name_of(row) == "owc_trade_receivables"),
                         key=lambda row: row.observation_date)
    return [changed(row, metric_id=row.metric_id.replace("owc_trade_receivables", "owc_prepaid"),
                    record_id=row.record_id.replace("owc_trade_receivables", "owc_prepaid"), value=D(rng.randint(0, 9)))
            for row in receivables]


def perturbed(rng):
    """One projected snapshot with up to three changes, each a fault or a variation both routes judge."""
    year = rng.choice((P1, P1, P1, P2, P3, P4, P5))
    case = {"lines": lines_of(year), "held": parents() if year is P1 else [], "dropping": set(), "stating": {},
            "fields": {}}

    def held(**options):
        case["held"] = parents(**options)

    def parent_row(suffix, context=None, **fields):
        case["held"] = [changed(row, context, **fields) if row.metric_id.endswith(suffix) else row for row in case["held"]]

    def value(name, amount, opening=False):
        if any(name_of(row) == name for row in case["lines"]):
            case["lines"] = with_value(case["lines"], name, amount, opening=opening)

    def prepaid():
        if not any(name_of(row) == "owc_prepaid" for row in case["lines"]):
            case["lines"] += _prepaid(rng, case["lines"])
            case["dropping"].add("stated_absent.owc_prepaid")

    def leave_out(name, state_absent):
        case["lines"] = without(case["lines"], name)
        if state_absent:
            case["stating"][f"stated_absent.{name}"] = stated(f"stated_absent.{name}", True, "boolean")

    def source():
        victim = rng.choice(sorted({name_of(row) for row in case["lines"]}))
        case["lines"] = [changed(row, source_record_id="another.v9") if name_of(row) == victim else row
                         for row in case["lines"]]

    changes = (
        lambda: held(status=D(rng.choice((0, 2, 1)))), lambda: held(status=D("1.0")),
        lambda: held(withheld=(STATUS,)), lambda: held(withheld=(CLOSING,)),
        lambda: held(closing=D(rng.choice((111, 112, 113, 40)))), lambda: held(year=Y2, closing=D(112)),
        lambda: case.update(held=[row for row in case["held"] if not row.metric_id.endswith(rng.choice((STATUS, CLOSING)))]),
        lambda: case.update(held=[]), lambda: case.update(held=parents(status=D(rng.choice((0, 1))))),
        lambda: parent_row(CLOSING, {"scale": 3}), lambda: parent_row(CLOSING, {"currency": "XTT"}),
        lambda: parent_row(CLOSING, {"scale": 3}, value=D(rng.choice((112000, 112001, 117000)))),
        lambda: parent_row(CLOSING, {"scale": 9}, value=D("0.112")),
        lambda: case["fields"].update(effective_date=rng.choice((year.period_end, date(2031, 6, 30)))),
        lambda: parent_row(rng.choice((STATUS, CLOSING)), category="raw", capture="issuer_report"),
        lambda: value(rng.choice(("owc_trade_receivables", "owc_inventories", "owc_trade_payables")),
                      rng.randint(60, 130), opening=True),
        lambda: value(rng.choice(("owc_trade_receivables", "owc_inventories", "owc_trade_payables")), rng.randint(60, 160)),
        lambda: value(rng.choice(("net_income", "da_ppe", "noncash_deferred_tax", "net_borrowing")), rng.randint(0, 90)),
        lambda: value(rng.choice(("capex_ppe", "lease_principal")), -rng.randint(0, 50)),
        prepaid, source,
        lambda: leave_out(rng.choice(("owc_inventories", "lease_principal", "noncash_deferred_tax", "da_intangibles")),
                          rng.random() < 0.6),
        lambda: leave_out("net_borrowing", False),
        lambda: case["fields"].update(version=rng.choice(("upside.v1", data.ASSUMPTION_IDENTITY))),
        lambda: case["fields"].update(effective_date=rng.choice(
            (_earlier(case["lines"], "owc_trade_receivables"), Y3.period_end, Y3.period_end - timedelta(days=1)))),
        lambda: case["dropping"].add(rng.choice((OWNER, STATEMENT))),
        lambda: case["stating"].update({OWNER: stated(OWNER, "A house default", "text", origin="method_default")}),
        lambda: case["stating"].update({STATEMENT: stated(STATEMENT, rng.random() < 0.5, "boolean")}),
    )
    for change in rng.sample(changes, rng.randint(0, 3)):
        try:
            change()
        except ValidationError:
            # The contract refuses the row, such as a null predecessor row under another label.
            continue
    rng.shuffle(case["lines"])
    snapshot = snapshot_of(year, case["lines"], case["held"], ordered=False)
    return snapshot, assumptions_of(year, dropping=tuple(case["dropping"]), stating=list(case["stating"].values()),
                                    **case["fields"])


@pytest.mark.parametrize("seed", range(SEARCH_SEEDS))
def test_no_perturbed_projected_snapshot_separates_the_method_from_the_reference(seed):
    rng = random.Random(f"projected-years-{seed}")
    shown = 0
    for _ in range(PER_SEED):
        snapshot, assumptions = perturbed(rng)
        figures = {output.output_id: output.value for output in AnnualFcf().calculate(snapshot, assumptions).outputs}
        expected = {name: REFERENCE.calculations[name](snapshot, assumptions) for name in COMPARED}
        assert {name: figures[name] for name in COMPARED} == expected, (seed, assumptions.model_dump(mode="json"))
        shown += figures["fcf"] is not None
    # Both answers occur in every seed: a search that only ever withholds would prove nothing.
    assert 0 < shown < PER_SEED


def test_the_search_covers_at_least_two_thousand_snapshots():
    assert SEARCH_SEEDS * PER_SEED >= 2000


# No table content makes either route raise


def mangled(rng):
    """A projected snapshot with rows removed, repeated, relabelled or misdated, as far as the contract admits them."""
    year = rng.choice(data.PROJECTED_YEARS)
    lines, held = lines_of(year), parents(status=D(rng.choice((0, 1))), withheld=rng.choice(((), (STATUS,), (CLOSING,))))

    def some(rows, change):
        return [change(row) if rng.random() < 0.15 else row for row in rows]

    day = date(2025, rng.randint(1, 12), rng.randint(1, 28))
    changes = (
        lambda rows: [row for row in rows if rng.random() > 0.2],
        lambda rows: [*rows, *(changed(row, record_id=row.record_id + ".again", published_at=datetime(2026, 1, 5, tzinfo=UTC))
                               for row in rows if rng.random() < 0.2)],
        lambda rows: some(rows, lambda row: changed(row, metric_id=row.metric_id.partition("@")[0])),
        lambda rows: some(rows, lambda row: changed(row, metric_id=f"unknown_line@{rng.choice(('base.v1', ''))}")),
        lambda rows: some(rows, lambda row: changed(row, capture="provider_api", category="provider")),
        lambda rows: some(rows, lambda row: changed(row, entity_id="ANOTHER-ISSUER")),
        lambda rows: some(rows, lambda row: changed(row, value=-row.value if row.value is not None else None)),
        lambda rows: some(rows, lambda row: changed(row, source_record_id=None)),
        lambda rows: some(rows, lambda row: changed(row, context={"basis": rng.choice(("flow", "balance", None))})),
        lambda rows: some(rows, lambda row: changed(row, context={"currency": "XTT", "scale": rng.choice((0, 3))})),
        lambda rows: some(rows, lambda row: changed(row, context={"unit": "code", "currency": None, "scale": 0})),
        lambda rows: some(rows, lambda row: changed(row, observation_date=day, context={"period_end": day})),
        lambda rows: some(rows, lambda row: changed(row, context={"fiscal_period": "FY1999"})),
    )
    for change in rng.sample(changes, rng.randint(1, 4)):
        target = rng.choice(("lines", "held"))
        try:
            if target == "lines":
                lines = change(lines)
            else:
                held = change(held)
        except ValidationError:
            # The contract refuses the row, so no snapshot can hold it.
            continue
    document = assumptions_of(year).model_dump()
    document["assumptions"] = [item for item in document["assumptions"] if rng.random() > 0.2]
    document["effective_date"] = rng.choice((Y3.period_end, year.opening_date, year.period_end, date(1999, 1, 1)))
    document["version"] = rng.choice((data.ASSUMPTION_IDENTITY, "annual.2025-12-31", "x"))
    return snapshot_of(year, lines, held, ordered=False), AssumptionSet.model_validate(document)


@pytest.mark.parametrize("seed", range(20))
def test_no_content_of_a_projected_snapshot_makes_the_method_or_the_reference_raise(seed):
    rng = random.Random(f"mangled-{seed}")
    built = 0
    for _ in range(30):
        try:
            snapshot, assumptions = mangled(rng)
        except ValidationError:
            # Two rows with one table key, or a null in a table that is not nullable: no snapshot exists.
            continue
        built += 1
        result = AnnualFcf().calculate(snapshot, assumptions)
        assert tuple(output.output_id for output in result.outputs) == OUTPUT_IDS
        assert all(output.value is not None or output.reason for output in result.outputs)
        for calculate in REFERENCE.calculations.values():
            calculate(snapshot, assumptions)
        assert isinstance(run_of(snapshot, assumptions), ModelRunV2)
    assert built >= 10


# The support modules keep the two routes apart


def imported_by(module):
    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    assert not [node for node in ast.walk(tree) if isinstance(node, ast.Import)]
    return {(node.level, node.module or "") for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}


@pytest.mark.parametrize("module", [projection_reference, report_reference], ids=lambda module: module.__name__)
def test_a_support_module_of_the_reference_imports_nothing_from_the_method_package(module):
    imported = {name for _, name in imported_by(module)}
    assert imported and not any("models" in name or "annual_fcf" in name for name in imported)


def test_the_rules_of_a_projection_import_neither_the_verification_package_nor_the_report_checks():
    imported = {name for _, name in imported_by(projection_module)}
    assert not any("verification" in name or "validation" in name or "service" in name for name in imported)
    assert not imported & {"report_checks", "annual_fcf_status", "annual_fcf", "interim_ties", "anchor_file"}
