"""Check the adopted v2 provider bundle and its consumer mapping offline.

`/modeling/v2` serves only signed method discovery and owner-scoped reads of saved
v2 runs (requirement 6.5). Its documents are generated from the installed v2
registry and the frozen v2 contracts by `qopenbb_ci.modeling_documents_v2`, beside
the unchanged v1 bundle. The v2 bundle carries no source-revision pin: it is
proven by regenerating it from the code of the same tree and comparing bytes, so a
worker's unrelated uncommitted source cannot make this check error, while a change
that alters a v2 document fails it until the controller regenerates the bundle.
"""

import asyncio
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

import pytest
from fastapi.openapi.models import OpenAPI
from jsonschema import Draft202012Validator
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests/factors"))

from qopenbb_ci.modeling_documents_v2 import BASE_PATH, MAPPING, bundle  # noqa: E402
from qopenbb_data.modeling.contracts import ModelRun  # noqa: E402
from qopenbb_data.modeling.contracts.equity_contract_versions import FROZEN_CONTRACT_FAMILIES  # noqa: E402
from qopenbb_data.modeling.contracts.v2 import ModelRunV2, OutputContext  # noqa: E402
from qopenbb_data.modeling.service import bootstrap, runs_v2_http  # noqa: E402
from qopenbb_data.modeling.service.bootstrap import installed_methods  # noqa: E402
from qopenbb_data.modeling.service.issuer_bootstrap import installed_issuer_methods  # noqa: E402
from qopenbb_data.modeling.service.ports import Principal  # noqa: E402
from qopenbb_data.modeling.service.run_store import FileRunStore  # noqa: E402
from qopenbb_data.modeling.service.v2_discovery import v2_method_listing  # noqa: E402
from test_issuer_method_registry import FIXTURE, fixture_run  # noqa: E402
from test_model_identity import ENV  # noqa: E402
from test_model_run_evidence import run_fields as run_fields_fixture  # noqa: E402
from test_model_run_evidence import verify_price  # noqa: E402
from test_v2_discovery_and_run_reader import exchange, signed  # noqa: E402

run_fields = run_fields_fixture

BUNDLE = ROOT / "contracts/modeling/v2"
V1_BUNDLE = ROOT / "contracts/modeling/v1"
MANIFEST = "manifest.json"
FORMAT = Draft202012Validator.FORMAT_CHECKER


def adopted(directory=BUNDLE):
    return {path.name: path.read_bytes() for path in sorted(directory.iterdir())}


def load(name):
    return json.loads((BUNDLE / name).read_bytes())


def cli(action, output):
    env = os.environ | {
        "PYTHONPATH": os.pathsep.join([str(ROOT / "pipeline"), str(ROOT / "services/data-api")]),
        "PYTHONHASHSEED": "1",
    }
    return subprocess.run(
        [sys.executable, "-m", "qopenbb_ci.modeling_documents_v2", action, "--output", str(output)],
        cwd=ROOT, env=env, capture_output=True, text=True, check=False,
    )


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


def v1_run(fields):
    fields["owner_id"] = "owner"
    verify_price(fields)
    return ModelRun.model_validate(fields).model_dump(mode="json")


def test_adopted_v2_bundle_is_exactly_what_the_generator_produces():
    assert adopted() == bundle()
    result = cli("check", BUNDLE)
    assert result.returncode == 0, result.stderr


