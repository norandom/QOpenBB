"""v2 results: each output states its financial context, and the context is part of its verified identity."""

import json
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import get_args

import pytest
from pydantic import ValidationError
from qopenbb_ci.modeling_documents_schemas import standalone_schemas
from qopenbb_data.modeling.contracts import (
    AssumptionSet,
    CheckOutcome,
    EvaluationCutoff,
    InputSnapshot,
    ModelDescriptor,
    ModelRun,
    Observation,
    ObservationTable,
    OutputResult,
    SourceProvenance,
    TraceEntry,
    VerificationEvidence,
)
from qopenbb_data.modeling.contracts.v2 import (
    InputSnapshotV2,
    ModelRunV2,
    ObservationTableV2,
    ObservationV2,
    OutputContext,
    OutputResultV2,
    ResolvedProvenance,
)
from qopenbb_data.modeling.models.protocol import CandidateOutput, CandidateResult
from qopenbb_data.modeling.models.protocol_v2 import CandidateOutputV2, CandidateResultV2
from qopenbb_data.modeling.verification.reference import verify_outputs

ROOT = Path(__file__).resolve().parents[2]
DECISION_AT = datetime(2026, 12, 3, 22, 0, tzinfo=UTC)
CREATED_AT = datetime(2026, 12, 3, 22, 10, tzinfo=UTC)
FY2025 = {"period_start": date(2025, 1, 1), "period_end": date(2025, 12, 31), "fiscal_period": "FY2025"}


def cutoff():
    return EvaluationCutoff(
        observation_date=date(2026, 12, 3), decision_at=DECISION_AT,
        evaluated_at=datetime(2026, 12, 3, 22, 5, tzinfo=UTC), session_timezone="Europe/Berlin",
    )


def revenue_row():
    return ObservationV2(
        record_id="sap-fy2025-revenue", entity_id="SAP.DE", metric_id="revenue",
        observation_date=date(2025, 12, 31),
        context={"unit": "currency", "currency": "EUR", "scale": 6, "quantity": "flow", **FY2025},
        value=Decimal("36800"), category="provider", capture="provider_api",
        published_at=datetime(2026, 2, 24, 7, 0, tzinfo=UTC), source_record_id="fmp-income-2025",
    )


def snapshot_v2(*rows):
    return InputSnapshotV2(
        schema_id="issuer_statements",
        provenance=ResolvedProvenance(
            origin="service_resolved", source="equity-analysis-bundle", query=(("listing", "SAP.DE"),),
            retrieved_at=DECISION_AT, bundle_id="bundle-sap-2026-12-03",
        ),
        tables=(ObservationTableV2(
            table_id="statements", grain="one row per issuer, metric and fiscal year",
            keys=("entity_id", "metric_id", "observation_date"), nullable=False,
            rows=rows or (revenue_row(),),
        ),),
        cutoff=cutoff(),
    )


def output_definition(output_id, unit, **changes):
    return {
        "output_id": output_id, "semantic_definition": f"Synthetic {output_id}", "unit": unit,
        "required_input_ids": ("statements",),
    } | changes


def descriptor():
    return ModelDescriptor(
        model_id="issuer_performance", method_version="1", input_schema_id="issuer_statements",
        input_schema_version="2", output_schema_id="issuer_performance", rule_set_version="1",
        reference_version="1", entity_types=("company",), period_types=("fiscal_year",),
        input_ids=("statements",),
        rules=({"rule_id": "coverage", "version": "1", "stage": "precondition", "severity": "blocking"},),
        outputs=(
            output_definition("revenue", "currency", required_check_ids=("coverage",)),
            output_definition("operating_margin", "percent"),
            output_definition("shares_outstanding", "shares"),
            output_definition("receivable_days", "days"),
            output_definition("cash_conversion", "percent"),
        ),
    )


def context(**changes):
    fields = {"unit": "currency", "currency": "EUR", "scale": 6, "quantity": "flow", **FY2025}
    return fields | changes


CONTEXTS = {
    "revenue": context(),
    "operating_margin": context(unit="percent", currency=None, scale=0, quantity="rate"),
    "shares_outstanding": context(
        unit="shares", currency=None, scale=6, quantity="stock", period_start=None,
    ),
    "receivable_days": context(unit="days", currency=None, scale=0, quantity="rate"),
}


