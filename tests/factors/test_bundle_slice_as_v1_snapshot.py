"""A bundle slice becomes the v1 snapshot the installed FCF yield reads (requirements 4.1, 4.5).

The installed `issuer_fcf_yield@1` reads v1 snapshots only, and its rules, reference
and v1 contracts stay untouched. An analysis therefore emits its slice as an ordinary
v1 snapshot (design, "Installed v1 methods inside an analysis"): origin
`service_acquired` on the bundle's acquisition identity, the slice cutoff, and the
slice restriction recorded in the provenance query, so the run can later be admitted
as a verified v1 parent. The slice is the v2 slice, row for row: annual rows to the
target period end and the listing's market value on the cutoff date, nothing else.

The capex row states its sign convention in `context.basis`, derived from the
captured layout sign: a line the layout adds is printed negative for an outflow
(`cash_outflow_negative`); a line the layout deducts is printed positive
(`spending_positive`). The installed method compares that evidence with the
`capex_sign` assumption and withholds on a mismatch.

A table chooses between two captures of one line from one filing by perimeter,
segment or share class (SAP presents continuing operations beside the consolidated
total around its Qualtrics disposal); a pair the selection still leaves ambiguous is
refused rather than resolved by dropping one.
"""

import json
import random
from datetime import date
from decimal import Context, Decimal, localcontext

import pytest
from qopenbb_data.modeling.contracts.inputs import AssumptionSet, InputSnapshot, Observation
from qopenbb_data.modeling.models.factors.fcf_yield import FcfYieldModel, resolve_fcf_inputs
from qopenbb_data.modeling.models.factors.method_inputs import input_rows
from qopenbb_data.modeling.service.evidence_resolver import SLICE_FIELDS, SliceUnavailable, check_plan, slice_restriction
from qopenbb_data.modeling.service.evidence_slice_tables import SliceTable
from qopenbb_data.modeling.service.evidence_v1_snapshot import resolve_v1_slice
from qopenbb_data.modeling.service.execution_worker import _validate_inputs
from qopenbb_data.modeling.service.resolved_orchestrator import installed_slice_tables
from test_equity_evidence_contracts import SAP_20F, filing_fact, provider_fact
from test_evidence_slice_resolution import FY2024, facts, source, synthetic_bundle

YIELD = ("issuer_fcf_yield", "1")
SCHEMA = "issuer_fcf_yield.inputs"
FY2025 = {"period": "FY2025", "period_end": "2025-12-31"}
CAPEX_FY2025 = {"period_start": "2025-01-01", "period_end": "2025-12-31", "fiscal_period": "FY2025"}


def plan():
    return installed_slice_tables()[YIELD]


def with_facts(evidence, *extra):
    """The bundle with extra facts, revalidated as a frozen bundle would be."""
    document = evidence.model_dump()
    for fact in extra:
        key = "filing_facts" if fact.capture == "reviewed_filing" else "provider_facts"
        document[key] = [*document[key], fact.model_dump()]
    return type(evidence).model_validate(document)


def emit(evidence=None, tables=None, **changes):
    evidence = evidence or synthetic_bundle()
    return resolve_v1_slice(evidence, source(evidence, **(FY2025 | changes)), tables or plan(), schema_id=SCHEMA)


def names(snapshot):
    named = {fact.fact_id: name for name, fact in facts().items()}
    return {table.table_id: sorted(named.get(row.record_id, row.record_id) for row in table.rows)
            for table in snapshot.tables}


def capex_sign(value="cash_outflow_negative"):
    return AssumptionSet.model_validate({
        "version": "1", "effective_date": "2026-11-26",
        "assumptions": [{"assumption_id": "capex_sign", "value_type": "text", "value": value,
                         "origin": "method_default", "rationale": "Cash-flow statement prints outflows negative"}],
    })


# --- The installed plan and the emitted rows ----------------------------------------------


def test_the_yield_plan_reads_consolidated_cash_flow_lines_and_the_market_value():
    cash, market = plan()
    assert (cash.table_id, cash.statements, cash.metric_ids) == (
        "cash_flows", ("cash_flow",), ("operating_cash_flow", "capital_expenditures"),
    )
    assert cash.perimeters == ("issuer_consolidated",) and market.perimeters == ("issuer_consolidated",)
    assert (market.table_id, market.statements) == ("market_value", ("market",))
    check_plan(plan())


