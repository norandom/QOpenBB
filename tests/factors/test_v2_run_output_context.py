"""The lifecycle builds a v2 run whose verified identity covers each output's financial context.

A v2 output is read later as a `house_verified` row, so its currency, scale, period
and quantity are part of what was verified: the lifecycle copies the context each
candidate states into the v2 output before the reference comparison hashes it. The
switch between v1 and v2 is the candidate, output and run class passed to the
installed lifecycle; their v1 defaults must reproduce today's v1 runs byte for byte.

The test-only method reports one fiscal year's revenue in EUR millions and two
dimensionless ratios on it. Its independent reference recomputes each value with a
different expression and never imports the method.
"""

import os
import pickle
from datetime import date
from decimal import Decimal
from functools import partial
from hashlib import sha256
from pathlib import Path
from time import monotonic

import pytest
from pydantic import ValidationError
from qopenbb_data.modeling.contracts.checks import CheckOutcome, PolicyException, RuleDescriptor, Tolerance
from qopenbb_data.modeling.contracts.descriptors import ModelDescriptor, OutputDescriptor
from qopenbb_data.modeling.contracts.results import ModelRun, OutputResult
from qopenbb_data.modeling.contracts.trace import TraceEntry
from qopenbb_data.modeling.contracts.v2 import InputSnapshotV2, ModelRunV2, OutputContext, OutputResultV2
from qopenbb_data.modeling.models.protocol import CandidateOutput, CandidateResult
from qopenbb_data.modeling.models.protocol_v2 import CandidateOutputV2, CandidateResultV2
from qopenbb_data.modeling.models.registry import ModelRegistry
from qopenbb_data.modeling.service.evaluation import _evaluate_in_child
from qopenbb_data.modeling.service.execution import ExecutionError, ModelExecutor
from qopenbb_data.modeling.validation.lifecycle import evaluate_run
from qopenbb_data.modeling.validation.outputs import resolve_outputs
from qopenbb_data.modeling.validation.rules import Rule, RuleContext, evaluate_stage
from qopenbb_data.modeling.verification.reference import Reference, verify_outputs
from test_execution_v2_snapshots import DECISION_AT, FY2025, assumptions, limits, revenue_row, v2_snapshot
from test_model_registry import inputs as shared_snapshot_fixture
from test_model_run_evidence import run_fields as run_fields_fixture

run_fields = run_fields_fixture
v1_snapshot = shared_snapshot_fixture

METHOD = ("test-only-statement-ratios", "1")
V2_CLASSES = {"candidate_class": CandidateResultV2, "output_class": OutputResultV2, "run_class": ModelRunV2}
REVENUE_CONTEXT = {"unit": "currency", "currency": "EUR", "scale": 6, "quantity": "flow", **FY2025}
RATIO_CONTEXT = {"unit": "percent", "currency": None, "scale": 0, "quantity": "rate", **FY2025}
STATEMENT = {"revenue": Decimal("36800.00"), "operating_income": Decimal("4416.00"), "capex": Decimal("1840.00")}
# One context field changed at a time, everything else equal.
CONTEXT_CHANGES = {
    "currency": {"currency": "USD"},
    "scale": {"scale": 3},
    "period_end": {"period_end": date(2026, 1, 31)},
    "quantity": {"quantity": "rate"},
}


def statement_snapshot(*, without=()):
    rows = tuple(
        revenue_row(record_id=f"test-fy2025-{metric}", metric_id=metric, value=value,
                    source_record_id=f"test-income-2025-{metric}")
        for metric, value in STATEMENT.items() if metric not in without
    )
    document = v2_snapshot().model_dump()
    document["tables"][0]["rows"] = [row.model_dump() for row in rows]
    return InputSnapshotV2.model_validate(document)


def ratio_output(output_id, definition, check_id):
    return OutputDescriptor(
        output_id=output_id, semantic_definition=definition, unit="percent",
        required_input_ids=("observations",), required_check_ids=(check_id,),
    )


