"""One capacity gate admits one child evaluation across the v1 and v2 executors.

The modeling listener runs on a host sized for one child process at a time. The
v2 path builds its own executor beside the installed v1 one, so a slot owned by
each executor would let a v1 and a v2 child run together and double the load the
listener was sized for. `create_app` therefore creates one gate and injects it
into every executor. A request that collides with a running child receives the
installed `capacity` refusal instead of queueing, and every way a child can end
must give the slot back.

The held children are real worker processes. Each one reports on a Unix socket
and then waits for the test's verdict, so the collision is observed while the
child is provably running; no sleep decides the order of events.
"""

import os
import socket
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from qopenbb_data.modeling.contracts.inputs import Assumption, AssumptionSet
from qopenbb_data.modeling.models.protocol_v2 import CandidateResultV2
from qopenbb_data.modeling.models.registry import ModelRegistry
from qopenbb_data.modeling.service import bootstrap, execution
from qopenbb_data.modeling.service.evaluation import EvaluationRequest
from qopenbb_data.modeling.service.execution import CapacityGate, ExecutionError, ExecutionLimits, ModelExecutor
from qopenbb_data.modeling.service.orchestrator import MethodBinding, Orchestrator
from qopenbb_data.modeling.service.ports import Principal
from qopenbb_data.modeling.service.run_store import FileRunStore
from test_execution_v2_snapshots import V1_METHOD, V2_METHOD, ContextStatingFixture, v2_snapshot
from test_model_registry import SuppliedValueFixture
from test_model_registry import inputs as shared_snapshot_fixture

v1_snapshot = shared_snapshot_fixture

OWNER = Principal(subject="analyst")
V1_VALUE = Decimal("12345678901234.0025")
V2_REVENUE = Decimal("36800.25")
HANDSHAKE_SECONDS = 15


def hold_if_asked(address: str, assumptions: AssumptionSet) -> None:
    """Child side: report the PID, then finish or fail as the parent decides."""
    if not any(item.assumption_id == "hold" and item.value for item in assumptions.assumptions):
        return
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as channel:
        channel.connect(address)
        channel.sendall(str(os.getpid()).encode())
        verdict = channel.recv(16)
    if verdict != b"finish":
        raise RuntimeError("test-only failure requested by the parent")


class HeldSuppliedValue(SuppliedValueFixture):
    """Test-only v1 method that can be held open by the parent."""

    def __init__(self, address: str) -> None:
        super().__init__()
        self.address = address

    def calculate(self, inputs, assumptions):
        hold_if_asked(self.address, assumptions)
        return super().calculate(inputs, assumptions)


class HeldContextStating(ContextStatingFixture):
    """Test-only v2 method that can be held open by the parent."""

    def __init__(self, address: str) -> None:
        super().__init__()
        self.address = address

    def calculate(self, inputs, assumptions):
        hold_if_asked(self.address, assumptions)
        return super().calculate(inputs, assumptions)


def one_period(inputs, assumptions):
    return 1, 1


def limits():
    return ExecutionLimits(4, 1, 1, measure_dimensions=one_period)


def assumption_set(effective_date: date, *, hold: bool) -> AssumptionSet:
    held = Assumption(
        assumption_id="hold", value_type="boolean", value=True, origin="method_default",
        rationale="Test-only instruction to wait for the parent's verdict",
    )
    return AssumptionSet(version="1", effective_date=effective_date, assumptions=(held,) if hold else ())


class Latch:
    """Parent side of the socket on which a held child reports that it is running."""

    def __init__(self, directory: str) -> None:
        # A Unix socket path is limited to about 100 bytes, so it lives in a short temporary directory.
        self.address = os.path.join(directory, "latch")
        self._server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._server.bind(self.address)
        self._server.listen()
        self._server.settimeout(HANDSHAKE_SECONDS)

    def running_child(self) -> tuple[socket.socket, int]:
        connection, _ = self._server.accept()
        connection.settimeout(HANDSHAKE_SECONDS)
        return connection, int(connection.recv(32))

    def close(self) -> None:
        self._server.close()


@pytest.fixture
def latch(monkeypatch):
    # The child unpickles the test-only methods, so it imports them from this directory.
    child_paths = [str(Path(__file__).resolve().parent)]
    if python_path := os.environ.get("PYTHONPATH"):
        child_paths.append(python_path)
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(child_paths))
    with tempfile.TemporaryDirectory(prefix="gate-") as directory:
        opened = Latch(directory)
        try:
            yield opened
        finally:
            opened.close()


