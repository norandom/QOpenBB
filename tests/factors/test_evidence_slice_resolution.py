"""A child reads only its slice of a frozen evidence bundle (requirements 1.3, 4.5, 6.5).

Each child of an equity analysis is one issuer, one fiscal year and one method. Its
slice holds annual statement rows at or before the target period end plus the
listing's market value row on the cutoff date (design, "Execution"). Quarter rows
never reach it, because the installed filing selector prefers quarter rows when
present, and a later fiscal year must not leak into an earlier one. Every row keeps
its capture label and cites its fact, so a reviewed filing line is never presented
as provider data and each value can be traced to the bundle.

The synthetic bundle follows the retained SAP.DE case of
`test_equity_evidence_contracts`: an FY2024 and an FY2025 annual report, interim rows,
a second share class, quotes on, before and after the cutoff date and a second issuer.
"""

import json
import random
from datetime import date
from typing import get_args

import pytest
from pydantic import ValidationError
from qopenbb_data.modeling.contracts.inputs import AssumptionSet
from qopenbb_data.modeling.contracts.v2 import (
    Capture,
    EvidenceSlice,
    InputSnapshotV2,
    ObservationV2,
    PredecessorReference,
    ResolvedSource,
)
from qopenbb_data.modeling.models.factors.method_inputs import input_rows
from qopenbb_data.modeling.models.factors.sessions import latest_observed_rows
from qopenbb_data.modeling.models.issuer.fixture_sum import ContextSumFixture
from qopenbb_data.modeling.service.evidence_resolver import (
    PredecessorRow,
    SliceTable,
    SliceUnavailable,
    check_plan,
    resolve_slice,
)
from qopenbb_data.modeling.service.evidence_slice_tables import BundleCapture
from qopenbb_data.modeling.service.execution import ExecutionError
from qopenbb_data.modeling.service.execution_worker import _validate_inputs
from test_equity_evidence_contracts import (
    SAP_20F,
    bundle,
    filing_fact,
    listing,
    market_value_fact,
    provider_fact,
    receipt,
    quote_receipt,
)

FY2024_20F = "sec.sap-20f-fy2024"
FIXTURE_SCHEMA = "test-only-observations"
FY2024 = {"period_start": "2024-01-01", "period_end": "2024-12-31", "fiscal_period": "FY2024", "filing_id": FY2024_20F}
CASH = {"metric_id": "operating_cash_flow", "original_label": "operatingCashFlow"}


def fy2024_receipt():
    return receipt(filing_id=FY2024_20F, accepted_at="2025-02-27T07:00:00-05:00", content_digest="a" * 64)


