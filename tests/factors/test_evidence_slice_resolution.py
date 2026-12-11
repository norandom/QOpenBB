"""A child reads only its slice of a frozen `equity_evidence@2` bundle (requirements 1.3, 4.5, 6.5).

Each child of an equity analysis is one issuer, one fiscal, scenario or cutoff-date
slice and one method. Annual tables read annual statement and issuer-report rows at
or before the target period end; tables with `include_interim=True` admit interim
statement facts and interim report anchors with truthful `frequency`. Comparative
opening balances of a later report never leak into an earlier fiscal year slice.
On the cutoff date, every listed share class of the issuer is exposed (closing
open point 2 of `input-mapping.md`) and can be narrowed via `share_classes`; a
`cutoff_date` slice excludes provider statement rows and monetary anchors while
admitting anchored share counts up to `observation_date`.

The synthetic bundle follows the retained SAP.DE case of
`test_equity_evidence_contracts`: FY2024 and FY2025 annual reports, interim rows,
a comparative opening balance anchor in FY2025, share counts, a rounding unit, a
second listed share class, quotes on, before and after the cutoff date, and a
second issuer.
"""

import json
import random
from datetime import UTC, date, datetime
from typing import get_args

import pytest
from pydantic import ValidationError
from qopenbb_data.modeling.contracts.inputs import AssumptionSet, Transformation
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
    resolve_owned_slice,
    resolve_slice,
)
from qopenbb_data.modeling.service.evidence_slice_tables import BundleCapture
from qopenbb_data.modeling.service.execution import ExecutionError
from qopenbb_data.modeling.service.execution_worker import _validate_inputs
from test_equity_evidence_contracts import (
    QUOTE_PUBLISHED,
    SAP_ANNUAL_2025,
    SAP_PUBLISHED_2025,
    bundle,
    listing,
    market_value_fact,
    provider_fact,
    report_fact,
    rounding_unit_fact,
    share_count_fact,
)

FY2024_REPORT = "annual.2024-12-31"
FY2025_REPORT = SAP_ANNUAL_2025
H1_2024_REPORT = "half_year.2024-06-30"
H1_2026_REPORT = "half_year.2026-06-30"
FY2024_PUBLISHED = datetime(2025, 2, 27, 12, 0, tzinfo=UTC)
FY2025_PUBLISHED = SAP_PUBLISHED_2025
H1_2024_PUBLISHED = datetime(2024, 7, 22, 6, 0, tzinfo=UTC)
H1_2026_PUBLISHED = datetime(2026, 7, 22, 6, 0, tzinfo=UTC)
FIXTURE_SCHEMA = "test-only-observations"
FY2024 = {
    "period_start": "2024-01-01",
    "period_end": "2024-12-31",
    "fiscal_period": "FY2024",
    "report_id": FY2024_REPORT,
    "report_type": "annual",
    "published_at": FY2024_PUBLISHED,
}
CASH = {"metric_id": "operating_cash_flow", "original_label": "operatingCashFlow"}


