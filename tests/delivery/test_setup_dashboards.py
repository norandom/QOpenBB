"""Verify that installing the released catalogs preserves the authored dashboard data."""

from collections import Counter
from copy import deepcopy
import importlib
import json
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
CONNECTION = {"id": "local-data", "url": "http://127.0.0.1:23003/data", "name": "QOpenBB Data"}


def read(name):
    return json.loads((ROOT / "contracts" / name).read_text(encoding="utf-8"))


def bundled():
    data = read("widgets.json")
    gallery = read("gallery/catalog.json")
    for app in read("apps.json"):
        yield app, data, CONNECTION
    for app in gallery["apps"]:
        yield app, gallery["widgets"], CONNECTION
    for app in read("modeling/v1/apps.json"):
        yield app, read("modeling/v1/widgets.json"), {**CONNECTION, "id": "modeling"}


def test_seed_preserves_authored_widgets_and_layouts(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "deploy/setup"))
    render = importlib.import_module("provision_render")
    for app, catalog, source in bundled():
        original = deepcopy(app)
        data = render.make_dashboard(app, "dashboard", catalog, source, "root")["data"]
        widgets = {widget["id"]: widget for widget in data["widgets"]}
        assert list(data["gridLayout"]) == list(app["tabs"])
        for tab, definition in app["tabs"].items():
            installed = [widgets[slot["i"]] for slot in data["gridLayout"][tab]]
            installed = [w for w in installed if w["widgetId"] != "navigation_bar"]
            authored = [w for w in definition["layout"] if w["i"] != "navigation_bar"]
            assert Counter(w["widgetId"] for w in installed) == Counter(w["i"] for w in authored)
            for widget, layout in zip(installed, authored, strict=True):
                assert widget["widgetId"] == layout["i"] and widget["innerTab"] == tab
                state = layout.get("state", {})
                if "chartModel" in state:
                    assert any(isinstance(obj, dict) and obj.get("chartModel") == state["chartModel"]
                               for obj in widget["storage"].values())
                if widget["widgetId"] == "research_story":
                    assert widget["storage"]["researchStory"] == state["storage"]["researchStory"]
                if widget["widgetId"] == "qopenbb_saved_model_output":
                    assert widget["endpoint"]["url"] == "/modeling/v1/widget-results"
                    assert not widget.get("sourceId")
        assert app == original


def test_setup_preserves_edits_and_deletions_when_a_new_app_arrives(monkeypatch):
    pytest.importorskip("fcntl", reason="The provisioning helper executes in a Linux container")
    monkeypatch.syspath_prepend(str(ROOT / "deploy/setup"))
    seed = importlib.import_module("provision")
    rows = {}
    def sync(path, *, data=None, token=None):
        if data is None:
            return {"owned": deepcopy(rows)}
        rows.update({key: {"content": item} for key, item in data["items"].items()})
    monkeypatch.setattr(seed, "request", sync)
    apps = list(bundled())
    assert seed.save_apps("session", "owner", apps[:2], set()) == 2
    edited, deleted = [seed.seed_id("owner", "app/" + app[0]["name"]) for app in apps[:2]]
    rows[edited]["content"]["data"]["name"] = "My saved research"
    del rows[deleted]
    parent = rows[seed.seed_id("owner", "root")]["content"]
    parent["children"].remove(deleted)
    previously_seeded = {app[0]["name"] for app in apps[:2]}
    assert seed.save_apps("session", "owner", apps, previously_seeded) == len(apps) - 2
    assert rows[edited]["content"]["data"]["name"] == "My saved research"
    assert deleted not in rows
    before = deepcopy(rows)
    assert seed.save_apps("session", "owner", apps, {app[0]["name"] for app in apps}) == 0
    assert rows == before


