"""Declare the monitor's initial watchlists without observations or access grants."""

WIDGET = "qopenbb_market_monitor"
NAME = "Market Monitor"
DESCRIPTION = "Review macro series, equity funds and commodity exposures over one shared window."
WATCHLISTS = {
    "macro": ("fred:DFII10", "fred:T10YIE", "fred:T10Y2Y", "fred:DTWEXBGS", "fred:STLFSI4", "fred:NFCI"),
    "equities": tuple(f"fmp:NYSE_ARCA:{symbol}:USD:fund" for symbol in ("SPY", "XLK", "XLE", "XLB")),
    "commodities": ("fred:DCOILWTICO", "fred:DHHNGSP", "fmp:NYSE_ARCA:GLD:USD:fund", "fmp:NYSE_ARCA:DBC:USD:fund"),
}


def monitor_tab(tab_id: str, role: str, keys: tuple[str, ...]) -> dict:
    view = {
        "members": list(keys), "active": list(keys), "selected": keys[0], "comparison": None,
        "horizon": "previous", "currency_mode": "same_currency", "filters": [], "scale": "native",
        "context": "monitor", "scroll_anchor": None, "last_focus": None,
        "desktop": {"upper_percent": 64, "left_percent": 62},
    }
    monitor = {"role": role, "view": view}
    if role == "macro":
        monitor.update(schema_version="monitor-v1", version=0, active_role="macro")
    slot = {"i": WIDGET, "x": 0, "y": 2, "w": 40, "h": 25, "state": {"storage": {"monitor": monitor}}}
    return {"id": tab_id, "name": role.title(), "layout": [slot]}


def monitor_app(widgets: dict) -> dict:
    widgets[WIDGET] = {
        "widgetId": WIDGET, "type": WIDGET, "name": NAME, "category": "Markets",
        "description": DESCRIPTION, "gridData": {"w": 40, "h": 25}, "params": [],
        "showTitle": False, "disableRetrievalForCopilot": True,
    }
    # Canonical JSON sorts object keys. Keep the native tab order after serialization.
    tabs = {}
    for index, (role, keys) in enumerate(WATCHLISTS.items(), start=1):
        tab_id = f"{index:02}-{role}"
        tabs[tab_id] = monitor_tab(tab_id, role, keys)
    return {"name": NAME, "template": "market-monitor", "description": DESCRIPTION,
            "allowCustomization": True, "tabs": tabs}