def facts():
    """Every fact of the synthetic bundle by name; the comments say whether the FY2024 slice keeps it."""
    unjoined = {"filing_id": None, "provider_filing_date": None, "provider_accepted_date": None}
    quarter = {"period_kind": "interim_standalone", **CASH, **unjoined}
    return {
        # Kept: annual FY2024 cash flows of SAP, provider and reviewed filing captures.
        "cfo_2024": provider_fact(**CASH, value="5000000000", **FY2024),
        "capex_2024": provider_fact(value="-600000000", **FY2024),
        "lease_2024": filing_fact(
            metric_id="lease_principal_payments", original_label="Repayment of lease liabilities",
            value="-350", locator="SAP Form 20-F 2024, consolidated statements of cash flows, page F-7", **FY2024,
        ),
        # Kept in a balance table: the FY2024 year-end balance.
        "cash_2024": provider_fact(
            metric_id="cash_and_equivalents", statement="balance_sheet", original_label="cashAndCashEquivalents",
            value="9000000000", quantity="stock", period_kind="balance_date", period_start=None,
            period_end="2024-12-31", fiscal_period="FY2024", endpoint="balance-sheet-statement", filing_id=FY2024_20F,
        ),
        # Kept: the listing's market value on the cutoff date, dated by its quote receipt.
        "market_today": market_value_fact(),
        # Excluded: after the FY2024 target period end.
        "cfo_2025": provider_fact(**CASH, value="9156000000"),
        "capex_2025": provider_fact(),
        # Excluded: quarter and year-to-date rows, and a balance that is not at a fiscal year end.
        "cfo_q3_2024": provider_fact(**quarter, period_start="2024-07-01", period_end="2024-09-30", fiscal_period="Q3 2024"),
        "cfo_q1_2025": provider_fact(**quarter, period_start="2025-01-01", period_end="2025-03-31", fiscal_period="Q1 2025"),
        "cfo_h1_2024": provider_fact(
            **CASH, **unjoined, value="2000000000", period_kind="interim_year_to_date",
            period_start="2024-01-01", period_end="2024-06-30", fiscal_period="H1 2024",
        ),
        "cash_h1_2024": provider_fact(
            metric_id="cash_and_equivalents", statement="balance_sheet", original_label="cashAndCashEquivalents",
            value="7000000000", quantity="stock", period_kind="balance_date", period_start=None,
            period_end="2024-06-30", fiscal_period="Q2 2024", endpoint="balance-sheet-statement", **unjoined,
        ),
        # Excluded: a statement the tables do not name.
        "revenue_2024": provider_fact(
            metric_id="revenue", statement="income_statement", original_label="revenue",
            value="34000000000", endpoint="income-statement", **FY2024,
        ),
        # Excluded: quotes before and after the cutoff date, and another share class on it.
        "market_before": market_value_fact(
            period_end="2026-11-25", filing_id=None, retrieved_at="2026-11-25T16:00:00+00:00",
            response_digest="b" * 64, value="220000000000",
        ),
        "market_after": market_value_fact(
            period_end="2026-11-27", filing_id=None, retrieved_at="2026-11-27T16:00:00+00:00",
            response_digest="c" * 64, value="225000000000",
        ),
        "market_preference": market_value_fact(
            share_class="preference", filing_id=None, response_digest="d" * 64, value="1000000000",
        ),
        # Excluded: another issuer.
        "acme_cfo_2024": provider_fact(
            entity_id="ACME", **CASH, value="700", currency="USD", query=[["symbol", "ACME"]],
            period_start="2024-01-01", period_end="2024-12-31", fiscal_period="FY2024", **unjoined,
        ),
    }


KEPT_CASH = ("cfo_2024", "capex_2024", "lease_2024")


def synthetic_bundle(*, order=None, owner_id="owner-1", omit=()):
    named = {name: fact for name, fact in facts().items() if name not in omit}
    chosen = list(named.values()) if order is None else [named[name] for name in order if name in named]
    listings = [
        listing(),
        listing(listing_id="SAPP.DE", symbol="SAPP.DE", share_class="preference"),
        listing(
            listing_id="ACME.US", entity_id="ACME", symbol="ACME", exchange="XNYS",
            session_timezone="America/New_York", trading_currency="USD", reporting_currency="USD",
            accounting_standard="us_gaap", latest_filing_id=None,
        ),
    ]
    receipts = [receipt(), fy2024_receipt(), quote_receipt()]
    if order is not None:
        listings.reverse()
        receipts.reverse()
    return bundle(
        owner_id=owner_id, listings=listings, receipts=receipts,
        filing_facts=[fact for fact in chosen if fact.capture == "reviewed_filing"],
        provider_facts=[fact for fact in chosen if fact.capture == "provider_api"],
    )


def evidence_slice(evidence=None, *, period="FY2024", period_end="2024-12-31", **changes):
    evidence = evidence or synthetic_bundle()
    fields = {
        "entity_id": "SAP", "listing_id": "SAP.DE", "grain": "fiscal_year", "fiscal_period": period,
        "period_end": period_end, "cutoff": evidence.cutoff_for("SAP.DE"),
    }
    return EvidenceSlice(**(fields | changes))


def source(evidence=None, **changes):
    evidence = evidence or synthetic_bundle()
    return ResolvedSource(bundle_id=evidence.bundle_id, slice=evidence_slice(evidence, **changes))