def output(output_id, **changes):
    definition = next(item for item in descriptor().outputs if item.output_id == output_id)
    fields = {
        "output_id": output_id, "semantic_definition": definition.semantic_definition,
        "unit": definition.unit, "value": Decimal("1"), "status": "unverified",
        "reason": "Independent comparison is unavailable", "context": CONTEXTS.get(output_id),
    }
    return OutputResultV2(**(fields | changes))


TRACE = TraceEntry(
    trace_id="trace-revenue", formula_id="identity", formula_version="1", expression="revenue",
    source_record_ids=("sap-fy2025-revenue",), input_ids=("statements",),
    output_id="revenue", check_ids=("coverage",),
)
CHECK = CheckOutcome(
    rule_id="coverage", rule_version="1", severity="blocking", status="pass",
    input_ids=("statements",), output_ids=("revenue",),
)


def evidence(inputs, verified):
    return VerificationEvidence(
        output_id="revenue", reference_version="1", status="match", explanation="Independent synthetic match",
        input_fingerprint=inputs.fingerprint(), assumption_fingerprint=assumptions().fingerprint(),
        descriptor_fingerprint=descriptor().fingerprint(),
        output_fingerprint=VerificationEvidence.fingerprint_output(verified, (TRACE,), (CHECK,)),
    )


def assumptions():
    return AssumptionSet(version="1", effective_date=date(2026, 12, 3))


def verified_revenue(**context_changes):
    return output(
        "revenue", value=Decimal("36800"), status="verified", reason=None,
        trace_ids=("trace-revenue",), check_ids=("coverage",), context=context(**context_changes),
    )


def run_fields(**changes):
    inputs = snapshot_v2()
    revenue = verified_revenue()
    fields = {
        "run_id": "run-v2-0001", "owner_id": "analyst", "created_at": CREATED_AT,
        "descriptor": descriptor(), "inputs": inputs, "assumptions": assumptions(),
        "outputs": (
            revenue,
            output("operating_margin", value=Decimal("26.15")),
            output("shares_outstanding", value=Decimal("1166")),
            output("receivable_days", value=None, status="withheld", reason="The balance sheet tie failed"),
            output(
                "cash_conversion", value=None, status="withheld", context=None,
                reason="A required input table is absent",
            ),
        ),
        "trace": (TRACE,), "checks": (CHECK,), "verification": (evidence(inputs, revenue),),
    }
    return fields | changes


def run_v2(**changes):
    return ModelRunV2(**run_fields(**changes))


def test_v2_run_round_trips_with_the_context_of_each_output():
    original = run_v2()
    for restored in (
        ModelRunV2.model_validate_json(original.model_dump_json()),
        ModelRunV2.model_validate(original.model_dump()),
        ModelRunV2.model_validate(original),
    ):
        assert restored == original
        assert restored.fingerprint() == original.fingerprint()
        assert restored.schema_version == "2"
        assert isinstance(restored.inputs, InputSnapshotV2)
        stated = {item.output_id: item.context.model_dump() for item in restored.outputs if item.context}
        assert stated == {key: OutputContext(**value).model_dump() for key, value in CONTEXTS.items()}
        assert restored.outputs[-1].context is None
        assert restored.verification[0].output_fingerprint == VerificationEvidence.fingerprint_output(
            restored.outputs[0], restored.trace, restored.checks,
        )
    revenue = original.outputs[0].context
    assert (revenue.currency, revenue.scale, revenue.quantity) == ("EUR", 6, "flow")
    assert (revenue.period_start, revenue.period_end) == (date(2025, 1, 1), date(2025, 12, 31))
    with pytest.raises(ValidationError):
        original.outputs[0].context.currency = "USD"


def test_withheld_output_round_trips_with_its_context_and_reason():
    withheld = run_v2().outputs[3]
    restored = OutputResultV2.model_validate_json(withheld.model_dump_json())
    assert restored == withheld
    assert (restored.status, restored.value, restored.reason) == ("withheld", None, "The balance sheet tie failed")
    assert restored.context.model_dump() == OutputContext(**CONTEXTS["receivable_days"]).model_dump()


