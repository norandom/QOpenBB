"""Simulate isolated image changes using real App definitions and dashboard serialization."""

from importlib import import_module
from io import BytesIO
import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

ROOT = Path(__file__).resolve().parents[2]
ORIGIN = "http://127.0.0.1:49152"
SYNC = "/api/pro/dash/sync"
DISCOVERY = "/modeling/v1/monitor/v1/capabilities"


@pytest.fixture
def workspace(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(ROOT / "deploy/setup"))
    monkeypatch.syspath_prepend(str(ROOT / "verification/market-monitor"))
    probe = import_module("candidate")
    render = import_module("provision_render")
    monkeypatch.setenv("PUBLIC_URL", ORIGIN)
    monkeypatch.setenv("OPENBB_ADMIN_EMAIL", "isolated@example.org")
    monkeypatch.setenv("OPENBB_ADMIN_PASSWORD", "private-password")
    apps = json.loads((ROOT / "contracts/apps.json").read_bytes())
    widgets = json.loads((ROOT / "contracts/widgets.json").read_bytes())
    pins = import_module("provision_monitor").PINS
    owner, root = str(uuid4()), str(uuid4())
    source = {"id": "private-source", "name": "local", "url": ORIGIN + "/data"}
    tree = {"index": root, "children": [], "isRoot": True, "isFolder": True}
    owned = {root: row(tree)}
    for app in apps:
        key = render.seed_id(owner, "app/" + app["name"])
        owned[key] = row(render.make_dashboard(app, key, widgets, source, root))
        tree["children"].append(key)
    responses = {
        "/api/pro/login": {"uuid": owner, "access_token": "private-token"},
        "/api/pro/logout": {"success": True},
        SYNC + "/owned": {"owned": owned}, SYNC: {},
        "/data/apps.json": apps, "/data/widgets.json": widgets,
        DISCOVERY: {**pins, "operations": ["resolve", "evaluate", "export"]},
        "/docs/market-monitor-methods.md": (ROOT / "docs/market-monitor-methods.md").read_bytes(),
    }
    calls = []
    monkeypatch.setattr(probe, "HTTPConnection", transport(calls, responses, owned), raising=False)
    checkpoint = tmp_path / "checkpoint.json"

    def run(phase, origin=ORIGIN):
        return probe.main([phase, origin, str(checkpoint)])

    return SimpleNamespace(run=run, apps=apps, widgets=widgets, tree=tree, owned=owned,
                           owner=owner, root=root, render=render, responses=responses,
                           checkpoint=checkpoint, calls=calls)


def row(content):
    return {"content": content, "creator": True, "is_shared": False}


def transport(calls, responses, owned):
    class Connection:
        def __init__(self, host, port, timeout):
            assert host == "127.0.0.1" and port == 49152

        def request(self, method, path, body, headers):
            calls.append(path)
            status = 200
            value = responses[path]
            if path == "/api/pro/logout":
                assert method == "POST" and headers["Authorization"] == "Bearer private-token"
            if path in (SYNC, SYNC + "/owned", DISCOVERY) and "Authorization" not in headers:
                status, value = 401, {}
            if path == SYNC and method == "POST" and status == 200:
                for key, content in json.loads(body)["items"].items():
                    owned[key] = row(content)
            self.response = BytesIO(value if isinstance(value, bytes) else json.dumps(value).encode())
            self.response.status = status

        def getresponse(self):
            return self.response

        def close(self):
            pass

    return Connection


def rollback(w):
    w.responses["/data/apps.json"] = [app for app in w.apps if app["name"] != "Market Monitor"]
    w.widgets.pop("qopenbb_market_monitor")


def test_edited_monitor_survives_rollback_without_private_output(workspace, capsys):
    w = workspace
    before = set(w.owned)
    assert w.run("candidate") == 0
    key, = set(w.owned) - before
    copy = w.owned[key]["content"]
    assert key in w.owned[w.root]["content"]["children"]
    view = copy["data"]["widgets"][0]["storage"]["monitor"]["view"]
    assert view["selected"] != "fred:DFII10"
    rollback(w)
    assert w.run("rollback") == 0
    assert w.calls.count(SYNC) == 1
    assert w.calls.count("/api/pro/logout") == 2
    out = capsys.readouterr()
    first, second = map(json.loads, out.out.splitlines())
    assert first["providerEvidence"] == second["providerEvidence"] == "open"
    assert first["ordinaryCheck"] == second["ordinaryCheck"] == "saved"
    assert first["discovery"] == 200 and first["anonymousDiscovery"] == 401
    assert first["copy"] == second["copy"] == json.loads(w.checkpoint.read_bytes())["copy"]
    for private in [w.owner, key, w.root, "fred:", "private-", "isolated@example.org"]:
        assert private not in out.out + out.err + w.checkpoint.read_text()


@pytest.mark.parametrize("damage", ["edit", "unlinked", "shared", "missing", "catalog"])
def test_rollback_rejects_lost_edits_or_access_drift(workspace, damage):
    w = workspace
    before = set(w.owned)
    assert w.run("candidate") == 0
    key, = set(w.owned) - before
    if damage != "catalog":
        rollback(w)
    if damage == "edit":
        w.owned[key]["content"]["data"]["widgets"][0]["storage"]["monitor"]["view"]["selected"] = "fred:DFII10"
    elif damage == "unlinked":
        w.owned[w.root]["content"]["children"].remove(key)
    elif damage == "shared":
        w.owned[key]["is_shared"] = True
    elif damage == "missing":
        del w.owned[key]
    assert w.run("rollback") == 1
    assert w.calls.count(SYNC) == 1


@pytest.mark.parametrize("path", [DISCOVERY, "/docs/market-monitor-methods.md"])
def test_discovery_mismatch_stops_before_save(workspace, path, capsys):
    w = workspace
    w.responses[path] = b"private-error"
    assert w.run("candidate") == 1
    assert SYNC not in w.calls and not w.checkpoint.exists()
    assert w.calls[-1] == "/api/pro/logout"
    assert "private-error" not in capsys.readouterr().err


def test_base_pair_requires_working_ordinary_apps(workspace):
    w = workspace
    key = w.render.seed_id(w.owner, "app/Market Monitor")
    del w.owned[key]
    w.tree["children"].remove(key)
    del w.responses[DISCOVERY]
    assert w.run("base") == 0
    del w.owned[w.render.seed_id(w.owner, "app/FRED")]
    assert w.run("base") == 1
    assert SYNC not in w.calls


@pytest.mark.parametrize("origin", ["http://127.0.0.1:23003", "https://example.org", ORIGIN + "/"])
def test_rejects_non_disposable_targets(workspace, monkeypatch, origin):
    monkeypatch.setenv("PUBLIC_URL", origin)
    assert workspace.run("candidate", origin) == 1
    assert workspace.run("candidate") == 1
    assert not workspace.calls


def test_unseeded_base_translates_both_installed_apps(workspace, capsys):
    w = workspace
    w.owned.clear()
    del w.responses[DISCOVERY]
    assert w.run("base") == 0
    assert json.loads(capsys.readouterr().out)["ordinaryCheck"] == "catalog"
    w.widgets.clear()
    assert w.run("base") == 1
    assert SYNC not in w.calls and DISCOVERY not in w.calls


def test_reuse_cannot_overwrite_saved_evidence(workspace):
    w = workspace
    assert w.run("candidate") == 0
    before = w.checkpoint.read_bytes()
    assert w.run("candidate") == 1
    assert w.checkpoint.read_bytes() == before and w.calls.count(SYNC) == 1
