"""A verified parent feeds a child through the analysis service (requirements 3.4, 5.6, 6.1, 6.5).

The parent and the child both run in real child processes through the resolved
orchestrator: the parent's verified output enters the child's snapshot as a
`house_verified` row, the child's trace cites it, and the child verifies against its
independent reference. The row cites the parent output fingerprint, so evaluating the
parent twice leaves the child's snapshot and input fingerprint unchanged; the run ID
stays with the request, which the revision manifest records. Every unusable parent is
refused while the snapshot is resolved, before any child starts, and the capacity
slot is free again afterwards. A verified v1 run computed on caller-supplied inputs
through the public v1 path never becomes a parent.
"""

import os
from datetime import date
from pathlib import Path

import pytest
from qopenbb_data.modeling.contracts.inputs import FinancialContext
from qopenbb_data.modeling.contracts.v2 import EvaluationRequestV2, ModelRunV2, PredecessorReference, ResolvedSource
from qopenbb_data.modeling.models.issuer.fixture_sum import FIXTURE_MAX_ROWS
from qopenbb_data.modeling.service import execution
from qopenbb_data.modeling.service.evaluation import EvaluationRequest
from qopenbb_data.modeling.service.evidence_store import FileEvidenceStore
from qopenbb_data.modeling.service.execution import CapacityGate, ExecutionLimits
from qopenbb_data.modeling.service.orchestrator import MethodBinding, Orchestrator
from qopenbb_data.modeling.service.predecessor_rows import PredecessorRefused
from qopenbb_data.modeling.service.resolved_orchestrator import EVIDENCE_DIRECTORY, ResolvedOrchestrator
from qopenbb_data.modeling.service.run_store import FileRunStore
from qopenbb_data.modeling.verification.issuer.fixture_sum_reference import fixture_sum_reference
from qopenbb_data.modeling.verification.reference import Reference
from test_evidence_slice_resolution import evidence_slice, synthetic_bundle
from test_predecessor_rows import (
    CHILD_PLAN,
    EXCLUSION_PLAN,
    EXCLUSIONS,
    FIXTURE,
    FY2024_TOTAL,
    LEVEL,
    LEVEL_REFERENCE,
    OTHER,
    OWNER,
    assumptions,
    bundle_parent,
    count_withheld,
    cutoff_slice,
    fingerprint,
    reference,
    registry,
    v1_parent,
    v1_snapshot,
)


def one_period(inputs, assumptions):
    return 1, 1


@pytest.fixture(autouse=True)
def child_imports_tests(monkeypatch):
    # The child unpickles the test-only methods and references, so it imports them from here.
    paths = [str(Path(__file__).resolve().parent)]
    if python_path := os.environ.get("PYTHONPATH"):
        paths.append(python_path)
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(paths))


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


def service(run_root, gate=None):
    limits = ExecutionLimits(FIXTURE_MAX_ROWS, 1, 1, measure_dimensions=one_period)
    bindings = {
        FIXTURE: MethodBinding(limits, reference=fixture_sum_reference()),
        EXCLUSIONS: MethodBinding(limits, reference=Reference("1", {"excluded": count_withheld}, {})),
    }
    return ResolvedOrchestrator(
        registry(), bindings, {FIXTURE: CHILD_PLAN, EXCLUSIONS: EXCLUSION_PLAN},
        FileEvidenceStore(run_root / EVIDENCE_DIRECTORY), run_root, gate=gate or CapacityGate(),
    )


def request(evidence, key=FIXTURE, *, part=None, predecessors=()):
    source = ResolvedSource(
        bundle_id=evidence.bundle_id, slice=part or evidence_slice(evidence), predecessors=tuple(predecessors),
    )
    return EvaluationRequestV2(model_id=key[0], method_version=key[1], assumptions=assumptions(), resolved=source)


def v2_files(run_root):
    directory = run_root / "v2"
    return sorted(path.name for path in directory.iterdir()) if directory.exists() else []


def house_rows(run):
    return [row for table in run.inputs.tables for row in table.rows if row.category == "house_verified"]


