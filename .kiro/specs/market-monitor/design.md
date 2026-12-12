# Market Monitor technical design

## Overview

Give an analyst one saved QOpenBB Full App with three native tabs in order **Macro · Equities · Commodities**. Open Macro on first use. Each tab mounts one instance of the same React renderer. Its monitor, history, source observations, context and Verify panels share one checked result. Changing a date changes the research window everywhere. Changing a listing leaves the other tabs' choices intact.

The [visual references](../../../docs/market-monitor.md) and [method revision 1](../../../docs/market-monitor-methods.md) define the acceptance target. The [gap analysis](research.md) explains the integration choices. This design proposes interfaces. It confers no feed approval.

## Boundary Commitments

### This Spec Owns

- The template, monitor-specific layout and saved state, keyboard behavior, linked inspection, destination guard and export.
- The authenticated monitor projection from installed operations, date alignment, descriptive calculations, independent checks and binding to the guide.
- Evidence for the three core screens and explicit withholding for unqualified capabilities.

### Out of Boundary

Workspace owns routing, authentication, user copies and general grid behavior. Market data integrations owns feed onboarding, identity evidence and licenses. Factor signals owns registered model runs. Annual Review owns valuation. Exclude new vendor connectivity, trading, portfolio advice, inferred futures rolls and issuer calculations.

### Allowed Dependencies

The catalog may declare only renderer identity and configuration. The renderer consumes shell state, the pinned monitor contract and theme. The session bridge calls only the private modeling listener. Its monitor service reads approved operations from the installed data API. Calculation and verification depend only on immutable inputs and reviewed method definitions. Neither imports the other. Upstream providers know nothing about panel structure.

### Revalidation Triggers

Recheck all consumers on schema, guide, rounding or identity changes. Requalify affected rows on feed, schedule, access or adjustment changes. Repeat navigation and persistence on shell, template or fork pin changes. Repeat origin and isolation tests on image, bridge or policy changes.

## Requirements Traceability

| Requirement | Summary | Components | Interfaces | Flows |
| --- | --- | --- | --- | --- |
| 1.1, 1.2, 1.5 | Native tab order, links and access | Template, Surface | SavedMonitor | Open |
| 1.3, 1.4, 1.6 | Shared controls and panel focus | Surface, Session | Window, View | Open, Inspect |
| 2.1, 2.2, 2.3 | Macro identity and cadence | Acquisition, Macro, Inspector | Observation | Evaluate, Inspect |
| 2.4, 2.5, 2.6, 2.7 | Curves, releases and fallback | Macro, Calculator | Capability, Finding | Evaluate |
| 3.1, 3.2 | Resolve and group listings | Acquisition, Equities | Candidate, Observation | Resolve |
| 3.3, 3.4, 3.5, 3.6 | Comparison, breadth and sectors | Equities, Calculator | Cohort, Finding | Evaluate |
| 3.7, 3.8 | Safe issuer navigation | Handoff | Intent | Inspect |
| 4.1, 4.2, 4.3 | Separate exposures | Commodities, Acquisition | Observation | Resolve |
| 4.4, 4.5, 4.6, 4.7, 4.8 | Expiry, spread and gaps | Commodities, Calculator | Capability, Finding | Evaluate |
| 5.1, 5.2, 5.7, 5.8 | Density, compact layout and theme | Surface, Inspector | View | Open |
| 5.3, 5.4, 5.5, 5.6 | Scoped commands and marks | Surface, Session, Inspector | Mark | Inspect |
| 6.1, 6.2, 6.3, 6.8, 6.9 | Source and availability | Acquisition, Inspector | Observation | Resolve, Evaluate |
| 6.4, 6.5, 6.6, 6.7 | Recovery and sequencing | Session, Gateway | Request, Snapshot | Refresh |
| 7.1, 7.2, 7.3 | Method and proof | Calculator, Checker, Inspector | Finding | Evaluate, Inspect |
| 7.4, 7.5, 7.6 | Presentation parity and blocking | Checker, Inspector | Display, Finding | Inspect, Release |
| 7.7, 7.8 | Recompute and export | Session, Gateway, Inspector | Snapshot, Export | Refresh, Export |
| 8.1, 8.2, 8.3, 8.5 | Personal copies and restoration | Template, Surface, Session | SavedMonitor | Open, Release |
| 8.4, 8.6, 8.7 | Access and evidence gates | Gateway, Acquisition | Capability, Snapshot | Open, Release |

