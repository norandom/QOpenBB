---
name: qopenbb-dashboard
description: Author or customize a QOpenBB financial research dashboard using the installed data API, Workspace widget catalog and reusable App templates. Use for personal dashboard recipes or shareable apps.json deliverables.
---

Design the opening tab around a chart that answers the analyst's question. Identify the observation, listing or series, period, provider and comparison the dashboard must support. For a personal dashboard, give the Workspace steps and exact widget settings. For a reusable dashboard, produce an App template JSON file the adopter can serve from their data connector. Work in the QOpenBB checkout when available.

## Match the installed interfaces

Use the browser-facing origin from the request or the running Workspace. A default local install uses `http://127.0.0.1:23003`. Fetch `/data/widgets.json` for available widget IDs and their parameters, and `/data/apps.json` for layouts that run on that installation. For example, the QOpenBB starter places FMP company financials beside a FRED series. The historical chart gallery supplies chart-state examples backed by fixed observations.

For each proposed data widget, check its catalog key, endpoint, parameter names, hidden defaults and row binding. Consult `/data/openapi.json` for the operation's HTTP contract and `/data/datasets.json` for annotated financial semantics. Join the connector base `<origin>/data` with the catalog endpoint exactly once. Preserve explicit provider selections, dates, units, currencies, and missing values. Keep provider keys in server configuration. When working offline, use the checkout's contracts and identify the installed catalog checks still needed.

## Choose the visual before laying out widgets

Follow the [dashboard design standard](../../../docs/dashboard-design.md). Decide what the reader should see at first glance. Use a line for an ordered time series, columns for discrete fiscal periods, a horizontal bar for rankings, and a scatter for paired observations. Choose a sunburst to trace a hierarchy, a treemap to locate concentration by nonnegative exposure, or a Sankey to trace reconciled source-to-destination amounts. Record the hierarchy path or edge endpoints in the companion table and name the denominator for every share. Encode valuation multiples or margins using a labeled color scale or a separate comparison. Stack mutually exclusive additive components in a fixed order. Use 100% stacks for mix and include absolute totals in the table. Use a waterfall only when the components reconcile to the change shown. Label the metric, time basis and units. When two metrics have incompatible units or frequencies, use separate aligned charts or explain a financially meaningful transformation. Show the exact observations beside the chart with matching inputs and units. Use a golden-ratio split of about 62% chart and 38% table on desktop, then stack the pair when narrow. Reserve filings and secondary detail for follow-up. A user can still ask explicitly for a table.

For a native table widget, copy a working style from the [chart gallery](../../../docs/chart-gallery.md) and replace the gallery's fields with fields returned by the chosen endpoint. Set `state.chartView.enabled` and `state.storage.showSourceTable` to true. Put the plotted fields and currency first in `state.columnState.default`. Match the type and ordered category/value fields in `chartView.cellRangeCols[chartType]` and `chartModel.cellRange.columns`. Retain the chart family's options structure. Supply enough observations to tell the story and sort time in the reading direction. See the [annual revenue example](../../../docs/examples/company-income.apps.json).

## Deliver a dashboard

- **Personal workspace:** Start a new dashboard or open a bundled App as a starting point. Specify which widgets to add, the inputs to set, and any groups to link. Group parameters only when they mean the same thing. GDP's FRED series ID and an equity ticker can both be named `symbol`. Save with **Ctrl+Shift+S** and reopen the instance through **My Dashboards**.
- **Shareable template:** Return an `apps.json` array with a distinct App name and named tabs. In each tab, use the matching tab ID and a layout of `{i, x, y, w, h}` entries. Put the exact widget catalog key in `i`, and widget parameter overrides in `state.params`. Use an existing App's grid dimensions as a guide. Include only groups and renderer state the selected widgets support. The template travels across origins because it references catalog keys. Keep account-specific dashboard UUIDs and absolute data URLs out of the artifact.
- **New data requirement:** When the catalog has no suitable widget, identify the missing widget definition or route before promising it in the layout. An OpenAPI operation alone does not provide a Workspace widget. Keep installation and changes to a running service within the user's request.

For the catalog installation procedure and a working example, see the [dashboard authoring guide](../../../docs/custom-dashboards.md). For schemas, error handling and Swagger UI, see the [data API reference](../../../docs/reference/dashboard-data-api.md).

## Verify the result

Parse the JSON and resolve every layout and group widget ID against the target catalog. Check each parameter override against the widget and its operation. For a deployed template, confirm its name appears in the connector's Apps catalog alongside the bundled examples. Open the actual tab at the expected widget width. Verify the intended marks, category labels, units and legend appear on first load. Compare a plotted value with its visible table row and the returned observation. Change an input and confirm the visual updates, then save and reopen to check that the chart style and selected fields persist. Report which checks ran. Keep metadata-only checks distinct from provider access and browser save/reopen results.
