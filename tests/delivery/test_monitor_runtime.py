"""Verify monitor discovery from staged files without loading the checkout's service."""

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from qopenbb_ci import monitor_documents
from qopenbb_ci.build_model_image import stage_modeling
from qopenbb_ci.runtime_inputs import RUNTIME_FILES
from test_data_image import build_module

ROOT = Path(__file__).resolve().parents[2]
BUNDLE = "contracts/consumers/monitor-v1.json"
GUIDE = "docs/market-monitor-methods.md"
CALENDAR = "services/data-api/qopenbb_data/modeling/monitor/calendars.json"

PROBE = """
import asyncio, json, os, sys, time
from pathlib import Path
import jwt

sys.path.insert(0, str(Path("services/data-api").resolve()))
from qopenbb_data.modeling.service import bootstrap
assert Path(bootstrap.__file__).resolve().is_relative_to(Path.cwd())
os.environ.update(QFM_IDENTITY_CURRENT_KID="probe", QFM_IDENTITY_CURRENT_SECRET="x"*40,
                  QOPENBB_MODEL_RUN_DIR="state", QOPENBB_MODEL_DATA_ORIGIN="http://data-api:6900")
now = int(time.time())
token = jwt.encode({"iss":"qopenbb-workspace", "aud":"qfm", "sub":"probe", "iat":now, "exp":now+30},
                   "x"*40, headers={"kid":"probe", "typ":"qfm-identity"})
scope = {"type":"http", "method":"GET", "path":"/modeling/v1/monitor/v1/capabilities",
         "headers":[(b"authorization", b"Bearer " + token.encode())], "query_string":b"", "root_path":""}
events = []
async def receive():
    return {"type":"http.request", "body":b""}
async def send(event):
    events.append(event)
asyncio.run(bootstrap.create_app()(scope, receive, send))
print(json.dumps([events[0]["status"], json.loads(events[-1]["body"])]))
"""


def probe(stage):
    result = subprocess.run([sys.executable, "-I", "-B", "-c", PROBE], cwd=stage,
                            text=True, capture_output=True, timeout=20)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_staged_discovery_matches_setup_and_refuses_changed_method(tmp_path, monkeypatch):
    stage_modeling(ROOT, tmp_path)
    monkeypatch.syspath_prepend(str(ROOT / "deploy/setup"))
    from provision_monitor import PINS

    status, payload = probe(tmp_path)
    assert status == 200
    assert payload == {**PINS, "operations": ["resolve", "evaluate", "export"]}
    bundle = json.loads((tmp_path / BUNDLE).read_bytes())
    bundle["guide"] += "\n"
    (tmp_path / BUNDLE).write_text(json.dumps(bundle))
    assert probe(tmp_path)[0] == 503


def test_modeling_image_places_consumer_in_discovery_path(monkeypatch, tmp_path):
    inputs = stage_modeling(ROOT, tmp_path)
    assert BUNDLE in inputs and BUNDLE not in RUNTIME_FILES
    assert GUIDE not in inputs
    assert monitor_documents.publish((ROOT / GUIDE).read_bytes(), tmp_path / BUNDLE, write=False)
    monkeypatch.setitem(sys.modules, "qopenbb.data_api", build_module(monkeypatch, "data_api"))
    module = build_module(monkeypatch, "modeling")
    context = SimpleNamespace(directory=str, file=str)
    image = module.modeling_image(context, "base", inputs)
    assert ("with_file", ("/app/" + BUNDLE, BUNDLE), {}) in image.calls


@pytest.fixture
def source(tmp_path):
    root = tmp_path / "source"
    stage_modeling(ROOT, root)
    (root / GUIDE).parent.mkdir()
    (root / GUIDE).write_bytes((ROOT / GUIDE).read_bytes())
    return root


@pytest.mark.parametrize("missing", [BUNDLE, CALENDAR])
def test_modeling_stage_requires_monitor_inputs(tmp_path, source, missing):
    (source / missing).unlink()
    with pytest.raises(FileNotFoundError) as error:
        stage_modeling(source, tmp_path / "stage")
    assert Path(error.value.filename) == source / missing


@pytest.mark.parametrize("changed", [GUIDE, BUNDLE])
def test_modeling_stage_rejects_stale_method(tmp_path, source, changed):
    if changed == GUIDE:
        with (source / GUIDE).open("ab") as stream:
            stream.write(b"\n")
    else:
        bundle = json.loads((source / BUNDLE).read_bytes())
        bundle["guide_sha256"] = "0" * 64
        (source / BUNDLE).write_text(json.dumps(bundle))
    with pytest.raises(ValueError, match="monitor"):
        stage_modeling(source, tmp_path / "stage")
