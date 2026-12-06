"""The installed FCF yield runs on a bundle slice and publishes an ordinary v1 run (requirements 4.1, 4.5).

An analysis reuses `issuer_fcf_yield@1` instead of a copy (design, "Installed v1
methods inside an analysis"). The v2 registry binds the installed object; the
resolved orchestrator emits the child's slice as a v1 snapshot, evaluates it in the
installed v1 child job on the listener's one capacity slot, and publishes the run to
the v1 store. The yield keeps its v1 identity, so its owner reads it at
`GET /modeling/v1/runs/{run_id}` and the saved-output widget reads it through the
adopted consumer contract. Because the snapshot is `service_acquired` on the
bundle's acquisition identity, the run can feed a v2 child as a verified parent,
while a public v1 run of the same method on caller inputs cannot.

The figures are the retained SAP.DE case: FY2025 operating cash flow EUR 9,156m,
capex spending EUR 739m and an equity value of EUR 222,345,903,252 on 2026-11-26,
which the independent hand computation below rounds to 3.7855431%. Every child is a
real worker process.
"""

import asyncio
import json
import os
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Context, Decimal, localcontext
from pathlib import Path
from urllib.parse import urlencode

import pytest
from qopenbb_ci.financial_compat_cases import _widget_matches_run
from qopenbb_ci.financial_compat_cases_schema import response_checker
from qopenbb_data.modeling.contracts.inputs import AssumptionSet
from qopenbb_data.modeling.contracts.results import ModelRun, VerificationEvidence
from qopenbb_data.modeling.contracts.v2 import EvaluationRequestV2, ModelRunV2, PredecessorReference, ResolvedSource
from qopenbb_data.modeling.models.factors.fcf_yield import FcfYieldModel
from qopenbb_data.modeling.models.registry import ModelRegistry
from qopenbb_data.modeling.service import bootstrap, execution, resolved_orchestrator
from qopenbb_data.modeling.service.bootstrap import installed_methods
from qopenbb_data.modeling.service.evaluation import EvaluationRequest
from qopenbb_data.modeling.service.evidence_slice_tables import SliceTable
from qopenbb_data.modeling.service.evidence_store import BundleNotFound, FileEvidenceStore
from qopenbb_data.modeling.service.execution import CapacityGate, ExecutionError
from qopenbb_data.modeling.service.issuer_bootstrap import installed_issuer_methods
from qopenbb_data.modeling.service.orchestrator import MethodBinding
from qopenbb_data.modeling.service.ports import Principal
from qopenbb_data.modeling.service.predecessor_rows import PredecessorRefused, PredecessorResolver
from qopenbb_data.modeling.service.resolved_orchestrator import (
    EVIDENCE_DIRECTORY,
    ResolvedOrchestrator,
    installed_slice_tables,
    open_resolved_orchestrator,
)
from qopenbb_data.modeling.service.run_store import FileRunStore, RunStoreError
from qopenbb_data.modeling.service.v2_discovery import v2_method_listing
from test_bundle_slice_as_v1_snapshot import with_facts
from test_equity_evidence_contracts import market_value_fact, provider_fact
from test_evidence_slice_resolution import facts, source, synthetic_bundle
from test_issuer_method_registry import V1_METHODS
from test_model_identity import ENV, assertion
from test_model_registry import inputs as shared_snapshot_fixture
from test_predecessor_rows import CHILD_PLAN
from test_resolved_capacity_through_app import post_v1, v1_body
from test_shared_capacity_gate import HANDSHAKE_SECONDS, HeldSuppliedValue, Latch, hold_if_asked, limits

v1_snapshot = shared_snapshot_fixture

ROOT = Path(__file__).resolve().parents[2]
V1_BUNDLE = ROOT / "contracts/modeling/v1"
CONSUMERS = ROOT / "contracts/consumers/financial-modeling"
OWNER = Principal(subject="owner-1")
OTHER = Principal(subject="owner-2")
YIELD = ("issuer_fcf_yield", "1")
FY2025 = {"period": "FY2025", "period_end": "2025-12-31"}
UNDATED = {"filing_id": None, "provider_filing_date": None, "provider_accepted_date": None}


