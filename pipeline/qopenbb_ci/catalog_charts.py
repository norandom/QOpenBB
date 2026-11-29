"""Native chart defaults for financial observations in the starter and research Apps."""

CHARTS = {
    "equity_fundamental_income_fmp_obb": (
        "groupedColumn", "Revenue, gross profit and operating income (reported currency)",
        ["period_ending", "revenue", "gross_profit", "total_operating_income"]),
    "equity_fundamental_balance_fmp_obb": (
        "groupedBar", "Current assets and current liabilities (reported currency)",
        ["period_ending", "total_current_assets", "total_current_liabilities"]),
    "equity_fundamental_cash_fmp_obb": (
        "groupedColumn", "Operating cash flow and free cash flow (reported currency)",
        ["period_ending", "operating_cash_flow", "free_cash_flow"]),
    "equity_price_historical_fmp_obb": (
        "line", "Daily split-adjusted close (quote currency per share)", ["date", "close"]),
    "equity_historical_market_cap_fmp_obb": (
        "line", "Historical market capitalization", ["date", "market_cap"]),
}


def chart_defaults(widget_id: str) -> dict:
    if widget_id == "economy_fred_series_fred_obb":
        # The FRED adapter names each value column after the selected series.
        return {"storage": {"showSourceTable": True}, "chartView": {"enabled": True, "chartType": "line", "ignoreCellRange": True,
                              "xLabel": "Observation date", "yLabel": "Published series units"},
                "columnState": {"default": [{"colId": "date", "sort": "asc", "width": 104}]}}
    if widget_id not in CHARTS:
        return {}
    family, title, fields = CHARTS[widget_id]
    series = "line" if family == "line" else "bar"
    date_label = "Period ending" if fields[0] == "period_ending" else "Trading date"
    value_label = "Reported currency" if fields[0] == "period_ending" else (
        "Quote currency per share" if fields[-1] == "close" else "Market capitalization")
    columns = [{"colId": fields[0], "sort": "asc", "width": 104},
               {"colId": fields[1], "width": 132}]
    if fields[0] == "period_ending":
        columns.append({"colId": "reported_currency", "width": 112})
    columns.extend({"colId": field, "width": 132} for field in fields[2:])
    if fields[0] == "period_ending" or fields[-1] == "market_cap":
        columns.append({"colId": "symbol", "pinned": None, "width": 72})
    return {
        "storage": {"showSourceTable": True},
        "chartView": {"enabled": True, "chartType": family, "ignoreCellRange": False,
                      "xLabel": date_label, "yLabel": value_label, "cellRangeCols": {family: list(fields)}},
        "chartModel": {"modelType": "range", "chartType": family,
                       "cellRange": {"columns": list(fields)}, "categoryAxisType": "category",
                       "chartOptions": {series: {"title": {"enabled": True, "text": title}}}},
        "columnState": {"default": columns},
    }


def lead_with_income(layout):
    # Keep array positions stable because setup derives saved instance IDs from them.
    income = next((slot for slot in layout if slot["i"] == "equity_fundamental_income_fmp_obb"), None)
    profile = next((slot for slot in layout if slot["i"] == "equity_profile_fmp_obb"), None)
    if income and profile and income["y"] > profile["y"]:
        income["y"], profile["y"] = profile["y"], income["y"]
    return layout


def starter_issuer_context(layout):
    profile = "equity_profile_fmp_obb"
    peers = "equity_compare_peers_fmp_obb"
    slots = {slot["i"]: slot for slot in layout}
    if profile not in slots or peers not in slots:
        return layout

    y = layout[0]["y"]
    for slot in layout:
        if slot["i"] == peers:
            continue
        slot["y"] = y
        if slot["i"] == profile:
            slot.update(w=24, h=7)
            slots[peers].update(x=24, y=y, w=16, h=7)
        y += slot["h"]

    for widget, columns in (
        (profile, [("symbol", 72), ("name", 140), ("sector", 106), ("stock_exchange", 118)]),
        (peers, [("symbol", 72), ("name", 135), ("exchange_short_name", 104)]),
    ):
        slots[widget]["state"]["columnState"] = {"default": [
            {"colId": field, "width": width} for field, width in columns
        ]}
    return layout