## Architecture

### Existing stack and extension

Use the fork's Node 24, React 18, TypeScript 5, Zustand 4, Zod 4, TanStack Query 5 and ECharts 6. Keep Python 3.13, FastAPI 0.143 and Pydantic 2.14 in the data service environment. Use the existing Workspace Python environment for forwarding. Pin exact versions through the existing locks. No additional runtime library or database.

Use native navigation and one measured content slot per monitor tab. Independent grid tiles would split selection and acquisition state. Keep calculations behind the signed session bridge because saved access and provider rights can differ. Use a separate stateless operation with its own schema version. Preserve existing evaluation and saved-run contracts.

```mermaid
flowchart LR
    Template --> Surface
    Surface --> Session
    Session --> Gateway
    Gateway --> Acquisition
    Acquisition --> DataAPI
    Acquisition --> Calculator
    Acquisition --> Checker
    Calculator --> CheckerResult
    Checker --> CheckerResult
    CheckerResult --> Gateway
    Gateway --> Session
    Session --> Inspector
    Inspector --> Handoff
```

Arrows show messages. CheckerResult denotes the comparison inside Gateway. DataAPI is the existing provider boundary. The checker receives the same original validated records independently of the calculation output.

## File Structure Plan

Paths below describe intended changes. Paths under the fork belong to its own revision. New modules have a single owner.

| Component | Paths and responsibility |
| --- | --- |
| Template | Add `pipeline/qopenbb_ci/catalog_monitor.py` for the template. Wire `pipeline/qopenbb_ci/catalog.py` and `pipeline/qopenbb_ci/catalog_cli.py`. Regenerate `contracts/apps.json`, `contracts/widgets.json`, `contracts/catalog-report.json` and `contracts/hashes.json` as affected. Exercise existing `deploy/setup/provision_render.py` ID rewriting. Delegate monitor compatibility checks from `deploy/setup/provision.py` to new `deploy/setup/provision_monitor.py` before seeding. |
| Surface | Under `vendor/workspace/terminalpro/src/`, register in `components/Widget.tsx`, delegate monitor sizing in `components/GridLayout.tsx`. Add `components/Widgets/Monitor/Surface.tsx`, `surface.css` and `keys.ts` in that Monitor directory for geometry and commands. |
| Session | Under `vendor/workspace/terminalpro/src/lib/monitor/`, add `state.ts` for persistence, `client.ts` for transport and refresh, `contract.ts` for validation. |
| Macro, Equities, Commodities | Under `vendor/workspace/terminalpro/src/components/Widgets/Monitor/`, add `Macro.tsx`, `Equities.tsx`, `Commodities.tsx` for the three distinct group and context panels. |
| Inspector | Same Monitor directory, add `Inspector.tsx` for evidence, `History.tsx` for marks and tables, `display.ts` for shared display records. Extend `vendor/workspace/terminalpro/src/components/General/Table/Chart/echarts/EChartsHost.tsx` and sibling `lifecycleTypes.ts` with an optional datum selection callback. Resolve opaque keys to revision-bound marks in History. |
| Handoff | Add `vendor/workspace/terminalpro/src/lib/monitor/intent.ts`. Guard destination mounting in `components/Widget.tsx` under that source root before Company Research or `components/Widgets/EquityAnalysis/AnnualReview.tsx` resolves defaults. |
| Gateway | Extend `vendor/workspace/backend-api/backend/routers/modeling.py` with explicit forwarded operations. Mount `services/data-api/qopenbb_data/modeling/service/monitor_http.py` in sibling `http.py`. Add `modeling/monitor/contracts.py` and `modeling/monitor/export.py` under `services/data-api/qopenbb_data/`. |
| Acquisition | Under `services/data-api/qopenbb_data/modeling/monitor/`, add `sources.py` for allowed queries, `observations.py` for normalization, `schedule.py` for date resolution and `calendars.json` for reviewed schedule references and coverage. |
| Calculator | Same Python monitor directory, add `changes.py`, `cohorts.py` and `curves.py` for arithmetic, eligibility sets and matched comparisons. |
| Checker | Add `services/data-api/qopenbb_data/modeling/verification/monitor.py` for independent reconstruction and `monitor_dates.py` alongside it for calendar checks. |
| Contract and delivery | Add `pipeline/qopenbb_ci/monitor_documents.py` and `contracts/consumers/monitor-v1.json` for schema and guide digests. Include inputs via `pipeline/qopenbb_ci/runtime_inputs.py` and `.dagger/src/qopenbb/modeling.py`. Update the fork pin in `sources.lock.json`. Test `deploy/setup/compose.full.yaml` extending `deploy/compose.modeling.yaml` over root `compose.yaml`. |
| Quality and evidence | Check `tools/quality/complexity.py` coverage and update affected `.kiro/complexity/qopenbb.json`, `data-api.json`, `workspace.json`. Add `tests/contracts/test_monitor.py`, `tests/delivery/test_monitor_origin.py`, `tests/monitor/test_methods.py`, `vendor/workspace/terminalpro/tests/integration/monitor.test.tsx` and `verification/market_monitor.py`. Record reviewed results in `verification/market-monitor.md` and `.kiro/breadth.toml`. |
| Documentation | Maintain `docs/market-monitor.md`, `docs/market-monitor-methods.md`, `docs/index.md` and `docs/roadmap.md` with release scope and evidence. |

