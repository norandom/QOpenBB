# Analyst exploration journeys

Market Monitor opens a selected observation in the main chart work area. The [chart exploration design](native-chart-flow.md) specifies how the Workspace chart controls, widget search and temporary branches fit together.

## Overview

An analyst can scan listings with price and news following the monitor, park a separate MSFT income investigation and return to the exact revenue observations after looking at AAPL.

### Goals

Expose compatible installed widgets through Explore, show the financial effect of each transition and keep alternative paths available during navigation and personal replay.

### Non-Goals

This design preserves the current dashboard layout, financial calculations and chart families. It does not promise that every installed widget supports exploration.

## Boundary Commitments

### This Spec Owns

Workspace owns selection capture, destination matching, transfer previews, temporary rendering, follow subscriptions, branch history, return and versioned personal replay. It enforces existing access and export decisions at those boundaries.

### Out of Boundary

Provider acquisition policy, new feeds, entitlement decisions, shared editing, authentication, deployment configuration and changes to dashboard definitions remain with their current owners.

### Allowed Dependencies

Use the active Workspace widget catalog, existing company group validation, table query and rendering paths, Monitor state, Explore selection, alignment and export helpers, current access checks and owner-only personal storage. Use the existing React, TypeScript, Zod, AG Grid and ECharts stack. No additional service, package or database is required.

### Revalidation Triggers

Recheck mappings on catalog, parameter, provider, listing or evidence changes. Repeat isolation and return tests after changes to group updates, dashboard synchronization or editor controls. Repeat legacy replay, ownership and export tests on storage, grant or revision changes. A missing upstream capability blocks that mapping until separately resolved.

## Architecture

### Existing Architecture Analysis

Explore already carries selected rows into Research chart and Dated evidence. The nested handoff stops after a subsequent visit. The Widget Library normally adds definitions to a dashboard. Parameter groups normally operate on dashboard members. Neither operation should persist a temporary investigation.

### Architecture Pattern & Boundary Map

Keep one session per originating Workspace view above the Explore dialog. Its companion area remains usable alongside the monitor. The dialog edits the active step. Minimizing closes the dialog and retains the tree. Returning ends the temporary investigation.

```mermaid
flowchart LR
    Monitor --> JourneyHost
    Table --> JourneyHost
    JourneyHost --> Transfer
    Catalog --> Transfer
    Transfer --> History
    JourneyHost --> Follow
    Follow --> Destination
    History --> Destination
    Destination --> Widgets
    Destination --> Evidence
    History --> JourneyRecipe
    JourneyRecipe --> Personal
```

### Technology Stack

React owns view lifecycle. A typed reducer owns navigation. Zod validates persisted records and untrusted inputs. Existing query helpers acquire rows for native widget views. Existing chart and grid controls render selections. No new global dashboard state is introduced.

## File Structure Plan

Paths below are relative to `vendor/workspace/terminalpro/src/` unless marked repository root.

### Directory Structure

| New path | Responsibility |
| --- | --- |
| `lib/exploration/journey/transfer.ts` | Transfer validates subject, destination and proposed input changes |
| `lib/exploration/journey/mappings.ts` | Transfer maps installed IDs to typed inputs and eligible outputs |
| `lib/exploration/journey/history.ts` | History reducer stores ancestry, editor snapshots and return state |
| `lib/exploration/journey/follow.ts` | Follow handles group subscriptions and response generations |
| `lib/exploration/journey/evidence.ts` | Evidence validates coverage, source identity, revisions and export scope |
| `lib/exploration/journey/recipe.ts` | JourneyRecipe validates and serializes private version 2 trees |
| `components/General/Table/Chart/JourneyHost.tsx` | JourneyHost manages companion area, editor and focus lifecycle |
| `components/General/Table/Chart/JourneyMenu.tsx` | JourneyHost search, preview, confirmation and branch navigation |
| `components/General/Table/Chart/JourneyDestination.tsx` | Destination binds native widget controls to temporary inputs and rows |
| `verification/market-monitor/journeys.test.mjs` (repository root) | Contract, transition and saved fixture tests |
| `verification/market-monitor/journeys.mjs` (repository root) | Browser journey, request and write observations |

### Modified Files