def test_the_v1_snapshot_holds_annual_rows_to_the_target_end_and_the_cutoff_date_market_value():
    quarter_capex = provider_fact(period_kind="interim_standalone", period_start="2025-07-01",
                                  period_end="2025-09-30", fiscal_period="Q3 2025", value="-180000000",
                                  filing_id=None, provider_filing_date=None, provider_accepted_date=None)
    snapshot = emit(with_facts(synthetic_bundle(), quarter_capex))
    assert type(snapshot) is InputSnapshot and snapshot.schema_version == "1"
    assert all(type(row) is Observation for table in snapshot.tables for row in table.rows)
    assert names(snapshot) == {
        "cash_flows": ["capex_2024", "capex_2025", "cfo_2024", "cfo_2025"],
        "market_value": ["market_today"],
    }
    cash = input_rows(snapshot, "cash_flows")
    assert {row.context.frequency for row in cash} == {"annual"}
    assert quarter_capex.fact_id not in {row.record_id for row in cash}
    assert all(row.context.period_end <= date(2025, 12, 31) for row in cash)
    # An earlier target end keeps the later fiscal year out.
    assert names(emit(**{"period": "FY2024", "period_end": "2024-12-31"}))["cash_flows"] == ["capex_2024", "cfo_2024"]


def test_the_capex_row_states_the_sign_convention_of_its_printed_layout():
    snapshot = emit()
    by_metric = {row.record_id: row for row in input_rows(snapshot, "cash_flows")}
    named = facts()
    assert by_metric[named["capex_2025"].fact_id].context.basis == "cash_outflow_negative"
    assert by_metric[named["cfo_2025"].fact_id].context.basis is None
    assert input_rows(snapshot, "market_value")[0].context.basis is None
    deducted = synthetic_bundle(omit=("capex_2025",))
    deducted = with_facts(deducted, provider_fact(value="739000000", sign="subtractive"))
    (capex,) = (row for row in input_rows(emit(deducted), "cash_flows")
                if row.metric_id == "capital_expenditures" and row.observation_date == date(2025, 12, 31))
    assert capex.context.basis == "spending_positive"


def test_the_installed_worker_and_selector_accept_the_snapshot_unchanged():
    snapshot = emit()
    validated, _ = _validate_inputs(FcfYieldModel(), json.loads(snapshot.model_dump_json()),
                                    capex_sign().model_dump(mode="json"))
    assert validated == snapshot
    cutoff, flows, market = resolve_fcf_inputs(snapshot, capex_sign())
    named = facts()
    assert [row.record_id for row in flows.rows] == [named["cfo_2025"].fact_id, named["capex_2025"].fact_id]
    assert market.record_id == named["market_today"].fact_id
    with localcontext(Context(prec=50)):
        expected = 100 * (Decimal(9156000000) - Decimal(739000000)) / Decimal(222345903252)
    assert round(expected, 7) == Decimal("3.7855431")


# --- Identity of the emitted snapshot -----------------------------------------------------


def test_the_snapshot_is_service_acquired_on_the_bundle_acquisition_at_the_slice_cutoff():
    evidence = synthetic_bundle()
    part = source(evidence, **FY2025).slice
    snapshot = emit(evidence)
    provenance = snapshot.provenance
    assert (provenance.origin, provenance.acquisition_id) == ("service_acquired", evidence.acquisition_id)
    assert provenance.retrieved_at == evidence.frozen_at
    assert snapshot.cutoff == part.cutoff == evidence.cutoff_for("SAP.DE")
    query = dict(provenance.query)
    assert {name: value for name, value in query.items() if name in SLICE_FIELDS} == dict(slice_restriction(part))
    assert tuple(provenance.query[:len(slice_restriction(part))]) == slice_restriction(part)
    assert query["bundle_id"] == evidence.bundle_id
    assert query["table.cash_flows"].endswith("; perimeters=issuer_consolidated")


def test_bundle_order_changes_neither_the_v1_snapshot_bytes_nor_its_fingerprint():
    reference = emit()
    order = list(facts())
    for seed in range(3):
        random.Random(seed).shuffle(order)
        snapshot = emit(synthetic_bundle(order=order))
        assert snapshot.model_dump_json() == reference.model_dump_json()
        assert snapshot.fingerprint() == reference.fingerprint()


# --- Choosing between captures of one line ------------------------------------------------


def continuing_capex():
    return filing_fact(value="-700", perimeter="continuing_operations", **CAPEX_FY2025)


def test_a_perimeter_selects_the_consolidated_line_beside_a_continuing_operations_capture():
    evidence = with_facts(synthetic_bundle(), continuing_capex())
    unselected = (SliceTable(table_id="cash_flows", statements=("cash_flow",),
                             metric_ids=("operating_cash_flow", "capital_expenditures")), plan()[1])
    with pytest.raises(SliceUnavailable, match="cash_flows"):
        emit(evidence, unselected)
    assert names(emit(evidence))["cash_flows"] == ["capex_2024", "capex_2025", "cfo_2024", "cfo_2025"]
    continuing = (SliceTable(table_id="cash_flows", statements=("cash_flow",),
                             metric_ids=("capital_expenditures",), perimeters=("continuing_operations",)),)
    assert names(emit(evidence, continuing))["cash_flows"] == [continuing_capex().fact_id]


def test_the_same_perimeter_captured_twice_is_still_refused():
    # A provider row and a reviewed filing line of one consolidated line: the issuer mapping decides, not the slice.
    evidence = with_facts(synthetic_bundle(), filing_fact(**CAPEX_FY2025))
    with pytest.raises(SliceUnavailable, match="cash_flows"):
        emit(evidence)