@pytest.fixture
def clock(monkeypatch):
    """Shift the executor's monotonic clock so a timeout happens on demand, not after a wait."""
    real = execution.monotonic
    offset = [0.0]
    monkeypatch.setattr(execution, "monotonic", lambda: real() + offset[0])
    return offset


def v1_executor(latch, **options):
    return ModelExecutor(ModelRegistry((HeldSuppliedValue(latch.address),)), {V1_METHOD: limits()}, **options)


def v2_executor(latch, **options):
    return ModelExecutor(ModelRegistry((HeldContextStating(latch.address),)), {V2_METHOD: limits()}, **options)


def run_v1(executor, snapshot, *, hold=False, cancel=None):
    result = executor.evaluate(
        *V1_METHOD, snapshot, assumption_set(date(2024, 1, 2), hold=hold), cancel=cancel
    )
    return result.outputs[0].value


def run_v2(executor, _v1_snapshot=None, *, hold=False, cancel=None):
    # The candidate seam the 2.1 and 2.2 tests use; the v2 orchestrator is task 3.2.
    result = executor._evaluate(
        *V2_METHOD, assumption_set(date(2026, 12, 3), hold=hold), started=execution.monotonic(),
        cancel=cancel, prepare_inputs=lambda deadline: v2_snapshot(), result_type=CandidateResultV2,
    )
    return result.outputs[0].value


def refusal(call, *args):
    with pytest.raises(ExecutionError) as error:
        call(*args)
    return error.value.code


SIDES = {"v1": (v1_executor, run_v1, V1_VALUE), "v2": (v2_executor, run_v2, V2_REVENUE)}


@pytest.mark.parametrize(("held", "other"), [("v2", "v1"), ("v1", "v2")])
def test_a_running_child_on_one_executor_refuses_the_other_until_it_finishes(latch, v1_snapshot, held, other):
    gate = CapacityGate()
    build_held, run_held, held_value = SIDES[held]
    build_other, run_other, other_value = SIDES[other]
    holding, colliding = build_held(latch, gate=gate), build_other(latch, gate=gate)
    with ThreadPoolExecutor(max_workers=1) as caller:
        running = caller.submit(run_held, holding, v1_snapshot, hold=True)
        connection, _ = latch.running_child()
        with connection:
            assert refusal(run_other, colliding, v1_snapshot) == "capacity"
            assert refusal(run_held, holding, v1_snapshot) == "capacity"
            connection.sendall(b"finish")
            assert running.result(timeout=HANDSHAKE_SECONDS) == held_value
    assert run_other(colliding, v1_snapshot) == other_value
    assert run_held(holding, v1_snapshot) == held_value


def end_by_failure(connection, cancel, clock):
    connection.sendall(b"fail")
    return "execution_failed"


def end_by_cancellation(connection, cancel, clock):
    cancel.set()
    return "cancelled"


def end_by_timeout(connection, cancel, clock):
    clock[0] += 3600
    return "timeout"


@pytest.mark.parametrize("end", [end_by_failure, end_by_cancellation, end_by_timeout], ids=lambda end: end.__name__)
@pytest.mark.parametrize("held", ["v1", "v2"])
def test_every_way_a_child_ends_releases_the_shared_slot(latch, clock, v1_snapshot, held, end):
    gate = CapacityGate()
    executors = {side: build(latch, gate=gate) for side, (build, _, _) in SIDES.items()}
    _, run_held, _ = SIDES[held]
    other = "v2" if held == "v1" else "v1"
    cancel = threading.Event()
    with ThreadPoolExecutor(max_workers=1) as caller:
        running = caller.submit(run_held, executors[held], v1_snapshot, hold=True, cancel=cancel)
        connection, pid = latch.running_child()
        with connection:
            assert refusal(SIDES[other][1], executors[other], v1_snapshot) == "capacity"
            expected = end(connection, cancel, clock)
            with pytest.raises(ExecutionError) as error:
                running.result(timeout=HANDSHAKE_SECONDS)
            assert error.value.code == expected
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)
    for side, (_, run, value) in SIDES.items():
        assert run(executors[side], v1_snapshot) == value


