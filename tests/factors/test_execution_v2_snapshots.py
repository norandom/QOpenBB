"""The child process admits a service-resolved v2 snapshot only for a v2 method.

The installed executor serves v1 methods on caller-supplied snapshots. A v2 method
reads a snapshot resolved from a frozen evidence bundle and states the financial
context of every candidate. These tests drive the real child process and its
transport, so the version switch is the descriptor's declared input schema
version and the payload's own `schema_version`, never a flag.
"""

import io
import json
import os
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from time import monotonic

import pytest
from qopenbb_data.modeling.contracts.descriptors import ModelDescriptor, OutputDescriptor
from qopenbb_data.modeling.contracts.inputs import AssumptionSet, EvaluationCutoff, InputSnapshot, SourceProvenance
from qopenbb_data.modeling.contracts.v2 import (
    InputSnapshotV2,
    ObservationTableV2,
    ObservationV2,
    OutputContext,
    ResolvedProvenance,
)
from qopenbb_data.modeling.models.protocol import CandidateOutput, CandidateResult
from qopenbb_data.modeling.models.protocol_v2 import CandidateOutputV2, CandidateResultV2
from qopenbb_data.modeling.models.registry import ModelRegistry
from qopenbb_data.modeling.service.execution import ExecutionError, ExecutionLimits, ModelExecutor
from qopenbb_data.modeling.service.execution_transport import InputWriter
from qopenbb_data.modeling.service.execution_worker import _validate_inputs
from test_model_registry import SuppliedValueFixture
from test_model_registry import inputs as shared_snapshot_fixture

v1_snapshot = shared_snapshot_fixture

V1_METHOD = ("test-only-supplied-value", "1")
V2_METHOD = ("test-only-context-stating", "1")
DECISION_AT = datetime(2026, 12, 3, 22, 0, tzinfo=UTC)
FY2025 = {"period_start": date(2025, 1, 1), "period_end": date(2025, 12, 31), "fiscal_period": "FY2025"}
REVENUE_CONTEXT = {"unit": "currency", "currency": "EUR", "scale": 6, "quantity": "flow", **FY2025}


class ContextStatingFixture:
    """Test-only v2 method: echoes a resolved revenue row and withholds a margin.

    It shares the v1 fixture's input schema ID, so a snapshot of the other version
    differs from its descriptor only by `schema_version`. The withholding reason
    reports what the child received, so the parent can see that the v2 row fields
    and the bundle identity crossed the process boundary.
    """

    def __init__(self, *, returns_v1_candidate: bool = False) -> None:
        self.parent_pid = os.getpid()
        self.returns_v1_candidate = returns_v1_candidate

    def describe(self) -> ModelDescriptor:
        return ModelDescriptor(
            model_id=V2_METHOD[0], method_version=V2_METHOD[1], input_schema_id="test-observations",
            input_schema_version="2", output_schema_id="test-context-result", rule_set_version="1",
            reference_version="1", entity_types=("test-entity",), period_types=("fiscal_year",),
            input_ids=("observations",),
            outputs=(
                OutputDescriptor(
                    output_id="revenue", semantic_definition="Resolved test revenue", unit="currency",
                    required_input_ids=("observations",),
                ),
                OutputDescriptor(
                    output_id="operating_margin", semantic_definition="Withheld test margin",
                    unit="percent", required_input_ids=("observations",),
                ),
            ),
        )

    def calculate(self, inputs: InputSnapshotV2, assumptions: AssumptionSet) -> CandidateResultV2:
        assert os.getpid() != self.parent_pid
        row = inputs.tables[0].rows[0]
        if self.returns_v1_candidate:
            return CandidateResult(outputs=(CandidateOutput(output_id="revenue", value=row.value),))
        received = f"{type(inputs).__name__} {type(row).__name__} {row.capture} {inputs.provenance.bundle_id}"
        return CandidateResultV2(outputs=(
            CandidateOutputV2(
                output_id="revenue", value=row.value,
                context=OutputContext.model_validate(row.context.model_dump()),
            ),
            CandidateOutputV2(output_id="operating_margin", value=None, reason=received, context=None),
        ))


