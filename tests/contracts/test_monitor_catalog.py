"""Check the frozen template and the owner-specific copy Workspace restores."""

import json
from copy import deepcopy
from datetime import datetime, timedelta
from pathlib import Path

from deploy.setup.provision_render import make_dashboard, upgrade_chart_defaults
from qopenbb_ci.catalog import canonical, digest, generate
from qopenbb_ci.catalog_cli import generator_hashes
from qopenbb_ci.catalog_runtime import ASSET
from qopenbb_data.modeling.monitor.registry import CORE

ROOT = Path(__file__).resolve().parents[2]
WIDGET = "qopenbb_market_monitor"
ROLES = ("macro", "equities", "commodities")
SOURCE = {"id": "local-data", "name": "QOpenBB Data"}


def read(name):
    return json.loads((ROOT / "contracts" / name).read_bytes())


def generated():
    widgets = read("widgets.json")
    raw = {row["widget"]: widgets[row["widget"]] for row in read("catalog-report.json")["mapping"]}
    bundled = json.loads((ROOT / "vendor/data-api" / ASSET).read_bytes())
    return generate(read("openapi.json"), read("datasets.json"), raw, bundled, "/data")


def monitor(apps):
    app, = [item for item in apps if item["name"] == "Market Monitor"]
    assert app["template"] == "market-monitor"
    return app


def test_monitor_generation_preserves_roles_and_reproduces_snapshots():
    first = generated()
    app = monitor(first["apps.json"])
    second = generated()
    for name in ("apps.json", "widgets.json", "catalog-report.json"):
        assert digest(first[name]) == digest(second[name]) == read("hashes.json")[name]
        assert canonical(first[name]) == (ROOT / "contracts" / name).read_bytes()
    assert read("provenance.json")["maintained_generator_sha256"] == generator_hashes()
    widget = first["widgets.json"][WIDGET]
    assert widget["widgetId"] == widget["type"] == WIDGET
    assert "endpoint" not in widget and not widget["params"]
    assert list(app["tabs"]) == sorted(app["tabs"])
    assert [tab["name"] for tab in app["tabs"].values()] == [role.title() for role in ROLES]
    for tab, role in zip(app["tabs"].values(), ROLES, strict=True):
        item, = tab["layout"]
        assert item["i"] == WIDGET
        state = item["state"]["storage"]["monitor"]
        assert state["role"] == role
        assert "window" not in state
        view = state["view"]
        assert view["members"] == view["active"] and view["selected"] in view["members"]
        assert set(view["members"]) <= {source.candidate.key for source in CORE.values()}


def test_seed_resolves_window_once_and_rewrites_each_instance_without_upgrading_copies():
    app = monitor(read("apps.json"))
    catalog = read("widgets.json")
    saved = make_dashboard(app, "one", catalog, SOURCE, "root")
    data = saved["data"]
    assert data["template"] == "market-monitor"
    assert data["templateId"] == "custom-local-data-market-monitor"
    *widgets, strip = data["widgets"]
    assert strip["widgetId"] == "navigation_bar"
    assert len({w["id"] for w in widgets}) == 3
    assert data["currentTab"] == next(iter(app["tabs"]))
    assert strip["storage"]["tabs"] == [{"id": key, "name": role.title()}
                                        for key, role in zip(app["tabs"], ROLES, strict=True)]
    for widget, role, tab in zip(widgets, ROLES, app["tabs"], strict=True):
        assert widget["type"] == widget["widgetId"] == WIDGET
        assert "endpoint" not in widget and not widget["showTitle"]
        assert widget["innerTab"] == tab and widget["storage"]["monitor"]["role"] == role
        assert [slot["i"] for slot in data["gridLayout"][tab]] == [strip["id"], widget["id"]]
    owner = widgets[0]["storage"]["monitor"]
    assert owner["active_role"] == "macro" and owner["version"] == 0
    assert owner["schema_version"] == "monitor-v1"
    end = datetime.fromisoformat(saved["created_date"])
    assert owner["window"] == {"start": (end.date() - timedelta(days=89)).isoformat(),
                               "end": end.date().isoformat(), "zone": "UTC", "cutoff": saved["created_date"]}
    for widget in widgets[1:]:
        assert set(widget["storage"]["monitor"]) == {"role", "view"}
    owner["view"]["members"].reverse()
    original = deepcopy(saved)
    other = make_dashboard(app, "two", catalog, SOURCE, "root")
    assert other["data"]["widgets"][0]["id"] != widgets[0]["id"]
    assert not upgrade_chart_defaults(app, "one", saved)
    assert saved == original and app == monitor(read("apps.json"))
