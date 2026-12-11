"""The shared synthetic tables of the annual FCF example, built under the accepted input mapping.

`.kiro/specs/equity-analysis-storybook/input-mapping.md` states how the v2 rows carry
house lines, anchors, projected lines, the validation status and the annual FCF
results. `fixtures/issuer_example_tables.py` builds the example of
`annual-fcf-net-income-example.md` under that mapping. These tests hold the two
together: every snapshot validates against the v2 contracts, the figures are the
example's, each row says truthfully how it was captured, two reports' versions of a
line stay apart, the anchor files state exactly the builder's anchor rows, and the
predecessor rows are the rows predecessor admission builds from a verified parent.

All figures are invented and belong to no issuer. Nothing here calculates FCF: the
annual FCF results are the example's expected figures, carried as rows.

Signs. Rows keep the sign of the issuer's statements (decision 42), so a payment is
a negative flow. The example document prints magnitudes. Where a test compares a
payment with the document, it compares the magnitude and says so.
"""

import doctest
import inspect
import tomllib
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal as D
from pathlib import Path

import pytest
from fixtures import issuer_example_data as data
from fixtures import issuer_example_tables as tables
from pydantic import ValidationError
from qopenbb_data.modeling.contracts.descriptors import ModelDescriptor, OutputDescriptor
from qopenbb_data.modeling.contracts.equity_evidence import EvidenceBundle, ListingProfile
from qopenbb_data.modeling.contracts.inputs import AssumptionSet, EvaluationCutoff
from qopenbb_data.modeling.contracts.results import VerificationEvidence
from qopenbb_data.modeling.contracts.trace import TraceEntry
from qopenbb_data.modeling.contracts.v2 import (
    InputSnapshotV2,
    ModelRunV2,
    ObservationTableV2,
    ObservationV2,
    OutputResultV2,
    ResolvedSource,
)
from qopenbb_data.modeling.models.protocol_v2 import CandidateOutputV2, CandidateResultV2
from qopenbb_data.modeling.models.registry import ModelRegistry
from qopenbb_data.modeling.service.evidence_resolver import SLICE_FIELDS, SliceTable, slice_restriction
from qopenbb_data.modeling.service.ports import Principal
from qopenbb_data.modeling.service.predecessor_rows import PredecessorResolver
from qopenbb_data.modeling.service.run_store import FileRunStore
from qopenbb_data.modeling.validation.lifecycle import evaluate_run
from qopenbb_data.modeling.verification.reference import Reference

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / ".kiro/specs/equity-analysis-storybook/annual-fcf-net-income-example.md"
ANCHOR_FILES = Path(__file__).parent / "fixtures/issuer-anchors/synthetic-issuer-a"
IDENTITY = tables.EXAMPLE_IDENTITY
Y1, Y2, Y3 = data.ACTUAL_YEARS
P1, P2, P3, P4, P5 = data.PROJECTED_YEARS
OWNER = Principal(subject="owner-1")
ACCOUNTS = ("owc_trade_receivables", "owc_inventories", "owc_trade_payables")
DA = ("da_ppe", "da_intangibles", "da_right_of_use")
CAPEX = ("capex_ppe", "capex_intangibles")


def table(snapshot, table_id):
    return next(item for item in snapshot.tables if item.table_id == table_id)


def line(rows, metric_id, observed=None):
    """The one row of a line, optionally at a balance date."""
    (found,) = [row for row in rows if row.metric_id == metric_id and observed in (None, row.observation_date)]
    return found


def every_snapshot(identity=IDENTITY):
    actual = [tables.actual_year_snapshot(identity, year) for year in data.ACTUAL_YEARS]
    typed = [tables.actual_year_snapshot(identity, year, capture="issuer_report") for year in data.ACTUAL_YEARS]
    projected = [tables.projected_year_snapshot(identity, year) for year in data.PROJECTED_YEARS]
    return (
        *actual, *typed, tables.actual_year_snapshot(identity, Y2, anchored=False), *projected,
        tables.valuation_snapshot(identity), tables.yield_snapshot(identity),
    )


@pytest.fixture(scope="module")
def example():
    """The names the example document defines, by running its doctest sources in order."""
    names: dict = {}
    for item in doctest.DocTestParser().get_examples(EXAMPLE.read_text(encoding="utf-8")):
        exec(compile(item.source, str(EXAMPLE), "exec"), names)  # noqa: S102 - the repository's own example
    return names


# Every snapshot validates against the frozen v2 contracts


def test_every_built_snapshot_validates_and_survives_the_wire_unchanged():
    built = every_snapshot()
    assert len(built) == 14
    for snapshot in built:
        assert type(snapshot) is InputSnapshotV2 and snapshot.schema_version == "2"
        assert InputSnapshotV2.model_validate_json(snapshot.model_dump_json()) == snapshot
        assert InputSnapshotV2.model_validate(snapshot.model_dump()) == snapshot
        for item in snapshot.tables:
            assert type(item) is ObservationTableV2
            assert item.keys == ("entity_id", "metric_id", "observation_date", "published_at")
            assert all(type(row) is ObservationV2 for row in item.rows)
            assert [row.record_id for row in item.rows] == sorted(row.record_id for row in item.rows)


def test_each_method_always_receives_its_named_tables_in_the_resolver_order():
    names = {snapshot.schema_id: [item.table_id for item in snapshot.tables] for snapshot in every_snapshot()}
    assert names == {
        "issuer_annual_fcf.inputs": ["anchors", "house_lines", "last_actual_year"],
        "issuer_fcf_valuation.inputs": [f"annual_fcf_year_{n}" for n in range(1, 6)],
        "issuer_equity_fcf_yield.inputs": ["annual_fcf", "market", "share_counts"],
    }
    unanchored = tables.actual_year_snapshot(IDENTITY, Y2, anchored=False)
    assert table(unanchored, "anchors").rows == () and table(unanchored, "house_lines").rows
    assert all(table(tables.projected_year_snapshot(IDENTITY, year), "anchors").rows == () for year in data.PROJECTED_YEARS)
    nullable_tables = {"annual_fcf", "last_actual_year", *(f"annual_fcf_year_{n}" for n in range(1, 6))}
    non_nullable_tables = {"house_lines", "anchors", "market", "share_counts"}
    assert {item.table_id for snapshot in every_snapshot() for item in snapshot.tables if item.nullable} == nullable_tables
    assert {item.table_id for snapshot in every_snapshot() for item in snapshot.tables if not item.nullable} == non_nullable_tables


def test_provenance_names_the_bundle_the_slice_and_the_bundle_cutoff_as_the_service_records_them():
    cases = [(tables.actual_year_snapshot(IDENTITY, year), tables.actual_slice(IDENTITY, year)) for year in data.ACTUAL_YEARS]
    cases += [(tables.projected_year_snapshot(IDENTITY, year), tables.projected_slice(IDENTITY, year)) for year in data.PROJECTED_YEARS]
    cases += [(tables.valuation_snapshot(IDENTITY), tables.valuation_slice(IDENTITY)),
              (tables.yield_snapshot(IDENTITY), tables.yield_slice(IDENTITY))]
    for snapshot, part in cases:
        provenance = snapshot.provenance
        assert (provenance.origin, provenance.bundle_id, provenance.acquisition_id) == ("service_resolved", IDENTITY.bundle_id, None)
        assert provenance.retrieved_at == IDENTITY.frozen_at
        # Predecessor admission compares exactly these entries and the cutoff with the parent slice.
        recorded = {name: value for name, value in provenance.query if name in SLICE_FIELDS}
        assert recorded == dict(slice_restriction(part))
        assert snapshot.cutoff == part.cutoff == IDENTITY.cutoff
    grains = [part.grain for _, part in cases]
    assert grains == ["fiscal_year"] * 3 + ["scenario_year"] * 6 + ["cutoff_date"]
    assert tables.valuation_slice(IDENTITY).period_end == Y3.period_end


# The figures are the example's


