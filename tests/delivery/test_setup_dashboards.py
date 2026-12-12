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
                if widget["widgetId"] == "qopenbb_saved_model_output":
                    assert widget["endpoint"]["url"] == "/modeling/v1/widget-results"
                    assert not widget.get("sourceId")
        assert app == original


def test_fred_tabs_keep_their_own_series_and_comparison_view(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "deploy/setup"))
    render = importlib.import_module("provision_render")
    app, catalog, source = next(row for row in bundled() if row[0]["name"] == "FRED")
    seeded = render.make_dashboard(app, "fred", catalog, source, "root")["data"]
    chart, table = [widget for widget in seeded["widgets"] if widget["widgetId"] == "economy_fred_series_fred_obb"]
    assert chart["innerTab"] == "ReleaseTables" and table["innerTab"] == "Search"
    assert chart["storage"]["params"]["symbol"] == "RSAFS"
    assert chart["paramGroups"] == {"symbol": seeded["groups"][0]["id"]}
    assert chart["storage"]["showSourceTable"] and chart["storage"]["chartView"]["enabled"]
    assert table["storage"]["params"]["symbol"] == "RPI,PCE"
    assert not table.get("paramGroups") and not table["storage"]["chartView"]["enabled"]
    for slot in seeded["gridLayout"].values():
        assert slot[0]["y"] == 0 and slot[1]["y"] == 2