TABLES = (
    SliceTable(table_id="cash_flows", statements=("cash_flow",)),
    SliceTable(table_id="balances", statements=("balance_sheet",)),
    SliceTable(table_id="market_value", statements=("market",)),
)
# The tables `issuer_fcf_yield@1` reads, restricted to its two cash-flow lines.
YIELD_TABLES = (
    SliceTable(table_id="cash_flows", statements=("cash_flow",), metric_ids=("operating_cash_flow", "capital_expenditures")),
    SliceTable(table_id="market_value", statements=("market",)),
)


def resolve(evidence=None, tables=TABLES, **changes):
    evidence = evidence or synthetic_bundle()
    return resolve_slice(evidence, source(evidence, **changes), tables, schema_id=FIXTURE_SCHEMA)


def table_facts(snapshot):
    """Map each table to the names of the facts it holds."""
    names = {fact.fact_id: name for name, fact in facts().items()}
    return {table.table_id: sorted(names[row.record_id] for row in table.rows) for table in snapshot.tables}


def test_slice_keeps_annual_rows_to_the_target_end_and_the_cutoff_date_market_value():
    assert table_facts(resolve()) == {
        "balances": ["cash_2024"],
        "cash_flows": sorted(KEPT_CASH),
        "market_value": ["market_today"],
    }


def test_a_later_target_admits_the_later_year_and_still_no_quarter_rows():
    evidence = synthetic_bundle()
    snapshot = resolve(evidence, YIELD_TABLES, period="FY2025", period_end="2025-12-31")
    assert table_facts(snapshot) == {
        "cash_flows": ["capex_2024", "capex_2025", "cfo_2024", "cfo_2025"],
        "market_value": ["market_today"],
    }
    rows = input_rows(snapshot, "cash_flows")
    assert {row.context.frequency for row in rows} == {"annual"}
    assert all(row.context.period_end <= date(2025, 12, 31) for row in rows)


def test_only_named_tables_and_named_metrics_reach_the_child():
    snapshot = resolve(tables=YIELD_TABLES)
    assert [table.table_id for table in snapshot.tables] == ["cash_flows", "market_value"]
    assert table_facts(snapshot)["cash_flows"] == ["capex_2024", "cfo_2024"]
    filings_only = (SliceTable(table_id="filed", statements=("cash_flow",), captures=("reviewed_filing",)),)
    assert table_facts(resolve(tables=filings_only)) == {"filed": ["lease_2024"]}


def test_a_market_value_away_from_the_cutoff_date_is_not_the_slices_market_value():
    # Without a quote on the cutoff date the market table is empty; the stale and the later
    # quote never stand in for it, so the method withholds instead of pricing on another day.
    snapshot = resolve(synthetic_bundle(omit=("market_today",)))
    assert table_facts(snapshot)["market_value"] == []


def test_a_cutoff_date_slice_has_no_statement_rows():
    evidence = synthetic_bundle()
    snapshot = resolve(evidence, grain="cutoff_date", period=None, period_end=None)
    assert table_facts(snapshot) == {"balances": [], "cash_flows": [], "market_value": ["market_today"]}


def test_rows_keep_their_capture_and_cite_their_fact_and_filing():
    evidence = synthetic_bundle()
    snapshot = resolve(evidence)
    by_id = {row.record_id: row for table in snapshot.tables for row in table.rows}
    named = facts()
    lease, cfo, market = (by_id[named[name].fact_id] for name in ("lease_2024", "cfo_2024", "market_today"))
    assert (lease.capture, lease.category, lease.source_record_id) == ("reviewed_filing", "raw", FY2024_20F)
    assert (cfo.capture, cfo.category, cfo.source_record_id) == ("provider_api", "provider", FY2024_20F)
    assert market.source_record_id == named["market_today"].filing_id
    # Only a receipt dates a row; the provider's own filing date never does.
    assert cfo.published_at == fy2024_receipt().accepted_at
    assert market.published_at == quote_receipt().accepted_at
    assert cfo.value == named["cfo_2024"].value and lease.value == named["lease_2024"].value
    assert lease.context.scale == 6 and cfo.context.scale == 0
    assert cfo.context.consolidation_scope == "issuer_consolidated"
    assert cfo.context.accounting_standard == "ifrs" and market.context.accounting_standard is None
    assert (market.observation_date, market.context.quantity) == (date(2026, 11, 26), "stock")


