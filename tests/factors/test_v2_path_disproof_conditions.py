"""The v2 path survives its three disproof conditions (equity storybook task 3.5, requirement 6.5).

The design ("The v2 path") adds an issuer-analysis path beside the adopted v1
modeling contract and names three observations that would disprove it. Each group
below is one end-to-end check on the code as built: every method runs in a real
child process and every route is served by the real `create_app`. Each fails if
its condition is violated.

1. The adopted v1 bundle is byte-identical. Saved Workspace dashboards and the
   adopted consumer mapping bind to those 14 documents. A changed byte means a
   saved FCF yield could be read under a different unit, rule or meaning than the
   one its owner verified, so v2 must not touch them. The documents are pinned to
   the SHA-256 they had at commit 50020c7, before this feature began, so a change
   to an adopted document together with a matching generator change still fails.

2. No caller-supplied number enters a chain as a service result. An analysis
   chains verified outputs: a parent's verified yield becomes a `house_verified`
   row of a child, and the child's finding inherits that verified status. A
   caller can make the installed yield verify on any numbers it types in, because
   verification only proves the arithmetic. If such a run could become a parent,
   a typed-in number would be presented as an output the service derived from
   frozen historical evidence. So only a run the service itself resolved from the
   child's own bundle may enter, and no public route accepts a resolved carrier.

3. The installed rule and reference helpers process a v2 snapshot without edits
   to v1 types. The eligibility rule, cutoff test, tolerance comparison and
   reference verification that make a v1 yield trustworthy must judge v2 rows
   unchanged; a v2 path that needed edited v1 types would silently change v1
   behaviour and the meaning of every saved v1 run. The method-specific
   `issuer_reference` is the exception by design: it refuses any snapshot
   version other than "1", so it can leave a v2 run unverified but never verify
   it. The probes therefore supply an independent reference function through the
   generic `Reference`, with the installed percent tolerance. The v1 modules are pinned to
   their 50020c7 digests, except the files the design lists under "Existing
   files changed for v2".

The test-only methods here are probes. None is installed and none is a financial
result; Condition 2 runs the registered v2 `issuer_equity_fcf_yield@1` on the
synthetic issuer-neutral example, and Condition 3 probes the installed v1 helpers
on the retained SAP.DE figures.
"""

import hashlib
import json
import os
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Context, Decimal, localcontext
from pathlib import Path

import pytest
import qopenbb_data.modeling as modeling_package
from fixtures import issuer_example_chain as chain
from fixtures import issuer_example_data as data
from fixtures import issuer_example_tables as tables
from fixtures.issuer_example_rows import Identity, Report
from qopenbb_ci.modeling_bundle import _payloads
from qopenbb_data.modeling.contracts.descriptors import ModelDescriptor, OutputDescriptor
from qopenbb_data.modeling.contracts.equity_capture import IssuerReportFact, ProviderFact
from qopenbb_data.modeling.contracts.equity_evidence import EvidenceBundle
from qopenbb_data.modeling.contracts.inputs import (
    Assumption,
    AssumptionSet,
    FinancialContext,
    InputSnapshot,
    Observation,
    ObservationTable,
    SourceProvenance,
)
from qopenbb_data.modeling.contracts.results import ModelRun, VerificationEvidence
from qopenbb_data.modeling.contracts.trace import TraceEntry
from qopenbb_data.modeling.contracts.v2 import (
    EvaluationRequestV2,
    InputSnapshotV2,
    ModelRunV2,
    OutputContext,
    OutputResultV2,
    PredecessorReference,
    ResolvedSource,
)
from qopenbb_data.modeling.models.protocol_v2 import CandidateOutputV2, CandidateResultV2
from qopenbb_data.modeling.models.registry import ModelRegistry
from qopenbb_data.modeling.service import bootstrap, execution
from qopenbb_data.modeling.service.bootstrap import installed_methods
from qopenbb_data.modeling.service.evaluation import EvaluationRequest
from qopenbb_data.modeling.service.evidence_resolver import slice_restriction
from qopenbb_data.modeling.service.evidence_slice_tables import SliceTable
from qopenbb_data.modeling.service.evidence_store import FileEvidenceStore
from qopenbb_data.modeling.service.execution import CapacityGate, ExecutionLimits
from qopenbb_data.modeling.service.issuer_bootstrap import installed_issuer_methods
from qopenbb_data.modeling.service.orchestrator import MethodBinding
from qopenbb_data.modeling.service.ports import Principal
from qopenbb_data.modeling.service.predecessor_rows import PredecessorRefused
from qopenbb_data.modeling.service.resolved_orchestrator import (
    EVIDENCE_DIRECTORY,
    ResolvedOrchestrator,
    open_resolved_orchestrator,
)
from qopenbb_data.modeling.service.run_store import FileRunStore, RunStoreError
from qopenbb_data.modeling.validation.lifecycle import evaluate_run
from qopenbb_data.modeling.verification.factors.issuer_reference import issuer_reference
from qopenbb_data.modeling.verification.reference import Reference
from test_acquired_evaluation import data_api
from test_evidence_slice_resolution import source, synthetic_bundle
from test_model_identity import ENV
from test_public_route_refuses_resolved_carriers import CARRIERS, accepted_body
from test_v2_discovery_and_run_reader import exchange, signed

ROOT = Path(__file__).resolve().parents[2]
V1_BUNDLE = ROOT / "contracts/modeling/v1"
# The package the tests import, so a scratch copy on PYTHONPATH is checked as it runs.
MODELING = Path(modeling_package.__file__).resolve().parent
OWNER = Principal(subject="owner-1")
YIELD = ("issuer_fcf_yield", "1")
ANNUAL_FCF = ("issuer_annual_fcf", "1")
EQUITY_YIELD = ("issuer_equity_fcf_yield", "1")
CAPEX_METRIC = "capital_expenditures"
CAPEX_SIGN_BASIS = {"additive": "cash_outflow_negative", "subtractive": "spending_positive"}
FY2025 = {"period": "FY2025", "period_end": "2025-12-31"}
YIELD_PLAN = (
    SliceTable(
        table_id="cash_flows",
        statements=("cash_flow",),
        captures=("provider_api",),
        metric_ids=("operating_cash_flow", "capital_expenditures"),
    ),
    SliceTable(
        table_id="market_value",
        statements=("market",),
        captures=("provider_api",),
        metric_ids=("equity_market_value",),
        share_classes=("ordinary",),
    ),
)
EXAMPLE_IDENTITY = tables.EXAMPLE_IDENTITY
EXAMPLE_Y3 = data.ACTUAL_YEARS[-1]
EXAMPLE_PUBLISHED = date(2026, 2, 20)
EXAMPLE_PUBLISHED_AT = datetime(2026, 2, 20, 0, 0, tzinfo=UTC)
EXAMPLE_CREATED_AT = datetime(2026, 4, 1, 9, 0, tzinfo=UTC)
V2_CLASSES = {"candidate_class": CandidateResultV2, "output_class": OutputResultV2, "run_class": ModelRunV2}


