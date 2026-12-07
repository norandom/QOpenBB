"""v2 resolved inputs: snapshot rows by capture, predecessor references and the one-source request."""

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import get_args

import pytest
from pydantic import ValidationError
from qopenbb_data.modeling.contracts import (
    EvaluationCutoff,
    InputSnapshot,
    Observation,
    ObservationTable,
    SourceProvenance,
)
from qopenbb_data.modeling.contracts.v2 import (
    Capture,
    EvaluationRequestV2,
    EvidenceSlice,
    InputSnapshotV2,
    ObservationTableV2,
    ObservationV2,
    PredecessorReference,
    ResolvedProvenance,
    ResolvedSource,
)

FINGERPRINT = "a" * 64
OTHER_FINGERPRINT = "b" * 64
DECISION_AT = datetime(2026, 12, 3, 22, 0, tzinfo=UTC)


def cutoff(**changes):
    fields = {
        "observation_date": date(2026, 12, 3),
        "decision_at": DECISION_AT,
        "evaluated_at": datetime(2026, 12, 3, 22, 5, tzinfo=UTC),
        "session_timezone": "Europe/Berlin",
    }
    return EvaluationCutoff(**(fields | changes))


def provider_row(**changes):
    fields = {
        "record_id": "sap-fy2025-cfo",
        "entity_id": "SAP.DE",
        "metric_id": "cash_from_operations",
        "observation_date": date(2025, 12, 31),
        "context": {
            "unit": "money", "currency": "EUR", "scale": 6, "quantity": "flow",
            "period_start": date(2025, 1, 1), "period_end": date(2025, 12, 31),
            "fiscal_period": "FY2025", "frequency": "annual",
        },
        "value": Decimal("9156"),
        "category": "provider",
        "capture": "provider_api",
        "published_at": datetime(2026, 2, 24, 7, 0, tzinfo=UTC),
        "source_record_id": "fmp-cash-flow-2025",
    }
    return ObservationV2(**(fields | changes))


def filing_row(**changes):
    fields = {
        "record_id": "sap-fy2025-lease-liability",
        "metric_id": "operating_lease_liabilities",
        "context": {"unit": "money", "currency": "EUR", "scale": 6, "quantity": "stock"},
        "value": Decimal("1873"),
        "category": "raw",
        "capture": "reviewed_filing",
        "source_record_id": "sap-annual-report-2025-p212",
    }
    return provider_row(**(fields | changes))


def predecessor_row(**changes):
    fields = {
        "record_id": "pred-sap-fcf-yield",
        "metric_id": "issuer_fcf_yield.fcf_yield",
        "observation_date": date(2026, 12, 3),
        "context": {"unit": "percent", "quantity": "rate"},
        "value": Decimal("3.7855431"),
        "category": "house_verified",
        "capture": None,
        "source_record_id": FINGERPRINT,
    }
    return provider_row(**(fields | changes))


def table(table_id, *rows, nullable=False):
    return ObservationTableV2(
        table_id=table_id,
        grain="one row per issuer, metric and period",
        keys=("entity_id", "metric_id", "observation_date"),
        nullable=nullable,
        rows=rows,
    )


def provenance(**changes):
    fields = {
        "origin": "service_resolved", "source": "equity-analysis-bundle",
        "query": (("listing", "SAP.DE"),), "retrieved_at": DECISION_AT,
        "bundle_id": "bundle-sap-2026-12-03",
    }
    return ResolvedProvenance(**(fields | changes))


def snapshot(*tables, **changes):
    fields = {
        "schema_id": "issuer_statements",
        "provenance": provenance(),
        "tables": tables or (
            table("statements", provider_row(), filing_row()),
            table("yields", predecessor_row()),
        ),
        "cutoff": cutoff(),
    }
    return InputSnapshotV2(**(fields | changes))


def evidence_slice(**changes):
    fields = {
        "entity_id": "SAP.DE", "listing_id": "XETRA:SAP", "grain": "fiscal_year",
        "fiscal_period": "FY2025", "period_end": date(2025, 12, 31), "cutoff": cutoff(),
    }
    return EvidenceSlice(**(fields | changes))