@pytest.mark.parametrize(
    "change",
    [
        {"currency": "USD"},
        {"scale": 3},
        {"period_end": date(2024, 12, 31), "period_start": date(2024, 1, 1)},
        {"period_start": date(2025, 7, 1)},
        {"fiscal_period": "FY2025-restated"},
        {"quantity": "rate"},
        {"quantity": "stock", "period_start": None},
    ],
)
def test_output_fingerprint_changes_when_any_context_field_changes(change):
    def fingerprint(item):
        return VerificationEvidence.fingerprint_output(item, (TRACE,), (CHECK,))

    baseline = fingerprint(verified_revenue())
    assert fingerprint(verified_revenue()) == baseline
    assert fingerprint(OutputResultV2.model_validate_json(verified_revenue().model_dump_json())) == baseline
    assert fingerprint(verified_revenue(**change)) != baseline


def test_saved_run_rejects_a_context_changed_after_verification():
    fields = run_fields()
    relabelled = fields["outputs"][0].model_copy(update={"context": OutputContext(**context(currency="USD"))})
    with pytest.raises(ValidationError, match="fingerprints"):
        ModelRunV2(**(fields | {"outputs": (relabelled, *fields["outputs"][1:])}))


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"context": None}, "requires its financial context"),
        (
            {"status": "verified", "reason": None, "context": None, "trace_ids": ("trace-revenue",)},
            "requires its financial context",
        ),
        ({"context": context(unit="percent")}, "unit"),
    ],
)
def test_calculated_output_requires_a_context_in_its_own_unit(changes, message):
    fields = output("revenue").model_dump() | changes
    with pytest.raises(ValidationError, match=message):
        OutputResultV2.model_validate(fields)


def test_output_context_key_is_required_even_when_withheld():
    fields = output("cash_conversion", value=None, status="withheld", context=None, reason="absent").model_dump()
    del fields["context"]
    with pytest.raises(ValidationError, match="context"):
        OutputResultV2.model_validate(fields)


@pytest.mark.parametrize(
    "change",
    [
        {"quantity": "unknown"},
        {"quantity": "ratio"},
        {"period_end": None, "period_start": None},
        {"quantity": "stock"},
        {"quantity": "flow", "period_start": None},
        {"period_start": date(2026, 1, 1)},
        {"scale": 19},
        {"currency": "eur"},
    ],
)
def test_output_context_states_an_admissible_quantity_and_period(change):
    with pytest.raises(ValidationError):
        OutputContext(**context(**change))


def test_currency_unit_requires_a_currency():
    with pytest.raises(ValidationError, match="currency unit requires its currency"):
        OutputContext(**context(currency=None))
    assert OutputContext(**context()).currency == "EUR"


@pytest.mark.parametrize(
    "stated",
    [
        # Growth of an amount reported in euros, and a realized price per barrel in dollars.
        context(unit="percent", quantity="rate", scale=0),
        context(unit="currency_per_barrel", currency="USD", quantity="rate", scale=0),
        context(unit="percent", currency=None, quantity="rate", scale=0),
        context(unit="shares", currency=None, quantity="stock", period_start=None),
    ],
)
def test_other_units_may_or_may_not_state_a_currency(stated):
    dumped = OutputContext(**stated).model_dump()
    assert {key: dumped[key] for key in stated} == stated


@pytest.mark.parametrize("missing", ["currency", "scale", "quantity", "period_end", "unit"])
def test_output_context_has_no_implicit_defaults(missing):
    fields = context()
    del fields[missing]
    with pytest.raises(ValidationError):
        OutputContext(**fields)


@pytest.mark.parametrize(
    ("output_id", "stated", "row_date"),
    [
        # Historical parent: the row is dated at the period end of the output.
        ("revenue", CONTEXTS["revenue"], date(2025, 12, 31)),
        # Forecast parent: the row is dated at the cutoff, the forecast period stays in the context.
        ("revenue", context(period_start=date(2027, 1, 1), period_end=date(2027, 12, 31), fiscal_period="FY2027E"),
         date(2026, 12, 3)),
        ("shares_outstanding", context(unit="shares", currency=None, quantity="stock", period_start=None,
                                       period_end=date(2027, 12, 31)), date(2026, 12, 3)),
    ],
)
def test_output_context_becomes_a_predecessor_row_without_translation(output_id, stated, row_date):
    parent = output(output_id, context=stated)
    fingerprint = VerificationEvidence.fingerprint_output(parent, (), ())
    row = ObservationV2(
        record_id="pred-sap-parent", entity_id="SAP.DE", metric_id=f"issuer_performance.{output_id}",
        observation_date=row_date, context=parent.context, value=parent.value,
        category="house_verified", capture=None, source_record_id=fingerprint,
        published_at=datetime(2026, 2, 24, 7, 0, tzinfo=UTC),
    )
    child = snapshot_v2(revenue_row(), row)
    restored = InputSnapshotV2.model_validate_json(child.model_dump_json())
    assert restored.tables[0].rows[1].context.model_dump() == parent.context.model_dump()
    assert restored.tables[0].rows[1].context.period_end == stated["period_end"]
    assert restored.cutoff.is_eligible(restored.tables[0].rows[1])