def hand_yield(cfo: int, capex_spending: int, market_cap: int) -> Decimal:
    with localcontext(Context(prec=60)):
        return Decimal(100) * (Decimal(cfo) - Decimal(capex_spending)) / Decimal(market_cap)


def close_to(actual: Decimal, expected: Decimal) -> bool:
    return abs(actual - expected) <= Decimal("1e-7")


def undated_filing() -> EvidenceBundle:
    """The synthetic SAP bundle with every cash-flow line stripped of publication dates."""
    evidence = synthetic_bundle()
    undated = tuple(
        fact.model_copy(update={"published_at": None})
        if fact.entity_id == "SAP" and fact.statement == "cash_flow" else fact
        for fact in evidence.provider_facts
    )
    return EvidenceBundle.model_validate(
        evidence.model_dump() | {"provider_facts": [item.model_dump() for item in undated]}
    )


def probe_assumptions(effective: date = date(2026, 11, 26)) -> AssumptionSet:
    return AssumptionSet(
        version="1",
        effective_date=effective,
        assumptions=(
            Assumption(
                assumption_id="capex_sign",
                value_type="text",
                value="cash_outflow_negative",
                origin="method_default",
                rationale="Provider cash-flow statements print capital expenditure as a negative outflow",
            ),
        ),
    )


# The retained SAP.DE FY2025 case: CFO EUR 9,156m less capex spending EUR 739m over
# equity market value EUR 222,345,903,252 on 2026-11-26, computed apart from any method.
SAP_FY2025_YIELD = hand_yield(9156000000, 739000000, 222345903252)

# --- Condition 1 records ---------------------------------------------------------------------

# SHA-256 of each adopted v1 payload document at commit 50020c7, before this feature
# (`git show 50020c7:contracts/modeling/v1/<name> | sha256sum`). The manifest is left
# out: its `source_revision` moves with each accepted task by owner decision
# (tasks.md, "Frozen first"), while its `files` digests must equal these.
ADOPTED_V1_PAYLOADS = {
    "apps.json": "f7c03cef44530d627eb069348ea6999c61a1d8eaf6d9bf2f5ee6cd6a4e3aa859",
    "apps.schema.json": "b7c027e6707d190b92bd0d11a0a46824e7a389772c275bba29cca6a01ee0fcee",
    "descriptors.json": "e986265123f3ad4ec0f42b7d48fa92c32a34eb4a2a10e67e3f2de9933e535d8e",
    "evaluation-request.schema.json": "8470c9d75cf65363f4f4e13c7f779a97c805b08893086a1c5b66ee165cc3c591",
    "input-snapshot.schema.json": "8689e1b2d7c5b6c88cfa5c2f2628d647abde28533f4eeeac4daf3bd39b5cc870",
    "model-descriptor.schema.json": "794594bbdcad9891051b5485f1543147c71e9c743be53279c5514a66ddce5f8d",
    "model-listing.schema.json": "fb8098aa09f45600f17f502b8067a5b25ba8ae864e0fb81a2b5f0e67e95f003f",
    "model-run.schema.json": "c10cb0dad8df44895ba33550028678a93513e4a83b73bb50b7e3cfa742c0d9a9",
    "openapi.json": "c72406e1d787c71297d6a247a75ac1e3b7e244d2361572bc267ea07ad44eac22",
    "rule-descriptor.schema.json": "28e1b66461b5662516b69599d9b891ccd22ee8a2547fdc0518b060beac614db8",
    "safe-error.schema.json": "70b61ad2224e3ecd7f1de2b04aa4ef01f56b19d1f640b217de74756614856ab5",
    "widget-projection.schema.json": "2c83de0ea4a51f6c78d5f5115dd380a340c4e7873e85e392190dd5c59547ab16",
    "widgets.json": "f37e4e2e3783ec382a31b8b7ca40b04978cc8a5382ac05d7733284224689e3a4",
    "widgets.schema.json": "a209d1e575356a466bdf6d9aaa481e7c124f082a693fae48ae22d65264e462e0",
}

# --- Condition 3 records ---------------------------------------------------------------------

# Files of the modeling package at 50020c7 that v2 may change, exactly the design's
# row "Existing files changed for v2": the worker's snapshot dispatch and transport,
# the lifecycle's run and output class parameters, the run store's run class, the
# injected capacity gate and the `/modeling/v2` mount in `create_app`.
DESIGN_CHANGED_FOR_V2 = frozenset({
    "service/execution_worker.py", "service/execution_transport.py",
    "validation/lifecycle.py", "validation/outputs.py",
    "service/run_store.py", "service/run_store_transport.py", "service/run_store_worker.py",
    "service/execution.py", "service/orchestrator.py", "service/bootstrap.py",
})

