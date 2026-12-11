"""The analysis service evaluates a v2 method on a bundle slice and saves a v2 run.

The service-internal entry takes a `resolved` request (bundle ID, slice, method),
loads the bundle under the calling principal, resolves the child's snapshot and runs
the method in a real child process. The run is verified by the method's independent
reference and published to the v2 store, where its owner reopens it through
`GET /modeling/v2/runs/{run_id}` (requirements 1.3, 6.5). No public route builds such
a request. Failures surface as the installed error kinds, and the run directory must
be private before the first v2 save writes into it.
"""

import os
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from qopenbb_data.modeling.contracts.inputs import AssumptionSet
from qopenbb_data.modeling.contracts.v2 import EvaluationRequestV2, ModelRunV2, ResolvedSource
from qopenbb_data.modeling.models.issuer.fixture_sum import FIXTURE_MAX_ROWS, ContextSumFixture
from qopenbb_data.modeling.models.registry import ModelRegistry
from qopenbb_data.modeling.service import execution
from qopenbb_data.modeling.service.evidence_store import BundleNotFound, FileEvidenceStore
from qopenbb_data.modeling.service.execution import CapacityGate, ExecutionError, ExecutionLimits
from qopenbb_data.modeling.service.orchestrator import MethodBinding
from qopenbb_data.modeling.service.ports import Principal
from qopenbb_data.modeling.service.resolved_orchestrator import (
    EVIDENCE_DIRECTORY,
    ResolvedOrchestrator,
    installed_slice_tables,
    open_resolved_orchestrator,
)
from qopenbb_data.modeling.service.run_store import RunStoreError
from qopenbb_data.modeling.verification.reference import Reference
from test_evidence_slice_resolution import facts, predecessor_reference, synthetic_bundle
from test_evidence_slice_resolution import source as slice_source
from test_shared_capacity_gate import HANDSHAKE_SECONDS, Latch, hold_if_asked
from test_v2_discovery_and_run_reader import envelope, exchange, signed

OWNER = Principal(subject="owner-1")
OTHER = Principal(subject="owner-2")
FIXTURE = ("test-only-context-sum", "1")
# FY2024 operating cash flow less capex spending, the only same-context provider rows of the slice.
FY2024_TOTAL = Decimal("4400000000")


class HeldContextSum(ContextSumFixture):
    """The registered fixture, held open by the parent when the assumptions ask for it."""

    def __init__(self, address: str) -> None:
        self.address = address

    def calculate(self, inputs, assumptions):
        hold_if_asked(self.address, assumptions)
        return super().calculate(inputs, assumptions)


def one_period(inputs, assumptions):
    return 1, 1


def perturbed_total(inputs, assumptions):
    """An independent reference that disagrees by one euro, so verification must refuse the value."""
    total = sum(row.value for table in inputs.tables for row in table.rows if row.value is not None)
    return total + 1


def assumptions(*, hold=False):
    held = ({"assumption_id": "hold", "value_type": "boolean", "value": True, "origin": "method_default",
             "rationale": "Test-only instruction to wait for the parent's verdict"},)
    return AssumptionSet.model_validate(
        {"version": "1", "effective_date": "2026-11-26", "assumptions": held if hold else ()}
    )


def request(evidence=None, *, hold=False, resolved=None):
    evidence = evidence or synthetic_bundle()
    return EvaluationRequestV2(
        model_id=FIXTURE[0], method_version=FIXTURE[1], assumptions=assumptions(hold=hold),
        resolved=resolved or slice_source(evidence),
    )


@pytest.fixture
def run_root(tmp_path):
    root = tmp_path / "runs"
    root.mkdir(mode=0o700)
    return root


@pytest.fixture
def saved_bundle(run_root):
    evidence = synthetic_bundle()
    FileEvidenceStore(run_root / EVIDENCE_DIRECTORY).save(evidence, OWNER)
    return evidence