def test_a_fact_without_a_receipt_stays_inspectable_but_undated():
    # Eligibility is the installed rule's decision in the child: an undated row is ineligible.
    evidence = synthetic_bundle()
    unjoined = provider_fact(**CASH, value="1", period_start="2023-01-01", period_end="2023-12-31",
                             fiscal_period="FY2023", filing_id=None)
    evidence = evidence.model_copy(update={"provider_facts": (*evidence.provider_facts, unjoined)})
    snapshot = resolve(type(evidence).model_validate(evidence.model_dump()))
    (row,) = (row for row in input_rows(snapshot, "cash_flows") if row.record_id == unjoined.fact_id)
    assert row.published_at is None and row.source_record_id is None
    assert not snapshot.cutoff.is_eligible(row)


def test_the_snapshot_is_a_valid_v2_snapshot_that_the_worker_and_rule_helpers_accept():
    evidence = synthetic_bundle()
    snapshot = resolve(evidence)
    assert type(snapshot) is InputSnapshotV2 and snapshot.schema_version == "2"
    provenance = snapshot.provenance
    assert (provenance.origin, provenance.bundle_id, provenance.acquisition_id) == (
        "service_resolved", evidence.bundle_id, None,
    )
    assert provenance.retrieved_at == evidence.frozen_at
    assert snapshot.cutoff == evidence.cutoff_for("SAP.DE")
    assert all(type(row) is ObservationV2 for table in snapshot.tables for row in table.rows)
    assumptions = AssumptionSet(version="1", effective_date=date(2026, 11, 26))
    validated, _ = _validate_inputs(
        ContextSumFixture(), json.loads(snapshot.model_dump_json()), assumptions.model_dump(mode="json"),
    )
    assert validated == snapshot
    cash = input_rows(snapshot, "cash_flows")
    assert all(snapshot.cutoff.is_eligible(row) for row in cash)
    latest = latest_observed_rows(list(cash), snapshot.cutoff, "cash flows")
    assert {row.record_id for row in latest} == {facts()[name].fact_id for name in KEPT_CASH}


def test_the_restriction_is_recorded_on_the_snapshot_provenance():
    query = dict(resolve(tables=YIELD_TABLES).provenance.query)
    assert query == {
        "entity_id": "SAP", "listing_id": "SAP.DE", "grain": "fiscal_year", "fiscal_period": "FY2024",
        "period_end": "2024-12-31", "observation_date": "2026-11-26",
        "statement_rows": "annual rows at or before period_end",
        "market_rows": "the listing's share class on observation_date",
        "table.cash_flows": "statements=cash_flow; captures=provider_api,reviewed_filing; "
                            "metrics=capital_expenditures,operating_cash_flow",
        "table.market_value": "statements=market; captures=provider_api,reviewed_filing; metrics=all",
    }


def test_bundle_order_changes_neither_the_snapshot_bytes_nor_its_fingerprint():
    reference = resolve()
    names = list(facts())
    for seed in range(3):
        random.Random(seed).shuffle(names)
        shuffled = synthetic_bundle(order=names)
        assert shuffled.provider_facts != synthetic_bundle().provider_facts
        snapshot = resolve(shuffled)
        assert snapshot.model_dump_json() == reference.model_dump_json()
        assert snapshot.fingerprint() == reference.fingerprint()
    assert resolve().fingerprint() == reference.fingerprint()


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"listing_id": "NOPE.DE"}, "listing"),
        ({"entity_id": "ACME"}, "issuer"),
        ({"cutoff": {"observation_date": "2026-11-26", "decision_at": "2026-11-26T10:00:00+00:00",
                     "evaluated_at": "2026-11-26T10:00:00+00:00", "session_timezone": "Europe/Berlin"}}, "cutoff"),
    ],
    ids=["unknown-listing", "foreign-issuer", "other-cutoff"],
)
def test_a_slice_that_does_not_match_its_bundle_is_refused(changes, reason):
    with pytest.raises(SliceUnavailable, match=reason):
        resolve(**changes)