def segment_capex(segment, value):
    return filing_fact(value=value, perimeter="segment", segment_id=segment, original_label=f"Capex {segment}",
                       **CAPEX_FY2025)


def test_a_segment_is_selected_by_its_identity_and_two_segments_without_one_are_refused():
    evidence = with_facts(synthetic_bundle(), segment_capex("cloud", "-400"), segment_capex("apps", "-100"))
    assert names(emit(evidence))["cash_flows"] == ["capex_2024", "capex_2025", "cfo_2024", "cfo_2025"]
    cloud = (SliceTable(table_id="segment_capex", statements=("cash_flow",), metric_ids=("capital_expenditures",),
                        perimeters=("segment",), segment_ids=("cloud",)),)
    assert names(emit(evidence, cloud))["segment_capex"] == [segment_capex("cloud", "-400").fact_id]
    either = (cloud[0].model_copy(update={"segment_ids": None}),)
    with pytest.raises(SliceUnavailable, match="segment_capex"):
        emit(evidence, either)


def share_count(share_class, value):
    return filing_fact(metric_id="shares_outstanding", statement="note", section_reference="Note 21",
                       original_label="Number of shares outstanding", unit="shares", currency=None, scale=3,
                       quantity="stock", period_kind="balance_date", period_start=None, period_end="2025-12-31",
                       share_class=share_class, value=value)


def test_a_share_class_is_selected_and_the_other_class_market_value_is_never_the_listings():
    evidence = with_facts(synthetic_bundle(), share_count("ordinary", "1166000"), share_count("preference", "1000"))
    ordinary = (SliceTable(table_id="shares", statements=("note",), share_classes=("ordinary",)), plan()[1])
    snapshot = emit(evidence, ordinary)
    assert names(snapshot) == {"market_value": ["market_today"], "shares": [share_count("ordinary", "1").fact_id]}
    with pytest.raises(SliceUnavailable, match="shares"):
        emit(evidence, (SliceTable(table_id="shares", statements=("note",)),))
    # The preference listing's quote on the cutoff date never prices the ordinary listing.
    (market,) = input_rows(snapshot, "market_value")
    assert market.value == Decimal("222345903252")
    assert facts()["market_preference"].fact_id not in {row.record_id for table in snapshot.tables for row in table.rows}


def test_a_selection_must_be_coherent_and_only_overlapping_selections_conflict():
    with pytest.raises(ValueError, match="segment"):
        SliceTable(table_id="t", statements=("cash_flow",), perimeters=("issuer_consolidated",), segment_ids=("cloud",))
    with pytest.raises(ValueError):
        SliceTable(table_id="t", statements=("cash_flow",), perimeters=("segment", "segment"))
    consolidated = SliceTable(table_id="a", statements=("cash_flow",), perimeters=("issuer_consolidated",))
    continuing = SliceTable(table_id="b", statements=("cash_flow",), perimeters=("continuing_operations",))
    check_plan((consolidated, continuing))
    with pytest.raises(ValueError, match="same bundle rows"):
        check_plan((consolidated, continuing.model_copy(update={"perimeters": None})))
    # A table without a selector describes itself exactly as before, so earlier runs keep their provenance.
    assert SliceTable(table_id="c", statements=("cash_flow",)).describe() == (
        "statements=cash_flow; captures=provider_api,reviewed_filing; metrics=all"
    )
    described = SliceTable(table_id="d", statements=("note",), perimeters=("segment",), segment_ids=("cloud",),
                           share_classes=("ordinary",)).describe()
    assert described.endswith("; perimeters=segment; segments=cloud; share_classes=ordinary")


def test_an_undated_filing_reaches_the_snapshot_undated_and_the_installed_rule_refuses_it():
    # The retained Apple case: without a receipt the row stays inspectable but is ineligible.
    undated = {"filing_id": None, "provider_filing_date": None, "provider_accepted_date": None}
    evidence = synthetic_bundle(omit=("cfo_2024", "capex_2024", "cfo_2025", "capex_2025"))
    evidence = with_facts(evidence, provider_fact(**undated),
                          provider_fact(metric_id="operating_cash_flow", original_label="operatingCashFlow",
                                        value="9156000000", **undated))
    snapshot = emit(evidence)
    assert {row.published_at for row in input_rows(snapshot, "cash_flows")} == {None}
    with pytest.raises(ValueError, match="unknown historical availability"):
        resolve_fcf_inputs(snapshot, capex_sign())


def test_fy2024_rows_keep_their_own_filing():
    rows = input_rows(emit(**{"period": "FY2024", "period_end": "2024-12-31"}), "cash_flows")
    assert {row.source_record_id for row in rows} == {FY2024["filing_id"]}
    assert SAP_20F not in {row.source_record_id for row in rows}
