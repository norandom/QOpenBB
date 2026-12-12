"""Upgrade layouts that retain the previous bundled geometry and instances."""

from copy import deepcopy
import hashlib
import json
from pathlib import Path

from provision_render import make_dashboard, upgrade_earnings_review


COORDINATES = ("x", "y", "w", "h")
# Raw and vertically compacted seeds from contracts/apps.json and contracts/gallery/catalog.json at 112a460.
BASELINE = json.loads(Path(__file__).with_name("provision_remodel_baseline.json").read_text(encoding="utf-8"))
CHART_STORAGE = ("chartView", "default", "showSourceTable")
CHART_TABLE = ("chartView", "columnState")


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def remodel_digest(templates):
    targets = [app for app in templates if app["name"] in BASELINE]
    return digest(targets) if targets else None


def slots_by_tab(data, widgets):
    return {
        tab: {widgets[slot["i"]]["widgetId"]: slot for slot in slots}
        for tab, slots in data["gridLayout"].items()
    }


def grid_signature(slots):
    return digest({
        name: [*(slot.get(key) for key in COORDINATES), bool(slot.get("static"))]
        for name, slot in slots.items()
    })


def chart_state(widget):
    storage = widget.get("storage") or {}
    table = (widget.get("data") or {}).get("table") or {}
    return {
        "storage": {key: storage[key] for key in CHART_STORAGE if key in storage},
        "table": {key: table[key] for key in CHART_TABLE if key in table},
    }


def saved_slots(data, desired, baseline):
    existing = {widget["id"]: widget for widget in data["widgets"]}
    wanted = {widget["id"]: widget for widget in desired["widgets"]}
    old_grid = data.get("gridLayout", {})
    if (existing.keys() != wanted.keys() or len(existing) != len(data["widgets"])
            or old_grid.keys() != desired["gridLayout"].keys() or old_grid.keys() != baseline.keys()):
        return None
    for instance, widget in existing.items():
        if any(widget.get(key) != wanted[instance].get(key) for key in ("widgetId", "innerTab", "type")):
            return None
    for tab, slots in old_grid.items():
        ids = {slot["i"] for slot in slots}
        if len(slots) != len(ids) or ids != {slot["i"] for slot in desired["gridLayout"][tab]}:
            return None
    old_slots = slots_by_tab(data, existing)
    return old_slots if all(
        len(slots) == len(old_grid[tab]) and grid_signature(slots) in baseline[tab]
        for tab, slots in old_slots.items()
    ) else None


def update_chart(widget, desired, baseline):
    if not baseline:
        return False
    current = chart_state(widget)
    target = chart_state(desired)
    if current == target or digest(current) != baseline:
        return False
    widget["storage"].update(deepcopy(target["storage"]))
    widget["data"]["table"].update(deepcopy(target["table"]))
    return True


def update_navigation(widget, desired, baseline):
    previous = (widget.get("storage") or {}).get("tabs")
    target = desired["storage"]["tabs"]
    if not baseline or previous != baseline or previous == target:
        return False
    widget["storage"]["tabs"] = deepcopy(target)
    return True


def detach_default_fred_lookup(widget, desired, data):
    bindings = widget.get("paramGroups") or {}
    if widget["innerTab"] != "Search" or desired.get("paramGroups") or set(bindings) != {"symbol"}:
        return False
    group = next((item for item in data.get("groups", []) if item["id"] == bindings["symbol"]), {})
    params = widget["storage"]["params"]
    if (group.get("name") != "Series" or group.get("groupById") != "symbol"
            or group.get("value") != "RSAFS" or params.get("symbol") != "RSAFS"):
        return False
    widget.pop("paramGroups")
    params["symbol"] = desired["storage"]["params"]["symbol"]
    return True


def update_defaults(data, desired, baseline):
    modified = False
    targets = {widget["id"]: widget for widget in desired["widgets"]}
    for widget in data["widgets"]:
        target = targets[widget["id"]]
        widget_id = widget["widgetId"]
        if widget_id == "navigation_bar":
            modified |= update_navigation(widget, target, baseline.get("navigation"))
        elif widget.get("type") == "table":
            chart = baseline.get("charts", {}).get(widget["innerTab"], {}).get(widget_id)
            modified |= update_chart(widget, target, chart)
            if data["name"] == "FRED":
                modified |= detach_default_fred_lookup(widget, target, data)
    return modified


def move_slots(desired, old_slots):
    targets = slots_by_tab(desired, {widget["id"]: widget for widget in desired["widgets"]})
    modified = False
    for tab, slots in old_slots.items():
        for widget_id, slot in slots.items():
            geometry = {key: targets[tab][widget_id][key] for key in COORDINATES}
            if any(slot[key] != value for key, value in geometry.items()):
                slot.update(geometry)
                modified = True
    return modified


def upgrade_dashboard_layout(template, dashboard_id, existing, catalog, source):
    name = template["name"]
    data = existing.get("data", {})
    previous = BASELINE.get(name)
    if (not previous or data.get("name") != name or data.get("type") != "template"
            or existing.get("isFolder") is not False or existing.get("index") != dashboard_id
            or not data.get("widgets")):
        return False
    desired = make_dashboard(template, dashboard_id, catalog, source, existing.get("parentId"))["data"]
    old_slots = saved_slots(data, desired, previous["grid"])
    if old_slots is None:
        return False
    modified = move_slots(desired, old_slots)
    modified |= update_defaults(data, desired, previous)
    if name == "Events and Documents":
        modified |= upgrade_earnings_review(template, dashboard_id, data)
    return modified
