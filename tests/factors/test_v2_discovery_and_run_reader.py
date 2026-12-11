"""The listener mounts a read-only v2 application beside the unchanged v1 application.

A saved analysis reopens its v2 runs by ID after a restart (requirement 6.6), and
each verified v2 output is meaningful only with the context its fingerprint covers
(requirement 6.5). `/modeling/v2` therefore serves exactly two things: signed
discovery of the v2 methods and the owner's saved v2 runs. It offers no evaluation
route, because a `resolved` request is built only by the analysis service, never by
a caller. These tests drive the real `create_app` with real signed assertions, so
the v2 refusals are compared with the v1 refusals byte for byte, correlation ID
aside.
"""

import asyncio
import hashlib
import json
import os
import stat
from pathlib import Path

import pytest
from qopenbb_data.modeling.contracts import ModelRun
from qopenbb_data.modeling.contracts.v2 import ModelRunV2
from qopenbb_data.modeling.models.registry import ModelRegistry
from qopenbb_data.modeling.service import bootstrap
from qopenbb_data.modeling.service.bootstrap import installed_methods
from qopenbb_data.modeling.service.issuer_bootstrap import installed_issuer_methods
from qopenbb_data.modeling.service.ports import Principal
from qopenbb_data.modeling.service.run_store import FileRunStore
from qopenbb_data.modeling.service.v2_discovery import v2_method_listing
from test_issuer_method_registry import FIXTURE, LABEL, V1_METHODS, fixture_run, fixture_snapshot
from test_model_identity import ENV, PREVIOUS, assertion
from test_model_registry import inputs as v1_inputs_fixture
from test_model_run_evidence import run_fields as run_fields_fixture
from test_model_run_evidence import verify_price
from test_orchestration import request as evaluation_request

inputs = v1_inputs_fixture
run_fields = run_fields_fixture

ROOT = Path(__file__).resolve().parents[2]
OWNER = Principal(subject="owner")
# SHA-256 of each v1 discovery response body served by `create_app` at commit c9c8e11.
V1_DISCOVERY = {
    "/modeling/v1/models": "9c3fb77803dcb7188f8088ebe35972fe5712e44241e3a0b468de2d98d024a457",
    "/modeling/v1/widgets.json": "53acb80144d9175c9c6712ab6406017e2655b14815dc67156d9eeaa58f684a00",
    "/modeling/v1/apps.json": "e98019552041935c98c7bbb3e7e8d8da02a11133b1d341d1c706f3c269af546c",
}
V1_DOCUMENTS = {
    "/modeling/v1/models": "descriptors.json", "/modeling/v1/widgets.json": "widgets.json",
    "/modeling/v1/apps.json": "apps.json",
}


def signed(subject=OWNER.subject, **options):
    return "Bearer " + assertion(claims={"sub": subject}, **options)


def exchange(app, method, path, authorization=None, body=b""):
    """Send one ASGI request and return the status and the raw body bytes."""
    events = []
    headers = [] if authorization is None else [(b"authorization", authorization.encode())]
    if body:
        headers.append((b"content-type", b"application/json"))

    async def receive():
        return {"type": "http.request", "body": body}

    async def send(event):
        events.append(event)

    async def run():
        await app({
            "type": "http", "asgi": {"version": "3.0"}, "method": method, "path": path,
            "root_path": "", "query_string": b"", "headers": headers, "scheme": "http",
            "server": ("localhost", 80), "client": ("localhost", 1), "http_version": "1.1",
        }, receive, send)

    asyncio.run(run())
    return events[0]["status"], b"".join(event.get("body", b"") for event in events[1:])


def envelope(result):
    """A safe error without its per-request correlation ID, for exact comparison."""
    status, body = result
    document = json.loads(body)
    document.pop("correlation_id")
    return status, document


@pytest.fixture
def run_root(tmp_path):
    root = tmp_path / "runs"
    root.mkdir(mode=0o700)
    return root