## Components and Interfaces

P0 dependencies are necessary for the stated operation. P1 dependencies can degrade independently. P2 requires additional provider qualification.

| Component | Domain and intent | Requirements | Inbound → outbound | Contract |
| --- | --- | --- | --- | --- |
| Template | Catalog and seeding | 1, 8 | Catalog → provisioner P0 | SavedMonitor |
| Surface | Layout and focus | 1, 5, 8 | Native tab → Session P0 | View |
| Session | Context and ordering | 1, 5–8 | Surface → Gateway P0 | Request, Snapshot |
| Macro | Economic groups | 2 | Session → Inspector P0, releases P2 | Observation |
| Equities | Listings and breadth | 3 | Session → Inspector P0, sectors P2 | Cohort |
| Commodities | Exposure groups | 4 | Session → Inspector P0, chains P2 | Capability |
| Inspector | History and Verify | 2–7 | Session → ECharts P1, Handoff P1 | Mark, Display |
| Handoff | Exact issuer transition | 3 | Stock row → destination P1 | Intent |
| Gateway | Access and response assembly | 6–8 | Session → identity P0, Acquisition P0 | Request, Export |
| Acquisition | Source identity and dates | 2–4, 6 | Gateway → data API P0, each provider P1 | Candidate, Observation |
| Calculator | Derived measures | 2–4, 7 | Gateway → validated records P0 | Finding |
| Checker | Independent reconstruction | 7, 8 | Gateway → original receipts P0 | Finding |

### Template, Surface and Session

Template emits one App with three stable tab roles and one typed monitor widget per tab. Accept the monitor slot only for a valid template marker, role and single matching widget instance after provisioning. Keep the existing navigation bar once. Use actual tab and widget IDs for saving, never the display title. Render the remaining measured content rectangle through the normal widget lifecycle. Other grids retain their own paths. An invalid mapping shows a repair state with no fallback cell.

At 1440 × 784 reserve 72 CSS px total for native strip and common controls. Split remaining space into 450 px upper, 6 px gutter and 256 px lower. Split usable width 62/38 with a 6 px gutter. Use sticky identity and headers, 31 px rows, 14 px tabular right-aligned signed numbers and 12 px minimum metadata. Show nine or more supplied rows and five source observations. Use square dividers, theme tokens, series labels and explicit sign text. Keep Verify actions visible. At 1920 × 1080 expand history and rows. At 720–1199 permit local overflow and lower stacking. Below 720 stack monitor, history, source, context and Verify with a sticky selection and evidence link. Reflow under zoom.