def reference(**changes):
    fields = {
        "input_id": "yields",
        "model_id": "issuer_fcf_yield",
        "method_version": "1",
        "output_id": "fcf_yield",
        "parent_slice": evidence_slice(),
        "run_id": "run-0001",
        "output_fingerprint": FINGERPRINT,
    }
    return PredecessorReference(**(fields | changes))


def peer_reference(entity_id, listing_id, **changes):
    us_cutoff = cutoff(session_timezone="America/New_York", observation_date=date(2026, 12, 3))
    parent = evidence_slice(entity_id=entity_id, listing_id=listing_id, cutoff=us_cutoff)
    return reference(parent_slice=parent, **changes)


def benchmark_source(*predecessors):
    subject = evidence_slice(grain="cutoff_date", fiscal_period=None, period_end=None)
    return resolved(slice=subject, predecessors=predecessors)


def resolved(**changes):
    fields = {"bundle_id": "bundle-sap-2026-12-03", "slice": evidence_slice(), "predecessors": (reference(),)}
    return ResolvedSource(**(fields | changes))


def request(**changes):
    fields = {
        "model_id": "issuer_performance",
        "method_version": "1",
        "assumptions": {"version": "base-2026-12", "effective_date": date(2026, 12, 3)},
        "resolved": resolved(),
    }
    return fields | changes


def test_v2_snapshot_round_trips_every_capture_and_a_withheld_parent():
    withheld = predecessor_row(
        record_id="pred-peer-yield", entity_id="ORCL", value=None,
        source_record_id=OTHER_FINGERPRINT, withheld_reason="Market value lacks publication evidence",
    )
    original = snapshot(
        table("statements", provider_row(), filing_row()),
        table("yields", predecessor_row(), withheld, nullable=True),
    )
    encoded = original.model_dump_json()
    restored = InputSnapshotV2.model_validate_json(encoded)
    assert restored == original
    assert restored.fingerprint() == original.fingerprint()
    assert restored.schema_version == "2"
    assert restored.provenance.origin == "service_resolved"
    assert restored.provenance.bundle_id == "bundle-sap-2026-12-03"
    captures = [(row.category, row.capture) for item in restored.tables for row in item.rows]
    assert captures == [
        ("provider", "provider_api"), ("raw", "reviewed_filing"),
        ("house_verified", None), ("house_verified", None),
    ]
    with pytest.raises(ValidationError):
        restored.tables[0].rows[0].capture = "reviewed_filing"


def test_v2_snapshot_is_nominally_a_v1_snapshot_for_installed_helpers():
    # Installed rule and reference helpers are typed to the v1 classes and read
    # tables, rows, provenance and cutoff by attribute; subclassing keeps them usable.
    value = snapshot()
    assert isinstance(value, InputSnapshot)
    assert isinstance(value.provenance, SourceProvenance)
    assert all(isinstance(item, ObservationTable) for item in value.tables)
    row = value.tables[0].rows[0]
    assert isinstance(row, Observation)
    assert value.cutoff.is_eligible(row)
    assert not value.cutoff.is_eligible(row.model_copy(update={"published_at": None}))


def test_resolved_request_round_trips_with_its_slice_and_predecessors():
    original = EvaluationRequestV2.model_validate(request())
    restored = EvaluationRequestV2.model_validate_json(original.model_dump_json())
    assert restored == original
    assert restored.fingerprint() == original.fingerprint()
    parent = restored.resolved.predecessors[0]
    assert (parent.run_id, parent.output_id, parent.model_id, parent.method_version) == (
        "run-0001", "fcf_yield", "issuer_fcf_yield", "1",
    )
    assert parent.output_fingerprint == FINGERPRINT
    assert restored.resolved.slice.cutoff == cutoff()


@pytest.mark.parametrize(
    "extra",
    [
        {"inputs": {"schema_id": "prices"}},
        {"acquisition": {"dataset_id": "issuer_fcf_yield"}},
        {"inputs": None},
    ],
)
def test_request_with_a_second_source_is_rejected(extra):
    with pytest.raises(ValidationError, match="exactly one input source"):
        EvaluationRequestV2.model_validate(request() | extra)