def as_example(year):
    """One actual year of the builder's data in the shape the example document states it.

    The document prints capex and lease principal as magnitudes; the builder holds them
    as negative flows, so both are negated here.
    """
    flows = year.flows
    named = {name.removeprefix("noncash_"): value for name, value in flows.items() if name.startswith("noncash_")}
    moved = {"acquired_working_capital": flows["owc_movement_acquired"]} if "owc_movement_acquired" in flows else {}
    stated = {
        "ni": flows["net_income"], "ni_nci": flows["net_income_nci"], "da": tuple(flows[name] for name in DA),
        "noncash": named, "opening": tuple(year.balances[name][0] for name in ACCOUNTS),
        "closing": tuple(year.balances[name][1] for name in ACCOUNTS), "adjustments": moved,
        "capex": tuple(-flows[name] for name in CAPEX), "lease": -flows["lease_principal"],
    }
    return stated


def test_actual_years_equal_the_example_document(example):
    for year, stated in zip(data.ACTUAL_YEARS, example["years"], strict=True):
        shown = {key: value for key, value in stated.items() if key not in ("stated_absent", "asset_sale_proceeds")}
        assert as_example(year) == shown
        assert year.flows.get("asset_sale_proceeds") == stated.get("asset_sale_proceeds")
        # The document's optional lines, under their house names: stated absent exactly where it says so.
        optional = {"stock_compensation": "noncash_stock_compensation", "deferred_tax": "noncash_deferred_tax",
                    "impairment": "noncash_impairment", "lease": "lease_principal", "other": data.OTHER_NAMED_ITEMS}
        assert set(optional) == set(example["OPTIONAL_LINES"])
        for short, house in optional.items():
            assert (house in year.stated_absent) == (short in stated["stated_absent"])
    # Cross-checks typed from the document rather than read from its namespace.
    assert Y1.flows["net_income"] == D(50)
    assert [Y1.flows[name] for name in DA] == [D(24), D(4), D(2)]
    assert Y2.flows["owc_movement_acquired"] == D(12) and Y3.flows["asset_sale_proceeds"] == D(2)
    assert Y3.shares_outstanding == {"ordinary": D(100)}
    assert (data.CLOSING_PRICE, data.PROVIDER_MARKET_CAPITALIZATION) == (D("7.60"), D(765))


def test_anchor_figures_and_named_items_equal_the_example_document(example):
    names = {"ocf": "reported_operating_cash_flow", "finance_cost": "finance_cost_added_back",
             "current_tax": "current_tax_expense", "tax_paid": "income_taxes_paid"}
    for year, stated in zip(data.ACTUAL_YEARS, example["anchors"], strict=True):
        # The document prints income taxes paid as a magnitude; the anchor is a negative flow.
        printed = {house: stated[key] for key, house in names.items()}
        assert year.named_items == printed | {"income_taxes_paid": -stated["tax_paid"]}
        assert year.rounding_unit == stated["rounding_unit"]
        lines = {key: value for key, value in stated.items() if key in example["LINES"]}
        assert as_example(year) == lines
        assert year.shares_outstanding == ({"ordinary": stated["shares_outstanding"]} if "shares_outstanding" in stated else {})
        assert "dividends_received_investing" not in year.named_items


def test_projected_years_equal_the_example_document_and_the_invented_splits_sum_to_its_totals(example):
    opening = sum(Y3.balances[name][1] * sign for name, sign in zip(ACCOUNTS, (1, 1, -1), strict=True))
    assert opening == D(112)
    for year, stated in zip(data.PROJECTED_YEARS, example["projected"], strict=True):
        flows, balances = year.flows, year.balances
        closing = balances["owc_trade_receivables"][1] + balances["owc_inventories"][1] - balances["owc_trade_payables"][1]
        opened = balances["owc_trade_receivables"][0] + balances["owc_inventories"][0] - balances["owc_trade_payables"][0]
        built = (
            flows["net_income"], sum(flows[name] for name in DA), flows["noncash_stock_compensation"],
            flows["noncash_deferred_tax"], closing, -sum(flows[name] for name in CAPEX), -flows["lease_principal"],
            flows["net_borrowing"],
        )
        # Capex and lease principal are compared as magnitudes; net borrowing is signed in both.
        assert built == stated
        assert opened == opening
        assert set(flows) == {"net_income", *DA, "noncash_stock_compensation", "noncash_deferred_tax", *CAPEX,
                              "lease_principal", "net_borrowing"}
        assert set(balances) == set(ACCOUNTS) == set(Y3.balances)
        opening = closing
    assert [year.flows["net_borrowing"] for year in data.PROJECTED_YEARS] == [D(0), D(10), D(0), D(-10), D(0)]


def test_expected_annual_fcf_results_equal_the_example_document(example):
    history = [(out["derived_operating_cash_flow"], out["fcf"], out["fcf_after_stock_compensation_cost"])
               for out in (data.EXPECTED_OUTPUTS[year.label] for year in data.ACTUAL_YEARS)]
    assert history == example["history"]
    forecast = [data.EXPECTED_OUTPUTS[year.label] for year in data.PROJECTED_YEARS]
    assert [out["fcf"] for out in forecast] == example["forecast"] == [D(55), D(58), D(61), D(63), D(68)]
    assert [out["fcf"] + out["net_borrowing"] for out in forecast] == example["fcfe"]
    assert [out["closing_operating_working_capital"] for out in forecast] == [line[4] for line in example["projected"]]
    assert [data.EXPECTED_OUTPUTS[year.label]["validation_status"] for year in data.ACTUAL_YEARS] == [D(1)] * 3
    assert all("validation_status" not in out and "net_income_nci" not in out for out in forecast)


def snapshot_of(year):
    return tables.projected_year_snapshot(IDENTITY, year) if year.projected else tables.actual_year_snapshot(IDENTITY, year)


def figures(snapshot, table_id):
    """What a table's rows state: period amounts by figure name, and balances by name and balance date."""
    flows, balances = {}, {}
    for row in table(snapshot, table_id).rows:
        name = row.metric_id.partition("@")[0]
        if row.context.quantity == "stock":
            assert row.observation_date not in balances.setdefault(name, {})
            balances[name][row.observation_date] = row.value
        else:
            assert name not in flows
            flows[name] = row.value
    return flows, balances


def net_operating_working_capital(balances, on):
    """Operating assets less operating liabilities on a balance date, from balance rows printed positive."""
    return sum(-dated[on] if name in data.OPERATING_LIABILITIES else dated[on]
               for name, dated in balances.items() if name.startswith("owc_"))


def derived_from_rows(year):
    """NI + DA + NC - dOWC - SBCPAID of design section 2, summed from the snapshot's house-line rows in statement sign."""
    flows, balances = figures(snapshot_of(year), "house_lines")
    earned = sum(value for name, value in flows.items()
                 if name == "net_income" or name.startswith(("da_", "noncash_")))
    moved = sum(value for name, value in flows.items() if name.startswith("owc_movement_"))
    closing = net_operating_working_capital(balances, year.period_end)
    change = closing - net_operating_working_capital(balances, year.opening_date) - moved
    return earned - change + flows.get("stock_compensation_cash_paid", D(0)), change, closing


@pytest.mark.parametrize("year", (*data.ACTUAL_YEARS, *data.PROJECTED_YEARS), ids=lambda year: year.label)
def test_fcf_is_the_plain_sum_of_the_rows_in_statement_sign_and_every_output_keeps_that_sign(year):
    flows, _ = figures(snapshot_of(year), "house_lines")
    out = data.EXPECTED_OUTPUTS[year.label]
    derived, change, closing = derived_from_rows(year)
    paid = sum(flows.get(name, D(0)) for name in (*CAPEX, "lease_principal"))
    assert paid < 0
    assert (change, closing) == (out["owc_change"], out["closing_operating_working_capital"])
    assert derived == out["derived_operating_cash_flow"]
    assert derived + paid == out["fcf"]
    assert out["fcf"] - flows["noncash_stock_compensation"] == out["fcf_after_stock_compensation_cost"]
    # A pass-through output repeats its row, sign included; a stated absence is zero.
    for name in (*DA, *CAPEX, "lease_principal", "net_income", *data.MOVEMENTS, *data.CASH_SETTLED_LINES):
        assert out[name] == flows.get(name, D(0))
        assert name in flows or name in year.stated_absent
    assert all(out[name] < 0 for name in (*CAPEX, "lease_principal"))
    assert out[data.OTHER_NAMED_ITEMS] == flows.get("noncash_loss_on_disposal_of_equipment", D(0))


