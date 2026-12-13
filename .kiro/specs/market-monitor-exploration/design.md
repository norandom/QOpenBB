# Explore selected data across QOpenBB dashboards

The [Workspace development mode spec](../workspace-dev-mode/requirements.md) supersedes the browser sign-in procedure below. Its original checks remain historical evidence.

## Overview

An analyst can select a period of rising real yields, open **Explore**, add a gold fund, inspect matching dates in a scatter plot and trace any point to both source observations. Closing returns to the selected yield observation. Saving creates a personal investigation. Neither action changes the original dashboard.

This design extends the [approved requirements](requirements.md). The [integration findings](research.md) explain which existing chart, widget and authentication interfaces support it.

## Boundary Commitments

### This Spec Owns

- One consistent entry into the existing Workspace editor from every bundled App, the linked selection, temporary edits and return journey.
- Market Monitor date controls, related news and reuse of signed, validated observations within one session.
- A separate optional local launcher action that creates an ordinary authenticated test session.

### Out of Boundary

Workspace retains authentication, dashboard ownership, persistence and chart families. Financial services retain input eligibility, units, comparison math, licensed exports and method verification. No new economic model, automatic causal explanation, public login bypass or external cache is introduced.

### Allowed Dependencies

Use the pinned React Workspace, existing AG Grid table and ECharts stack, Workspace company-document and modeling routes, Python gateway and isolated Compose verification tooling. Only validated source projections enter the editor. Only validated session context reaches the cache. Development tooling stays outside application images.

### Revalidation Triggers

Changes to editor writes, grouping, data identity, chart families or saved state require the cross-dashboard journey suite. Changes to source contracts, calendar windows, method bytes, entitlements, authentication or cache keys require signed acquisition, numerical replay and isolation checks. Changed image sets need fresh packaged evidence.

## Architecture

### Existing architecture and integration

Keep one shared chart lifecycle and one application editor. Mount a temporary native Workspace table inside a focusable full-content overlay. It receives real grid and widget contexts with local storage callbacks. The original widget remains mounted and inert behind the overlay. The overlay never takes a dashboard grid cell. This prevents a second chart implementation and keeps sidebar sizing independent of editing.

~~~mermaid
flowchart LR
    A[App adapter] --> B[Validated selection]
    B --> C[Temporary Workspace table]
    C <--> D[Chart editor and gallery]
    C <--> E[Source rows and checks]
    C --> F[Compatible research widget]
    F --> B
    C --> G[Save personal settings]
    C --> H[Return to origin]
    I[Signed Python acquisition] --> B
    I <--> J[Session memory]
    B --> K[Related news]
~~~

### Technology stack

| Layer | Existing implementation | Extension |
| --- | --- | --- |
| Workspace | React, TypeScript, chart sessions, EChartsHost, linked tables | Typed selection adapters, local editor state and scoped theme |
| Signed bridge | Workspace backend and private Python service | Optional session claim scoped to monitor operations |
| Analytics | Python Gateway and verified reads | Bounded in-memory reuse and request coalescing |
| Development | Owned Compose project and isolated browser | Explicit one-launch auto-login |

## System flows

### Select, investigate and return

| Analyst action | Visible result | State affected |
| --- | --- | --- |
| Select a point, table row or date interval | Linked observations highlight. The selection strip shows date bounds, included and excluded counts and **Explore**. | Selection only |
| Open **Explore** | The chosen rows appear in the existing editable chart and source table. The legend names the provider, field, units and period. | A temporary working copy |
| Filter dates, change fields or add a series | The chart, table, inspector and counts change together. An incompatible pairing explains why it cannot be drawn. | Working copy only |
| Switch to scatter and activate a point | Both exact observations, dates, scales, units and source links appear beside the chart. | Inspected group |
| Follow a compatible widget | The destination previews inherited and changed parameters. Back restores the previous investigation. | Local navigation stack |
| Reset, close or save | Reset restores the opening selection. Close restores focus and scroll. Save writes a new personal configuration. | The original dashboard remains unchanged |

The compact toolbar groups range presets, series, chart type, sources, focus and **Explore** in that order. At narrow widths the overflow menu retains keyboard actions. Show a short source caption outside the plot even when controls collapse. Source details expand to full attribution and the dated method. Use existing theme tokens and scoped styling for square panels, thin dividers, tabular figures and focus rings. Keep chart type choices in the existing gallery.