def hand_yield(operating, capex_spending, market_value):
    """100 × (CFO − capex spending) / equity market value, computed apart from the method and its reference."""
    with localcontext(Context(prec=60)):
        return 100 * (Decimal(operating) - Decimal(capex_spending)) / Decimal(market_value)


def close_to(value, expected):
    return value is not None and abs(value - expected) < Decimal("1e-30")


def yield_assumptions(*, sign="cash_outflow_negative", hold=False):
    items = [{"assumption_id": "capex_sign", "value_type": "text", "value": sign, "origin": "method_default",
              "rationale": "The cash-flow statement prints capex spending as a negative outflow"}]
    if hold:
        items.append({"assumption_id": "hold", "value_type": "boolean", "value": True, "origin": "method_default",
                      "rationale": "Test-only instruction to wait for the parent's verdict"})
    return AssumptionSet.model_validate({"version": "1", "effective_date": "2026-11-26", "assumptions": items})


def yield_request(evidence, *, sign="cash_outflow_negative", hold=False, predecessors=(), **changes):
    resolved = source(evidence, **(FY2025 | changes)).model_copy(update={"predecessors": tuple(predecessors)})
    return EvaluationRequestV2(
        model_id=YIELD[0], method_version=YIELD[1], assumptions=yield_assumptions(sign=sign, hold=hold),
        resolved=ResolvedSource.model_validate(resolved.model_dump()),
    )


class HeldFcfYield(FcfYieldModel):
    """The installed yield, held open by the parent when the assumptions ask for it."""

    def __init__(self, address: str) -> None:
        self.address = address

    def calculate(self, inputs, assumptions):
        hold_if_asked(self.address, assumptions)
        return super().calculate(inputs, assumptions)


@pytest.fixture
def run_root(tmp_path):
    root = tmp_path / "runs"
    root.mkdir(mode=0o700)
    return root


@pytest.fixture(autouse=True)
def child_imports_tests(monkeypatch):
    # A held child unpickles the test-only subclass, so it imports it from here.
    paths = [str(Path(__file__).resolve().parent)]
    if python_path := os.environ.get("PYTHONPATH"):
        paths.append(python_path)
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(paths))


@pytest.fixture
def latch():
    with tempfile.TemporaryDirectory(prefix="v1yield-") as directory:
        opened = Latch(directory)
        try:
            yield opened
        finally:
            opened.close()


@pytest.fixture
def start(monkeypatch):
    for name, value in ENV.items():
        monkeypatch.setenv(name, value)

    def create(root):
        monkeypatch.setenv("QOPENBB_MODEL_RUN_DIR", str(root))
        return bootstrap.create_app()

    return create


def save(run_root, evidence, owner=OWNER):
    FileEvidenceStore(run_root / EVIDENCE_DIRECTORY).save(evidence, owner)
    return evidence


def v1_files(run_root):
    return sorted(path.name for path in run_root.glob("*.json"))


def read(app, path, subject=OWNER.subject, query=None):
    """One signed GET on the listener; returns the status and the decoded body."""
    events = []
    token = assertion(claims={"sub": subject})

    async def receive():
        return {"type": "http.request", "body": b""}

    async def send(event):
        events.append(event)

    async def call():
        await app({
            "type": "http", "asgi": {"version": "3.0"}, "method": "GET", "path": path, "root_path": "",
            "query_string": urlencode(query or {}).encode(), "headers": [(b"authorization", f"Bearer {token}".encode())],
            "scheme": "http", "server": ("localhost", 80), "client": ("localhost", 1), "http_version": "1.1",
        }, receive, send)

    asyncio.run(call())
    return events[0]["status"], json.loads(b"".join(event.get("body", b"") for event in events[1:]))


def explained(run):
    """The output's reason and its check explanations: where the installed rules state why a value is withheld."""
    (output,) = run.outputs
    return " ".join(filter(None, (output.reason, *(check.explanation for check in run.checks))))


# --- Done: a verified yield readable at the v1 reader and by the saved-output widget --------