@pytest.mark.parametrize(("year", "without_named_items"), tuple(zip(data.ACTUAL_YEARS, (D(3), D(3), D(2)), strict=True)),
                         ids=lambda value: getattr(value, "label", str(value)))
def test_the_operating_cash_flow_comparison_ties_from_the_snapshot_rows_in_statement_sign(year, without_named_items):
    anchors, _ = figures(snapshot_of(year), "anchors")
    derived, _, _ = derived_from_rows(year)
    # Charges are positive expenses, the tax payment is a negative flow, and dividends received in
    # investing are an inflow that is in net income but not in reported operating cash flow.
    assert anchors["finance_cost_added_back"] > 0 and anchors["current_tax_expense"] > 0
    assert anchors["income_taxes_paid"] < 0 and "dividends_received_investing" not in anchors
    gap = anchors["reported_operating_cash_flow"] - derived
    residual = (gap - anchors["finance_cost_added_back"] - anchors["current_tax_expense"]
                - anchors["income_taxes_paid"] + anchors.get("dividends_received_investing", D(0)))
    assert (residual, gap) == (D(0), without_named_items)
    # The named items exist only as anchors and never as house lines, so they cannot change FCF.
    lines, _ = figures(snapshot_of(year), "house_lines")
    assert not set(year.named_items) & set(lines)


def test_the_year_six_cash_flow_follows_from_the_valuation_rows_in_statement_sign(example):
    rows = table(tables.valuation_snapshot(IDENTITY), "annual_fcf_year_5").rows
    out = {row.metric_id.removeprefix("issuer_annual_fcf."): row.value for row in rows}
    stated = {item.assumption_id: item.value for item in tables.valuation_assumptions().assumptions}
    growth = stated["terminal_growth"]
    # Decision 43 in statement sign: the payments are negative flows, so every term is added.
    recurring = sum(out[name] for name in (
        "net_income", *DA, "noncash_stock_compensation", "noncash_stock_compensation_cash_settled",
        "noncash_deferred_tax", "noncash_impairment", data.OTHER_NAMED_ITEMS,
        "stock_compensation_cash_paid", *CAPEX, "lease_principal",
    ))
    borrowed = sum(data.EXPECTED_OUTPUTS[year.label]["net_borrowing"] for year in data.PROJECTED_YEARS)
    closing_debt = stated["debt_at_valuation_date"] + borrowed
    year_six = recurring * (1 + growth) - growth * out["closing_operating_working_capital"] + growth * closing_debt
    assert year_six == example["year_six"] and year_six.quantize(D("0.01")) == D("74.68")
    assert stated["leverage_policy"] == "debt_grows_with_terminal_growth" and closing_debt == D(100)


def test_valuation_and_yield_inputs_equal_the_example_document(example):
    assumptions = {item.assumption_id: item for item in tables.valuation_assumptions().assumptions}
    assert assumptions["cost_of_equity"].value == example["cost_of_equity"] == D("0.09")
    assert assumptions["terminal_growth"].value == example["growth"] == D("0.02")
    assert assumptions["debt_at_valuation_date"].value == example["debt"] == D(100)
    assert assumptions["noncontrolling_interest_value"].value == D(20)
    assert (assumptions["excess_cash"].value, assumptions["excess_cash"].rationale) == (
        D(30), "analyst estimate of cash above operating needs")
    assert assumptions["preferred_equity_none"].value is True and "preferred_equity" not in assumptions
    assert assumptions["leverage_policy"].value == "debt_grows_with_terminal_growth"
    assert (assumptions["valuation_currency"].value, assumptions["valuation_scale"].value) == ("XTS", 6)
    assert all(item.origin == "user_supplied" and item.author == data.AUTHOR for item in assumptions.values())
    market = table(tables.yield_snapshot(IDENTITY), "market").rows
    shares = table(tables.yield_snapshot(IDENTITY), "share_counts").rows
    price = line(market, "closing_price.ordinary")
    (count,) = shares
    assert (price.value, count.value) == (example["price"], example["shares"])
    # Price per share in units, shares in millions: 7.60 x 100 at scale 6 is the example's 760 million.
    assert price.value * count.value == example["market_value"] == D(760)
    assert (price.context.scale, count.context.scale) == (0, 6)
    assert line(market, "provider_market_capitalization").value == example["provider_capitalization"]


# House lines, opening and closing balances, kinds and printed signs


def test_actual_house_lines_carry_name_kind_sign_period_and_report():
    rows = table(tables.actual_year_snapshot(IDENTITY, Y1), "house_lines").rows
    assert len(rows) == len(Y1.flows) + 2 * len(Y1.balances)
    assert all(row.entity_id == IDENTITY.entity_id and row.metric_id.endswith("@annual.2023-12-31") for row in rows)
    assert all(row.source_record_id == "annual.2023-12-31" and row.published_at is None for row in rows)
    assert all((row.context.unit, row.context.currency, row.context.scale) == ("currency", "XTS", 6) for row in rows)
    assert all(row.context.fiscal_period == "FY2023" and row.context.frequency == "annual" for row in rows)
    income = line(rows, "net_income@annual.2023-12-31")
    assert (income.value, income.context.basis, income.context.quantity) == (D(50), "profit", "flow")
    assert (income.context.period_start, income.context.period_end) == (date(2023, 1, 1), date(2023, 12, 31))
    assert income.observation_date == date(2023, 12, 31)
    depreciation = line(rows, "da_ppe@annual.2023-12-31")
    assert (depreciation.value, depreciation.context.basis, depreciation.context.quantity) == (D(24), "expense", "flow")
    capex = line(rows, "capex_ppe@annual.2023-12-31")
    # Cash flow statement sign: the example's capex of 30 is a payment, so the row is -30.
    assert (capex.value, capex.context.basis) == (D(-30), "flow")
    assert line(rows, "lease_principal@annual.2023-12-31").value == D(-2)
    assert {row.context.basis for row in rows} == {"balance", "flow", "expense", "profit"}


def test_opening_and_closing_balances_are_two_rows_of_one_line_told_apart_by_the_balance_date():
    rows = table(tables.actual_year_snapshot(IDENTITY, Y1), "house_lines").rows
    name = "owc_trade_receivables@annual.2023-12-31"
    opening, closing = line(rows, name, date(2022, 12, 31)), line(rows, name, date(2023, 12, 31))
    assert (opening.value, closing.value) == (D(100), D(110))
    for row in (opening, closing):
        assert (row.context.basis, row.context.quantity, row.context.period_start) == ("balance", "stock", None)
        assert row.context.period_end == row.observation_date
        # Both columns are figures of the year the report covers; the opening balance is dated the day before it starts.
        assert row.context.fiscal_period == "FY2023" and row.source_record_id == "annual.2023-12-31"
    assert opening.observation_date == Y1.period_start - timedelta(days=1)


def test_a_named_movement_and_a_named_non_cash_item_are_their_own_lines():
    second = table(tables.actual_year_snapshot(IDENTITY, Y2), "house_lines").rows
    moved = line(second, "owc_movement_acquired@annual.2024-12-31")
    assert (moved.value, moved.context.basis, moved.context.quantity) == (D(12), "movement", "flow")
    assert line(second, "noncash_impairment@annual.2024-12-31").value == D(3)
    third = table(tables.actual_year_snapshot(IDENTITY, Y3), "house_lines").rows
    assert line(third, "noncash_loss_on_disposal_of_equipment@annual.2025-12-31").value == D(1)
    assert line(third, "asset_sale_proceeds@annual.2025-12-31").value == D(2)
    assert line(third, "capex_ppe@annual.2025-12-31").value == D(-35)


