"""Evaluate a v2 method on a resolved bundle slice and publish a v2 run.

The analysis service is the only caller (design, "The v2 path", row "Request"): it
builds an `EvaluationRequestV2` whose `resolved` source names a frozen bundle, the
child's slice and its predecessors. No public route constructs one, so a
caller-supplied number can never enter an analysis as a service result.

The flow mirrors the installed v1 orchestrator: check the request under the
authenticated principal, resolve the inputs inside the capacity slot and the
evaluation deadline, run the method in a bounded child, verify against the
independent reference, then publish within the remaining budget. The differences
are the v2 classes (each output carries the financial context its fingerprint
covers) and the source: the snapshot is resolved from the caller's own bundle, so
a foreign bundle is the same `BundleNotFound` as a missing one.

Predecessor references are resolved inside the same step: each parent run is read
from the v1 or v2 store under the principal (`service/predecessor_rows.py`) and
refused there, before any child starts, unless it may enter the child. Within the
slot this adds only file reads, as v1 acquisition does.

The executor must receive the listener's one `CapacityGate`, so a v2 child and a
v1 evaluation never run together on a host sized for one child. Resolution reads
the bundle file and publication writes the run with fsync; both block, so an
asynchronous caller runs `evaluate` in a worker thread, as the v1 route does.
"""

import os
import pickle
import stat
from collections.abc import Mapping
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from threading import Event
from time import monotonic

from ..contracts.common import require_subset
from ..contracts.descriptors import ModelDescriptor
from ..contracts.v2.inputs import EvaluationRequestV2, InputSnapshotV2, ResolvedSource
from ..contracts.v2.results import ModelRunV2
from ..models.protocol_v2 import ModelV2
from ..models.registry import ModelRegistry
from .evaluation import _RunContext
from .evidence_resolver import EvidenceSource, PredecessorRows, SliceTable, check_plan, resolve_owned_slice
from .evidence_store import FileEvidenceStore
from .execution import CapacityGate, ExecutionError, ModelExecutor, _remaining
from .issuer_bootstrap import installed_issuer_methods, open_v2_run_store
from .issuer_evaluation import evaluate_v2_in_child
from .orchestrator import MethodBinding, _bind, _principal, _validate_exceptions
from .ports import Principal
from .predecessor_rows import PredecessorResolver
from .run_store import FileRunStore, RunStoreError

EVIDENCE_DIRECTORY = "evidence"
_FIXTURE = ("test-only-context-sum", "1")


def installed_slice_tables() -> dict[tuple[str, str], tuple[SliceTable, ...]]:
    """The bundle tables each installed v2 method reads, keyed like `installed_issuer_methods()`.

    The test-only fixture adds same-context amounts, so it reads one capture of the
    cash-flow statement; mixing captures of one line would refuse the table.
    """
    return {_FIXTURE: (SliceTable(table_id="observations", statements=("cash_flow",), captures=("provider_api",)),)}


