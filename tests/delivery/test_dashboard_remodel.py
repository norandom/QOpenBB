"""Verify the setup migration against the shipped and browser-compacted layouts."""

from copy import deepcopy
import hashlib
import importlib
import json
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
SOURCE = {"id": "data", "name": "QOpenBB Data", "url": "http://local.example/data"}
OWNER = "setup-owner"


def load_catalog(path):
    return json.loads((ROOT / "contracts" / path).read_text(encoding="utf-8"))


@pytest.fixture
def setup(monkeypatch):
    pytest.importorskip("fcntl")
    monkeypatch.syspath_prepend(str(ROOT / "deploy/setup"))
    return importlib.import_module("provision")


def app_and_catalog(name):
    if name == "gallery":
        gallery = load_catalog("gallery/catalog.json")
        return gallery["apps"][0], gallery["widgets"]
    return next(app for app in load_catalog("apps.json") if app["name"] == name), load_catalog("widgets.json")


def legacy_gallery(template, compacted):
    old = deepcopy(template)
    for name, tab in old["tabs"].items():
        columns = 4 if name == "Overview" else 2
        for index, slot in enumerate(tab["layout"]):
            width = 40 // columns
            slot.update(x=(index % columns) * width, y=index // columns * 18 + (2 if compacted else 0),
                        w=width, h=18)
    return old


def legacy_fred(template, compacted):
    old = deepcopy(template)
    chart = old["tabs"]["ReleaseTables"]
    chart["name"] = "Release Tables"
    chart["layout"][0].update(y=2 if compacted else 24, h=14)
    chart["layout"][0]["state"]["chartView"]["yLabel"] = "Published series units"
    search = old["tabs"]["Search"]
    search["name"] = "Search & Series"
    search["layout"][0].update(y=2 if compacted else 17, h=10)
    search["layout"][0].pop("groups", None)
    search["layout"][0]["state"].pop("columnState", None)
    return old


def coordinate_rows(data):
    return {
        tab: {slot["i"]: [slot[prop] for prop in ("x", "y", "w", "h")] for slot in slots}
        for tab, slots in data["gridLayout"].items()
    }


@pytest.mark.parametrize("name,legacy", [("FRED", legacy_fred), ("gallery", legacy_gallery)])
@pytest.mark.parametrize("compacted", [False, True])
def test_upgrade_adopts_layout_and_preserves_chart_selection(setup, name, legacy, compacted):
    template, catalog = app_and_catalog(name)
    app = template["name"]
    dashboard_id = setup.seed_id(OWNER, "app/" + app)
    previous = setup.make_dashboard(legacy(template, compacted), dashboard_id, catalog, SOURCE, "root")
    saved = previous["data"]
    widget = saved["widgets"][0]
    widget["storage"]["params"]["symbol"] = "GDP"
    widget["storage"]["chartView"]["chartType"] = "groupedColumn"
    saved_custom = deepcopy(widget)
    saved["numberOfChanges"] = 4
    expected = setup.make_dashboard(template, dashboard_id, catalog, SOURCE, "root")["data"]

    assert setup.upgrade_dashboard_layout(template, dashboard_id, previous, catalog, SOURCE)
    assert coordinate_rows(saved) == coordinate_rows(expected)
    assert saved["numberOfChanges"] == 4 and widget == saved_custom
    assert {widget["id"] for widget in saved["widgets"]} == {widget["id"] for widget in expected["widgets"]}
    if name == "FRED":
        search = next(widget for widget in saved["widgets"] if widget["innerTab"] == "Search")
        assert search["storage"]["params"]["symbol"] == "RPI,PCE"
        assert not search.get("paramGroups")
        nav = next(widget for widget in saved["widgets"] if widget["widgetId"] == "navigation_bar")
        assert nav["storage"]["tabs"] == [{"id": t["id"], "name": t["name"]} for t in template["tabs"].values()]
    migrated = deepcopy(previous)
    assert not setup.upgrade_dashboard_layout(template, dashboard_id, previous, catalog, SOURCE)
    assert previous == migrated