def test_request_without_the_resolved_source_is_rejected():
    fields = request()
    del fields["resolved"]
    with pytest.raises(ValidationError):
        EvaluationRequestV2.model_validate(fields)


def test_v1_snapshot_contract_is_unchanged():
    assert set(Observation.model_fields) == {
        "record_id", "entity_id", "metric_id", "observation_date", "context", "value",
        "category", "published_at", "vintage_at", "source_record_id", "transformations",
    }
    assert get_args(Observation.model_fields["category"].annotation) == ("raw", "provider", "estimate")
    assert get_args(SourceProvenance.model_fields["origin"].annotation) == ("user_supplied", "service_acquired")
    assert get_args(InputSnapshot.model_fields["schema_version"].annotation) == ("1",)
    assert InputSnapshot.model_fields["cutoff"].is_required() is False


@pytest.mark.parametrize(
    "change",
    [
        {"category": "house_verified"},
        {"capture": "provider_api"},
        {"capture": "reviewed_filing"},
        {"capture": "issuer_report"},
        {"capture": "analyst_projection"},
        {"withheld_reason": "withheld"},
    ],
)
def test_v1_observation_rejects_the_v2_row_literals(change):
    fields = provider_row().model_dump(exclude={"capture", "withheld_reason"})
    with pytest.raises(ValidationError):
        Observation(**(fields | change))


def test_v1_snapshot_rejects_resolved_provenance_version_and_v2_instances():
    wire = snapshot().model_dump(mode="json")
    with pytest.raises(ValidationError):
        InputSnapshot.model_validate(wire)
    v1_provenance = {
        "origin": "service_resolved", "source": "bundle", "query": (), "retrieved_at": DECISION_AT,
    }
    with pytest.raises(ValidationError):
        SourceProvenance(**v1_provenance)
    with pytest.raises(ValidationError):
        SourceProvenance(**(v1_provenance | {"origin": "service_acquired", "acquisition_id": "a", "bundle_id": "b"}))
    with pytest.raises(ValidationError):
        InputSnapshot.model_validate(snapshot())
    # A v2 row instance cannot smuggle `house_verified` into a v1 table.
    with pytest.raises(ValidationError):
        ObservationTable(
            table_id="yields", grain="one yield per issuer", keys=("entity_id",),
            nullable=False, rows=(predecessor_row(),),
        )


def test_v2_snapshot_rejects_v1_rows_and_other_versions():
    v1_row = Observation(**provider_row().model_dump(exclude={"capture", "withheld_reason"}))
    with pytest.raises(ValidationError):
        table("statements", v1_row)
    with pytest.raises(ValidationError):
        InputSnapshotV2.model_validate(snapshot().model_dump() | {"schema_version": "1"})


@pytest.mark.parametrize(
    "build",
    [
        lambda: provider_row(capture=None),
        lambda: provider_row(capture="provider_feed"),
        lambda: provider_row(withheld_reason="not withheld"),
        lambda: provider_row(value=None, withheld_reason="provider rows carry no withholding reason"),
        lambda: filing_row(category="provider"),
        lambda: predecessor_row(capture="provider_api"),
        lambda: predecessor_row(source_record_id=None),
        lambda: predecessor_row(source_record_id="run-0001"),
        lambda: predecessor_row(value=None),
        lambda: predecessor_row(withheld_reason="a value with a reason"),
    ],
    ids=[
        "provider-without-capture", "unknown-capture", "reason-on-valued-row",
        "reason-on-provider-row", "filing-labelled-provider", "house-row-with-capture",
        "house-row-without-source", "house-row-source-not-fingerprint",
        "withheld-parent-without-reason", "reason-with-value",
    ],
)
def test_row_capture_and_withholding_rules(build):
    with pytest.raises(ValidationError):
        build()