@pytest.mark.parametrize("legacy_layout", [
    "profile_first", "income_first", "browser_serialized", "table_only", "custom_geometry", "custom_symbol", "custom_title",
])
def test_upgrade_starter_issuer_context(monkeypatch, legacy_layout):
    from qopenbb_ci.catalog import starter
    from qopenbb_ci.catalog_charts import chart_defaults

    monkeypatch.syspath_prepend(str(ROOT / "deploy/setup"))
    render = importlib.import_module("provision_render")
    migrate = importlib.import_module("provision_starter")
    inventory = read("datasets.json")
    mapping = read("catalog-report.json")["mapping"]
    app = starter(inventory, mapping)
    dashboard_id = render.seed_id("owner", "app/" + app["name"])
    catalog = read("widgets.json")
    desired = render.make_dashboard(app, dashboard_id, catalog, CONNECTION, "root")["data"]
    ids = {item["dataset"]: item["widget"] for item in mapping}
    old_layout = [
        {"i": ids[row["id"]], "x": 0, "y": index * 15, "w": 40, "h": 15,
         "state": {"params": row["parameters"], **chart_defaults(ids[row["id"]])}}
        for index, row in enumerate(inventory["datasets"])
    ]
    if legacy_layout in {"income_first", "browser_serialized"}:
        profile, income, *_ = old_layout
        profile["y"], income["y"] = income["y"], profile["y"]
    if legacy_layout == "table_only":
        for slot in old_layout:
            slot["state"] = {"params": slot["state"]["params"]}
    old_app = {"name": app["name"], "tabs": {"Data": {"id": "Data", "name": "Data", "layout": old_layout}}}
    saved = render.make_dashboard(old_app, dashboard_id, catalog, CONNECTION, "root")
    data = saved["data"]
    profile_widget = next(widget for widget in data["widgets"] if widget["widgetId"] == ids["company-profile"])
    custom_order = {"default": [{"colId": "stock_exchange", "width": 151}]}
    profile_widget["data"]["table"]["columnState"] = custom_order
    if legacy_layout == "custom_geometry":
        data["gridLayout"]["Data"][-1]["h"] += 1
    if legacy_layout == "custom_symbol":
        profile_widget["storage"]["params"]["symbol"] = "NVDA"
    if legacy_layout == "custom_title":
        data["name"] = "Analyst's Starter"
    if legacy_layout == "browser_serialized":
        data["numberOfChanges"] = 13
        cash = next(widget for widget in data["widgets"] if widget["widgetId"] == ids["annual-cash-flow"])
        cash["storage"]["params"]["unused"] = None
        cash["storage"]["companySelection"] = {"symbol": "MSFT", "name": "Microsoft Corp."}
        cash["storage"]["chartView"]["chartType"] = "line"
    before = deepcopy(saved)

    overview = app["tabs"]["Data"]["layout"]
    assert [slot["i"] for slot in overview] == [ids[key] for key in (
        "annual-income", "company-profile", "company-peers", "annual-cash-flow", "annual-balance-sheet",
    )]
    assert [(slot["x"], slot["y"], slot["w"], slot["h"]) for slot in overview[1:3]] == [
        (0, 14, 24, 8), (24, 14, 16, 8),
    ]
    assert overview[3]["y"] == 22
    assert all(slot["state"]["params"]["symbol"] == "AAPL" for slot in overview)
    assert all(slot["state"]["params"] == {"symbol": "AAPL", "period": "annual", "limit": 3, "provider": "fmp"}
               for slot in (overview[0], *overview[3:]))
    if legacy_layout.startswith("custom_"):
        assert not migrate.upgrade_starter_layout(app, dashboard_id, saved)
        assert saved == before
    else:
        if legacy_layout == "table_only":
            seed = importlib.import_module("provision")
            owned = {dashboard_id: {"content": deepcopy(saved)}}

            def sync(path, *, token, data=None):
                if path == seed.DASHBOARDS + "/owned":
                    return {"owned": deepcopy(owned)}
                assert path == seed.DASHBOARDS
                for key, content in data["items"].items():
                    owned[key] = {"content": content}

            monkeypatch.setattr(seed, "request", sync)
            assert seed.save_apps("session", "owner", [(app, catalog, CONNECTION)], {app["name"]}, upgrade_charts=True) == 0
            data = owned[dashboard_id]["content"]["data"]
            saved = owned[dashboard_id]["content"]
            inherited = [widget for widget in data["widgets"] if widget["storage"].get("showSourceTable")]
            assert len(inherited) == 6
            assert all(widget["storage"]["chartView"]["enabled"] for widget in inherited)
        else:
            assert migrate.upgrade_starter_layout(app, dashboard_id, saved)
        assert {slot["i"] for slots in data["gridLayout"].values() for slot in slots} == {
            *(widget["id"] for widget in before["data"]["widgets"]), render.seed_id(dashboard_id, "navigation"),
        }
        assert data["groups"] == desired["groups"]
        assert profile_widget["data"]["table"]["columnState"] == custom_order
        if legacy_layout == "browser_serialized":
            assert cash["storage"]["chartView"]["chartType"] == "line"
            assert "companySelection" not in cash["storage"]
            assert data["numberOfChanges"] == 13
        assert {widget["innerTab"] for widget in data["widgets"]} == set(app["tabs"])
        assert set(data["gridLayout"]) == set(app["tabs"])
        for tab in app["tabs"].values():
            widgets = {widget["id"]: widget for widget in data["widgets"]}
            slots = data["gridLayout"][tab["id"]]
            assert widgets[slots[0]["i"]]["widgetId"] == "navigation_bar"
            for slot, expected in zip(slots[1:], tab["layout"], strict=True):
                widget = widgets[slot["i"]]
                assert widget["innerTab"] == tab["id"] and widget["widgetId"] == expected["i"]
                assert all(slot[key] == expected[key] for key in ("x", "y", "w", "h"))
                assert widget["storage"]["params"] | expected["state"]["params"] == widget["storage"]["params"]
        migrated = deepcopy(saved)
        assert not migrate.upgrade_starter_layout(app, dashboard_id, saved)
        assert saved == migrated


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


