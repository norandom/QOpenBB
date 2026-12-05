"""Synchronous, bounded execution of installed supplied-input model methods."""

import os
import pickle
import signal
import subprocess
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from functools import partial
from math import isfinite
from tempfile import TemporaryFile
from threading import BoundedSemaphore, Event
from time import monotonic, sleep
from typing import BinaryIO, TypeVar

from pydantic import ValidationError

from ..contracts.common import Contract
from ..contracts.inputs import AssumptionSet, InputSnapshot
from ..models.protocol import CandidateResult
from ..models.registry import ModelRegistry
from .execution_transport import (
    CHUNK_BYTES,
    MAX_RESULT_BYTES,
    InputWriter,
    InvalidWireValue,
    RequestTooLarge,
)

_Result = TypeVar("_Result", bound=Contract)
_NO_JOB = pickle.dumps(None)

_WORKER_FAILURES = {
    2: "unsupported_numeric_conversion",
    3: "invalid_input_snapshot",
    4: "invalid_assumptions",
    5: "input_schema_mismatch",
    6: "row_limit",
    7: "horizon_limit",
    8: "scenario_limit",
    9: "result_limit",
}


class ExecutionError(RuntimeError):
    """Stable failure code for the service boundary."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


def _positive_int(value: int) -> bool:
    return type(value) is int and value > 0


def _positive_timeout(value: float) -> bool:
    return type(value) in (float, int) and 0 < value and isfinite(value)


class CapacityGate:
    """Process-local admission for child evaluations, shared by every executor.

    The listener's host is sized for a fixed number of concurrent children, not
    for a number per executor. Every executor `create_app` builds must receive its
    one gate, so that a v2 child occupies the same slot a v1 evaluation needs.
    A request that finds no free slot is refused with `capacity` instead of
    queued: the caller retries, and the 60 second child timeout bounds the wait.
    """

    def __init__(self, capacity: int = 1) -> None:
        if not _positive_int(capacity):
            raise ValueError("capacity must be a positive integer")
        self._slots = BoundedSemaphore(capacity)

    def admit(self) -> None:
        """Take a slot without waiting, or raise the installed `capacity` refusal."""
        if not self._slots.acquire(blocking=False):
            raise ExecutionError("capacity")

    def release(self) -> None:
        self._slots.release()


@dataclass(frozen=True)
class ExecutionLimits:
    """Execution metadata declared alongside an installed model version.

    The sizing callback returns horizon in the method's declared periods and
    the number of scenarios to evaluate.
    """

    max_rows: int
    max_horizon: int
    max_scenarios: int
    timeout_seconds: float | None = None
    measure_dimensions: Callable[[InputSnapshot, AssumptionSet], tuple[int, int]] = (
        field(kw_only=True)
    )

    def __post_init__(self) -> None:
        if not callable(self.measure_dimensions):
            raise TypeError("method sizing callback is required")
        if not all(
            map(_positive_int, (self.max_rows, self.max_horizon, self.max_scenarios))
        ):
            raise ValueError("method limits must be positive integers")
        if self.timeout_seconds is not None and not _positive_timeout(
            self.timeout_seconds
        ):
            raise ValueError("method timeout must be finite and positive")

    def check(self, inputs: InputSnapshot, assumptions: AssumptionSet) -> None:
        if sum(len(table.rows) for table in inputs.tables) > self.max_rows:
            raise ExecutionError("row_limit")
        horizon, scenarios = self.measure_dimensions(inputs, assumptions)
        if not _positive_int(horizon) or horizon > self.max_horizon:
            raise ExecutionError("horizon_limit")
        if not _positive_int(scenarios) or scenarios > self.max_scenarios:
            raise ExecutionError("scenario_limit")


class ModelExecutor:
    """Evaluate installed methods in child processes admitted by a capacity gate.

    Installed methods and sizing callbacks must be importable and picklable.
    The child measures the same validated inputs and assumptions it supplies
    to the calculation.
    """

    def __init__(
        self,
        registry: ModelRegistry,
        limits: Mapping[tuple[str, str], ExecutionLimits],
        *,
        polars_threads: int = 1,
        timeout_seconds: float = 60,
        capacity: int | None = None,
        gate: CapacityGate | None = None,
    ) -> None:
        if not _positive_int(polars_threads) or (
            capacity is not None and not _positive_int(capacity)
        ):
            raise ValueError("thread budget and capacity must be positive integers")
        if not _positive_timeout(timeout_seconds):
            raise ValueError("service timeout must be finite and positive")
        if gate is not None and capacity is not None:
            raise ValueError("an injected gate sets its own capacity")
        self._registry = registry
        self._methods = {
            key: (
                pickle.dumps((registry.resolve(*key), policy)),
                policy.timeout_seconds,
            )
            for key, policy in limits.items()
        }
        self._polars_threads = polars_threads
        self._timeout_seconds = timeout_seconds
        # Without an injected gate this executor keeps its own slot, as before
        # the v2 path existed; `create_app` injects the one gate it shares.
        self._gate = gate if gate is not None else CapacityGate(1 if capacity is None else capacity)

    def evaluate(
        self,
        model_id: str,
        method_version: str,
        inputs: InputSnapshot,
        assumptions: AssumptionSet,
        *,
        cancel: Event | None = None,
    ) -> CandidateResult:
        return self._evaluate(
            model_id,
            method_version,
            assumptions,
            started=monotonic(),
            cancel=cancel,
            prepare_inputs=lambda deadline: inputs,
            result_type=CandidateResult,
        )

    def _evaluate(
        self,
        model_id: str,
        method_version: str,
        assumptions: AssumptionSet,
        *,
        started: float,
        cancel: Event | None,
        prepare_inputs: Callable[[float], InputSnapshot],
        result_type: type[_Result],
        job_payload: bytes = _NO_JOB,
        context: dict | None = None,
        capture_result: Callable[[bytearray, float], None] | None = None,
    ) -> _Result:
        self._gate.admit()
        try:
            _remaining(started + self._timeout_seconds, cancel)
            configured = self._methods.get((model_id, method_version))
            if configured is None:
                self._registry.resolve(model_id, method_version)
                raise ExecutionError("missing_limits")
            method_payload, method_timeout = configured
            timeout = min(
                self._timeout_seconds, method_timeout or self._timeout_seconds
            )
            deadline = started + timeout
            _remaining(deadline, cancel)
            inputs = prepare_inputs(deadline)
            return self._execute(
                method_payload,
                inputs,
                assumptions,
                deadline,
                cancel,
                result_type=result_type,
                job_payload=job_payload,
                context=context,
                capture_result=capture_result,
            )
        finally:
            self._gate.release()

    def _execute(
        self,
        method_payload: bytes,
        inputs: InputSnapshot,
        assumptions: AssumptionSet,
        deadline: float,
        cancel: Event | None,
        *,
        result_type: type[_Result],
        job_payload: bytes,
        context: dict | None,
        capture_result: Callable[[bytearray, float], None] | None,
    ) -> _Result:
        try:
            checkpoint = partial(_remaining, deadline, cancel)
            checkpoint()
            # File-backed IPC lets the parent enforce the deadline independently
            # of how much input the child has read or output it has written.
            with TemporaryFile() as request, TemporaryFile() as response:
                for payload in (method_payload, job_payload):
                    for offset in range(0, len(payload), CHUNK_BYTES):
                        checkpoint()
                        request.write(payload[offset : offset + CHUNK_BYTES])
                writer = InputWriter(request, checkpoint)
                _write_contract(writer, inputs, "invalid_input_snapshot")
                _write_contract(writer, assumptions, "invalid_assumptions")
                if context is not None:
                    _write_contract(writer, context, "invalid_run_context")
                checkpoint()
                request.seek(0)
                self._run_child(request, response, deadline, cancel)
                response.seek(0)
                payload = _read_result(response, checkpoint)
                result = result_type.model_validate_json(payload)
                checkpoint()
                if capture_result is not None:
                    capture_result(payload, deadline)
                return result
        except (
            OSError,
            pickle.PickleError,
            TypeError,
            AttributeError,
            ValidationError,
        ):
            raise ExecutionError("execution_failed") from None

    def _run_child(
        self,
        request: BinaryIO,
        response: BinaryIO,
        deadline: float,
        cancel: Event | None,
    ) -> None:
        # A fresh interpreter gets its budget before importing service or model
        # code, even if the parent already initialized its own Polars pool.
        with subprocess.Popen(
            [sys.executable, "-m", f"{__package__}.execution_worker"],
            stdin=request,
            stdout=response,
            stderr=subprocess.DEVNULL,
            start_new_session=os.name == "posix",
            env={**os.environ, "POLARS_MAX_THREADS": str(self._polars_threads)},
        ) as child:
            try:
                _await_exit(child, deadline, cancel)
            finally:
                _stop_child(child)
                status = child.wait()
        if status != 0:
            raise ExecutionError(_WORKER_FAILURES.get(status, "execution_failed"))


def _write_contract(writer: InputWriter, value: object, code: str) -> None:
    try:
        writer.write_value(value)
        writer.end_document()
    except InvalidWireValue:
        raise ExecutionError(code) from None
    except RequestTooLarge:
        raise ExecutionError("request_limit") from None


def _read_result(stream: BinaryIO, checkpoint: Callable[[], object]) -> bytearray:
    payload = bytearray()
    while True:
        checkpoint()
        chunk = stream.read(min(CHUNK_BYTES, MAX_RESULT_BYTES - len(payload) + 1))
        if not chunk:
            return payload
        payload.extend(chunk)
        if len(payload) > MAX_RESULT_BYTES:
            raise ExecutionError("result_limit")


def _stop_child(child: subprocess.Popen) -> None:
    if os.name != "posix":
        child.kill()
        return
    # Normal subprocesses inherit this session's process group and can
    # outlive its leader even when the worker returns a valid result.
    try:
        os.killpg(child.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def _remaining(deadline: float, cancel: Event | None) -> float:
    if cancel is not None and cancel.is_set():
        raise ExecutionError("cancelled")
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise ExecutionError("timeout")
    return remaining


def _await_exit(child: subprocess.Popen, deadline: float, cancel: Event | None) -> None:
    if hasattr(os, "waitid") and hasattr(os, "WNOWAIT"):
        # Keep the leader's PID reserved until its group has been signalled.
        flags = os.WEXITED | os.WNOHANG | os.WNOWAIT
        while True:
            remaining = _remaining(deadline, cancel)
            if os.waitid(os.P_PID, child.pid, flags) is not None:
                _remaining(deadline, cancel)
                return
            sleep(min(remaining, 0.05))

    while True:
        remaining = _remaining(deadline, cancel)
        try:
            child.wait(
                timeout=min(remaining, 0.05) if cancel is not None else remaining
            )
        except subprocess.TimeoutExpired:
            continue
        _remaining(deadline, cancel)
        return
