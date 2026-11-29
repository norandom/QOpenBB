"""Move unchanged Starter seeds to separate research and reference tabs."""

from copy import deepcopy

from provision_render import add_navigation, group_definitions, seed_id, upgrade_chart_widget


STARTER_NAME = "QOpenBB starter"
COORDINATES = ("x", "y", "w", "h")
LEGACY_INPUTS = {
    "equity_profile_fmp_obb": {"provider": "fmp", "symbol": "AAPL"},
    "equity_compare_peers_fmp_obb": {"provider": "fmp", "symbol": "MSFT", "limit": 20},
    "equity_fundamental_income_fmp_obb": {"provider": "fmp", "symbol": "AAPL", "period": "annual", "limit": 1},
    "equity_fundamental_cash_fmp_obb": {"provider": "fmp", "symbol": "MSFT", "period": "annual", "limit": 3},
    "equity_fundamental_balance_fmp_obb": {"provider": "fmp", "symbol": "MSFT", "period": "annual", "limit": 3},
}


def original_widgets(data, dashboard_id):
    """Identify both prior seed geometries by exact positions and deterministic instance IDs."""
    grid = data.get("gridLayout", {})
    widgets = data.get("widgets", [])
    if set(grid) != {"Data"} or len(grid["Data"]) != len(widgets) or data.get("groups"):
        return {}
    slots = {slot.get("i"): slot for slot in grid["Data"]}
    original = {}
    coordinates = []
    for index, widget in enumerate(widgets):
        widget_id = widget.get("widgetId")
        instance = seed_id(dashboard_id, f"Data/{index}/{widget_id}")
        if (widget.get("id") != instance or instance not in slots
                or widget.get("innerTab") != "Data" or widget.get("paramGroups")):
            return {}
        slot = slots[instance]
        coordinates.append(tuple(slot.get(key) for key in COORDINATES))
        original[widget_id] = (widget, slot)
    legacy = [(0, index * 15, 40, 15) for index in range(len(widgets))]
    income_first = [legacy[1], legacy[0], *legacy[2:]] if len(widgets) >= 2 else legacy
    return original if coordinates in (legacy, income_first) else {}


def move_widget(widget, slot, definition, tab, groups):
    widget["innerTab"] = tab
    state = definition["state"]
    if widget.get("type") == "table":
        upgrade_chart_widget(widget, state)
    bindings = {groups[name]["groupById"]: groups[name]["id"] for name in definition["groups"]}
    if bindings:
        widget["paramGroups"] = bindings
        storage = widget["storage"]
        storage.setdefault("params", {}).update(state["params"])
        selection = storage.get("companySelection")
        if isinstance(selection, dict) and selection.get("symbol") != state["params"]["symbol"]:
            storage.pop("companySelection")
    columns = state.get("columnState")
    table = widget.get("data", {}).get("table")
    if definition["w"] < 40 and columns and isinstance(table, dict):
        table.setdefault("columnState", deepcopy(columns))
    return {**slot, **{key: definition[key] for key in COORDINATES}}


def has_original_inputs(widget, expected):
    stored = widget.get("storage", {}).get("params") or {}
    defaults = {param["paramName"]: param.get("value") for param in widget.get("params") or []
                if isinstance(param, dict) and "paramName" in param}
    present = {key: value for key, value in {**defaults, **stored}.items() if value is not None and value != ""}
    return present == expected


def upgrade_starter_layout(template, dashboard_id, content):
    if template.get("name") != STARTER_NAME:
        return False
    tabs = list(template["tabs"].values())
    if len(tabs) < 2:
        return False
    data = content.get("data", {})
    if data.get("name") != STARTER_NAME:
        return False
    old = original_widgets(data, dashboard_id)
    desired = {layout["i"] for tab in tabs for layout in tab["layout"]}
    if desired != old.keys() or not LEGACY_INPUTS.keys() <= old.keys():
        return False
    if any(not has_original_inputs(old[key][0], params) for key, params in LEGACY_INPUTS.items()):
        return False

    groups = group_definitions(template, dashboard_id)
    grid = {}
    for tab in tabs:
        grid[tab["id"]] = [
            move_widget(*old[layout["i"]], layout, tab["id"], groups) for layout in tab["layout"]
        ]
    add_navigation(dashboard_id, tabs, data["widgets"], grid)
    data.update(gridLayout=grid, groups=list(groups.values()))
    return True