Observe the active container on mount, visibility and resize. Ignore zero measurements, resize charts after positive bounds and dispose observers on unmount. Geometry is a runtime projection. Persist desktop preferences only from explicit desktop edits. Focus mode hides sibling panels while retaining navigation and controls. Restore previous bounds, scroll and focus by stable row key.

`restore(dashboardId, routeTabId?) → SavedMonitor | InvalidCopy` checks shell access before resolving link, saved active role, then Macro. `commit(tabId, change, expectedVersion) → SavedMonitor | Conflict` uses the shell's updateWidget(tabId, widget) on the actual owner before save. A mismatched local version reloads the current copy and prompts reconciliation. Read-only sessions keep ephemeral changes only. No parallel browser persistence.

### Gateway and Acquisition

Define three same-origin POSTs below `/modeling/v1/monitor/v1`. Reuse the existing origin location and signed bridge. Add a signed GET at the same prefix under `/capabilities` returning schema version, guide digest and supported operations for setup and client compatibility checks. Pin a monitor-specific consumer schema without adding fields to saved models.

| Operation | Typed input → output | Contract |
| --- | --- | --- |
| resolve | Query(text, role, limit) → Candidate[] | Bound text and results. Require explicit selection for ambiguity. Return supported identities and missing attributes. |
| evaluate | Request → Snapshot | Validate before I/O, acquire server-side, evaluate once per scope and check before publication. |
| export | Export(scope, request, expectedRevision, scale) → ExportRows or Failure | Reauthorize and reconstruct from fresh reads. Reject changed content or unavailable rights. |

Restrict the bridge to those paths and JSON shapes. Validate strict Pydantic records on the server and discriminated Zod unions on the client. Return scoped failures in successful JSON envelopes and use the existing sanitized error vocabulary for transport failures. Pass the session principal through the existing assertion verifier. Never accept browser-supplied source values, URLs, credentials or entitlement claims. Check deployment and principal permissions independently. Missing proof denies restricted rows. Use the configured internal data origin, fixed routes, strict parameter bounds and no redirects. Return private no-store responses. Enforce the bridge's 2 MiB input, 16 MiB response and shorter than 65 s service deadline. Reject unserviceable sizes explicitly. Limit concurrent calls by provider budget including metadata, honor retry times and cancel work on disconnect.

Resolve FMP search → profile → daily historical under `/api/v1/equity` with provider fmp, exact listing and `adjustment=splits_only`. Match class, venue, currency and type with reviewed aliases. Reject ambiguous history. For FRED use `/api/v1/economy/fred_series` with provider fred, one identifier, native cadence and no transformation. Bypass provider caching on explicit refresh where supported. Request enough pre-window history for a prior endpoint. Preserve exact response decimals before conversion. If upstream precision is lost, qualify the precision actually supplied or withhold the affected check.

### Calculator and Checker

`calculate(records, window, cohort, schedule) → Finding[]` uses exact decimals and integer ratios. `reconstruct(receipts, window, membership, scheduleEvidence) → Expected[]` independently selects endpoints, reconstructs units and checks ratios by cross multiplication. Share original records and method IDs only. Gateway joins by measure, identity, dates and basis, rejecting missing or duplicate matches. Require zero signed residual (published minus expected) for exact arithmetic, counts and dates. For quotients require the rational identity and identical independently rounded labels.

Use the [calculation guide](../../../docs/market-monitor-methods.md) for all operations. Rate moves multiply differences by 100 for percent or 10,000 for decimal rates. Index changes use points. Positive-base returns use 100 × (end / start − 1). Negative prices retain signed native changes and suppress ratios. Zero end with positive base is −100%. Rebase matched paths to 100 and subtract benchmark return in percentage points. Preserve internal gaps. Keep local-currency returns explicit by analyst choice for mixed currencies. Block unverified FX and incompatible adjustments.

### Macro, Equities and Commodities