Navigation zoom and pan affect the viewport. An explicit range selection, linked table filter or preset changes the analytical subset. Label the effective range next to the chart and its calculation. Show **Apply to all tabs** only for the monitor's shared date window. Reset zoom and reset analysis have separate labels. Never reinterpret a fiscal-year category or a contract expiry as a daily date axis.

### From the seven bundled Apps

| App | Starting action and first investigation | Constraint to preserve |
| --- | --- | --- |
| Market Monitor | Select a real-yield range, add a gold fund and compare matched dates | Native series basis, calendar gaps and as-of cutoff |
| Annual Review | Select fiscal periods and compare a reported amount against its provider value | Fiscal period, report basis, sign, currency, scale, forecast boundary and residual |
| QOpenBB starter | Select a listing's income rows and switch measures in the editor | One listing and compatible statement periods |
| FRED | Filter observations and compare another series | Original institution, transformation and observation frequency |
| Company Research | Select peers and inspect the source of a cross-sectional point | Matched metric, date, listing and eligible peer set |
| Events and Documents | Select a release and compare actual with the eligible estimate | Publication time and estimate vintage, with a link back to the release |
| Historical Chart Gallery | Filter fixed rows and change the chart family | Historical label and fixed edition. Live data requires a new explicit investigation. |

## Requirements Traceability

| Requirements | Contract and component | Acceptance evidence |
| --- | --- | --- |
| 1.1, 1.2, 1.3, 1.4 | Local launcher and browser session | Local launch matrix and redaction scan |
| 2.1, 2.2, 2.3, 2.4 | Range controls and selection projection | Calendar fixtures and partial coverage |
| 3.1, 3.2, 3.3, 3.4 | Shared chart controls and selection activation | Keyboard, attribution, revision and layout checks |
| 4.1, 4.2, 4.3, 4.4, 4.5 | Temporary editor, alignment and personal settings | Editable round trip and matched pairs |
| 4.6, 4.7, 4.8 | App adapters and reversible widget handoff | Seven App journeys |
| 5.1, 5.2, 5.3, 5.4, 5.5 | Signed scope and bounded gateway cache | Call counts, cancellation, revocation and expiry |
| 6.1, 6.2, 6.3, 6.4, 6.5 | Listing news reader and topic binding | Dated headline, proxy and denial checks |
| 7.1, 7.2, 7.3, 7.4, 7.5 | Packaged verification and adoption inventory | Redacted browser receipts and independent numerical replay |

## Components and interfaces

### Selection and linked actions

Validate external inputs through the existing per-source contracts. The frontend projects only accepted rows into a typed view. Financial amounts retain their original decimal text. Numeric plotting coordinates are disposable.

~~~ts
type ObservationRef = Readonly<{
  source: string
  dataset: string
  field: string
  instrument: string
  period: string
  basis: string
  unit: string
  currency: string | null
  scale: string
  revision: string
  rowId: string
}>
type MarkBinding = Readonly<{
  markId: string
  refs: readonly [ObservationRef, ...ObservationRef[]]
  method: Readonly<{ id: string, digest: string }> | null
}>
type Action =
  | { kind: "inspect", revision: string, markId: string }
  | { kind: "filter", revision: string, rowIds: readonly string[] }
  | { kind: "follow", widgetId: string, revision: string }
  | { kind: "reset" | "back" | "close" }
~~~

An investigation contains an immutable opening snapshot, typed source metadata, cutoff with zone, current filters and bindings, an editor session and a return target. The target records App, tab, widget, active row, viewport, scroll and focus key. Derive a new view revision from input editions and effective selection on each edit. Reject late events and duplicate or unresolved row IDs. Reconcile selection by stable identifiers across copies. A missing selected point clears the inspector and announces its exclusion.

For a matched-date scatter plot, intersect eligible dates at the chosen frequency, show unmatched counts on each side and retain both source IDs per point. No forward fill or inferred frequency conversion. Use independent labeled axes for different units. An indexed overlay requires an existing verified method and a valid common base. A heatmap uses one compatible measure and basis per color scale. Retain blank cells for missing observations. Disable automatic aggregation that would sum ratios, prices, balances or incompatible units. The existing grouping projection must preserve all contributing source IDs or the action is unavailable.