def test_a_bundle_slice_yields_a_verified_v1_fcf_yield_its_owner_and_the_widget_read(start, run_root):
    evidence = save(run_root, synthetic_bundle())
    run = open_resolved_orchestrator(run_root, CapacityGate()).evaluate(yield_request(evidence), OWNER)
    assert type(run) is ModelRun and run.owner_id == OWNER.subject
    assert (run.descriptor.model_id, run.descriptor.method_version) == YIELD
    (output,) = run.outputs
    expected = hand_yield(9156000000, 739000000, 222345903252)
    assert (output.output_id, output.status, output.unit) == ("fcf_yield", "verified", "percent")
    assert close_to(output.value, expected) and round(output.value, 7) == Decimal("3.7855431")
    assert [item.status for item in run.verification] == ["match"]
    named = facts()
    assert set(run.trace[0].source_record_ids) == {named[name].fact_id for name in ("cfo_2025", "capex_2025", "market_today")}
    provenance = run.inputs.provenance
    assert (provenance.origin, provenance.acquisition_id) == ("service_acquired", evidence.acquisition_id)
    # An ordinary v1 run: saved in the v1 store, nothing in the v2 store.
    assert v1_files(run_root) == [f"{run.run_id}.json"] and not (run_root / "v2").exists()
    app = start(run_root)
    status, body = read(app, f"/modeling/v1/runs/{run.run_id}")
    assert status == 200 and ModelRun.model_validate(body) == run
    assert read(app, f"/modeling/v1/runs/{run.run_id}", OTHER.subject)[0] == 404
    assert read(app, f"/modeling/v2/runs/{run.run_id}")[0] == 404
    widget_status, widget = read(app, "/modeling/v1/widget-results", query={"run_id": run.run_id, "output_id": "fcf_yield"})
    assert widget_status == 200
    documents = {path.name: json.loads(path.read_bytes()) for path in V1_BUNDLE.glob("*.json")}
    valid = response_checker(documents)
    assert valid("run", 200, body) and valid("widget", 200, widget)
    consumer = json.loads((CONSUMERS / "saved-output.v1.json").read_bytes())
    assert _widget_matches_run(consumer, widget, body, "fcf_yield")
    (row,) = widget["results"]
    assert (row["status"], row["unit"]) == ("verified", "percent")
    evaluator = json.loads((CONSUMERS / "issuer-fcf-yield.v1.json").read_bytes())
    assert (evaluator["model_id"], evaluator["method_version"], evaluator["output_id"]) == (*YIELD, output.output_id)
    assert evaluator["response"]["unit"] == output.unit


def test_quarter_rows_later_years_other_listings_and_other_dates_never_reach_the_run(run_root):
    extra = (
        provider_fact(period_kind="interim_standalone", period_start="2025-07-01", period_end="2025-09-30",
                      fiscal_period="Q3 2025", value="-180000000", **UNDATED),
        market_value_fact(period_end="2026-11-24", value="1", response_digest="e" * 64,
                          retrieved_at="2026-11-24T16:00:00+00:00", filing_id=None),
    )
    evidence = save(run_root, with_facts(synthetic_bundle(), *extra))
    service = open_resolved_orchestrator(run_root, CapacityGate())
    run = service.evaluate(yield_request(evidence, period="FY2024", period_end="2024-12-31"), OWNER)
    named = facts()
    held = {table.table_id: sorted(row.record_id for row in table.rows) for table in run.inputs.tables}
    assert held == {
        "cash_flows": sorted(named[name].fact_id for name in ("cfo_2024", "capex_2024")),
        "market_value": [named["market_today"].fact_id],
    }
    rows = [row for table in run.inputs.tables for row in table.rows]
    assert len(rows) == 3 and {row.context.frequency for row in rows if row.metric_id != "equity_market_value"} == {"annual"}
    (output,) = run.outputs
    assert output.status == "verified" and close_to(output.value, hand_yield(5000000000, 600000000, 222345903252))


# --- Withholding by the installed rules ---------------------------------------------------


def verified_case(cfo):
    return with_facts(synthetic_bundle(omit=("cfo_2025",)), provider_fact(
        metric_id="operating_cash_flow", original_label="operatingCashFlow", value=cfo))