@pytest.fixture
def start(monkeypatch):
    for name, value in ENV.items():
        monkeypatch.setenv(name, value)

    def create(root):
        monkeypatch.setenv("QOPENBB_MODEL_RUN_DIR", str(root))
        return bootstrap.create_app()

    return create


@pytest.fixture
def app(start, run_root):
    return start(run_root)


@pytest.fixture
def v2_run_id(app, run_root):
    # The first v2 save creates the v2 directory, as the analysis service will.
    return FileRunStore(run_root / "v2", ModelRunV2).save(fixture_run(owner_id=OWNER.subject), OWNER)


@pytest.fixture
def v1_run_id(app, run_root, run_fields):
    run_fields["owner_id"] = OWNER.subject
    verify_price(run_fields)
    return FileRunStore(run_root).save(ModelRun.model_validate(run_fields), OWNER)


def test_v2_discovery_is_signed_and_lists_only_v2_methods(app):
    unsigned = envelope(exchange(app, "GET", "/modeling/v2/models"))
    assert unsigned == (401, {"code": "unauthorized", "retryable": False})
    assert unsigned == envelope(exchange(app, "GET", "/modeling/v1/models"))
    status, body = exchange(app, "GET", "/modeling/v2/models", signed())
    assert status == 200
    models = json.loads(body)["models"]
    keys = {(item["model_id"], item["method_version"]) for item in models}
    registry, _ = installed_issuer_methods()
    # The registry also binds the installed v1 yield (task 3.4); discovery lists only the v2 methods.
    assert models == [item.model_dump(mode="json") for item in registry.descriptors()
                      if item.input_schema_version == "2"]
    assert FIXTURE in keys and not keys & V1_METHODS
    assert keys == {
        FIXTURE,
        ("issuer_annual_fcf", "1"),
        ("issuer_fcf_valuation", "1"),
        ("issuer_equity_fcf_yield", "1"),
    }
    assert ("issuer_fcf_yield", "1") not in keys
    assert {item["input_schema_version"] for item in models} == {"2"}
    fixture = next(item for item in models if item["model_id"] == FIXTURE[0])
    assert all(output["semantic_definition"].startswith(LABEL) for output in fixture["outputs"])


@pytest.mark.parametrize("path", sorted(V1_DISCOVERY))
def test_v1_discovery_is_byte_identical_to_baseline_and_names_no_v2_method(app, path):
    status, body = exchange(app, "GET", path, signed())
    assert status == 200
    assert hashlib.sha256(body).hexdigest() == V1_DISCOVERY[path]
    assert json.loads(body) == json.loads((ROOT / "contracts/modeling/v1" / V1_DOCUMENTS[path]).read_bytes())
    assert FIXTURE[0].encode() not in body and b"/modeling/v2" not in body


REFUSED = {
    "missing": lambda: None,
    "not-a-bearer": lambda: "Basic b3duZXI6cGFzcw==",
    "unsigned-token": lambda: "Bearer " + assertion(algorithm="none", secret=None),
    "wrong-secret": lambda: signed(secret="0" * 64),
    "wrong-key-id": lambda: signed(headers={"kid": "active"}, secret=PREVIOUS),
    "expired": lambda: "Bearer " + assertion(claims={"sub": OWNER.subject, "iat": 1, "exp": 60}),
    "wrong-audience": lambda: "Bearer " + assertion(claims={"sub": OWNER.subject, "aud": "other"}),
    "wrong-issuer": lambda: "Bearer " + assertion(claims={"sub": OWNER.subject, "iss": "another-issuer"}),
    "malformed-bearer": lambda: "Bearer not-a-signed-assertion",
    "malformed-segments": lambda: "Bearer abc.def.ghi",
}


@pytest.mark.parametrize("credential", sorted(REFUSED))
def test_unauthenticated_and_wrongly_signed_v2_reads_are_refused_as_v1_refuses(app, v2_run_id, v1_run_id, credential):
    authorization = REFUSED[credential]()
    v2 = envelope(exchange(app, "GET", "/modeling/v2/runs/" + v2_run_id, authorization))
    v1 = envelope(exchange(app, "GET", "/modeling/v1/runs/" + v1_run_id, authorization))
    assert v2 == v1 == (401, {"code": "unauthorized", "retryable": False})
    assert envelope(exchange(app, "GET", "/modeling/v2/models", authorization)) == v2