# Capture labels


def test_actual_house_lines_default_to_provider_rows_and_anchors_are_issuer_report_rows():
    for year in data.ACTUAL_YEARS:
        snapshot = tables.actual_year_snapshot(IDENTITY, year)
        assert {(row.capture, row.category) for row in table(snapshot, "house_lines").rows} == {("provider_api", "provider")}
        assert {(row.capture, row.category) for row in table(snapshot, "anchors").rows} == {("issuer_report", "raw")}
        typed = tables.actual_year_snapshot(IDENTITY, year, capture="issuer_report")
        assert {(row.capture, row.category) for row in table(typed, "house_lines").rows} == {("issuer_report", "raw")}
        # The same figures, dates and report. A typed line also cites its page, as an anchor does (requirement 1.3).
        strip = {"capture", "category", "transformations"}
        assert all(row.transformations == () for row in table(snapshot, "house_lines").rows)
        cited = {row.metric_id: row.transformations for row in table(typed, "house_lines").rows}
        anchored = {row.metric_id: row.transformations for row in table(snapshot, "anchors").rows}
        assert all(found and found == anchored[name] for name, found in cited.items())
        assert [row.model_dump(exclude=strip) for row in table(typed, "house_lines").rows] == [
            row.model_dump(exclude=strip) for row in table(snapshot, "house_lines").rows]


@pytest.mark.parametrize("capture", ["analyst_projection", "reviewed_filing", "house_verified", None])
def test_the_builder_emits_an_actual_house_line_only_as_a_provider_row_or_an_issuer_report_row(capture):
    with pytest.raises(ValueError, match="provider_api or issuer_report"):
        tables.house_line_rows(IDENTITY, Y1, capture=capture)


@pytest.mark.parametrize(("category", "message"), [
    ("estimate", "reported figure, not an estimate"),
    ("provider", "cannot be labelled as provider data"),
])
def test_a_house_line_labelled_issuer_report_is_refused_as_an_estimate_or_as_provider_data(category, message):
    (row, *_) = tables.house_line_rows(IDENTITY, Y1, capture="issuer_report")
    with pytest.raises(ValidationError, match=message):
        ObservationV2.model_validate(row.model_dump() | {"category": category})


def test_every_projected_line_is_an_analyst_projection_and_an_estimate_and_the_builder_offers_no_other_label():
    for year in data.PROJECTED_YEARS:
        rows = table(tables.projected_year_snapshot(IDENTITY, year), "house_lines").rows
        assert rows and {(row.capture, row.category) for row in rows} == {("analyst_projection", "estimate")}
    for builder in (tables.projected_line_rows, tables.projected_year_snapshot):
        assert not {"capture", "category"} & set(inspect.signature(builder).parameters)
    (row, *_) = tables.projected_line_rows(IDENTITY, P1)
    for label in ("issuer_report", "provider_api", "reviewed_filing"):
        relabelled = row.model_dump() | {"capture": label}
        if label == "issuer_report":
            with pytest.raises(ValidationError, match="reported figure, not an estimate"):
                ObservationV2.model_validate(relabelled)
        else:
            # The contract admits a provider estimate; only the builder's fixed label keeps a projection truthful.
            assert ObservationV2.model_validate(relabelled).capture == label
    with pytest.raises(ValidationError, match="a projected line is an estimate"):
        ObservationV2.model_validate(row.model_dump() | {"category": "raw"})


# Report identity and two versions of one line


def test_two_reports_versions_of_one_line_for_one_year_do_not_collide():
    later = tables.annual_report(Y3)
    restated = tables.house_line_rows(IDENTITY, Y2, report=later, restated={"net_income": D(57)}, opening=False)
    snapshot = tables.actual_year_snapshot(IDENTITY, Y2, other_versions=restated)
    rows = table(snapshot, "house_lines").rows
    first, second = line(rows, "net_income@annual.2024-12-31"), line(rows, "net_income@annual.2025-12-31")
    assert (first.value, second.value) == (D(56), D(57))
    assert (first.source_record_id, second.source_record_id) == ("annual.2024-12-31", "annual.2025-12-31")
    # Same issuer, year, date and no publication date: only the report in the line name keeps the key distinct.
    same = ("entity_id", "observation_date", "published_at")
    assert all(getattr(first, name) == getattr(second, name) for name in same)
    assert first.context == second.context and first.context.fiscal_period == "FY2024"
    # The later report shows the year in its comparative column, without that year's opening balance.
    assert not [row for row in restated if row.observation_date < Y2.period_start]
    merged = [row.model_dump() | {"metric_id": row.metric_id.partition("@")[0], "record_id": f"r{index}"}
              for index, row in enumerate(rows)]
    with pytest.raises(ValidationError, match="duplicate observation key"):
        ObservationTableV2.model_validate(table(snapshot, "house_lines").model_dump() | {"rows": merged})


@pytest.mark.parametrize("kind", ["half_year", "quarterly"])
def test_the_house_lines_of_an_interim_report_carry_that_report_s_type_as_frequency(kind):
    interim = tables.Report(kind=kind, period_end=Y2.period_end, title=f"Synthetic {kind} report")
    rows = tables.house_line_rows(IDENTITY, Y2, report=interim)
    assert rows and {row.context.frequency for row in rows} == {kind}
    assert all(row.metric_id.endswith(f"@{kind}.2024-12-31") for row in rows)
    # An annual report's rows and a projection's rows are unchanged.
    assert {row.context.frequency for row in tables.house_line_rows(IDENTITY, Y2)} == {"annual"}
    assert {row.context.frequency for row in tables.projected_line_rows(IDENTITY, P1)} == {"annual"}


def test_a_supplied_publication_date_is_carried_at_midnight_utc_and_a_later_report_is_refused():
    published = tables.Report(kind="annual", period_end=Y3.period_end, title="Annual report 2025", published=date(2026, 3, 12))
    rows = tables.house_line_rows(IDENTITY, Y3, report=published) + tables.anchor_rows(IDENTITY, Y3, report=published)
    assert {row.published_at for row in rows} == {datetime(2026, 3, 12, tzinfo=UTC)}
    assert tables.actual_year_snapshot(IDENTITY, Y3, report=published).cutoff == IDENTITY.cutoff
    late = tables.Report(kind="annual", period_end=Y3.period_end, title="Annual report 2025", published=date(2026, 4, 1))
    with pytest.raises(ValidationError, match="dated after the decision instant"):
        tables.actual_year_snapshot(IDENTITY, Y3, report=late)


# Signs, kinds and stated absences


ONE_DIRECTION = {
    "non_negative": (*DA, "noncash_stock_compensation", "asset_sale_proceeds", "owc_write_down",
                     "dividends_received_investing", *data.OPERATING_ACCOUNTS, "shares_outstanding.ordinary"),
    "non_positive": (*CAPEX, "lease_principal", "stock_compensation_cash_paid"),
    "either": ("net_income", "net_income_nci", "discontinued_operations", "noncash_deferred_tax", "noncash_impairment",
               "noncash_stock_compensation_cash_settled", "noncash_loss_on_disposal_of_equipment", *data.MOVEMENTS,
               "net_borrowing", "income_taxes_paid", "reported_operating_cash_flow", "acquisitions",
               "business_disposals", "finance_cost_added_back", "current_tax_expense"),
}


def test_each_line_has_the_kind_and_the_legitimate_signs_of_decision_42():
    for signs, names in ONE_DIRECTION.items():
        assert {name: data.allowed_signs(name) for name in names} == dict.fromkeys(names, signs)
    assert {name: data.kind_of(name) for group in ONE_DIRECTION.values() for name in group} == {
        name: kind_by_name(name) for group in ONE_DIRECTION.values() for name in group}
    assert [data.kind_of(name) for name in ("acquisitions", "current_tax_expense", "owc_write_down")] == [
        "flow", "expense", "expense"]
    # The write-down is shown only: it stays inside its account's balance change and is never added back.
    assert "owc_write_down" in data.SHOWN_ONLY and "owc_write_down" not in data.ROW_OR_STATED_ABSENT