class StatementRatiosFixture:
    """Test-only v2 method stating the context of every value it calculates.

    Revenue is a flow in EUR millions over FY2025. The margin and capex intensity
    are rates in percent, without currency, over the same fiscal year.
    """

    def __init__(self, *, revenue_context=None, parent_pid=None):
        self.revenue_context = REVENUE_CONTEXT | (revenue_context or {})
        self.parent_pid = parent_pid

    def describe(self):
        return ModelDescriptor(
            model_id=METHOD[0], method_version=METHOD[1], input_schema_id="test-observations",
            input_schema_version="2", output_schema_id="test-ratio-result", rule_set_version="1",
            reference_version="1", entity_types=("test-entity",), period_types=("fiscal_year",),
            input_ids=("observations",),
            rules=(
                RuleDescriptor(rule_id="capex_reported", version="1", stage="precondition", severity="blocking"),
                RuleDescriptor(rule_id="margin_ceiling", version="1", stage="postcondition", severity="blocking"),
            ),
            outputs=(
                OutputDescriptor(
                    output_id="revenue", semantic_definition="FY2025 revenue", unit="currency",
                    required_input_ids=("observations",),
                ),
                ratio_output("operating_margin", "FY2025 operating income over revenue", "margin_ceiling"),
                ratio_output("capex_intensity", "FY2025 capital expenditure over revenue", "capex_reported"),
            ),
        )

    def calculate(self, inputs, assumptions):
        return self.calculate_eligible(inputs, assumptions, tuple(item.output_id for item in self.describe().outputs))

    def calculate_eligible(self, inputs, assumptions, eligible):
        if self.parent_pid is not None:
            assert os.getpid() != self.parent_pid
        rows = {row.metric_id: row for row in inputs.tables[0].rows}
        revenue = rows["revenue"].value
        formulas = {
            "revenue": (revenue, ("revenue",), self.revenue_context, "revenue"),
            "operating_margin": (
                rows["operating_income"].value / revenue * 100 if "operating_income" in rows else None,
                ("operating_income", "revenue"), RATIO_CONTEXT, "operating_income / revenue * 100",
            ),
            "capex_intensity": (
                rows["capex"].value / revenue * 100 if "capex" in rows else None,
                ("capex", "revenue"), RATIO_CONTEXT, "capex / revenue * 100",
            ),
        }
        outputs, trace = [], []
        for output_id in eligible:
            value, metrics, context, expression = formulas[output_id]
            outputs.append(CandidateOutputV2(
                output_id=output_id, value=value, context=OutputContext(**context),
                reason=None if value is not None else "A statement line is absent",
            ))
            trace.append(TraceEntry(
                trace_id=f"trace-{output_id}", formula_id=output_id, formula_version="1", expression=expression,
                output_id=output_id, input_ids=("observations",),
                source_record_ids=tuple(rows[metric].record_id for metric in metrics if metric in rows),
            ))
        return CandidateResultV2(outputs=tuple(outputs), trace=tuple(trace))


def capex_reported(context):
    # Point-in-time: the capex line counts only if it was published by the cutoff.
    reported = any(
        row.metric_id == "capex" and row.value is not None and context.inputs.cutoff.is_eligible(row)
        for row in context.inputs.tables[0].rows
    )
    return CheckOutcome(
        rule_id="capex_reported", rule_version="1", severity="blocking", status="pass" if reported else "fail",
        input_ids=("observations",), output_ids=("capex_intensity",),
        observed="Capex published by the cutoff" if reported else "No capex published by the cutoff",
        expected="Capex published by the cutoff",
        explanation=None if reported else "Capital expenditure is not reported by the cutoff",
    )


def margin_ceiling(context, *, ceiling):
    margin = next(item.value for item in context.candidate.outputs if item.output_id == "operating_margin")
    within = margin <= ceiling
    return CheckOutcome(
        rule_id="margin_ceiling", rule_version="1", severity="blocking", status="pass" if within else "fail",
        input_ids=("observations",), output_ids=("operating_margin",),
        observed=f"Operating margin {margin} percent", expected=f"Operating margin at most {ceiling} percent",
        explanation=None if within else "Operating margin exceeds the plausibility ceiling",
    )