@pytest.fixture(autouse=True)
def child_imports_tests(monkeypatch):
    # The child unpickles test-only methods, limits and references, so it imports them from here.
    paths = [str(Path(__file__).resolve().parent)]
    if python_path := os.environ.get("PYTHONPATH"):
        paths.append(python_path)
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(paths))


@pytest.fixture
def latch():
    with tempfile.TemporaryDirectory(prefix="v2gate-") as directory:
        opened = Latch(directory)
        try:
            yield opened
        finally:
            opened.close()


def orchestrator(run_root, *, model=None, reference=None, gate=None, **options):
    model = model or ContextSumFixture()
    limits = ExecutionLimits(FIXTURE_MAX_ROWS, 1, 1, measure_dimensions=one_period)
    if reference is None:
        from qopenbb_data.modeling.verification.issuer.fixture_sum_reference import fixture_sum_reference

        reference = fixture_sum_reference()
    return ResolvedOrchestrator(
        ModelRegistry((model,)), {FIXTURE: MethodBinding(limits, reference=reference)}, installed_slice_tables(),
        FileEvidenceStore(run_root / EVIDENCE_DIRECTORY), run_root, gate=gate or CapacityGate(), **options,
    )


def v2_files(run_root):
    directory = run_root / "v2"
    return sorted(path.name for path in directory.iterdir()) if directory.exists() else []


def test_a_resolved_request_yields_a_verified_v2_run_that_its_owner_reopens(start, run_root, saved_bundle):
    service = open_resolved_orchestrator(run_root, CapacityGate())
    run = service.evaluate(request(saved_bundle), OWNER)
    assert type(run) is ModelRunV2 and run.owner_id == OWNER.subject
    (output,) = run.outputs
    assert (output.status, output.value) == ("verified", FY2024_TOTAL)
    assert [item.status for item in run.verification] == ["match"]
    assert (output.context.currency, output.context.period_end) == ("EUR", date(2024, 12, 31))
    named = facts()
    assert set(run.trace[0].source_record_ids) == {named["cfo_2024"].fact_id, named["capex_2024"].fact_id}
    # The restriction is recorded on the run: bundle, slice and table selection.
    provenance = run.inputs.provenance
    assert provenance.bundle_id == saved_bundle.bundle_id
    query = dict(provenance.query)
    assert (query["listing_id"], query["period_end"], query["observation_date"]) == ("SAP.DE", "2024-12-31", "2026-11-26")
    assert query["market_rows"] == "the issuer's listed share classes on observation_date"
    assert query["table.observations"] == "statements=cash_flow; captures=provider_api; metrics=all"
    assert run.inputs.cutoff == request(saved_bundle).resolved.slice.cutoff
    assert v2_files(run_root) == [f"{run.run_id}.v2.json"]
    status, body = exchange(start(run_root), "GET", f"/modeling/v2/runs/{run.run_id}", signed(OWNER.subject))
    assert status == 200 and ModelRunV2.model_validate_json(body) == run
    foreign = exchange(start(run_root), "GET", f"/modeling/v2/runs/{run.run_id}", signed(OTHER.subject))
    assert envelope(foreign)[0] == 404


def test_repeated_resolution_shares_one_input_fingerprint(run_root, saved_bundle):
    service = orchestrator(run_root)
    first, second = (service.evaluate(request(saved_bundle), OWNER) for _ in range(2))
    assert first.run_id != second.run_id
    assert first.inputs == second.inputs
    assert first.verification[0].input_fingerprint == second.verification[0].input_fingerprint


def test_a_perturbed_reference_withholds_the_output(run_root, saved_bundle):
    service = orchestrator(run_root, reference=Reference("1", {"total": perturbed_total}, {}))
    (output,) = (run := service.evaluate(request(saved_bundle), OWNER)).outputs
    assert (output.status, output.value) == ("withheld", None)
    assert [item.status for item in run.verification] == ["mismatch"]
    assert v2_files(run_root) == [f"{run.run_id}.v2.json"]