@pytest.mark.parametrize(("cfo", "expected"), [
    ("500000000", hand_yield(500000000, 739000000, 222345903252)),
    ("739000000", Decimal(0)),
], ids=["negative-fcf", "zero-fcf"])
def test_negative_and_zero_fcf_are_preserved_as_verified_values(run_root, cfo, expected):
    evidence = save(run_root, verified_case(cfo))
    (output,) = open_resolved_orchestrator(run_root, CapacityGate()).evaluate(yield_request(evidence), OWNER).outputs
    assert output.status == "verified" and close_to(output.value, expected)
    assert (output.value < 0) if expected else output.value.is_zero()


def no_capex():
    return synthetic_bundle(omit=("capex_2024", "capex_2025"))


def undated_filing():
    bare = synthetic_bundle(omit=("cfo_2024", "capex_2024", "cfo_2025", "capex_2025"))
    return with_facts(bare, provider_fact(**UNDATED), provider_fact(
        metric_id="operating_cash_flow", original_label="operatingCashFlow", value="9156000000", **UNDATED))


def other_currency():
    return with_facts(synthetic_bundle(omit=("market_today",)), market_value_fact(currency="USD"))


def printed_inflow():
    return with_facts(synthetic_bundle(omit=("capex_2025",)), provider_fact(value="739000000"))


@pytest.mark.parametrize(("evidence", "sign", "reason"), [
    (no_capex, "cash_outflow_negative", "Incomplete annual cash-flow filing for 2025-12-31"),
    (lambda: synthetic_bundle(omit=("market_today",)), "cash_outflow_negative",
     "Missing issuer equity market value on 2026-11-26"),
    (undated_filing, "cash_outflow_negative", "unknown historical availability for cash-flow filing"),
    (other_currency, "cash_outflow_negative", "market value and cash flows require matching currency and scale"),
    (printed_inflow, "cash_outflow_negative", "capex sign contradicts the reported convention"),
    (synthetic_bundle, "spending_positive", "Missing or mismatched capex sign convention evidence"),
], ids=["missing-capex", "no-cutoff-market-value", "filing-without-receipt", "contradictory-currency",
        "contradictory-capex-sign", "capex-sign-assumption-differs"])
def test_the_installed_rules_withhold_with_a_specific_reason_and_no_number(run_root, evidence, sign, reason):
    saved = save(run_root, evidence())
    run = open_resolved_orchestrator(run_root, CapacityGate()).evaluate(yield_request(saved, sign=sign), OWNER)
    (output,) = run.outputs
    assert (output.status, output.value) == ("withheld", None)
    assert reason in explained(run)
    assert v1_files(run_root) == [f"{run.run_id}.json"]


# --- The run as a verified v1 parent --------------------------------------------------------


def parent_reference(run, part):
    (output,) = run.outputs
    return PredecessorReference(
        input_id="observations", model_id=YIELD[0], method_version=YIELD[1], output_id="fcf_yield",
        parent_slice=part, run_id=run.run_id,
        output_fingerprint=VerificationEvidence.fingerprint_output(output, run.trace, run.checks),
    )


def test_the_run_is_admitted_as_a_v1_parent_and_a_public_run_on_the_same_inputs_is_not(start, run_root):
    evidence = save(run_root, synthetic_bundle())
    request = yield_request(evidence)
    run = open_resolved_orchestrator(run_root, CapacityGate()).evaluate(request, OWNER)
    part = request.resolved.slice
    resolver = PredecessorResolver(FileRunStore(run_root), FileRunStore(run_root / "v2", ModelRunV2),
                                   installed_issuer_methods()[0])
    child = ResolvedSource(bundle_id=evidence.bundle_id, slice=part, predecessors=(parent_reference(run, part),))
    (item,) = resolver(evidence, child, OWNER, CHILD_PLAN)
    row = item.row
    assert (row.value, row.category, row.entity_id, row.metric_id) == (
        run.outputs[0].value, "house_verified", "SAP.DE", "issuer_fcf_yield.fcf_yield",
    )
    assert (row.context.unit, row.context.quantity, row.context.period_end, row.context.fiscal_period) == (
        "percent", "rate", date(2025, 12, 31), "FY2025",
    )
    assert row.published_at == facts()["market_today"].retrieved_at
    # The same method on the same numbers, submitted by a caller, reaches verified status too.
    body = EvaluationRequest(model_id=YIELD[0], method_version=YIELD[1], inputs=run.inputs,
                             assumptions=request.assumptions).model_dump_json().encode()
    status, public = post_v1(start(run_root), body)
    assert status == 200 and public["outputs"][0]["status"] == "verified"
    public_run = ModelRun.model_validate(public)
    child = ResolvedSource(bundle_id=evidence.bundle_id, slice=part, predecessors=(parent_reference(public_run, part),))
    with pytest.raises(PredecessorRefused) as refused:
        resolver(evidence, child, OWNER, CHILD_PLAN)
    assert refused.value.code == "parent_source"