def facts():
    """Every fact of the synthetic bundle by name; comments state what FY2024 keeps."""
    unbound = {
        "report_id": None,
        "published_at": None,
        "provider_filing_date": None,
        "provider_accepted_date": None,
    }
    quarter = {"period_kind": "interim_standalone", "report_type": "quarterly", **CASH, **unbound}
    return {
        # Kept in annual FY2024 cash_flows: provider and parsed issuer-report captures.
        "cfo_2024": provider_fact(**CASH, value="5000000000", **FY2024),
        "capex_2024": provider_fact(value="-600000000", **FY2024),
        "lease_2024": report_fact(
            metric_id=f"lease_principal@{FY2024_REPORT}",
            value="-350",
            report_title="SAP Integrated Report 2024",
            page=168,
            **FY2024,
        ),
        # Kept in supplementary FY2024 tables: rounding unit and annual share count.
        "rounding_2024": rounding_unit_fact(
            metric_id=f"rounding_unit@{FY2024_REPORT}",
            report_id=FY2024_REPORT,
            period_end="2024-12-31",
            fiscal_period="FY2024",
            published_at=FY2024_PUBLISHED,
        ),
        "shares_ordinary_2024": share_count_fact(
            metric_id=f"shares_outstanding.ordinary@{FY2024_REPORT}",
            report_id=FY2024_REPORT,
            period_end="2024-12-31",
            fiscal_period="FY2024",
            value="1170",
            report_title="SAP Integrated Report 2024",
            page=214,
            published_at=FY2024_PUBLISHED,
        ),
        # Kept in balances for FY2024: the FY2024 year-end balance.
        "cash_2024": provider_fact(
            metric_id="cash_and_equivalents",
            statement="balance_sheet",
            original_label="cashAndCashEquivalents",
            value="9000000000",
            quantity="stock",
            period_kind="balance_date",
            period_start=None,
            period_end="2024-12-31",
            fiscal_period="FY2024",
            endpoint="balance-sheet-statement",
            report_id=FY2024_REPORT,
            report_type="annual",
            published_at=FY2024_PUBLISHED,
        ),
        # Comparative opening balance of FY2025 (period_end 2024-12-31, report annual.2025-12-31):
        # excluded from FY2024 slice, admitted in FY2025 slice.
        "opening_owc_from_2025": report_fact(
            metric_id=f"owc_trade_receivables@{FY2025_REPORT}",
            report_id=FY2025_REPORT,
            report_type="annual",
            statement="balance_sheet",
            value="8200",
            basis="balance",
            quantity="stock",
            period_kind="balance_date",
            period_start=None,
            period_end="2024-12-31",
            fiscal_period="FY2024",
            report_title="SAP Integrated Report 2025",
            page=165,
            published_at=FY2025_PUBLISHED,
        ),
        # Kept on observation_date: all listed share classes of SAP.
        "market_today": market_value_fact(),
        "market_preference": market_value_fact(
            metric_id="closing_price.preference",
            original_label="price",
            unit="currency_per_share",
            quantity="rate",
            share_class="preference",
            value="180.00",
            query=[["symbol", "SAPP.DE"]],
            response_digest="d" * 64,
            report_id="quote.sap-pref-2026-11-26",
            published_at=QUOTE_PUBLISHED,
        ),
        # Excluded from FY2024 (after period_end), kept in FY2025.
        "cfo_2025": provider_fact(**CASH, value="9156000000"),
        "capex_2025": provider_fact(),
        "shares_ordinary_2025": share_count_fact(),
        # Excluded when include_interim=False, admitted when include_interim=True.
        "cfo_q3_2024": provider_fact(
            **quarter, value="2300000000", period_start="2024-07-01", period_end="2024-09-30", fiscal_period="Q3 2024",
        ),
        "cfo_q1_2025": provider_fact(
            **quarter, value="2400000000", period_start="2025-01-01", period_end="2025-03-31", fiscal_period="Q1 2025",
        ),
        "cfo_h1_2024": provider_fact(
            **CASH,
            **unbound,
            value="2000000000",
            period_kind="interim_year_to_date",
            period_start="2024-01-01",
            period_end="2024-06-30",
            fiscal_period="H1 2024",
            report_type="half_year",
        ),
        "cash_h1_2024": provider_fact(
            metric_id="cash_and_equivalents",
            statement="balance_sheet",
            original_label="cashAndCashEquivalents",
            value="7000000000",
            quantity="stock",
            period_kind="balance_date",
            period_start=None,
            period_end="2024-06-30",
            fiscal_period="H1 2024",
            endpoint="balance-sheet-statement",
            report_type="half_year",
            **unbound,
        ),
        "anchor_h1_2024": report_fact(
            metric_id=f"reported_operating_cash_flow@{H1_2024_REPORT}",
            report_id=H1_2024_REPORT,
            report_type="half_year",
            statement="cash_flow",
            value="2000",
            basis="flow",
            quantity="flow",
            period_kind="interim_year_to_date",
            period_start="2024-01-01",
            period_end="2024-06-30",
            fiscal_period="H1 2024",
            report_title="SAP Half-Year Report 2024",
            page=18,
            published_at=H1_2024_PUBLISHED,
        ),
        "shares_h1_2026": share_count_fact(
            metric_id=f"shares_outstanding.ordinary@{H1_2026_REPORT}",
            report_id=H1_2026_REPORT,
            report_type="half_year",
            period_end="2026-06-30",
            fiscal_period="H1 2026",
            value="1160",
            report_title="SAP Half-Year Report 2026",
            page=22,
            published_at=H1_2026_PUBLISHED,
        ),
        # Excluded unless income_statement is selected.
        "revenue_2024": provider_fact(
            metric_id="revenue",
            statement="income_statement",
            original_label="revenue",
            value="34000000000",
            endpoint="income-statement",
            **FY2024,
        ),
        # Excluded: quotes before and after the cutoff date.
        "market_before": market_value_fact(
            period_end="2026-11-25",
            report_id=None,
            published_at=None,
            retrieved_at="2026-11-25T16:00:00+00:00",
            response_digest="b" * 64,
            value="220000000000",
        ),
        "market_after": market_value_fact(
            period_end="2026-11-27",
            report_id=None,
            published_at=None,
            retrieved_at="2026-11-27T16:00:00+00:00",
            response_digest="c" * 64,
            value="225000000000",
        ),
        # Excluded: another issuer (undated so predecessor tests can check undated rows).
        "acme_cfo_2024": provider_fact(
            entity_id="ACME",
            **CASH,
            value="700",
            currency="USD",
            query=[["symbol", "ACME"]],
            period_start="2024-01-01",
            period_end="2024-12-31",
            fiscal_period="FY2024",
            report_type=None,
            **unbound,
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
            listing_id="ACME.US",
            entity_id="ACME",
            symbol="ACME",
            exchange="XNYS",
            session_timezone="America/New_York",
            trading_currency="USD",
            reporting_currency="USD",
            accounting_standard="us_gaap",
            latest_report_id=None,
        ),
    ]
    if order is not None:
        listings.reverse()
    return bundle(
        owner_id=owner_id,
        listings=listings,
        provider_facts=[fact for fact in chosen if fact.capture == "provider_api"],
        report_facts=[fact for fact in chosen if fact.capture == "issuer_report"],
    )


