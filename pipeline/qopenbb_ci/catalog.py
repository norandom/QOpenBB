"""Freeze installed financial routes and adapt only supported consumer metadata."""
import hashlib
import json
from copy import deepcopy

from qopenbb_ci.catalog_batch_b import project, validate_bindings
from qopenbb_ci.catalog_charts import chart_defaults, issuer_context_columns
from qopenbb_ci.catalog_events_documents import events_documents_app
from qopenbb_ci.catalog_financial import (
    EXTENSION,
    frozen_extension,
    parameters,
    resolve,
    validate_financial,
    validate_parameters,
)
from qopenbb_ci.catalog_monitor import monitor_app
from qopenbb_ci.catalog_research import research_app


def canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"),
                       ensure_ascii=False, allow_nan=False) + "\n").encode()


def digest(value: object) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def validate_refs(document: dict) -> None:
    def walk(value):
        if isinstance(value, dict):
            for keyword in ("$ref", "$dynamicRef"):
                if keyword not in value:
                    continue
                ref = value[keyword]
                if not isinstance(ref, str) or not ref.startswith("#/"):
                    raise ValueError("external schema reference")
                target = document
                try:
                    for part in ref[2:].split("/"):
                        target = target[part.replace("~1", "/").replace("~0", "~")]
                except (KeyError, TypeError):
                    raise ValueError("unresolved schema reference") from None
            for item in value.values():
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)
    walk(document)


def provider_choices(parameter: dict, schema: dict) -> list:
    value = resolve(schema, parameter.get("schema", {}))
    if "const" in value:
        return [value["const"]]
    return value.get("enum", [])


def validate_dataset(dataset: dict, operation: dict, schema: dict, params: list | None = None) -> None:
    params = {p["name"]: p for p in (params if params is not None else operation.get("parameters", []))
              if p.get("in") == "query"}
    query = dataset["parameters"]
    if query.get("provider") != dataset["provider"]:
        raise ValueError("inconsistent dataset provider")
    if dataset["provider"] not in provider_choices(params.get("provider", {}), schema):
        raise ValueError("unregistered provider")
    if set(query) - params.keys():
        raise ValueError("unknown dataset parameter")
    if any(p.get("required") and name not in query for name, p in params.items()):
        raise ValueError("missing required dataset parameter")
    if "200" not in operation.get("responses", {}):
        raise ValueError("missing supported success response")


def freeze_routes(schema: dict, inventory: dict) -> dict:
    validate_bindings(inventory)
    validate_refs(schema)
    operation_ids = []
    for path in schema["paths"].values():
        for method, operation in path.items():
            if method in {"get", "post", "put", "delete", "patch", "head", "options"}:
                operation_ids.append(operation.get("operationId"))
    if None in operation_ids or len(operation_ids) != len(set(operation_ids)):
        raise ValueError("missing or duplicate operation IDs")
    routes, seen = [], set()
    for dataset in inventory["datasets"]:
        if dataset["id"] in seen:
            raise ValueError("duplicate dataset ID")
        seen.add(dataset["id"])
        operation = schema["paths"].get(dataset["path"], {}).get("get")
        if not operation:
            raise ValueError("dataset route absent")
        params = parameters(schema, operation, schema["paths"][dataset["path"]])
        validate_dataset(dataset, operation, schema, params)
        validate_parameters(schema, params, dataset["parameters"])
        validate_financial(schema, operation, dataset, params)
        routes.append({"dataset": dataset["id"], "method": "GET", "path": dataset["path"],
                       **{k: deepcopy(operation[k]) for k in ("operationId", "responses")},
                       "parameters": deepcopy(params if EXTENSION in operation else operation["parameters"]),
                       **frozen_extension(operation)})
    return {"schema_version": 1, "status": "installed", "routes": routes,
            "components": deepcopy(schema.get("components", {}))}


def supported_widgets(raw: dict, inventory: dict, prefix: str, schema: dict | None = None) -> tuple[dict, list]:
    widgets, mapping = {}, []
    for dataset in inventory["datasets"]:
        matches = [(key, item) for key, item in raw.items()
                   if item.get("endpoint") == dataset["path"]
                   and key.endswith("_" + dataset["provider"] + "_obb")]
        if len(matches) != 1:
            raise ValueError("missing or ambiguous generated widget: " + dataset["id"])
        key, source = matches[0]
        widget = deepcopy(source)
        if widget.get("widgetId") != key:
            raise ValueError("widget ID mismatch")
        # Workspace composes this with the registered PUBLIC_URL/data base.
        widget["endpoint"] = dataset["path"]
        for param in widget.get("params", []):
            if param.get("paramName") == "provider":
                param["value"] = dataset["provider"]
                param["options"] = [{"label": dataset["provider"].upper(), "value": dataset["provider"]}]
        if schema is not None:
            project(widget, dataset, schema)
        widgets[key] = widget
        mapping.append({"dataset": dataset["id"], "provider": dataset["provider"],
                        "widget": key, "path": dataset["path"]})
    return widgets, mapping