def test_candidate_result_carries_each_context_including_a_withheld_candidate():
    result = CandidateResultV2(outputs=(
        CandidateOutputV2(output_id="revenue", value=Decimal("36800"), context=CONTEXTS["revenue"]),
        CandidateOutputV2(
            output_id="receivable_days", value=None, reason="Receivables are not disclosed",
            context=CONTEXTS["receivable_days"],
        ),
    ), trace=(TRACE,))
    assert CandidateResultV2.model_validate_json(result.model_dump_json()) == result
    assert result.outputs[1].context.quantity == "rate"
    with pytest.raises(ValidationError, match="context"):
        CandidateOutputV2(output_id="revenue", value=Decimal("1"))
    with pytest.raises(ValidationError, match="calculated candidate requires its financial context"):
        CandidateOutputV2(output_id="revenue", value=Decimal("1"), context=None)
    # The v1 calculator contract keeps its shape and cannot carry a v2 context.
    with pytest.raises(ValidationError):
        CandidateResult.model_validate(result)
    with pytest.raises(ValidationError):
        CandidateResultV2(outputs=(CandidateOutput(output_id="revenue", value=Decimal("1")),))


def test_withheld_candidate_may_state_its_reason_without_a_context():
    # A method facing contradictory units withholds the value instead of inventing a currency or scale.
    withheld = CandidateOutputV2(
        output_id="revenue", value=None, reason="Segment lines are reported in two currencies", context=None,
    )
    assert CandidateOutputV2.model_validate_json(withheld.model_dump_json()) == withheld
    assert CandidateResultV2(outputs=(withheld,)).outputs[0].context is None
    with pytest.raises(ValidationError, match="calculated candidate requires its financial context"):
        CandidateOutputV2(output_id="revenue", value=Decimal("0"), context=None)
    # The key itself stays required, so a method states the missing context deliberately.
    with pytest.raises(ValidationError) as missing:
        CandidateOutputV2(output_id="revenue", value=None, reason="Segment lines are reported in two currencies")
    assert [(error["type"], error["loc"]) for error in missing.value.errors()] == [("missing", ("context",))]


def test_v1_result_contracts_and_adopted_run_schema_are_unchanged():
    assert set(OutputResult.model_fields) == {
        "output_id", "semantic_definition", "unit", "value_type", "value", "status", "reason",
        "trace_ids", "check_ids", "exception_ids",
    }
    assert set(CandidateOutput.model_fields) == {"output_id", "value_type", "value", "reason"}
    assert get_args(ModelRun.model_fields["schema_version"].annotation) == ("1",)
    assert ModelRun.model_fields["inputs"].annotation is InputSnapshot
    adopted = json.loads((ROOT / "contracts/modeling/v1/model-run.schema.json").read_text(encoding="utf-8"))
    assert standalone_schemas()["model-run"] == adopted


def unverified_run_fields(inputs, input_schema_version, outputs):
    """Run fields that pass every inherited run check, so only a field type can reject them.

    The descriptor's input schema version matches the snapshot under test and no
    output is verified, so neither the schema compatibility check nor the
    verification fingerprints can be the reason for a rejection.
    """
    unverified = (outputs[0].model_copy(update={"status": "unverified", "reason": "Awaiting"}), *outputs[1:])
    return {
        "run_id": "run-0001", "owner_id": "analyst", "created_at": CREATED_AT,
        "descriptor": descriptor().model_copy(update={"input_schema_version": input_schema_version}),
        "inputs": inputs, "assumptions": assumptions(), "outputs": unverified,
        "trace": (TRACE,), "checks": (CHECK,), "verification": (),
    }


def v1_outputs():
    return tuple(OutputResult(**item.model_dump(exclude={"context"})) for item in run_fields()["outputs"])


def first_error_location(build):
    with pytest.raises(ValidationError) as caught:
        build()
    return caught.value.errors()[0]["loc"]