# SHA-256 of every other file of the modeling package at 50020c7
# (`git show 50020c7:services/data-api/qopenbb_data/modeling/<path> | sha256sum`).
# A later task that edits one of these has edited v1 and must return to design.
V1_MODULES = {
    # The v1 contract types: snapshot, observation, cutoff, descriptor, check, run and
    # trace. v2 subclasses them; an edit would change every saved v1 run's meaning.
    "__init__.py": "86c3964ce46b36b64942f53c659bf91bcf1543597170e147e9ba66d6a9f7621f",
    "contracts/__init__.py": "32716952cf6118992aefd7f61be89ff45220adf6b5d68823cf7bb6cf13d4e1e8",
    "contracts/checks.py": "3be71ede34676a3c2f66967ca633e46df1d88c8cec60e95a676d246d623eeef8",
    "contracts/common.py": "723771f4771c0345e8ba6080410681232102d428f46c6771135934030a59c144",
    "contracts/descriptors.py": "0ebbd2c333ed0877b944ee00298091116b3087441d4f312081e8fb63842cd715",
    "contracts/inputs.py": "6da35d7c2f71fdfa4c4017621009713ec379e072a0670312ed9bd9cbbbdc64a2",
    "contracts/results.py": "86046514b3804ae65f4a1f189f1386af6fff043644e86316f75c14b45b4f6fa0",
    "contracts/trace.py": "6d691bf39009a710d5cc3a270d81abe716988d865bcf30fb6e36d4b2b2897127",
    # The method protocol and registry the installed methods and the v2 registry share.
    "models/__init__.py": "d9e62fef5d27ff8ad411e2d4bea9f67c6517818933eb6bc8185a4dc44e837996",
    "models/protocol.py": "20193d819178301f14e1231d8646aec9ac4111c3b46bca6d406304b114bd7eeb",
    "models/registry.py": "73fb723ac7d60a667224f613b2ecb2175f692df7374cd5921de2886a61e37d8a",
    # The installed methods and their input helpers: filing selection, cutoff
    # eligibility and the FCF yield that an analysis reuses as a v1 run.
    "models/factors/__init__.py": "8a418d5530e80092ffaa808805be6b5ff8006a44ad74dd94a4b5805e14647296",
    "models/factors/comparison.py": "c4be56c1928afd5846e26a1af78ad59438e2492643c3c659db6ec1f7f6c4de09",
    "models/factors/diagnostics.py": "5d26344cbc4d52a83d6f6587605fc1840211431bddb0b489255318aaca08b9f2",
    "models/factors/earnings_variance.py": "2c6172a33a873b3f875753fc89c6a69839cf8b6b0565d7a2a28962d2a30853dc",
    "models/factors/fcf_yield.py": "4a430ba98b08fb839ff03df13ad7ec4eb934cbb1e644bf551ccbc88a56fb2437",
    "models/factors/filings.py": "e0a361ce094fc44ac3d3712572463a07e4e8b0fd28be925e2367c2037ac4b582",
    "models/factors/method_inputs.py": "3bec36d61402595f55128d29c647c27458d868a0a292c0a9482812ba325dc2af",
    "models/factors/momentum.py": "8bf73932dd7a804f63e2c0e8e0ed1be3f855fbbabcacb9a17c4ee5188fd658a2",
    "models/factors/real_yield.py": "f7b116092ebd807d316faffc1bdd2909312e4f23fa51fa75311f87370ba952c8",
    "models/factors/retrieved_history.py": "370ac486917541d928759d86fbe3d7c4dd93ebd2eae2027208f5cbdca76156b4",
    "models/factors/retrospective.py": "bc003d479fd0884219bd647a6a2093613ebbfd3725efeb3a5ac1939b5bac55ac",
    "models/factors/sessions.py": "1b7468776754b40e039d47387f156e06b2e1fb80690c3d0ca8f58193345f5717",
    "models/factors/study_groups.py": "88534c190b38547abe9a6c1ddb9e45f926ff003e96f8c7c47030aecde255c249",
    "models/factors/study_schedule.py": "e5664af6832b44ed2505e516176000bed49b3354bd623bec0be2aee5dad907ba",
    "models/factors/volatility.py": "50f0b02f99497fe377411df44ef2b66a79009426bc1b110b556d72960e342388",
    # The rule stage and tolerance comparison every run passes through.
    "validation/__init__.py": "7afcb3be708d318199588844a4757ce5f1e49853c941393290340ff3cdaaedda",
    "validation/rules.py": "981e7709f29b43ea4e225a785850d856e849c2ab3d5ccb5f1a9828636dfa2439",
    "validation/tolerance.py": "adf346599b5cf7fb10142a0941ed0882a1aa71453fe733e441b1c4c7b6a11000",
    # The independent references and the verification that assigns verified status.
    "verification/__init__.py": "0b202c1c57586bf94ffa8ed2e482416dcdd5e495e65886fc1e5f3c830c63a9e3",
    "verification/reference.py": "a5e41bd51811c79da96c2c64528d30bdb6500680dd906da176dcaf2368a87bac",
    "verification/factors/__init__.py": "cc2116582fbe49174d339243c32d4b0e5284700daa0f6d2cc169e4e9b7339d79",
    "verification/factors/earnings_variance_reference.py": "ce3e6e78e51ad00eedada4ef18ebe0cf6ad88b23f6c7c156559a99b0be7eb351",
    "verification/factors/etf.py": "ec6d175b94b87f8ff1f9493667fe1d9f83b6f764022c8bb5a6c34281bdab216b",
    "verification/factors/issuer_reference.py": "4f879c5b214cf7fe23d9d695ca5529930c7f9f76715622e1f832622ccd6dbeeb",
    "verification/factors/regime_reference.py": "e3c53f6e052292ccec317a3f6f8efef6965806cb2b7210066a4675c47327f09c",
    "verification/factors/retrospective_reference.py": "4a76371d2a909e21c57d655d1a4212888d935215470b208c8c08f7da06e28592",
    "verification/factors/timing_inputs.py": "b960f7025388bbc478fe6c87653e4e587adaab6ed393d4455384764033510c04",
    "verification/factors/timing_reference.py": "a89bb8971b8a80196bd5b51dab9b88c86cae63f28e3a402bb511854f556dbd9c",
    # The public v1 service surface: request types, ports, routes, identity, widget
    # projection, acquisition and its calendar. The public route's refusal of
    # resolved carriers and the service-minted acquisition identity live here.
    "service/__init__.py": "9c86e6842fc2a7a8c02418c0254611768b7ccaf910d3bc3151d928824b1480b4",
    "service/acquisition.py": "a7dd06e2f0615cb07e95e19735dddbc6f44668c152c891204826a28c486ccb56",
    "service/acquisition_http.py": "d5a447f612cf8b9656d4f08f8e70d9967f9ba893ffb23f9d390656a1287ebb9d",
    "service/calendars/nyse_arca.json": "aeba7d8279aa952fa63342a3014f5e253f79be7b292bfa439bcdd92577bf4284",
    "service/evaluation.py": "e69e6a6a5e79ab2eb6c68f81863292fbecc62de9edd5d961f7d0ca828d9615b0",
    "service/execution_decimal.py": "9834c55f9cfb9339f798e5a555d89bd154619d68a605afb1f93430634fe10df3",
    "service/http.py": "932eb664564040301e1ac8be468b4757d0f5062148a6385ce53a2299f9a87bff",
    "service/http_errors.py": "79867fdc29ab080f571bb22c29d7f7b7051848e9d3108b84efd442ac193f5f71",
    "service/identity.py": "90939f2ee45c82bc342df23bd6f17e20bf17ddf6b123e726133d8b1c18451705",
    "service/ports.py": "f32b134529557f5078c4605659517380e40b34a0a3f0ffd247df200982d58583",
    "service/story_acquisition.py": "5445511cd803ef658bdf189b105401e21f2edc77e138e1c1e8bd15f3e3e7140a",
    "service/story_schedule.py": "c17418e84f4486e329102ce58fcfb5501ce3a35926256004571a08436b17a60b",
    "service/widget_discovery.py": "4d405d8ffb79986770cbf87913d110a94acdeef544f2aea43d453a8c7233b761",
    "service/widget_projection.py": "6426bd2f6fdc356cb52d8ee23ed1499cbf54e4c358679f9d3322613d439cb2cb",
}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