def rules(*, ceiling=Decimal(50)):
    return (
        Rule("capex_reported", ("observations",), ("capex_intensity",), capex_reported),
        Rule("margin_ceiling", ("observations",), ("operating_margin",), partial(margin_ceiling, ceiling=ceiling)),
    )


def line(inputs, metric):
    return next(row.value for row in inputs.tables[0].rows if row.metric_id == metric)


def reference_revenue(inputs, assumptions, *, offset=Decimal(0)):
    return line(inputs, "revenue") + offset


def reference_margin(inputs, assumptions):
    return (line(inputs, "operating_income") * 100) / line(inputs, "revenue")


def reference_capex_intensity(inputs, assumptions):
    return 100 * line(inputs, "capex") / line(inputs, "revenue")


def reference(*, revenue_offset=Decimal(0)):
    percent = Tolerance(unit="percent", absolute="0.000001")
    return Reference(
        "1",
        {
            "revenue": partial(reference_revenue, offset=revenue_offset),
            "operating_margin": reference_margin, "capex_intensity": reference_capex_intensity,
        },
        {"operating_margin": percent, "capex_intensity": percent},
    )


def evaluate(method=None, snapshot=None, *, run_rules=None, run_reference=None, **classes):
    method = method or StatementRatiosFixture()
    return evaluate_run(
        method.describe(), snapshot or statement_snapshot(), assumptions(),
        run_id="run-v2", owner_id="analyst", created_at=DECISION_AT,
        rules=rules() if run_rules is None else run_rules,
        calculate=method.calculate_eligible,
        reference=reference() if run_reference is None else run_reference,
        **(V2_CLASSES | classes),
    )


def by_id(run):
    return {item.output_id: item for item in run.outputs}


def evidence(run, output_id):
    return next(item for item in run.verification if item.output_id == output_id)


def test_method_produces_a_verified_v2_run_with_each_output_context():
    run = evaluate()
    outputs = by_id(run)
    assert type(run) is ModelRunV2
    assert type(run.inputs) is InputSnapshotV2
    assert {type(item) for item in run.outputs} == {OutputResultV2}
    assert {key: item.status for key, item in outputs.items()} == dict.fromkeys(outputs, "verified")
    assert {key: item.value for key, item in outputs.items()} == {
        "revenue": Decimal("36800.00"), "operating_margin": Decimal(12), "capex_intensity": Decimal(5),
    }
    assert outputs["revenue"].context == OutputContext(**REVENUE_CONTEXT)
    assert outputs["operating_margin"].context == outputs["capex_intensity"].context == OutputContext(**RATIO_CONTEXT)
    assert {item.status for item in run.verification} == {"match"}
    assert ModelRunV2.model_validate_json(run.model_dump_json()) == run


@pytest.mark.parametrize("field", sorted(CONTEXT_CHANGES))
def test_each_context_field_enters_the_output_fingerprint(field):
    base = evaluate()
    changed = evaluate(StatementRatiosFixture(revenue_context=CONTEXT_CHANGES[field]))
    assert by_id(changed)["revenue"].context != by_id(base)["revenue"].context
    assert by_id(changed)["revenue"].status == "verified"
    assert evidence(changed, "revenue").output_fingerprint != evidence(base, "revenue").output_fingerprint
    assert evidence(changed, "revenue") != evidence(base, "revenue")

    def without_revenue_context(run):
        document = run.model_dump(mode="json")
        document["outputs"][0].pop("context")
        document["verification"][0].pop("output_fingerprint")
        return document

    assert without_revenue_context(changed) == without_revenue_context(base)


def test_saved_run_with_a_relabelled_context_fails_its_fingerprint():
    document = evaluate().model_dump(mode="json")
    document["outputs"][0]["context"]["currency"] = "USD"
    with pytest.raises(ValidationError, match="verification fingerprints do not match"):
        ModelRunV2.model_validate(document)