def one_period(inputs, assumptions):
    return 1, 1


def limits():
    return ExecutionLimits(4, 1, 1, measure_dimensions=one_period)


def revenue_row(**changes):
    fields = {
        "record_id": "test-fy2025-revenue", "entity_id": "test-entity", "metric_id": "revenue",
        "observation_date": date(2025, 12, 31), "context": REVENUE_CONTEXT, "value": Decimal("36800.25"),
        "category": "provider", "capture": "provider_api",
        "published_at": datetime(2026, 2, 24, 7, 0, tzinfo=UTC), "source_record_id": "test-income-2025",
    }
    return ObservationV2(**(fields | changes))


def v2_snapshot():
    return InputSnapshotV2(
        schema_id="test-observations",
        provenance=ResolvedProvenance(
            origin="service_resolved", source="test-bundle", query=(("listing", "TEST.DE"),),
            retrieved_at=DECISION_AT, bundle_id="test-bundle-2026-12-03",
        ),
        tables=(ObservationTableV2(
            table_id="observations", grain="one row per issuer, metric and fiscal year",
            keys=("entity_id", "metric_id", "observation_date"), nullable=True, rows=(revenue_row(),),
        ),),
        cutoff=EvaluationCutoff(
            observation_date=date(2026, 12, 3), decision_at=DECISION_AT,
            evaluated_at=datetime(2026, 12, 3, 22, 5, tzinfo=UTC), session_timezone="Europe/Berlin",
        ),
    )


def assumptions():
    return AssumptionSet(version="1", effective_date=date(2026, 12, 3))


@pytest.fixture
def executor(monkeypatch):
    # The child unpickles the test-only methods, so it imports them from this directory.
    child_paths = [str(Path(__file__).resolve().parent)]
    if python_path := os.environ.get("PYTHONPATH"):
        child_paths.append(python_path)
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(child_paths))

    def build(v2_method=None):
        methods = (SuppliedValueFixture(), v2_method or ContextStatingFixture())
        return ModelExecutor(ModelRegistry(methods), {V1_METHOD: limits(), V2_METHOD: limits()})

    return build


def evaluate_v2(executor, snapshot):
    # This uses the orchestrator's existing `_evaluate(result_type=...)` seam to read a
    # v2 candidate; the v2 lifecycle path that builds runs from it is task 2.2.
    return executor._evaluate(
        *V2_METHOD, assumptions(), started=monotonic(), cancel=None,
        prepare_inputs=lambda deadline: snapshot, result_type=CandidateResultV2,
    )


def evaluate_v1(executor, snapshot):
    return executor.evaluate(*V1_METHOD, snapshot, assumptions())


def failure_code(call, *args):
    with pytest.raises(ExecutionError) as error:
        call(*args)
    return error.value.code


def test_v2_method_receives_the_v2_snapshot_and_returns_each_context_intact(executor):
    result = evaluate_v2(executor(), v2_snapshot())
    expected = CandidateResultV2(outputs=(
        CandidateOutputV2(output_id="revenue", value=Decimal("36800.25"), context=OutputContext(**REVENUE_CONTEXT)),
        CandidateOutputV2(
            output_id="operating_margin", value=None, context=None,
            reason="InputSnapshotV2 ObservationV2 provider_api test-bundle-2026-12-03",
        ),
    ))
    assert type(result) is CandidateResultV2
    assert result == expected
    assert type(result.outputs[0].context) is OutputContext


def test_v1_method_given_a_v2_snapshot_returns_the_installed_schema_mismatch(executor):
    assert failure_code(evaluate_v1, executor(), v2_snapshot()) == "input_schema_mismatch"


def test_v2_method_given_a_v1_snapshot_returns_the_installed_schema_mismatch(executor, v1_snapshot):
    assert failure_code(evaluate_v2, executor(), v1_snapshot) == "input_schema_mismatch"