# --- Refusals, ownership, capacity and root safety ------------------------------------------


def refuse_children(monkeypatch):
    def no_child(*args, **kwargs):
        raise AssertionError("a child must not be started")

    monkeypatch.setattr(execution.ModelExecutor, "_execute", no_child)


def test_predecessor_references_to_a_v1_method_are_refused_before_any_child(monkeypatch, run_root):
    evidence = save(run_root, synthetic_bundle())
    reference = PredecessorReference(
        input_id="cash_flows", model_id="test-only-context-sum", method_version="1", output_id="total",
        parent_slice=source(evidence).slice, run_id="f" * 32, output_fingerprint="e" * 64,
    )
    gate = CapacityGate()
    service = open_resolved_orchestrator(run_root, gate)
    refuse_children(monkeypatch)
    with pytest.raises(PredecessorRefused) as refused:
        service.evaluate(yield_request(evidence, predecessors=(reference,)), OWNER)
    assert refused.value.code == "predecessor_table"
    gate.admit()
    gate.release()
    assert v1_files(run_root) == []


def test_a_foreign_bundle_is_the_same_not_found_as_a_missing_one(monkeypatch, run_root):
    foreign = save(run_root, synthetic_bundle(owner_id=OTHER.subject), OTHER)
    service = open_resolved_orchestrator(run_root, CapacityGate())
    refuse_children(monkeypatch)
    errors = []
    for request in (yield_request(foreign), yield_request(foreign).model_copy(update={
        "resolved": yield_request(foreign).resolved.model_copy(update={"bundle_id": "absent"})})):
        with pytest.raises(BundleNotFound) as error:
            service.evaluate(EvaluationRequestV2.model_validate(request.model_dump()), OWNER)
        errors.append(error.value.args)
    assert errors == [("evidence bundle not found",)] * 2
    assert v1_files(run_root) == []


def held_service(run_root, latch, gate):
    """The resolved orchestrator with the installed yield's binding on a held subclass of the installed object."""
    return ResolvedOrchestrator(
        ModelRegistry((HeldFcfYield(latch.address),)), {YIELD: installed_methods()[1][YIELD]}, installed_slice_tables(),
        FileEvidenceStore(run_root / EVIDENCE_DIRECTORY), run_root, gate=gate,
    )


def held(service, latch, evidence):
    caller = ThreadPoolExecutor(max_workers=1)
    running = caller.submit(service.evaluate, yield_request(evidence, hold=True), OWNER)
    connection, pid = latch.running_child()
    caller.shutdown(wait=False)
    return running, connection


def test_a_run_root_opened_to_others_during_the_child_is_refused_before_the_v1_save(run_root, latch):
    evidence = save(run_root, synthetic_bundle())
    running, connection = held(held_service(run_root, latch, CapacityGate()), latch, evidence)
    with connection:
        run_root.chmod(0o770)
        connection.sendall(b"finish")
        with pytest.raises(RunStoreError):
            running.result(timeout=HANDSHAKE_SECONDS)
    assert v1_files(run_root) == []


def test_a_failed_v1_child_surfaces_the_installed_code_and_releases_the_slot(run_root, latch):
    evidence = save(run_root, synthetic_bundle())
    gate = CapacityGate()
    running, connection = held(held_service(run_root, latch, gate), latch, evidence)
    with connection:
        with pytest.raises(ExecutionError, match="^capacity$"):
            gate.admit()
        connection.sendall(b"fail")
        with pytest.raises(ExecutionError) as error:
            running.result(timeout=HANDSHAKE_SECONDS)
    assert error.value.code == "execution_failed"
    gate.admit()
    gate.release()
    assert v1_files(run_root) == []


