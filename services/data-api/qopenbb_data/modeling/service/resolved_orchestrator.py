"""Evaluate a method on a resolved bundle slice and publish its run.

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

Installed v1 methods (design, "Installed v1 methods inside an analysis"). The FCF
yield is bound here as the installed v1 object. For a method whose descriptor
declares snapshot version "1" the slice is emitted as a v1 snapshot
(`evidence_v1_snapshot.py`), the installed v1 child job evaluates it with the v1
classes, and the run is published to the v1 store on the same run root, so it keeps
its v1 identity and its owner reads it at `GET /modeling/v1/runs/{run_id}`. Such a
method takes no predecessors: a v1 snapshot has no `house_verified` rows. Only a
method that the v1 list installs with an identical descriptor is bound this way,
because the v1 reader, discovery and the saved-output widget describe only those.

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
from ..contracts.inputs import InputSnapshot
from ..contracts.results import ModelRun
from ..contracts.v2.inputs import EvaluationRequestV2, InputSnapshotV2, ObservationTableV2, ResolvedSource
from ..contracts.v2.results import ModelRunV2
from ..models.protocol_v2 import ModelV2
from ..models.registry import ModelRegistry
from .bootstrap import installed_methods
from .evaluation import _RunContext
from .evidence_resolver import EvidenceSource, PredecessorRows, check_plan, resolve_owned_slice
from .evidence_slice_tables import SliceTable
from .evidence_store import FileEvidenceStore
from .evidence_v1_snapshot import resolve_owned_v1_slice
from .execution import CapacityGate, ExecutionError, ModelExecutor, _remaining
from .issuer_bootstrap import installed_issuer_methods, open_v2_run_store
from .issuer_evaluation import evaluate_v2_in_child
from .orchestrator import MethodBinding, _bind, _principal, _validate_exceptions
from .ports import Principal
from .predecessor_rows import PredecessorRefused, PredecessorResolver
from .run_store import FileRunStore, RunStoreError

EVIDENCE_DIRECTORY = "evidence"
_FIXTURE = ("test-only-context-sum", "1")
_ANNUAL_FCF = ("issuer_annual_fcf", "1")
_VALUATION = ("issuer_fcf_valuation", "1")
_EQUITY_YIELD = ("issuer_equity_fcf_yield", "1")
_YIELD = ("issuer_fcf_yield", "1")
_STATEMENTS = (
    "balance_sheet",
    "income_statement",
    "cash_flow",
    "comprehensive_income",
    "equity_changes",
    "note",
    "supplementary",
)
_RUN_CLASSES = {"1": ModelRun, "2": ModelRunV2}
_TABLE_KEYS = ("entity_id", "metric_id", "observation_date", "published_at")
_UNPOPULATED_GRAIN = "Declared method table unpopulated because a committed evidence bundle carries no rows for it."
_UNPOPULATED_QUERY = "unpopulated: bundle carries no rows for this table"


def installed_slice_tables() -> dict[tuple[str, str], tuple[SliceTable, ...]]:
    """The bundle tables each installed method reads, keyed like `installed_issuer_methods()`.

    The test-only fixture adds same-context amounts, so it reads one capture of the
    cash-flow statement; mixing captures of one line would refuse the table.

    `issuer_annual_fcf@1` reads statement rows into `house_lines` and nullable
    predecessor rows from the last actual year into `last_actual_year` (decision 111).
    Its `anchors` table requires `issuer_report` rows that a committed bundle cannot
    carry (decision 79), so `anchors` is omitted from the bundle plan and emitted as
    an empty non-nullable table by `_resolve_v2` (`_complete_declared_tables`,
    input-mapping.md convention 12).

    `issuer_fcf_valuation@1` reads five nullable predecessor-only tables
    (`annual_fcf_year_1` to `annual_fcf_year_5`), one per forecast year so same-key
    outputs of different projected years never collide (decision 111).

    `issuer_equity_fcf_yield@1` reads nullable predecessor rows into `annual_fcf` and
    consolidated market rows into `market`. Its `share_counts` table requires
    `issuer_report` rows that a committed bundle cannot carry, so `share_counts` is
    omitted from the bundle plan and emitted as an empty non-nullable table by
    `_resolve_v2` (`_complete_declared_tables`) so every declared table of the method
    is present (convention 12).

    The installed v1 FCF yield reads the two cash-flow lines of its house proxy and
    the market value. Its denominator is the equity value of the whole issuer, and the
    installed method accepts only `issuer_consolidated` rows, so both tables select
    the consolidated perimeter: a continuing-operations figure printed beside the
    consolidated total, as in SAP's Qualtrics years, never displaces it. Either
    capture may supply a line; two captures of one consolidated line are refused,
    because choosing between them is the issuer mapping's decision.
    """
    consolidated = ("issuer_consolidated",)
    return {
        _FIXTURE: (SliceTable(table_id="observations", statements=("cash_flow",), captures=("provider_api",)),),
        _ANNUAL_FCF: (
            SliceTable(table_id="house_lines", statements=_STATEMENTS),
            SliceTable(table_id="last_actual_year", predecessors=True, nullable=True),
        ),
        _VALUATION: tuple(
            SliceTable(table_id=f"annual_fcf_year_{number}", predecessors=True, nullable=True)
            for number in range(1, 6)
        ),
        _EQUITY_YIELD: (
            SliceTable(table_id="annual_fcf", predecessors=True, nullable=True),
            SliceTable(table_id="market", statements=("market",), perimeters=consolidated),
        ),
        _YIELD: (
            SliceTable(table_id="cash_flows", statements=("cash_flow",), perimeters=consolidated,
                       metric_ids=("operating_cash_flow", "capital_expenditures")),
            SliceTable(table_id="market_value", statements=("market",), perimeters=consolidated),
        ),
    }


class ResolvedOrchestrator:
    """Service-internal evaluation of v2 and installed v1 methods on slices of the caller's frozen bundles."""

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
        # v1 runs (and v1 parents) live in the installed v1 store on the run root, v2 runs beside it in `v2`.
        self._stores = {"1": FileRunStore(self._run_root), "2": open_v2_run_store(self._run_root)}
        self._predecessor_rows = predecessor_rows or PredecessorResolver(
            self._stores["1"], self._stores["2"], registry,
        )

    def evaluate(
        self, request: EvaluationRequestV2, principal: Principal, *, cancel: Event | None = None,
    ) -> ModelRun:
        """Return the published run: a `ModelRunV2`, or a `ModelRun` for an installed v1 method."""
        started = monotonic()
        principal = _principal(principal)
        request = EvaluationRequestV2.model_validate(request)
        key = request.model_id, request.method_version
        if key not in self._methods:
            self._registry.resolve(*key)
            raise ExecutionError("missing_method_binding")
        descriptor, tables, job = self._methods[key]
        version = descriptor.input_schema_version
        if version == "1" and request.resolved.predecessors:
            raise PredecessorRefused("predecessor_table", f"{key[0]}@{key[1]} reads a version 1 snapshot without predecessor rows")
        _validate_exceptions(request, principal, descriptor)
        # Refuse an unsafe run root before spending a child on a run that cannot be saved.
        _require_private_root(self._run_root)
        context = _RunContext(owner_id=principal.subject, created_at=datetime.now(UTC), exceptions=request.exceptions)
        wire, deadline = bytearray(), started

        def capture_result(payload: bytearray, execution_deadline: float) -> None:
            nonlocal wire, deadline
            wire, deadline = payload, execution_deadline

        prepare_inputs = (
            partial(self._resolve_v1, request.resolved, principal, descriptor.input_schema_id, tables)
            if version == "1"
            else partial(self._resolve_v2, request.resolved, principal, descriptor, tables)
        )
        run = self._executor._evaluate(
            *key, request.assumptions, started=started, cancel=cancel,
            prepare_inputs=prepare_inputs,
            result_type=_RUN_CLASSES[version], job_payload=job, context=context.model_dump(mode="json"),
            capture_result=capture_result,
        )
        _remaining(deadline, cancel)
        # The root may have changed while the child ran; the v1 store checks only its
        # mode, and the v2 store only `v2` itself.
        _require_private_root(self._run_root)
        run_id = self._stores[version]._publish_evaluated(wire, principal, deadline=deadline, cancel=cancel)
        return run.model_copy(update={"run_id": run_id})

    def _resolve_v2(
        self, source: ResolvedSource, principal: Principal, descriptor: ModelDescriptor,
        tables: tuple[SliceTable, ...], deadline: float,
    ) -> InputSnapshotV2:
        snapshot = self._resolve(source, principal, descriptor.input_schema_id, tables, deadline)
        return _complete_declared_tables(snapshot, descriptor.input_ids)

    def _resolve(
        self, source: ResolvedSource, principal: Principal, schema_id: str, tables: tuple[SliceTable, ...],
        deadline: float,
    ) -> InputSnapshotV2:
        return resolve_owned_slice(
            self._evidence, principal, source, tables, schema_id=schema_id, predecessor_rows=self._predecessor_rows,
        )

    def _resolve_v1(
        self, source: ResolvedSource, principal: Principal, schema_id: str, tables: tuple[SliceTable, ...],
        deadline: float,
    ) -> InputSnapshot:
        return resolve_owned_v1_slice(self._evidence, principal, source, tables, schema_id=schema_id)


