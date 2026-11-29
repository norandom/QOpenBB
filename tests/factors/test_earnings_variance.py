"""Verify the versioned earnings difference against saved signed evidence."""

from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from json import dumps

import pytest
from qopenbb_data.modeling.models.factors.earnings_variance import EarningsVarianceModel
from qopenbb_data.modeling.service.evaluation import EvaluationRequest
from qopenbb_data.modeling.service.ports import Principal
from qopenbb_data.modeling.validation.lifecycle import evaluate_run
from qopenbb_data.modeling.verification.factors.earnings_variance_reference import earnings_variance_reference
from qopenbb_data.modeling.service.bootstrap import installed_methods
from test_model_identity import assertion
from test_model_listener import exchange, internal_listener

REPORT_DATE = "2025-07-30"
RETRIEVED = "2026-11-30T12:00:00Z"
LOCATOR = f"fmp:earnings-calendar:MSFT:{REPORT_DATE}:{RETRIEVED}:0"
VALUES = {
    "eps_actual": "3.650000000000000001", "eps_consensus": "3.65",
    "revenue_actual": "76441000000", "revenue_consensus": "73780000000",
}


def row(metric, value):
    return {
        "entity_id": "MSFT", "record_id": metric, "metric_id": metric,
        "source_record_id": LOCATOR, "observation_date": REPORT_DATE,
        "category": "provider" if metric.endswith("_actual") else "estimate",
        "context": {
            "unit": "currency_per_share" if metric.startswith("eps") else "currency",
            "currency": None, "scale": 0, "basis": "provider_reported",
        },
        "value": value,
    }


@pytest.fixture
def earnings_request():
    return {
        "model_id": "issuer_earnings_variance", "method_version": "1",
        "assumptions": {"version": "1", "effective_date": REPORT_DATE},
        "inputs": {
            "schema_id": "fmp.earnings_calendar_row",
            "provenance": {
                "origin": "user_supplied", "source": "fmp.earnings_calendar",
                "query": [
                    ["symbol", "MSFT"], ["report_date", REPORT_DATE], ["locator", LOCATOR],
                    ["disclosure", "FMP report date. Currency, fiscal period and consensus vintage unavailable."],
                ],
                "retrieved_at": RETRIEVED,
            },
            "tables": [{
                "table_id": "earnings_row", "grain": "One FMP earnings report row",
                "keys": ["entity_id", "metric_id", "observation_date"], "nullable": True,
                "rows": [row(metric, value) for metric, value in VALUES.items()],
            }],
        },
    }


def test_signed_earnings_variance_saves_exact_outputs_and_owner_scope(tmp_path, earnings_request):
    owner = assertion(claims={"sub": "earnings_analyst"})
    with internal_listener(tmp_path) as origin:
        url = origin + "/modeling/v1"
        assert exchange(url + "/evaluations", payload=dumps(earnings_request).encode())[0] == 401
        status, run = exchange(url + "/evaluations", owner, payload=dumps(earnings_request).encode())
        assert status == 200, run
        assert run["owner_id"] == "earnings_analyst"
        expected = {"eps_variance": "0.000000000000000001", "revenue_variance": "2661000000"}
        assert {result["output_id"]: result["value"] for result in run["outputs"]} == expected
        assert {result["status"] for result in run["outputs"]} == {"verified"}
        assert {check["status"] for check in run["checks"]} == {"pass"}
        assert {entry["status"] for entry in run["verification"]} == {"match"}
        assert {entry["expression"] for entry in run["trace"]} == {"reported actual − provider consensus estimate"}
        assert {entry["name"]: entry["value"] for trace in run["trace"] for entry in trace["substitutions"]} == VALUES
        assert dict(run["inputs"]["provenance"]["query"])["locator"] == LOCATOR
        assert {entry["source_record_id"] for entry in run["inputs"]["tables"][0]["rows"]} == {LOCATOR}
        assert all(entry["period_end"] is None for trace in run["trace"] for entry in trace["substitutions"])
        saved_url = url + "/runs/" + run["run_id"]
        assert exchange(saved_url, owner) == (200, run)
        assert exchange(saved_url, assertion(claims={"sub": "other"}))[0] == 404


