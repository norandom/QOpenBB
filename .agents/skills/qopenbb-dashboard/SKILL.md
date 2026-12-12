---
name: qopenbb-dashboard
description: Design, implement or review a QOpenBB financial research dashboard using the SAP annual review layout, the Workspace widget catalog and verified evidence. Use for native React dashboards, reusable apps.json templates and personal Workspace recipes.
---

Read [global financial dashboard steering](../../../.kiro/steering/financial-dashboards.md) first. Use it for the layout, palette, ingestion and mathematical checks, method links, failure handling and release criteria. Follow the [Annual cash flow review](../../../docs/issuer-review.md) for a working example.

For a derived measure, use the [financial modeling skill](../qopenbb-financial-modeling/SKILL.md) and identify the installed method before building the view. For visual selection, use the [existing chart guide](../../../docs/dashboard-design.md#choose-a-visualization-by-question) and its denominator rules.

## Match the installed interfaces

Use the browser-facing origin from the request or the running Workspace. A default local install uses `http://127.0.0.1:23003`. Fetch `/data/widgets.json` for available widget IDs and their parameters, and `/data/apps.json` for layouts that run on that installation. The QOpenBB starter opens with income, company context, cash flow and balance sheet for one listing. Its macro series live on a separate tab. The historical chart gallery supplies chart-state examples backed by fixed observations.

For each proposed data widget, check its catalog key, endpoint, parameter names, hidden defaults and row binding. Consult `/data/openapi.json` for the operation's HTTP contract and `/data/datasets.json` for annotated financial semantics. Join the connector base `<origin>/data` with the catalog endpoint exactly once. Preserve explicit provider selections, dates, units, currencies, and missing values. Keep provider keys in server configuration. When working offline, use the checkout's contracts and identify the installed catalog checks still needed.

## Bind a native chart to its source rows

For a native table widget, copy a working style from the [chart gallery](../../../docs/chart-gallery.md) and replace the gallery's fields with fields returned by the chosen endpoint. Set `state.chartView.enabled` and `state.storage.showSourceTable` to true. Put the plotted fields and currency first in `state.columnState.default`. Set compact widths for the category and first plotted value. Clear an inherited pin if it would push those fields off screen. Match the type and ordered category/value fields in `chartView.cellRangeCols[chartType]` and `chartModel.cellRange.columns`. Retain the chart family's options structure. Supply enough observations to tell the story and sort time in the reading direction. See the [annual revenue example](../../../docs/examples/company-income.apps.json).

## Deliver a dashboard

- **Native workspace implementation.** Keep linked chart, comparison, source details and checks in one React widget when the Full fork owns the experience. Read one payload with the effective query context. On refresh or selection change, clear the prior result while awaiting validation. Reject inconsistent identity, dates, signs, arithmetic, method or frozen digest before dependent panels draw. Render missing and withheld states with their actual reason. Use the same evidence checks for a native catalog layout when its supported interactions cover the review.
- **Personal workspace.** Start a new dashboard or open a bundled App. Specify the widgets, effective inputs and linking groups. Group parameters only when their semantics match. GDP's FRED series ID and an equity ticker can both be named `symbol`. Save with **Ctrl+Shift+S** and reopen through **My Dashboards**.
- **Shareable template.** Return an `apps.json` array with a distinct App name and named tabs. In each tab, use the matching tab ID and layout entries `{i, x, y, w, h}`. Set `i` to the exact widget catalog key and put overrides in `state.params`. Include only groups and renderer state the widgets support. Use catalog references so the template travels across origins. Keep account-specific dashboard IDs and absolute data URLs out of the template.
- **New data requirement.** Identify the missing catalog definition or data route and wire it within the requested scope. The layout needs a catalog widget as well as an API operation.

For the catalog installation procedure and a working example, see the [dashboard authoring guide](../../../docs/custom-dashboards.md). For schemas, error handling and Swagger UI, see the [data API reference](../../../docs/reference/dashboard-data-api.md).

## Verify the result

Run the [global verification steps](../../../.kiro/steering/financial-dashboards.md#prove-the-join-in-the-running-product) on the installed App. Use the [dashboard acceptance examples](../../../docs/dashboard-design.md#accept-a-dashboard-in-workspace) and [background verification policy](../../../.kiro/steering/testing.md). Report the covered comparisons and outstanding evidence.
