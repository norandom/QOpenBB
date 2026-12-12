"""The three issuer calculation-core methods are registered on the v2 path with truthful slice plans.

`installed_issuer_methods()` binds `issuer_annual_fcf@1`, `issuer_fcf_valuation@1` and
`issuer_equity_fcf_yield@1` with their execution limits, declared rules and independent
references beside the labelled test-only fixture. Under owner decision 115, the legacy
v1 `issuer_fcf_yield@1` bundle-slice binding is retired from the analysis path while
public `/modeling/v1` keeps all eight v1 methods untouched. Each reference factory is
wrapped for worker pickling so `_bind_resolved` and `open_resolved_orchestrator` pickle
and restore each exact `Reference` cleanly.

`installed_slice_tables()` declares every input table of all four installed v2 methods
under `equity_evidence@2` (decisions 111, 113, 114 and 115): `house_lines` (`provider_api`,
`include_interim=True`) and `anchors` (`issuer_report`, `include_interim=True`) for
`issuer_annual_fcf@1`, `share_counts` (`issuer_report`, `metric_prefixes=("shares_outstanding.",)`,
`include_interim=True`) and `market` (`provider_api`) for `issuer_equity_fcf_yield@1`, and
nullable predecessor tables `last_actual_year`, `annual_fcf_year_1` to `annual_fcf_year_5`,
and `annual_fcf`.

Signed v2 discovery lists the three issuer identities beside the labelled fixture and omits
the legacy `issuer_fcf_yield@1`.
"""

import json
import pickle
from datetime import UTC, datetime
from decimal import Decimal as D

import pytest
from fixtures import issuer_example_data as data
from fixtures import issuer_example_tables as tables
from fixtures.issuer_example_chain import OWNER, bundle_of
from qopenbb_data.modeling.contracts.equity_capture import ProviderFact
from qopenbb_data.modeling.contracts.equity_evidence import EvidenceBundle
from qopenbb_data.modeling.contracts.v2 import EvaluationRequestV2, ModelRunV2, OutputResultV2, ResolvedSource
from qopenbb_data.modeling.models.protocol_v2 import CandidateResultV2
from qopenbb_data.modeling.service import bootstrap
from qopenbb_data.modeling.service.evaluation import _RunContext
from qopenbb_data.modeling.service.evidence_resolver import check_plan
from qopenbb_data.modeling.service.evidence_slice_tables import SliceTable
from qopenbb_data.modeling.service.evidence_store import FileEvidenceStore
from qopenbb_data.modeling.service.execution import CapacityGate
from qopenbb_data.modeling.service.issuer_bootstrap import _issuer_methods, installed_issuer_methods
from qopenbb_data.modeling.service.issuer_evaluation import evaluate_v2_in_child
from qopenbb_data.modeling.service.resolved_orchestrator import (
    EVIDENCE_DIRECTORY,
    ResolvedOrchestrator,
    _bind_resolved,
    installed_slice_tables,
    open_resolved_orchestrator,
)
from qopenbb_data.modeling.service.v2_discovery import v2_method_listing
from qopenbb_data.modeling.models.issuer.annual_fcf_status import RULE_INPUTS, RULE_OUTPUTS, STATUS_RULE, status_outcome
from qopenbb_data.modeling.validation.lifecycle import evaluate_run
from qopenbb_data.modeling.verification.issuer.annual_fcf_reference import annual_fcf_reference
from qopenbb_data.modeling.verification.issuer.equity_fcf_yield_reference import equity_fcf_yield_reference
from qopenbb_data.modeling.verification.issuer.fcf_valuation_reference import fcf_valuation_reference
from qopenbb_data.modeling.verification.reference import Reference
from test_model_identity import ENV
from test_v2_discovery_and_run_reader import exchange, signed