def test_every_built_row_has_the_kind_of_its_line_and_a_sign_that_kind_and_line_allow():
    checked = 0
    for snapshot in every_snapshot():
        for item in snapshot.tables:
            if item.table_id not in ("house_lines", "anchors", "share_counts"):
                continue
            for row in item.rows:
                name = row.metric_id.partition("@")[0]
                if name == "rounding_unit":
                    assert row.value > 0 and row.context.basis is None
                    continue
                assert row.context.basis == kind_by_name(name)
                assert (row.context.basis == "balance") == (row.context.quantity == "stock")
                allowed = data.allowed_signs(name)
                assert allowed == "either" or (row.value >= 0 if allowed == "non_negative" else row.value <= 0)
                checked += 1
    assert checked > 300
    # The builder never flips a sign: a restated wrong sign reaches the row as supplied.
    (wrong,) = [row for row in tables.house_line_rows(IDENTITY, Y1, restated={"capex_ppe": D(30)})
                if row.metric_id.startswith("capex_ppe@")]
    assert wrong.value == D(30)


@pytest.mark.parametrize("year", (*data.ACTUAL_YEARS, *data.PROJECTED_YEARS), ids=lambda year: year.label)
def test_every_line_that_can_enter_fcf_or_the_yield_has_a_row_or_a_stated_absence(year):
    needed = {
        "net_income_nci", *DA, "noncash_stock_compensation", "noncash_deferred_tax", "noncash_impairment",
        "noncash_other_named_items", "noncash_stock_compensation_cash_settled", "stock_compensation_cash_paid",
        "owc_trade_receivables", "owc_inventories", "owc_prepaid", "owc_trade_payables", "owc_accruals",
        "owc_contract_liabilities", "owc_movement_acquired", "owc_movement_disposed", "owc_movement_translation",
        "owc_movement_reclassified", *CAPEX, "lease_principal",
    }
    assert needed == set(data.ROW_OR_STATED_ABSENT)
    # Projected years need no profit attributable to noncontrolling interests (decision 44).
    needed -= {"net_income_nci"} if year.projected else set()
    flows, balances = figures(snapshot_of(year), "house_lines")
    stated = {item.assumption_id.removeprefix("stated_absent.")
              for item in (tables.projected_year_assumptions if year.projected else tables.actual_year_assumptions)(year).assumptions
              if item.assumption_id.startswith("stated_absent.")}
    other_items = {name for name in flows if name.startswith("noncash_") and name not in (
        "noncash_stock_compensation", "noncash_stock_compensation_cash_settled", "noncash_deferred_tax", "noncash_impairment")}
    # The aggregate name is an output and a statement, never an input row (the provider lump is refused).
    assert "noncash_other_named_items" not in flows

    def has_rows(name):
        if name == "noncash_other_named_items":
            return bool(other_items)
        if name in data.OPERATING_ACCOUNTS:
            # An operating account is one line with two rows: the opening and the closing balance.
            return set(balances.get(name, ())) == {year.opening_date, year.period_end}
        return name in flows

    assert has_rows("net_income") and "net_income" not in stated
    for name in needed:
        assert has_rows(name) != (name in stated), name
    assert stated <= needed and stated == set(year.stated_absent)
    assert {"owc_prepaid", "owc_accruals", "owc_contract_liabilities"} <= stated
    # Shown-only items may be simply absent: no row and no statement.
    assert not set(data.SHOWN_ONLY) & stated
    # Each required group has at least one member with a value.
    assert any(name in flows for name in DA) and any(name in flows for name in CAPEX)
    assert any(has_rows(name) for name in data.OPERATING_ACCOUNTS)
    assert set(flows) | set(balances) == set(year.flows) | set(year.balances)


def test_the_stated_absences_of_the_three_actual_years_differ_only_where_the_example_does():
    stated = [set(year.stated_absent) for year in data.ACTUAL_YEARS]
    always = {"owc_prepaid", "owc_accruals", "owc_contract_liabilities", "owc_movement_disposed",
              "owc_movement_translation", "owc_movement_reclassified", *data.CASH_SETTLED_LINES}
    assert [absent - always for absent in stated] == [
        {"noncash_impairment", "noncash_other_named_items", "owc_movement_acquired"},
        {"noncash_other_named_items"},
        {"noncash_impairment", "owc_movement_acquired"},
    ]
    assert all(always <= absent for absent in stated)
    assert tables.actual_year_assumptions(Y2).version == "annual.2024-12-31"
    assert tables.actual_year_assumptions(Y2).effective_date == Y2.period_end


# A line stated absent as an assumption, projections and their owner


def test_an_optional_line_stated_absent_is_a_boolean_assumption_and_a_simply_absent_line_is_nothing():
    for year in (*data.ACTUAL_YEARS, *data.PROJECTED_YEARS):
        builder = tables.projected_year_assumptions if year.projected else tables.actual_year_assumptions
        stated = {item.assumption_id: item for item in builder(year).assumptions if item.assumption_id.startswith("stated_absent.")}
        assert set(stated) == {f"stated_absent.{name}" for name in year.stated_absent}
        for item in stated.values():
            assert (item.value_type, item.value, item.origin, item.author) == ("boolean", True, "user_supplied", data.AUTHOR)
        assert not set(year.flows) & set(year.stated_absent)
    snapshot = tables.actual_year_snapshot(IDENTITY, Y1)
    assert not [row for row in table(snapshot, "house_lines").rows if row.metric_id.startswith("noncash_impairment")]
    assert all(row.value is not None for item in snapshot.tables for row in item.rows)


def test_projected_lines_carry_their_assumption_identity_owner_and_the_interest_statement():
    for year in data.PROJECTED_YEARS:
        rows = table(tables.projected_year_snapshot(IDENTITY, year), "house_lines").rows
        assert all(row.metric_id.endswith("@base.v1") and row.source_record_id == "base.v1" for row in rows)
        assert all(row.context.fiscal_period == year.label and row.published_at is None for row in rows)
        assumptions = tables.projected_year_assumptions(year)
        assert assumptions.version == data.ASSUMPTION_IDENTITY == "base.v1"
        named = {item.assumption_id: item for item in assumptions.assumptions}
        assert (named["projection_owner"].value_type, named["projection_owner"].author) == ("text", data.AUTHOR)
        excludes = named["projected_net_income_excludes_interest_on_excess_cash"]
        assert (excludes.value_type, excludes.value, excludes.author) == ("boolean", True, data.AUTHOR)
        borrowing = line(rows, "net_borrowing@base.v1")
        assert (borrowing.value, borrowing.context.basis) == (year.flows["net_borrowing"], "flow")
        assert tables.projected_slice(IDENTITY, year).scenario_id == data.SCENARIO_ID
    first = table(tables.projected_year_snapshot(IDENTITY, P1), "house_lines").rows
    name = "owc_inventories@base.v1"
    assert (line(first, name, Y3.period_end).value, line(first, name, P1.period_end).value) == (D(72), D(75))


def test_projected_year_one_reads_the_last_actual_year_as_predecessor_rows_and_later_years_do_not():
    rows = table(tables.projected_year_snapshot(IDENTITY, P1), "last_actual_year").rows
    values = {row.metric_id: row.value for row in rows}
    assert values == {"issuer_annual_fcf.closing_operating_working_capital": D(112),
                      "issuer_annual_fcf.validation_status": tables.VALIDATED}
    assert all(row.category == "house_verified" and row.observation_date == Y3.period_end for row in rows)
    assert all(row.context.fiscal_period == "FY2025" for row in rows)
    assert all(table(tables.projected_year_snapshot(IDENTITY, year), "last_actual_year").rows == ()
               for year in data.PROJECTED_YEARS[1:])