def report_row(**changes):
    # A figure typed from the issuer's own report: no review record, no provider response.
    fields = {
        "record_id": "issuer-a-fy2025-net-income", "entity_id": "ISSUER-A", "metric_id": "net_income",
        "category": "raw", "capture": "issuer_report", "source_record_id": "issuer-a-annual-report-2025",
    }
    return provider_row(**(fields | changes))


def projected_row(**changes):
    # A projected line of an analyst or a driver model; `published_at` is when it was supplied.
    fields = {
        "record_id": "issuer-a-projected-capex", "entity_id": "ISSUER-A", "metric_id": "capex",
        "category": "estimate", "capture": "analyst_projection", "source_record_id": "base-case-2026",
    }
    return provider_row(**(fields | changes))


def test_issuer_report_and_projected_rows_validate_and_round_trip():
    original = snapshot(table("house_lines", report_row(), projected_row()))
    restored = InputSnapshotV2.model_validate_json(original.model_dump_json())
    assert restored == original and restored.schema_version == "2"
    assert [(row.category, row.capture) for row in restored.tables[0].rows] == [
        ("raw", "issuer_report"), ("estimate", "analyst_projection"),
    ]
    assert get_args(Capture) == ("provider_api", "reviewed_filing", "issuer_report", "analyst_projection")


@pytest.mark.parametrize("capture", ["provider_api", "reviewed_filing"])
def test_an_estimate_need_not_be_an_analyst_projection(capture):
    # A provider consensus estimate stays a provider capture; only the projection label is bound to `estimate`.
    assert provider_row(category="estimate", capture=capture).capture == capture


@pytest.mark.parametrize(
    ("build", "message"),
    [
        (lambda: report_row(category="provider"), "issuer's report cannot be labelled as provider data"),
        (lambda: report_row(category="estimate"), "reported figure, not an estimate"),
        (lambda: projected_row(category="raw"), "projected line is an estimate"),
        (lambda: projected_row(category="provider"), "projected line is an estimate"),
        (lambda: predecessor_row(capture="issuer_report"), "inherits its capture"),
        (lambda: predecessor_row(capture="analyst_projection"), "inherits its capture"),
        (lambda: report_row(value=None, withheld_reason="not stated"), "only a withheld predecessor row"),
    ],
    ids=[
        "report-labelled-provider", "report-labelled-estimate", "projection-labelled-raw", "projection-labelled-provider",
        "house-row-with-report-capture", "house-row-with-projection-capture", "reason-on-report-row",
    ],
)
def test_mislabelled_report_and_projection_rows_are_refused(build, message):
    with pytest.raises(ValidationError, match=message):
        build()


def test_v2_snapshot_keeps_the_inherited_v1_invariants():
    withheld = predecessor_row(value=None, withheld_reason="Parent tie failed")
    # Only a method that declares a nullable predecessor table may receive a withheld parent.
    with pytest.raises(ValidationError, match="null value in non-nullable"):
        table("yields", withheld)
    with pytest.raises(ValidationError, match="duplicate snapshot record ID"):
        snapshot(table("statements", provider_row()), table("again", provider_row()))


def test_v2_snapshot_requires_cutoff_and_rejects_rows_published_after_it():
    with pytest.raises(ValidationError):
        snapshot(cutoff=None)
    late = provider_row(published_at=datetime(2026, 12, 3, 22, 1, tzinfo=UTC))
    with pytest.raises(ValidationError, match="after the decision instant"):
        snapshot(table("statements", late))
    late_vintage = provider_row(vintage_at=datetime(2026, 12, 4, tzinfo=UTC))
    with pytest.raises(ValidationError, match="after the decision instant"):
        snapshot(table("statements", late_vintage))
    on_time = provider_row(published_at=DECISION_AT, vintage_at=DECISION_AT)
    assert snapshot(table("statements", on_time)).tables[0].rows == (on_time,)


@pytest.mark.parametrize(
    "change",
    [
        {"origin": "service_acquired"},
        {"origin": "user_supplied"},
        {"bundle_id": None},
        {"acquisition_id": "acq-1"},
    ],
)
def test_resolved_provenance_names_only_its_bundle(change):
    with pytest.raises(ValidationError):
        provenance(**change)