def test_a_two_child_chain_yields_a_verified_child_whose_trace_cites_the_predecessor_row(run_root, saved_bundle):
    orchestrator = service(run_root)
    parent = orchestrator.evaluate(request(saved_bundle), OWNER)
    (parent_output,) = parent.outputs
    assert (parent_output.status, parent_output.value) == ("verified", FY2024_TOTAL)
    part = evidence_slice(saved_bundle)
    child = orchestrator.evaluate(request(saved_bundle, predecessors=[reference(parent, part)]), OWNER)
    assert type(child) is ModelRunV2
    (output,) = child.outputs
    # Independent expectation: the child's own FY2024 cash flows plus the parent's total.
    assert (output.status, output.value) == ("verified", 2 * FY2024_TOTAL)
    assert [item.status for item in child.verification] == ["match"]
    (row,) = house_rows(child)
    assert row.record_id in child.trace[0].source_record_ids
    assert (row.capture, row.withheld_reason) == (None, None)
    assert row.source_record_id == fingerprint(parent) == parent.verification[0].output_fingerprint
    assert row.metric_id == "test-only-context-sum.total" and row.entity_id == "SAP.DE"
    assert row.value == parent_output.value
    assert row.context == FinancialContext.model_validate(parent_output.context.model_dump())
    assert row.observation_date == date(2024, 12, 31)
    query = dict(child.inputs.provenance.query)
    assert query["table.observations"].endswith("predecessors=required")
    assert FileRunStore(run_root / "v2", ModelRunV2).get(child.run_id, OWNER) == child


def test_a_duplicated_parent_run_leaves_the_childs_input_fingerprint_unchanged(run_root, saved_bundle):
    orchestrator = service(run_root)
    parents = [orchestrator.evaluate(request(saved_bundle), OWNER) for _ in range(2)]
    assert parents[0].run_id != parents[1].run_id
    assert fingerprint(parents[0]) == fingerprint(parents[1])
    part = evidence_slice(saved_bundle)
    requests = [request(saved_bundle, predecessors=[reference(parent, part)]) for parent in parents]
    children = [orchestrator.evaluate(item, OWNER) for item in requests]
    assert children[0].inputs.model_dump_json() == children[1].inputs.model_dump_json()
    assert children[0].verification[0].input_fingerprint == children[1].verification[0].input_fingerprint
    # The parent run ID is on the request (and so in the manifest), never in the child run.
    for item, parent in zip(requests, parents, strict=True):
        assert item.resolved.predecessors[0].run_id == parent.run_id
        assert all(parent.run_id not in child.model_dump_json() for child in children)


def refuse_children(monkeypatch):
    def no_child(*args, **kwargs):
        raise AssertionError("a child must not be started")

    monkeypatch.setattr(execution.ModelExecutor, "_execute", no_child)


def refused_before_any_child(monkeypatch, run_root, evidence, references, *, key=FIXTURE, part=None):
    gate = CapacityGate()
    orchestrator = service(run_root, gate)
    saved = v2_files(run_root)
    refuse_children(monkeypatch)
    with pytest.raises(PredecessorRefused) as refused:
        orchestrator.evaluate(request(evidence, key, part=part, predecessors=references), OWNER)
    gate.admit()
    gate.release()
    assert v2_files(run_root) == saved
    return refused.value


def test_a_caller_supplied_v1_run_is_refused_as_a_parent(monkeypatch, run_root, saved_bundle):
    part = evidence_slice(saved_bundle)
    # The caller claims the bundle's acquisition; the public v1 path records its inputs as user supplied.
    claimed = v1_snapshot(saved_bundle, part)
    public = Orchestrator(
        registry(), {LEVEL: MethodBinding(ExecutionLimits(4, 1, 1, measure_dimensions=one_period),
                                          reference=LEVEL_REFERENCE)},
        FileRunStore(run_root), gate=CapacityGate(),
    )
    run = public.evaluate(
        EvaluationRequest(model_id=LEVEL[0], method_version=LEVEL[1], assumptions=assumptions(), inputs=claimed), OWNER,
    )
    assert run.outputs[0].status == "verified" and run.inputs.provenance.origin == "user_supplied"
    refused = refused_before_any_child(monkeypatch, run_root, saved_bundle, [reference(run, part, input_id="parents")],
                                       key=EXCLUSIONS, part=cutoff_slice(saved_bundle))
    assert refused.code == "parent_source"


