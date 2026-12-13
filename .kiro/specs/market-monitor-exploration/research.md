# Exploration research and decisions

## Summary

This extension uses the installed Workspace chart system. The [inventory](brief.md) records the local catalog. The seven Apps are Annual Review, QOpenBB starter, FRED, Company Research, Events and Documents, Market Monitor and the dated historical chart gallery. This is a source and interface review. Interaction acceptance remains open.

The QOpenBB dashboard skill supplied the catalog and layout checks. The financial modeling skill supplied the distinction between observed inputs, derived findings and method versions. Apply the [chart guide](../../../docs/dashboard-design.md#choose-a-visualization-by-question) when offering compatible chart types. The Kiro extension review used the available dashboard, Workspace, complexity, testing and delivery guidance. The optional product, tech and structure files were absent.

## Research log

Paths below start in the [Workspace frontend](../../../vendor/workspace/terminalpro/src/components/), the [Workspace backend](../../../vendor/workspace/backend-api/backend/) or the [modeling service](../../../services/data-api/qopenbb_data/modeling/).

| Question | Observed behavior | Consequence |
| --- | --- | --- |
| Can one styling overlay provide editing? | Widgets/Monitor/History.tsx, Widgets/EventsDocuments/Earnings.tsx and Widgets/ResearchStoryChart.tsx use EChartsHost. Widgets/EquityAnalysis/Chart.tsx and some monitor curves use SVG. | Styling alone cannot supply linked grid selection, change fields or save editor state. Migrate supported analytical plots to the shared host. |
| Where does editing live? | General/Table/Chart/AgChartView.tsx uses the application session, caller dock and gallery. The caller reads grid and widget contexts. Setup projections retain sourceRowIds. | Open an isolated table widget with actual contexts and route edits to temporary state. Prove persistence isolation before adding adapters. |
| What can a keyboard user do? | The chart lifecycle forwards datum IDs. Keyboard navigation highlights points. Enter and Space currently lack equivalent selection in chartKeyboardBinding.ts. The Cartesian navigator disables brushing. | Add activation through the shared lifecycle. Use explicit range selection and linked table filters. Keep navigation zoom distinct. |
| Can the existing monitor hold data across tabs? | Widgets/Monitor/Live.tsx clears its live session on unmount. Its weak projection cache requires the original snapshot. Gateway receives a new reader subprocess per acquisition. | Put bounded reuse at the long-lived Python gateway. Recompute the requested view from eligible observations. |
| Is the existing identity sufficient? | routers/modeling.py forwards an assertion for a user. api/auth_helpers.py checks a session UUID used as a bearer credential. service/ports.py carries only a subject. | A user key spans logins and a raw session key exposes credentials. Derive a signed opaque session scope after authentication. |
| Is topic news available? | The [installed contract](../../../vendor/workspace/terminalpro/src/utils/nativeStorySchema.ts) is listing-specific. | Preserve explicit relevance and actual coverage. A selected producer’s news cannot establish a commodity-wide event. |

## Architecture pattern evaluation

| Approach | Decision | Reason |
| --- | --- | --- |
| A separate editor per dashboard | Reject | Commands, interaction state and source identity would drift. |
| Change the original dashboard on each exploration | Reject | The existing editor writes widget settings. A temporary comparison could alter a shared template. |
| Existing editor in a temporary Workspace table | Adopt | Preserves current chart families, controls and mapping semantics. Only adapters and temporary state isolation are new. |
| Browser response cache or external store | Reject | The former bypasses current checks if used alone. The latter exceeds the session-only scope. |

## Design decisions and risks

Use one selection contract for native tables, verified snapshots and identified historical examples. Retain the source-specific validation and existing chart session. Reuse the installed chart engine, grid, controls and company-document reader without new dependencies. Only the analyst’s explicit save can write persistent exploration settings.

The main risks are editor writes escaping the temporary context, selection drift after aggregation, and stale entitlements. Test these at the context, revision and signed gateway boundaries before expanding dashboard coverage. Treat the [existing renderer status](../../../docs/echarts-status.md) as the limit of previously accepted functionality. Earlier browser receipts do not validate this extension.