def test_v1_run_rejects_a_v2_snapshot_v2_outputs_and_a_v2_run():
    # Controls: the same fields with matching v1 parts form a valid v1 run.
    ModelRun(**unverified_run_fields(v1_snapshot(), "1", v1_outputs()))
    v2 = run_v2()
    # A v2 snapshot with a descriptor declaring version "2" and v1 outputs: only the snapshot type can reject it.
    fields = unverified_run_fields(v2.inputs, "2", v1_outputs())
    assert first_error_location(lambda: ModelRun(**fields))[0] == "inputs"
    fields = unverified_run_fields(v1_snapshot(), "1", v2.outputs)
    assert first_error_location(lambda: ModelRun(**fields))[:2] == ("outputs", 0)
    with pytest.raises(ValidationError):
        ModelRun.model_validate(v2)
    with pytest.raises(ValidationError):
        ModelRun.model_validate_json(v2.model_dump_json())
    with pytest.raises(ValidationError):
        OutputResult.model_validate(v2.outputs[0])


def v1_snapshot():
    row = Observation(**revenue_row().model_dump(exclude={"capture", "withheld_reason"}))
    return InputSnapshot(
        schema_id="issuer_statements",
        provenance=SourceProvenance(
            origin="service_acquired", source="fmp", query=(), retrieved_at=DECISION_AT, acquisition_id="acq-1",
        ),
        tables=(ObservationTable(
            table_id="statements", grain="one row per issuer, metric and fiscal year",
            keys=("entity_id", "metric_id", "observation_date"), nullable=False, rows=(row,),
        ),),
        cutoff=cutoff(),
    )


def test_v2_run_rejects_a_v1_snapshot_v1_outputs_and_a_v1_run():
    # Control: the same fields with v2 parts form a valid v2 run.
    v2_outputs = run_fields()["outputs"]
    ModelRunV2(**unverified_run_fields(snapshot_v2(), "2", v2_outputs))
    # A v1 snapshot with a descriptor declaring version "1": only the snapshot type can reject it.
    fields = unverified_run_fields(v1_snapshot(), "1", v2_outputs)
    assert first_error_location(lambda: ModelRunV2(**fields)) == ("inputs",)
    dumped = fields | {"inputs": v1_snapshot().model_dump()}
    assert first_error_location(lambda: ModelRunV2(**dumped))[0] == "inputs"
    # v1 outputs on an otherwise valid v2 run: only the output type can reject them.
    fields = unverified_run_fields(snapshot_v2(), "2", v1_outputs())
    assert first_error_location(lambda: ModelRunV2(**fields)) == ("outputs", 0)
    with pytest.raises(ValidationError):
        ModelRunV2.model_validate(run_v2().model_dump() | {"schema_version": "1"})


def test_v2_run_schema_requires_the_context_with_three_quantities():
    schema = ModelRunV2.model_json_schema(mode="serialization")
    output_schema = schema["$defs"]["OutputResultV2"]
    context_schema = schema["$defs"]["OutputContext"]
    assert "context" in output_schema["required"]
    assert {"unit", "currency", "scale", "quantity", "period_end"} <= set(context_schema["required"])
    assert context_schema["properties"]["quantity"]["enum"] == ["stock", "flow", "rate"]
    assert schema["properties"]["schema_version"]["const"] == "2"


def test_installed_verification_carries_the_v2_context_into_the_fingerprint():
    # `verify_outputs` is typed to v1 outputs and copies them with `model_copy`; the
    # v2 subclass therefore keeps its context through verification unchanged.
    fields = run_fields()
    unverified = (fields["outputs"][0].model_copy(update={"status": "unverified", "reason": "Awaiting"}),
                  *fields["outputs"][1:])
    outputs, evidence, trace = verify_outputs(
        descriptor(), fields["inputs"], assumptions(), unverified, (TRACE,), (CHECK,), None,
    )
    assert [type(item) for item in outputs] == [OutputResultV2] * len(unverified)
    assert [item.context for item in outputs] == [item.context for item in unverified]
    assert evidence[0].output_fingerprint == VerificationEvidence.fingerprint_output(outputs[0], trace, (CHECK,))
    run = ModelRunV2(**(fields | {"outputs": outputs, "trace": trace, "verification": evidence}))
    assert ModelRunV2.model_validate_json(run.model_dump_json()) == run