FIXTURE = ("test-only-context-sum", "1")
ANNUAL_FCF = ("issuer_annual_fcf", "1")
VALUATION = ("issuer_fcf_valuation", "1")
EQUITY_YIELD = ("issuer_equity_fcf_yield", "1")
LEGACY_YIELD = ("issuer_fcf_yield", "1")
ISSUER_METHODS = (ANNUAL_FCF, VALUATION, EQUITY_YIELD)
ORDERED_REGISTRY_KEYS = (FIXTURE, *ISSUER_METHODS)
V2_KEYS = (FIXTURE, *ISSUER_METHODS)
LABEL = "TEST-ONLY FIXTURE"
IDENTITY = tables.EXAMPLE_IDENTITY
Y1 = data.ACTUAL_YEARS[0]
CREATED_AT = datetime(2026, 4, 1, 9, 0, tzinfo=UTC)
V2_CLASSES = {"candidate_class": CandidateResultV2, "output_class": OutputResultV2, "run_class": ModelRunV2}
ALL_STATEMENTS = (
    "balance_sheet",
    "income_statement",
    "cash_flow",
    "comprehensive_income",
    "equity_changes",
    "note",
    "supplementary",
)
EXPECTED_NULLABLE = {
    "last_actual_year",
    "annual_fcf_year_1",
    "annual_fcf_year_2",
    "annual_fcf_year_3",
    "annual_fcf_year_4",
    "annual_fcf_year_5",
    "annual_fcf",
}
REFERENCE_FACTORIES = {
    ANNUAL_FCF: annual_fcf_reference,
    VALUATION: fcf_valuation_reference,
    EQUITY_YIELD: equity_fcf_yield_reference,
}


@pytest.fixture
def run_root(tmp_path):
    root = tmp_path / "runs"
    root.mkdir(mode=0o700)
    return root


@pytest.fixture
def app(monkeypatch, run_root):
    for name, value in ENV.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("QOPENBB_MODEL_RUN_DIR", str(run_root))
    return bootstrap.create_app()


def _output(run: ModelRunV2, output_id: str) -> OutputResultV2:
    return next(item for item in run.outputs if item.output_id == output_id)


def _child_context() -> dict[str, object]:
    return _RunContext(owner_id="owner-1", created_at=CREATED_AT, exceptions=()).model_dump(mode="json")


def test_the_three_issuer_methods_are_bound_with_limits_rules_and_references_in_order():
    raw_order = tuple((model.describe().model_id, model.describe().method_version) for model, _ in _issuer_methods())
    assert raw_order == ORDERED_REGISTRY_KEYS
    registry, bindings = installed_issuer_methods()
    assert tuple(bindings) == ORDERED_REGISTRY_KEYS
    # `ModelRegistry.descriptors()` returns stable sorted discovery order.
    discovered = tuple((item.model_id, item.method_version) for item in registry.descriptors())
    assert discovered == tuple(sorted(ORDERED_REGISTRY_KEYS))

    annual_snapshot = tables.actual_year_snapshot(IDENTITY, Y1, anchored=True)
    annual_assumptions = tables.actual_year_assumptions(Y1)
    val_snapshot = tables.valuation_snapshot(IDENTITY)
    val_assumptions = tables.valuation_assumptions()
    yield_snapshot = tables.yield_snapshot(IDENTITY)
    yield_assumptions = tables.yield_assumptions()

    limits_expected = {
        ANNUAL_FCF: (10_000, 1, 1, (annual_snapshot, annual_assumptions), (1, 1)),
        VALUATION: (10_000, 5, 1, (val_snapshot, val_assumptions), (5, 1)),
        EQUITY_YIELD: (10_000, 1, 1, (yield_snapshot, yield_assumptions), (1, 1)),
    }
    for key, (max_rows, max_horizon, max_scenarios, sample, measured) in limits_expected.items():
        descriptor = registry.resolve(*key).describe()
        binding = bindings[key]
        assert descriptor.input_schema_version == "2"
        assert binding.limits.max_rows == max_rows
        assert binding.limits.max_horizon == max_horizon
        assert binding.limits.max_scenarios == max_scenarios
        assert binding.limits.measure_dimensions(*sample) == measured

        expected_reference = REFERENCE_FACTORIES[key]()
        assert isinstance(binding.reference, Reference)
        assert binding.reference.version == descriptor.reference_version == expected_reference.version
        assert set(binding.reference.calculations) == set(expected_reference.calculations)
        assert binding.reference.tolerances == expected_reference.tolerances
        assert binding.reference.availability_check_ids == expected_reference.availability_check_ids

    # Every declared rule of every registered v2 method is bound in its binding.
    for key in V2_KEYS:
        descriptor = registry.resolve(*key).describe()
        declared_ids = tuple(rule.rule_id for rule in descriptor.rules)
        bound_ids = tuple(rule.rule_id for rule in bindings[key].rules)
        assert bound_ids == declared_ids

    (status_rule,) = bindings[ANNUAL_FCF].rules
    assert (status_rule.rule_id, status_rule.input_ids, status_rule.output_ids) == (
        STATUS_RULE.rule_id, RULE_INPUTS, RULE_OUTPUTS,
    )
    assert status_rule.evaluate is status_outcome
    assert bindings[VALUATION].rules == ()
    assert bindings[EQUITY_YIELD].rules == ()