def test_saved_v2_run_returns_to_its_owner_with_each_output_context(app, run_root, v2_run_id):
    status, body = exchange(app, "GET", "/modeling/v2/runs/" + v2_run_id, signed())
    assert status == 200
    saved = FileRunStore(run_root / "v2", ModelRunV2).get(v2_run_id, OWNER)
    assert ModelRunV2.model_validate_json(body) == saved
    (output,) = json.loads(body)["outputs"]
    assert output["status"] == "verified"
    assert output["context"] == {**saved.outputs[0].context.model_dump(mode="json")}
    assert output["context"]["currency"] == "EUR" and output["context"]["scale"] == 6


def test_foreign_missing_malformed_and_v1_run_ids_are_the_same_not_found(app, v2_run_id, v1_run_id):
    expected = (404, {"code": "not_found", "retryable": False})
    reads = {
        "foreign owner": ("/modeling/v2/runs/" + v2_run_id, signed("another-owner")),
        "missing": ("/modeling/v2/runs/" + "0" * 32, signed()),
        "malformed": ("/modeling/v2/runs/not-a-run-id", signed()),
        "v1 run at the v2 reader": ("/modeling/v2/runs/" + v1_run_id, signed()),
        "v2 run at the v1 reader": ("/modeling/v1/runs/" + v2_run_id, signed()),
        "v2 run at the v1 output reader": ("/modeling/v1/runs/" + v2_run_id + "/outputs/total", signed()),
    }
    assert {name: envelope(exchange(app, "GET", *read)) for name, read in reads.items()} == dict.fromkeys(
        reads, expected
    )
    assert exchange(app, "GET", "/modeling/v1/runs/" + v1_run_id, signed())[0] == 200


def mounted_routes(app):
    (v2,) = (route.app for route in app.routes if route.path == "/modeling/v2")
    return {(route.path, frozenset(route.methods)) for route in v2.routes}


def test_v2_mount_exposes_only_signed_discovery_and_the_run_reader(app, v2_run_id):
    assert sorted(route.path for route in app.routes) == ["/modeling/v1", "/modeling/v2"]
    assert mounted_routes(app) == {("/models", frozenset({"GET"})), ("/runs/{run_id}", frozenset({"GET"}))}
    run = "/modeling/v2/runs/" + v2_run_id
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        for path in ("/modeling/v2/models", run):
            assert exchange(app, method, path, signed(), b"{}")[0] == 405, (method, path)
    for path in (
        "/modeling/v2/evaluations", "/modeling/v2/widgets.json", "/modeling/v2/apps.json",
        "/modeling/v2/widget-results", run + "/outputs/total", "/modeling/v2/docs",
        "/modeling/v2/openapi.json", "/modeling/v2/runs", "/modeling/v2/models/",
    ):
        for method in ("GET", "POST"):
            assert exchange(app, method, path, signed(), b"{}")[0] == 404, (method, path)


def v2_shaped_requests():
    snapshot = fixture_snapshot().model_dump(mode="json")
    assumptions = {"version": "1", "effective_date": "2026-12-03"}
    resolved = {
        "bundle_id": "test-bundle", "predecessors": [],
        "slice": {"entity_id": "test-entity", "listing_id": "TEST.DE", "grain": "fiscal_year",
                  "fiscal_period": "FY2025", "period_end": "2025-12-31", "cutoff": snapshot["cutoff"]},
    }
    house_verified = json.loads(json.dumps(snapshot))
    house_verified["tables"][0]["rows"][0].update(category="house_verified", capture=None)
    return {
        "resolved request": {"model_id": "issuer_fcf_yield", "method_version": "1",
                             "assumptions": assumptions, "resolved": resolved},
        "v2 snapshot": {"model_id": "issuer_fcf_yield", "method_version": "1",
                        "assumptions": assumptions, "inputs": snapshot},
        "house verified row": {"model_id": "issuer_fcf_yield", "method_version": "1",
                               "assumptions": assumptions, "inputs": house_verified},
    }