def test_perturbed_reference_withholds_the_value_and_keeps_the_stated_context():
    run = evaluate(run_reference=reference(revenue_offset=Decimal("0.01")))
    revenue = by_id(run)["revenue"]
    assert evidence(run, "revenue").status == "mismatch"
    assert (revenue.status, revenue.value, revenue.reason) == ("withheld", None, "Independent comparison mismatched")
    assert revenue.context == OutputContext(**REVENUE_CONTEXT)
    assert {by_id(run)[key].status for key in ("operating_margin", "capex_intensity")} == {"verified"}
    assert ModelRunV2.model_validate_json(run.model_dump_json()) == run


def test_rule_failure_withholds_the_output_and_keeps_the_stated_context():
    run = evaluate(run_rules=rules(ceiling=Decimal(10)))
    margin = by_id(run)["operating_margin"]
    assert next(item for item in run.checks if item.rule_id == "margin_ceiling").status == "fail"
    assert (margin.status, margin.value, margin.reason) == ("withheld", None, "A blocking financial rule failed")
    assert margin.context == OutputContext(**RATIO_CONTEXT)
    assert evidence(run, "operating_margin").status == "unavailable"


def test_precondition_block_leaves_the_never_calculated_output_without_context():
    run = evaluate(snapshot=statement_snapshot(without=("capex",)))
    capex = by_id(run)["capex_intensity"]
    assert next(item for item in run.checks if item.rule_id == "capex_reported").status == "fail"
    assert (capex.status, capex.value, capex.context) == ("withheld", None, None)
    assert {by_id(run)[key].status for key in ("revenue", "operating_margin")} == {"verified"}
    assert ModelRunV2.model_validate_json(run.model_dump_json()) == run


def test_installed_rule_and_reference_helpers_process_v2_rows_unchanged():
    method = StatementRatiosFixture()
    descriptor, snapshot = method.describe(), statement_snapshot()
    precondition = evaluate_stage(descriptor, rules(), "precondition", RuleContext(snapshot, assumptions()))
    assert [(item.rule_id, item.status) for item in precondition] == [("capex_reported", "pass")]
    candidate = method.calculate(snapshot, assumptions())
    checks = precondition + evaluate_stage(
        descriptor, rules(), "postcondition", RuleContext(snapshot, assumptions(), candidate),
    )
    resolved = resolve_outputs(descriptor, candidate, checks, inputs=snapshot, output_class=OutputResultV2)
    assert all(type(item) is OutputResultV2 and item.status == "unverified" for item in resolved)
    final, verification, _ = verify_outputs(
        descriptor, snapshot, assumptions(), resolved, candidate.trace, checks, reference(),
    )
    assert [item.status for item in verification] == ["match", "match", "match"]
    assert [item.context for item in final] == [item.context for item in candidate.outputs]
    assert verification[0].input_fingerprint == snapshot.fingerprint()


def test_resolution_refuses_to_drop_or_invent_a_context(run_fields):
    method = StatementRatiosFixture()
    descriptor, snapshot = method.describe(), statement_snapshot()
    candidate = method.calculate(snapshot, assumptions())
    with pytest.raises(ValueError, match="candidate"):
        resolve_outputs(descriptor, candidate, (), inputs=snapshot)
    v1_candidate = CandidateResult(outputs=(CandidateOutput(output_id="revenue", value=Decimal(1)),))
    with pytest.raises(ValueError, match="candidate"):
        resolve_outputs(descriptor, v1_candidate, (), inputs=snapshot, output_class=OutputResultV2)


def test_v1_run_class_refuses_v2_outputs(run_fields):
    run = ModelRun.model_validate(run_fields)
    price = OutputContext(unit="price", currency="USD", scale=0, quantity="stock", period_end=date(2024, 1, 2))

    def calculate(inputs, assumptions, eligible):
        return CandidateResultV2(outputs=tuple(
            CandidateOutputV2(output_id=key, value=Decimal(20), context=price) for key in eligible
        ))

    with pytest.raises(ValidationError) as error:
        evaluate_run(
            run.descriptor, run.inputs, run.assumptions, run_id="run-1", owner_id="analyst",
            created_at=run.created_at, rules=(), calculate=calculate,
            candidate_class=CandidateResultV2, output_class=OutputResultV2,
        )
    assert {item["loc"][0] for item in error.value.errors()} == {"outputs"}