def test_executors_without_a_shared_gate_keep_their_own_slot(latch, v1_snapshot):
    """Why injection matters: separately built executors run a v1 and a v2 child together."""
    holding, independent = v2_executor(latch), v1_executor(latch)
    with ThreadPoolExecutor(max_workers=1) as caller:
        running = caller.submit(run_v2, holding, hold=True)
        connection, _ = latch.running_child()
        with connection:
            assert run_v1(independent, v1_snapshot) == V1_VALUE
            # An executor built without a gate still refuses a second child of its own.
            assert refusal(run_v2, holding) == "capacity"
            connection.sendall(b"finish")
            assert running.result(timeout=HANDSHAKE_SECONDS) == V2_REVENUE


def test_gate_refuses_beyond_its_slots_and_rejects_conflicting_configuration(latch):
    gate = CapacityGate(2)
    gate.admit()
    gate.admit()
    with pytest.raises(ExecutionError, match="^capacity$"):
        gate.admit()
    gate.release()
    gate.admit()
    gate.release()
    gate.release()
    with pytest.raises(ValueError):
        gate.release()
    for capacity in (0, -1, 1.0, True):
        with pytest.raises(ValueError):
            CapacityGate(capacity)
    with pytest.raises(ValueError, match="^thread budget and capacity must be positive integers$"):
        v1_executor(latch, capacity=0)
    # The shared gate alone decides how many children run; a second count would be ambiguous.
    with pytest.raises(ValueError, match="gate"):
        v1_executor(latch, gate=CapacityGate(), capacity=1)


def orchestrator(tmp_path, latch, **options):
    binding = MethodBinding(limits())
    return Orchestrator(
        ModelRegistry((HeldSuppliedValue(latch.address),)), {V1_METHOD: binding},
        FileRunStore(tmp_path / "runs"), **options,
    )


def supplied_request(snapshot):
    return EvaluationRequest(
        model_id=V1_METHOD[0], method_version=V1_METHOD[1], inputs=snapshot,
        assumptions=assumption_set(date(2024, 1, 2), hold=False),
    )


def test_orchestrator_forwards_the_gate_it_is_given_and_builds_its_own_otherwise(tmp_path, latch, v1_snapshot):
    gate = CapacityGate()
    shared = orchestrator(tmp_path, latch, gate=gate)
    assert shared._executor._gate is gate
    gate.admit()
    try:
        with pytest.raises(ExecutionError, match="^capacity$"):
            shared.evaluate(supplied_request(v1_snapshot), OWNER)
    finally:
        gate.release()
    assert shared.evaluate(supplied_request(v1_snapshot), OWNER).outputs[0].value == V1_VALUE
    first, second = orchestrator(tmp_path, latch), orchestrator(tmp_path, latch)
    assert type(first._executor._gate) is CapacityGate
    assert first._executor._gate is not second._executor._gate
    assert first._executor._gate is not gate
    with pytest.raises(ValueError, match="gate"):
        orchestrator(tmp_path, latch, gate=gate, capacity=1)


def test_create_app_creates_one_gate_and_gives_it_to_the_v1_orchestrator(monkeypatch, tmp_path, latch, v1_snapshot):
    from test_model_http import Verifier

    created, built = [], []
    construct = CapacityGate.__init__

    def recording_gate(self, *args, **kwargs):
        construct(self, *args, **kwargs)
        created.append(self)

    class RecordingOrchestrator(Orchestrator):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            built.append((self, kwargs))

    monkeypatch.setattr(CapacityGate, "__init__", recording_gate)
    monkeypatch.setattr(bootstrap, "Orchestrator", RecordingOrchestrator)
    monkeypatch.setattr(bootstrap, "_INSTALLED_METHODS", ((HeldSuppliedValue(latch.address), MethodBinding(limits())),))
    monkeypatch.setattr(bootstrap.IdentityVerifier, "from_env", Verifier)
    monkeypatch.setenv("QOPENBB_MODEL_RUN_DIR", str(tmp_path / "runs"))
    bootstrap.create_app()
    (gate,) = created
    ((service, arguments),) = built
    assert arguments["gate"] is gate
    assert service._executor._gate is gate
    gate.admit()
    try:
        with pytest.raises(ExecutionError, match="^capacity$"):
            service.evaluate(supplied_request(v1_snapshot), OWNER)
    finally:
        gate.release()
    assert service.evaluate(supplied_request(v1_snapshot), OWNER).outputs[0].value == V1_VALUE