def test_projected_year_one_is_the_year_whose_opening_balance_date_is_the_projected_set_s_effective_date():
    for number, year in enumerate(data.PROJECTED_YEARS, 1):
        snapshot = tables.projected_year_snapshot(IDENTITY, year)
        _, balances = figures(snapshot, "house_lines")
        (opening_date,) = {min(dated) for dated in balances.values()}
        effective = tables.projected_year_assumptions(year).effective_date
        assert effective == Y3.period_end
        assert (opening_date == effective) == (number == 1)
        assert bool(table(snapshot, "last_actual_year").rows) == (number == 1)
    # Year one's opening total equals the closing figure the predecessor row states.
    _, balances = figures(tables.projected_year_snapshot(IDENTITY, P1), "house_lines")
    closing = line(table(tables.projected_year_snapshot(IDENTITY, P1), "last_actual_year").rows,
                   "issuer_annual_fcf.closing_operating_working_capital")
    assert net_operating_working_capital(balances, Y3.period_end) == closing.value == D(112)


# Anchors and the anchor files


def test_anchor_rows_hold_every_line_the_named_items_the_rounding_unit_and_the_share_counts():
    rows = tables.anchor_rows(IDENTITY, Y3)
    names = {row.metric_id.partition("@")[0] for row in rows}
    assert names == set(Y3.flows) | set(Y3.balances) | set(Y3.named_items) | {"rounding_unit", "shares_outstanding.ordinary"}
    assert all(row.metric_id.endswith("@annual.2025-12-31") and row.source_record_id == "annual.2025-12-31" for row in rows)
    unit = line(rows, "rounding_unit@annual.2025-12-31")
    assert (unit.value, unit.context.currency, unit.context.scale, unit.transformations) == (D(1), "XTS", 6, ())
    shares = line(rows, "shares_outstanding.ordinary@annual.2025-12-31")
    assert (shares.value, shares.context.unit, shares.context.currency, shares.context.scale) == (D(100), "shares", None, 6)
    assert (shares.context.quantity, shares.observation_date) == ("stock", Y3.period_end)
    assert tables.share_count_rows(IDENTITY, Y3) == (shares,)
    assert tables.share_count_rows(IDENTITY, Y1) == ()
    reported = line(rows, "reported_operating_cash_flow@annual.2025-12-31")
    (citation,) = reported.transformations
    assert (citation.transformation_id, citation.version) == ("issuer_report_citation", "1")
    assert citation.description == f"report=Annual report 2025; page={data.page_of('reported_operating_cash_flow')}"
    opening = line(rows, "owc_trade_payables@annual.2025-12-31", date(2024, 12, 31))
    assert (opening.value, opening.context.quantity, opening.context.basis) == (D(80), "stock", "balance")
    # An anchor carries the kind of its figure, the named items included.
    kinds = {row.metric_id.partition("@")[0]: row.context.basis for row in rows}
    assert kinds["reported_operating_cash_flow"] == kinds["income_taxes_paid"] == kinds["capex_ppe"] == "flow"
    assert kinds["finance_cost_added_back"] == kinds["current_tax_expense"] == kinds["da_ppe"] == "expense"
    assert (kinds["net_income"], kinds["shares_outstanding.ordinary"], kinds["rounding_unit"]) == ("profit", "balance", None)
    assert line(rows, "income_taxes_paid@annual.2025-12-31").value == D(-24)


UNITS = {"XTS million": ("currency", "XTS", 6), "million shares": ("shares", None, 6)}


def kind_by_name(name):
    """The mapping's kind of a figure, typed here from decision 42 and not read from the builder."""
    if name in ("net_income", "net_income_nci", "discontinued_operations"):
        return "profit"
    if name.startswith(("da_", "noncash_")) or name in ("current_tax_expense", "finance_cost_added_back", "owc_write_down"):
        return "expense"
    if name.startswith("owc_movement_"):
        return "movement"
    return "balance" if name.startswith(("owc_", "shares_outstanding.")) else "flow"


def rows_stated_by(path, identity, year):
    """The anchor rows one file states, by the mapping's rule; not the parser of the report checks.

    The file names no issuer, fiscal period or period dates: they belong to the year
    being checked. Every other field of a row comes from the file.
    """
    stated = tomllib.loads(path.read_text(encoding="utf-8"))
    assert set(stated) == {"rounding_unit", "figure"}
    report_id = f"annual.{year.period_end.isoformat()}"
    unit, currency, scale = UNITS[stated["rounding_unit"]]
    shared = {"entity_id": identity.entity_id, "category": "raw", "capture": "issuer_report",
              "source_record_id": report_id, "published_at": None}
    period = {"period_end": year.period_end, "fiscal_period": year.label, "frequency": "annual"}
    built = [ObservationV2(
        record_id=f"anchor.rounding_unit@{report_id}.{year.period_end.isoformat()}", metric_id=f"rounding_unit@{report_id}",
        observation_date=year.period_end, value=D(1),
        context={"unit": unit, "currency": currency, "scale": scale} | period, **shared,
    )]
    for figure in stated["figure"]:
        assert set(figure) <= {"name", "value", "unit", "report", "page", "published", "as_of"}
        assert "published" not in figure
        unit, currency, scale = UNITS[figure["unit"]]
        observed = date.fromisoformat(figure["as_of"]) if "as_of" in figure else year.period_end
        measured = (
            {"quantity": "stock", "period_end": observed} if "as_of" in figure
            else {"quantity": "flow", "period_start": year.period_start}
        )
        measured["basis"] = kind_by_name(figure["name"])
        assert (measured["basis"] == "balance") == ("as_of" in figure)
        built.append(ObservationV2(
            record_id=f"anchor.{figure['name']}@{report_id}.{observed.isoformat()}",
            metric_id=f"{figure['name']}@{report_id}", observation_date=observed, value=D(figure["value"]),
            context={"unit": unit, "currency": currency, "scale": scale} | period | measured,
            transformations=({"transformation_id": "issuer_report_citation", "version": "1",
                              "description": f"report={figure['report']}; page={figure['page']}"},),
            **shared,
        ))
    return built


@pytest.mark.parametrize("year", data.ACTUAL_YEARS, ids=lambda year: year.label)
def test_each_anchor_file_states_exactly_the_builder_anchor_rows(year):
    path = ANCHOR_FILES / f"fy{year.period_end.year}.toml"
    stated = sorted(rows_stated_by(path, IDENTITY, year), key=lambda row: row.record_id)
    assert tuple(stated) == tables.anchor_rows(IDENTITY, year)
    assert tuple(stated) == table(tables.actual_year_snapshot(IDENTITY, year), "anchors").rows


def test_anchor_files_date_balances_and_share_counts_and_hold_no_receipt_hash_or_review():
    figures = {year.label: tomllib.loads((ANCHOR_FILES / f"fy{year.period_end.year}.toml").read_text())["figure"]
               for year in data.ACTUAL_YEARS}
    for year in data.ACTUAL_YEARS:
        dated = {item["name"] for item in figures[year.label] if "as_of" in item}
        assert dated == set(ACCOUNTS) | {f"shares_outstanding.{name}" for name in year.shares_outstanding}
        for account in ACCOUNTS:
            pair = sorted(item["as_of"] for item in figures[year.label] if item["name"] == account)
            assert pair == [(year.period_start - timedelta(days=1)).isoformat(), year.period_end.isoformat()]
        assert all(isinstance(item["value"], str) and isinstance(item["page"], int) for item in figures[year.label])
        assert all(item["report"] == f"Annual report {year.period_end.year}" for item in figures[year.label])
    (count,) = [item for item in figures["FY2025"] if item["name"] == "shares_outstanding.ordinary"]
    assert (count["value"], count["unit"], count["as_of"]) == ("100", "million shares", "2025-12-31")
    text = "".join(path.read_text() for path in sorted(ANCHOR_FILES.glob("*.toml"))).lower()
    assert sorted(path.name for path in ANCHOR_FILES.glob("*")) == ["fy2023.toml", "fy2024.toml", "fy2025.toml"]
    assert not any(word in text for word in ("receipt", "digest", "sha256", "review", "provider"))
    assert "synthetic" in text


# Status and tie codes