class ResolvedOrchestrator:
    """Service-internal evaluation of v2 methods on slices of the caller's frozen bundles."""

    def __init__(
        self,
        registry: ModelRegistry,
        bindings: Mapping[tuple[str, str], MethodBinding],
        tables: Mapping[tuple[str, str], tuple[SliceTable, ...]],
        evidence: EvidenceSource,
        run_root: str | Path,
        *,
        gate: CapacityGate,
        predecessor_rows: PredecessorRows | None = None,
        polars_threads: int = 1,
        timeout_seconds: float = 60,
    ) -> None:
        if not isinstance(gate, CapacityGate):
            raise TypeError("the listener's capacity gate is required")
        bindings = dict(bindings)
        self._methods = {
            key: _bind_v2(registry.resolve(*key), key, binding, tables.get(key, ()))
            for key, binding in bindings.items()
        }
        self._executor = ModelExecutor(
            registry, {key: binding.limits for key, binding in bindings.items()},
            polars_threads=polars_threads, timeout_seconds=timeout_seconds, gate=gate,
        )
        self._registry = registry
        self._evidence = evidence
        self._run_root = Path(run_root)
        self._store = open_v2_run_store(self._run_root)
        # v1 parents live in the installed v1 store on the run root, v2 parents beside it in `v2`.
        self._predecessor_rows = predecessor_rows or PredecessorResolver(
            FileRunStore(self._run_root), self._store, registry,
        )

    def evaluate(
        self, request: EvaluationRequestV2, principal: Principal, *, cancel: Event | None = None,
    ) -> ModelRunV2:
        started = monotonic()
        principal = _principal(principal)
        request = EvaluationRequestV2.model_validate(request)
        key = request.model_id, request.method_version
        if key not in self._methods:
            self._registry.resolve(*key)
            raise ExecutionError("missing_method_binding")
        descriptor, tables, job = self._methods[key]
        _validate_exceptions(request, principal, descriptor)
        # Refuse an unsafe run root before spending a child on a run that cannot be saved.
        _require_private_root(self._run_root)
        context = _RunContext(owner_id=principal.subject, created_at=datetime.now(UTC), exceptions=request.exceptions)
        wire, deadline = bytearray(), started

        def capture_result(payload: bytearray, execution_deadline: float) -> None:
            nonlocal wire, deadline
            wire, deadline = payload, execution_deadline

        run = self._executor._evaluate(
            *key, request.assumptions, started=started, cancel=cancel,
            prepare_inputs=partial(self._resolve, request.resolved, principal, descriptor.input_schema_id, tables),
            result_type=ModelRunV2, job_payload=job, context=context.model_dump(mode="json"),
            capture_result=capture_result,
        )
        _remaining(deadline, cancel)
        # The root may have changed while the child ran; the store checks only `v2` itself.
        _require_private_root(self._run_root)
        run_id = self._store._publish_evaluated(wire, principal, deadline=deadline, cancel=cancel)
        return run.model_copy(update={"run_id": run_id})

    def _resolve(
        self, source: ResolvedSource, principal: Principal, schema_id: str, tables: tuple[SliceTable, ...],
        deadline: float,
    ) -> InputSnapshotV2:
        return resolve_owned_slice(
            self._evidence, principal, source, tables, schema_id=schema_id, predecessor_rows=self._predecessor_rows,
        )


def open_resolved_orchestrator(run_root: str | Path, gate: CapacityGate) -> ResolvedOrchestrator:
    """Build the analysis service's orchestrator on the listener's run directory and gate.

    Bundles live in `<run_root>/evidence` and v2 runs in `<run_root>/v2`. The caller
    passes the gate `create_app` created, so v2 children share the v1 slot.
    """
    registry, bindings = installed_issuer_methods()
    root = Path(run_root)
    return ResolvedOrchestrator(
        registry, bindings, installed_slice_tables(), FileEvidenceStore(root / EVIDENCE_DIRECTORY), root, gate=gate,
    )


def _require_private_root(run_root: Path) -> None:
    """Require an existing run root, owned by the service user, that only it can write.

    The first v2 save creates `<run_root>/v2` with mode 0700, but missing parents
    would be created with the default mode, and the store's own check covers only
    `v2`. A root another user owns or can write would let them replace `v2` itself;
    the ownership rule is the one `open_v2_run_store` applies to `v2`.
    """
    try:
        fd = os.open(run_root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError:
        raise RunStoreError("the model run directory is missing or not a directory") from None
    try:
        info = os.fstat(fd)
    finally:
        os.close(fd)
    if info.st_uid != os.geteuid() or info.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
        raise RunStoreError("the model run directory must be owned by the service user and writable only by it")


def _bind_v2(
    model: ModelV2, key: tuple[str, str], binding: MethodBinding, tables: tuple[SliceTable, ...],
) -> tuple[ModelDescriptor, tuple[SliceTable, ...], bytes]:
    # The installed checks of descriptor, rules and reference apply unchanged; its v1 job is not used.
    descriptor, _ = _bind(model, key, binding)
    if descriptor.input_schema_version != "2":
        raise ValueError(f"{key[0]}@{key[1]} does not read version 2 snapshots")
    if not tables:
        raise ValueError(f"{key[0]}@{key[1]} has no slice table plan")
    check_plan(tables)
    require_subset(tuple(table.table_id for table in tables), set(descriptor.input_ids), "slice tables")
    job = partial(evaluate_v2_in_child, rules=binding.rules, reference=binding.reference, calculate=binding.calculate)
    return descriptor, tables, pickle.dumps(job)