def evidence_slice(evidence=None, *, period="FY2024", period_end="2024-12-31", **changes):
    evidence = evidence or synthetic_bundle()
    fields = {
        "entity_id": "SAP",
        "listing_id": "SAP.DE",
        "grain": "fiscal_year",
        "fiscal_period": period,
        "period_end": period_end,
        "cutoff": evidence.cutoff_for("SAP.DE"),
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
PROVIDER_FLOWS_AND_ORDINARY_MARKET = (
    SliceTable(
        table_id="cash_flows",
        statements=("cash_flow",),
        captures=("provider_api",),
        metric_ids=("operating_cash_flow", "capital_expenditures"),
    ),
    SliceTable(table_id="market_value", statements=("market",), share_classes=("ordinary",)),
)


def resolve(evidence=None, tables=TABLES, **changes):
    evidence = evidence or synthetic_bundle()
    return resolve_slice(evidence, source(evidence, **changes), tables, schema_id=FIXTURE_SCHEMA)


def table_facts(snapshot):
    """Map each table to the names of the facts it holds."""
    names = {fact.fact_id: name for name, fact in facts().items()}
    return {table.table_id: sorted(names[row.record_id] for row in table.rows) for table in snapshot.tables}


def test_slice_keeps_annual_rows_to_the_target_end_and_the_cutoff_date_market_value():
    # Annual FY2024 keeps annual cash flows and balances up to 2024-12-31 (excluding FY2025's
    # comparative opening balance anchor) and exposes all listed share classes of SAP on cutoff date.
    assert table_facts(resolve()) == {
        "balances": ["cash_2024"],
        "cash_flows": sorted(KEPT_CASH),
        "market_value": ["market_preference", "market_today"],
    }


def test_comparative_opening_balance_anchor_enters_its_own_year_and_never_leaks_into_the_prior_year():
    fy2024 = resolve(period="FY2024", period_end="2024-12-31")
    fy2025 = resolve(period="FY2025", period_end="2025-12-31")
    assert table_facts(fy2024)["balances"] == ["cash_2024"]
    assert table_facts(fy2025)["balances"] == ["cash_2024", "opening_owc_from_2025"]
    (anchor,) = (row for row in input_rows(fy2025, "balances") if row.capture == "issuer_report")
    assert (anchor.observation_date, anchor.source_record_id, anchor.context.basis) == (
        date(2024, 12, 31), FY2025_REPORT, "balance",
    )


def test_a_later_target_admits_the_later_year_and_still_no_interim_rows_when_disabled():
    evidence = synthetic_bundle()
    snapshot = resolve(evidence, PROVIDER_FLOWS_AND_ORDINARY_MARKET, period="FY2025", period_end="2025-12-31")
    assert table_facts(snapshot) == {
        "cash_flows": ["capex_2024", "capex_2025", "cfo_2024", "cfo_2025"],
        "market_value": ["market_today"],
    }
    rows = input_rows(snapshot, "cash_flows")
    assert {row.context.frequency for row in rows} == {"annual"}
    assert all(row.context.period_end <= date(2025, 12, 31) for row in rows)


def test_include_interim_admits_interim_statement_rows_and_interim_anchors_with_truthful_frequency():
    interim_tables = (
        SliceTable(table_id="cash_flows", statements=("cash_flow",), include_interim=True),
        SliceTable(table_id="balances", statements=("balance_sheet",), include_interim=True),
    )
    fy2024 = resolve(tables=interim_tables, period="FY2024", period_end="2024-12-31")
    assert table_facts(fy2024) == {
        "balances": ["cash_2024", "cash_h1_2024"],
        "cash_flows": ["anchor_h1_2024", "capex_2024", "cfo_2024", "cfo_h1_2024", "cfo_q3_2024", "lease_2024"],
    }
    by_id = {row.record_id: row for table in fy2024.tables for row in table.rows}
    named = facts()
    assert by_id[named["cfo_q3_2024"].fact_id].context.frequency == "quarterly"
    assert by_id[named["cfo_h1_2024"].fact_id].context.frequency == "half_year"
    assert by_id[named["cash_h1_2024"].fact_id].context.frequency == "half_year"
    assert by_id[named["anchor_h1_2024"].fact_id].context.frequency == "half_year"
    assert by_id[named["cfo_2024"].fact_id].context.frequency == "annual"
    assert by_id[named["lease_2024"].fact_id].context.frequency == "annual"
    assert dict(fy2024.provenance.query)["statement_rows"] == "annual and interim rows at or before period_end"
    assert dict(fy2024.provenance.query)["table.cash_flows"].endswith("; interim=included")

    # Later interim row (Q1 2025) stayed out of FY2024 and enters FY2025 with include_interim=True.
    fy2025 = resolve(tables=interim_tables, period="FY2025", period_end="2025-12-31")
    assert "cfo_q1_2025" in table_facts(fy2025)["cash_flows"]
    assert "opening_owc_from_2025" in table_facts(fy2025)["balances"]

    # A quarterly balance dated on a fiscal year end stays excluded when include_interim=False
    # and enters with frequency="quarterly" when include_interim=True.
    q4_balance = provider_fact(
        metric_id="deferred_revenue", statement="balance_sheet", original_label="deferredRevenue",
        value="1200000000", quantity="stock", period_kind="balance_date", period_start=None,
        period_end="2024-12-31", fiscal_period="Q4 2024", endpoint="balance-sheet-statement",
        report_id="quarterly.2024-12-31", report_type="quarterly", published_at=None,
    )
    base = synthetic_bundle()
    with_q4 = type(base).model_validate(
        base.model_dump() | {"provider_facts": [*base.model_dump()["provider_facts"], q4_balance.model_dump()]}
    )
    annual_ids = {row.record_id for row in input_rows(resolve(with_q4), "balances")}
    assert q4_balance.fact_id not in annual_ids
    interim_rows = {row.record_id: row for row in input_rows(resolve(with_q4, tables=interim_tables), "balances")}
    assert q4_balance.fact_id in interim_rows
    assert interim_rows[q4_balance.fact_id].context.frequency == "quarterly"


def test_only_named_tables_captures_metrics_prefixes_and_share_classes_reach_the_child():
    snapshot = resolve(tables=PROVIDER_FLOWS_AND_ORDINARY_MARKET)
    assert [table.table_id for table in snapshot.tables] == ["cash_flows", "market_value"]
    assert table_facts(snapshot) == {"cash_flows": ["capex_2024", "cfo_2024"], "market_value": ["market_today"]}

    reports_only = (SliceTable(table_id="anchors", statements=("cash_flow",), captures=("issuer_report",)),)
    assert table_facts(resolve(tables=reports_only)) == {"anchors": ["lease_2024"]}

    prefixed = (
        SliceTable(
            table_id="share_counts",
            statements=("supplementary",),
            captures=("issuer_report",),
            metric_prefixes=("shares_outstanding.",),
        ),
        SliceTable(
            table_id="rounding",
            statements=("supplementary",),
            captures=("issuer_report",),
            metric_prefixes=("rounding_unit@",),
        ),
    )
    check_plan(prefixed)
    assert table_facts(resolve(tables=prefixed)) == {
        "rounding": ["rounding_2024"],
        "share_counts": ["shares_ordinary_2024"],
    }

    pref_market = (SliceTable(table_id="market_value", statements=("market",), share_classes=("preference",)),)
    assert table_facts(resolve(tables=pref_market)) == {"market_value": ["market_preference"]}


def test_a_market_value_away_from_the_cutoff_date_is_not_the_slices_market_value():
    # Without a quote on the cutoff date the market table is empty; the stale and the later
    # quote never stand in for it, so the method withholds instead of pricing on another day.
    snapshot = resolve(synthetic_bundle(omit=("market_today", "market_preference")))
    assert table_facts(snapshot)["market_value"] == []


def test_a_cutoff_date_slice_excludes_statement_and_monetary_anchors_and_admits_share_counts():
    tables = (
        *TABLES,
        SliceTable(
            table_id="share_counts_annual",
            statements=("supplementary",),
            captures=("issuer_report",),
            metric_prefixes=("shares_outstanding.",),
        ),
    )
    snapshot = resolve(tables=tables, grain="cutoff_date", period=None, period_end=None)
    assert table_facts(snapshot) == {
        "balances": [],
        "cash_flows": [],
        "market_value": ["market_preference", "market_today"],
        "share_counts_annual": ["shares_ordinary_2024", "shares_ordinary_2025"],
    }

    # With include_interim=True, interim share counts up to observation_date enter too,
    # while a future report ending after observation_date or a balance dated after
    # observation_date is still excluded (decision 84).
    future_shares = share_count_fact(
        metric_id="shares_outstanding.ordinary@annual.2026-12-31",
        report_id="annual.2026-12-31",
        period_end="2026-12-31",
        fiscal_period="FY2026",
        value="1150",
        published_at=None,
    )
    post_cutoff_balance = share_count_fact(
        metric_id="shares_outstanding.preference@annual.2025-12-31",
        report_id="annual.2025-12-31",
        share_class="preference",
        period_end="2026-12-01",
        fiscal_period="FY2025",
        value="50",
        published_at=FY2025_PUBLISHED,
    )
    base = synthetic_bundle()
    with_future = type(base).model_validate(
        base.model_dump() | {
            "report_facts": [
                *base.model_dump()["report_facts"],
                future_shares.model_dump(),
                post_cutoff_balance.model_dump(),
            ],
        }
    )
    interim_counts = (
        SliceTable(
            table_id="share_counts",
            statements=("supplementary",),
            captures=("issuer_report",),
            metric_prefixes=("shares_outstanding.",),
            include_interim=True,
        ),
        SliceTable(table_id="market_value", statements=("market",)),
    )
    cutoff_snap = resolve(with_future, tables=interim_counts, grain="cutoff_date", period=None, period_end=None)
    assert table_facts(cutoff_snap)["share_counts"] == [
        "shares_h1_2026", "shares_ordinary_2024", "shares_ordinary_2025",
    ]
    returned_ids = {row.record_id for row in input_rows(cutoff_snap, "share_counts")}
    assert future_shares.fact_id not in returned_ids
    assert post_cutoff_balance.fact_id not in returned_ids


def test_rows_keep_their_capture_context_and_citations():
    tables = (
        *TABLES,
        SliceTable(table_id="supplementary", statements=("supplementary",), captures=("issuer_report",)),
    )
    snapshot = resolve(tables=tables)
    by_id = {row.record_id: row for table in snapshot.tables for row in table.rows}
    named = facts()
    lease, cfo, market, shares, rounding = (
        by_id[named[name].fact_id]
        for name in ("lease_2024", "cfo_2024", "market_today", "shares_ordinary_2024", "rounding_2024")
    )
    assert (lease.capture, lease.category, lease.source_record_id) == ("issuer_report", "raw", FY2024_REPORT)
    assert (lease.context.basis, lease.context.frequency, lease.context.scale) == ("flow", "annual", 6)
    assert lease.transformations == (
        Transformation(
            transformation_id="issuer_report_citation",
            version="1",
            description="report=SAP Integrated Report 2024; page=168",
        ),
    )
    assert (shares.capture, shares.category, shares.source_record_id) == ("issuer_report", "raw", FY2024_REPORT)
    assert (shares.context.unit, shares.context.basis, shares.context.frequency) == ("shares", "balance", "annual")
    assert shares.transformations == (
        Transformation(
            transformation_id="issuer_report_citation",
            version="1",
            description="report=SAP Integrated Report 2024; page=214",
        ),
    )
    assert (rounding.capture, rounding.category, rounding.source_record_id) == ("issuer_report", "raw", FY2024_REPORT)
    assert (rounding.context.basis, rounding.context.quantity, rounding.context.frequency) == (
        None, "unknown", "annual",
    )
    assert rounding.transformations == ()

    assert (cfo.capture, cfo.category, cfo.source_record_id) == ("provider_api", "provider", FY2024_REPORT)
    assert market.source_record_id == named["market_today"].report_id
    assert cfo.published_at == FY2024_PUBLISHED
    assert market.published_at == QUOTE_PUBLISHED
    assert cfo.value == named["cfo_2024"].value and lease.value == named["lease_2024"].value
    assert cfo.context.scale == 0 and cfo.context.consolidation_scope == "issuer_consolidated"
    assert cfo.context.accounting_standard == "ifrs" and market.context.accounting_standard is None
    assert (market.observation_date, market.context.quantity) == (date(2026, 11, 26), "stock")


def test_an_undated_fact_stays_inspectable_but_undated():
    # Eligibility is the installed rule's decision in the child: an undated row is ineligible.
    evidence = synthetic_bundle()
    undated = provider_fact(
        **CASH, value="1", period_start="2023-01-01", period_end="2023-12-31",
        fiscal_period="FY2023", report_id=None, report_type="annual", published_at=None,
    )
    evidence = evidence.model_copy(update={"provider_facts": (*evidence.provider_facts, undated)})
    snapshot = resolve(type(evidence).model_validate(evidence.model_dump()))
    (row,) = (row for row in input_rows(snapshot, "cash_flows") if row.record_id == undated.fact_id)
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
    query = dict(resolve(tables=PROVIDER_FLOWS_AND_ORDINARY_MARKET).provenance.query)
    assert query == {
        "entity_id": "SAP",
        "listing_id": "SAP.DE",
        "grain": "fiscal_year",
        "fiscal_period": "FY2024",
        "period_end": "2024-12-31",
        "observation_date": "2026-11-26",
        "statement_rows": "annual rows at or before period_end",
        "market_rows": "the issuer's listed share classes on observation_date",
        "table.cash_flows": "statements=cash_flow; captures=provider_api; "
                            "metrics=capital_expenditures,operating_cash_flow",
        "table.market_value": "statements=market; captures=issuer_report,provider_api; "
                              "metrics=all; share_classes=ordinary",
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


def test_two_captures_or_two_share_classes_sharing_a_table_key_are_refused():
    evidence = synthetic_bundle()
    duplicate_key_provider = provider_fact(
        metric_id=f"lease_principal@{FY2024_REPORT}", original_label="leasePrincipal",
        value="-350000000", **FY2024,
    )
    both_captures = type(evidence).model_validate(
        evidence.model_dump() | {
            "provider_facts": [*evidence.model_dump()["provider_facts"], duplicate_key_provider.model_dump()]
        }
    )
    with pytest.raises(SliceUnavailable, match="cash_flows"):
        resolve(both_captures)
    provider_only = (SliceTable(table_id="cash_flows", statements=("cash_flow",), captures=("provider_api",)),)
    assert len(input_rows(resolve(both_captures, provider_only), "cash_flows")) == 3

    # Two listed share classes sharing the same market metric_id and publication date collide unless narrowed.
    duplicate_market = market_value_fact(
        share_class="preference", value="1000000000", query=[["symbol", "SAPP.DE"]],
        response_digest="e" * 64, report_id="quote.sap-pref-cap-2026-11-26",
    )
    both_classes = type(evidence).model_validate(
        evidence.model_dump() | {
            "provider_facts": [*evidence.model_dump()["provider_facts"], duplicate_market.model_dump()]
        }
    )
    with pytest.raises(SliceUnavailable, match="market_value"):
        resolve(both_classes)
    narrowed = (SliceTable(table_id="market_value", statements=("market",), share_classes=("ordinary",)),)
    assert table_facts(resolve(both_classes, narrowed)) == {"market_value": ["market_today"]}


@pytest.mark.parametrize(
    "fields",
    [
        {"table_id": "mixed", "statements": ("cash_flow", "market")},
        {"table_id": "market_interim", "statements": ("market",), "include_interim": True},
        {"table_id": "twice", "statements": ("cash_flow", "cash_flow")},
        {"table_id": "none", "statements": ("cash_flow",), "captures": ()},
        {"table_id": "metric", "statements": ("cash_flow",), "metric_ids": ("a", "a")},
        {"table_id": "prefix", "statements": ("cash_flow",), "metric_prefixes": ("a.", "a.")},
        {"table_id": "both", "statements": ("cash_flow",), "metric_ids": ("a",), "metric_prefixes": ("a.",)},
        {"table_id": "seg_mismatch", "statements": ("cash_flow",), "perimeters": ("issuer_consolidated",),
         "segment_ids": ("cloud",)},
    ],
    ids=["market-with-statements", "market-with-interim", "duplicate-statement", "no-capture",
         "duplicate-metric", "duplicate-prefix", "metrics-and-prefixes", "segment-excluded-by-perimeter"],
)
def test_a_table_selection_is_unambiguous(fields):
    with pytest.raises(ValueError):
        SliceTable(**fields)


@pytest.mark.parametrize("capture", ["reviewed_filing", "analyst_projection"])
def test_a_slice_table_selects_only_captures_a_bundle_can_hold(capture):
    # A frozen `equity_evidence@2` bundle holds `provider_api` and `issuer_report` captures only.
    assert get_args(BundleCapture) == ("provider_api", "issuer_report")
    assert set(get_args(BundleCapture)) < set(get_args(Capture))
    evidence = synthetic_bundle()
    assert {fact.capture for fact in (*evidence.provider_facts, *evidence.report_facts)} == set(get_args(BundleCapture))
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
        resolve(period="H1 2024", period_end="2024-06-30")


def balance(period_end, value, **changes):
    return provider_fact(
        metric_id="cash_and_equivalents", statement="balance_sheet", original_label="cashAndCashEquivalents",
        value=value, quantity="stock", period_kind="balance_date", period_start=None, period_end=period_end,
        fiscal_period=None, endpoint="balance-sheet-statement", report_id=None, report_type=None,
        published_at=None, provider_filing_date=None, provider_accepted_date=None, **changes,
    )


def test_the_listings_fiscal_year_end_admits_a_balance_only_slice():
    year_end, interim = balance("2025-12-31", "8000000000"), balance("2025-06-30", "7500000000")
    evidence = bundle(provider_facts=[year_end, interim, market_value_fact()], report_facts=[])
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
        ((SliceTable(table_id="p_wide", statements=("supplementary",), metric_prefixes=("shares_",)),
          SliceTable(table_id="p_narrow", statements=("supplementary",), metric_prefixes=("shares_outstanding.",))),
         "same bundle rows"),
        ((SliceTable(table_id="by_id", statements=("supplementary",),
                     metric_ids=(f"shares_outstanding.ordinary@{FY2024_REPORT}",)),
          SliceTable(table_id="by_prefix", statements=("supplementary",), metric_prefixes=("shares_outstanding.",))),
         "same bundle rows"),
        ((SliceTable(table_id="by_prefix", statements=("supplementary",), metric_prefixes=("shares_outstanding.",)),
          SliceTable(table_id="by_id", statements=("supplementary",),
                     metric_ids=(f"shares_outstanding.ordinary@{FY2024_REPORT}",))),
         "same bundle rows"),
        ((SliceTable(table_id="wide", statements=("cash_flow",), metric_ids=tuple(f"m{index:03d}" + "x" * 60
                                                                              for index in range(64))),),
         "described"),
        ((), "1 to 64"),
        ((TABLES[0], TABLES[0]), "1 to 64"),
    ],
    ids=["shared-statement", "two-market-tables", "overlapping-prefixes", "id-overlapping-prefix",
         "prefix-overlapping-id", "long-description", "empty", "duplicate"],
)
def test_a_plan_that_could_not_form_a_snapshot_is_refused_when_bound(tables, reason):
    with pytest.raises(ValueError, match=reason):
        check_plan(tables)