def test_the_status_and_tie_codes_are_the_owner_s_decimal_codes():
    assert (tables.VALIDATED, tables.CALCULATED_NOT_VALIDATED) == (D(1), D(0))
    assert (tables.TIE_PASS, tables.TIE_WITHIN_ROUNDING, tables.TIE_FAIL) == (D(0), D(1), D(2))
    status = tables.output_context(Y3, "validation_status")
    assert (status.unit, status.currency, status.scale, status.quantity) == ("code", None, 0, "flow")
    assert (status.period_start, status.period_end, status.fiscal_period) == (Y3.period_start, Y3.period_end, "FY2025")


# Annual FCF results as predecessor rows


def test_predecessor_rows_have_the_shape_admission_builds_and_state_the_fiscal_year_in_the_context():
    rows = tables.annual_fcf_rows(IDENTITY, P2, table_id="annual_fcf_year_2", output_ids=("fcf", "net_borrowing"))
    fcf, borrowing = rows
    assert (fcf.metric_id, borrowing.metric_id) == ("issuer_annual_fcf.fcf", "issuer_annual_fcf.net_borrowing")
    assert (fcf.value, borrowing.value) == (D(58), D(10))
    for row in rows:
        assert (row.category, row.capture, row.withheld_reason, row.published_at) == ("house_verified", None, None, None)
        assert row.entity_id == IDENTITY.listing_id
        # A forecast parent is dated at the child's cutoff; its year is read from the context.
        assert row.observation_date == IDENTITY.cutoff.observation_date
        assert (row.context.fiscal_period, row.context.period_start, row.context.period_end) == (
            "FY2027", date(2027, 1, 1), date(2027, 12, 31))
        assert row.record_id.startswith("predecessor.") and len(row.record_id) == 76
        assert len(row.source_record_id) == 64
        (stated,) = row.transformations
        assert (stated.transformation_id, stated.version) == ("house_verified_predecessor", "1")
        assert stated.description.startswith(f"issuer_annual_fcf@1 output {row.metric_id.partition('.')[2]}; listing {IDENTITY.listing_id}; "
                                             "grain scenario_year; fiscal period FY2027; period end 2027-12-31; scenario base")
    assert fcf.context.basis == "after_interest" and borrowing.context.basis is None
    actual = tables.annual_fcf_rows(IDENTITY, Y3, table_id="annual_fcf", output_ids=("fcf",))
    assert actual[0].observation_date == Y3.period_end
    # A parent on dated reports gives dated rows; the publication time is part of the table key.
    stamp = datetime(2026, 3, 12, tzinfo=UTC)
    (dated,) = tables.annual_fcf_rows(IDENTITY, Y3, table_id="annual_fcf", output_ids=("fcf",), published_at=stamp)
    assert dated.published_at == stamp and dated.model_dump(exclude={"published_at"}) == actual[0].model_dump(exclude={"published_at"})


def test_a_withheld_parent_is_a_null_row_with_its_reason_which_only_the_nullable_table_takes():
    cases = (
        (tables.yield_snapshot(IDENTITY), Y3, "annual_fcf", "fcf", "FCF withheld: capex_ppe is missing"),
        (tables.valuation_snapshot(IDENTITY), P1, "annual_fcf_year_1", "net_borrowing",
         "Line 'net_borrowing' is not supplied"),
        (tables.projected_year_snapshot(IDENTITY, P1), Y3, "last_actual_year", "validation_status",
         "The year could not be read"),
    )
    for snapshot, year, table_id, output_id, reason in cases:
        (row,) = tables.annual_fcf_rows(IDENTITY, year, table_id=table_id, output_ids=(output_id,),
                                        withheld_reason=reason)
        assert (row.value, row.withheld_reason) == (None, reason)
        nullable = table(snapshot, table_id)
        assert nullable.nullable is True
        assert ObservationTableV2.model_validate(nullable.model_dump() | {"rows": (row.model_dump(),)}).rows == (row,)
        with pytest.raises(ValidationError, match="null value in non-nullable"):
            ObservationTableV2.model_validate(nullable.model_dump() | {"rows": (row.model_dump(),), "nullable": False})


def test_the_valuation_reads_one_table_per_forecast_year_because_two_years_share_the_table_key():
    snapshot = tables.valuation_snapshot(IDENTITY)
    read = set(tables.VALUATION_OUTPUTS)
    assert {"net_income", *DA, "noncash_stock_compensation", "noncash_deferred_tax", "noncash_impairment",
            "closing_operating_working_capital", *CAPEX, "lease_principal", "fcf", "net_borrowing"} <= read
    for number, year in enumerate(data.PROJECTED_YEARS, 1):
        rows = table(snapshot, f"annual_fcf_year_{number}").rows
        values = {row.metric_id.removeprefix("issuer_annual_fcf."): row.value for row in rows}
        assert values == {name: data.EXPECTED_OUTPUTS[year.label][name] for name in tables.VALUATION_OUTPUTS}
        assert {row.context.fiscal_period for row in rows} == {year.label}
        assert {row.observation_date for row in rows} == {IDENTITY.cutoff.observation_date}
        assert values["noncash_impairment"] == D(0)
    first, second = table(snapshot, "annual_fcf_year_1"), table(snapshot, "annual_fcf_year_2")
    with pytest.raises(ValidationError, match="duplicate observation key"):
        ObservationTableV2.model_validate(first.model_dump() | {"rows": [row.model_dump() for row in (*first.rows, *second.rows)]})


def test_the_yield_reads_the_latest_actual_year_the_price_and_the_anchored_share_count():
    snapshot = tables.yield_snapshot(IDENTITY)
    results = {row.metric_id: row.value for row in table(snapshot, "annual_fcf").rows}
    assert results == {"issuer_annual_fcf.fcf": D(54), "issuer_annual_fcf.net_income": D(60),
                       "issuer_annual_fcf.net_income_nci": D(3), "issuer_annual_fcf.validation_status": D(1)}
    market = table(snapshot, "market").rows
    assert {(row.capture, row.category, row.entity_id) for row in market} == {("provider_api", "provider", IDENTITY.entity_id)}
    assert {row.observation_date for row in market} == {IDENTITY.cutoff.observation_date}
    price = line(market, "closing_price.ordinary")
    assert (price.context.unit, price.context.currency, price.context.quantity) == ("currency_per_share", "XTS", "rate")
    capitalization = line(market, "provider_market_capitalization")
    assert (capitalization.context.unit, capitalization.context.scale, capitalization.context.quantity) == ("currency", 6, "stock")
    assert table(snapshot, "share_counts").rows == tables.share_count_rows(IDENTITY, Y3)
    # Listed or not is stated per class, never inferred from a missing price.
    (listed,) = tables.yield_assumptions().assumptions
    assert (listed.assumption_id, listed.value_type, listed.value, listed.author) == (
        "listed.ordinary", "boolean", True, data.AUTHOR)
    assert synthetic_bundle().listing(IDENTITY.listing_id).share_class == data.SHARE_CLASS == "ordinary"


class ExpectedFigures:
    """Test-only stand-in for `issuer_annual_fcf@1`: it returns the example's expected figures.

    It calculates nothing. It exists so that a parent run on a builder snapshot can be
    saved and admitted by the real predecessor resolver before the method is written.
    """

    def __init__(self, year, output_ids):
        self.year, self.output_ids = year, output_ids

    def describe(self):
        return ModelDescriptor(
            model_id="issuer_annual_fcf", method_version="1", input_schema_id=tables.ANNUAL_FCF_SCHEMA,
            input_schema_version="2", output_schema_id="issuer_annual_fcf.outputs", rule_set_version="1",
            reference_version="1", entity_types=("issuer",), period_types=("fiscal_year", "scenario_year"),
            input_ids=("anchors", "house_lines", "last_actual_year"),
            outputs=tuple(OutputDescriptor(
                output_id=name, unit=tables.output_context(self.year, name).unit, required_input_ids=("house_lines",),
                semantic_definition=f"TEST-ONLY stand-in: the example's expected {name}",
            ) for name in self.output_ids),
        )

    def calculate(self, inputs, assumptions):
        cited = tuple(row.record_id for row in table(inputs, "house_lines").rows)
        expected = data.EXPECTED_OUTPUTS[self.year.label]
        return CandidateResultV2(
            outputs=tuple(CandidateOutputV2(output_id=name, value=expected[name], context=tables.output_context(self.year, name))
                          for name in self.output_ids),
            trace=tuple(TraceEntry(
                trace_id=f"trace-{name}", formula_id="test_only_expected_figure", formula_version="1",
                expression="the example's expected figure", output_id=name, input_ids=("house_lines",),
                source_record_ids=cited,
            ) for name in self.output_ids),
        )

    def reference(self):
        expected = data.EXPECTED_OUTPUTS[self.year.label]
        return Reference("1", {name: (lambda inputs, assumptions, name=name: expected[name]) for name in self.output_ids}, {})