def test_write_is_deterministic_and_check_refuses_every_kind_of_drift(tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    assert cli("write", first).returncode == 0 and cli("write", second).returncode == 0
    assert adopted(first) == adopted(second) == adopted()
    drifted = {
        "changed": lambda path: (path / "descriptors.json").write_bytes(b'{"models":[]}\n'),
        "missing": lambda path: (path / "openapi.json").unlink(),
        "unexpected": lambda path: (path / "widgets.json").write_bytes(b"{}\n"),
        "stale mapping": lambda path: (path / MAPPING).write_bytes((path / MAPPING).read_bytes() + b" "),
    }
    for kind, damage in drifted.items():
        target = tmp_path / kind.replace(" ", "-")
        shutil.copytree(first, target)
        damage(target)
        result = cli("check", target)
        assert result.returncode == 1, kind
        assert result.stderr.startswith("modeling v2 bundle:"), (kind, result.stderr)
        # write repairs the drift, so the controller's regeneration is one command.
        assert cli("write", target).returncode == 0 and adopted(target) == adopted(), kind


def test_manifest_digests_cover_exactly_the_payload_documents():
    manifest = load(MANIFEST)
    assert manifest["format_version"] == 1 and manifest["hash_algorithm"] == "sha256"
    assert manifest["api_version"] == "v2" and manifest["base_path"] == BASE_PATH == "/modeling/v2"
    assert "source_revision" not in manifest
    assert set(manifest["files"]) == set(adopted()) - {MANIFEST, MAPPING}
    for name, digest in manifest["files"].items():
        assert hashlib.sha256((BUNDLE / name).read_bytes()).hexdigest() == digest, name


def test_manifest_records_the_frozen_families_its_documents_serve():
    families = load(MANIFEST)["contract_families"]
    assert families == {
        "modeling_v2_inputs": FROZEN_CONTRACT_FAMILIES["modeling_v2_inputs"].version,
        "modeling_v2_results": FROZEN_CONTRACT_FAMILIES["modeling_v2_results"].version,
    } == {"modeling_v2_inputs": "2", "modeling_v2_results": "2"}


def test_consumer_mapping_pins_the_manifest_and_binds_exported_operations():
    mapping = load(MAPPING)
    api = load("openapi.json")
    OpenAPI.model_validate(api)
    assert mapping["bundle"] == BUNDLE.relative_to(ROOT).as_posix()
    assert mapping["manifest_sha256"] == hashlib.sha256((BUNDLE / MANIFEST).read_bytes()).hexdigest()
    assert mapping["provider_api_version"] == "v2" and mapping["repository"] == "norandom/QOpenBB"
    assert {"url": BASE_PATH} in api["servers"]
    exported = {
        (path, method.upper(), item["operationId"])
        for path, methods in api["paths"].items() for method, item in methods.items()
    }
    bound = {(op["path"], op["method"], op["id"]) for op in mapping["operations"]}
    assert bound == exported
    for operation in mapping["operations"]:
        assert operation["base_path"] == BASE_PATH and operation["identity"] == "qfm-identity"
        declared = api["paths"][operation["path"]][operation["method"].lower()]
        response = declared["responses"]["200"]["content"]["application/json"]["schema"]["$ref"]
        component = api["components"]["schemas"][response.rsplit("/", 1)[1]]
        standalone = load(operation["response_schema"])
        assert component["title"] == standalone["title"]
        assert [p["parameter"] for p in operation["path_parameters"]] == [
            p["name"] for p in declared.get("parameters", []) if p["in"] == "path"
        ]
    assert load(mapping["error_schema"])["title"] == "SafeError"


def test_openapi_paths_equal_the_routes_of_the_mounted_v2_application(app):
    (mounted,) = (route.app for route in app.routes if route.path == BASE_PATH)
    api = load("openapi.json")
    assert {(path, method.upper()) for path, item in api["paths"].items() for method in item} == {
        (route.path, method) for route in mounted.routes for method in route.methods
    }
    v1 = json.loads((V1_BUNDLE / "openapi.json").read_bytes())
    assert api["components"]["securitySchemes"] == v1["components"]["securitySchemes"]
    assert api["security"] == v1["security"]
    assert api["components"]["schemas"]["SafeError"] == v1["components"]["schemas"]["SafeError"]
    for methods in api["paths"].values():
        for operation in methods.values():
            for code, response in operation["responses"].items():
                if code != "200":
                    assert response["content"]["application/json"]["schema"] == {
                        "$ref": "#/components/schemas/SafeError"
                    }


OWNER = Principal(subject="owner")
UNSIGNED = object()


class Client:
    """Send real GET requests to one documented operation of the mounted application.

    The path comes from the adopted OpenAPI document, so a recipe names only the
    parameter values and the credential; `failing` makes one collaborator raise, as
    a broken registry or an unreadable disk would.
    """

    def __init__(self, app, monkeypatch, template):
        self.app, self.monkeypatch, self.template = app, monkeypatch, template

    def get(self, authorization=None, **values):
        credential = signed() if authorization is None else authorization
        headers = [] if credential is UNSIGNED else [(b"authorization", credential.encode())]
        events = []

        async def receive():
            return {"type": "http.request", "body": b""}

        async def send(event):
            events.append(event)

        asyncio.run(self.app({
            "type": "http", "asgi": {"version": "3.0"}, "method": "GET",
            "path": BASE_PATH + self.template.format(**values), "root_path": "", "query_string": b"",
            "headers": headers, "scheme": "http", "server": ("localhost", 80),
            "client": ("localhost", 1), "http_version": "1.1",
        }, receive, send))
        start = events[0]
        received = {name.decode().lower(): value.decode() for name, value in start["headers"]}
        return start["status"], received, b"".join(event.get("body", b"") for event in events[1:])

    @contextmanager
    def failing(self, owner, name, error):
        def fail(*_args, **_kwargs):
            raise error

        with self.monkeypatch.context() as patch:
            patch.setattr(owner, name, fail)
            yield


def observe_list_models(client, runs):
    observed = [(200, client.get()), (401, client.get(UNSIGNED))]
    with client.failing(runs_v2_http, "v2_method_listing", RuntimeError("registry unavailable")):
        observed.append((503, client.get()))
    return observed


def observe_read_saved_run(client, runs):
    observed = [
        (200, client.get(run_id=runs["v2"])),
        (401, client.get(UNSIGNED, run_id=runs["v2"])),
        (404, client.get(run_id="0" * 32)),
        (404, client.get(signed("another-owner"), run_id=runs["v2"])),
        (404, client.get(run_id=runs["v1"])),
    ]
    with client.failing(FileRunStore, "get", OSError("run directory unreadable")):
        observed.append((503, client.get(run_id=runs["v2"])))
    return observed


# operationId -> requests that must produce every status the document declares for it.
# A route added to the document without a recipe here fails the test below.
OBSERVATIONS = {"listModelsV2": observe_list_models, "readSavedRunV2": observe_read_saved_run}


@pytest.fixture
def saved_runs(app, run_root, run_fields):
    v2 = FileRunStore(run_root / "v2", ModelRunV2).save(fixture_run(owner_id=OWNER.subject), OWNER)
    run_fields["owner_id"] = OWNER.subject
    verify_price(run_fields)
    v1 = FileRunStore(run_root).save(ModelRun.model_validate(run_fields), OWNER)
    return {"v2": v2, "v1": v1}


def test_every_documented_operation_answers_exactly_its_declared_statuses_and_bodies(
    app, monkeypatch, saved_runs
):
    api = load("openapi.json")
    operations = {
        item["operationId"]: (path, method, item)
        for path, methods in api["paths"].items() for method, item in methods.items()
    }
    assert set(operations) == set(OBSERVATIONS), "every documented operation needs observed statuses"
    for operation_id, (path, method, declared) in operations.items():
        assert method == "get", operation_id
        observed = OBSERVATIONS[operation_id](Client(app, monkeypatch, path), saved_runs)
        assert [status for status, _ in observed] == [response[0] for _, response in observed], operation_id
        assert {status for status, _ in observed} == {int(code) for code in declared["responses"]}, operation_id
        for status, (_, headers, body) in observed:
            response = declared["responses"][str(status)]
            schema = api | response["content"]["application/json"]["schema"]
            Draft202012Validator(schema, format_checker=FORMAT).validate(json.loads(body))
            for name, header in response.get("headers", {}).items():
                Draft202012Validator(header["schema"]).validate(headers[name.lower()])


def test_declared_parameters_equal_the_parameters_of_each_mounted_route(app):
    api = load("openapi.json")
    mapping = {operation["id"]: operation for operation in load(MAPPING)["operations"]}
    (mounted,) = (route.app for route in app.routes if route.path == BASE_PATH)
    for route in mounted.routes:
        for method in route.methods:
            declared = api["paths"][route.path][method.lower()]
            parameters = declared.get("parameters", [])

            def located(where, parameters=parameters):
                return {parameter["name"] for parameter in parameters if parameter["in"] == where}

            path_parameters = {parameter.name for parameter in route.dependant.path_params}
            assert path_parameters == set(re.findall(r"{([^}]+)}", route.path)) == located("path")
            assert path_parameters == {
                parameter["parameter"] for parameter in mapping[declared["operationId"]]["path_parameters"]
            }
            assert {parameter.name for parameter in route.dependant.query_params} == located("query")
            assert {parameter.name for parameter in route.dependant.header_params} == located("header")
            assert {parameter.name for parameter in route.dependant.cookie_params} == located("cookie")
            assert not route.dependant.body_params and "requestBody" not in declared


def test_signed_v2_discovery_serves_the_adopted_listing(app):
    listing = load("descriptors.json")
    assert listing == v2_method_listing(installed_issuer_methods()[0])
    status, body = exchange(app, "GET", BASE_PATH + "/models", signed())
    assert status == 200 and json.loads(body) == listing
    assert FIXTURE in {(item["model_id"], item["method_version"]) for item in listing["models"]}


def test_v2_documents_name_no_v1_method_and_v1_documents_name_no_v2_method_or_route():
    v1_ids = {descriptor.model_id for descriptor in installed_methods()[0].descriptors()}
    v2_ids = {item["model_id"] for item in load("descriptors.json")["models"]}
    assert v1_ids and v2_ids and not v1_ids & v2_ids
    operations = {op["id"] for op in load(MAPPING)["operations"]}
    for name, payload in adopted().items():
        for model_id in v1_ids:
            assert json.dumps(model_id).encode() not in payload, (name, model_id)
    for name, payload in adopted(V1_BUNDLE).items():
        assert BASE_PATH.encode() not in payload, name
        for marker in v2_ids | operations:
            assert marker.encode() not in payload, (name, marker)


def test_documents_are_draft_2020_12_and_every_openapi_reference_resolves():
    api = load("openapi.json")
    assert api["jsonSchemaDialect"] == Draft202012Validator.META_SCHEMA["$id"]
    for name in adopted():
        if name.endswith(".schema.json"):
            schema = load(name)
            assert schema["$schema"] == Draft202012Validator.META_SCHEMA["$id"]
            Draft202012Validator.check_schema(schema)

    def visit(node):
        if isinstance(node, list):
            for item in node:
                visit(item)
        elif isinstance(node, dict):
            if "$ref" in node:
                target = api
                for token in node["$ref"][2:].split("/"):
                    target = target[token]
                assert isinstance(target, dict)
            for item in node.values():
                visit(item)

    visit(api)


def response_schema(path):
    api = load("openapi.json")
    return api | api["paths"][path]["get"]["responses"]["200"]["content"]["application/json"]["schema"]


def test_run_schemas_accept_a_real_v2_run_and_reject_a_v1_run(run_fields):
    run = fixture_run().model_dump(mode="json")
    old = v1_run(run_fields)
    for schema in (load("model-run.schema.json"), response_schema("/runs/{run_id}")):
        validator = Draft202012Validator(schema, format_checker=FORMAT)
        validator.validate(run)
        assert not validator.is_valid(old)
        assert not validator.is_valid(run | {"schema_version": "1"})
    snapshot = Draft202012Validator(load("input-snapshot.schema.json"), format_checker=FORMAT)
    snapshot.validate(run["inputs"])
    assert not snapshot.is_valid(old["inputs"])
    output = Draft202012Validator(load("output-result.schema.json"), format_checker=FORMAT)
    context = Draft202012Validator(load("output-context.schema.json"), format_checker=FORMAT)
    for item in run["outputs"]:
        output.validate(item)
        context.validate(item["context"])
    assert not output.is_valid(old["outputs"][0])


def test_output_schema_ties_a_null_context_to_a_withheld_value():
    (output,) = fixture_run().model_dump(mode="json")["outputs"]
    validator = Draft202012Validator(load("output-result.schema.json"), format_checker=FORMAT)
    assert output["status"] == "verified" and output["context"] is not None
    assert not validator.is_valid(output | {"context": None})
    withheld = output | {"status": "withheld", "value": None, "reason": "missing input", "trace_ids": []}
    assert validator.is_valid(withheld | {"context": None})
    assert not validator.is_valid(withheld | {"value": output["value"]})
    # A method always knows what it computed: the v1 `unknown` quantity is not a v2 context.
    context = Draft202012Validator(load("output-context.schema.json"))
    assert context.is_valid(output["context"])
    assert not context.is_valid(output["context"] | {"quantity": "unknown"})


def contract_accepts(document):
    try:
        OutputContext.model_validate(document)
    except ValidationError:
        return False
    return True


def test_output_context_schema_agrees_with_the_contract_on_period_and_currency_rules():
    (output,) = fixture_run().model_dump(mode="json")["outputs"]
    flow = output["context"]
    assert flow["quantity"] == "flow" and flow["unit"] == "currency" and flow["period_start"]
    stock = flow | {"quantity": "stock", "period_start": None}
    rate = flow | {"unit": "percent", "currency": None, "scale": 0, "quantity": "rate"}
    cases = {
        "flow over its interval": (flow, True),
        "flow without a period start": (flow | {"period_start": None}, False),
        "stock at its balance date": (stock, True),
        "stock with a period start": (stock | {"period_start": flow["period_start"]}, False),
        "currency amount without its currency": (flow | {"currency": None}, False),
        "rate without a currency": (rate, True),
        "rate at a date": (rate | {"period_start": None}, True),
    }
    for schema in (load("output-context.schema.json"), load("output-result.schema.json")):
        for name, (context, valid) in cases.items():
            assert contract_accepts(context) is valid, name
            document = context if schema["title"] == "OutputContext" else output | {"context": context}
            assert Draft202012Validator(schema, format_checker=FORMAT).is_valid(document) is valid, name


def test_listing_schema_accepts_the_served_listing():
    for schema in (load("model-listing.schema.json"), response_schema("/models")):
        Draft202012Validator(schema, format_checker=FORMAT).validate(load("descriptors.json"))
