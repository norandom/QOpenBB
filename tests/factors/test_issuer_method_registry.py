"""The v2 method registry holds the issuer calculation-core methods and the labelled fixture.

The adopted v1 documents and v1 discovery are generated from `installed_methods()`,
so a v2 method in that list would change the v1 bundle that requirement 6.5 keeps
byte-identical. v2 methods therefore register through `installed_issuer_methods()`.

Beside the three issuer methods (`issuer_annual_fcf@1`, `issuer_fcf_valuation@1`,
`issuer_equity_fcf_yield@1`), that registry holds one test-only fixture. It sums
the observation values that share one financial context, so a later chain of v2
runs can feed a parent's verified output to a child and check the value end to end.
Its identity and every description say it is a test fixture, so a saved run of it
can never be read as a financial result, and an independent reference verifies it
like any house method. Under owner decision 115, the legacy v1 `issuer_fcf_yield@1`
bundle-slice binding is retired from `installed_issuer_methods()` while public
`installed_methods()` keeps all eight v1 methods unchanged.
"""

from decimal import Decimal
from pathlib import Path

import pytest
from qopenbb_ci.modeling_bundle import _payloads
from qopenbb_data.modeling.contracts.v2 import InputSnapshotV2, ModelRunV2, OutputContext, OutputResultV2
from qopenbb_data.modeling.models.protocol_v2 import CandidateOutputV2, CandidateResultV2
from qopenbb_data.modeling.service.bootstrap import installed_methods
from qopenbb_data.modeling.service.issuer_bootstrap import installed_issuer_methods
from qopenbb_data.modeling.validation.lifecycle import evaluate_run
from test_execution_v2_snapshots import DECISION_AT, REVENUE_CONTEXT, assumptions, revenue_row, v2_snapshot
BUNDLE = Path(__file__).resolve().parents[2] / "contracts/modeling/v1"
FIXTURE = ("test-only-context-sum", "1")
ISSUER_V2_METHODS = {
    ("issuer_annual_fcf", "1"),
    ("issuer_fcf_valuation", "1"),
    ("issuer_equity_fcf_yield", "1"),
}
LABEL = "TEST-ONLY FIXTURE"
# The installed v1 registration list at commit c9c8e11, before the v2 registry existed.
V1_METHODS = {
    ("etf_momentum", "1"), ("etf_realized_volatility", "1"), ("issuer_earnings_variance", "1"),
    ("issuer_fcf_yield", "1"), ("proxy_comparison", "1"), ("proxy_comparison", "2"),
    ("real_yield_regime", "1"), ("timing_study", "1"),
}
V2_CLASSES = {"candidate_class": CandidateResultV2, "output_class": OutputResultV2, "run_class": ModelRunV2}
AMOUNTS = (Decimal("36800.25"), Decimal("-1200.50"), Decimal("0.25"))


def fixture_snapshot(*, contexts=None, values=AMOUNTS):
    """Rows in EUR millions for FY2025, one row per synthetic line, on the fixture's schema."""
    rows = [
        revenue_row(
            record_id=f"test-line-{index}", metric_id=f"test_line_{index}", value=value,
            source_record_id=f"test-source-{index}",
            context=REVENUE_CONTEXT | ((contexts or {}).get(index) or {}),
        ).model_dump()
        for index, value in enumerate(values)
    ]
    document = v2_snapshot().model_dump()
    document["schema_id"] = "test-only-observations"
    document["tables"][0]["rows"] = rows
    return InputSnapshotV2.model_validate(document)


def fixture_run(snapshot=None, *, owner_id="owner", perturb=Decimal(0)):
    """Evaluate the registered fixture with its registered binding, as the lifecycle does."""
    registry, bindings = installed_issuer_methods()
    model, binding = registry.resolve(*FIXTURE), bindings[FIXTURE]

    def calculate(inputs, assumption_set, eligible):
        candidate = model.calculate(inputs, assumption_set)
        if not perturb:
            return candidate
        (output,) = candidate.outputs
        return candidate.model_copy(update={"outputs": (CandidateOutputV2(
            output_id=output.output_id, value=output.value + perturb, context=output.context,
        ),)})

    return evaluate_run(
        model.describe(), snapshot or fixture_snapshot(), assumptions(),
        run_id="fixture-run", owner_id=owner_id, created_at=DECISION_AT,
        rules=binding.rules, calculate=calculate, reference=binding.reference, **V2_CLASSES,
    )