| Path | Change |
| --- | --- |
| `components/Widgets/Monitor/Surface.tsx` | Mount JourneyHost alongside the monitor and publish confirmed selections |
| `components/Widgets/Monitor/Equities.tsx` | Expose row actions with verified listing and focus target |
| `components/General/Table/TableExploration.tsx` | Supply table selections and stable return targets |
| `components/General/Table/Chart/ExploreEntry.tsx` | Route entry and owner-checked reopening to the appropriate session |
| `components/General/Table/Chart/Explore.tsx` | Capture editor state and distinguish minimize from return |
| `components/General/Table/Chart/ExploreTable.tsx` | Capture local editor transactions and restore the active step through the existing widget context override |
| `components/General/Table/Chart/ExploreResearch.tsx` | Replace nested visit limit with navigation actions |
| `components/General/Table/Chart/ExploreResearchWidget.tsx` | Route mark and evidence selections back to JourneyHost |
| `components/General/Table/Chart/ExploreCopy.tsx` | Save an explicit personal tree and retain single-copy support |
| `components/General/Table/Chart/ExploreExport.tsx` | Recheck active selection and export rights |
| `lib/exploration/personal.ts` | Dispatch validated private records by version inside ownership checks |
| `.kiro/breadth.toml` (repository root) | Register verified criteria, test paths and evidence at acceptance |

## System Flows

```mermaid
sequenceDiagram
    participant Analyst
    participant JourneyHost
    participant Transfer
    participant History
    participant Destination
    Analyst->>JourneyHost: Select MSFT and choose Income
    JourneyHost->>Transfer: Resolve installed definition and inputs
    Transfer-->>Analyst: Show fiscal basis and changed window
    Analyst->>JourneyHost: Confirm annual periods
    JourneyHost->>History: Capture parent and create child
    History->>Destination: Acquire annual income
    Destination-->>Analyst: Display verified periods and units
    Analyst->>History: Chart revenue then inspect evidence
    Analyst->>History: Return to Income and open Ratios
    History-->>Analyst: Retain both children
```

Follow runs independently. Link Historical and Company News in the companion area. Branch from the confirmed MSFT selection. Minimize the editor, select AAPL and reopen the MSFT branch. The companion views display AAPL or an explicit loading or failure state. The investigation retains its original subject.

## Requirements Traceability

| Criteria | Components | Observable check |
| --- | --- | --- |
| 1.1, 1.2 | JourneyHost, Transfer | Four entry types resolve eligible installed destinations |
| 1.3, 1.4, 1.5 | Transfer, Destination | Preview precedes queries and blocked choices preserve the view |
| 2.1, 2.2, 2.4 | Follow, Destination | Named members update, reject stale replies and detach safely |
| 2.3 | History, Follow | Independent MSFT settings survive AAPL |
| 3.1, 3.2, 3.3 | Transfer | Preserve compatible values and confirm semantic changes |
| 3.4, 3.5, 3.6 | Evidence, Destination | Trace comparisons, isolate current data and classify failures |
| 4.1, 4.2, 4.3 | History, JourneyHost | Revisit revenue, evidence and Ratios with restored state |
| 4.4, 4.5 | JourneyHost, History | Keyboard return respects later dashboard edits |
| 4.6 | Evidence, History | Changed observations require review |
| 5.1, 5.2 | JourneyRecipe | Save a private tree without raw responses or secrets |
| 5.3, 5.4 | JourneyRecipe, Evidence | Reacquire on open and isolate unavailable steps |
| 5.5 | Evidence | Export only authorized rows at the verified revision |

## Components and Interfaces

| Component | Criteria | Inbound | Outbound | External |
| --- | --- | --- | --- | --- |
| JourneyHost | 1.1, 4.5 | Monitor and Table P0 | Transfer, History, Follow P0 | Workspace focus conventions P1 |
| Transfer | 1.2, 3.1 | JourneyHost P0 | Destination plan P0 | Catalog and access P0 |
| Follow | 2.1, 2.2 | Confirmed selection P0 | Destination P0 | Group validation P0 |
| History | 2.3, 4.1 | JourneyHost P0 | Step snapshot P0 | None |
| Destination | 1.5, 3.6 | Follow or History P0 | Evidence P0 | Native widget controls and query helpers P0 |
| Evidence | 3.4, 5.5 | Destination P0 | Verified selection P0 | Current access and redistribution decisions P0 |
| JourneyRecipe | 5.1, 5.3 | History P0 | Validated tree P0 | Personal storage P0 |

### Service interfaces

All operations are local. Result types distinguish refusal from success. Inputs below refer to the domain records defined in Data Models.

```ts
type Failure = "incompatible" | "missing" | "denied" | "temporary" |
  "changed" | "cutoff" | "invalid"
type Result<T> = { ok: true, value: T } | { ok: false, reason: Failure }
interface Transfer {
  discover(input: Selection, catalog: readonly Definition[]): readonly Choice[]
  preview(input: Selection, choice: Choice, edits: Inputs): Result<Plan>
}
interface Destination {
  open(plan: ConfirmedPlan, signal: AbortSignal): Promise<Result<DestinationReceipt>>
}
interface Evidence {
  verify(expected: Stamp, current: SelectionView): Result<Stamp>
  exportRows(step: Step, rows: readonly ObservationRef[]): Promise<Result<Blob>>
}
interface JourneyRecipe {
  encode(tree: Tree): Result<SavedTree>
  decode(input: unknown): Result<SavedTree>
}
```