# --- Test-only probes ------------------------------------------------------------------------


def _rate_context(period_end):
    # A yield is a rate measured at a date: no currency, no scale, not additive.
    return OutputContext(unit="percent", currency=None, scale=0, quantity="rate", period_end=period_end)


class InstalledYieldOnV2:
    """TEST-ONLY probe: the installed FCF yield, unedited, run as a v2 method.

    It keeps the installed descriptor, rule identities and calculation and changes
    only the snapshot version it reads, so the installed availability rule, filing
    selection and cutoff test judge a v2 snapshot as they judge a v1 one. It states
    the yield's context as a rate at the cutoff date. `shift` moves the value off
    the reference, to show that the tolerance comparison runs.
    """

    def __init__(self, model_id, shift=Decimal(0)):
        self.model_id, self.shift = model_id, shift
        self.installed = installed_methods()[0].resolve(*YIELD)

    def describe(self):
        descriptor = self.installed.describe()
        return descriptor.model_copy(update={"model_id": self.model_id, "input_schema_version": "2"})

    def calculate(self, inputs, assumptions):
        result = self.installed.calculate(inputs, assumptions)
        outputs = tuple(
            CandidateOutputV2(
                output_id=item.output_id, reason=item.reason,
                value=item.value if item.value is None or not self.shift else item.value + self.shift,
                context=None if item.value is None else _rate_context(inputs.cutoff.observation_date),
            )
            for item in result.outputs
        )
        return CandidateResultV2(outputs=outputs, trace=result.trace)


ON_V2 = "test-only-yield-on-v2"
PERTURBED = "test-only-perturbed-yield-on-v2"
INSTALLED_REFERENCE = "test-only-yield-on-v2-installed-reference"
CHAIN = ("test-only-yield-level", "1")
# The installed test-only v2 fixture, used here only as a verified v2 parent.
FIXTURE = ("test-only-context-sum", "1")


class YieldLevel:
    """TEST-ONLY v2 child: restates the one yield it receives as a predecessor row."""

    def describe(self):
        return ModelDescriptor(
            model_id=CHAIN[0], method_version=CHAIN[1], input_schema_id="test-only-yield-parents",
            input_schema_version="2", output_schema_id="test-only-yield-level", rule_set_version="1",
            reference_version="1", entity_types=("test-only-entity",), period_types=("cutoff_date", "fiscal_year"),
            input_ids=("parents",),
            outputs=(OutputDescriptor(
                output_id="level", unit="percent", required_input_ids=("parents",),
                semantic_definition="TEST-ONLY: the yield of the single verified parent in table 'parents'",
            ),),
        )

    def calculate(self, inputs, assumptions):
        (row,) = (row for table in inputs.tables for row in table.rows)
        trace = TraceEntry(
            trace_id="trace-level", formula_id="test_only_yield_level", formula_version="1",
            expression="the parent yield", output_id="level", input_ids=("parents",),
            source_record_ids=(row.record_id,),
        )
        return CandidateResultV2(
            outputs=(CandidateOutputV2(output_id="level", value=row.value,
                                       context=_rate_context(row.context.period_end)),),
            trace=(trace,),
        )


def _parent_values(inputs, assumptions):
    values = [row.value for table in inputs.tables if table.table_id == "parents" for row in table.rows]
    return values[0] if len(values) == 1 else None


def _single_period(_inputs, _assumptions):
    return 1, 1


@pytest.fixture(autouse=True)
def child_imports_tests(monkeypatch):
    # Each child unpickles the probes above, so it imports them from this directory.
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
def app(monkeypatch, run_root):
    """The real listener on the run root, its acquisition origin set by each test."""
    for name, value in ENV.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("QOPENBB_MODEL_RUN_DIR", str(run_root))

    def start(origin="http://127.0.0.1:9"):
        monkeypatch.setenv("QOPENBB_MODEL_DATA_ORIGIN", origin)
        return bootstrap.create_app()

    return start


def save_bundle(run_root, evidence):
    FileEvidenceStore(run_root / EVIDENCE_DIRECTORY).save(evidence, OWNER)
    return evidence


def run_files(run_root):
    return sorted(str(path.relative_to(run_root)) for path in run_root.rglob("*.json")
                  if EVIDENCE_DIRECTORY not in path.parts)


def post_evaluation(application, body):
    status, payload = exchange(application, "POST", "/modeling/v1/evaluations", signed(OWNER.subject),
                               json.dumps(body).encode())
    return status, json.loads(payload)


# --- Condition 1: the adopted v1 bundle is byte-identical ------------------------------------


def test_the_adopted_v1_bundle_is_byte_identical_to_its_state_before_the_feature():
    generated = _payloads()
    adopted = {path.name: path.read_bytes() for path in V1_BUNDLE.iterdir() if path.is_file()}
    assert set(adopted) == set(ADOPTED_V1_PAYLOADS) | {"manifest.json"}
    assert set(generated) == set(ADOPTED_V1_PAYLOADS)
    for name, digest in ADOPTED_V1_PAYLOADS.items():
        # The tree regenerates the adopted bytes, and both equal the pre-feature bytes.
        assert generated[name] == adopted[name], name
        assert sha256(adopted[name]) == digest, name
    manifest = json.loads(adopted["manifest.json"])
    assert manifest["files"] == ADOPTED_V1_PAYLOADS


def test_v1_discovery_and_documents_name_no_v2_method_or_route(app):
    v2_methods = [descriptor.model_id.encode() for descriptor in installed_issuer_methods()[0].descriptors()
                  if descriptor.input_schema_version == "2"]
    assert v2_methods
    listener = app()
    for path in ("/modeling/v1/models", "/modeling/v1/widgets.json", "/modeling/v1/apps.json"):
        status, body = exchange(listener, "GET", path, signed(OWNER.subject))
        assert status == 200, path
        assert not any(method in body for method in v2_methods), path
    for path in V1_BUNDLE.iterdir():
        payload = path.read_bytes()
        assert b"/modeling/v2" not in payload and not any(method in payload for method in v2_methods), path.name