STARTER_TABS = {
    "Data": ("annual-income", "company-profile", "company-peers", "annual-cash-flow", "annual-balance-sheet"),
    "Estimates and segments": ("analyst-estimates", "price-target", "price-target-consensus",
                               "revenue-business-line", "revenue-geographic"),
    "Events": ("fmp_calendar_earnings", "fmp_company_filings", "fmp_earnings_call_transcript",
               "fmp_company_news", "fmp_historical_dividends", "fmp_historical_splits",
               "fmp_calendar_dividend", "fmp_calendar_splits"),
    "Macro and lookup": ("gdp", "company-search"),
    "Valuation and market": ("daily-prices", "equity-quote", "historical-market-cap", "enterprise-values",
                             "periodic-key-metrics", "periodic-financial-ratios", "share-statistics",
                             "income-statement-growth", "cash-flow-growth", "balance-sheet-growth"),
}
STARTER_STATEMENTS = {"annual-income", "annual-cash-flow", "annual-balance-sheet"}
STARTER_GEOMETRY = {
    "Data": ((12, (40,)), (8, (24, 16)), (12, (40,)), (12, (40,))),
    "Estimates and segments": ((10, (40,)), (9, (20, 20)), (9, (20, 20))),
    "Events": ((8, (40,)), (10, (40,)), (12, (40,)), (9, (40,)), (8, (20, 20)), (8, (20, 20))),
    "Macro and lookup": ((12, (40,)), (7, (40,))),
    "Valuation and market": ((12, (40,)), (6, (40,)), (12, (40,)), (8, (40,)),
                              (8, (20, 20)), (8, (20, 20)), (8, (20, 20))),
}


def size_starter_tab(name: str, layout: list) -> list:
    rows = STARTER_GEOMETRY.get(name, ())
    if sum(len(widths) for _, widths in rows) != len(layout):
        rows = [(12, (40,))] * len(layout)
    slots = iter(layout)
    y = 2
    for height, widths in rows:
        x = 0
        for width in widths:
            next(slots).update(x=x, y=y, w=width, h=height)
            x += width
        y += height
    return layout


def starter(inventory: dict, mapping: list) -> dict:
    ids = {item["dataset"]: item["widget"] for item in mapping}
    datasets = {item["id"]: item["parameters"] for item in inventory["datasets"]}
    complete_overview = set(STARTER_TABS["Data"]) <= datasets.keys()
    placed = {dataset for members in STARTER_TABS.values() for dataset in members}
    custom = tuple(dataset for dataset in datasets if dataset not in placed)
    definitions = {**STARTER_TABS, "Other datasets": custom}
    tabs = {}
    for name, members in definitions.items():
        layout = []
        for dataset in members:
            if dataset not in datasets:
                continue
            widget = ids[dataset]
            params = deepcopy(datasets[dataset])
            groups = []
            if name == "Data" and complete_overview:
                params["symbol"] = "AAPL"
                groups.append("Symbol")
                if dataset in STARTER_STATEMENTS:
                    params.update(limit=3, period="annual")
                    groups.append("Statement period")
            columns = issuer_context_columns(widget) if name == "Data" else {}
            layout.append({"i": widget, "groups": groups,
                           "state": {"params": params, **chart_defaults(widget), **columns}})
        if layout:
            tabs[name] = {"id": name, "name": name, "layout": size_starter_tab(name, layout)}
    groups = [
        {"name": "Symbol", "type": "param", "paramName": "symbol", "defaultValue": "AAPL"},
        {"name": "Statement period", "type": "param", "paramName": "period", "defaultValue": "annual"},
    ] if complete_overview else []
    return {"name": "QOpenBB starter", "description": "Review a company’s income, peers, cash flow and balance "
            "sheet, then explore valuation, estimates, events and macro context.",
            "allowCustomization": True, "tabs": tabs, "groups": groups}


def adapt_apps(bundled: list, widgets: dict) -> tuple[list, list]:
    apps, omitted = [], []
    for source in bundled:
        app = deepcopy(source)
        external_previews = [field for field in ("img", "img_light", "img_dark")
                             if isinstance(app.get(field), str)
                             and app[field].lower().startswith(("http://", "https://", "//"))]
        for field in external_previews:
            app.pop(field)
        if external_previews:
            omitted.append({"app": app["name"], "reason": "external-preview-image",
                            "fields": external_previews})
        if "authentication" in app:
            app.pop("authentication")
            omitted.append({"app": app["name"], "reason": "server-owned-provider-credentials",
                            "fields": ["authentication"]})
        tabs = {}
        for key, tab in app.get("tabs", {}).items():
            layout = []
            for item in tab.get("layout", []):
                if item["i"] not in widgets:
                    omitted.append({"app": app["name"], "tab": key, "widget": item["i"],
                                    "reason": "outside-supported-inventory"})
                    continue
                state = item.get("state", {})
                supported = {"params", "chartView", "chartModel", "columnState", "filterModel"} if widgets[item["i"]].get("type") == "table" else {"params"}
                removed = sorted(set(state) - supported)
                if removed:
                    omitted.append({"app": app["name"], "tab": key, "widget": item["i"],
                                    "reason": "unsupported-renderer-state", "fields": removed})
                item["state"] = {"params": {}, **{k: v for k, v in state.items() if k in supported}}
                if item["i"] == "economy_fred_series_fred_obb" and state.get("chartView", {}).get("enabled"):
                    item["state"].update(chart_defaults(item["i"]))
                layout.append(item)
            if layout:
                tabs[key] = {**tab, "layout": layout}
        if tabs:
            app["tabs"] = tabs
            app["groups"], excluded = adapt_groups(app.get("groups", []), widgets, app["name"])
            omitted.extend(excluded)
            if app["name"] == "FRED":
                arrange_fred_series(app)
            apps.append(app)
    return apps, omitted


