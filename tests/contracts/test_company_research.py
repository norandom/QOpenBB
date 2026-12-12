"""Curated research layout preserves parameter boundaries and research storage."""
from copy import deepcopy
import json
import os
from pathlib import Path

import pytest

from qopenbb_ci.catalog import canonical, generate
from qopenbb_ci.catalog_runtime import ASSET

ROOT = Path(__file__).resolve().parents[2]
PRIMARY = {
    "company-profile": "equity_profile_fmp_obb",
    "annual-income": "equity_fundamental_income_fmp_obb",
    "annual-balance-sheet": "equity_fundamental_balance_fmp_obb",
    "annual-cash-flow": "equity_fundamental_cash_fmp_obb",
    "daily-prices": "equity_price_historical_fmp_obb",
}
STATEMENTS = {PRIMARY[key] for key in ("annual-income", "annual-balance-sheet", "annual-cash-flow")}


@pytest.fixture
def inputs():
    contracts = tuple(json.loads((ROOT / "contracts" / name).read_text())
                      for name in ("openapi.json", "datasets.json", "widgets.json"))
    locked_checkout = json.loads((ROOT / "sources.lock.json").read_text())["data_api"]["local_checkout"]
    source = Path(os.environ.get("QOPENBB_DATA_SOURCE", str(ROOT / locked_checkout)))
    bundled = json.loads((source / ASSET).read_text(encoding="utf-8"))
    return (*contracts, bundled)


def research(output):
    matches = [app for app in output["apps.json"] if app["name"] == "Company Research"]
    assert len(matches) == 1
    return matches[0]


def test_research_composition_and_frozen_renderer(inputs):
    output = generate(*inputs, "/data")
    app = research(output)
    items = app["tabs"]["Research"]["layout"]
    assert [item["i"] for item in items] == [*PRIMARY.values(), "company_research"]
    assert app["allowCustomization"] is True
    assert "Apple Inc." in app["description"] and "AAPL" in app["description"]
    widget = output["widgets.json"]["company_research"]
    assert widget["widgetId"] == widget["type"] == "company_research"
    assert "endpoint" not in widget
    assert widget["name"] == "Peer Research"
    assert all(item["w"] > 0 and item["h"] > 0 for item in items)
    for index, item in enumerate(items):
        for previous in items[:index]:
            assert (item["x"] >= previous["x"] + previous["w"]
                    or previous["x"] >= item["x"] + item["w"]
                    or item["y"] >= previous["y"] + previous["h"]
                    or previous["y"] >= item["y"] + item["h"])


def test_only_primary_tables_share_symbol_and_only_statements_share_period(inputs):
    output = generate(*inputs, "/data")
    app = research(output)
    assert app["groups"] == [
        {"name": "Symbol", "type": "param", "paramName": "symbol", "defaultValue": "AAPL"},
        {"name": "Statement period", "type": "param", "paramName": "period", "defaultValue": "annual"},
    ]
    items = app["tabs"]["Research"]["layout"]
    assert {i["i"] for i in items if "Symbol" in i.get("groups", [])} == set(PRIMARY.values())
    assert {i["i"] for i in items if "Statement period" in i.get("groups", [])} == STATEMENTS
    for item in items:
        if item["i"] in PRIMARY.values():
            assert item["state"]["params"]["symbol"] == "AAPL"
        if item["i"] in STATEMENTS:
            assert item["state"]["params"]["period"] == "annual"
            assert item["state"]["params"]["limit"] == 3
    price = next(i for i in items if i["i"] == PRIMARY["daily-prices"])
    assert price["state"]["params"]["start_date"] == "2025-01-02"
    assert price["state"]["params"]["end_date"] == "2025-01-31"
    assert not any("date" in group["paramName"] for group in app["groups"])