def refuse_children(monkeypatch):
    def no_child(*args, **kwargs):
        raise AssertionError("a child must not be started")

    monkeypatch.setattr(execution.ModelExecutor, "_execute", no_child)


def test_a_foreign_and_a_missing_bundle_are_the_same_not_found_and_nothing_runs(monkeypatch, run_root):
    store = FileEvidenceStore(run_root / EVIDENCE_DIRECTORY)
    store.save(synthetic_bundle(owner_id=OTHER.subject), OTHER)
    gate = CapacityGate()
    service = orchestrator(run_root, gate=gate)
    refuse_children(monkeypatch)
    errors = []
    for resolved in (request().resolved, request().resolved.model_copy(update={"bundle_id": "absent"})):
        with pytest.raises(BundleNotFound) as error:
            service.evaluate(request(resolved=ResolvedSource.model_validate(resolved.model_dump())), OWNER)
        errors.append((type(error.value), error.value.args))
    assert errors[0] == errors[1] == (BundleNotFound, ("evidence bundle not found",))
    gate.admit()
    gate.release()
    assert v2_files(run_root) == []


def test_a_reference_to_a_table_the_installed_plan_keeps_closed_is_refused(monkeypatch, run_root, saved_bundle):
    from qopenbb_data.modeling.service.predecessor_rows import PredecessorRefused

    refuse_children(monkeypatch)
    resolved = request(saved_bundle).resolved.model_copy(update={"predecessors": (predecessor_reference(),)})
    with pytest.raises(PredecessorRefused) as refused:
        orchestrator(run_root).evaluate(request(resolved=ResolvedSource.model_validate(resolved.model_dump())), OWNER)
    assert refused.value.code == "predecessor_table"
    assert v2_files(run_root) == []


def test_a_plan_whose_tables_select_one_fact_twice_is_not_bound(run_root):
    from qopenbb_data.modeling.service.evidence_resolver import SliceTable

    limits = ExecutionLimits(FIXTURE_MAX_ROWS, 1, 1, measure_dimensions=one_period)
    overlapping = (SliceTable(table_id="observations", statements=("cash_flow",)),
                   SliceTable(table_id="cash_again", statements=("cash_flow",)))
    model = ContextSumFixture()
    with pytest.raises(ValueError, match="same bundle rows"):
        ResolvedOrchestrator(
            ModelRegistry((model,)), {FIXTURE: MethodBinding(limits)}, {FIXTURE: overlapping},
            FileEvidenceStore(run_root / EVIDENCE_DIRECTORY), run_root, gate=CapacityGate(),
        )


def test_a_method_without_a_table_plan_or_reading_v1_snapshots_is_not_bound(run_root):
    from qopenbb_data.modeling.service.bootstrap import installed_methods
    from qopenbb_data.modeling.service.evidence_slice_tables import SliceTable
    from test_shared_capacity_gate import HeldSuppliedValue

    limits = ExecutionLimits(4, 1, 1, measure_dimensions=one_period)
    with pytest.raises(ValueError, match="table"):
        ResolvedOrchestrator(
            ModelRegistry((ContextSumFixture(),)), {FIXTURE: MethodBinding(limits)}, {},
            FileEvidenceStore(run_root / EVIDENCE_DIRECTORY), run_root, gate=CapacityGate(),
        )
    v1_method = HeldSuppliedValue("unused")
    key = ("test-only-supplied-value", "1")
    with pytest.raises(ValueError, match="version 2"):
        ResolvedOrchestrator(
            ModelRegistry((v1_method,)), {key: MethodBinding(limits)}, {key: installed_slice_tables()[FIXTURE]},
            FileEvidenceStore(run_root / EVIDENCE_DIRECTORY), run_root, gate=CapacityGate(),
        )
    v1_registry, v1_bindings = installed_methods()
    legacy_yield = ("issuer_fcf_yield", "1")
    legacy_plan = (SliceTable(table_id="cash_flows", statements=("cash_flow",), captures=("provider_api",)),)
    with pytest.raises(ValueError, match="version 2"):
        ResolvedOrchestrator(
            ModelRegistry((v1_registry.resolve(*legacy_yield),)),
            {legacy_yield: v1_bindings[legacy_yield]},
            {legacy_yield: legacy_plan},
            FileEvidenceStore(run_root / EVIDENCE_DIRECTORY), run_root, gate=CapacityGate(),
        )