A DestinationReceipt carries either a verified numeric SelectionView with its source stamp or the native Company News document projection with its revision. The acquisition binds each receipt to the confirmed query, verified subject and current grant. Numeric chart and comparison actions require the numeric variant. News views retain their native document controls.

### Transfer and Destination

Search the intersection of installed definitions, verified mappings and current discovery grants. Hide undiscoverable definitions. Explain disabled choices only when visible. Validate parameter names, allowed values and effective defaults against the installed definition before querying. Never select by title. Keep the two existing local research views alongside searchable installed choices.

| Installed ID or local action | Mapping and confirmation |
| --- | --- |
| `qopenbb_market_monitor` | Capture verified listing or series, selected field, period, window and provenance |
| `equity_price_historical_fmp_obb` | Resolve listing to provider symbol, dates, interval and price adjustment |
| `news_company_fmp_obb` | Carry listing and supported dates, disclose shorter coverage and paging |
| `equity_fundamental_income_fmp_obb` | Confirm fiscal period and count, identify annual revenue by verified field |
| `equity_fundamental_ratios_fmp_obb` | Retain compatible fiscal period and count, disclose trailing basis separately |
| `economy_fred_series_fred_obb` | Carry series, dates, frequency, aggregation and transformation. Require explicit listing selection for an equity proxy |
| Chart editor, Research chart, Dated evidence | Reuse authorized selected observations and preserve each contributing row reference |

Preview lists retained values, changed or dropped values, missing choices and whether acquisition is required. Block unresolved identities. Require confirmation for material changes, including provider defaults. Bind confirmation to source stamp, definition and effective parameters. Revalidate on open. Cancel leaves the parent intact. A historical cutoff requires verified availability as of that instant. An end date alone cannot establish it. Offer current data only in a distinct labeled branch after consent.

Destination uses an isolated widget instance with the installed definition, scoped query parameters and local change handlers. Use the same widget context override as ExploreTable with a temporary instance ID per step. Reuse existing table query options, grid, chart editor and research controls. Route selection changes through Transfer. Disable dashboard mutation, background dashboard sync and unguarded export actions in this scope. Unsupported controls stay unavailable until their isolation is demonstrated.

### Follow event contract

Link displays each participating view and followed input. For the first pair only the verified listing follows. Keep each view's dates and filters local. Reuse company group validation without registering temporary widgets in persisted groups. Emit one in-memory event per confirmed change with group ID, listing identity and increasing generation. Ignore duplicate generations. Invalidate previous results before rendering the new heading. Abort older requests and accept completion only for the current member, generation, subject, effective inputs and access context. Each member confirms independently. Detach unsubscribes, invalidates pending work and retains the last confirmed selection. If none exists, show an unselected view. Branch copies confirmed inputs without a subscription.

### History state management

JourneyHost dispatches typed actions to a pure reducer. Before leaving a step, capture its editor state. Opening a destination appends a child and marks it preferred. Back moves to the parent. Forward follows the preferred child. Breadcrumbs select an ancestor and remember the route just traversed. A sibling menu lists every child by subject, widget and field. Selecting a sibling updates preference without removing other children. Navigation never appends a duplicate visit.

On restore, revalidate access and stamp before exposing rows. Reapply the window, chart settings, filters and stable row references before restoring scroll and focus. If a target is missing, focus the step heading and announce the change. Return restores the source tab, row, window and focus only where the corresponding dashboard state has not changed since departure. Use view-local restoration and skip removed targets. Preserve deliberate dashboard edits. Minimize restores focus to the companion launcher. Escape closes the innermost menu before the editor. Use labeled buttons, visible focus, keyboard selection, a named breadcrumb navigation region and announced loading or blocked states.

### Implementation Notes

- Integration starts with read-only MSFT to Income and chart traversal. Add sibling navigation and linked companions before enabling personal save.
- Validate installed IDs and response semantics independently. Keep the existing direct Explore path for sources without a journey mapping.
- Late responses can arrive after dismissal. Dispose subscriptions, abort work and invalidate the session generation on return, logout or origin removal.

## Data Models

### Domain Model

A Selection contains a discriminated listing or series identity, field, selected row references, period, source stamp and typed inputs. A listing includes provider symbol and verified market identity. A series includes institution, dataset and series key. Inputs allow only mapped dates, range, cutoff, benchmark, frequency, basis, adjustment, unit, currency, scale, period, limit and destination-specific typed controls. Missing values remain explicit.

A Definition is an installed widget ID with validated parameter schema and current availability. A Choice identifies a local action or definition and optional visible incompatibility. A Plan records effective inputs, missing values, material differences and acquisition mode. Only a complete, accepted, still-current plan becomes a ConfirmedPlan.

### Logical Data Model

