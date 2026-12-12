# Market Monitor research and gap analysis

## Scope and evidence

This is an extension of QOpenBB Full at the [approved scope](requirements.md) in revision `a903a8f`. The three drawings establish visual targets. All 61 criteria still require implementation evidence. Three independent inspections covered shell persistence, source coverage and linked inspection. The December 12 discovery check read the running installation's four catalog documents under `/data` (apps, widgets, OpenAPI and datasets). Six Apps and 30 datasets appeared. No Market Monitor appeared. This check made no provider calls.

## Research log

### One saved surface

- `pipeline/qopenbb_ci/catalog.py` composes Apps. The events and documents factory shows how to register a bespoke renderer without a generic table endpoint. `deploy/setup/provision_render.py` creates instance IDs from tab, index and widget, inserting a single 40-column navigation bar. `deploy/setup/provision.py` preserves personal copies. The new template must pass through the same ID rewriting.
- In the Workspace fork, `terminalpro/src/routes/tab.tsx` remounts on route changes. `components/GridLayout.tsx` projects grid rows with fixed pitch. A saved height cannot express all viewport heights. The [layout regression record](../../../verification/starter-layout.md) makes fallback cells and narrow saves release cases. Use a scoped content slot identified by the actual seeded widget. Keep the saved desktop grid independent of measurement.
- `lib/state/app.ts` offers updateWidget(tabId, widget). Keep durable shared controls in one owner. Test editing that owner from another tab. The [WAI tab pattern](https://www.w3.org/WAI/ARIA/apg/patterns/tabs/) supports manual activation, useful when switching may incur network delay. Reuse shell navigation.
- ECharts lifecycle types in `components/General/Table/Chart/echarts/lifecycleTypes.ts` have specialized grouped-bar keyboard plans. There is no common observation identity. Couple marks to source rows by revision and key, with the data table usable through chart failure.

### Data and calculation

- Compare [registered operations](../../../contracts/routes.json) with [accepted examples](../../../docs/reference/cross-asset-inputs.json) and `tests/contracts/test_cross_asset_inputs.py`. Equity search, profile, historical and quote exist. The accepted fund receipts cover specific historical windows only. Preserve AMEX as supplied alongside documented Arca venue identity. Explicit splits-only daily closes exclude dividends.
- FRED series retrieval has no vintage selector here. [FRED real-time periods](https://fred.stlouisfed.org/docs/api/fred/realtime_period.html) default to today and [observations](https://fred.stlouisfed.org/docs/api/fred/series_observations.html) can carry vintage constraints upstream. An observation date filter cannot establish historical knowledge. Count metadata and observations against provider budgets. Use the register's display institution when validated, preserving unknown source fields. WTI classification stays unresolved. Henry Hub has spot evidence.
- Under `services/data-api/qopenbb_data/modeling/service/`, `story_acquisition.py` limits pairs and real yields. `story_schedule.py` has 2026 Arca coverage. Neither can establish every venue, weekly release or delay. `acquisition_http.py` can merge access errors. Keep safe distinctions when available. `runs_v2_http.py` is read-only. Add isolated monitor operations behind the existing signed identity boundary.
- The [modeling overlay](../../../deploy/compose.modeling.yaml) supplies a private listener, key material and internal data origin absent from the base pair. The [Full setup](../../../deploy/setup/compose.full.yaml) already extends that overlay. Its provisioner checks registered models before seeding, which cannot establish monitor schema compatibility. The Workspace bridge enforces limits and authentication. Verify deployment explicitly. Catalog discovery alone cannot prove this path.

## Gap map

| Requirements | Existing asset | Gap and consequence |
| --- | --- | --- |
| 1, 8 | Native tabs, instance IDs, saved copies | Missing shared window and full-height projection. Constraint on editing protected copies. |
| 2 | Six macro candidates | Missing complete schedules. Unknown vintage, matched tenors and releases. Keep dated changes available. |
| 3 | Listing operations and four funds | Missing stock qualification and destination guard. Unknown index membership and sector evidence. |
| 4 | Two EIA measures and two funds | Missing contract chain and settlement terms. Preserve separate exposure groups. |
| 5 | Theme, charts and data tables | Missing linked mark identity and measured compact layout. |
| 6 | Provider policy and session bridge | Constraint on timing, throttling and authorization. Unknown redistribution rights default to withheld. |
| 7 | Method guide and verification patterns | Missing independent implementation, document binding and render parity checks. |

## Alternatives and recommendation

| Approach | Benefit | Cost | Effort and risk |
| --- | --- | --- | --- |
| Extend individual native grid widgets | Existing editing and resizing | Many queries and independent selections can disagree | L, one to two weeks for a prototype, high reconciliation risk |
| Build a standalone terminal | Complete control of geometry | Duplicates authentication, routing, persistence and delivery | XL, over two weeks, high integration risk |
| Native tabs with one shared renderer and authenticated evaluation | One consistent selection and evidence path, retained shell | Requires a measured layout seam and private service delivery | XL, over two weeks for core acceptance, medium integration risk |

Adopt the third option. Generalize observation identity, effective dates, formatting and verification once. Keep macro comparisons, listing cohorts and settlement compatibility separate. Avoid a new chart engine, generic formula language, second navigation store and persistent result cache. The [dashboard guide](../../../docs/dashboard-design.md), [financial dashboard rules](../../steering/financial-dashboards.md), dashboard and financial modeling skills informed this choice.

## Questions to resolve with evidence

Qualify source calendars and delays for each supported interval, confirm which entitlements permit export and prove exact listing resolution at each destination. Missing evidence narrows the available result. The [coverage boundary](../../../docs/market-monitor.md#coverage-and-release-boundaries) keeps optional feeds outside core acceptance. Estimates exclude procurement and new upstream providers.