def _complete_declared_tables(snapshot: InputSnapshotV2, input_ids: tuple[str, ...]) -> InputSnapshotV2:
    """Emit empty non-nullable tables for declared method inputs a bundle cannot carry (convention 12)."""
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


def _bind_resolved(
    model: ModelV2, key: tuple[str, str], binding: MethodBinding, tables: tuple[SliceTable, ...],
) -> tuple[ModelDescriptor, tuple[SliceTable, ...], bytes]:
    """Check a method, its binding and its table plan, and pickle the child job its snapshot version needs."""
    # The installed checks of descriptor, rules and reference apply unchanged.
    descriptor, v1_job = _bind(model, key, binding)
    if descriptor.input_schema_version == "1":
        if _installed_v1_descriptor(key) != descriptor:
            raise ValueError(f"{key[0]}@{key[1]} does not read version 2 snapshots and is not an installed version 1 method")
        if any(table.predecessors for table in tables):
            raise ValueError(f"{key[0]}@{key[1]} reads a version 1 snapshot, which holds no predecessor rows")
    elif descriptor.input_schema_version != "2":
        raise ValueError(f"{key[0]}@{key[1]} does not read version 2 snapshots")
    if not tables:
        raise ValueError(f"{key[0]}@{key[1]} has no slice table plan")
    check_plan(tables)
    require_subset(tuple(table.table_id for table in tables), set(descriptor.input_ids), "slice tables")
    if descriptor.input_schema_version == "1":
        return descriptor, tables, v1_job
    job = partial(evaluate_v2_in_child, rules=binding.rules, reference=binding.reference, calculate=binding.calculate)
    return descriptor, tables, pickle.dumps(job)


def _installed_v1_descriptor(key: tuple[str, str]) -> ModelDescriptor | None:
    registry, _ = installed_methods()
    try:
        return registry.resolve(*key).describe()
    except LookupError:
        return None