@pytest.mark.parametrize("unsafe", ["missing", "group-writable", "other-writable", "symlink"])
def test_an_absent_or_shared_run_root_is_refused_before_anything_is_written(monkeypatch, tmp_path, unsafe):
    root = tmp_path / "runs"
    if unsafe == "symlink":
        real = tmp_path / "real"
        real.mkdir(mode=0o700)
        root.symlink_to(real)
    elif unsafe != "missing":
        root.mkdir(mode=0o700)
    service = orchestrator(root)
    if unsafe in ("group-writable", "other-writable"):
        FileEvidenceStore(root / EVIDENCE_DIRECTORY).save(synthetic_bundle(), OWNER)
        root.chmod(0o770 if unsafe == "group-writable" else 0o707)
    refuse_children(monkeypatch)
    with pytest.raises(RunStoreError):
        service.evaluate(request(), OWNER)
    assert not (root / "v2").exists()
    if unsafe == "missing":
        assert list(tmp_path.iterdir()) == []


def held(service, latch, evidence, *, cancel=None):
    """Start a held child on a caller thread and return the future and its connection."""
    caller = ThreadPoolExecutor(max_workers=1)
    running = caller.submit(service.evaluate, request(evidence, hold=True), OWNER, cancel=cancel)
    connection, pid = latch.running_child()
    caller.shutdown(wait=False)
    return running, connection, pid


def test_a_run_root_opened_to_others_during_the_child_is_refused_before_the_save(run_root, saved_bundle, latch):
    service = orchestrator(run_root, model=HeldContextSum(latch.address))
    running, connection, _ = held(service, latch, saved_bundle)
    with connection:
        run_root.chmod(0o770)
        connection.sendall(b"finish")
        with pytest.raises(RunStoreError):
            running.result(timeout=HANDSHAKE_SECONDS)
    assert not (run_root / "v2").exists()


@pytest.fixture
def clock(monkeypatch):
    real = execution.monotonic
    offset = [0.0]
    monkeypatch.setattr(execution, "monotonic", lambda: real() + offset[0])
    return offset


@pytest.mark.parametrize("end", ["execution_failed", "timeout", "cancelled"])
def test_a_failed_child_surfaces_its_installed_code_and_releases_the_slot(run_root, saved_bundle, latch, clock, end):
    gate = CapacityGate()
    service = orchestrator(run_root, model=HeldContextSum(latch.address), gate=gate)
    cancel = threading.Event()
    running, connection, pid = held(service, latch, saved_bundle, cancel=cancel)
    with connection:
        with pytest.raises(ExecutionError, match="^capacity$"):
            gate.admit()
        if end == "execution_failed":
            connection.sendall(b"fail")
        elif end == "timeout":
            clock[0] += 3600
        else:
            cancel.set()
        with pytest.raises(ExecutionError) as error:
            running.result(timeout=HANDSHAKE_SECONDS)
    assert error.value.code == end
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)
    gate.admit()
    gate.release()
    assert v2_files(run_root) == []


def test_a_store_failure_surfaces_as_the_installed_storage_error_after_the_slot_is_free(run_root, saved_bundle):
    gate = CapacityGate()
    service = orchestrator(run_root, gate=gate)
    (run_root / "v2").write_bytes(b"")
    with pytest.raises(RunStoreError):
        service.evaluate(request(saved_bundle), OWNER)
    gate.admit()
    gate.release()