def test_peer_storage_survives_direct_append_and_inputs_remain_unchanged(inputs):
    before = deepcopy(inputs)
    first = generate(*inputs, "/data")
    peer = research(first)["tabs"]["Research"]["layout"][-1]
    assert peer.get("groups", []) == []
    assert peer["state"] == {"storage": {"companyResearch": {
        "version": 1, "peers": [], "period": "annual", "limit": 3}}}
    assert canonical(first) == canonical(generate(*inputs, "/data"))
    assert inputs == before
    assert not any(item.get("widget") == "company_research"
                   for item in first["catalog-report.json"]["omitted"])
    assert {app["name"] for app in first["apps.json"]} == {
        *(app["name"] for app in inputs[3]), "QOpenBB starter", "Company Research", "Events and Documents", "Market Monitor",
    }
    assert set(inputs[2]) <= first["widgets.json"].keys()


@pytest.mark.parametrize("widget_id", PRIMARY.values())
def test_ineligible_primary_renderer_rejected(inputs, widget_id):
    inputs[2][widget_id]["type"] = "chart"
    with pytest.raises(ValueError, match="research.*table"):
        generate(*inputs, "/data")


def test_partial_inventory_reports_missing_research_capability(inputs):
    inputs[1]["datasets"] = inputs[1]["datasets"][:1]
    output = generate(*inputs, "/data")
    assert not any(app["name"] == "Company Research" for app in output["apps.json"])
    status = output["catalog-report.json"]["company_research"]
    assert status["status"] == "unavailable"
    assert set(status["missing_datasets"]) == set(PRIMARY) - {"company-profile"}
    assert "company_research" not in output["widgets.json"]


def test_curated_rows_fill_the_grid_without_empty_bands(inputs):
    output = generate(*inputs, "/data")["apps.json"]
    assert canonical(output) == (ROOT / "contracts/apps.json").read_bytes()
    for app in output:
        for tab in app["tabs"].values():
            expected_y = 0 if len(app["tabs"]) == 1 else 2
            rows = {}
            for slot in tab["layout"]:
                rows.setdefault(slot["y"], []).append(slot)
            for y, row in sorted(rows.items()):
                assert y == expected_y
                assert len({slot["h"] for slot in row}) == 1
                expected_x = 0
                for slot in sorted(row, key=lambda item: item["x"]):
                    assert slot["x"] == expected_x
                    expected_x += slot["w"]
                assert expected_x == 40
                expected_y += row[0]["h"]


def test_packaged_analyst_charts_pair_one_query_with_its_ordered_source_fields():
    widgets = json.loads((ROOT / "contracts/widgets.json").read_text())
    apps = json.loads((ROOT / "contracts/apps.json").read_text())
    expected = {"QOpenBB starter": 6, "Company Research": 4, "FRED": 1}
    for app in (app for app in apps if app["name"] in expected):
        charts = [item for tab in app["tabs"].values() for item in tab["layout"]
                  if item.get("state", {}).get("chartView", {}).get("enabled")]
        assert len(charts) == expected[app["name"]]
        if app["name"] != "FRED":
            layout = next(iter(app["tabs"].values()))["layout"]
            assert min(layout, key=lambda slot: slot["y"])["i"] == PRIMARY["annual-income"]
        for item in charts:
            state = item["state"]
            view = state["chartView"]
            assert state["storage"]["showSourceTable"]
            assert view["xLabel"] and view["yLabel"]
            columns = [col["colId"] for col in state["columnState"]["default"]]
            assert state["columnState"]["default"][0]["sort"] == "asc"
            if item["i"] == "economy_fred_series_fred_obb":
                assert view["ignoreCellRange"] and columns == ["date"]
                continue
            fields = state["chartModel"]["cellRange"]["columns"]
            assert fields == view["cellRangeCols"][view["chartType"]]
            assert [field for field in columns if field in fields] == fields
            assert columns[:2] == fields[:2]
            widths = {col["colId"]: col.get("width") for col in state["columnState"]["default"]}
            assert widths[fields[0]] + widths[fields[1]] <= 250
            definitions = {col["field"]: col for col in widgets[item["i"]]["data"]["table"]["columnsDefs"]}
            assert all(definitions[name]["cellDataType"] == "number" for name in fields[1:])
            assert set(columns) <= definitions.keys()
            if fields[0] == "period_ending":
                assert columns[2] == "reported_currency"
                assert state["columnState"]["default"][-1]["pinned"] is None
            if fields[-1] == "free_cash_flow":
                assert "FMP free cash flow" in state["chartModel"]["chartOptions"]["bar"]["title"]["text"]