@pytest.mark.parametrize(
    "case",
    ["withheld-on-required-table", "unverified", "fingerprint", "method", "missing", "foreign",
     "v1-id-as-v2-parent", "v2-id-as-v1-parent", "undeclared-table"],
)
def test_an_unusable_parent_is_refused_before_any_child_starts_and_frees_the_slot(monkeypatch, run_root, saved_bundle, case):
    part = evidence_slice(saved_bundle)
    verified = bundle_parent(run_root, saved_bundle, part)
    references = {
        "withheld-on-required-table": lambda: reference(verified, part, withheld_reason="The plan withholds it"),
        "unverified": lambda: reference(bundle_parent(run_root, saved_bundle, part, reference=None), part),
        "fingerprint": lambda: reference(verified, part, output_fingerprint="0" * 64),
        "method": lambda: reference(verified, part, model_id=EXCLUSIONS[0], output_id="excluded"),
        "missing": lambda: reference(verified, part, run_id="a" * 32),
        "foreign": lambda: reference(bundle_parent(run_root, saved_bundle, part, owner=OTHER), part),
        "v1-id-as-v2-parent": lambda: reference(verified, part, run_id=v1_parent(run_root, saved_bundle, part).run_id),
        "v2-id-as-v1-parent": lambda: reference(v1_parent(run_root, saved_bundle, part), part, run_id=verified.run_id),
        "undeclared-table": lambda: reference(verified, part, input_id="elsewhere"),
    }
    codes = {
        "withheld-on-required-table": "parent_withheld", "unverified": "parent_unverified",
        "fingerprint": "parent_fingerprint", "method": "parent_method", "undeclared-table": "predecessor_table",
    }
    refused = refused_before_any_child(monkeypatch, run_root, saved_bundle, [references[case]()])
    assert refused.code == codes.get(case, "parent_not_found")
    if case in ("missing", "foreign"):
        assert refused.args == ("parent_not_found: predecessor run not found",)


def test_a_nullable_table_counts_withheld_and_never_evaluated_parents_and_the_child_verifies(run_root, saved_bundle):
    orchestrator = service(run_root)
    year, today = evidence_slice(saved_bundle), cutoff_slice(saved_bundle)
    verified = orchestrator.evaluate(request(saved_bundle, part=year), OWNER)
    withheld = orchestrator.evaluate(request(saved_bundle, part=today), OWNER)
    assert (verified.outputs[0].status, withheld.outputs[0].status) == ("verified", "withheld")
    unevaluated = PredecessorReference(
        input_id="parents", model_id=FIXTURE[0], method_version=FIXTURE[1], output_id="total",
        parent_slice=evidence_slice(saved_bundle, period="FY2025", period_end="2025-12-31"),
        withheld_reason="Balance sheet tie failed",
    )
    references = [
        reference(verified, year, input_id="parents"),
        reference(withheld, today, input_id="parents", withheld_reason="Parent total withheld"),
        unevaluated,
        reference(v1_parent(run_root, saved_bundle, year), year, input_id="parents"),
    ]
    child = orchestrator.evaluate(request(saved_bundle, EXCLUSIONS, part=today, predecessors=references), OWNER)
    (output,) = child.outputs
    assert (output.status, output.value) == ("verified", 2)
    nulls = {row.record_id: row for row in house_rows(child) if row.value is None}
    assert set(child.trace[0].source_record_ids) == set(nulls)
    assert {row.source_record_id for row in nulls.values()} == {fingerprint(withheld), unevaluated.fingerprint()}
    assert "Parent total withheld" in child.trace[0].expression
    assert "Balance sheet tie failed" in child.trace[0].expression
    assert len(house_rows(child)) == 4