@pytest.mark.parametrize(
    "change",
    [
        {"period_end": None},
        {"fiscal_period": None},
        {"scenario_id": "base"},
        {"period_end": date(2026, 12, 31)},
        {"grain": "scenario_year"},
        {"grain": "cutoff_date"},
        {"grain": "quarter"},
    ],
)
def test_slice_states_one_admissible_period(change):
    with pytest.raises(ValidationError):
        evidence_slice(**change)


def test_slice_grains_round_trip():
    scenario = evidence_slice(
        grain="scenario_year", fiscal_period="FY2027", period_end=date(2027, 12, 31), scenario_id="base",
    )
    current = evidence_slice(grain="cutoff_date", fiscal_period=None, period_end=None)
    for value in (evidence_slice(), scenario, current):
        assert EvidenceSlice.model_validate_json(value.model_dump_json()) == value


@pytest.mark.parametrize(
    "change",
    [
        {"output_fingerprint": "A" * 64},
        {"output_fingerprint": "a" * 63},
        {"run_id": ""},
        {"model_id": None},
        {"parent_slice": None},
        {"withheld_reason": ""},
    ],
)
def test_predecessor_reference_requires_the_full_parent_identity(change):
    with pytest.raises(ValidationError):
        reference(**change)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"run_id": None, "output_fingerprint": None}, "without a run must be withheld"),
        ({"run_id": None}, "cited together"),
        ({"output_fingerprint": None}, "cited together"),
        ({"output_fingerprint": None, "withheld_reason": "Not evaluated"}, "cited together"),
        ({"run_id": None, "withheld_reason": "Not evaluated"}, "cited together"),
    ],
)
def test_predecessor_reference_rejects_inconsistent_parent_states(change, message):
    with pytest.raises(ValidationError, match=message):
        reference(**change)


def test_withheld_references_round_trip_for_every_parent_state():
    references = (
        reference(),
        reference(output_id="operating_margin", withheld_reason="Parent output unverified: reference mismatch"),
        reference(output_id="revenue_growth", withheld_reason="Filing span FY2024 missed target FY2025"),
        reference(
            output_id="net_debt_to_ebitda", run_id=None, output_fingerprint=None,
            withheld_reason="Not evaluated: balance-sheet tie failed in FY2025",
        ),
    )
    source = benchmark_source(*references)
    restored = ResolvedSource.model_validate_json(source.model_dump_json())
    assert restored == source
    assert [item.withheld_reason is not None for item in restored.predecessors] == [False, True, True, True]
    unevaluated = restored.predecessors[3]
    assert unevaluated.run_id is None and unevaluated.output_fingerprint is None


def test_row_source_id_is_deterministic_and_valid_for_every_parent_state():
    ran = reference(withheld_reason="Parent output withheld")
    assert ran.row_source_record_id() == FINGERPRINT
    unevaluated = reference(run_id=None, output_fingerprint=None, withheld_reason="Not evaluated")
    again = PredecessorReference.model_validate_json(unevaluated.model_dump_json())
    assert again.row_source_record_id() == unevaluated.row_source_record_id() != FINGERPRINT
    other_issuer = reference(
        run_id=None, output_fingerprint=None, withheld_reason="Not evaluated",
        parent_slice=evidence_slice(entity_id="ORCL", listing_id="NYSE:ORCL"),
    )
    assert other_issuer.row_source_record_id() != unevaluated.row_source_record_id()
    for item in (ran, unevaluated):
        row = predecessor_row(
            value=None, withheld_reason=item.withheld_reason, source_record_id=item.row_source_record_id(),
        )
        assert snapshot(table("yields", row, nullable=True)).tables[0].rows == (row,)


def test_peers_sharing_a_fiscal_year_end_are_distinct_predecessors():
    source = benchmark_source(
        peer_reference("ORCL", "NYSE:ORCL", run_id="run-orcl", output_fingerprint="c" * 64),
        peer_reference("MSFT", "NASDAQ:MSFT", run_id="run-msft", output_fingerprint="d" * 64),
        peer_reference("CRM", "NYSE:CRM", run_id=None, output_fingerprint=None, withheld_reason="Not evaluated"),
    )
    owners = [(item.parent_slice.entity_id, item.parent_slice.period_end) for item in source.predecessors]
    assert owners == [("ORCL", date(2025, 12, 31)), ("MSFT", date(2025, 12, 31)), ("CRM", date(2025, 12, 31))]
    assert source.slice.entity_id == "SAP.DE"