def test_v2_method_must_state_contexts_and_fails_closed_on_a_v1_candidate(executor):
    v1_candidate = executor(ContextStatingFixture(returns_v1_candidate=True))
    assert failure_code(evaluate_v2, v1_candidate, v2_snapshot()) == "execution_failed"


def tampered_snapshots():
    snapshot = v2_snapshot()
    table = snapshot.tables[0]
    acquired = SourceProvenance(
        origin="service_acquired", source="test-bundle", query=(), retrieved_at=DECISION_AT,
        acquisition_id="test-acquisition",
    )
    uncaptured = revenue_row().model_copy(update={"capture": None})
    return {
        "schema_version_set_to_1": snapshot.model_copy(update={"schema_version": "1"}),
        "v1_only_acquired_provenance": snapshot.model_copy(update={"provenance": acquired}),
        "v1_only_uncaptured_provider_row": snapshot.model_copy(
            update={"tables": (table.model_copy(update={"rows": (uncaptured,)}),)}
        ),
    }


@pytest.mark.parametrize("tamper", sorted(tampered_snapshots()))
def test_tampered_v2_snapshot_is_rejected_by_both_paths(executor, tamper):
    snapshot = tampered_snapshots()[tamper]
    assert failure_code(evaluate_v2, executor(), snapshot) == "invalid_input_snapshot"
    assert failure_code(evaluate_v1, executor(), snapshot) == "invalid_input_snapshot"


def test_v1_snapshot_carrying_v2_rows_or_provenance_stays_invalid_on_the_v1_path(executor, v1_snapshot):
    table = v1_snapshot.tables[0]
    smuggled = {
        "row": v1_snapshot.model_copy(update={"tables": (table.model_copy(update={"rows": (revenue_row(),)}),)}),
        "provenance": v1_snapshot.model_copy(update={"provenance": v2_snapshot().provenance}),
    }
    for snapshot in smuggled.values():
        assert failure_code(evaluate_v1, executor(), snapshot) == "invalid_input_snapshot"


class UnadmittedSnapshotV2(InputSnapshotV2):
    pass


class UnadmittedSnapshot(InputSnapshot):
    pass


def test_transport_refuses_a_type_it_does_not_admit_on_both_paths(executor, v1_snapshot):
    v2_subclass = UnadmittedSnapshotV2.model_validate(v2_snapshot().model_dump())
    v1_subclass = UnadmittedSnapshot.model_validate(v1_snapshot.model_dump())
    assert failure_code(evaluate_v2, executor(), v2_subclass) == "invalid_input_snapshot"
    assert failure_code(evaluate_v1, executor(), v1_subclass) == "invalid_input_snapshot"


def test_transport_writes_a_v2_snapshot_that_validates_back_unchanged():
    stream = io.BytesIO()
    writer = InputWriter(stream, lambda: None)
    writer.write_value(v2_snapshot())
    payload = json.loads(stream.getvalue())
    assert payload["schema_version"] == "2"
    assert InputSnapshotV2.model_validate(payload) == v2_snapshot()


@pytest.mark.parametrize(
    ("method", "payload", "code"),
    [
        (SuppliedValueFixture(), v2_snapshot, "input_schema_mismatch"),
        (ContextStatingFixture(), lambda: {**v2_snapshot().model_dump(mode="json"), "schema_version": "3"},
         "invalid_input_snapshot"),
        (ContextStatingFixture(), lambda: {**v2_snapshot().model_dump(mode="json"), "schema_version": ["2"]},
         "invalid_input_snapshot"),
    ],
)
def test_worker_validates_by_the_payload_version_before_comparing_the_descriptor(method, payload, code):
    document = payload()
    document = document if type(document) is dict else document.model_dump(mode="json")
    with pytest.raises(ExecutionError) as error:
        _validate_inputs(method, document, assumptions().model_dump(mode="json"))
    assert error.value.code == code
