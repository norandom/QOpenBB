# Market Monitor

An analyst opening QOpenBB 1.0 can inspect an issuer, a fund price or a FRED series. Scanning the macro backdrop, comparing equities and checking commodity exposures requires changing dashboards and reconstructing the comparison window.

The requested follow-up is **one saved QOpenBB dashboard with three dedicated full-screen tabs** in the order Macro, Equities, Commodities. Keep the dense Bloomberg-style monitor and keyboard workflow as close as practical within the existing QOpenBB shell. Preserve the analyst's context and make every transformation inspectable. The analyst owns the watchlist, hypotheses and conclusions.

## Boundary candidates

- Reuse the [financial dashboard standard](../../steering/financial-dashboards.md), [Workspace behavior](../../steering/workspace-experience.md) and [chart selection guide](../../../docs/dashboard-design.md#choose-a-visualization-by-question).
- [Market data integrations](../market-data-integrations/requirements.md) owns provider coverage. [Factor signals](../factor-signals/requirements.md) owns registered analytics. [Analyst Workspace](../analyst-workspace/requirements.md) owns shared controls, themes and persistence.
- This proposal owns the linked monitoring experience and the evidence required for each displayed observation. Keep the retired Commodities versus Technology story retired.
- The [v1.0.0 baseline](../../../docs/release-v1.md) is unchanged. This is a separate follow-up decision.

## Handoff for implementation planning

Carry forward the owner's preference for reusable React views within the QOpenBB fork and native Workspace tabs. Preserve the shell, menus and linking behavior. Evaluate the shared monitor, detail chart, context panel and evidence inspector against the visual references before choosing the layout mechanism. Avoid a separate HTML application.

For later implementation, include the [complexity checker and inventory](../../steering/complexity.md) with caps of 400 physical lines and 300 logical units per production file and 50 logical units per function. Keep the [breadth map](../../breadth.toml) at planned status until tests and evidence exist. The owner approved the requirements and [technical design](design.md). The owner approved the [implementation plan](tasks.md). Its checkboxes track independently reviewed work. See the [integration findings](research.md).
