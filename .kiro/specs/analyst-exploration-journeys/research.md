# Analyst exploration research

## Summary

Integration discovery covered the existing Workspace fork, installed definitions and the accepted [Market Monitor exploration](../market-monitor-exploration/design.md). The analyst needs to keep a question open while changing the monitor selection. A modal alone blocks that interaction. Use a temporary companion area alongside the monitor for Follow and retain the Explore dialog for focused analysis. A minimized investigation remains available in the companion area.

## Research log

| Question | Evidence | Consequence |
| --- | --- | --- |
| Can widget names determine the next analysis? | [Catalog](../../../contracts/widgets.json) contains both price and estimate widgets called Historical. FRED and equities both expose symbol. | Match definition identity, typed subject and parameter contract. Search names only for display. |
| Can the existing dialog follow a watchlist? | [Explore](../../../vendor/workspace/terminalpro/src/components/General/Table/Chart/Explore.tsx) isolates shortcuts in a dialog. [Research](../../../vendor/workspace/terminalpro/src/components/General/Table/Chart/ExploreResearch.tsx) limits successive visits. | Lift navigation above the dialog and keep only one focused editor mounted. |
| Can a dashboard group store a branch? | [Bindings](../../../vendor/workspace/terminalpro/src/components/Widgets/Helpers/useParamGroupBindings.ts) use widget context. [Query options](../../../vendor/workspace/terminalpro/src/components/General/Table/tableQueryOptions.ts) combine endpoint parameters and saved settings. | Reuse matching rules, isolate writes and check effective inputs including defaults. |
| Can existing saved copies carry a tree? | [Recipe](../../../vendor/workspace/terminalpro/src/lib/exploration/recipe.ts) accepts version 1 only. [Personal storage](../../../vendor/workspace/terminalpro/src/lib/exploration/personal.ts) checks ownership and sharing. | Dispatch by version inside the existing owner check. Preserve legacy reads and never rewrite on open. |

## Architecture pattern evaluation

A dashboard copy provides a new layout but loses ancestry. A browser history stack drops the other forward path after a fork. A parent reference per step and one preferred child per fork retain both with no graph library. The existing session and catalog remain authoritative.

## Design decisions

Use one selection contract for watchlist entries, rows, marks and ranges. Separate mutable follow subscriptions from fixed branch inputs. Use the existing table, chart, evidence and personal storage mechanisms. Only the mapping rules, temporary host and journey state are new. No external dependencies or provider changes are planned.

## Risks and mitigations

Catalog presence proves neither historical coverage nor export rights. Test each mapping against actual evidence, including missing metadata. Refuse unverifiable historical replay or export. Check the saved payload through the existing private dashboard round trip before enabling save. Validate native widget isolation by observing dashboard writes and linked requests while switching listings.

## References

The [brief](brief.md) distinguishes Bloomberg navigation and linking from the proposed QOpenBB branching behavior. The Kiro design workflow supplied integration discovery, synthesis and review checks. [Workspace conventions](../../steering/workspace-experience.md) and [financial dashboard rules](../../steering/financial-dashboards.md) govern interaction and evidence.
