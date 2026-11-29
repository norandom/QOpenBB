---
name: qopenbb-dashboard
description: Author or customize a QOpenBB financial research dashboard using the installed data API, Workspace widget catalog and reusable App templates. Use for personal dashboard recipes or shareable apps.json deliverables.
---

Start with the analyst's question. Identify the observation, listing or series, period, provider and comparison the dashboard must support. For a personal dashboard, give the Workspace steps and exact widget settings. For a reusable dashboard, produce an App template JSON file the adopter can serve from their data connector. Work in the QOpenBB checkout when available.

## Match the installed interfaces

Use the browser-facing origin from the request or the running Workspace. A default local install uses `http://127.0.0.1:23003`. Fetch `/data/widgets.json` for available widget IDs and their parameters, and `/data/apps.json` for layouts that run on that installation. For example, the QOpenBB starter places FMP company financials beside a FRED series. The historical chart gallery supplies chart-state examples backed by fixed observations.

For each proposed data widget, check its catalog key, endpoint, parameter names, hidden defaults and row binding. Consult `/data/openapi.json` for the operation's HTTP contract and `/data/datasets.json` for annotated financial semantics. Join the connector base `<origin>/data` with the catalog endpoint exactly once. Preserve explicit provider selections, dates, units, currencies, and missing values. Keep provider keys in server configuration. When working offline, use the checkout's contracts and identify the installed catalog checks still needed.

## Deliver a dashboard

- **Personal workspace:** Start a new dashboard or open a bundled App as a starting point. Specify which widgets to add, the inputs to set, and any groups to link. Group parameters only when they mean the same thing. GDP's FRED series ID and an equity ticker can both be named `symbol`. Save with **Ctrl+Shift+S** and reopen the instance through **My Dashboards**.
- **Shareable template:** Return an `apps.json` array with a distinct App name and named tabs. In each tab, use the matching tab ID and a layout of `{i, x, y, w, h}` entries. Put the exact widget catalog key in `i`, and widget parameter overrides in `state.params`. Use an existing App's grid dimensions as a guide. Include only groups and renderer state the selected widgets support. The template travels across origins because it references catalog keys. Keep account-specific dashboard UUIDs and absolute data URLs out of the artifact.
- **New data requirement:** When the catalog has no suitable widget, identify the missing widget definition or route before promising it in the layout. An OpenAPI operation alone does not provide a Workspace widget. Keep installation and changes to a running service within the user's request.

For the catalog installation procedure and a working example, see the [dashboard authoring guide](../../../docs/custom-dashboards.md). For schemas, error handling and Swagger UI, see the [data API reference](../../../docs/reference/dashboard-data-api.md).

## Verify the result

Parse the JSON and resolve every layout and group widget ID against the target catalog. Check each parameter override against the widget and its operation. For a deployed template, confirm its name appears in the connector's Apps catalog alongside the bundled examples. Open it in Workspace, inspect a representative data response and its rendered value, change an input, save, and reopen the dashboard. Report which checks ran. Keep metadata-only checks distinct from provider access and browser save/reopen results.