def test_two_captures_of_one_line_in_one_table_are_refused_instead_of_dropping_one():
    evidence = synthetic_bundle()
    filed_capex = filing_fact(value="-600", **FY2024)
    evidence = type(evidence).model_validate(
        evidence.model_dump() | {"filing_facts": [*evidence.model_dump()["filing_facts"], filed_capex.model_dump()]}
    )
    with pytest.raises(SliceUnavailable, match="cash_flows"):
        resolve(evidence)
    provider_only = (SliceTable(table_id="cash_flows", statements=("cash_flow",), captures=("provider_api",)),)
    assert table_facts(resolve(evidence, provider_only)) == {"cash_flows": ["capex_2024", "cfo_2024"]}


@pytest.mark.parametrize(
    "fields",
    [
        {"table_id": "mixed", "statements": ("cash_flow", "market")},
        {"table_id": "twice", "statements": ("cash_flow", "cash_flow")},
        {"table_id": "none", "statements": ("cash_flow",), "captures": ()},
        {"table_id": "metric", "statements": ("cash_flow",), "metric_ids": ("a", "a")},
    ],
    ids=["market-with-statements", "duplicate-statement", "no-capture", "duplicate-metric"],
)
def test_a_table_selection_is_unambiguous(fields):
    with pytest.raises(ValueError):
        SliceTable(**fields)


@pytest.mark.parametrize("capture", ["issuer_report", "analyst_projection"])
def test_a_slice_table_selects_only_captures_a_bundle_can_hold(capture):
    # A committed bundle holds provider facts and reviewed filing facts only. The two
    # row labels of the snapshot contract name figures no bundle carries, so a table
    # that asked for them would select nothing and is refused instead.
    assert get_args(BundleCapture) == ("provider_api", "reviewed_filing")
    assert set(get_args(BundleCapture)) < set(get_args(Capture))
    evidence = synthetic_bundle()
    assert {fact.capture for fact in (*evidence.provider_facts, *evidence.filing_facts)} == set(get_args(BundleCapture))
    with pytest.raises(ValidationError):
        SliceTable(table_id="typed", statements=("cash_flow",), captures=(capture,))
    with pytest.raises(ValidationError):
        SliceTable(table_id="typed", statements=("cash_flow",), captures=("provider_api", capture))


def test_duplicate_table_names_are_refused():
    with pytest.raises(SliceUnavailable, match="cash_flows"):
        resolve(tables=(TABLES[0], TABLES[0]))


def house_verified_row(record_id="parent-total", value="4400000000", metric_id="test-only-context-sum.total"):
    return ObservationV2(
        record_id=record_id, entity_id="SAP", metric_id=metric_id,
        observation_date=date(2024, 12, 31), value=value, category="house_verified", capture=None,
        context={"unit": "currency", "currency": "EUR", "quantity": "flow", "period_start": "2024-01-01",
                 "period_end": "2024-12-31"},
        published_at="2025-02-27T12:00:00+00:00", source_record_id="e" * 64,
    )


def test_predecessor_rows_enter_their_named_table_through_the_typed_seam():
    evidence = synthetic_bundle()
    tables = (*TABLES, SliceTable(table_id="parents", predecessors=True, nullable=True))
    rows = (PredecessorRow(table_id="parents", row=house_verified_row()),)
    snapshot = resolve_slice(evidence, source(evidence), tables, schema_id=FIXTURE_SCHEMA, predecessor_rows=rows)
    assert input_rows(snapshot, "parents") == (house_verified_row(),)
    for wrong in (
        PredecessorRow(table_id="elsewhere", row=house_verified_row()),
        # A statement table of the plan does not receive predecessor rows.
        PredecessorRow(table_id="cash_flows", row=house_verified_row()),
        PredecessorRow(table_id="parents", row=house_verified_row().model_copy(update={"category": "provider"})),
    ):
        with pytest.raises(SliceUnavailable):
            resolve_slice(evidence, source(evidence), tables, schema_id=FIXTURE_SCHEMA, predecessor_rows=(wrong,))


