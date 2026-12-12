"""Exercise setup against the released catalogs and a disposable Workspace transport."""

from copy import deepcopy
from importlib import import_module
from io import BytesIO
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
CAPABILITIES = "/modeling/v1/monitor/v1/capabilities"
GUIDE = "/docs/market-monitor-methods.md"
OWNER = "2209dc09-d121-43fc-9dc8-5ecc8e14fdf2"
NAME = "Market Monitor"


def contract(path):
    return json.loads((ROOT / "contracts" / path).read_bytes())


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "deploy/setup"))
    setup = import_module("provision")
    monkeypatch.setenv("PUBLIC_URL", "http://localhost")
    for label in ("DATA_IMAGE", "MODEL_IMAGE", "WORKSPACE_CONTAINER", "MODEL_CONTAINER"):
        monkeypatch.setenv(f"QOPENBB_SETUP_{label}", "unchanged")
    (tmp_path / "secrets.env").write_text("OPENBB_ADMIN_EMAIL=admin@example.org\nOPENBB_ADMIN_PASSWORD=test\n")
    receipt = tmp_path / "state/qopenbb-apps-seeded-v1.json"
    receipt.parent.mkdir()
    bundle = contract("consumers/monitor-v1.json")
    pins = {k: bundle[k] for k in ("schema_version", "schemas_sha256", "guide_sha256")}
    responses = {
        "/api/pro/login": {"uuid": OWNER, "access_token": "session"},
        "/data/apps.json": [app for app in contract("apps.json") if app["name"] in (NAME, "FRED")],
        "/data/widgets.json": contract("widgets.json"),
        "/modeling/v1/models": {"models": ["example"]},
        "/modeling/v1/apps.json": contract("modeling/v1/apps.json")[:1],
        "/modeling/v1/widgets.json": contract("modeling/v1/widgets.json"),
        setup.SOURCES: [{"id": "local-data", "name": "Data", "url": "http://localhost/data"}],
        CAPABILITIES: {**pins, "operations": ["evaluate", "export", "resolve"]},
        GUIDE: (ROOT / "docs/market-monitor-methods.md").read_bytes(),
    }
    owned, calls, writes = {}, [], []
    responses[setup.DASHBOARDS + "/owned"] = {"owned": owned}
    monkeypatch.setattr(setup, "HTTPConnection", transport(setup, responses, owned, calls, writes))

    def run():
        setup.provision(tmp_path)
        return json.loads(receipt.read_bytes())

    return SimpleNamespace(run=run, responses=responses, owned=owned, calls=calls, writes=writes,
                           pins=pins, monitor_id=setup.seed_id(OWNER, "app/" + NAME))


def transport(setup, responses, owned, calls, writes):
    class Connection:
        def __init__(self, host, port, timeout):
            assert host == "127.0.0.1"

        def request(self, method, path, body, headers):
            calls.append(path)
            if path == CAPABILITIES:
                assert method == "GET" and headers["Authorization"] == "Bearer session"
            if path == setup.DASHBOARDS:
                items = json.loads(body)["items"]
                writes.append(list(items))
                owned.update({key: {"content": item} for key, item in items.items()})
                responses[path] = {}
            payload = responses[path]
            self.response = BytesIO(payload if isinstance(payload, bytes) else json.dumps(payload).encode())
            self.response.status = 503 if payload is None else 200

        def getresponse(self):
            return self.response

        def close(self):
            self.response.close()

    return Connection


@pytest.mark.parametrize("mismatch", [
    {"schema_version": "monitor-v2"}, {"schemas_sha256": "a" * 64}, {"guide_sha256": "b" * 64},
    {"operations": ["resolve", "evaluate"]}, {"operations": ["evaluate", "resolve", "evaluate"]},
    {"operations": ["evaluate", "resolve", {}]}, {"extra": True}, None, b"not-json", [],
])
def test_incompatible_monitor_skipped_and_retried(workspace, mismatch):
    w = workspace
    valid = w.responses[CAPABILITIES]
    w.responses[CAPABILITIES] = {**valid, **mismatch} if isinstance(mismatch, dict) else mismatch
    before = w.run()
    model = w.responses["/modeling/v1/apps.json"][0]["name"]
    assert before["apps"] == sorted(["FRED", model])
    assert w.monitor_id not in w.owned
    assert w.run() == before and w.calls.count(CAPABILITIES) == 2
    w.responses[CAPABILITIES] = valid
    after = w.run()
    assert after["apps"] == sorted([NAME, "FRED", model])
    assert w.pins.items() <= after["fingerprint"]["monitor"].items()
    assert w.owned[w.monitor_id]["content"]["data"]["currentTab"] == "01-macro"
    assert w.run() == after and w.calls.count(CAPABILITIES) == 4
    assert w.calls.count("/modeling/v1/models") == 2 and w.calls.count(GUIDE) == 2
    assert len(w.writes) == 2 and w.monitor_id in w.writes[-1]


@pytest.mark.parametrize("bad_guide", [None, b"stale"])
def test_served_guide_and_recovery_preserve_edits_and_deletions(workspace, bad_guide):
    w = workspace
    guide = w.responses[GUIDE]
    w.responses[GUIDE] = bad_guide
    assert NAME not in w.run()["apps"]
    w.responses[GUIDE] = guide
    installed = w.run()
    data = w.owned[w.monitor_id]["content"]["data"]
    data["widgets"][0]["storage"]["monitor"]["view"]["members"].reverse()
    data["name"] = "My lists"
    original = deepcopy(w.owned)
    w.responses[GUIDE] = bad_guide
    assert w.run()["fingerprint"] != installed["fingerprint"]
    w.responses[GUIDE] = guide
    assert w.run() == installed and w.owned == original
    del w.owned[w.monitor_id]
    w.responses[CAPABILITIES] = None
    assert NAME in w.run()["apps"]
    w.responses[CAPABILITIES] = {**w.pins, "operations": ["resolve", "evaluate", "export"]}
    assert w.run() == installed
    assert w.monitor_id not in w.owned and len(w.writes) == 2