### Existing editor and storage

Use AgChartView, the application chart session, LiveChartEditor, the dock and gallery inside a disposable widget context. Route all layout, chart, column and filter writes to an in-memory copy. Disable implicit saves, unauthorized downloads, global shortcuts and unintended data queries in the embedded table. Enter and Space activate the highlighted datum through the same revision check as pointer selection. The table remains a complete keyboard alternative.

**Save as personal copy** uses the existing permission-checked create flow. Persist a versioned recipe containing widget identifiers, allowed source parameters, field IDs, filters, chart settings, cutoff and requested ranges. Exclude credentials, cache identifiers, raw provider rows, transient selection objects and unrestricted URLs. Reopen through current grants and acquisition. Disclose a changed edition before presenting it as updated. A failed save keeps the working copy open. On logout or revocation clear protected data and pending navigation.

### Ranges and acquisition

Presets use calendar arithmetic on the selected end date. Preserve leap-day and month-end behavior. Clip only with visible coverage bounds. Request needed history and prior comparison anchors within registered provider limits. Keep anchors outside the visible subset distinct. Return a partial or unavailable state when bounds or calendars prevent validation. Locally filter complete loaded ranges. Changing a derived window requires the existing analytical evaluator to verify the new basis before display. Applying shared dates invalidates dependent panels across tabs.

For a scoped download freeze the current view revision, ordered source row IDs and filter exclusions. Evaluate the chart window with the selected scope and send that exact request, expected revision and scale to the existing signed export operation. Verify its entire response against the fresh window projection before selecting the ordered contributing marks for download. Tag the file with the window, source revisions, filters and excluded counts. Block duplicates, missing bindings, changed view or source revisions and combinations without complete export permission. No generic table download may bypass this check.

### Signed scope and bounded reuse

Workspace verifies each session and derives an opaque, domain-separated keyed digest of the verified session ID. Use the verified user token from GetCurrentUser only as transient input to the keyed digest. Include the lower-case 64-hex digest only as `monitor_scope` in the signed assertion for monitor routes. Recheck the same authenticated session through the existing account lookup after acquisition. Never store or log the token. The Python verifier accepts the optional validated claim alongside the subject. A valid legacy assertion without the claim uses uncached reads. Reject malformed claims. Never trust a browser-supplied scope. Keep HTTP responses private and non-cacheable.

The long-lived Python Gateway owns an in-process store around acquisition after grants checks. Use one process per local instance. Multiple processes require session affinity for a guaranteed hit. Use a proposed maximum of 64 successful reads per session and 64 MiB total serialized payload plus bounded metadata. Evict least recently used entries and skip oversized reads. Default lifetime is the shorter of 60 seconds and the next required refresh or known expiry. Disable reuse if provider terms disallow it.

Key by scope, subject, effective grant generation, provider, dataset, instrument, field, dates, cutoff, frequency, basis, currency, adjustment, transformation, calendar, method and guide revision. Keep source revision and original acquisition time on the entry. Reject a known revision change. Reuse an eligible containing range only when anchors and coverage are demonstrably complete. Recompute checks and projections for the requested range. Never retain failed or partial reads as complete.

Coalesce concurrent equivalent reads in the parent process. One canceled waiter cannot cancel another. Explicit and scheduled refresh advance the acquisition generation and bypass prior entries. Maintain one generation per session, instrument and provider across all dates, fields and transformations. Advance it before dispatch, invalidate all earlier ranges for that partition including containing and overlapping windows, and reject old completions for both display and insertion. Coalesce identical concurrent refreshes before allocating a generation. A failed refresh leaves prior observations available only as labeled prior data in an already authorized view. Use a single optional `X-QOpenBB-Refresh` header on evaluate only. Accept only `manual` or `scheduled`, reject duplicates and forward only this validated intent. Absence indicates an ordinary read. Refresh can request fresh evidence and cannot override provider budgets or permissions. Keep the financial body unchanged. Recheck grants and live Workspace session before responding. After logout or replacement the old scope becomes inaccessible and expires from memory. Exports bypass reuse and revalidate redistribution and revision. Diagnostics record counts and ages without session identifiers.