def predecessor_reference():
    evidence = synthetic_bundle()
    return PredecessorReference(
        input_id="parents", model_id="test-only-context-sum", method_version="1", output_id="total",
        parent_slice=evidence_slice(evidence), run_id="f" * 32, output_fingerprint="e" * 64,
    )


def test_a_fiscal_year_slice_must_target_a_fiscal_year_end_of_its_issuer():
    # A quarter end would admit the interim balance dated there as if it were annual.
    with pytest.raises(SliceUnavailable, match="not a fiscal year end"):
        resolve(period="Q2 2024", period_end="2024-06-30")


def balance(period_end, value, **changes):
    return provider_fact(
        metric_id="cash_and_equivalents", statement="balance_sheet", original_label="cashAndCashEquivalents",
        value=value, quantity="stock", period_kind="balance_date", period_start=None, period_end=period_end,
        fiscal_period=None, endpoint="balance-sheet-statement", filing_id=None,
        provider_filing_date=None, provider_accepted_date=None, **changes,
    )


def test_the_listings_fiscal_year_end_admits_a_balance_only_slice():
    year_end, interim = balance("2025-12-31", "8000000000"), balance("2025-06-30", "7500000000")
    evidence = bundle(provider_facts=[year_end, interim, market_value_fact()], filing_facts=[])
    snapshot = resolve(evidence, period="FY2025", period_end="2025-12-31")
    assert [row.record_id for row in input_rows(snapshot, "balances")] == [year_end.fact_id]


def test_an_opening_balance_dated_the_day_before_a_fiscal_year_is_annual():
    opening, interim = balance("2023-12-31", "8500000000"), balance("2023-06-30", "8100000000")
    evidence = synthetic_bundle()
    evidence = type(evidence).model_validate(
        evidence.model_dump() | {"provider_facts": [*evidence.model_dump()["provider_facts"],
                                                    opening.model_dump(), interim.model_dump()]}
    )
    kept = {row.record_id for row in input_rows(resolve(evidence), "balances")}
    assert opening.fact_id in kept and interim.fact_id not in kept


def test_table_order_is_canonical_whatever_the_plan_and_bundle_order():
    reference = resolve()
    names = list(facts())
    random.Random(7).shuffle(names)
    reordered = resolve(synthetic_bundle(order=names), tables=tuple(reversed(TABLES)))
    assert [table.table_id for table in reordered.tables] == ["balances", "cash_flows", "market_value"]
    assert reordered.model_dump_json() == reference.model_dump_json()


def test_a_source_naming_another_bundle_is_refused():
    evidence = synthetic_bundle()
    other = source(evidence).model_copy(update={"bundle_id": "bundle-other"})
    with pytest.raises(SliceUnavailable, match="another bundle"):
        resolve_slice(evidence, ResolvedSource.model_validate(other.model_dump()), TABLES, schema_id=FIXTURE_SCHEMA)


def test_a_slice_beyond_the_snapshot_bounds_is_refused_by_name():
    evidence = synthetic_bundle()
    rows = tuple(
        PredecessorRow(table_id="parents", row=house_verified_row(record_id=f"parent-{index}").model_copy(
            update={"metric_id": f"parent.output-{index}"}))
        for index in range(10_001)
    )
    tables = (*TABLES, SliceTable(table_id="parents", predecessors=True, nullable=True))
    with pytest.raises(SliceUnavailable, match="10,000"):
        resolve_slice(evidence, source(evidence), tables, schema_id=FIXTURE_SCHEMA, predecessor_rows=rows)
    many = tuple(SliceTable(table_id=f"table-{index:02d}", statements=("cash_flow",)) for index in range(65))
    with pytest.raises(SliceUnavailable, match="64"):
        resolve(tables=many)