# --- Condition 2: no caller-supplied number enters a chain as a service result ---------------


def _v2_yield_bundle(identity: Identity) -> EvidenceBundle:
    """An `equity_evidence@2` bundle with closing price and anchored share count for `issuer_equity_fcf_yield@1`."""
    base = chain.bundle_of(identity)
    report_id = tables.annual_report(EXAMPLE_Y3).report_id
    price = ProviderFact(
        entity_id=identity.entity_id,
        metric_id=f"closing_price.{data.SHARE_CLASS}",
        statement="market",
        original_label="closing_price",
        value=data.CLOSING_PRICE,
        unit="currency_per_share",
        currency=data.CURRENCY,
        scale=0,
        sign="additive",
        quantity="rate",
        period_kind="balance_date",
        period_end=identity.cutoff.observation_date,
        perimeter="issuer_consolidated",
        share_class=data.SHARE_CLASS,
        retrieved_at=identity.cutoff.decision_at,
        provider="synthetic_market",
        endpoint="closing_quote",
        query=(("symbol", "SYNA"),),
        response_digest="1" * 64,
        report_id="quote.syna-2026-03-31",
        published_at=identity.cutoff.decision_at,
    )
    shares = IssuerReportFact(
        entity_id=identity.entity_id,
        metric_id=f"shares_outstanding.{data.SHARE_CLASS}@{report_id}",
        report_id=report_id,
        report_type="annual",
        statement="supplementary",
        value=Decimal(100),
        unit="shares",
        currency=None,
        scale=data.SCALE,
        basis="balance",
        quantity="stock",
        period_kind="balance_date",
        period_start=None,
        period_end=EXAMPLE_Y3.period_end,
        fiscal_period=EXAMPLE_Y3.label,
        perimeter="issuer_consolidated",
        share_class=data.SHARE_CLASS,
        report_title=data.report_title(EXAMPLE_Y3),
        page=210,
        published_at=EXAMPLE_PUBLISHED_AT,
    )
    return EvidenceBundle.model_validate(
        base.model_dump() | {"provider_facts": (price.model_dump(),), "report_facts": (shares.model_dump(),)}
    )


def _save_verified_fy2025_parent(run_root: Path, identity: Identity) -> ModelRunV2:
    """Evaluate and save a verified FY2025 `issuer_annual_fcf@1` parent under `identity`."""
    registry, bindings = installed_issuer_methods()
    model, binding = registry.resolve(*ANNUAL_FCF), bindings[ANNUAL_FCF]
    report = Report(kind="annual", period_end=EXAMPLE_Y3.period_end, title=data.report_title(EXAMPLE_Y3),
                    published=EXAMPLE_PUBLISHED)
    snapshot = chain.with_tables(
        tables.actual_year_snapshot(identity, EXAMPLE_Y3, anchored=False, report=report),
        anchors=chain.parsed_anchors(identity, EXAMPLE_Y3, published=EXAMPLE_PUBLISHED),
    )
    run = evaluate_run(
        model.describe(), snapshot, tables.actual_year_assumptions(EXAMPLE_Y3), run_id="0" * 32,
        owner_id=OWNER.subject, created_at=EXAMPLE_CREATED_AT, rules=binding.rules,
        calculate=lambda inputs, assumption_set, eligible: model.calculate(inputs, assumption_set),
        reference=binding.reference, **V2_CLASSES,
    )
    store = FileRunStore(run_root / "v2", ModelRunV2)
    run_id = store.save(run, OWNER)
    return store.get(run_id, OWNER)


def _evaluate_v2_yield(run_root: Path, identity: Identity, evidence: EvidenceBundle, fy2025: ModelRunV2) -> ModelRunV2:
    """Run `issuer_equity_fcf_yield@1` through `open_resolved_orchestrator` citing the saved FY2025 parent."""
    refs = tuple(
        tables.predecessor_reference(
            identity, EXAMPLE_Y3, table_id="annual_fcf", output_id=name, run_id=fy2025.run_id,
            fingerprint=chain.fingerprint_of(fy2025, name),
        )
        for name in tables.YIELD_OUTPUTS
    )
    request = EvaluationRequestV2(
        model_id=EQUITY_YIELD[0],
        method_version=EQUITY_YIELD[1],
        assumptions=tables.yield_assumptions(),
        resolved=ResolvedSource(
            bundle_id=evidence.bundle_id, slice=tables.yield_slice(identity), predecessors=refs,
        ),
    )
    return open_resolved_orchestrator(run_root, CapacityGate()).evaluate(request, OWNER)


def _claimed_v1_yield_snapshot(evidence: EvidenceBundle, part) -> InputSnapshot:
    """A v1 snapshot for legacy `issuer_fcf_yield@1` attempting to claim `evidence.acquisition_id`."""
    report_id = tables.annual_report(EXAMPLE_Y3).report_id
    flow_base = {
        "unit": "currency", "currency": data.CURRENCY, "scale": data.SCALE, "quantity": "flow",
        "period_start": EXAMPLE_Y3.period_start, "period_end": EXAMPLE_Y3.period_end,
        "fiscal_period": EXAMPLE_Y3.label, "accounting_standard": "ifrs",
        "consolidation_scope": "issuer_consolidated", "frequency": "annual",
    }
    cash_flows = (
        Observation(
            record_id="claimed-cfo", entity_id=part.entity_id, metric_id="operating_cash_flow",
            observation_date=EXAMPLE_Y3.period_end, context=FinancialContext(**flow_base), value=Decimal(97),
            category="provider", published_at=EXAMPLE_PUBLISHED_AT, source_record_id=report_id,
        ),
        Observation(
            record_id="claimed-capex", entity_id=part.entity_id, metric_id=CAPEX_METRIC,
            observation_date=EXAMPLE_Y3.period_end,
            context=FinancialContext(**(flow_base | {"basis": "cash_outflow_negative"})),
            value=Decimal(-40), category="provider", published_at=EXAMPLE_PUBLISHED_AT, source_record_id=report_id,
        ),
    )
    market = (
        Observation(
            record_id="claimed-mv", entity_id=part.entity_id, metric_id="equity_market_value",
            observation_date=part.cutoff.observation_date,
            context=FinancialContext(
                unit="currency", currency=data.CURRENCY, scale=data.SCALE, quantity="stock",
                period_end=part.cutoff.observation_date, consolidation_scope="issuer_consolidated",
            ),
            value=Decimal(760), category="provider",
            published_at=part.cutoff.decision_at, source_record_id="quote.syna-2026-03-31",
        ),
    )
    provenance = SourceProvenance(
        origin="service_acquired", source="evidence_bundle", query=slice_restriction(part),
        retrieved_at=evidence.frozen_at, acquisition_id=evidence.acquisition_id,
    )
    return InputSnapshot(
        schema_id="issuer_fcf_yield.inputs",
        provenance=provenance,
        cutoff=part.cutoff,
        tables=(
            ObservationTable(table_id="cash_flows", grain="Annual cash flows", nullable=False,
                             keys=("entity_id", "metric_id", "observation_date"), rows=cash_flows),
            ObservationTable(table_id="market_value", grain="Observation-date market value", nullable=False,
                             keys=("entity_id", "metric_id", "observation_date"), rows=market),
        ),
    )