def test_full_install_uses_named_storage_and_honors_image_override(tmp_path):
    import os
    import shutil
    import subprocess

    if not shutil.which("docker"):
        pytest.skip("Requires the Docker Compose CLI")
    env = {key: os.environ[key] for key in ("PATH", "HOME", "USERPROFILE", "SYSTEMROOT") if key in os.environ}
    env.update(FMP_API_KEY="fixture", FRED_API_KEY="fixture", WORKSPACE_HOST_PORT="23789",
               QFM_IDENTITY_CURRENT_KID="setup-test", QFM_IDENTITY_CURRENT_SECRET="fixture",
               QOPENBB_SETUP_MODELING_IMAGE="modeling:from-checkout")
    dotenv = tmp_path / "empty.env"
    dotenv.touch()
    command = ["docker", "compose", "--env-file", str(dotenv), "-f", "compose.yaml",
               "-f", "deploy/setup/compose.full.yaml", "config", "--format", "json"]
    def services():
        return json.loads(subprocess.check_output(command, env=env, cwd=ROOT))["services"]
    installed = services()
    assert installed["workspace"]["environment"]["PUBLIC_URL"] == "http://127.0.0.1:23789"
    assert installed["workspace"]["image"].endswith(":latest")
    assert installed["data-api"]["image"].endswith(":latest")
    assert installed["modeling"]["image"] == env["QOPENBB_SETUP_MODELING_IMAGE"]
    assert installed["modeling"]["volumes"][0]["type"] == "volume"
    assert any(v["target"] == "/opt/qopenbb-setup" and v["read_only"] for v in installed["workspace"]["volumes"])
    env.update(MODELING_IMAGE="modeling:owner-pin", QOPENBB_MODELING_STORAGE="./data/modeling")
    model = services()["modeling"]
    assert model["image"] == "modeling:owner-pin"
    assert model["volumes"][0]["type"] == "bind"


@pytest.mark.parametrize("migrate_only", [True, False])
def test_origin_change_preserves_dashboard_edits_and_retries_after_interruption(tmp_path, monkeypatch, migrate_only):
    pytest.importorskip("fcntl")
    monkeypatch.syspath_prepend(str(ROOT / "deploy/setup"))
    seed = importlib.import_module("provision")
    old, new = "https://old.example", "http://local.example:23003"
    source = {"id": seed.seed_id("owner", "data-source"), "name": "My data", "url": old + "/data"}
    app, catalog, _ = next(bundled())
    dashboard = seed.make_dashboard(app, "saved", catalog, source, "root")
    widgets = dashboard["data"]["widgets"]
    assert all(widget["widgetId"] in catalog or widget["widgetId"] == "navigation_bar" for widget in widgets)
    dashboard["data"]["name"] = "My customized starter"
    widgets.extend([{"endpoint": {"url": old + "/database/custom"}},
                    {"endpoint": {"url": "/modeling/v1/widget-results"}}])
    original = deepcopy(dashboard)
    rows = {"saved": {"content": dashboard}, "root": {"content": {"children": ["saved"]}}}
    writes = []
    expected_target = new

    monkeypatch.setenv("PUBLIC_URL", new)
    receipt = tmp_path / "state" / "qopenbb-apps-seeded-v1.json"
    receipt.parent.mkdir()
    previous = {"owner": "owner", "apps": [app["name"], "Model"], "count": 2,
                "fingerprint": {"origin": old}}
    receipt.write_text(json.dumps(previous))
    (tmp_path / "secrets.env").touch()
    monkeypatch.setattr(seed, "login", lambda settings: ("owner", "session"))
    catalogs = {"/data/apps.json": [app], "/modeling/v1/models": {"models": ["example"]},
                "/data/widgets.json": catalog, "/modeling/v1/apps.json": [{"name": "Model"}],
                "/modeling/v1/widgets.json": {"qopenbb_saved_model_output": {}}}

    def api(path, *, token=None, data=None):
        if path in catalogs:
            return catalogs[path]
        if path == seed.SOURCES:
            return [deepcopy(source)]
        if path == seed.DASHBOARDS + "/owned":
            return {"owned": deepcopy(rows)}
        assert json.loads(receipt.read_text()).get("pendingOrigin") == expected_target
        writes.append(path)
        if path == seed.SOURCES + "/" + source["id"]:
            source.update(data)
        elif path == seed.DASHBOARDS:
            if writes.count(path) == 1:
                raise seed.ProvisionError("interrupted dashboard write")
            assert list(data["items"]) == ["saved"]
            rows["saved"]["content"] = deepcopy(data["items"]["saved"])
        else:
            pytest.fail(path)

    monkeypatch.setattr(seed, "request", api)
    with pytest.raises(seed.ProvisionError, match="interrupted"):
        seed.provision(tmp_path, migrate_only=migrate_only)
    assert json.loads(receipt.read_text()) == {**previous, "pendingOrigin": new}
    assert source["url"] == new + "/data"
    assert rows["saved"]["content"] == original
    for different_target in (old, "https://other.example"):
        monkeypatch.setenv("PUBLIC_URL", different_target)
        for retry_mode in (True, False):
            with pytest.raises(seed.ProvisionError, match=f"Set PUBLIC_URL to {new}"):
                seed.provision(tmp_path, migrate_only=retry_mode)
        assert json.loads(receipt.read_text()) == {**previous, "pendingOrigin": new}
    monkeypatch.setenv("PUBLIC_URL", new)
    seed.provision(tmp_path, migrate_only=migrate_only)
    completed = json.loads(receipt.read_text())
    assert completed["fingerprint"]["origin"] == new and "pendingOrigin" not in completed
    if migrate_only:
        previous["fingerprint"]["origin"] = new
        assert completed == previous
    expected = json.loads(json.dumps(original).replace(old + "/data/", new + "/data/"))
    assert expected != original and rows["saved"]["content"] == expected
    seed.provision(tmp_path, migrate_only=True)
    assert writes == [seed.SOURCES + "/" + source["id"], seed.DASHBOARDS, seed.DASHBOARDS]
    expected_target = old
    monkeypatch.setenv("PUBLIC_URL", old)
    seed.provision(tmp_path, migrate_only=True)
    assert source["url"] == old + "/data"
    assert rows["saved"]["content"] == original
    assert json.loads(receipt.read_text())["fingerprint"]["origin"] == old