@pytest.fixture
def listener(monkeypatch, tmp_path, latch, start):
    """The real application with a held public v1 method and the held yield on the analysis side."""
    created = []
    construct = CapacityGate.__init__

    def recording_gate(self, *args, **kwargs):
        construct(self, *args, **kwargs)
        created.append(self)

    installed = next(entry for entry in bootstrap._INSTALLED_METHODS if entry[0].describe().model_id == YIELD[0])
    monkeypatch.setattr(CapacityGate, "__init__", recording_gate)
    monkeypatch.setattr(bootstrap, "_INSTALLED_METHODS", ((HeldSuppliedValue(latch.address), MethodBinding(limits())), installed))
    monkeypatch.setattr(resolved_orchestrator, "installed_issuer_methods",
                        lambda: (ModelRegistry((HeldFcfYield(latch.address),)), {YIELD: installed[1]}))
    root = tmp_path / "runs"
    root.mkdir(mode=0o700)
    app = start(root)
    (gate,) = created
    evidence = save(root, synthetic_bundle())
    return app, open_resolved_orchestrator(root, gate), evidence


def test_a_held_public_v1_evaluation_refuses_the_resolved_yield_and_the_reverse(listener, latch, v1_snapshot):
    app, service, evidence = listener
    with ThreadPoolExecutor(max_workers=1) as caller:
        public = caller.submit(post_v1, app, v1_body(hold=True, v1_snapshot=v1_snapshot))
        connection, _ = latch.running_child()
        with connection:
            with pytest.raises(ExecutionError, match="^capacity$"):
                service.evaluate(yield_request(evidence), OWNER)
            connection.sendall(b"finish")
            assert public.result(timeout=HANDSHAKE_SECONDS)[0] == 200
        analysis = caller.submit(service.evaluate, yield_request(evidence, hold=True), OWNER)
        connection, _ = latch.running_child()
        with connection:
            status, refusal = post_v1(app, v1_body(hold=False, v1_snapshot=v1_snapshot))
            assert (status, refusal["code"]) == (503, "capacity")
            connection.sendall(b"finish")
            assert analysis.result(timeout=HANDSHAKE_SECONDS).outputs[0].status == "verified"


# --- Registration ---------------------------------------------------------------------------


def test_the_v2_registry_binds_the_installed_yield_object_and_v2_discovery_does_not_list_it():
    v1_registry, v1_bindings = installed_methods()
    assert set(v1_bindings) == V1_METHODS
    registry, bindings = installed_issuer_methods()
    assert registry.resolve(*YIELD) is v1_registry.resolve(*YIELD)
    assert bindings[YIELD] is v1_bindings[YIELD]
    assert registry.resolve(*YIELD).describe() == v1_registry.resolve(*YIELD).describe()
    listed = {(item["model_id"], item["method_version"]) for item in v2_method_listing(registry)["models"]}
    assert YIELD not in listed and not listed & V1_METHODS
    assert set(installed_slice_tables()) >= {YIELD}


def test_a_v1_plan_with_a_predecessor_table_is_not_bound(run_root):
    registry, bindings = installed_methods()
    cash, _ = installed_slice_tables()[YIELD]
    plan = (cash, SliceTable(table_id="market_value", statements=("market",), predecessors=True))
    with pytest.raises(ValueError, match="predecessor"):
        ResolvedOrchestrator(
            ModelRegistry((registry.resolve(*YIELD),)), {YIELD: bindings[YIELD]}, {YIELD: plan},
            FileEvidenceStore(run_root / EVIDENCE_DIRECTORY), run_root, gate=CapacityGate(),
        )


def test_a_v1_method_the_v1_list_does_not_install_is_not_bound(run_root):
    limits_only = MethodBinding(limits())
    key = ("test-only-supplied-value", "1")
    plan = (SliceTable(table_id="observations", statements=("cash_flow",), captures=("provider_api",)),)
    with pytest.raises(ValueError, match="installed version 1 method"):
        ResolvedOrchestrator(
            ModelRegistry((HeldSuppliedValue("unused"),)), {key: limits_only}, {key: plan},
            FileEvidenceStore(run_root / EVIDENCE_DIRECTORY), run_root, gate=CapacityGate(),
        )