def synthetic_bundle():
    """A bundle that holds the example's listing and no facts, as task 11.2 will save one."""
    ready = [{"statement": name, "status": "ready", "reason": None}
             for name in ("balance_sheet", "income_statement", "cash_flow")]
    profile = ListingProfile(
        listing_id=IDENTITY.listing_id, entity_id=IDENTITY.entity_id, symbol="SYNA", exchange="XTST",
        share_class=data.SHARE_CLASS, session_timezone="UTC", trading_currency=data.CURRENCY,
        reporting_currency=data.CURRENCY, perimeter="issuer_consolidated", accounting_standard="ifrs",
        fiscal_year_end=Y3.period_end, readiness=ready,
    )
    return EvidenceBundle(
        bundle_id=IDENTITY.bundle_id, owner_id=OWNER.subject, acquisition_id="acquisition-synthetic-issuer-a",
        decision_basis="stamped_at_freeze", decision_at=IDENTITY.cutoff.decision_at,
        evaluated_at=IDENTITY.cutoff.evaluated_at, frozen_at=IDENTITY.frozen_at, listings=[profile],
    )


def saved_parent(run_root, snapshot, year, output_ids):
    """Evaluate the stand-in on a builder snapshot with the installed lifecycle and save the run."""
    model = ExpectedFigures(year, output_ids)
    builder = tables.projected_year_assumptions if year.projected else tables.actual_year_assumptions
    run = evaluate_run(
        model.describe(), snapshot, builder(year), run_id="0" * 32, owner_id=OWNER.subject,
        created_at=datetime(2026, 4, 1, 9, 0, tzinfo=UTC), rules=(),
        calculate=lambda inputs, assumptions, eligible: model.calculate(inputs, assumptions),
        reference=model.reference(), candidate_class=CandidateResultV2, output_class=OutputResultV2, run_class=ModelRunV2,
    )
    assert {output.status for output in run.outputs} == {"verified"}
    run_id = FileRunStore(run_root / "v2", ModelRunV2).save(run, OWNER)
    prints = {output.output_id: VerificationEvidence.fingerprint_output(output, run.trace, run.checks) for output in run.outputs}
    return run_id, prints, model


@pytest.fixture
def run_root(tmp_path):
    root = tmp_path / "runs"
    root.mkdir(mode=0o700)
    (root / "v2").mkdir(mode=0o700)
    return root


@pytest.mark.parametrize(("year", "child", "table_id", "output_ids", "plan"), [
    (Y3, "yield", "annual_fcf", tables.YIELD_OUTPUTS, SliceTable(table_id="annual_fcf", predecessors=True, nullable=True)),
    (P1, "valuation", "annual_fcf_year_1", tables.VALUATION_OUTPUTS, SliceTable(table_id="annual_fcf_year_1", predecessors=True, nullable=True)),
    (Y3, "projected", "last_actual_year", tables.LAST_ACTUAL_YEAR_OUTPUTS, SliceTable(table_id="last_actual_year", predecessors=True, nullable=True)),
], ids=["yield", "valuation", "projected-year-one"])
def test_a_parent_run_on_a_builder_snapshot_passes_admission_and_resolves_to_the_builder_rows(
    run_root, year, child, table_id, output_ids, plan,
):
    bundle = synthetic_bundle()
    assert tables.Identity.of_bundle(bundle, IDENTITY.listing_id) == IDENTITY
    snapshot = tables.projected_year_snapshot(IDENTITY, year) if year.projected else tables.actual_year_snapshot(IDENTITY, year)
    run_id, prints, model = saved_parent(run_root, snapshot, year, output_ids)
    references = tuple(
        tables.predecessor_reference(IDENTITY, year, table_id=table_id, output_id=name, run_id=run_id, fingerprint=prints[name])
        for name in output_ids
    )
    part = {"yield": tables.yield_slice, "valuation": tables.valuation_slice,
            "projected": lambda identity: tables.projected_slice(identity, P1)}[child](IDENTITY)
    source = ResolvedSource(bundle_id=bundle.bundle_id, slice=part, predecessors=references)
    resolver = PredecessorResolver(FileRunStore(run_root), FileRunStore(run_root / "v2", ModelRunV2), ModelRegistry((model,)))
    admitted = tuple(item.row for item in resolver(bundle, source, OWNER, (plan,)))
    assert admitted == tables.annual_fcf_rows(IDENTITY, year, table_id=table_id, output_ids=output_ids, fingerprints=prints)
    assert {item.table_id for item in resolver(bundle, source, OWNER, (plan,))} == {table_id}


# Only identifiers change when the identifiers are replaced


def test_replacing_the_bundle_listing_and_issuer_identifiers_changes_nothing_else():
    other = tables.Identity(
        bundle_id="bundle-synthetic-issuer-b", frozen_at=IDENTITY.frozen_at, cutoff=IDENTITY.cutoff,
        entity_id="SYNTHETIC-ISSUER-B", listing_id="SYNB.TEST",
    )
    identifiers = {"record_id", "entity_id", "source_record_id", "transformations"}
    for first, second in zip(every_snapshot(), every_snapshot(other), strict=True):
        assert second.provenance.bundle_id == other.bundle_id
        assert first.model_dump(exclude={"provenance", "tables"}) == second.model_dump(exclude={"provenance", "tables"})
        for ours, theirs in zip(first.tables, second.tables, strict=True):
            assert ours.model_dump(exclude={"rows"}) == theirs.model_dump(exclude={"rows"})
            # Predecessor record IDs hash the listing, so rows are matched by line and date, not by position.
            def keyed(item):
                return {(row.metric_id, row.observation_date): row for row in item.rows}
            assert keyed(ours).keys() == keyed(theirs).keys()
            for key, row in keyed(ours).items():
                swapped = keyed(theirs)[key]
                assert row.model_dump(exclude=identifiers) == swapped.model_dump(exclude=identifiers)
                expected = other.listing_id if row.category == "house_verified" else other.entity_id
                assert swapped.entity_id == expected
                if row.category != "house_verified":
                    assert (row.source_record_id, row.transformations) == (swapped.source_record_id, swapped.transformations)
                    assert row.record_id == swapped.record_id
    text = "".join(snapshot.model_dump_json() for snapshot in every_snapshot(other))
    assert IDENTITY.entity_id not in text and IDENTITY.listing_id not in text and IDENTITY.bundle_id not in text


def test_the_example_identity_is_synthetic_and_its_cutoff_follows_the_last_actual_year():
    assert IDENTITY.entity_id == "SYNTHETIC-ISSUER-A" and "synthetic" in IDENTITY.bundle_id
    assert isinstance(IDENTITY.cutoff, EvaluationCutoff) and IDENTITY.cutoff.observation_date > Y3.period_end
    assert [year.label for year in data.ACTUAL_YEARS] == ["FY2023", "FY2024", "FY2025"]
    assert [year.label for year in data.PROJECTED_YEARS] == ["FY2026", "FY2027", "FY2028", "FY2029", "FY2030"]
    assert isinstance(tables.actual_year_assumptions(Y1), AssumptionSet)
    assert data.CURRENCY == "XTS"