### Contextual reporting

Bind the existing company-document reader to the selected FMP listing. The news panel occupies a collapsible context area with an expanded view, preserving the default five-panel layout. For Macro or Commodities show a qualified topic feed only when registered. Otherwise let the analyst choose a related listing and display **Related listing** with its symbol and relationship. Never infer a topic from a ticker substring.

Use one listing per query, at most 31 calendar days ending at the earlier of the selected date and cutoff, and ten items per page within the existing limit. Show the effective interval. Validate publication time and zone, deduplicate by provider identity or canonical article link and sort descending. Exclude ambiguous times from cutoff claims. Present publisher text as plain text and validate external article destinations. Cancel obsolete requests and keep unavailable, denied, empty and retry states independent of financial panels.

### Local developer entry

Only the owned disposable launcher reads `QOPENBB_DEV_AUTO_LOGIN=1`. Require explicit development mode, fresh owned state, verified Compose project and container identities, loopback-only published ports and the exact local origin without redirects. Fail closed on ambiguous ownership, shared routes or nonlocal configuration. Pass the one-use launch input to the local browser helper on an inherited anonymous pipe. Read it once in memory, close the pipe and discard it after ordinary sign-in. Do not copy credentials into browser arguments, environment, links, screenshots, traces, console output or persistent browser state. Only the local process can initiate this action. The helper does not expose a network listener or accept forwarded launch requests. Launch a disposable browser profile through the normal sign-in path once. Keep the existing session checks and visible logout. No application route accepts a bypass flag. Release startup and reusable installations ignore this developer setting.

## File Structure Plan

Paths in the first table start at `vendor/workspace/terminalpro/src/`. The frontend owns display and selection. Existing financial registration and verification remain authoritative.

| Files | Change and responsibility |
| --- | --- |
| `lib/exploration/selection.ts`, `alignment.ts`, `recipe.ts` in the same directory | Add typed bindings, matched-row projection and allowlisted personal settings respectively |
| `components/General/Table/Chart/Explore.tsx`, `ExploreTable.tsx`, `explore.css` in the same directory | Add overlay navigation, isolated table context and scoped theme |
| `components/General/Table/Chart/AgChartView.tsx`, `components/General/Table/Chart/caller/useCallerSessionInputs.ts` | Connect the shared entry action and explicitly scoped editor inputs. Reuse the current application session and gallery. |
| `components/General/Table/Chart/echarts/chartKeyboardBinding.ts`, `components/General/Table/Chart/echarts/lifecycleKeyboard.ts` | Bind keyboard activation and synchronize the current datum |
| `components/Widgets/Monitor/History.tsx`, `Tables.tsx`, `Chain.tsx`, `macroContext.tsx` in that directory | Bind history, watchlist, term structure and macro comparisons to the common actions. Use the existing renderer for supported curves. |
| `components/Widgets/Monitor/selectionExport.ts`, `lib/exploration/exportRows.ts` | Reuse full response validation and add ordered selection, exclusions and revision checks before writing a file |
| `components/Widgets/Monitor/RangeControls.tsx`, `RelatedNews.tsx` in that directory | Add range actions and contextual reporting |
| `components/Widgets/CompanyDocuments/documentQuery.ts`, `components/Widgets/CompanyDocuments/useCompanyDocuments.ts` | Reuse the listing query policy and cancel requests on changed identity |
| `components/Widgets/EquityAnalysis/Chart.tsx`, `components/Widgets/CompanyResearch/PeerObservations.tsx`, `components/Widgets/EventsDocuments/Earnings.tsx` | Adapt annual evidence, peer rows and release pairs. Carry evidence identifiers from callers before rendering. |
| `lib/monitor/client.ts`, `lib/monitor/session.ts`, `lib/monitor/transport.ts` | Separate refresh intent, navigation reuse and request transport |
| `components/General/Table/AgGridTable.tsx` | Use the shared entry for starter, FRED and historical gallery tables. Retain the gallery's frozen identity. |

Backend and delivery paths use the indicated roots.