@pytest.mark.parametrize("condition", ["untouched", "stale_link", "renamed", "repurposed"])
def test_install_retires_only_the_seeded_story_and_cleans_its_folder(tmp_path, monkeypatch, condition):
    pytest.importorskip("fcntl")
    monkeypatch.syspath_prepend(str(ROOT / "deploy/setup"))
    seed = importlib.import_module("provision")
    owner, origin = "owner", "http://local.example:23003"
    retired = seed.seed_id(owner, "app/" + seed.RETIRED_APP)
    custom = {"data": {"name": seed.RETIRED_APP, "widgets": [{"widgetId": "research_story"}]}}
    rows = {"folder": {"content": {"isFolder": True, "children": ["user-dashboard", retired]}},
            "user-dashboard": {"content": custom}}
    if condition != "stale_link":
        historical = read("consumers/research-stories/story.v1.json")["catalog"]
        instance = seed.seed_id(retired, "Research/0/research_story")
        row = {"isFolder": False, "data": {
            "name": "Renamed seeded app" if condition == "renamed" else seed.RETIRED_APP,
            "numberOfChanges": 0, "type": "template", "currentTab": "Research",
            "widgets": [{"id": instance, "type": "research_story", "widgetId": "research_story",
                         "storage": {"researchStory": historical["default_state"]}}],
            "gridLayout": {"Research": [
                {"i": instance, "x": 0, "y": 0, "w": 40, "h": 24, "minW": 8, "minH": 4}
            ]},
        }}
        if condition == "repurposed":
            row["data"]["widgets"][0]["storage"]["researchStory"]["selection"]["technology_symbol"] = "VGT"
        rows[retired] = {"content": row}
    original_rows = deepcopy(rows)
    monkeypatch.setenv("PUBLIC_URL", origin)
    for label in ("DATA_IMAGE", "MODEL_IMAGE", "WORKSPACE_CONTAINER", "MODEL_CONTAINER"):
        monkeypatch.setenv(f"QOPENBB_SETUP_{label}", "candidate")
    (tmp_path / "secrets.env").touch()
    receipt = tmp_path / "state" / "qopenbb-apps-seeded-v1.json"
    receipt.parent.mkdir()
    apps = ["Other Data App", "Model", seed.RETIRED_APP]
    previous = {"owner": owner, "apps": apps, "count": 3, "fingerprint": {"origin": origin}}
    receipt.write_text(json.dumps(previous))
    monkeypatch.setattr(seed, "login", lambda settings: (owner, "session"))
    responses = {
        "/data/apps.json": [{"name": "Other Data App"}, {"name": seed.RETIRED_APP}],
        "/data/widgets.json": {"other": {}},
        "/modeling/v1/models": {"models": ["example"]},
        "/modeling/v1/apps.json": [{"name": "Model"}],
        "/modeling/v1/widgets.json": {"qopenbb_saved_model_output": {}},
    }
    writes = []

    def api(path, *, token=None, data=None):
        if path in responses:
            return responses[path]
        if path == seed.DASHBOARDS + "/owned":
            return {"owned": deepcopy(rows)}
        assert path == seed.DASHBOARDS and token == "session"
        writes.append(data)
        if len(writes) == 1:
            return
        for key, item in data["items"].items():
            if item == "DELETE":
                del rows[key]
            else:
                rows[key] = {"content": item}

    monkeypatch.setattr(seed, "request", api)
    if condition in {"renamed", "repurposed"}:
        seed.provision(tmp_path)
        seed.provision(tmp_path)
        assert rows == original_rows and writes == []
        return
    with pytest.raises(seed.ProvisionError, match="did not remove"):
        seed.provision(tmp_path)
    assert json.loads(receipt.read_text()) == previous
    seed.provision(tmp_path)
    assert rows == {"folder": {"content": {"isFolder": True, "children": ["user-dashboard"]}},
                    "user-dashboard": {"content": custom}}
    assert json.loads(receipt.read_text())["apps"] == ["Model", "Other Data App"]
    seed.provision(tmp_path)
    assert len(writes) == 2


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
    command = ["docker", "compose", "--env-file", str(dotenv), "--env-file", "deploy/setup/defaults.env", "-f", "compose.yaml",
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


def test_chart_upgrade_preserves_each_analysts_inputs_visual_choices_and_missing_widgets(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "deploy/setup"))
    render = importlib.import_module("provision_render")
    app, catalog, source = next(bundled())
    original = deepcopy(app)
    for tab in original["tabs"].values():
        for item in tab["layout"]:
            item["state"] = {"params": item["state"]["params"]}
    dashboard = render.make_dashboard(original, "saved", catalog, source, "root")
    widgets = dashboard["data"]["widgets"]
    by_id = {widget["widgetId"]: widget for widget in widgets}
    income = by_id["equity_fundamental_income_fmp_obb"]
    income["storage"]["params"].update(symbol="MSFT", period="quarter")
    prices = by_id["equity_price_historical_fmp_obb"]
    prices["storage"]["params"]["start_date"] = "2025-01-15"
    prices["data"]["table"]["columnState"] = {"default": [{"colId": "volume", "sort": "desc"}]}
    balance = by_id["equity_fundamental_balance_fmp_obb"]
    balance["storage"]["chartView"] = {"enabled": True, "chartType": "area"}
    original_balance = deepcopy(balance)
    removed = by_id["equity_fundamental_cash_fmp_obb"]
    widgets.remove(removed)
    original_layout = deepcopy(dashboard["data"]["gridLayout"])
    assert render.upgrade_chart_defaults(app, "saved", dashboard)
    assert income["storage"]["params"]["period"] == "quarter"
    assert income["storage"]["params"]["symbol"] == "MSFT"
    assert income["storage"]["showSourceTable"] and income["storage"]["chartView"]["enabled"]
    assert prices["storage"]["params"]["start_date"] == "2025-01-15"
    assert prices["data"]["table"]["columnState"] == {"default": [{"colId": "volume", "sort": "desc"}]}
    assert balance == original_balance
    assert removed not in widgets
    assert dashboard["data"]["gridLayout"] == original_layout
    after = deepcopy(dashboard)
    assert not render.upgrade_chart_defaults(app, "saved", dashboard)
    assert dashboard == after