- **Macro** groups DFII10, T10Y2Y, T10YIE and DTWEXBGS by daily measure and STLFSI4 and NFCI by Friday cadence. Show identity, institution, units, effective dates, level and both changes. Detail adds native frequency, prior interval, seasonal adjustment and publication evidence. Display the exact registered FRED notice and originating institution in chart headings as applicable. Order verified nominal tenors by maturity on one common date per curve, leaving holes. Compare like bases only. Keep reported spreads distinct from constructed long minus short yields. Fall back to like-unit changes with dates and reason. Optional releases sort by zoned event time with period, initial actual, prior, revision and consensus status. Subtract only the last strictly earlier comparable consensus from the first actual.
- **Equities** distinguishes issuer, ticker, exchange, currency, instrument type and class before addition. Separate stocks, funds and qualified indices. Show basis, dated close, currency, prior and window returns and trend. Pin a compatible benchmark to inspect common dates, indexed lines and original closes. Freeze visible membership and horizon. Rank exact returns around zero with stable identity tie breaks. Count unique advancing, flat, declining and excluded rows. Show numerator and eligible denominator, withholding fractions at zero. Label watchlist breadth unless dated membership is proven. Optional sector area uses nonnegative weights over a positive included sum. Label measure, excluded weight, classification date and signed color horizon.
- **Commodities** separates physical benchmarks, listed funds, provider-selected references and dated settlements. Show original identifier, institution, location, grade, currency, unit and convention. Preserve unresolved WTI classification and Henry Hub spot evidence. Distinguish DBC and GLD share prices from documented exposures. Without qualified chains give the reason and offer dated history or compatible funds. For qualified chains order by expiry, break connections on incompatible product, date, specification, currency, units or settlement convention. Report the failed dimension. Subtract near from deferred for two distinct matched expiries. Retain expired identities and final marks without rolling.

### Inspector and Handoff

`inspect(mark, currentRevision) → Display | StaleMark` resolves a single evidence key across chart, source table, row and Verify. Show chronological history with a keyboard and touch accessible table even when chart initialization fails. Keep the inspected date separate from the headline cutoff. A lower-panel chain or curve has its own labeled scope. Selecting a mark there binds Verify to that scope without substituting the upper history's instrument.

`project(finding, scale) → Display | Blocked` derives chart coordinates, axis units, hover labels, table, substitution and export expectations from one immutable checked finding. Bind each rendered datum to its exact decimal and revision. Use numerical coordinates only for plotting. Compare chart option keys and formatted labels with the checked projection before reveal. Check rendered equivalents in acceptance. Require half-up two decimals for price and percentage labels, preserve small signs below the display increment and expand bp precision for nonzero moves. Divide by 10⁶ or 10⁹ for supported scales. Keep native amounts and currency visible. Link Verify to the packaged guide matching the response digest. Show source validation, arithmetic and freshness separately.

`openIssuer(intent) → ResolvedListing | Unavailable` handles stock rows only. Carry the exact listing, requested time, originating tab and row in temporary same-session navigation state. Use an explicit handoff marker so missing intent fails closed on reload. Check destination access and identity before mounting data. Require acknowledgement of unsupported time context. On mismatch, missing overlay or unresolved listing, suppress default company data and provide a return link. Leave saved destination settings untouched.

## Data Models