def test_a_missing_bundle_releases_the_slot(run_root):
    gate = CapacityGate()
    with pytest.raises(BundleNotFound):
        orchestrator(run_root, gate=gate).evaluate(request(), OWNER)
    gate.admit()
    gate.release()


def test_an_unknown_method_is_refused_as_the_v1_orchestrator_refuses_it(run_root, saved_bundle):
    unknown = request(saved_bundle).model_copy(update={"method_version": "9"})
    with pytest.raises(LookupError):
        orchestrator(run_root).evaluate(EvaluationRequestV2.model_validate(unknown.model_dump()), OWNER)


def test_only_an_authenticated_principal_may_evaluate(run_root, saved_bundle):
    with pytest.raises(TypeError):
        orchestrator(run_root).evaluate(request(saved_bundle), {"subject": OWNER.subject})


@pytest.fixture
def start(monkeypatch):
    from qopenbb_data.modeling.service import bootstrap
    from test_model_identity import ENV

    for name, value in ENV.items():
        monkeypatch.setenv(name, value)

    def create(root):
        monkeypatch.setenv("QOPENBB_MODEL_RUN_DIR", str(root))
        return bootstrap.create_app()

    return create


TWO_OUTPUTS = ("test-only-gated-pair", "1")
GATE_RULE = "test_only_gate"


class GatedPair:
    """Test-only v2 method with two outputs; a blocking precondition fails for `gated`.

    It computes both outputs at once and has no subset-aware calculator, so the
    lifecycle must withhold the eligible output too, as the installed v1 job does.
    """

    def describe(self):
        from qopenbb_data.modeling.contracts.checks import RuleDescriptor
        from qopenbb_data.modeling.contracts.descriptors import ModelDescriptor, OutputDescriptor

        return ModelDescriptor(
            model_id=TWO_OUTPUTS[0], method_version=TWO_OUTPUTS[1], input_schema_id="test-only-observations",
            input_schema_version="2", output_schema_id="test-only-pair", rule_set_version="1", reference_version="1",
            entity_types=("test-only-entity",), period_types=("fiscal_year",), input_ids=("observations",),
            rules=(RuleDescriptor(rule_id=GATE_RULE, version="1", stage="precondition", severity="blocking",
                                  exception_policy_version="1"),),
            outputs=(
                OutputDescriptor(output_id="gated", semantic_definition="TEST-ONLY gated amount", unit="currency",
                                 required_input_ids=("observations",), required_check_ids=(GATE_RULE,)),
                OutputDescriptor(output_id="free", semantic_definition="TEST-ONLY free amount", unit="currency",
                                 required_input_ids=("observations",)),
            ),
        )

    def calculate(self, inputs, assumptions):
        raise AssertionError("a whole-method calculator must not run when one of its outputs is blocked")


def failed_gate(context):
    from qopenbb_data.modeling.contracts.checks import CheckOutcome

    return CheckOutcome(
        rule_id=GATE_RULE, rule_version="1", severity="blocking", status="fail", input_ids=("observations",),
        output_ids=("gated",), explanation="Test-only precondition failed",
    )


def gated_orchestrator(run_root, gate=None):
    from qopenbb_data.modeling.service.evidence_resolver import SliceTable
    from qopenbb_data.modeling.validation.rules import Rule

    binding = MethodBinding(
        ExecutionLimits(FIXTURE_MAX_ROWS, 1, 1, measure_dimensions=one_period),
        rules=(Rule(GATE_RULE, ("observations",), ("gated",), failed_gate),),
    )
    plan = {TWO_OUTPUTS: (SliceTable(table_id="observations", statements=("cash_flow",), captures=("provider_api",)),)}
    return ResolvedOrchestrator(
        ModelRegistry((GatedPair(),)), {TWO_OUTPUTS: binding}, plan,
        FileEvidenceStore(run_root / EVIDENCE_DIRECTORY), run_root, gate=gate or CapacityGate(),
    )