A Tree has one root, an active step ID and a map of steps. A Step contains its ID, optional parent, preferred child, destination, selection, stamp and editor snapshot. Derive children from parent IDs. A snapshot holds axes, chart type, comparison, filters, selected keys, window, scroll offsets and a logical focus target. Keep the dashboard return target and live follow subscriptions outside the tree.

A Stamp identifies source, dataset, revision, coverage, cutoff and selected row identities. ObservationRef uses the existing selection provenance, including observation period and field. SelectionView remains the existing runtime evidence view. Chart transforms retain contributor references, flags for unmatched dates and separate incompatible units. Never infer zero from missing data or silently rescale series.

### Physical Data Model

SavedTree version 2 uses the existing private personal widget storage field. Store only owner-permitted destination IDs, parent and preferred child IDs, active ID, mapped inputs, field and selection keys, permitted stamp metadata and editor settings. Use strict schemas with bounded strings, arrays and total payload under the existing storage limit. Reject duplicates, cycles, unreachable steps, invalid preferred children, unknown keys and invalid active IDs. Exclude amounts, raw rows, arbitrary URLs, credentials, session handles, DOM references and caches. Keep version 1 records on the existing reader.

### Data Contracts and Integration

Explicit save creates a private copy through the existing ownership flow. Show success only after owner-only readback validates the saved record. Keep the working tree on failure. Reopen checks ownership, sharing status, installed definitions and access for each step. Reacquire active evidence before display and other eligible steps on first visit. Missing or denied steps become neutral placeholders. Evaluate descendants independently using their permitted inputs. Block dependent steps when a required source is unavailable. Replayed steps are detached until explicitly linked.

## Error Handling

### Error Strategy

Keep navigation available when a step fails. A changed stamp blocks replacement until the analyst reviews the source, coverage and revision difference and confirms a new selection. If no revision can be verified, do not claim identical evidence.

### Error Categories and Responses

| State | Response |
| --- | --- |
| Incompatible or invalid | Explain the field conflict or unreadable copy. Preserve the original and issue no substitute query |
| Missing | Distinguish an unavailable widget from an empty authorized result |
| Denied | Clear protected rows and derived labels immediately. Preserve only permitted navigation and suppress retry |
| Temporary | Offer retry only if access still permits it and the failure is recoverable |
| Changed or cutoff | Block stale results and export. Offer review or a separate current view where eligible |

### Monitoring

Use existing diagnostics for action, destination class, outcome and stale completion counts. Omit symbols, selection values, evidence and personal identifiers. Record test request counts and dashboard writes separately from deliberate saves.

## Testing Strategy

| Level | Criteria | Required evidence |
| --- | --- | --- |
| Contract | 1.1–1.5, 3.1–3.3 | Exercise watchlist, row, range and mark capture. Distinguish the two Historical IDs, require DFII10 proxy choice, preview annual basis and shorter news coverage, assert no request on cancel or mismatch |
| Reducer and integration | 2.1–2.4 | Resolve MSFT after AAPL, detach during loading, verify member labels, last confirmed identity and independent filters |
| Evidence | 3.4–3.6, 4.6, 5.5 | Trace chart and comparison values to rows. Vary dates, units, cutoff, revision and export permission. Verify selected subset and refuse changed downloads |
| Browser | 4.1–4.5 | Keyboard-only Equities to Income to annual revenue to Dated evidence. Open Ratios from Income, revisit both paths, minimize, switch listing and return. Verify focus, scroll, filters, explicit edits and zero exploration writes to source |
| Persistence | 5.1–5.4 | Inspect payload, round-trip a private tree in a fresh session, replay a legacy copy, reject malformed ancestry, revoke one step and verify an authorized sibling remains usable |

Use isolated background Playwright with bounded workers and captured request, focus and visual evidence. Run existing exploration regressions. Distinguish fixture checks from verified provider coverage. Before acceptance update the complexity checker inventory and verify the 400 physical lines per file, 300 logical units per file and 50 per function caps for maintained production code. Record executed checks in the breadth inventory only after verification.

## Security Considerations

Treat saved data and client catalog entries as untrusted. Resolve destinations through the current installed definition and authorized query path. Check access again at display and download. Intersect requested row keys with the active verified selection and reject any mismatch. Require current redistribution permission and matching revision at delivery. Cancel and discard protected work on revocation.

## Performance and Scalability

Search locally without fetching provider data. Mount only the active editor and visible linked views. Store step metadata separately from transient rows and reuse authorized cached observations only while stamps match. Test rapid switches and repeated navigation for duplicate requests and lingering subscriptions.

## Migration Strategy

Verify the private storage round trip and legacy reader first. Enable new saves only after the reader recognizes both versions. Existing copies need no conversion. A rollback leaves version 2 records intact and the legacy reader reports an unsupported version. Retain the original Explore controls if journey integration is unavailable.
