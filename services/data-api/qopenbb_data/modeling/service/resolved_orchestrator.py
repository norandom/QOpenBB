"""Evaluate a v2 method on a resolved bundle slice and publish its run.

The analysis service is the only caller (design, "The v2 path", row "Request"): it
builds an `EvaluationRequestV2` whose `resolved` source names a frozen bundle, the
child's slice and its predecessors. No public route constructs one, so a
caller-supplied number can never enter an analysis as a service result.

The flow mirrors the installed v1 orchestrator: check the request under the
authenticated principal, resolve the inputs inside the capacity slot and the
evaluation deadline, run the method in a bounded child, verify against the
independent reference, then publish within the remaining budget. The snapshot is
resolved from the caller's own `equity_evidence@2` bundle, so a foreign bundle is
the same `BundleNotFound` as a missing one.

Predecessor references are resolved inside the same step: each parent run is read
from the run store under the principal (`service/predecessor_rows.py`) and
refused there, before any child starts, unless it may enter the child. Under owner
decision 115, only v2 methods are bound and evaluated here; legacy v1 bundle-slice
execution is retired while public `/modeling/v1` stays untouched.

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
from ..contracts.inputs import AssumptionSet
from ..contracts.v2.inputs import EvaluationRequestV2, InputSnapshotV2, ObservationTableV2, ResolvedSource
from ..contracts.v2.results import ModelRunV2
from ..models.protocol_v2 import ModelV2
from ..models.registry import ModelRegistry
from .evaluation import _RunContext
from .evidence_resolver import EvidenceSource, PredecessorRows, check_plan, resolve_owned_slice
from .evidence_slice_tables import SliceTable
from .evidence_store import FileEvidenceStore
from .execution import CapacityGate, ExecutionError, ModelExecutor, _remaining
from .issuer_annual_slice import annual_mappers
from .issuer_bootstrap import installed_issuer_methods, open_v2_run_store
from .issuer_evaluation import evaluate_v2_in_child
from .orchestrator import MethodBinding, _bind, _principal, _validate_exceptions
from .ports import Principal
from .predecessor_rows import PredecessorResolver
from .run_store import FileRunStore, RunStoreError

EVIDENCE_DIRECTORY = "evidence"
_FIXTURE = ("test-only-context-sum", "1")
_ANNUAL_FCF = ("issuer_annual_fcf", "1")
_VALUATION = ("issuer_fcf_valuation", "1")
_EQUITY_YIELD = ("issuer_equity_fcf_yield", "1")
_STATEMENTS = (
    "balance_sheet",
    "income_statement",
    "cash_flow",
    "comprehensive_income",
    "equity_changes",
    "note",
    "supplementary",
)
_TABLE_KEYS = ("entity_id", "metric_id", "observation_date", "published_at")
_UNPOPULATED_GRAIN = "Declared method table unpopulated because the slice table plan omits it."
_UNPOPULATED_QUERY = "unpopulated: slice table plan omits this table"


def installed_slice_tables() -> dict[tuple[str, str], tuple[SliceTable, ...]]:
    """The bundle tables each installed v2 method reads, keyed like `installed_issuer_methods()`.

    Under owner decisions 111, 114 and 115:
    - `test-only-context-sum@1` reads annual `provider_api` cash-flow rows into `observations`.
    - `issuer_annual_fcf@1` reads mapped provider rows and report disclosures into `house_lines`,
      parsed `issuer_report` anchors into `anchors` (both admitting interim rows),
      and nullable predecessor rows into `last_actual_year`.
    - `issuer_fcf_valuation@1` reads five nullable predecessor-only tables
      (`annual_fcf_year_1` to `annual_fcf_year_5`), one per forecast year.
    - `issuer_equity_fcf_yield@1` reads nullable predecessor rows into `annual_fcf`,
      consolidated listed market rows across all share classes into `market`, and
      parsed `issuer_report` share counts (`shares_outstanding.*`) into `share_counts`.
    """
    consolidated = ("issuer_consolidated",)
    return {
        _FIXTURE: (SliceTable(table_id="observations", statements=("cash_flow",), captures=("provider_api",)),),
        _ANNUAL_FCF: (
            SliceTable(table_id="house_lines", statements=("balance_sheet", "income_statement", "cash_flow", "note"),
                       captures=("provider_api", "issuer_report"), include_interim=True),
            SliceTable(table_id="anchors", statements=("supplementary",), captures=("issuer_report",), include_interim=True),
            SliceTable(table_id="last_actual_year", predecessors=True, nullable=True),
        ),
        _VALUATION: tuple(
            SliceTable(table_id=f"annual_fcf_year_{number}", predecessors=True, nullable=True)
            for number in range(1, 6)
        ),
        _EQUITY_YIELD: (
            SliceTable(table_id="annual_fcf", predecessors=True, nullable=True),
            SliceTable(table_id="market", statements=("market",), captures=("provider_api",), perimeters=consolidated),
            SliceTable(
                table_id="share_counts",
                statements=_STATEMENTS,
                captures=("issuer_report",),
                metric_prefixes=("shares_outstanding.",),
                include_interim=True,
            ),
        ),
    }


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
            key: _bind_resolved(registry.resolve(*key), key, binding, tables.get(key, ()))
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
        # Keep the v1 store reader for PredecessorResolver so caller-supplied v1 runs remain explicitly refused.
        self._predecessor_rows = predecessor_rows or PredecessorResolver(
            FileRunStore(self._run_root), self._store, registry,
        )

    def evaluate(
        self, request: EvaluationRequestV2, principal: Principal, *, cancel: Event | None = None,
    ) -> ModelRunV2:
        """Return the published `ModelRunV2` for a resolved bundle slice."""
        started = monotonic()
        principal = _principal(principal)
        request = EvaluationRequestV2.model_validate(request)
        key = request.model_id, request.method_version
        if key not in self._methods:
            self._registry.resolve(*key)
            raise ExecutionError("missing_method_binding")
        descriptor, tables, job = self._methods[key]
        _validate_exceptions(request, principal, descriptor)
        _require_private_root(self._run_root)
        context = _RunContext(owner_id=principal.subject, created_at=datetime.now(UTC), exceptions=request.exceptions)
        wire, deadline = bytearray(), started

        def capture_result(payload: bytearray, execution_deadline: float) -> None:
            nonlocal wire, deadline
            wire, deadline = payload, execution_deadline

        prepare_inputs = partial(self._resolve_v2, request.resolved, principal, descriptor, tables, request.assumptions)
        run = self._executor._evaluate(
            *key, request.assumptions, started=started, cancel=cancel,
            prepare_inputs=prepare_inputs,
            result_type=ModelRunV2, job_payload=job, context=context.model_dump(mode="json"),
            capture_result=capture_result,
        )
        _remaining(deadline, cancel)
        _require_private_root(self._run_root)
        run_id = self._store._publish_evaluated(wire, principal, deadline=deadline, cancel=cancel)
        return run.model_copy(update={"run_id": run_id})

    def _resolve_v2(
        self, source: ResolvedSource, principal: Principal, descriptor: ModelDescriptor,
        tables: tuple[SliceTable, ...], assumptions: AssumptionSet, deadline: float,
    ) -> InputSnapshotV2:
        snapshot = self._resolve(source, principal, descriptor.input_schema_id, tables, deadline,
                                 assumptions=assumptions, annual=(descriptor.model_id, descriptor.method_version) == _ANNUAL_FCF)
        return _complete_declared_tables(snapshot, descriptor.input_ids)

    def _resolve(
        self, source: ResolvedSource, principal: Principal, schema_id: str, tables: tuple[SliceTable, ...],
        deadline: float, *, assumptions: AssumptionSet, annual: bool,
    ) -> InputSnapshotV2:
        return resolve_owned_slice(
            self._evidence, principal, source, tables, schema_id=schema_id, predecessor_rows=self._predecessor_rows,
            table_mappers=annual_mappers(source.slice, assumptions) if annual else None,
        )


def _complete_declared_tables(snapshot: InputSnapshotV2, input_ids: tuple[str, ...]) -> InputSnapshotV2:
    """Emit empty non-nullable tables for any declared method input omitted from a slice plan."""
    missing = sorted(set(input_ids) - {table.table_id for table in snapshot.tables})
    if not missing:
        return snapshot
    added = tuple(
        ObservationTableV2(table_id=name, grain=_UNPOPULATED_GRAIN, keys=_TABLE_KEYS, nullable=False, rows=())
        for name in missing
    )
    document = snapshot.model_dump()
    document["tables"] = tuple(
        table.model_dump() for table in sorted((*snapshot.tables, *added), key=lambda item: item.table_id)
    )
    other_query = tuple(entry for entry in snapshot.provenance.query if not entry[0].startswith("table."))
    table_query = tuple(entry for entry in snapshot.provenance.query if entry[0].startswith("table."))
    added_query = tuple((f"table.{name}", _UNPOPULATED_QUERY) for name in missing)
    document["provenance"]["query"] = (*other_query, *sorted((*table_query, *added_query), key=lambda entry: entry[0]))
    return InputSnapshotV2.model_validate(document)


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
    """Require an existing run root, owned by the service user, that only it can write."""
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


def _bind_resolved(
    model: ModelV2, key: tuple[str, str], binding: MethodBinding, tables: tuple[SliceTable, ...],
) -> tuple[ModelDescriptor, tuple[SliceTable, ...], bytes]:
    """Check a v2 method, its binding and its table plan, and pickle the v2 child job."""
    descriptor, _ = _bind(model, key, binding)
    if descriptor.input_schema_version != "2":
        raise ValueError(f"{key[0]}@{key[1]} does not read version 2 snapshots")
    if not tables:
        raise ValueError(f"{key[0]}@{key[1]} has no slice table plan")
    check_plan(tables)
    require_subset(tuple(table.table_id for table in tables), set(descriptor.input_ids), "slice tables")
    job = partial(evaluate_v2_in_child, rules=binding.rules, reference=binding.reference, calculate=binding.calculate)
    return descriptor, tables, pickle.dumps(job)