def gated_request(evidence, **changes):
    return EvaluationRequestV2(
        model_id=TWO_OUTPUTS[0], method_version=TWO_OUTPUTS[1], assumptions=assumptions(),
        resolved=slice_source(evidence), **changes,
    )


def test_a_blocked_output_withholds_a_whole_method_with_v2_outputs_in_the_child(run_root, saved_bundle):
    from qopenbb_data.modeling.service.run_store import FileRunStore

    run = gated_orchestrator(run_root).evaluate(gated_request(saved_bundle), OWNER)
    assert type(run) is ModelRunV2
    outputs = {output.output_id: output for output in run.outputs}
    assert {key: (item.status, item.value, item.context) for key, item in outputs.items()} == {
        "gated": ("withheld", None, None), "free": ("withheld", None, None),
    }
    assert outputs["gated"].reason == "A blocking financial rule failed"
    assert outputs["free"].reason == "Method requires a subset-aware calculator"
    assert [(check.rule_id, check.status) for check in run.checks] == [(GATE_RULE, "fail")]
    assert FileRunStore(run_root / "v2", ModelRunV2).get(run.run_id, OWNER) == run


def test_a_policy_exception_is_checked_against_the_principal_before_any_child(monkeypatch, run_root, saved_bundle):
    from qopenbb_data.modeling.contracts.checks import PolicyException

    refuse_children(monkeypatch)
    exception = PolicyException(
        exception_id="override-1", rule_id=GATE_RULE, rule_version="1", author=OTHER.subject,
        output_ids=("gated",), rationale="Test-only override by another analyst", policy_version="1",
    )
    with pytest.raises(ValueError, match="exception differs"):
        gated_orchestrator(run_root).evaluate(gated_request(saved_bundle, exceptions=(exception,)), OWNER)
    assert v2_files(run_root) == []


def test_an_unresolvable_slice_releases_the_slot(monkeypatch, run_root, saved_bundle):
    from qopenbb_data.modeling.service.evidence_resolver import SliceUnavailable

    refuse_children(monkeypatch)
    gate = CapacityGate()
    resolved = slice_source(saved_bundle, listing_id="NOPE.DE")
    with pytest.raises(SliceUnavailable, match="NOPE.DE"):
        orchestrator(run_root, gate=gate).evaluate(request(resolved=resolved), OWNER)
    gate.admit()
    gate.release()
    assert v2_files(run_root) == []


def test_a_run_root_owned_by_another_user_is_refused(monkeypatch, run_root, saved_bundle):
    service = orchestrator(run_root)
    refuse_children(monkeypatch)
    real = os.geteuid()
    monkeypatch.setattr(os, "geteuid", lambda: real + 1)
    with pytest.raises(RunStoreError, match="owned"):
        service.evaluate(request(saved_bundle), OWNER)
    assert not (run_root / "v2").exists()


def test_the_child_job_module_imports_neither_the_orchestrator_nor_the_stores():
    import subprocess
    import sys

    probe = (
        "import sys\n"
        "import qopenbb_data.modeling.service.execution_worker\n"
        "import qopenbb_data.modeling.service.issuer_evaluation\n"
        "print('\\n'.join(sorted(name for name in sys.modules if name.startswith('qopenbb_data'))))\n"
    )
    loaded = set(subprocess.run([sys.executable, "-c", probe], check=True, capture_output=True, text=True,
                                env=os.environ).stdout.split())
    service = "qopenbb_data.modeling.service."
    assert "qopenbb_data.modeling.service.issuer_evaluation" in loaded
    forbidden = {service + name for name in (
        "resolved_orchestrator", "orchestrator", "evidence_resolver", "evidence_store", "run_store",
        "acquisition", "acquisition_http", "issuer_bootstrap", "predecessor_rows",
    )} | {"qopenbb_data.modeling.contracts.equity_evidence"}
    assert loaded & forbidden == set()