def test_fred_keeps_a_customized_group_and_search_selection(setup):
    app, catalog = app_and_catalog("FRED")
    dashboard_id = setup.seed_id(OWNER, "app/FRED")
    previous = setup.make_dashboard(legacy_fred(app, True), dashboard_id, catalog, SOURCE, "root")
    data = previous["data"]
    search = next(widget for widget in data["widgets"] if widget["innerTab"] == "Search")
    search["storage"]["params"]["symbol"] = "GDP"
    data["groups"][0]["value"] = "GDP"
    bindings = deepcopy(search["paramGroups"])

    assert setup.upgrade_dashboard_layout(app, dashboard_id, previous, catalog, SOURCE)
    assert search["storage"]["params"]["symbol"] == "GDP"
    assert data["groups"][0]["value"] == "GDP"
    assert search["paramGroups"] == bindings


@pytest.mark.parametrize("customization", ["resized", "renamed", "unseeded-copy", "deleted"])
def test_seed_upgrade_leaves_customized_or_deleted_dashboard_alone(setup, monkeypatch, customization):
    app, catalog = app_and_catalog("FRED")
    name = app["name"]
    dashboard_id = setup.seed_id(OWNER, "app/" + name)
    previous = setup.make_dashboard(legacy_fred(app, False), dashboard_id, catalog, SOURCE, "root")
    data = previous["data"]
    if customization == "resized":
        data["gridLayout"]["ReleaseTables"][1]["w"] = 39
    elif customization == "renamed":
        data["name"] = "My economic review"
    key = "personal-copy" if customization == "unseeded-copy" else dashboard_id
    owned = {} if customization == "deleted" else {key: {"content": previous}}
    original = deepcopy(owned)

    def sync(path, *, token, data=None):
        assert path == setup.DASHBOARDS + "/owned" and data is None
        return {"owned": owned}

    monkeypatch.setattr(setup, "request", sync)
    bundled = [(app, catalog, SOURCE)]
    assert setup.save_apps("session", OWNER, bundled, {name}, upgrade_charts=True, upgrade_layouts=True) == 0
    assert owned == original


def test_setup_refreshes_existing_seed_when_only_layout_defaults_change(setup, tmp_path, monkeypatch):
    app, catalog = app_and_catalog("Events and Documents")
    old = deepcopy(app)
    old["tabs"]["Research"]["layout"][0]["h"] = 24
    dashboard_id = setup.seed_id(OWNER, "app/" + app["name"])
    previous = deepcopy(setup.make_dashboard(old, dashboard_id, catalog, SOURCE, "root"))
    old_widget = previous["data"]["widgets"][0]
    old_widget["storage"]["eventsDocuments"]["symbol"] = "META"
    owned = {dashboard_id: {"content": previous}}
    model_app = {"name": "Model output"}
    receipt = tmp_path / "receipt.json"
    (tmp_path / "secrets.env").touch()
    old_slot = old["tabs"]["Research"]["layout"][0]
    chart_states = [(app["name"], "Research", 0, old_slot["i"], old_slot["y"], old_slot["state"])]
    chart_digest = hashlib.sha256(json.dumps(chart_states, sort_keys=True).encode()).hexdigest()
    prior = {"owner": OWNER, "apps": [app["name"], model_app["name"]], "count": 2,
             "fingerprint": {"origin": "http://local.example", "layoutDefaults": setup.remodel_digest([old]),
                             "chartDefaults": chart_digest}}
    responses = {
        "/data/apps.json": [app],
        "/data/widgets.json": catalog,
        "/modeling/v1/models": {"models": ["example"]},
        "/modeling/v1/apps.json": [model_app],
        "/modeling/v1/widgets.json": {"qopenbb_saved_model_output": {}},
    }
    writes = []

    def sync(path, *, token=None, data=None):
        if path in responses:
            return deepcopy(responses[path])
        if path == setup.DASHBOARDS + "/owned":
            return {"owned": deepcopy(owned)}
        assert path == setup.DASHBOARDS
        writes.append(data)
        owned.update({key: {"content": value} for key, value in data["items"].items()})

    monkeypatch.setattr(setup, "login", lambda settings: (OWNER, "session"))
    monkeypatch.setattr(setup, "source_for", lambda token, owner, url: SOURCE)
    monkeypatch.setattr(setup, "request", sync)
    setup.seed_apps(tmp_path, receipt, prior, "http://local.example")
    assert len(writes) == 1 and set(writes[0]["items"]) == {dashboard_id}
    current = owned[dashboard_id]["content"]["data"]
    assert current["widgets"][0] == old_widget
    assert current["gridLayout"]["Research"][0]["h"] == app["tabs"]["Research"]["layout"][0]["h"]
    setup.seed_apps(tmp_path, receipt, json.loads(receipt.read_text()), "http://local.example")
    assert len(writes) == 1