@pytest.mark.parametrize(
    "second",
    [
        # The same issuer, period and output read into one table twice.
        lambda: reference(run_id="run-0002", output_fingerprint="e" * 64),
        lambda: reference(run_id=None, output_fingerprint=None, withheld_reason="Not evaluated"),
        # One parent run output read into two tables.
        lambda: reference(input_id="other"),
    ],
    ids=["same-key-other-run", "same-key-unevaluated", "same-run-output"],
)
def test_resolved_source_rejects_a_parent_output_referenced_twice(second):
    with pytest.raises(ValidationError, match="duplicate predecessor"):
        resolved(predecessors=(reference(), second()))
    assert resolved(predecessors=()).predecessors == ()


@pytest.mark.parametrize(
    ("first", "second"),
    [
        # Two share classes of one issuer are separate rows; the benchmark excludes duplicates itself.
        ({"entity_id": "GOOGL-ISSUER", "listing_id": "NASDAQ:GOOGL"},
         {"entity_id": "GOOGL-ISSUER", "listing_id": "NASDAQ:GOOG"}),
        # Two issuers with every other key field equal.
        ({"entity_id": "ORCL", "listing_id": "SHARED:LISTING"},
         {"entity_id": "MSFT", "listing_id": "SHARED:LISTING"}),
    ],
    ids=["two-listings-one-entity", "two-entities"],
)
def test_parent_entity_and_listing_each_distinguish_predecessors(first, second):
    one = peer_reference(first["entity_id"], first["listing_id"], run_id="run-a", output_fingerprint="c" * 64)
    two = peer_reference(second["entity_id"], second["listing_id"], run_id="run-b", output_fingerprint="d" * 64)
    assert len(benchmark_source(one, two).predecessors) == 2
    # The exact duplicate of either parent, from another run, is still rejected by the key.
    again = peer_reference(second["entity_id"], second["listing_id"], run_id="run-c", output_fingerprint="e" * 64)
    with pytest.raises(ValidationError, match="duplicate predecessor output"):
        benchmark_source(one, two, again)


def test_receiving_table_distinguishes_predecessors():
    yields = reference(input_id="yields")
    factors = reference(input_id="factors", run_id="run-0002", output_fingerprint="e" * 64)
    assert len(resolved(predecessors=(yields, factors)).predecessors) == 2
    again = reference(input_id="factors", run_id="run-0003", output_fingerprint="f" * 64)
    with pytest.raises(ValidationError, match="duplicate predecessor output"):
        resolved(predecessors=(yields, factors, again))


def test_parent_period_and_scenario_distinguish_predecessors():
    def forecast(scenario_id):
        return evidence_slice(
            grain="scenario_year", fiscal_period="FY2027", period_end=date(2027, 12, 31), scenario_id=scenario_id,
        )

    source = resolved(predecessors=(
        reference(),
        reference(run_id="run-0002", output_fingerprint="e" * 64,
                  parent_slice=evidence_slice(fiscal_period="FY2024", period_end=date(2024, 12, 31))),
        reference(run_id="run-0003", output_fingerprint="f" * 64,
                  parent_slice=forecast("base")),
        reference(run_id="run-0004", output_fingerprint="0" * 64,
                  parent_slice=forecast("downside")),
    ))
    assert len(source.predecessors) == 4


def test_resolved_provenance_schema_admits_only_a_null_acquisition_id():
    schema = ResolvedProvenance.model_json_schema()["properties"]["acquisition_id"]
    assert schema.get("type") == "null"
    v1_schema = SourceProvenance.model_json_schema()["properties"]["acquisition_id"]
    assert {"type": "null"} in v1_schema["anyOf"] and len(v1_schema["anyOf"]) == 2