def v1_candidate(inputs, assumptions, eligible):
    return CandidateResult(outputs=tuple(CandidateOutput(output_id=key, value=Decimal(1)) for key in eligible))


@pytest.mark.parametrize(
    ("calculate", "classes", "refusal"),
    [
        (v1_candidate, {}, "valid dictionary or instance of CandidateResultV2"),
        (StatementRatiosFixture().calculate_eligible, {"candidate_class": CandidateResult}, "Extra inputs are not"),
        (v1_candidate, {"candidate_class": CandidateResult}, "candidate fields differ"),
    ],
    ids=["v1-result-for-v2-candidate", "v2-result-for-v1-candidate", "v1-result-and-candidate-into-v2-outputs"],
)
def test_v2_run_refuses_a_v1_candidate_result(calculate, classes, refusal):
    method = StatementRatiosFixture()
    with pytest.raises(ValueError, match=refusal):
        evaluate_run(
            method.describe(), statement_snapshot(), assumptions(), run_id="run-v2", owner_id="analyst",
            created_at=DECISION_AT, rules=rules(), calculate=calculate, reference=reference(),
            **(V2_CLASSES | classes),
        )


def test_v2_method_refuses_a_v1_snapshot(v1_snapshot):
    with pytest.raises(ValueError, match="run input schema is incompatible"):
        evaluate(snapshot=v1_snapshot)


# --- v1 stays byte-identical -------------------------------------------------------------

# Digests of `model_dump_json()` recorded from the pre-change lifecycle and output
# modules at commit 9613cd2, before the class parameters existed.
V1_GOLDEN = {
    "verified": "c5f88a9c18210204948266fca101ca133c6105991b2ea4c3db09003684ef9ce6",
    "mismatch_and_rule_failure": "dcf727e1a7bdf3b6a5444a3cc86995c65b9436e1782062ca8cbdb08987d88916",
    "resolved_with_exception": "3dbc2f1c7c3dadc973240b891bf40e53b722e8987a6422e83bdad67c4dc774e5",
}


def v1_run(fields, *, mutated):
    fields["descriptor"]["rules"][0].update(stage="precondition")
    run = ModelRun.model_validate(fields)

    def coverage(context):
        return CheckOutcome(
            rule_id="coverage", rule_version="1", severity="blocking", status="pass", input_ids=("prices",),
            output_ids=("price",), observed="Complete observations", expected="Complete observations",
        )

    def reconciliation(context):
        return CheckOutcome(
            rule_id="reconciliation", rule_version="1", severity="blocking", status="fail" if mutated else "pass",
            output_ids=("independent",), observed="Reconciliation recorded", expected="Reconciliation recorded",
            explanation="Reconciliation difference exceeds tolerance" if mutated else None,
        )

    def calculate(inputs, assumptions, eligible):
        close = inputs.tables[0].rows[0].value
        return CandidateResult(
            outputs=tuple(
                CandidateOutput(output_id=key, value=close * (3 if mutated and key == "price" else 2))
                for key in eligible
            ),
            trace=tuple(
                TraceEntry(
                    trace_id=f"trace-{key}", formula_id="double-close", formula_version="1", expression="close * 2",
                    output_id=key, input_ids=("prices",), source_record_ids=("prices-close",),
                )
                for key in eligible
            ),
        )

    def doubled(inputs, assumptions):
        return inputs.tables[0].rows[0].value * 2

    return evaluate_run(
        run.descriptor, run.inputs, run.assumptions, run_id=run.run_id, owner_id=run.owner_id,
        created_at=run.created_at, calculate=calculate,
        rules=(Rule("coverage", ("prices",), ("price",), coverage), Rule("reconciliation", (), ("independent",), reconciliation)),
        reference=Reference("1", {"price": doubled, "independent": doubled}, {}),
    )


def digest(document):
    return sha256(document.encode("utf-8")).hexdigest()