| Record | Required fields and invariants |
| --- | --- |
| SavedMonitor | Schema version, last active role and Window in Macro widget storage, one View per widget. Resolve Macro by role within the current copy. No licensed records, tokens or cached findings. |
| Window, View | Inclusive start and end dates, cutoff instant and zone. Per role store ordered identities, filters, selected key, comparison, explicit currency mode, horizon, scale, context mode, scroll anchor, last focus and desktop arrangement. Keep analyst notes separate. |
| Candidate | Discriminated series, listing, reference or contract key with provider identifier and instrument-specific attributes. Unresolved fields carry reasons. Ticker alone cannot identify a listing. |
| Request | Role, Window, ordered members, active subset, comparison, horizon, currency mode, requested scope, method version and client generation. Reject unrecognized fields, invalid intervals and selections outside the submitted universe. |
| Observation | Candidate, operation, field, originating institution, receipt references, source revision or content digest, exact decimal string, scale, unit, currency, basis, cadence, source date or zoned instant, publication and vintage evidence if present, UTC acquisition time. Include session or contract exchange, product, month, expiry, multiplier and settlement convention as applicable. |
| Capability | Available with evidence revision and permitted operations, or unavailable with reason. Distinguish access, timing, method eligibility and redistribution. |
| Cohort | Frozen unique identities, horizon, expected common endpoints, comparison basis, membership evidence, inclusions and exclusions with reasons. |
| Snapshot | Evaluation ID, echoed generation, request digest, content revision, guide digest, capabilities, observations, findings and scoped failures. Hash ordered semantic inputs, source revisions, schedules and method version. Exclude transport IDs and acquisition clock from content equality. |
| Finding | Checked or blocked with reason. Include method ID, operand keys, exact amounts, conversion factors, expression with substitutions, value or rational pair, independent value, signed residual, tolerance, status and exclusions. Missing is distinct from zero. |
| Mark, Display | Scope, instrument, observation date, measure and revision identify a mark. Display binds that key to raw and scaled values, precision, signed text, units and direction. |
| Intent, ExportRows | Intent identifies destination, listing, origin and time. Export rows identify authorized scope, fields, units, effective dates, basis, exclusions, revision and method hash. |
| Failure | Scope, safe code, retryability and optional retry instant. Never include request headers or provider bodies. |

## System Flows

### Open and resolve

1. Authorize the dashboard, resolve native route, validate saved schema and measure the active slot. Unmount inactive panels and remove them from keyboard order. Recheck entitlements before loading values.
2. Slash opens search. Arrows navigate matches, Enter confirms identity and Plus adds. Use the role's eligible registry or listing search. Reject duplicates by identity. Recompute from the updated membership.
3. Save durable controls through the owning widget. On a shared change invalidate every tab's generation immediately. Reacquire inactive views on activation. Restore each tab's selection and scroll independently.

### Evaluate and refresh

1. Context changes clear dependent displays synchronously. Increment generation, cancel obsolete requests and enter loading. Accept only current dashboard, role, request digest and generation. Deduplicate identical in-flight requests. Discard old completions even after Back or Forward.
2. On same-context refresh mark updating within one second. Prior values retain their timestamp and explicit prior label only while authorized. Manual refresh is default. Scheduled refresh requires known provider budgets. Show effective interval, pause, resume and last success. Skip overlapping ticks and hidden tabs. Revalidate on resume.
3. Validate identity, units, basis, frequency, dates and revision. Merge identical duplicates retaining receipts. Quarantine conflicts until a documented revision resolves them. Preserve date-only precision. Compare instants in UTC. Keep observation, publication and retrieval distinct. Require vintage or release evidence for historical availability. Label unproven history retrospective and exclude later releases from point-in-time claims.
4. Resolve expected endpoints from versioned source calendars before looking at values. Respect holidays, previous scheduled session, inclusive window and cutoff. Intersect calendars for comparisons. Missing expected endpoints block that measure. Unknown schedules block calendar-dependent conclusions. Never forward fill. Mark stale after the next expected publication plus documented delay. Otherwise show age and unknown freshness when timing is unproven. Exclude stale rows from current rankings. Keep quotes separate from closes with unknown timing unless proven.
5. Publish checked results atomically per dependency group. Show eligible over requested plus named exceptions. Retry affected groups only, expanding to all inputs of dependent comparisons and breadth. Keep independent groups intact. Never join cohorts across revisions. A selection or filter change rebuilds every dependent description or clears it.

### Inspect and export

Use scoped keyboard handlers after shell shortcuts. Ignore consumed events, editable targets and composition. On the native strip Left and Right move focus and Enter activates. Rows use arrows, Enter for evidence and Shift+Enter for comparison. In Verify use 1 for sources, 2 for method and 3 for checks. R refreshes, F focuses or restores, Escape dismisses the top overlay first and question mark opens help. Provide named pointer and touch controls. Announce instrument, date, unit and result once per settled selection.

Export only after a fresh permission and revision check. Compare returned values to the active Display before download. Refuse changed observations, missing permissions or mismatched scales. Use a typed JSON download with no secrets, unrestricted raw payloads or analyst notes.

## Error Handling