def test_a_scenario_target_adds_no_fiscal_year_end():
    # No actual balance is dated at a forecast target, so the target must not make the
    # interim balance dated there count as annual, as a fiscal year slice would refuse it.
    changes = {"period": "FY2024", "period_end": "2024-06-30"}
    with pytest.raises(SliceUnavailable, match="not a fiscal year end"):
        resolve(**changes)
    snapshot = resolve(grain="scenario_year", scenario_id="base", **changes)
    assert table_facts(snapshot)["balances"] == []
    assert facts()["cash_h1_2024"].period_end == date(2024, 6, 30)


def test_the_total_row_bound_refuses_a_slice_whose_tables_each_fit():
    evidence = synthetic_bundle()
    tables = (*TABLES, *(SliceTable(table_id=f"parents_{side}", predecessors=True) for side in "ab"))
    rows = tuple(
        PredecessorRow(table_id=f"parents_{side}", row=house_verified_row(
            record_id=f"parent-{side}-{index}", metric_id=f"parent.output-{index}"))
        for side in "ab" for index in range(5_000)
    )
    with pytest.raises(SliceUnavailable, match="the slice holds more than 10,000"):
        resolve_slice(evidence, source(evidence), tables, schema_id=FIXTURE_SCHEMA, predecessor_rows=rows)


OVERLAPPING = (
    SliceTable(table_id="cash_a", statements=("cash_flow",)),
    SliceTable(table_id="cash_b", statements=("cash_flow", "balance_sheet"), captures=("provider_api",)),
)


def test_a_snapshot_the_plan_should_have_prevented_is_a_service_defect_not_a_caller_error():
    # Two tables selecting one fact give one record ID twice; no request could cause that.
    with pytest.raises(ExecutionError) as error:
        resolve(tables=OVERLAPPING)
    assert error.value.code == "invalid_input_snapshot"


@pytest.mark.parametrize(
    ("tables", "reason"),
    [
        (OVERLAPPING, "same bundle rows"),
        ((SliceTable(table_id="quote", statements=("market",)), SliceTable(table_id="price", statements=("market",))),
         "same bundle rows"),
        ((SliceTable(table_id="wide", statements=("cash_flow",), metric_ids=tuple(f"m{index:03d}" + "x" * 60
                                                                              for index in range(64))),),
         "described"),
        ((), "1 to 64"),
        ((TABLES[0], TABLES[0]), "1 to 64"),
    ],
    ids=["shared-statement", "two-market-tables", "long-description", "empty", "duplicate"],
)
def test_a_plan_that_could_not_form_a_snapshot_is_refused_when_bound(tables, reason):
    with pytest.raises(ValueError, match=reason):
        check_plan(tables)


def test_disjoint_captures_or_metrics_keep_two_tables_of_one_statement_apart():
    check_plan((
        SliceTable(table_id="provided", statements=("cash_flow",), captures=("provider_api",)),
        SliceTable(table_id="filed", statements=("cash_flow",), captures=("reviewed_filing",)),
        SliceTable(table_id="capex", statements=("balance_sheet",), metric_ids=("capital_expenditures",)),
        SliceTable(table_id="cash", statements=("balance_sheet",), metric_ids=("cash_and_equivalents",)),
        SliceTable(table_id="parents", predecessors=True, nullable=True),
    ))


def test_a_table_without_statements_must_receive_predecessor_rows():
    with pytest.raises(ValueError, match="predecessor"):
        SliceTable(table_id="empty")
    assert SliceTable(table_id="parents", predecessors=True).describe().endswith("predecessors=required")
    assert SliceTable(table_id="parents", predecessors=True, nullable=True).describe().endswith("predecessors=nullable")
    assert "predecessors" not in TABLES[0].describe()


def test_a_service_without_a_predecessor_resolver_refuses_references_by_name():
    from qopenbb_data.modeling.service.evidence_resolver import resolve_owned_slice

    class Store:
        def load(self, bundle_id, principal):
            return evidence

    evidence = synthetic_bundle()
    with_parent = ResolvedSource(bundle_id=evidence.bundle_id, slice=evidence_slice(evidence),
                                 predecessors=(predecessor_reference(),))
    with pytest.raises(SliceUnavailable, match="resolves no predecessor references"):
        resolve_owned_slice(Store(), None, with_parent, TABLES, schema_id=FIXTURE_SCHEMA)