def arrange_fred_series(app: dict) -> None:
    tabs = app["tabs"]
    settings = {"ReleaseTables": ("Series chart", 12), "Search": ("Series table", 9)}
    for tab_id, (name, height) in settings.items():
        tab = tabs.get(tab_id)
        if not tab or [slot["i"] for slot in tab["layout"]] != ["economy_fred_series_fred_obb"]:
            continue
        slot = tab["layout"][0]
        tab["name"] = name
        slot.update(x=0, y=2 if len(tabs) > 1 else 0, w=40, h=height)
        if tab_id == "Search":
            # Both tabs use the same widget ID. The table owns its income and spending selection.
            slot["groups"] = []
            slot["state"]["columnState"] = {"default": [{"colId": "date", "sort": "asc", "width": 104}]}
    if all(tabs.get(tab_id, {}).get("name") == name for tab_id, (name, _) in settings.items()):
        app["description"] = "Chart FRED observations with their source rows, or compare income and spending by date."


def adapt_groups(groups: list, widgets: dict, app: str) -> tuple[list, list]:
    supported, omitted = [], []
    for group in groups:
        accepted = [key for key in group.get("widgetIds", []) if key in widgets]
        rejected = sorted(set(group.get("widgetIds", [])) - widgets.keys())
        if rejected:
            omitted.append({"app": app, "group": group["name"], "widgets": rejected,
                            "reason": "group-outside-supported-inventory"})
        if accepted:
            supported.append({**group, "widgetIds": accepted})
    return supported, omitted


def contract_dependencies(value: object, document: dict) -> dict:
    references = {}
    def walk(item):
        if isinstance(item, dict):
            ref = item.get("$ref")
            if ref and ref not in references:
                target = document
                for part in ref[2:].split("/"):
                    target = target[part.replace("~1", "/").replace("~0", "~")]
                references[ref] = target
                walk(target)
            for child in item.values():
                walk(child)
        elif isinstance(item, list):
            for child in item:
                walk(child)
    walk(value)
    return {"value": value, "references": references}


def compatibility(before: dict | None, after: dict) -> dict:
    old = {item["dataset"]: item for item in (before or {}).get("routes", [])}
    new = {item["dataset"]: item for item in after["routes"]}
    changes = []
    for key in sorted(old.keys() | new.keys()):
        fields = [field for field in ("path", "method", "operationId", "parameters", "responses", EXTENSION)
                  if contract_dependencies(old.get(key, {}).get(field), before or {})
                  != contract_dependencies(new.get(key, {}).get(field), after)]
        if fields:
            changes.append({"dataset": key, "fields": fields})
    return {"requires_revalidation": bool(changes), "changes": changes,
            "affected_consumers": ["workspace", "agent", "future-excel"] if changes else []}


def generate(schema: dict, inventory: dict, raw: dict, bundled: list, prefix: str) -> dict:
    if not prefix.startswith("/") or prefix.endswith("/") or ".." in prefix or "?" in prefix:
        raise ValueError("invalid public prefix")
    routes = freeze_routes(schema, inventory)
    installed = {**deepcopy(inventory), "status": "installed"}
    widgets, mapping = supported_widgets(raw, inventory, prefix, schema)
    apps, omitted = adapt_apps(bundled, widgets)
    curated, research_status = research_app(inventory, mapping, widgets)
    curated.extend(events_documents_app(inventory, mapping, widgets))
    curated.append(monitor_app(widgets))
    return {"openapi.json": deepcopy(schema), "routes.json": routes, "widgets.json": widgets,
            "datasets.json": installed,
            "apps.json": [starter(inventory, mapping), *apps, *curated],
            "catalog-report.json": {"schema_version": 1, "mapping": mapping, "omitted": omitted,
                                    "company_research": research_status,
                                    "renderer_status": "native-table-chart-state",
                                    "served_schema_hash": digest(schema), "public_prefix": prefix,
                                    "endpoint_base": "registered-connector-base"}}