def test_disjoint_captures_metrics_and_prefixes_keep_tables_of_one_statement_apart():
    check_plan((
        SliceTable(table_id="provided", statements=("cash_flow",), captures=("provider_api",)),
        SliceTable(table_id="anchored", statements=("cash_flow",), captures=("issuer_report",)),
        SliceTable(table_id="capex", statements=("balance_sheet",), metric_ids=("capital_expenditures",)),
        SliceTable(table_id="cash", statements=("balance_sheet",), metric_ids=("cash_and_equivalents",)),
        SliceTable(table_id="shares", statements=("supplementary",), metric_prefixes=("shares_outstanding.",)),
        SliceTable(table_id="rounding", statements=("supplementary",), metric_prefixes=("rounding_unit@",)),
        SliceTable(table_id="exact_other", statements=("supplementary",), metric_ids=("other_metric",)),
        SliceTable(table_id="parents", predecessors=True, nullable=True),
    ))


def test_a_table_without_statements_must_receive_predecessor_rows():
    with pytest.raises(ValueError, match="predecessor"):
        SliceTable(table_id="empty")
    assert SliceTable(table_id="parents", predecessors=True).describe().endswith("predecessors=required")
    assert SliceTable(table_id="parents", predecessors=True, nullable=True).describe().endswith("predecessors=nullable")
    assert "predecessors" not in TABLES[0].describe()


def test_a_service_without_a_predecessor_resolver_refuses_references_by_name():
    class Store:
        def load(self, bundle_id, principal):
            return evidence

    evidence = synthetic_bundle()
    with_parent = ResolvedSource(bundle_id=evidence.bundle_id, slice=evidence_slice(evidence),
                                 predecessors=(predecessor_reference(),))
    with pytest.raises(SliceUnavailable, match="resolves no predecessor references"):
        resolve_owned_slice(Store(), None, with_parent, TABLES, schema_id=FIXTURE_SCHEMA)
