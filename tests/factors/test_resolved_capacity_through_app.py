"""A v2 child and a v1 evaluation through the listener share one capacity slot.

The listener's host is sized for one child at a time (design, "Capacity"). The
analysis service's resolved orchestrator is built by `open_resolved_orchestrator`
with the gate `create_app` creates, so while either side runs a child the other
receives the installed `capacity` refusal instead of a second process. The held
children are real worker processes that report on a Unix socket and wait for the
test's verdict, as in `test_shared_capacity_gate`; no sleep decides the order.
"""

import json
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pytest
from qopenbb_data.modeling.models.issuer.fixture_sum import FIXTURE_MAX_ROWS
from qopenbb_data.modeling.models.registry import ModelRegistry
from qopenbb_data.modeling.service import bootstrap, resolved_orchestrator
from qopenbb_data.modeling.service.evaluation import EvaluationRequest
from qopenbb_data.modeling.service.evidence_store import FileEvidenceStore
from qopenbb_data.modeling.service.execution import CapacityGate, ExecutionError, ExecutionLimits
from qopenbb_data.modeling.service.orchestrator import MethodBinding
from qopenbb_data.modeling.verification.issuer.fixture_sum_reference import fixture_sum_reference
from test_evidence_slice_resolution import synthetic_bundle
from test_model_identity import ENV
from test_model_registry import inputs as shared_snapshot_fixture
from test_resolved_orchestration import FIXTURE, FY2024_TOTAL, OWNER, HeldContextSum, one_period, request
from test_shared_capacity_gate import (
    HANDSHAKE_SECONDS,
    V1_METHOD,
    V1_VALUE,
    HeldSuppliedValue,
    Latch,
    assumption_set,
    limits,
)
from test_v2_discovery_and_run_reader import exchange, signed

v1_snapshot = shared_snapshot_fixture

@pytest.fixture
def latch(monkeypatch):
    import os
    from pathlib import Path

    paths = [str(Path(__file__).resolve().parent)]
    if python_path := os.environ.get("PYTHONPATH"):
        paths.append(python_path)
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(paths))
    with tempfile.TemporaryDirectory(prefix="appgate-") as directory:
        opened = Latch(directory)
        try:
            yield opened
        finally:
            opened.close()


@pytest.fixture
def listener(monkeypatch, tmp_path, latch):
    """Start the real application with held test methods and return it, its gate and the v2 service."""
    created = []
    construct = CapacityGate.__init__

    def recording_gate(self, *args, **kwargs):
        construct(self, *args, **kwargs)
        created.append(self)

    def held_issuer_methods():
        binding = MethodBinding(
            ExecutionLimits(FIXTURE_MAX_ROWS, 1, 1, measure_dimensions=one_period), reference=fixture_sum_reference(),
        )
        return ModelRegistry((HeldContextSum(latch.address),)), {FIXTURE: binding}

    monkeypatch.setattr(CapacityGate, "__init__", recording_gate)
    monkeypatch.setattr(bootstrap, "_INSTALLED_METHODS", ((HeldSuppliedValue(latch.address), MethodBinding(limits())),))
    monkeypatch.setattr(resolved_orchestrator, "installed_issuer_methods", held_issuer_methods)
    for name, value in ENV.items():
        monkeypatch.setenv(name, value)
    root = tmp_path / "runs"
    root.mkdir(mode=0o700)
    monkeypatch.setenv("QOPENBB_MODEL_RUN_DIR", str(root))
    app = bootstrap.create_app()
    (gate,) = created
    service = resolved_orchestrator.open_resolved_orchestrator(root, gate)
    FileEvidenceStore(root / resolved_orchestrator.EVIDENCE_DIRECTORY).save(synthetic_bundle(), OWNER)
    return app, gate, service


def v1_body(*, hold, v1_snapshot):
    return EvaluationRequest(
        model_id=V1_METHOD[0], method_version=V1_METHOD[1], inputs=v1_snapshot,
        assumptions=assumption_set(date(2024, 1, 2), hold=hold),
    ).model_dump_json().encode()


def post_v1(app, body):
    status, payload = exchange(app, "POST", "/modeling/v1/evaluations", signed(OWNER.subject), body)
    return status, json.loads(payload)


def test_the_factory_receives_the_application_gate(listener):
    _, gate, service = listener
    assert service._executor._gate is gate


def test_a_held_v2_child_refuses_a_v1_evaluation_through_the_application(listener, latch, v1_snapshot):
    app, _, service = listener
    with ThreadPoolExecutor(max_workers=1) as caller:
        running = caller.submit(service.evaluate, request(hold=True), OWNER)
        connection, _ = latch.running_child()
        with connection:
            status, refusal = post_v1(app, v1_body(hold=False, v1_snapshot=v1_snapshot))
            assert (status, refusal["code"]) == (503, "capacity")
            connection.sendall(b"finish")
            assert running.result(timeout=HANDSHAKE_SECONDS).outputs[0].value == FY2024_TOTAL
    status, run = post_v1(app, v1_body(hold=False, v1_snapshot=v1_snapshot))
    assert status == 200 and run["outputs"][0]["value"] == str(V1_VALUE)


def test_a_held_v1_evaluation_through_the_application_refuses_a_v2_child(listener, latch, v1_snapshot):
    app, _, service = listener
    with ThreadPoolExecutor(max_workers=1) as caller:
        running = caller.submit(post_v1, app, v1_body(hold=True, v1_snapshot=v1_snapshot))
        connection, _ = latch.running_child()
        with connection:
            with pytest.raises(ExecutionError, match="^capacity$"):
                service.evaluate(request(), OWNER)
            connection.sendall(b"finish")
            status, run = running.result(timeout=HANDSHAKE_SECONDS)
            assert status == 200 and run["outputs"][0]["value"] == str(V1_VALUE)
    assert service.evaluate(request(), OWNER).outputs[0].value == FY2024_TOTAL