Reject unauthenticated, malformed and oversized requests at the bridge. Distinguish access denied, missing credentials, throttling, timeout, incomplete data, stale data, conflict and unavailable service where evidence permits. Map ambiguous denial to access unavailable. Show a scoped retry or access recovery. Clear restricted values on revocation, session change or loss of authorization. Never substitute fixtures.

Block only dependent findings for missing operands, invalid bases and eligibility failures. A wrong source, method hash, arithmetic result or rendering is a major defect. Quarantine the finding, retain permitted conflicting evidence and require a regression before release. Record operation, opaque correlation ID, elapsed time, failure code and counts without credentials, lists or raw observations.

## Testing Strategy

### Release

Run independent checks against the [seven journeys](../../../docs/market-monitor.md#acceptance-journeys) in a packaged authenticated Full installation. Use isolated background Playwright and CDP within [testing limits](../../steering/testing.md). Keep deterministic fixtures separate from licensed live evidence.

| Journey | Required checks |
| --- | --- |
| MM1 | Measure 1440 × 784 and 1920 × 1080. Require ±2 percentage points column share and ±3 px pitch at reference size, five source rows, visible evidence and no clipping. Alternate sidebar and Annual Review ten times, check ≥90% width, no fallback cells, focus and deep links. |
| MM2 | Save three distinct selections at 480 px. Sign in again on desktop and compare active role, window, lists, order, filters, benchmark, explicit local-currency comparison mode, scroll and geometry. Test theme, 200% zoom, history, read-only access and template upgrade. |
| MM3 | Qualify all six macro IDs. Independently reconstruct daily and Friday moves, gaps, publication delays and later revisions. Check institution and notice. Exercise unmatched tenors and consensus with fixtures. |
| MM4 | Qualify SPY, XLK, XLE, XLB, MSFT and another selected stock. Change listing and benchmark during delay. Check missing sessions, splits, currency, ties, denominator and both destination guards including return. |
| MM5 | Qualify DCOILWTICO, DHHNGSP, DBC and GLD separately. Test zero, negative and missing prices, incompatible legs, expiry and fallback. Require separate real chain evidence before enabling chains. |
| MM6 | Recompute every guide example independently from receipts. Inspect actual chart data, tables, labels, hover, export and hashes. Corrupt each boundary separately and require suppression. |
| MM7 | Exercise anonymous and revoked users, origin bypass rejection, no credentials, throttling, overlapping refresh, partial failure, recovery, old responses and restricted export. Inspect logs and public artifacts for leaks. |

Retain image digests, fork and contract revisions, parameters, cutoff, source editions, redacted receipts, actual outcomes, browser and viewport. Record open evidence explicitly. Synthetic passes cannot close extended coverage.

## Delivery and migration

1. Verify [complexity](../../steering/complexity.md) checker coverage across both repositories and inventory all affected production paths. Enforce 400 physical lines and 300 logical units per file and 50 logical units per function. Extract small helpers at constrained integration points. Freeze schemas, method bytes, schedules and test vectors first.
2. With boundaries fixed, separate UI fixture work from acquisition and arithmetic. Independently review checker and financial semantics. Join on pinned schema, guide SHA-256 and contract tests. Serve the reviewed method text in the consumer bundle so Verify can validate it locally.
3. Publish the accepted fork revision before updating its parent pin. Build images only through Dagger. Use portable checks and immutable image pulls per [CI guidance](../../steering/ci.md). Require the modeling overlay, signing keys, private listener, provider configuration and healthy internal origin for monitor-enabled Full. Test that the base pair remains usable without the feature. Gate template seeding on compatible service discovery. On mismatch skip the monitor alone, exclude it from the seeded receipt and retry discovery on the next setup. Include the compatibility digest in the setup fingerprint to prevent stale early returns.
4. Add the template without rewriting personal copies. When a legacy view lacks a currency mode, require a choice before displaying a mixed-currency comparison. Test that migration in MM2. Migrate known saved versions in memory, save only on explicit user action and preserve unknown versions with a recovery message. Roll back by restoring the prior image set and template catalog, retaining personal storage. Recheck previous Apps and access boundaries. Keep breadth planned until actual reviewed results exist.