def test_open_resolved_orchestrator_binds_and_pickles_all_three_issuer_methods(run_root):
    orchestrator = open_resolved_orchestrator(run_root, CapacityGate())
    registry, bindings = installed_issuer_methods()
    plans = installed_slice_tables()
    assert set(orchestrator._methods) == set(ORDERED_REGISTRY_KEYS)

    cases = (
        (ANNUAL_FCF, tables.actual_year_snapshot(IDENTITY, Y1, anchored=True), tables.actual_year_assumptions(Y1),
         "fcf", D(40), False),
        (VALUATION, tables.valuation_snapshot(IDENTITY), tables.valuation_assumptions(),
         "equity_value", D("939.92"), True),
        (EQUITY_YIELD, tables.yield_snapshot(IDENTITY), tables.yield_assumptions(),
         "equity_fcf_yield", D("6.75"), False),
    )
    for key, snapshot, assumptions, output_id, expected_value, round_cents in cases:
        model = registry.resolve(*key)
        descriptor, bound_tables, job_bytes = _bind_resolved(model, key, bindings[key], plans[key])
        assert descriptor == model.describe()
        assert bound_tables == plans[key]

        job = pickle.loads(job_bytes)
        assert job.func is evaluate_v2_in_child
        assert job.keywords["rules"] == bindings[key].rules
        restored = job.keywords["reference"]
        expected_reference = REFERENCE_FACTORIES[key]()
        assert type(restored) is Reference
        assert restored.version == expected_reference.version
        assert set(restored.calculations) == set(expected_reference.calculations)
        assert restored.tolerances == expected_reference.tolerances
        assert restored.availability_check_ids == expected_reference.availability_check_ids

        # Executing the unpickled child job verifies the reconstructed reference end to end.
        run = job(model, snapshot, assumptions, _child_context())
        assert type(run) is ModelRunV2
        result = _output(run, output_id)
        assert result.status == "verified"
        actual = result.value.quantize(D("0.01")) if round_cents else result.value
        assert actual == expected_value
        evidence = next(item for item in run.verification if item.output_id == output_id)
        assert evidence.status == "match"


def test_slice_table_plans_match_descriptors_decision_111_and_pass_check_plan():
    registry, _ = installed_issuer_methods()
    plans = installed_slice_tables()
    assert set(plans) == set(ORDERED_REGISTRY_KEYS)

    assert plans[ANNUAL_FCF] == (
        SliceTable(
            table_id="house_lines",
            statements=("balance_sheet", "income_statement", "cash_flow", "note"),
            captures=("provider_api", "issuer_report"),
            include_interim=True,
            predecessors=False,
            nullable=False,
        ),
        SliceTable(
            table_id="anchors",
            statements=("supplementary",),
            captures=("issuer_report",),
            include_interim=True,
            predecessors=False,
            nullable=False,
        ),
        SliceTable(table_id="last_actual_year", statements=(), predecessors=True, nullable=True),
    )
    assert plans[VALUATION] == tuple(
        SliceTable(table_id=f"annual_fcf_year_{number}", statements=(), predecessors=True, nullable=True)
        for number in range(1, 6)
    )
    assert plans[EQUITY_YIELD] == (
        SliceTable(table_id="annual_fcf", statements=(), predecessors=True, nullable=True),
        SliceTable(
            table_id="market",
            statements=("market",),
            captures=("provider_api",),
            perimeters=("issuer_consolidated",),
            predecessors=False,
            nullable=False,
        ),
        SliceTable(
            table_id="share_counts",
            statements=ALL_STATEMENTS,
            captures=("issuer_report",),
            metric_prefixes=("shares_outstanding.",),
            include_interim=True,
            predecessors=False,
            nullable=False,
        ),
    )

    # Every declared input table of every installed v2 method is declared in `installed_slice_tables()`.
    for key in ORDERED_REGISTRY_KEYS:
        descriptor = registry.resolve(*key).describe()
        plan = plans[key]
        check_plan(plan)
        assert {table.table_id for table in plan} == set(descriptor.input_ids)

    # Decision 111: the nullable tables across the installed plans are exact.
    nullable_ids = {
        table.table_id
        for plan in plans.values()
        for table in plan
        if table.nullable
    }
    assert nullable_ids == EXPECTED_NULLABLE