def test_installed_v1_list_is_unchanged_and_holds_no_v2_method():
    registry, bindings = installed_methods()
    assert set(bindings) == V1_METHODS
    assert {(item.model_id, item.method_version) for item in registry.descriptors()} == V1_METHODS
    assert {item.input_schema_version for item in registry.descriptors()} == {"1"}
    assert FIXTURE not in bindings


def test_issuer_registry_holds_only_v2_methods_and_labels_its_fixture():
    registry, bindings = installed_issuer_methods()
    keys = {(item.model_id, item.method_version) for item in registry.descriptors()}
    assert keys == {FIXTURE, *ISSUER_V2_METHODS}
    assert set(bindings) == keys
    # Decision 115: no v1 method is bound on the analysis path; all four installed methods read v2 snapshots.
    assert keys & V1_METHODS == set()
    assert {item.input_schema_version for item in registry.descriptors()} == {"2"}
    for key in ISSUER_V2_METHODS:
        assert registry.resolve(*key).describe().input_schema_version == "2"
    fixture = registry.resolve(*FIXTURE).describe()
    assert fixture.model_id.startswith("test-only-")
    assert fixture.input_schema_id.startswith("test-only-")
    assert fixture.output_schema_id.startswith("test-only-")
    assert fixture.entity_types == ("test-only-entity",)
    assert all(output.semantic_definition.startswith(LABEL) for output in fixture.outputs)
    # Two calls build equal, independent registries, so no caller can mutate another's list.
    assert installed_issuer_methods()[0] is not registry


def test_fixture_evaluates_to_a_verified_v2_run_with_its_stated_context():
    run = fixture_run()
    (output,) = run.outputs
    assert type(run) is ModelRunV2 and type(output) is OutputResultV2
    assert output.status == "verified"
    assert output.value == sum(AMOUNTS) == Decimal("35600.00")
    assert output.context == OutputContext(**REVENUE_CONTEXT)
    assert [item.status for item in run.verification] == ["match"]
    assert set(run.trace[0].source_record_ids) == {f"test-line-{index}" for index in range(len(AMOUNTS))}
    assert ModelRunV2.model_validate_json(run.model_dump_json()) == run


def test_fixture_is_deterministic():
    assert fixture_run().fingerprint() == fixture_run().fingerprint()


def test_perturbed_fixture_value_fails_its_independent_reference():
    run = fixture_run(perturb=Decimal("0.01"))
    (output,) = run.outputs
    assert output.status == "withheld" and output.value is None
    assert [item.status for item in run.verification] == ["mismatch"]


@pytest.mark.parametrize(
    ("contexts", "values"),
    [
        ({1: {"currency": "USD"}}, AMOUNTS),
        ({2: {"scale": 3}}, AMOUNTS),
        ({}, (None, None)),
        (dict.fromkeys(range(3), {"unit": "shares", "currency": None}), AMOUNTS),
    ],
    ids=["mixed-currency", "mixed-scale", "no-values", "not-a-currency-amount"],
)
def test_fixture_withholds_instead_of_adding_values_of_different_meaning(contexts, values):
    (output,) = fixture_run(fixture_snapshot(contexts=contexts, values=values)).outputs
    assert output.status == "withheld" and output.value is None
    assert output.reason


def test_generated_v1_payloads_are_byte_identical_and_name_no_v2_method_or_route():
    payloads = _payloads()
    adopted = {path.name for path in BUNDLE.iterdir() if path.is_file()}
    assert set(payloads) | {"manifest.json"} == adopted
    for name, payload in payloads.items():
        assert payload == (BUNDLE / name).read_bytes(), name
        assert FIXTURE[0].encode() not in payload and b"/modeling/v2" not in payload, name
        assert not any(model_id.encode() in payload for model_id, _ in ISSUER_V2_METHODS), name
