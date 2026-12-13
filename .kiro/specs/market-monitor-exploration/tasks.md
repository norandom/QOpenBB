# Implementation plan for interactive exploration

The [Workspace development mode spec](../workspace-dev-mode/requirements.md) supersedes the browser sign-in procedure below. Its original checks remain historical evidence.

Follow the [approved design](design.md), [35 requirements](requirements.md) and [financial dashboard standard](../../steering/financial-dashboards.md). Each child targets one to three hours of engineering. Provider availability and external build queues are separate. Check a child only after independent review and fresh verification. Keep unverified coverage open.

## Execution rules

- Work in order. The only concurrent work is an adjacent pair marked (P) after its listed prerequisites pass. Join both results before advancing. Give each worker its exclusive [design files](design.md#file-structure-plan), frozen inputs, isolated tests, caps and check command. Use at most two implementers and one independent reviewer with the controller. Stop on an interface change.
- The controller owns shared contracts, fixtures, catalog, inventories, pins, commits and integration evidence. Serialize heavy checks and browser work under the [testing policy](../../steering/testing.md). Use [role assignments](../../steering/delegation.md) with available session models and report substitutions.
- For each maintained production change use the [portable checker](../../../docs/complexity.md#run-the-portable-gate) with current fork manifests. Limits are 400 physical lines per file, 300 logical units per applicable file and 50 per function. Extract cohesive responsibilities before changing an oversized module. Include styles and shipped configuration in the physical check.
- Each validation task is limited to tests and evidence unless a production responsibility is named. Reopen the owning task for a defect. The [breadth inventory](../../breadth.toml) distinguishes live, simulated, blocked and pending results. Never use a fixture to qualify a live feed.

## Exclusive parallel assignments

Paths are relative to `vendor/workspace/terminalpro/src/components/`. Each lane owns just its listed files and one separate test under `vendor/workspace/terminalpro/tests/unit/`. The controller completes shared caller, contract and fixture work before each pair, in 3.8, 5.6 and 6.7 respectively. If another file needs changes, pause the pair and have the controller integrate and review the prerequisite before resuming.

| Task | Writable components | Test |
| --- | --- | --- |
| 4.1 | `General/Table/AgGridTable.tsx` | `exploreFred.test.tsx` |
| 4.2 | `Widgets/Monitor/History.tsx`, `Widgets/Monitor/Tables.tsx` | `exploreMonitor.test.tsx` |
| 6.1 | `Widgets/Monitor/RangeControls.tsx` | `exploreRanges.test.tsx` |
| 6.2 | `Widgets/CompanyDocuments/documentQuery.ts`, `Widgets/CompanyDocuments/useCompanyDocuments.ts` | `exploreNews.test.tsx` |
| 7.1 | `Widgets/EquityAnalysis/Chart.tsx` | `exploreAnnual.test.tsx` |
| 7.2 | `Widgets/CompanyResearch/PeerObservations.tsx` | `explorePeers.test.tsx` |
| 7.3 | `Widgets/EventsDocuments/Earnings.tsx` | `exploreEvents.test.tsx` |
| 7.4 | `General/Table/AgGridTable.tsx` after 4.1 | `exploreTables.test.tsx` |

- [x] 1. Establish the development and evidence baseline
- [x] 1.1 Verify the toolchain and maintained scope
  - Restore the locked Python, Node, Bun, browser and Dagger environments and both source pins. Extend the existing checker inventories for exploration.
  - Show a clean baseline and failures for a missing fork manifest, an unlisted change and an over-limit fixture.
  - Verify Quality inventory against the 400/300/50 production limits.
  - _Boundary: Quality inventory_
  - _Requirements: 7.2, 7.5_

- [x] 1.2 Prepare the isolated Full Workspace test harness
  - Provision disposable storage, signed test sessions, separate grants, an isolated browser and redacted upstream counters. Inventory the actual seven Apps and provider routes.
  - Prove normal login and anonymous denial, record image identities and distinguish upstream calls from browser requests without retaining credentials.
  - Verify Packaged verification against the 400/300/50 production limits.
  - _Boundary: Packaged verification_
  - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5_

- [x] 1.3 Freeze the shared exploration fixtures
  - Capture synthetic dated, fiscal, paired, historical and denied inputs with expected selections, gaps, revisions and scope changes. Agree on the handoff and return fields with each consumer.
  - Reject a duplicate identity and a wrong edition. Preserve distinct input rows with equal dates and provide read-only examples for later checks.
  - Tests and evidence only. Production caps do not apply.
  - _Boundary: Selection and linked actions_
  - _Requirements: 3.3, 4.1, 4.3, 4.6, 5.3, 6.2_


- [x] 2. Make an isolated local launch convenient
- [x] 2.1 Restrict automatic entry to owned local projects
  - Read the explicit development flag only in the disposable launcher. Check project, containers, mounts, published ports and exact local origin before starting the helper.
  - Deny ambiguous ownership, reused state, redirects, public bindings and forwarded launch attempts. Confirm ordinary startup ignores the flag.
  - Verify Local developer entry against the 400/300/50 production limits.
  - _Boundary: Local developer entry_
  - _Depends: 1.2_
  - _Requirements: 1.1, 1.2, 1.3_

- [x] 2.2 Sign in once through the normal test account
  - Pass the launch input once through an inherited pipe. Open an isolated browser with recording disabled during login. Retain the owned project until explicit shutdown.
  - Verify logout stays logged out, expiry requires normal login and only a new enabled launch repeats automatic entry. Scan arguments, environment and evidence for secrets.
  - Verify Local developer entry against the 400/300/50 production limits.
  - _Boundary: Local developer entry_
  - _Requirements: 1.1, 1.3, 1.4, 7.1_


- [x] 3. Build the reusable investigation
- [x] 3.1 Bind marks to current observations
  - Project stable source identities, exact amounts, scales, units and method references. Retain every contributing row through groups and field changes.
  - Select a copied mark after sorting and recover its exact rows. Reject stale events, lost bindings and invalid arithmetic.
  - Verify Selection and linked actions against the 400/300/50 production limits.
  - _Boundary: Selection and linked actions_
  - _Depends: 1.3_
  - _Requirements: 3.3, 4.1, 4.4, 4.7_

- [x] 3.2 Host the existing editor in a temporary table
  - Mount the existing table, grid context, chart editor, gallery and dock in a full-content overlay. Keep the parent inert and redirect all automatic writes locally.
  - Change family, edit fields and use save shortcuts without modifying the parent, querying a default provider or enabling unauthorized download.
  - Verify Existing editor and storage against the 400/300/50 production limits.
  - _Boundary: Existing editor and storage_
  - _Requirements: 4.1, 4.2, 4.5, 4.6_

- [x] 3.3 Connect selection and filtering to the editor
  - Synchronize table filters, chart selections, excluded counts and inspector. Preserve exact input identities through aggregation and reject unsupported reductions.
  - Remove one row, inspect the changed plot and reset to the original subset. Announce exclusion of an inspected row.
  - Verify Selection and editor integration against the 400/300/50 production limits.
  - _Boundary: Selection and editor integration_
  - _Depends: 3.1, 3.2_
  - _Requirements: 3.3, 4.2, 4.4, 4.7_

- [x] 3.4 Add the common chart controls and scoped theme
  - Reuse the gallery, focus controls, navigation, source table and existing theme. Show series attribution, basis, units and dates outside the plot. Preserve narrow overflow access.
  - Verify zoom and pan retain the analytical subset. Reset restores the viewport. Both themes retain readable source labels and focus rings.
  - Verify Existing editor and storage against the 400/300/50 production limits.
  - _Boundary: Existing editor and storage_
  - _Requirements: 3.1, 3.2, 3.4, 4.6_

- [x] 3.5 Enable equivalent keyboard and pointer selection
  - Bind activation to the current highlighted datum through the shared lifecycle. Preserve editable fields, menu shortcuts and table alternatives.
  - Show identical observation IDs for keyboard, pointer and table selection after sorting and family changes.
  - Verify Selection and linked actions against the 400/300/50 production limits.
  - _Boundary: Selection and linked actions_
  - _Depends: 3.3_
  - _Requirements: 3.2, 3.3, 4.7_

- [x] 3.6 Align secondary series and compatible plots
  - Add and remove series. Offer eligible overlays, matched-date scatter plots and compatible heatmaps using the existing gallery.
  - Inspect both source rows for a pair. Demonstrate unmatched counts, blank gaps, differing units and refusal of unverified rebasing or aggregation.
  - Verify Selection and linked actions against the 400/300/50 production limits.
  - _Boundary: Selection and linked actions_
  - _Depends: 3.3_
  - _Requirements: 4.2, 4.3, 4.4, 4.7_

- [x] 3.7 Follow a selection to a research widget and back
  - Preview inherited fields and changes in basis or coverage. Route only to compatible widgets with current permission. Retain the tab, filters, focus key, scroll and selection at each step. On logout or revocation clear protected editor state, cancel pending navigation and invalidate outstanding replies.
  - Navigate two levels, return twice and close. Confirm no parent write and no unrelated data under the previous identity. Confirm a late reply cannot reopen a revoked investigation.
  - Verify Selection and editor integration against the 400/300/50 production limits.
  - _Boundary: Selection and editor integration_
  - _Depends: 3.3, 3.5_
  - _Requirements: 4.1, 4.2, 4.5, 4.8, 5.5_

- [x] 3.8 Persist only a personal investigation
  - Save a versioned, allowlisted recipe through personal creation. Resolve current rights and editions on reopen. Exclude provider payloads, tokens and arbitrary URLs.
  - Reopen a copy in a fresh session. Show changed coverage before accepting updates. Failed saves retain edits and unknown versions preserve the original. Freeze the shared editor entry and return callbacks for both initial adapters.
  - Verify Existing editor and storage against the 400/300/50 production limits.
  - _Boundary: Existing editor and storage_
  - _Depends: 3.6, 3.7_
  - _Requirements: 4.5, 4.8_


- [x] 4. Prove the shared workflow in Market Monitor and FRED
- [x] 4.1 (P) Connect native FRED table exploration
  - Bind the existing table entry to the selected FRED value column, original institution, frequency, transformation and dated rows. Limit changes to the native table adapter and its tests.
  - Filter a series and change fields. Verify plotted rows and institution against the fixture with no change to the original table.
  - Verify Native table adapter against the 400/300/50 production limits.
  - _Boundary: Native table adapter_
  - _Depends: 3.8_
  - _Requirements: 3.1, 4.1, 4.6, 4.7_

- [x] 4.2 (P) Connect Market Monitor history and row actions
  - Open the same editor from selected history marks and watchlist rows. Keep original checked values, comparison and cutoff. Own only monitor history and watchlist actions and tests.
  - Verify row and mark entry open identical observations. Damage a revision and require withholding.
  - Verify Monitor history adapter against the 400/300/50 production limits.
  - _Boundary: Monitor history adapter_
  - _Depends: 3.8_
  - _Requirements: 3.1, 3.3, 4.1, 4.6_

- [x] 4.3 Integrate both entry paths in the running Workspace
  - Wire the catalog and scoped styles in the pinned development setup. Open both paths, filter, switch family, inspect sources, follow a widget and restore the original view.
  - Record exact source IDs, zero implicit dashboard writes and a permitted personal copy reopened after login. Freeze this interface before other Apps adopt it.
  - Verify Editor and App integration against the 400/300/50 production limits.
  - _Boundary: Editor and App integration_
  - _Depends: 1.2, 4.1, 4.2_
  - _Requirements: 3.2, 3.4, 4.5, 4.6, 4.7, 4.8, 7.5_


- [x] 5. Reuse observations within an authenticated session
- [x] 5.1 Accept optional signed monitor scope in Python
  - Extend the verifier and principal for a validated monitor-only scope. Support legacy subject assertions without cache eligibility and retain private no-store responses.
  - Reject malformed or forged scope and demonstrate unchanged access checks for existing non-monitor operations.
  - Verify Signed scope reader against the 400/300/50 production limits.
  - _Boundary: Signed scope reader_
  - _Depends: 1.3_
  - _Requirements: 5.3, 5.5_

- [x] 5.2 Issue the verified session scope from Workspace
  - Derive an opaque keyed digest only after session verification. Issue it only for monitor calls and recheck the authenticated login following long requests.
  - Show separate scopes across replacement logins, no raw credentials in diagnostics and no protected response after mid-request revocation.
  - Verify Signed Workspace bridge against the 400/300/50 production limits.
  - _Boundary: Signed Workspace bridge_
  - _Depends: 5.1_
  - _Requirements: 1.4, 5.3, 5.5_

- [x] 5.3 Bound the lifetime and memory of eligible reads
  - Implement the approved per-session count, total memory ceiling, expiry and least-recent eviction in the long-lived analytics process. Preserve provenance and skip oversized, denied or partial entries.
  - Verify limits with controlled time and payload sizes. Demonstrate misses after expiry, grant changes and restart with no persistent writes.
  - Verify Gateway cache against the 400/300/50 production limits.
  - _Boundary: Gateway cache_
  - _Depends: 5.1_
  - _Requirements: 5.1, 5.2, 5.3, 5.4, 5.5_

- [x] 5.4 Coalesce reads and invalidate all ranges of a refreshed instrument
  - Share identical authorized acquisitions and separate waiter cancellation. Advance one generation per session, instrument and provider across all dates, fields and transformations.
  - Race a month refresh against a year acquisition in both completion orders. Check disjoint dates, another field, a changed transformation and duplicate concurrent refreshes. Show one equivalent upstream acquisition, no stale insertion and no superseded result displayed.
  - Verify Gateway cache against the 400/300/50 production limits.
  - _Boundary: Gateway cache_
  - _Requirements: 5.2, 5.3, 5.4, 5.5_

- [x] 5.5 Integrate cache eligibility with verified acquisition
  - Check grants and complete request identity before acquisition or reuse. Validate containing ranges and prior anchors. Recalculate projections from eligible evidence and bypass reuse for exports.
  - Show hits retain original timestamps and revisions. Alter cutoff, basis, source version or session and require fresh evidence. Reject redistribution after revocation.
  - Verify Gateway integration against the 400/300/50 production limits.
  - _Boundary: Gateway integration_
  - _Depends: 5.2, 5.4_
  - _Requirements: 5.1, 5.2, 5.3, 5.4, 5.5_

- [x] 5.6 Integrate manual and scheduled refresh end to end
  - Carry validated refresh intent from Workspace through the signed bridge to evaluation. Enforce provider budgets and display labeled prior data only while authorized.
  - Reject duplicate or invalid intent. Verify a warm return adds zero provider calls while manual and due scheduled refreshes acquire new evidence. Freeze caller inputs for date and news controls.
  - Verify Refresh integration against the 400/300/50 production limits.
  - _Boundary: Refresh integration_
  - _Depends: 4.3, 5.5_
  - _Requirements: 5.2, 5.4, 5.5, 7.3_


- [x] 6. Connect chart windows, evidence and reporting
- [x] 6.1 (P) Resolve dated chart presets
  - Offer 1M, 3M, 6M, YTD, 1Y, 3Y, 5Y and custom bounds anchored to the selected end date. Own only the range controls and their tests.
  - Check leap days, month ends and reset. Show actual first and last eligible dates and preserve cutoff. Exclude fiscal categories and contract expiries from calendar shortcuts.
  - Verify Range controls against the 400/300/50 production limits.
  - _Boundary: Range controls_
  - _Depends: 4.3, 5.6_
  - _Requirements: 2.1, 2.2, 2.3, 2.4_

- [x] 6.2 (P) Bind the existing FMP news reader to a topic
  - Use one eligible listing per request, bounded dates, ten stories per page and an explicit proxy relationship. Limit changes to listing query and reader code and tests.
  - Verify paging, deduplication, cutoff, time zone and cancellation. Exclude ambiguous historical timestamps and prevent a default listing from filling absent coverage.
  - Verify Company document reader against the 400/300/50 production limits.
  - _Boundary: Company document reader_
  - _Depends: 1.3, 5.6_
  - _Requirements: 6.2, 6.3, 6.4, 6.5_

- [x] 6.3 Integrate horizon changes with the selected calculation
  - Reuse loaded evidence for covered intervals and request additional history plus comparison anchors when needed. Revalidate calculations and prevent late replies from replacing the newer range.
  - Match chart, table, inspector and formula to the same window. Demonstrate visible limits for short history and that only explicit application changes all three tabs.
  - Verify Range and analytics integration against the 400/300/50 production limits.
  - _Boundary: Range and analytics integration_
  - _Depends: 6.1, 5.5_
  - _Requirements: 2.2, 2.3, 2.4, 3.3, 5.2_

- [x] 6.4 Export exactly the selected observations
  - Freeze the selected revision, row order and exclusions. Verify the complete permission-checked export before mapping it to the contributing rows.
  - Check all supported scales and exact row order. Require zero downloads on changed revision, missing bindings, revoked rights or changed filters during export.
  - Verify Scoped export integration against the 400/300/50 production limits.
  - _Boundary: Scoped export integration_
  - _Depends: 6.3, 5.5_
  - _Requirements: 2.3, 3.3, 4.4, 5.5_

- [x] 6.5 Integrate related news into each monitor tab
  - Add compact and expanded views with publisher, time and zone, headline, relevance and safe original links. Let the analyst choose or remove a proxy. Show the effective news interval.
  - Confirm newest-first results, keyboard access, late-response rejection and distinct missing, empty, denied and retry states. News failures leave verified charts usable.
  - Verify Contextual reporting integration against the 400/300/50 production limits.
  - _Boundary: Contextual reporting integration_
  - _Depends: 6.2, 6.3_
  - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5_

- [x] 6.6 Connect term structures and compact chart actions
  - Use the common host for supported macro and commodity plots. Offer equivalent row actions for compact marks. Keep actual tenor and expiry identities.
  - Check sparse curves and absent chains without fabricated points. Trace a selected comparison to both contributors or disclose the unavailable action.
  - Verify Monitor chart integration against the 400/300/50 production limits.
  - _Boundary: Monitor chart integration_
  - _Depends: 4.2, 6.3_
  - _Requirements: 3.1, 3.2, 3.3, 3.4, 4.6_

- [x] 6.7 Prepare shared caller inputs for the remaining Apps
  - Bind annual live and historical callers, peer research and release parents to the agreed evidence fields. Freeze shared table inputs and independent adapter fixtures before both pairs.
  - Verify each caller supplies stable source identities, correct basis and return targets. Reject missing identities in the controller tests.
  - Verify Controller integration against the 400/300/50 production limits.
  - _Boundary: Controller integration_
  - _Depends: 4.3, 6.6_
  - _Requirements: 3.3, 4.6, 4.8_


- [x] 7. Adopt the proven workflow across the remaining Apps
- [x] 7.1 (P) Connect Annual Review fiscal comparisons
  - Replace supported display-only plots with the shared chart path. Own only the annual chart and its dedicated test. Carry report and provider identities, sign, scale, currency and forecast status.
  - Select fiscal years and verify both source amounts and the signed residual. Prevent an assumption from appearing as an actual.
  - Verify Annual Review adapter against the 400/300/50 production limits.
  - _Boundary: Annual Review adapter_
  - _Depends: 4.3, 6.7_
  - _Requirements: 3.1, 3.3, 4.4, 4.6, 4.7_

- [x] 7.2 (P) Connect Company Research peer selections
  - Open a selected peer set in the editor. Own only peer observation components and focused tests. Preserve the listing, metric, eligibility and date.
  - Change the peer set, inspect the contributing observation and return to the original company. Explain incompatible periods.
  - Verify Company Research adapter against the 400/300/50 production limits.
  - _Boundary: Company Research adapter_
  - _Depends: 4.3, 6.7_
  - _Requirements: 3.3, 4.3, 4.6, 4.7, 4.8_

- [x] 7.3 (P) Connect Events and Documents release pairs
  - Bind existing earnings plots and table actions to release identity, publication timing and eligible estimate vintage. Own only earnings presentation and focused tests.
  - Activate a release, verify both inputs and follow the document link back. Withhold an ineligible estimate.
  - Verify Events adapter against the 400/300/50 production limits.
  - _Boundary: Events adapter_
  - _Depends: 7.1, 7.2_
  - _Requirements: 3.1, 3.3, 4.6, 4.8_

- [x] 7.4 (P) Connect starter and historical table sources
  - Extend only native table bindings and tests for starter statements and frozen gallery rows. Keep original company, periods and edition labels.
  - Change measures for one listing and filter gallery rows. Prove the historical view makes no live request and an explicit live investigation starts separately.
  - Verify Native table adapter against the 400/300/50 production limits.
  - _Boundary: Native table adapter_
  - _Depends: 4.1, 7.1, 7.2_
  - _Requirements: 3.1, 4.6, 4.7, 4.8, 7.5_

- [x] 7.5 Integrate the seven Apps with the installed catalog
  - Reconcile installed widget IDs, parameters, defaults, fields, families and reversible handoffs against the seven App templates. Fail unsupported mappings visibly.
  - Verify catalog tests reject mismatched source fields, missing entry actions and unsupported silent fallbacks. Existing personal copies open unchanged.
  - Verify Workspace catalog integration against the 400/300/50 production limits.
  - _Boundary: Workspace catalog integration_
  - _Depends: 7.3, 7.4, 6.5_
  - _Requirements: 3.4, 4.2, 4.6, 4.8, 7.5_


- [x] 8. Package and verify the complete interaction
- [x] 8.1 Run the portable contract and inventory checks
  - Register affected financial checks, browser evidence checks and application regressions in portable CI. Reconcile both fork manifests and breadth ownership. Update analyst and development guides with controls, limits and settings.
  - Require zero unmapped changes and demonstrate failure for a missing receipt or stale method digest. Run combined limits on shared modules and independent financial replay.
  - Verify Quality integration against the 400/300/50 production limits.
  - _Boundary: Quality integration_
  - _Depends: 2.2, 5.6, 6.4, 7.5_
  - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5_

- [x] 8.2 Build and install an isolated candidate
  - Publish reviewed producing revisions first, update pins and build the matched images with Dagger. Install via disposable Compose with the Python scope reader before the issuer.
  - Record all image identities and catalog bindings. Exercise rollback in reverse order and verify legacy sessions stay uncached. Restore the exact candidate before acceptance.
  - Verify Delivery integration against the 400/300/50 production limits.
  - _Boundary: Delivery integration_
  - _Depends: 8.1_
  - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5_

- [x] 8.3 Verify developer access and ordinary authentication
  - Exercise explicit launch, disabled and reused installations, rejected nonlocal requests, logout, expiry and ordinary signed deployment behavior.
  - Show no anonymous bypass or credentials in retained evidence. Verify shutdown touches only owned resources.
  - Tests and evidence only. Production caps do not apply.
  - _Boundary: Packaged access verification_
  - _Depends: 8.2, 2.2_
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 7.1_

- [x] 8.4 Measure warm navigation and isolation
  - Exercise Macro → Equities → Commodities → Macro on one serving process. Compare browser requests with redacted upstream counters. Repeat after explicit refresh, concurrent reads, logout, revocation and restart.
  - Verify zero extra calls on the eligible warm return, unchanged acquisition age origin and no access to a previous session's entries. Revoke access during widget handoff and sign out during acquisition. Confirm editor data and pending navigation clear and late replies cannot reopen the investigation.
  - Tests and evidence only. Production caps do not apply.
  - _Boundary: Packaged cache verification_
  - _Depends: 8.2, 5.6_
  - _Requirements: 5.1, 5.2, 5.3, 5.4, 5.5, 7.3_

- [x] 8.5 Trace a live investigation on each monitor tab
  - Capture a live observation per tab. Independently reproduce a changed window, comparison, linked source rows and calculation. Exercise a damaged response and recovery separately.
  - Compare displayed signs, amounts, dates and exclusions against the source. Keep authorized export evidence separate from controlled denial and fixture checks.
  - Tests and evidence only. Production caps do not apply.
  - _Boundary: Packaged monitor verification_
  - _Depends: 8.2, 6.4, 6.6_
  - _Requirements: 2.1, 2.2, 2.3, 2.4, 3.3, 4.3, 7.2_

- [x] 8.6 Exercise Market Monitor exploration on the candidate
  - Open the existing editor from a live selection on each tab, change the plotted subset and chart family, inspect exact source rows and attempt an incompatible comparison.
  - Verify the explanation and reversible return to the original selection with zero parent writes. Save a permitted personal copy and reopen it in a fresh signed session.
  - Tests and evidence only. Production caps do not apply.
  - _Boundary: Packaged editor verification_
  - _Depends: 8.2, 4.3_
  - _Requirements: 4.1, 4.2, 4.3, 4.5, 4.7, 4.8, 7.2, 7.5_

- [x] 8.7 Verify reporting coverage and cutoffs
  - Reconcile live company headlines, labeled proxy results and effective publication bounds with the provider. Exercise empty, delayed and denied replies independently.
  - Record native topic coverage separately and leave unqualified feeds open. Confirm headlines never alter calculations.
  - Tests and evidence only. Production caps do not apply.
  - _Boundary: Packaged news verification_
  - _Depends: 8.2, 6.5_
  - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 7.4_

- [x] 8.8 Exercise native table journeys in the browser
  - Filter starter income rows, switch FRED fields and change a historical gallery family using keyboard and pointer.
  - For each App verify a changed plotted subset, exact source rows and return to the initial selection. Keep the historical edition visible.
  - Tests and evidence only. Production caps do not apply.
  - _Boundary: Packaged table verification_
  - _Depends: 8.2, 7.4_
  - _Requirements: 3.1, 4.4, 4.6, 4.7, 7.5_

- [x] 8.9 Exercise specialist dashboard journeys in the browser
  - Trace Annual Review, Company Research and Events and Documents from a changed selection through the existing editor and an applicable research destination.
  - For each App record the new plotted subset, original evidence and reversible navigation. Verify no parent writes and reopen a permitted copy in a fresh session.
  - Tests and evidence only. Production caps do not apply.
  - _Boundary: Packaged research verification_
  - _Depends: 8.2, 7.5_
  - _Requirements: 3.3, 4.1, 4.2, 4.5, 4.6, 4.8, 7.5_

- [x] 8.10 Verify accessible layout and recovery
  - Measure 1440 × 784 and 1920 × 1080 content, narrow stacking, theme changes and ten sidebar cycles. Include keyboard overflow, failed renderer and denied save.
  - Confirm five default monitor panels at reference sizes, readable attribution, full width, source-table fallback and restored focus and scroll.
  - Tests and evidence only. Production caps do not apply.
  - _Boundary: Packaged layout verification_
  - _Depends: 8.2, 7.5_
  - _Requirements: 3.1, 3.2, 3.4, 4.5, 7.2, 7.5_

- [x] 8.11 Reconcile the candidate evidence and release limits
  - Validate redacted records against candidate identities, cutoff, methods, sources and all seven App journeys. Reconcile maintained checklists and actual test paths. Repeat the final combined size audit.
  - Block unresolved inconsistencies, missing core results and unsupported live claims. Record remaining gaps and distinguish candidate acceptance from publication.
  - Verify Final evidence integration against the 400/300/50 production limits.
  - _Boundary: Final evidence integration_
  - _Depends: 8.3, 8.4, 8.5, 8.6, 8.7, 8.8, 8.9, 8.10_
  - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5_

## Implementation Notes

- 1.1 Independent review passed. The pinned checkout measured 1168 files with zero errors or violations. Quality tests passed 241 with one skip and the Node checker passed 15. The isolated audit omitted unrelated local tool output.
- 1.2 The [signed baseline](../../../docs/reference/market-monitor-exploration-baseline.json) passed independent review. An isolated Full candidate with the Annual Review overlay verified all seven Apps, two anonymous denials and a single MSFT resolution producing two FMP acquisition requests. Eight Node tests and one Python test passed.
- 1.3 Workspace `de5b553` passed independent review, five fixture tests, strict TypeScript and Biome. All seven consumers adopt the frozen opening selection, mark bindings and return fields (App, tab, widget, active row, viewport, scroll and focus key). Runtime adoption remains subject to each journey.
- 2.1 Linux Docker Engine launch and stop passed on an isolated project. Anonymous monitor discovery returned 401. All 29 guard tests and the strict size audit passed independent review. Automatic browser entry follows in 2.2.
- 2.2 Independent review passed after a first-frame visibility regression. Six tests passed. A live disposable launch verified automatic sign-in, logout, denial after controlled expiry and zero remaining Pro sessions. Headless checks found no disposable credential in helper or browser arguments and environment, launcher output or service logs.
- 3.1 Workspace `8a672dc` passed independent re-review after a regression caught inspector loss across consecutive edits. All 14 exploration tests, focused strict TypeScript, Biome and 373-file complexity checks passed.
- 3.2 Workspace `be93692` passed independent review. An isolated Chromium run with synthetic prices exercised the real grid and canvas, changed family and field, checked shortcut isolation, restored focus and reopened the original. All 15 exploration tests and 15 inventory checks passed. Changed-file TypeScript and Biome passed with 376 files checked for complexity. The selection guard in `6e7cbf2` also passed independent review in both TypeScript modes. Unrelated fork diagnostics remain.
- 3.3 Workspace `aea6f83` passed independent re-review after correcting a false row exclusion for unsupported aggregation. Chromium verified a pointer selection, row ID, reverse sort, one and zero matching rows, plotted values and reset on synthetic inputs. Linked line, grouped bar and grouped column retain source identities. Other families require explicit projections. Passed 17 exploration tests, 41 receipt and inventory checks, targeted TypeScript, Biome and complexity across 383 files.
- 3.4 Workspace `51cb60b` passed independent review. Chromium verified attribution, zoom, pan, reset, point inspection and focus in the native canvas with synthetic data. Checked light and dark themes and widths of 390, 1024 and 1440 pixels. At 390 pixels the plot occupies the full width above the gallery. Passed 66 exploration, host and lifecycle tests, 23 inventory checks, targeted TypeScript, Biome and complexity across 391 files.
- 3.5 Workspace `c6c5d6d` passed independent review. Chromium verified matching row IDs and amounts for pointer, table, Enter and Space with synthetic observations after descending sort, switching to grouped columns and zooming. Passed 28 focused tests, 25 inventory checks, targeted TypeScript, Biome and complexity across 396 files.
- 3.6 Workspace `c4e3287` passed independent re-review after fixing a collision in numeric formatting. Headless Chromium verified exact source decimals in painted labels, tooltips and keyboard descriptions, add and remove, two separate scales, two paired dates, one unmatched date per side, both source IDs, refusal of incompatible units and six heatmap values with two blanks. Synthetic observations only. Controller reran 141 tests and 28 inventory checks. Independent checks included 356 renderer tests. Targeted TypeScript, Biome and complexity across 408 files passed.
- 3.7 Workspace `28c9184` passed independent review. Chromium exercised the native editable Research chart and Dated evidence dialogs, two Back actions, filter and focus restoration, permission denial and a late grant after revocation with synthetic inputs. Passed all 37 exploration tests and all five Research Story view tests after supplying the installed synthetic fixture, 32 inventory checks, targeted TypeScript, Biome and complexity across 413 files. Live grants remain for the adapter checks.
- 3.8 Workspace `adea4e7` passed independent re-review after corrections for concurrent saves and focus return. The signed disposable Workspace accepted one dashboard record with only recipe settings, preserving all other records. Workspace reconstructs owned folder links from parentId on read. Fresh signed Chromium sessions restored filters and chart type and required review of changed coverage using synthetic observations. Passed 43 exploration tests, 39 inventory checks, targeted TypeScript, Biome and complexity across 423 files. Installed App journeys remain open.
- 4.1 and 4.2 prerequisite. Paused both lanes to integrate the scoped FRED acquisition and projection helper plus the selected-row action slot in Workspace `10df73e`. Independent re-review and 13 tests passed after rejecting same-symbol responses with different effective queries. Strict-null TypeScript passed for all seven files. Default TypeScript retained 13 existing Monitor diagnostics. The inventory covered 428 files and 40 ownership tests passed.
- 4.1 Workspace `de7a6bf` passed independent re-review after adding date bounds and applicable currency. Native AG Grid tests verify filtering, changing fields and returning to the original cell. The paired gate passed 66 tests, Biome, strict-null TypeScript and complexity across 429 files.
- 4.2 Workspace `586ad88` passed independent re-review. Both monitor entry paths carry the same checked observations. The shared source action verifies row and edition and displays the opening amount in place. The regression proves that a provider correction cannot silently replace the inspected value. The paired 66-test gate covers access withdrawal and detached saved-query replay.
- 4.3 Workspace `431b989` passed independent re-review after restoring edits and failed-replay exit, and suppressing unchanged geometry writes. [Live browser evidence](../../../docs/reference/market-monitor-exploration-editor.json) covers the original Macro history, watchlist, FRED, dated evidence, explicit save, fresh login, changed coverage, minute autosave and unload. All paths produced zero implicit dashboard writes. Verified 116 Workspace tests, 12 Node checks, 42 ownership checks, Biome and complexity across 435 files. Two existing TypeScript diagnostics matched baseline. This development frontend ran on the disposable baseline services. The final candidate remains open.
- 5.1 The signed reader passed independent review and 143 identity, HTTP and source-impact checks, Ruff and the 435-file size gate. A valid legacy subject remains uncached. Malformed or forged scope fails authentication and responses retain private, no-store. Principal serialization and fingerprints exclude session scope.
- 5.2 Workspace `89dea78` passed independent review and all 97 isolated SQLite tests, Ruff and the 438-file size gate. Replacement logins receive different signed monitor scopes. The bridge withholds evaluation and export results after revocation or a failed account lookup. These checks used persisted test sessions and a simulated private upstream.
- 5.3 Independent review approved the memory store. All 36 cache and impact checks passed with Ruff and 439 production files checked. The store also bounds metadata at 4,096 entries across sessions.
- 5.4 Independent review approved shared acquisition and generation checks across all instrument ranges. Both completion orders, waiter cancellation and capacity passed within 40 cache and impact checks. Ruff and 440 production files passed.
- 5.5 Independent review reproduced a stale narrow window after a wider correction. The fix retires contradictory active and stored observations. Review then passed. Verified 376 monitor and impact checks, 79 configuration and Compose tests, Ruff and 443 production files. In the isolated development stack, unchanged and covered narrower windows added zero gateway reads for DFII10, SPY and MSFT. Cold and changed-cutoff windows each needed 1, 3 and 5 reads respectively. Twelve windows matched baseline row counts and revision behavior. Concurrent DFII10 and SPY calls shared acquisition.
- 5.6 Workspace `7b7f766` and modeling passed independent review after correcting proxy header preservation, access during transient failures and trusted refresh spacing. On isolated Chromium the five reads produced 1, 0, 1, 0 and 1 FRED calls. Duplicate or blank intent returned 422. A seven-second floor withheld early reads while retaining verified FRED access. All twelve development windows matched. Verified 392 monitor and impact checks, 18 routing and configuration checks, 98 SQLite tests, 38 Vitest tests, 15 Node tests and 451 production files. Four existing live.test.tsx type diagnostics remain. Candidate journeys are pending.
- 6.1 Workspace `bb11396` passed independent review, 17 preset and coverage tests, Biome and scoped TypeScript checks. The combined inventory checked 454 production files. Chart-local acquisition and calculation wiring follow in 6.3.
- 6.2 Workspace `0cc826d` passed independent re-review after preferring verified articles across duplicate timestamp groups and handling a missing endpoint. All 44 reader and widget tests, Biome, scoped TypeScript and 454 production files passed. Live MSFT and GLD samples each returned ten items with no publication offset. The hook keeps uncertain civil times separate from the verified cutoff results.
- 5.6 Layout correction in Workspace `d6527df` passed independent review. The previous six-series refresh expanded the toolbar from 36 to 124 pixels. The replacement preserved toolbar height and chart position at 390, 1024, 1440 and 1536 pixels in isolated Chromium. Coverage retains each timestamp. All seven component tests passed, with four unchanged type diagnostics in the existing fixture.
- 6.3 Workspace `f49cebd` passed independent re-review after separating shared breadth from the local chart publication. All 181 focused tests, scoped type checks, Biome and 458 production files passed. Signed development checks matched 2 December 8–9 DFII10 rows, source operands and the independently computed change with no new gateway reads. The 1M SPY action matched 20 rows with zero calls. For unverified-calendar windows DFII10 and WTI required another FRED read and showed the calculation limit.
- 6.4 Workspace `aca15cb` passed independent review, 223 tests and the 463-file audit. A controlled browser export narrowed three rows to one from both inspector and editor. Corrupting an unselected row blocked download. A pending filter edit produced zero files and an expected network abort recorded by diagnostics. Live FRED without redistribution produced zero files. The existing optional widget ID diagnostic matches the previous revision.
- 6.5 Workspace `566d5d7` passed independent re-review after separating absent registration from refused access, 27 focused checks, scoped TypeScript, Biome and a 466-file audit. Development Chromium matched FMP story links, ordering, publishers, layout and focus. SPY showed nine eligible unverified timestamps, then ten on December 4–9. Analyst-selected proxies returned nine for SPY on Macro and eight for XOM on Commodities. This does not qualify native topic feeds or publication zones.
- 6.6 Workspace `785ed7e` passed independent re-review after fixing keyboard focus on checked pairs. All 33 focused tests, scoped TypeScript, Biome and 471-file limits passed. Controlled Chromium selected both dated tenor inputs, withheld a missing point, resolved two expiry clicks to the spread sources and focused the near contract at Source table. Both canvases fit at 390 px. Unsupported research handoffs are disclosed.
- 6.7 Workspace `84f45e3` passed independent review and 37 combined tests, 50 inventory checks, 28 scoped TypeScript and Biome checks and the 491-file audit. Isolated package 94a2fe5d supplies three fiscal period ends per issuer. The native adapters distinguish the historical catalog from statement provenance. Active replay loads the editor on demand. A test-only grid animation caused late events after teardown and was disabled in the FRED harness.
- 6.7 Workspace `147afb8` links the annual chart to the fiscal source selector in both directions. Independent review, six tests, compiler checks and the combined audit passed.
- 6.7 Workspace `338551f` extracts unchanged peer observation detail for the bounded comparison adapter. Independent review, ten tests, compiler checks and the combined audit passed.
- 7.1 Workspace `a9d4346` passed independent review, six tests, typed checks and a 493-file audit. Isolated Chromium opened the archived SAP deferred tax series, selected FY2023, confirmed the parent at index zero and the signed EUR 1,952 million difference and opened all six contributing rows in the editor. Filtering is an editor action.
- 7.2 Workspace `ff0ba50` passed independent re-review, 34 tests, scoped compiler and Biome checks and the combined audit. The isolated live META and GOOGL journey opened both 2024-12-31 gross margin observations, excluded META, inspected GOOGL and restored focus and choices. The numeric adapter preserves parsed values and original strings when supplied. Explicit identity conflicts and unavailable saved choices block the action.
- 7.3 Workspace b954f60 reuses the themed earnings plot. Release marks and review conclusions require the same pre-publication vintage for comparisons. Independent extraction and adapter reviews passed. Combined 21 tests and nine-file TypeScript check passed, 495 files audited. The signed MSFT release showed only the 3.65 actual for July 30 2025, no inferred currency, scale, publication or estimate and restored focus. Eligible pairs and release document links were controlled checks.
- 7.4 Workspace 3ac082a passed independent re-review after omitting unknown frequency from the authorization snapshot. 21 tests, nine files type checked, 52 inventory tests and 495-file audit passed. Signed AAPL gallery Jan 2 2025 USD 243.85 matched with zero live reads and writes. Explicit separate Company Research tab loaded 20 AAPL prices when scrolled into view. Starter AAPL Sep 28 2024 USD 391035000000 matched and focus returned with no writes. Flow coverage unknown is labeled and unaligned. CDP recorded four canceled initial equity searches in starter, so full clean packaged diagnostics remain open.
- 7.5 Workspace a057120 passed independent re-review. Signed catalog verified 66 placements across seven Apps without changing producer metadata. Both provider defaults and saved chart field mappings are checked. Node 80 and Vitest 193 passed, 20 files type checked, strict audit 496 clean. Signed SAP annual comparison aligned three periods with both sources. Four additional starter charts matched raw MSFT and AAPL values with zero writes after removing passive template timestamps. CDP flagged four startup search cancellations separately. Live AAPL gallery link loaded 20 prices automatically, zero parent calls or writes.
- 8.1 Independent review passed. Provisional candidate manifests covered 1242 files with zero errors and violations. Expanded literal coverage by 59 changed paths with no waiver changes. The financial suite passed 436 checks including independent replay, catalog regeneration passed two and 138 CI, receipt, launch and mapping checks passed. Removed-receipt and changed-method probes failed as required. The vintage-aware packaged earnings check was collected only. Published-pin CI and packaged journeys remain open.
- 8.2 Independent review approved the seven rollout phases for Dagger build 0bfcb97. All 66 bindings restored. Two 14-row DFII10 reads made 1 and 1 gateway acquisition calls with the legacy issuer, then 1 and 0 with matching age and revision on the candidate. Passed 50 targeted checks and the corrected scoped wrong-key bridge test. Combined audit covered 1,243 files.
- 8.3 Candidate 0bfcb97 on Linux Docker and isolated Chromium 156.0.8078.4 passed explicit auto entry, logout, forced expiry and ordinary signed access. Disabled launch opened no browser. Anonymous owned and monitor reads returned 401 despite a setup session for signed seeding. Both temporary projects removed separately. No credentials in retained output, helper and browser arguments or environment, or service logs. Independent review approved 35 guard checks and signed trials.
- 8.1 Follow-up. The full isolated run exposed historical compatibility fixtures bound to db838cb and a pre-scope byte check. Portable CI now generates its candidate from HEAD. Both approved scope modules must pass current and reconstructed original digests. Independent review, 12 compatibility exercises and two focused checks passed.
- 8.4 Independent review approved the signed Dec 4–10 trip on 0bfcb97. All six Macro evaluations returned. Three unknown schedules required fresh evidence. DFII10, NFCI and STLFSI4 preserved acquisition times with zero additional reads. Parallel cold and warm FRED and SPY requests shared work within a session. Cold, return, manual, warm and restart measured 1/0/1/0/1. Logout during SPY acquisition yielded 401 for pending and repeat reads. Revoked widget handoff closed both frames. Fresh sessions acquired independently.
- 8.1 Follow-up. The internal HTTP test client timed out after three seconds during real subprocess evaluations. POST requests now allow the 60-second service deadline and five seconds for transport. The service and GET limits are unchanged. Independent review reproduced the timeout and passed all 30 affected tests.
- 8.5 Independent review approved 0bfcb97 signed source and editor comparisons. Dec 8–9 DFII10 and SPY/XLK yielded two native and four indexed rows. Dec 2–3 WTI yielded two native rows. A controlled malformed reply cleared the table and two signed rows recovered. Live redistribution was denied. Controlled damaged and allowed exports produced zero and one downloads. Separate legacy macro journey stopped at the DFII10 response wait.
- 8.8 Independent review approved signed chart keyboard activation and pointer inspection across Starter revenue (27 of 81), FRED PCE (2 of 1,628) and January 2025 AAPL (1 of 20). Each matched exact opening source identities and restored the original selection with zero implicit writes. Gallery made zero live data reads.
- 8.6 Independent review approved the signed five-entry journey. Filtered chart marks and linked source identity matched on all three monitor tabs. Incompatible heatmaps explained the missing second series. Macro history and FRED each saved a personal copy and reopened after fresh login. FRED required new coverage confirmation. No implicit writes across either reload.
- 8.7 Independent review approved the FMP MSFT listing and labeled SPY proxy for 9 November–9 December 2026 with an 11 December UTC cutoff. Ten articles each had unverified publication zones and zero were promoted to verified. A separate controlled trial kept the same numerical calculation digest through empty, denied, delayed and stale replies. The injected network failures appeared in diagnostics. Native Macro and Commodities reporting remains open.
- 8.10 Independent review approved the settled signed run with no cancellations. Five panels fit all tabs at 1440 × 784 and 1920 × 1080. Ten cycles retained full Monitor width and at least 97.7% annual width. Rapid switching canceled pending requests without collapse. At 390 px the keyboard controls and focus and scroll restoration passed. Controlled render failure preserved source inspection. The controlled save denial produced the expected 403 diagnostic.
- 8.9 Independent review approved exact chart, source and research return IDs for SAP.DE FY2023 tax, META/GOOGL 2024 gross margins and MSFT July 2025 earnings. Annual private copy reopened in a fresh session. No parent writes. The final peer trial waited for startup lookups before entering Company Research and completed without cancellations.
- 8.1 Follow-up. Three worker tests expired during process startup. Deadline checks now require proof of callback entry. Transfer checks synchronize on the first write. Independent review passed ten cases. All 21 failing nodes from the broader run passed on replay in 142.44 seconds. Production deadlines are unchanged.
- 8.11 Independent review approved the candidate-only release record. All 554 focused Python and 103 offline Node tests passed. Strict and combined inventories covered 389 and 1,250 files with no violations. The reviewed MSFT versus XLK capture matches ten FMP rows. The [release evidence](../../../docs/reference/market-monitor-exploration-release.json) records all seven journeys. Native macro and commodity headline coverage and live redistribution remain unverified. Publication is separate.