@pytest.mark.parametrize(("name", "change"), [
    ("missing", lambda item: item.update(value=None)),
    ("other issuer", lambda item: item.update(entity_id="AAPL")),
    ("other date", lambda item: item.update(observation_date="2025-07-31")),
    ("other source row", lambda item: item.update(source_record_id="other")),
    ("different currency", lambda item: item["context"].update(currency="USD")),
    ("different scale", lambda item: item["context"].update(scale=6)),
    ("different fiscal period", lambda item: item["context"].update(fiscal_period="FY2025.Q4")),
    ("different role", lambda item: item.update(category="provider")),
    ("future vintage", lambda item: item.update(vintage_at="2026-12-01T12:00:00Z")),
])
def test_earnings_variance_withholds_an_invalid_pair_independently(
    earnings_request, name: str, change: Callable,
):
    change(earnings_request["inputs"]["tables"][0]["rows"][1])
    request = EvaluationRequest.model_validate(earnings_request)
    result = EarningsVarianceModel().calculate(request.inputs, request.assumptions)
    assert {output.output_id: output.value for output in result.outputs} == {
        "eps_variance": None, "revenue_variance": Decimal("2661000000"),
    }
    reference = earnings_variance_reference()
    assert reference.calculations["eps_variance"](request.inputs, request.assumptions) is None


@pytest.mark.parametrize(("actual", "estimate", "expected"), [
    ("-0.5", "-0.2", Decimal("-0.3")),
    ("0", "0", Decimal("0")),
    ("10000000000000000000000000000000000000", "0.00000000000000000000000000000000000001", None),
])
def test_decimal_bounds_and_sign(earnings_request, actual, estimate, expected):
    rows = earnings_request["inputs"]["tables"][0]["rows"]
    rows[0]["value"], rows[1]["value"] = actual, estimate
    request = EvaluationRequest.model_validate(earnings_request)
    result = EarningsVarianceModel().calculate(request.inputs, request.assumptions)
    by_id = {output.output_id: output.value for output in result.outputs}
    assert by_id["eps_variance"] == expected
    reference = earnings_variance_reference()
    assert reference.calculations["eps_variance"](request.inputs, request.assumptions) == expected


@pytest.mark.parametrize("provenance_field", ["report_date", "locator", "disclosure"])
def test_earnings_variance_withholds_when_the_selected_source_cannot_be_bound(
    earnings_request, provenance_field,
):
    query = earnings_request["inputs"]["provenance"]["query"]
    query[:] = [item for item in query if item[0] != provenance_field]
    request = EvaluationRequest.model_validate(earnings_request)
    assert all(
        result.value is None
        for result in EarningsVarianceModel().calculate(request.inputs, request.assumptions).outputs
    )


def test_earnings_variance_withholds_a_mismatched_candidate(earnings_request):
    request = EvaluationRequest.model_validate(earnings_request)
    registry, bindings = installed_methods()
    method = registry.resolve(request.model_id, request.method_version)
    binding = bindings[request.model_id, request.method_version]

    def incorrect(inputs, assumptions, eligible):
        result = method.calculate_subset(inputs, assumptions, eligible)
        eps, revenue = result.outputs
        return result.model_copy(update={"outputs": (eps.model_copy(update={"value": Decimal("1")}), revenue)})

    run = evaluate_run(
        method.describe(), request.inputs, request.assumptions, run_id="test", owner_id=Principal(subject="owner").subject,
        created_at=datetime(2026, 11, 30, tzinfo=UTC), rules=binding.rules, calculate=incorrect, reference=binding.reference,
    )
    eps, revenue = run.outputs
    assert eps.status == "withheld" and eps.value is None
    assert revenue.status == "verified" and revenue.value == Decimal("2661000000")
    assert [item.status for item in run.verification] == ["mismatch", "match"]