def chain_service(run_root):
    """The resolved orchestrator with a test-only child that reads one predecessor yield."""
    # The registry holds the legacy v1 yield alongside the v2 yield and fixture so
    # `PredecessorResolver` checks `parent_source` on caller-supplied v1 runs too.
    installed_v1 = installed_methods()[0]
    installed_v2 = installed_issuer_methods()[0]
    limits = ExecutionLimits(4, 1, 1, measure_dimensions=_single_period)
    return ResolvedOrchestrator(
        ModelRegistry((
            installed_v1.resolve(*YIELD),
            installed_v2.resolve(*EQUITY_YIELD),
            installed_v2.resolve(*FIXTURE),
            YieldLevel(),
        )),
        {CHAIN: MethodBinding(limits, reference=Reference("1", {"level": _parent_values}, {}))},
        {CHAIN: (SliceTable(table_id="parents", predecessors=True),)},
        FileEvidenceStore(run_root / EVIDENCE_DIRECTORY), run_root, gate=CapacityGate(),
    )


def _yield_predecessor(parent: ModelRun | ModelRunV2, part, output_id: str) -> PredecessorReference:
    output = next(item for item in parent.outputs if item.output_id == output_id)
    return PredecessorReference(
        input_id="parents",
        model_id=parent.descriptor.model_id,
        method_version=parent.descriptor.method_version,
        output_id=output_id,
        parent_slice=part,
        run_id=parent.run_id,
        output_fingerprint=VerificationEvidence.fingerprint_output(output, parent.trace, parent.checks),
    )


def child_request(evidence: EvidenceBundle, parent: ModelRun | ModelRunV2, part, output_id: str) -> EvaluationRequestV2:
    reference = _yield_predecessor(parent, part, output_id)
    resolved = ResolvedSource(bundle_id=evidence.bundle_id, slice=part, predecessors=(reference,))
    return EvaluationRequestV2(
        model_id=CHAIN[0], method_version=CHAIN[1], assumptions=tables.yield_assumptions(), resolved=resolved,
    )


def refused_without_a_child(monkeypatch, run_root, request):
    """Evaluate a child that must be refused while its snapshot resolves; return the refusal."""
    saved = run_files(run_root)

    def no_child(*args, **kwargs):
        raise AssertionError("a refused parent must not start a child")

    with monkeypatch.context() as patch:
        patch.setattr(execution.ModelExecutor, "_execute", no_child)
        with pytest.raises((PredecessorRefused, RunStoreError)) as refused:
            chain_service(run_root).evaluate(request, OWNER)
    assert run_files(run_root) == saved
    return refused.value


def test_only_a_service_resolved_yield_enters_a_chain_and_no_public_path_forges_one(monkeypatch, app, run_root):
    evidence = save_bundle(run_root, _v2_yield_bundle(EXAMPLE_IDENTITY))
    part = tables.yield_slice(EXAMPLE_IDENTITY)
    fy2025 = _save_verified_fy2025_parent(run_root, EXAMPLE_IDENTITY)

    # Positive control setup: v2 `issuer_equity_fcf_yield@1` resolved from the bundle (decisions 114 and 115).
    service_run = _evaluate_v2_yield(run_root, EXAMPLE_IDENTITY, evidence, fy2025)
    assert type(service_run) is ModelRunV2
    assert (service_run.inputs.provenance.origin, service_run.inputs.provenance.bundle_id) == (
        "service_resolved", evidence.bundle_id,
    )
    yield_out = next(item for item in service_run.outputs if item.output_id == "equity_fcf_yield")
    assert (yield_out.status, yield_out.value) == ("verified", Decimal("6.75"))

    # (a) The same owner submits caller-supplied inputs to the public v1 route for legacy
    # `issuer_fcf_yield@1`, even claiming `service_acquired` and the bundle's acquisition ID.
    # The route verifies the arithmetic and rewrites provenance to `("user_supplied", None)`.
    listener = app()
    v1_snapshot = _claimed_v1_yield_snapshot(evidence, part)
    v1_assumptions = probe_assumptions(part.cutoff.observation_date)
    claimed = json.loads(EvaluationRequest(
        model_id=YIELD[0], method_version=YIELD[1], inputs=v1_snapshot, assumptions=v1_assumptions,
    ).model_dump_json())
    status, public = post_evaluation(listener, claimed)
    assert status == 200 and public["outputs"][0]["status"] == "verified"
    public_run = ModelRun.model_validate(public)
    assert (public_run.inputs.provenance.origin, public_run.inputs.provenance.acquisition_id) == ("user_supplied", None)
    # As a parent it is refused before any child starts, and nothing is saved.
    refusal = refused_without_a_child(monkeypatch, run_root, child_request(evidence, public_run, part, "fcf_yield"))
    assert isinstance(refusal, PredecessorRefused) and refusal.code == "parent_source"

    # (b) A verified v2 parent the service resolved from another bundle of the same owner
    # is refused too: a parent must come from the child's own frozen evidence.
    assert_a_parent_from_another_bundle_is_refused(monkeypatch, run_root, evidence, part)

    # (c) The public route refuses every resolved carrier, including a resolved v2 snapshot.
    assert type(service_run.inputs) is InputSnapshotV2 and service_run.inputs.provenance.origin == "service_resolved"
    saved = run_files(run_root)
    carriers = [carrier for group in CARRIERS.values() for carrier in group]
    v2_snapshot = lambda body: body.update(inputs=json.loads(service_run.inputs.model_dump_json()))  # noqa: E731
    for carrier in (*carriers, v2_snapshot):
        body = accepted_body(v1_snapshot)
        carrier(body)
        status, refusal = post_evaluation(listener, body)
        assert (status, refusal["code"]) == (422, "invalid_request"), carrier
    assert run_files(run_root) == saved

    # (d) The public acquisition path cannot name the bundle's acquisition identity: the
    # request contract has no field for it, and the service mints a fresh one per retrieval.
    assert_acquisition_cannot_claim_the_bundle(app, run_root, evidence)

    # (e) Positive control: the service-resolved v2 yield enters `YieldLevel` and verifies at 6.75%.
    child = chain_service(run_root).evaluate(child_request(evidence, service_run, part, "equity_fcf_yield"), OWNER)
    assert type(child) is ModelRunV2
    (output,) = child.outputs
    assert (output.status, output.value) == ("verified", Decimal("6.75"))
    (row,) = (row for table in child.inputs.tables for row in table.rows)
    assert row.category == "house_verified"
    assert row.source_record_id == VerificationEvidence.fingerprint_output(
        yield_out, service_run.trace, service_run.checks,
    )
    assert child.trace[0].source_record_ids == (row.record_id,)

    # (e') A saved v2 parent edited on disk, its fingerprints now stale, is refused before any child starts.
    stored = run_root / "v2" / f"{service_run.run_id}.v2.json"
    record = json.loads(stored.read_bytes())
    for item in record["run"]["outputs"]:
        if item["output_id"] == "equity_fcf_yield":
            item["value"] = "9.99"
    stored.write_text(json.dumps(record))
    tampered = refused_without_a_child(monkeypatch, run_root, child_request(evidence, service_run, part, "equity_fcf_yield"))
    assert isinstance(tampered, RunStoreError)