@pytest.mark.parametrize("edit", ["none", "move", "resize", "delete"])
def test_upgrade_leads_with_income_only_when_both_original_positions_survive(monkeypatch, edit):
    monkeypatch.syspath_prepend(str(ROOT / "deploy/setup"))
    render = importlib.import_module("provision_render")
    app, catalog, source = next(row for row in bundled() if row[0]["name"] == "Company Research")
    old = deepcopy(app)
    for index, slot in enumerate(old["tabs"]["Research"]["layout"]):
        slot.update(y=index * 15, h=20 if slot["i"] == "company_research" else 15)
    dashboard = render.make_dashboard(old, "saved", catalog, source, "root")
    grid = dashboard["data"]["gridLayout"]["Research"]
    if edit == "move":
        grid[1]["y"] = 100
    elif edit == "resize":
        grid[0]["h"] = 19
    elif edit == "delete":
        grid.pop(0)
    before = deepcopy(grid)
    changed = render.upgrade_chart_defaults(app, "saved", dashboard)
    assert changed == (edit == "none")
    if changed:
        assert [slot["y"] for slot in grid[:2]] == [15, 0]
        assert grid[2:] == before[2:]
    else:
        assert grid == before


def test_compact_source_columns_upgrade_only_the_seeded_widths(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "deploy/setup"))
    render = importlib.import_module("provision_render")
    app, catalog, source = next(bundled())
    dashboard = render.make_dashboard(app, "saved", catalog, source, "root")
    income = next(w for w in dashboard["data"]["widgets"] if w["widgetId"] == "equity_fundamental_income_fmp_obb")
    table = income["data"]["table"]
    expected = deepcopy(table["columnState"])
    legacy = [{"colId": "period_ending", "sort": "asc"},
              *({"colId": field} for field in ("revenue", "gross_profit", "total_operating_income", "reported_currency"))]
    table["columnState"] = {"default": deepcopy(legacy)}
    assert render.upgrade_chart_defaults(app, "saved", dashboard)
    assert table["columnState"] == expected
    legacy[0]["width"] = 209
    table["columnState"] = {"default": legacy}
    assert not render.upgrade_chart_defaults(app, "saved", dashboard)
    assert table["columnState"]["default"][0]["width"] == 209


@pytest.mark.parametrize("custom", [False, True])
def test_upgrade_earnings_review_preserves_analyst_choices(monkeypatch, custom):
    monkeypatch.syspath_prepend(str(ROOT / "deploy/setup"))
    render = importlib.import_module("provision_render")
    app, catalog, source = next(item for item in bundled() if item[0]["name"] == "Events and Documents")
    saved = render.make_dashboard(app, "d", catalog, source, "root")
    widget, = saved["data"]["widgets"]
    wanted = deepcopy(widget["storage"])
    fixture = ROOT / "tests/contracts/fixtures/events_documents/story.v1.json"
    before = json.loads(fixture.read_text())["layout"]["state"]["storage"]
    if custom:
        before["eventsDocuments"]["filings"]["page"] = 1
    widget["storage"] = deepcopy(before)
    assert render.upgrade_chart_defaults(app, "d", saved) is (not custom)
    assert widget["storage"] == (before if custom else wanted)
    assert not render.upgrade_chart_defaults(app, "d", saved)