@pytest.mark.parametrize("shape", sorted(v2_shaped_requests()))
def test_no_route_accepts_a_v2_shaped_evaluation(app, shape):
    body = json.dumps(v2_shaped_requests()[shape]).encode()
    status, refusal = exchange(app, "POST", "/modeling/v1/evaluations", signed(), body)
    assert status == 422 and json.loads(refusal)["code"] == "invalid_request"
    assert exchange(app, "POST", "/modeling/v2/evaluations", signed(), body)[0] == 404


def test_v1_evaluation_of_the_v2_fixture_is_an_unsupported_method_and_saves_nothing(app, run_root, inputs):
    # A valid v1 request passes validation, so only method resolution can refuse it.
    body = evaluation_request(inputs=inputs).model_copy(
        update={"model_id": FIXTURE[0], "method_version": FIXTURE[1]}
    ).model_dump_json().encode()
    status, refusal = exchange(app, "POST", "/modeling/v1/evaluations", signed(), body)
    assert (status, json.loads(refusal)["code"]) == (422, "unsupported_method")
    assert list(run_root.iterdir()) == []


def test_v2_listing_names_only_v2_methods_from_a_registry_that_also_binds_a_v1_method():
    v1_model = installed_methods()[0].resolve("issuer_fcf_yield", "1")
    v2_model = installed_issuer_methods()[0].resolve(*FIXTURE)
    listing = v2_method_listing(ModelRegistry((v1_model, v2_model)))
    assert listing == {"models": [v2_model.describe().model_dump(mode="json")]}


def private(path):
    info = path.lstat()
    return stat.S_ISDIR(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o700 and info.st_uid == os.geteuid()


def test_start_leaves_v1_runs_untouched_and_the_first_v2_save_creates_a_private_directory(start, run_root):
    v1_file = run_root / ("a" * 32 + ".json")
    v1_file.write_bytes(b"{}")
    app = start(run_root)
    assert [entry.name for entry in run_root.iterdir()] == [v1_file.name]
    assert envelope(exchange(app, "GET", "/modeling/v2/runs/" + "0" * 32, signed()))[0] == 404
    run_id = FileRunStore(run_root / "v2", ModelRunV2).save(fixture_run(owner_id=OWNER.subject), OWNER)
    assert private(run_root / "v2")
    # A restart validates the directory the save created and reopens the run from it.
    restarted = start(run_root)
    assert exchange(restarted, "GET", "/modeling/v2/runs/" + run_id, signed())[0] == 200
    assert v1_file.read_bytes() == b"{}"


def test_start_on_a_missing_run_root_creates_nothing(start, tmp_path):
    root = tmp_path / "absent" / "runs"
    app = start(root)
    assert not (tmp_path / "absent").exists()
    assert exchange(app, "GET", "/modeling/v2/runs/" + "0" * 32, signed())[0] == 404


@pytest.mark.parametrize(
    ("unsafe", "refusal"),
    [
        ("symlink", OSError), ("file", NotADirectoryError),
        ("group-writable", PermissionError), ("other-readable", PermissionError),
    ],
)
def test_application_start_refuses_an_unsafe_v2_run_directory(start, run_root, tmp_path, unsafe, refusal):
    target = run_root / "v2"
    if unsafe == "symlink":
        # A private directory elsewhere still must not be reached through a link.
        (tmp_path / "elsewhere").mkdir(mode=0o700)
        target.symlink_to(tmp_path / "elsewhere")
    elif unsafe == "file":
        target.write_bytes(b"")
    else:
        target.mkdir(mode=0o700)
        target.chmod(0o770 if unsafe == "group-writable" else 0o704)
    with pytest.raises(refusal):
        start(run_root)
    if unsafe == "symlink":
        assert not any((tmp_path / "elsewhere").iterdir())