| Root | Files and responsibility |
| --- | --- |
| `vendor/workspace/backend-api/backend/` | Consume the existing GetCurrentUser result from `api/auth_helpers.py` unchanged. Add `api/monitor_session.py` for opaque scope and the final session recheck. Extend `api/modeling_identity.py` for the scoped assertion and `routers/modeling.py` for forwarding |
| `services/data-api/qopenbb_data/modeling/` | Extend `service/identity.py` and `service/ports.py` for verified optional scope, `service/monitor_http.py` for refresh intent and `monitor/gateway.py` for grant-checked reuse. Add `monitor/session_cache.py` for bounded acquisition state. |
| Repository | Add `verification/market-monitor/dev-local.py` and `verification/market-monitor/dev-login.mjs` for the developer command. Reuse ownership checks from `verification/modeling-journey/packaged.py` and keep its existing automated teardown separate. The developer command retains its owned project until explicit shutdown. Reuse `verification/market-monitor/session.mjs` with logging and traces disabled during login. |
| Repository | Extend `pipeline/qopenbb_ci/catalog_monitor.py` and `pipeline/qopenbb_ci/catalog_charts.py` for compatible widget metadata. Update `docs/market-monitor.md`, `docs/dashboard-design.md` and `docs/development.md` with verified interactions and operational settings. |
| Repository | Add `verification/market-monitor/exploration.mjs`, `tests/monitor/test_session_cache.py` and `tests/delivery/test_exploration.py`. Track checks in `.kiro/breadth.toml`, `.kiro/modeling-impact.toml` and both fork inventories before acceptance. |

## Data models and error handling

The investigation progresses from opening to ready, updating, blocked or closed. A new source selection clears incompatible values synchronously. A refresh may retain explicitly dated prior values for an unchanged, authorized identity. On blocked arithmetic display the mismatched inputs and suppress the affected conclusion. Failed renderers keep the source table accessible. A missing source adapter disables the incompatible action with an explanation and leaves that App's acceptance open.

The saved recipe uses schema version 1. Old dashboards without a recipe open unchanged. Unknown recipe versions preserve the saved original and show an unsupported-version message. A source change while exploring invalidates its dependent bindings. Return restores the current authorized parent context and announces changed coverage.

## Testing strategy and rollout

1. Prove a working vertical slice using Market Monitor and a native FRED table. Select a range, filter a source row, switch a family and inspect the resulting IDs. Assert zero parent writes even after shortcuts, close and browser navigation. Check a permitted personal save and fresh-session reopen.
2. Run the seven App journeys above against the exact catalog and pinned Workspace. Require a changed plotted subset, corresponding rows, independent source comparison, keyboard activation and return. Test duplicate dates, missing points, currency mismatches, leap days, forecast boundaries, mismatched revisions, failed renderer and denied export. Measure 1440 × 784 and 1920 × 1080 content plus a narrow stacked view and ten sidebar cycles.
3. Exercise two separate login scopes, simultaneous identical acquisitions, expiry, authorization loss during a request, manual and scheduled refresh, late completion and process restart. Measure upstream calls on Macro → Equities → Commodities → Macro. Require zero extra calls for the final eligible warm tab. Report upstream counts separately from browser requests. Race an older year read against a month refresh in both completion orders. Verify the stale year cannot satisfy a later month read. Compare an authorized filtered download with the exact source rows for all visible marks in each supported scale. Change the selection during export and require zero downloads.
4. Check live FMP company headlines, cutoff filtering, proxy labeling and independent failures. Keep unqualified macro or commodity topic coverage open. Verify local login with the flag enabled, disabled and rejected on nonlocal or reused state. Test forwarded launch attempts, sign-out, expired sessions and explicit relaunch. Check arguments, environment, logs and retained evidence for credential leakage. Confirm ordinary production authentication.
5. Freeze interfaces before assigning disjoint implementation work. Check changed production files against 400 physical lines, 300 logical units and 50 per function. Extract oversized responsibilities before modification. Run independent review, pinned fork inventory, isolated Chromium and Dagger candidate verification. Record the actual images, observed dates, results and remaining gaps. Publish only verified claims.

Roll out the optional signed scope reader before the issuer. Retain uncached operation for legacy sessions. Roll back the issuer before removing reader support. Retain original saved dashboards and disable new entry actions if the matching editor or service is unavailable. Revalidate every changed method document and digest together. No runtime change or new browser result is asserted by this design.
