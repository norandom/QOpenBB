"""No public route admits a service-resolved source, a `house_verified` row or a `service_resolved` origin.

A resolved request, a predecessor row and the `service_resolved` provenance are
built only by the analysis service from a frozen bundle (design, "The v2 path",
row "Request"). If a caller could send one to the public v1 evaluation route, a
caller-supplied number could enter an analysis as a service result, which is the
second disproof condition of the v2 path. These tests send each carrier to
`POST /modeling/v1/evaluations` of the real `create_app`, including attempts
nested where a permissive model might accept them, and require the installed
`invalid_request` refusal with nothing evaluated and nothing saved. Each carrier
is applied to a request that the v1 contract accepts without it, so the refusal is
caused by the carrier alone.
"""

import json

import pytest
from qopenbb_data.modeling.service import orchestrator
from qopenbb_data.modeling.service.evaluation import EvaluationRequest
from test_model_identity import ENV
from test_model_registry import inputs as shared_snapshot_fixture
from test_v2_discovery_and_run_reader import exchange, signed

inputs = shared_snapshot_fixture

ASSUMPTIONS = {"version": "1", "effective_date": "2024-01-02"}
RESOLVED = {
    "bundle_id": "bundle-sap-2026-11-26", "predecessors": [],
    "slice": {"entity_id": "SAP", "listing_id": "SAP.DE", "grain": "fiscal_year", "fiscal_period": "FY2025",
              "period_end": "2025-12-31",
              "cutoff": {"observation_date": "2026-11-26", "decision_at": "2026-11-26T09:28:49.223710Z",
                         "evaluated_at": "2026-11-26T09:28:49.223710Z", "session_timezone": "Europe/Berlin"}},
}
ACQUISITION = {
    "dataset_id": "issuer_fcf_yield",
    "cutoff": RESOLVED["slice"]["cutoff"],
}


def first_row(body):
    return body["inputs"]["tables"][0]["rows"][0]


def resolved_alone(body):
    body.pop("inputs")
    body["resolved"] = RESOLVED


def resolved_beside_inputs(body):
    body["resolved"] = RESOLVED


def resolved_inside_inputs(body):
    body["inputs"]["resolved"] = RESOLVED


def resolved_inside_acquisition(body):
    body.pop("inputs")
    body["acquisition"] = ACQUISITION | {"resolved": RESOLVED}


def bundle_id_inside_provenance(body):
    body["inputs"]["provenance"]["bundle_id"] = RESOLVED["bundle_id"]


def house_verified_row(body):
    first_row(body).update(category="house_verified", source_record_id="e" * 64)


def house_verified_row_with_capture(body):
    first_row(body).update(category="house_verified", capture=None, source_record_id="e" * 64)


def capture_on_a_v1_row(body):
    first_row(body)["capture"] = "provider_api"


def service_resolved_origin(body):
    body["inputs"]["provenance"]["origin"] = "service_resolved"


def service_resolved_origin_with_bundle(body):
    body["inputs"]["provenance"].update(origin="service_resolved", bundle_id=RESOLVED["bundle_id"])


def service_resolved_origin_on_v2_version(body):
    body["inputs"].update(schema_version="2")
    body["inputs"]["provenance"].update(origin="service_resolved", bundle_id=RESOLVED["bundle_id"])


def service_resolved_assumption(body):
    body["assumptions"] = ASSUMPTIONS | {"assumptions": [{
        "assumption_id": "origin", "value_type": "text", "value": "x", "origin": "service_resolved",
        "rationale": "Smuggled origin",
    }]}


CARRIERS = {
    "resolved source": (resolved_alone, resolved_beside_inputs, resolved_inside_inputs,
                        resolved_inside_acquisition, bundle_id_inside_provenance),
    "house_verified row": (house_verified_row, house_verified_row_with_capture, capture_on_a_v1_row),
    "service_resolved origin": (service_resolved_origin, service_resolved_origin_with_bundle,
                                service_resolved_origin_on_v2_version, service_resolved_assumption),
}
CASES = [(kind, carrier) for kind, carriers in CARRIERS.items() for carrier in carriers]


def accepted_body(snapshot):
    """A v1 request for an installed method that the public contract accepts as it is."""
    return {
        "model_id": "issuer_fcf_yield", "method_version": "1", "assumptions": ASSUMPTIONS,
        "inputs": json.loads(snapshot.model_dump_json()),
    }


@pytest.fixture
def listener(monkeypatch, tmp_path):
    for name, value in ENV.items():
        monkeypatch.setenv(name, value)
    root = tmp_path / "runs"
    root.mkdir(mode=0o700)
    monkeypatch.setenv("QOPENBB_MODEL_RUN_DIR", str(root))
    evaluated = []

    def record(self, request, principal, **options):
        evaluated.append(request)
        raise AssertionError("a refused request must not be evaluated")

    monkeypatch.setattr(orchestrator.Orchestrator, "evaluate", record)
    from qopenbb_data.modeling.service import bootstrap

    return bootstrap.create_app(), root, evaluated


@pytest.mark.parametrize(("kind", "carrier"), CASES, ids=[f"{kind}: {carrier.__name__}" for kind, carrier in CASES])
def test_the_public_evaluation_route_refuses_each_carrier_and_evaluates_nothing(listener, inputs, kind, carrier):
    app, root, evaluated = listener
    body = accepted_body(inputs)
    EvaluationRequest.model_validate_json(json.dumps(body))
    carrier(body)
    status, refusal = exchange(app, "POST", "/modeling/v1/evaluations", signed(), json.dumps(body).encode())
    assert (status, json.loads(refusal)["code"]) == (422, "invalid_request"), refusal
    assert evaluated == []
    assert list(root.iterdir()) == []


@pytest.mark.parametrize("path", ["/modeling/v2/evaluations", "/modeling/v2/runs", "/modeling/v2/equity-analyses"])
def test_no_v2_route_accepts_a_resolved_request(listener, path):
    app, root, evaluated = listener
    body = {"model_id": "test-only-context-sum", "method_version": "1", "assumptions": ASSUMPTIONS,
            "resolved": RESOLVED}
    status, _ = exchange(app, "POST", path, signed(), json.dumps(body).encode())
    assert status in (404, 405)
    assert evaluated == [] and list(root.iterdir()) == []