def test_v2_discovery_lists_the_three_issuer_methods_beside_the_fixture_and_omits_v1_yield(app):
    registry, _ = installed_issuer_methods()
    listed_models = v2_method_listing(registry)["models"]
    listed_keys = tuple((item["model_id"], item["method_version"]) for item in listed_models)
    assert listed_keys == tuple(sorted(V2_KEYS))
    assert LEGACY_YIELD not in listed_keys

    status, body = exchange(app, "GET", "/modeling/v2/models", signed())
    assert status == 200
    http_models = json.loads(body)["models"]
    assert http_models == listed_models
    fixture = next(item for item in http_models if item["model_id"] == FIXTURE[0])
    assert all(output["semantic_definition"].startswith(LABEL) for output in fixture["outputs"])

    v1_status, v1_body = exchange(app, "GET", "/modeling/v1/models", signed())
    assert v1_status == 200
    v1_keys = {(item["model_id"], item["method_version"]) for item in json.loads(v1_body)["models"]}
    assert not (v1_keys & set(V2_KEYS))
    assert LEGACY_YIELD in v1_keys


def test_registered_status_rule_passes_for_anchored_year_and_fails_for_unanchored_year():
    registry, bindings = installed_issuer_methods()
    model = registry.resolve(*ANNUAL_FCF)
    binding = bindings[ANNUAL_FCF]
    assumptions = tables.actual_year_assumptions(Y1)

    anchored_run = evaluate_run(
        model.describe(),
        tables.actual_year_snapshot(IDENTITY, Y1, anchored=True),
        assumptions,
        run_id="0" * 32,
        owner_id="owner-1",
        created_at=CREATED_AT,
        rules=binding.rules,
        calculate=lambda inputs, assumption_set, eligible: model.calculate(inputs, assumption_set),
        reference=binding.reference,
        **V2_CLASSES,
    )
    unanchored_run = evaluate_run(
        model.describe(),
        tables.actual_year_snapshot(IDENTITY, Y1, anchored=False),
        assumptions,
        run_id="1" * 32,
        owner_id="owner-1",
        created_at=CREATED_AT,
        rules=binding.rules,
        calculate=lambda inputs, assumption_set, eligible: model.calculate(inputs, assumption_set),
        reference=binding.reference,
        **V2_CLASSES,
    )

    (anchored_check,) = anchored_run.checks
    assert (anchored_check.rule_id, anchored_check.severity, anchored_check.status) == (
        STATUS_RULE.rule_id, "warning", "pass",
    )
    assert (_output(anchored_run, "validation_status").value, _output(anchored_run, "validation_status").status) == (
        D(1), "verified",
    )

    (unanchored_check,) = unanchored_run.checks
    assert (unanchored_check.rule_id, unanchored_check.severity, unanchored_check.status) == (
        STATUS_RULE.rule_id, "warning", "fail",
    )
    assert (_output(unanchored_run, "validation_status").value, _output(unanchored_run, "validation_status").status) == (
        D(0), "verified",
    )
    assert (_output(unanchored_run, "fcf").value, _output(unanchored_run, "fcf").status) == (D(40), "verified")


def _synthetic_market_bundle():
    """The example's synthetic `equity_evidence@2` bundle with one cutoff closing price and no report facts."""
    base = bundle_of(IDENTITY)
    quote_id = "quote.synthetic-ordinary-close"
    price = ProviderFact(
        entity_id=IDENTITY.entity_id,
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
        period_end=IDENTITY.cutoff.observation_date,
        perimeter="issuer_consolidated",
        share_class=data.SHARE_CLASS,
        retrieved_at=IDENTITY.cutoff.decision_at,
        provider="synthetic_market",
        endpoint="closing_quote",
        query=(("symbol", "SYNA"),),
        response_digest="1" * 64,
        report_id=quote_id,
        published_at=IDENTITY.cutoff.decision_at,
    )
    document = base.model_dump()
    document["provider_facts"] = (price.model_dump(),)
    return EvidenceBundle.model_validate(document)