def assert_a_parent_from_another_bundle_is_refused(monkeypatch, run_root, evidence, part):
    """A verified v2 yield of the same owner, identical slice and cutoff, but another bundle ID."""
    other_identity = replace(EXAMPLE_IDENTITY, bundle_id="bundle-other-synthetic-issuer-a")
    other_evidence = save_bundle(run_root, _v2_yield_bundle(other_identity))
    assert tables.yield_slice(other_identity) == part
    other_fy2025 = _save_verified_fy2025_parent(run_root, other_identity)
    other_yield = _evaluate_v2_yield(run_root, other_identity, other_evidence, other_fy2025)
    assert other_yield.inputs.provenance.bundle_id == other_evidence.bundle_id
    refusal = refused_without_a_child(
        monkeypatch, run_root, child_request(evidence, other_yield, part, "equity_fcf_yield"),
    )
    assert isinstance(refusal, PredecessorRefused) and refusal.code == "parent_source"


def assert_acquisition_cannot_claim_the_bundle(app, run_root, evidence):
    """The public acquisition path never yields a run carrying the bundle's acquisition identity.

    `AcquisitionRequest` has no field for an identity, a dataset parameter cannot
    carry one, and the service mints a fresh identity for each retrieval it performs
    (`acquisition.py`). No public dataset supplies issuer cash flows, so a
    well-formed retrieval for the yield ends in the installed schema refusal.
    """
    saved = run_files(run_root)
    cutoff = json.loads(evidence.cutoff_for(EXAMPLE_IDENTITY.listing_id).model_dump_json())
    acquisition = {"dataset_id": "economy.fred_series", "parameters": [["symbol", "GDP"]], "cutoff": cutoff}
    base = {
        "model_id": YIELD[0],
        "method_version": YIELD[1],
        "assumptions": json.loads(probe_assumptions(EXAMPLE_IDENTITY.cutoff.observation_date).model_dump_json()),
    }
    named = {"acquisition_id": evidence.acquisition_id}
    as_parameter = {"parameters": [["symbol", "GDP"], ["acquisition_id", evidence.acquisition_id]]}
    with data_api() as (url, calls, _):
        listener = app(url)
        status, refusal = post_evaluation(listener, base | {"acquisition": acquisition | named})
        assert (status, refusal["code"], refusal["fields"]) == (
            422, "invalid_request", [{"path": ["acquisition"], "code": "extra_forbidden"}],
        )
        status, refusal = post_evaluation(listener, base | {"acquisition": acquisition | as_parameter})
        assert (status, refusal["code"]) == (422, "unsupported_acquisition")
        assert calls == []
        status, refusal = post_evaluation(listener, base | {"acquisition": acquisition})
        assert (status, refusal["code"], len(calls)) == (422, "input_schema_mismatch", 1)
    assert run_files(run_root) == saved


# --- Condition 3: the installed helpers process a v2 snapshot without edited v1 types --------


class CapexBasisStated(ResolvedOrchestrator):
    """The resolved orchestrator, with the capex row stating the sign basis its capture implies.

    The installed yield accepts a capex row only when `context.basis` names the sign
    convention of the printed figure. `resolve_slice` leaves the basis unset on
    `ProviderFact` rows; this probe derives `context.basis` from the captured layout
    (`CAPEX_SIGN_BASIS`) and keeps every other byte and every v2 type of the resolved
    snapshot.
    """

    def _resolve(self, source, principal, schema_id, tables, deadline, **options):
        snapshot = super()._resolve(source, principal, schema_id, tables, deadline, **options)
        bundle = self._evidence.load(source.bundle_id, principal)
        signs = {
            fact.fact_id: fact.sign
            for fact in bundle.provider_facts
            if fact.statement == "cash_flow" and fact.metric_id == CAPEX_METRIC
        }
        document = json.loads(snapshot.model_dump_json())
        for row in (row for table in document["tables"] for row in table["rows"]):
            if row["record_id"] in signs:
                row["context"]["basis"] = CAPEX_SIGN_BASIS[signs[row["record_id"]]]
        return InputSnapshotV2.model_validate(document)


def independent_fcf_yield(inputs, assumptions):
    """100 × (CFO − capex spending) / equity market value, read straight from the rows.

    Written apart from the installed method and its reference: the latest fiscal year
    end that has both lines, the capex sign taken from the row's stated basis, and
    the market value dated on the cutoff date.
    """
    rows = {table.table_id: table.rows for table in inputs.tables}
    flows = rows["cash_flows"]
    end = max(row.observation_date for row in flows)
    lines = {row.metric_id: row for row in flows if row.observation_date == end}
    capex = lines["capital_expenditures"]
    spending = -capex.value if capex.context.basis == "cash_outflow_negative" else capex.value
    (market,) = (row for row in rows["market_value"] if row.observation_date == inputs.cutoff.observation_date)
    with localcontext(Context(prec=60)):
        return round(100 * (lines["operating_cash_flow"].value - spending) / market.value, 30)