def test_origin_change_leaves_custom_header_connections_for_manual_migration(tmp_path, monkeypatch):
    pytest.importorskip("fcntl")
    monkeypatch.syspath_prepend(str(ROOT / "deploy/setup"))
    seed = importlib.import_module("provision")
    old, new = "https://old.example", "http://local.example:23003"
    source = {"id": seed.seed_id("owner", "data-source"), "url": old + "/data",
              "endpointHeaders": [{"key": "X-Custom", "value": "fixture"}]}

    def api(path, *, token):
        return [source] if path == seed.SOURCES else {"owned": {}}

    monkeypatch.setattr(seed, "request", api)
    with pytest.raises(seed.ProvisionError, match="customized QOpenBB data connection"):
        seed.migrate_origin("session", tmp_path / "receipt.json", {"owner": "owner", "fingerprint": {"origin": old}}, new)


def test_migrate_only_updates_receipt_after_success_and_skips_login_when_current(tmp_path, monkeypatch):
    pytest.importorskip("fcntl")
    monkeypatch.syspath_prepend(str(ROOT / "deploy/setup"))
    seed = importlib.import_module("provision")
    old, new = "https://old.example", "http://local.example:23003"
    monkeypatch.setenv("PUBLIC_URL", new)
    monkeypatch.setattr(seed, "request", lambda *a, **kw: pytest.fail("unexpected catalog or login request"))
    receipt = tmp_path / "state" / "qopenbb-apps-seeded-v1.json"
    receipt.parent.mkdir()
    seed.provision(tmp_path, migrate_only=True)
    assert not receipt.exists()

    previous = {"owner": "owner", "apps": ["edited", "removed"], "count": 2,
                "fingerprint": {"origin": old, "identities": {"DATA_IMAGE": "old-image"}}}
    receipt.write_text(json.dumps(previous))
    monkeypatch.setattr(seed, "bootstrap_values", lambda directory: {})
    monkeypatch.setattr(seed, "login", lambda settings: ("other-owner", "session"))
    with pytest.raises(seed.ProvisionError, match="owns the seeded Apps"):
        seed.provision(tmp_path, migrate_only=True)
    assert json.loads(receipt.read_text()) == previous

    monkeypatch.setattr(seed, "login", lambda settings: ("owner", "session"))
    monkeypatch.setattr(seed, "request", lambda path, **kw: [] if path == seed.SOURCES else {"owned": {}})
    seed.provision(tmp_path, migrate_only=True)
    previous["fingerprint"]["origin"] = new
    assert json.loads(receipt.read_text()) == previous
    monkeypatch.setattr(seed, "login", lambda *_: pytest.fail("unchanged origin logged in"))
    seed.provision(tmp_path, migrate_only=True)