def test_resolved_orchestrator_completes_omitted_declared_tables_as_empty_for_yield_and_annual_fcf(run_root):
    bundle = _synthetic_market_bundle()
    FileEvidenceStore(run_root / EVIDENCE_DIRECTORY).save(bundle, OWNER)
    orchestrator = open_resolved_orchestrator(run_root, CapacityGate())
    plans = installed_slice_tables()

    # (a) With the installed plans on a market-only bundle, `share_counts` and `anchors` resolve empty.
    yield_request = EvaluationRequestV2(
        model_id=EQUITY_YIELD[0],
        method_version=EQUITY_YIELD[1],
        assumptions=tables.yield_assumptions(),
        resolved=ResolvedSource(bundle_id=bundle.bundle_id, slice=tables.yield_slice(IDENTITY)),
    )
    yield_run = orchestrator.evaluate(yield_request, OWNER)
    assert type(yield_run) is ModelRunV2
    assert tuple(table.table_id for table in yield_run.inputs.tables) == ("annual_fcf", "market", "share_counts")
    yield_tables = {table.table_id: table for table in yield_run.inputs.tables}
    assert yield_tables["share_counts"].rows == ()
    assert yield_tables["share_counts"].nullable is False
    assert len(yield_tables["market"].rows) == 1
    yield_query = yield_run.inputs.provenance.query
    yield_table_keys = [key for key, _ in yield_query if key.startswith("table.")]
    assert yield_table_keys == ["table.annual_fcf", "table.market", "table.share_counts"]
    assert [key.startswith("table.") for key, _ in yield_query] == sorted(
        key.startswith("table.") for key, _ in yield_query
    )
    assert dict(yield_query)["table.share_counts"] == plans[EQUITY_YIELD][2].describe()
    assert all(
        (output.reason or "") not in ("Method requires a subset-aware calculator", "A required input table is absent")
        for output in yield_run.outputs
    )
    yield_out = _output(yield_run, "equity_fcf_yield")
    assert yield_out.status == "withheld"
    assert "market value missing" in (yield_out.reason or "")
    assert "A required input table is absent" not in (yield_out.reason or "")

    last_actual = data.ACTUAL_YEARS[-1]
    annual_request = EvaluationRequestV2(
        model_id=ANNUAL_FCF[0],
        method_version=ANNUAL_FCF[1],
        assumptions=tables.actual_year_assumptions(last_actual),
        resolved=ResolvedSource(bundle_id=bundle.bundle_id, slice=tables.actual_slice(IDENTITY, last_actual)),
    )
    annual_run = orchestrator.evaluate(annual_request, OWNER)
    assert type(annual_run) is ModelRunV2
    assert tuple(table.table_id for table in annual_run.inputs.tables) == ("anchors", "house_lines", "last_actual_year")
    annual_tables = {table.table_id: table for table in annual_run.inputs.tables}
    assert annual_tables["anchors"].rows == ()
    assert annual_tables["anchors"].nullable is False
    annual_query = annual_run.inputs.provenance.query
    annual_table_keys = [key for key, _ in annual_query if key.startswith("table.")]
    assert annual_table_keys == ["table.anchors", "table.house_lines", "table.last_actual_year"]
    assert [key.startswith("table.") for key, _ in annual_query] == sorted(
        key.startswith("table.") for key, _ in annual_query
    )
    assert dict(annual_query)["table.anchors"] == plans[ANNUAL_FCF][1].describe()
    assert all(
        (output.reason or "") not in ("Method requires a subset-aware calculator", "A required input table is absent")
        for output in annual_run.outputs
    )
    (status_check,) = annual_run.checks
    assert status_check.rule_id == STATUS_RULE.rule_id
    assert status_check.status != "unknown"
    assert (status_check.explanation or "") != "Required input table is absent"

    # (b) When a custom subset plan omits a declared table, `_complete_declared_tables` still supplies it empty.
    registry, bindings = installed_issuer_methods()
    subset_plans = {
        **plans,
        EQUITY_YIELD: tuple(table for table in plans[EQUITY_YIELD] if table.table_id != "share_counts"),
        ANNUAL_FCF: tuple(table for table in plans[ANNUAL_FCF] if table.table_id != "anchors"),
    }
    subset_orchestrator = ResolvedOrchestrator(
        registry, bindings, subset_plans, FileEvidenceStore(run_root / EVIDENCE_DIRECTORY), run_root,
        gate=CapacityGate(),
    )
    subset_yield = subset_orchestrator.evaluate(yield_request, OWNER)
    assert tuple(table.table_id for table in subset_yield.inputs.tables) == ("annual_fcf", "market", "share_counts")
    assert dict(subset_yield.inputs.provenance.query)["table.share_counts"] == (
        "unpopulated: slice table plan omits this table"
    )
    subset_annual = subset_orchestrator.evaluate(annual_request, OWNER)
    assert tuple(table.table_id for table in subset_annual.inputs.tables) == (
        "anchors", "house_lines", "last_actual_year",
    )
    assert dict(subset_annual.inputs.provenance.query)["table.anchors"] == (
        "unpopulated: slice table plan omits this table"
    )