@pytest.mark.parametrize(
    ("scenario", "mutated", "statuses"),
    [
        ("verified", False, ["verified", "unverified", "unverified", "verified"]),
        ("mismatch_and_rule_failure", True, ["withheld", "withheld", "withheld", "withheld"]),
    ],
)
def test_v1_run_with_default_classes_is_byte_identical_to_before(run_fields, scenario, mutated, statuses):
    run = v1_run(run_fields, mutated=mutated)
    assert type(run) is ModelRun
    assert [item.status for item in run.outputs] == statuses
    assert {type(item) for item in run.outputs} == {OutputResult}
    assert digest(run.model_dump_json()) == V1_GOLDEN[scenario]


def test_v1_resolution_with_default_classes_is_byte_identical_to_before(run_fields):
    run = ModelRun.model_validate(run_fields)
    candidate = CandidateResult(outputs=tuple(
        CandidateOutput(output_id=item.output_id, value_type=item.value_type, value=item.value) for item in run.outputs
    ), trace=run.trace)
    failure = CheckOutcome(
        rule_id="coverage", rule_version="1", severity="blocking", status="fail",
        output_ids=("price",), explanation="Coverage below house policy",
    )
    exception = PolicyException(
        exception_id="exception", rule_id="coverage", rule_version="1", author="reviewer",
        output_ids=("price",), rationale="Approved use with limited coverage", policy_version="1",
    )
    outputs = resolve_outputs(run.descriptor, candidate, (failure,), inputs=run.inputs, exceptions=(exception,))
    assert {type(item) for item in outputs} == {OutputResult}
    document = "[" + ",".join(item.model_dump_json() for item in outputs) + "]"
    assert digest(document) == V1_GOLDEN["resolved_with_exception"]


# --- the v2 candidate crosses the process boundary -----------------------------------------


def evaluate_v2_in_child(model, inputs, assumptions, context, *, reference_offset):
    # Test-only job in the shape of the orchestrator's `_evaluate_in_child`, with the v2 classes.
    return evaluate_run(
        model.describe(), inputs, assumptions, run_id="run-v2", owner_id=context["owner_id"],
        created_at=context["created_at"], rules=rules(), calculate=model.calculate_eligible,
        reference=reference(revenue_offset=reference_offset), **V2_CLASSES,
    )


@pytest.fixture
def child_executor(monkeypatch):
    # The child unpickles the test-only method and job, so it imports them from this directory.
    child_paths = [str(Path(__file__).resolve().parent)]
    if python_path := os.environ.get("PYTHONPATH"):
        child_paths.append(python_path)
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(child_paths))
    method = StatementRatiosFixture(parent_pid=os.getpid())
    return ModelExecutor(ModelRegistry((method,)), {METHOD: limits()})


def run_in_child(executor, job, result_type):
    return executor._evaluate(
        *METHOD, assumptions(), started=monotonic(), cancel=None,
        prepare_inputs=lambda deadline: statement_snapshot(), result_type=result_type,
        job_payload=pickle.dumps(job),
        context={"owner_id": "analyst", "created_at": DECISION_AT.isoformat(), "exceptions": []},
    )


@pytest.mark.parametrize("offset", [Decimal(0), Decimal("0.01")], ids=["matching", "perturbed"])
def test_v2_run_built_in_the_worker_crosses_back_with_its_contexts(child_executor, offset):
    run = run_in_child(child_executor, partial(evaluate_v2_in_child, reference_offset=offset), ModelRunV2)
    assert type(run) is ModelRunV2
    assert run == evaluate(run_reference=reference(revenue_offset=offset))
    assert by_id(run)["revenue"].context == OutputContext(**REVENUE_CONTEXT)
    assert by_id(run)["revenue"].status == ("verified" if offset == 0 else "withheld")


@pytest.mark.parametrize("result_type", [ModelRun, ModelRunV2])
def test_installed_v1_job_refuses_a_v2_method_instead_of_downgrading_it(child_executor, result_type):
    job = partial(_evaluate_in_child, rules=rules(), reference=reference(), calculate=None)
    with pytest.raises(ExecutionError) as error:
        run_in_child(child_executor, job, result_type)
    assert error.value.code == "execution_failed"