def yield_on_v2_service(run_root):
    """The installed yield's rules on three v2 probes.

    The installed `issuer_reference` returns no value for a snapshot whose version is
    not "1": a method-specific reference refuses data it was not written for, so it
    can leave a v2 run unverified but never verify it. Two probes therefore bind a v2
    reference built on the generic `Reference`, with the installed percent tolerance;
    the third keeps the installed reference to show it fails closed.
    """
    _, bindings = installed_methods()
    installed = bindings[YIELD]
    tolerance = {"fcf_yield": issuer_reference().tolerances["fcf_yield"]}
    v2_reference = replace(installed, reference=Reference("1", {"fcf_yield": independent_fcf_yield}, tolerance))
    probes = {
        ON_V2: (InstalledYieldOnV2(ON_V2), v2_reference),
        PERTURBED: (InstalledYieldOnV2(PERTURBED, shift=Decimal("0.0001")), v2_reference),
        INSTALLED_REFERENCE: (InstalledYieldOnV2(INSTALLED_REFERENCE), installed),
    }
    return CapexBasisStated(
        ModelRegistry(probe for probe, _ in probes.values()),
        {(name, "1"): binding for name, (_, binding) in probes.items()},
        {(name, "1"): YIELD_PLAN for name in probes},
        FileEvidenceStore(run_root / EVIDENCE_DIRECTORY), run_root, gate=CapacityGate(),
    )


def probe_request(evidence, model_id):
    return EvaluationRequestV2(
        model_id=model_id,
        method_version="1",
        assumptions=probe_assumptions(),
        resolved=source(evidence, **FY2025),
    )


def test_the_installed_rules_and_reference_helpers_judge_a_resolved_v2_snapshot_in_a_child(run_root):
    evidence = save_bundle(run_root, synthetic_bundle())
    run = yield_on_v2_service(run_root).evaluate(probe_request(evidence, ON_V2), OWNER)
    assert type(run) is ModelRunV2 and type(run.inputs) is InputSnapshotV2
    assert run.inputs.provenance.origin == "service_resolved"
    (output,) = run.outputs
    # Output resolution wrote the stated context into a v2 output before verification.
    assert type(output) is OutputResultV2
    assert output.context == _rate_context(run.inputs.cutoff.observation_date)
    assert output.status == "verified" and close_to(output.value, SAP_FY2025_YIELD)
    assert round(output.value, 7) == Decimal("3.7855431")
    # The installed eligibility rule selected the FY2025 filing on the v2 rows by its cutoff test.
    (check,) = run.checks
    assert (check.rule_id, check.status) == ("eligible_inputs.fcf_yield", "pass")
    # The reference comparison ran within the installed percent tolerance.
    (verification,) = run.verification
    assert verification.status == "match"
    assert FileRunStore(run_root / "v2", ModelRunV2).get(run.run_id, OWNER) == run


@pytest.mark.parametrize(("bundle", "model_id", "status", "reason"), [
    (undated_filing, ON_V2, "withheld", "unknown historical availability for cash-flow filing"),
    (synthetic_bundle, PERTURBED, "withheld", "Independent comparison mismatched"),
    (synthetic_bundle, INSTALLED_REFERENCE, "unverified", "Independent comparison is unavailable"),
], ids=["installed-cutoff-rule-withholds-an-undated-filing", "tolerance-comparison-withholds-a-shifted-value",
        "installed-v1-reference-fails-closed-on-v2"])
def test_the_installed_helpers_refuse_a_v2_result_they_cannot_accept(run_root, bundle, model_id, status, reason):
    evidence = save_bundle(run_root, bundle())
    run = yield_on_v2_service(run_root).evaluate(probe_request(evidence, model_id), OWNER)
    (output,) = run.outputs
    assert type(run) is ModelRunV2 and output.status == status
    assert status == "unverified" or output.value is None
    assert reason in " ".join(filter(None, (output.reason, *(check.explanation for check in run.checks))))


def v1_bytes(path):
    data = (MODELING / path).read_bytes()
    # Monitor reuse added a transient scope after v2. Pin the complete approved
    # files before reconstructing their pre-monitor form for the original digest.
    if path == "service/identity.py":
        assert sha256(data) == "160c6a4b7864bcf4470aeadaea09a523fba5ed76639613eb5898e94ebe1e2849"
        data = data.replace(b"the authenticated principal", b"the exact authenticated subject", 1)
        start = data.index(b'        if "monitor_scope" not in claims:')
        end = data.index(b"\n\n", start)
        return data[:start] + b'        return Principal(subject=claims["sub"])' + data[end:]
    if path == "service/ports.py":
        assert sha256(data) == "66525dd8e9dac126b56a3298294848ebc0f05b1f08af64c406121c28989e5280"
        start = data.index(b"from typing import")
        end = data.index(b"from ..contracts", start)
        data = data[:start] + b"from typing import Protocol\n\n" + data[end:]
        data = data.replace(b"Authenticated subject and optional transient scope for monitor reuse.",
                            b"Exact authenticated subject supplied by the service identity boundary.", 1)
        start = data.index(b"    monitor_scope:")
        end = data.index(b"\n\n", start)
        return data[:start] + data[end + 1:]
    if path != "service/http.py":
        return data
    # The monitor was mounted after v2. Pin its complete listener and reconstruct
    # the original bytes so every pre-existing line still has to match 50020c7.
    assert sha256(data) == "3a229e71628805ec18aab3d4a4a637ce5881934bc74dc068bdb27101dadb9cc5"
    data = data.replace(b"from .monitor_http import MonitorHandlers, install_monitor\n", b"", 1)
    data = data.replace(b"    monitor: MonitorHandlers | None = None,\n", b"", 1)
    start = data.index(b"    install_monitor(\n")
    end = data.index(b"    @app.get(", start)
    return data[:start] + data[end:]


def test_no_v1_type_or_installed_helper_was_edited_for_v2():
    present = {str(path.relative_to(MODELING)) for path in MODELING.rglob("*")
               if path.is_file() and "__pycache__" not in path.parts}
    # Every file the package had before the feature is still here: either unchanged or
    # one the design allows v2 to change.
    assert (set(V1_MODULES) | DESIGN_CHANGED_FOR_V2) <= present
    assert not set(V1_MODULES) & DESIGN_CHANGED_FOR_V2
    edited = sorted(path for path, digest in V1_MODULES.items() if sha256(v1_bytes(path)) != digest)
    assert edited == [], f"v1 modules edited after 50020c7: {edited}"
