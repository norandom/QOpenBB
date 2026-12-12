# Implementation Plan

Use the [approved design](design.md), [requirements](requirements.md), [screen journeys](../../../docs/market-monitor.md#acceptance-journeys) and [method guide](../../../docs/market-monitor-methods.md). Each numbered child is a one to three hour engineering or verification unit. Provider qualification and waiting for external evidence have no fixed duration. Track core and extended results separately. An unavailable extension must pass its withholding tests and remain open for live acceptance.

## Execution rules

- Follow numerical order except for paired (P) tasks within a group. Start each pair only after the listed prerequisites pass independent review. Join both before moving on. Use at most two implementers and one independent reviewer alongside the controller. Run one heavy check at a time under the [testing limits](../../steering/testing.md).
- Each worker owns only the [planned modules](design.md#file-structure-plan) in its boundary and separate focused tests. Shared fixtures are read-only after group 1. The controller serializes shared contract, host, inventory, fork pin and catalog edits, evidence collection and commits. Stop concurrent work on any contract change. Recheck affected consumers before resuming.
- For every production task enforce 400 physical lines per file, 300 logical units per applicable file and 50 per function. Use the [combined checker](../../../docs/complexity.md#run-the-portable-gate) with current fork changes. Include new paths and record exclusions. Each task needs independent review and fresh task-specific results before checkoff. Keep the [breadth inventory](../../breadth.toml) aligned with actual tests and reviewed evidence.

- [x] 1. Establish the shared prerequisites
- [x] 1.1 Verify the locked toolchain and size inventories
  - Restore the pinned Python and Node environments for the controller, data service and fork.
  - Run the combined checker with current fork manifests and verify all three inventories detect a deliberately unlisted maintained change.
  - Confirm an over-limit fixture fails and the clean baseline is reproducible.
  - Record the Quality and evidence size check against the production caps.
  - _Boundary: Quality and evidence_
  - _Requirements: 7.6, 8.6_

- [x] 1.2 Prepare isolated service and browser checks
  - Use disposable storage, session identities, signing material and a private data origin in the existing Full setup.
  - Verify the browser can authenticate and anonymous access to the private service fails.
  - Exercise redaction on a synthetic credential and confirm the owner installation remains untouched.
  - Record the Quality and evidence size check against the production caps.
  - _Boundary: Quality and evidence_
  - _Requirements: 8.6, 8.7_

- [x] 1.3 Freeze monitor identity and evidence contracts
  - Specify tab roles after instance rewriting, saved version, currency choice, request scope, generation and mark identity.
  - Bind strict request and result schemas to the exact guide bytes and publish reproducible consumer digests locally.
  - Reject extra fields, mismatched guides and nonrepeatable contract generation.
  - Record the Contract and delivery size check against the production caps.
  - _Boundary: Contract and delivery_
  - _Requirements: 1.1, 1.4, 5.3, 7.2, 8.1_

- [x] 1.4 Register source evidence and limits
  - Map core identities to installed operations, attribution, permitted uses and independent feed budgets.
  - Version covered venue sessions, holiday exceptions, release cadence, documented delays and schedule bounds.
  - A missing calendar, entitlement or delay remains explicit and cannot enable an unsupported claim.
  - Record the Acquisition size check against the production caps.
  - _Boundary: Acquisition_
  - _Requirements: 2.3, 3.2, 4.1, 6.1, 6.3, 6.7, 6.9_

- [x] 1.5 Freeze replayable test inputs
  - Create synthetic receipts for the three references and all worked examples including duplicates, conflicts, gaps and revisions.
  - Include distinct permissions, rewritten identifiers, clocks and optional feed cases.
  - Validate fixtures against the frozen contract and keep them out of production defaults.
  - Quality and evidence tests and evidence only. Production caps do not apply.
  - _Boundary: Quality and evidence_
  - _Depends: 1.3, 1.4_
  - _Requirements: 5.1, 6.1, 7.1, 7.6, 8.7_


- [x] 2. Build acquisition and saved context independently
- [x] 2.1 (P) Resolve candidate identities
  - Constrain queries to approved providers and limits and reject browser-supplied values or destinations.
  - Match listing profile, class, exchange, type and currency with explicit aliases and support registered series selection.
  - Ambiguous tickers require a selection and unauthorized identities return no values.
  - Record the Acquisition size check against the production caps.
  - _Boundary: Acquisition_
  - _Depends: 1.5_
  - _Requirements: 3.1, 4.1, 6.1, 8.4_

- [x] 2.2 (P) Restore personal monitor state
  - Resolve the active link or last role and find the shared window owner by role within the current copy.
  - Persist local list order, filters, comparisons, currency choice, selection, scale, scroll and desktop preferences through shell updates.
  - Test read-only copies, conflicts, missing currency choice and preservation of unknown versions.
  - Record the Session size check against the production caps.
  - _Boundary: Session_
  - _Depends: 1.5_
  - _Requirements: 1.1, 1.4, 1.5, 8.1, 8.2, 8.5_

- [x] 2.3 Read historical listing closes
  - Use fixed internal routes, bounded concurrency, daily split-adjusted dividend-exclusive history and sufficient prior coverage.
  - Preserve source decimal precision, trading sessions and acquisition instants.
  - Mismatched identities, adjusted bases, timeout and throttling yield scoped failures with safe retry information.
  - Record the Acquisition size check against the production caps.
  - _Boundary: Acquisition_
  - _Depends: 2.1, 2.2_
  - _Requirements: 3.2, 4.3, 6.1, 6.6, 6.7_

- [x] 2.4 Read native economic and physical observations
  - Fetch one untransformed series per request and budget metadata calls as well as observations.
  - Carry source institution, frequency, seasonal adjustment, dates, source classification and notice through normalization.
  - Weekly Friday records stay weekly and explicit refresh bypasses supported caches.
  - Record the Acquisition size check against the production caps.
  - _Boundary: Acquisition_
  - _Depends: 1.4_
  - _Requirements: 2.1, 2.2, 2.3, 4.2, 6.2, 6.9_

- [x] 2.5 Qualify receipts and cutoff evidence
  - Deduplicate exact matches with all receipt references and quarantine unresolved conflicts.
  - Keep date-only precision and separate observation, publication, vintage and UTC acquisition evidence.
  - Exclude later publications from point-in-time results and label unproven history retrospective and uncertain quote timing unknown.
  - Record the Acquisition size check against the production caps.
  - _Boundary: Acquisition_
  - _Depends: 2.3, 2.4_
  - _Requirements: 6.1, 6.2, 6.3, 6.8_

- [x] 2.6 Resolve effective dates before selecting prices
  - Compute expected previous, inclusive window and intersected comparison dates from qualified schedules.
  - Distinguish unknown timing from stale after a documented deadline and retain interior gaps.
  - A holiday resolves to the scheduled endpoint while a missing expected session never advances to another price.
  - Record the Acquisition size check against the production caps.
  - _Boundary: Acquisition_
  - _Depends: 1.4_
  - _Requirements: 2.3, 3.3, 6.3, 6.6, 7.3_


- [x] 3. Calculate and independently reconstruct findings
- [x] 3.1 (P) Calculate exact changes and matched paths
  - Implement rate and spread moves, point changes, native movements, returns, rebasing and relative percentage points.
  - Keep ratios exact and enforce currency choice, compatible conventions and positive bases.
  - Tests distinguish negative commodity prices, zero end, missing operands and unmatched dates.
  - Record the Calculator size check against the production caps.
  - _Boundary: Calculator_
  - _Depends: 2.6_
  - _Requirements: 2.2, 3.3, 4.2, 7.1, 7.3_

- [x] 3.2 (P) Reconstruct source eligibility independently
  - Read original receipts and calendar evidence without calling the production selector.
  - Derive identity, basis, vintage and effective dates independently.
  - A shifted endpoint, duplicate conflict or post-cutoff revision fails the matching check.
  - Record the Checker size check against the production caps.
  - _Boundary: Checker_
  - _Depends: 2.6_
  - _Requirements: 6.1, 6.3, 7.2, 7.5_

- [x] 3.3 (P) Calculate ranks and breadth
  - Freeze visible identities and horizon and exclude stale or incompatible rows from current ranks.
  - Sort unrounded values with stable ties and count each eligible identity once.
  - Verify zero denominators, watchlist labeling and conditional sector weights including omitted weight.
  - Record the Calculator size check against the production caps.
  - _Boundary: Calculator_
  - _Depends: 3.1, 3.2_
  - _Requirements: 3.4, 3.5, 3.6, 7.1, 7.7_

- [x] 3.4 (P) Recompute numeric labels and exact ratios
  - Use independent arithmetic on original amounts and conversion factors.
  - Cross multiply ratios and independently round scaled labels half-up at declared precision.
  - Guide examples agree and a lost sign, wrong scale or changed denominator fails.
  - Record the Checker size check against the production caps.
  - _Boundary: Checker_
  - _Depends: 3.1, 3.2_
  - _Requirements: 7.1, 7.2, 7.3, 7.4_

- [x] 3.5 Evaluate optional matched instruments and events
  - Check maturity basis, common dates, ordered expiry and exact settlement compatibility.
  - Calculate slopes, first actual less comparable strictly earlier consensus and deferred less near.
  - Fixtures with missing tenors, expired identities, revisions and mismatched legs withhold only invalid comparisons.
  - Record the Calculator size check against the production caps.
  - _Boundary: Calculator_
  - _Depends: 3.3, 3.4_
  - _Requirements: 2.4, 2.5, 2.6, 2.7, 4.4, 4.5, 4.6, 4.8_

- [x] 3.6 Independently verify aggregate and conditional measures
  - Rebuild the eligible set, signs, denominator, weighted areas and exclusions directly from evidence.
  - Reconstruct nominal slopes, surprises and signed spreads without importing calculator logic.
  - Alter membership, reverse legs and move consensus past publication to demonstrate independent rejection.
  - Record the Checker size check against the production caps.
  - _Boundary: Checker_
  - _Depends: 3.5_
  - _Requirements: 3.4, 3.6, 4.5, 7.2, 7.5_


- [x] 4. Expose authenticated evaluations
- [x] 4.1 Validate the private monitor operations
  - Mount capabilities, resolution, evaluation and export behind verified assertions with strict schemas.
  - Validate scope, membership, supported version, size and time limits before provider access.
  - Anonymous, oversized and malformed requests cannot start acquisition and discovery returns the expected digests.
  - Record the Gateway size check against the production caps.
  - _Boundary: Gateway_
  - _Depends: 1.3, 2.6, 3.6_
  - _Requirements: 6.1, 7.2, 7.5, 8.4_

- [x] 4.2 Integrate acquisition, calculations and independent checks
  - Join unique findings by identity, measure, effective dates and basis and calculate published minus independent residuals.
  - Bind evaluation identity and stable content revision to inputs, schedules, method and exclusions.
  - A missing match, nonzero exact residual or wrong rounded quotient blocks the finding while unrelated results remain available.
  - Record the Gateway size check against the production caps.
  - _Boundary: Gateway_
  - _Depends: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6_
  - _Requirements: 6.6, 7.2, 7.3, 7.5, 7.6_

- [x] 4.3 Authorize an export against fresh observations
  - Recheck permissions, revision and requested scale for the exact selection.
  - Include permitted source fields, scope, units, effective dates, basis and exclusions in structured output.
  - Reject stale revisions and demonstrate that secrets, restricted payloads and private notes cannot escape.
  - Record the Gateway size check against the production caps.
  - _Boundary: Gateway_
  - _Requirements: 7.4, 7.8, 8.4_

- [x] 4.4 Integrate the signed Workspace bridge
  - Allow only the four monitor operations through the existing authenticated origin and keep the private listener isolated.
  - Enforce body, response and time limits, cancellation, no-store responses and safe failure mapping.
  - Signed requests succeed while alternate origins, invalid assertions and unauthorized replay fail without changing saved-run operations.
  - Record the Gateway size check against the production caps.
  - _Boundary: Gateway_
  - _Depends: 1.2_
  - _Requirements: 6.4, 6.6, 6.7, 8.4_


- [x] 5. Build the Full Workspace surface
- [x] 5.1 (P) Generate the reusable dashboard template
  - Emit the three roles in order and one typed monitor per role without embedded example answers.
  - Regenerate catalog outputs and check instance rewriting and the single native strip.
  - A fresh template starts on Macro and repeated generation yields identical hashes.
  - Record the Template size check against the production caps.
  - _Boundary: Template_
  - _Depends: 1.3, 2.2, 4.4_
  - _Requirements: 1.1, 1.2, 8.5_

- [x] 5.2 (P) Coordinate requests and refresh
  - Validate response shape and bind requests to copy, role, context and generation.
  - Clear changed identities immediately, cancel obsolete work and retain authorized prior data only with its original timestamp.
  - Fake-clock tests show updating within one second, manual default, opt-in cadence, pause, resume, last success, no overlap and scoped retry.
  - Record the Session size check against the production caps.
  - _Boundary: Session_
  - _Depends: 1.3, 2.2, 4.4_
  - _Requirements: 1.4, 6.4, 6.5, 6.6, 6.7, 7.7_

- [x] 5.3 Mount the measured monitor slot
  - Extract a small grid delegate and register only the exact seeded monitor mapping under native navigation.
  - Observe positive bounds after remount and dispose listeners without saving compact dimensions.
  - Each active view fills available space, hidden panels leave focus order and an invalid instance shows recovery instead of a tiny cell.
  - Record the Surface size check against the production caps.
  - _Boundary: Surface_
  - _Depends: 5.1, 5.2_
  - _Requirements: 1.2, 1.3, 1.6, 5.1, 5.7, 8.2, 8.3_

- [x] 5.4 Lay out the five reading areas
  - Apply the reference strip, 62/38 columns, lower alignment, gutters, row pitch and theme typography.
  - Keep headers, identity and selection visible while figures scroll and expose evidence below 720 pixels.
  - At reference size show nine supplied rows, five source dates and visible Verify controls without clipping.
  - Record the Surface size check against the production caps.
  - _Boundary: Surface_
  - _Requirements: 1.3, 5.1, 5.2, 5.7, 5.8_

- [x] 5.5 Connect accessible commands to the surface
  - Provide named keyboard, pointer and touch controls for tab activation, search, add, compare, refresh, focus, restore and help.
  - Yield to editors, composition and shell shortcuts and remember the previous focus target.
  - Exercise all reference shortcuts with visible focus and a single announcement per settled choice.
  - Record the Surface size check against the production caps.
  - _Boundary: Surface_
  - _Depends: 2.2_
  - _Requirements: 1.6, 3.1, 5.5, 5.6, 5.8_

- [x] 5.6 Create a shared checked presentation
  - Bind labels, signed values, axes, hover text, scale and substitution to the same exact observation keys.
  - Preserve below-increment signs and distinguish source, arithmetic and freshness statuses.
  - Changing scale preserves source amounts and a mismatched label or guide digest prevents publication.
  - Record the Inspector size check against the production caps.
  - _Boundary: Inspector_
  - _Depends: 1.3, 4.2_
  - _Requirements: 5.2, 5.8, 7.2, 7.4, 7.5_

- [x] 5.7 Link marks and dated observations
  - Extend the existing chart host with optional keyed selection and dispose callbacks on remount.
  - Synchronize history, row and accessible fallback table while keeping the main cutoff intact.
  - A stale mark is ignored and chart failure leaves a readable, selectable dated table.
  - Record the Inspector size check against the production caps.
  - _Boundary: Inspector_
  - _Requirements: 5.3, 5.4, 5.8, 6.2_

- [x] 5.8 Integrate Verify and selection download
  - Expose operands, fields, dates, conversion, formula, independent result, residual, tolerance and the matching packaged guide.
  - Connect the three Verify shortcuts and compare returned export values to the active display before download.
  - A changed selection or revision blocks the download and keeps authorized evidence visible.
  - Record the Inspector size check against the production caps.
  - _Boundary: Inspector_
  - _Depends: 4.3, 5.5_
  - _Requirements: 5.5, 7.2, 7.4, 7.8_


- [x] 6. Build the three market views
- [x] 6.1 (P) Present macro levels and dated comparisons
  - Group real yields, breakevens, spreads, dollar and stress by measure and cadence with native intervals and source labels.
  - Expose chronological observations, seasonal and publication metadata, exact FRED notice and originating institution in chart headings.
  - Verified tenors and releases display with dated gaps and consensus status while absent coverage offers dated like-unit changes.
  - Record the Macro size check against the production caps.
  - _Boundary: Macro_
  - _Depends: 5.8_
  - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 6.9_

- [x] 6.2 (P) Present listing comparisons and breadth
  - Keep stocks, funds and qualified indices distinct with identity, basis, currency, dates, returns and trend.
  - Switch from a single price to matched indexed paths and show original closes, dates and relative return.
  - Ranking has a signed zero center, breadth names its universe and exclusions and qualified sectors label area, horizon and classification date.
  - Record the Equities size check against the production caps.
  - _Boundary: Equities_
  - _Depends: 5.8_
  - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6_

- [x] 6.3 (P) Present physical and financial exposures
  - Separate physical benchmarks, listed funds, references and dated contracts by identity and original convention.
  - Show location, grade, institution, units, unresolved classification and fund exposure without mixing share and physical prices.
  - Absent chains explain coverage and offer eligible benchmark history or fund comparisons.
  - Record the Commodities size check against the production caps.
  - _Boundary: Commodities_
  - _Depends: 6.1, 6.2_
  - _Requirements: 4.1, 4.2, 4.3, 4.7_

- [x] 6.4 (P) Guard issuer navigation
  - Pass exact stock identity and return selection through temporary same-session intent.
  - Guard both destinations before mounting defaults and require acknowledgement when dates cannot follow.
  - An inaccessible listing, lost intent or missing overlay withholds other companies and provides a return path.
  - Record the Handoff size check against the production caps.
  - _Boundary: Handoff_
  - _Depends: 6.1, 6.2_
  - _Requirements: 3.7, 3.8_

- [x] 6.5 Inspect qualified contract chains
  - Show exchange, product, month, expiry, settlement date and quote basis in expiry order.
  - Bind the lower selection to both contract identities, leg amounts, original unit and signed spread.
  - Mismatched points remain disconnected with the failing condition and expired selections keep their final observation.
  - Record the Commodities size check against the production caps.
  - _Boundary: Commodities_
  - _Depends: 6.3, 6.4_
  - _Requirements: 4.4, 4.5, 4.6, 4.8, 5.3_


- [x] 7. Integrate the candidate in QOpenBB Full
- [x] 7.1 Integrate native navigation and shared state
  - Route authorized links into the same saved copy and connect each active role to its market view.
  - Persist shared changes through the real Macro owner from every tab and restore each local selection on remount.
  - A navigation loop retains independent filters, layout and focus without leaking stale values.
  - Record the Surface, Session size check against the production caps.
  - _Boundary: Surface, Session_
  - _Depends: 5.2, 5.5, 6.5_
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 6.4, 8.1, 8.3_

- [x] 7.2 Integrate live snapshots with linked inspection
  - Connect resolution, evaluation, Verify and export to authenticated transport and invalidate obsolete chart keys.
  - Publish dependent groups atomically, label eligible over requested and retry only affected scopes.
  - A filter or symbol change recomputes all descriptions while unrelated groups and analyst annotations survive a delayed response.
  - Record the Session, Inspector size check against the production caps.
  - _Boundary: Session, Inspector_
  - _Depends: 4.4, 5.8, 6.5_
  - _Requirements: 5.3, 6.4, 6.5, 6.6, 6.7, 7.5, 7.7_

- [x] 7.3 Integrate capability-aware setup
  - Extract compatibility checks before the early return and include contract and guide digests in the setup fingerprint.
  - Skip only the incompatible monitor and exclude it from the seeded receipt until successful retry.
  - Reprovisioning with restored compatibility adds it once and preserves existing personal edits.
  - Record the Template, Gateway size check against the production caps.
  - _Boundary: Template, Gateway_
  - _Depends: 4.4, 5.1_
  - _Requirements: 1.1, 8.4, 8.5, 8.7_

- [x] 7.4 Integrate reviewed source revisions and runtime inputs
  - Verify the accepted fork revision is available upstream before updating the parent pin.
  - Include the method bundle, schedules, monitor discovery and schemas in the correct build inputs.
  - Portable checks reject a stale pin, changed method bytes or missing runtime input.
  - Record the Contract and delivery size check against the production caps.
  - _Boundary: Contract and delivery_
  - _Depends: 7.1, 7.2, 7.3_
  - _Requirements: 7.2, 7.5, 8.6_

- [x] 7.5 Build and smoke-test the isolated candidate
  - Build candidate images only through Dagger and record immutable identities.
  - Use an isolated Full setup with signing keys, private listener, provider configuration, test identities and approved feed access.
  - Verify monitor discovery, ordinary Apps on the base pair and rollback to prior images with saved copies intact.
  - Record the Contract and delivery size check against the production caps.
  - _Boundary: Contract and delivery_
  - _Depends: 1.2_
  - _Requirements: 8.5, 8.6, 8.7_


- [x] 8. Verify the packaged dashboard
- [x] 8.1 MM1 Measure navigation and focus
  - Capture all three views at 1440 × 784 and 1920 × 1080 with keyboard and pointer.
  - Check 62 percent left width within two percentage points, 31 pixel pitch within three pixels, strip, source rows and clipping.
  - Ten sidebar cycles through Annual Review preserve at least 90 percent available grid width with no fallback cells.
  - Quality and evidence tests and evidence only. Production caps do not apply.
  - _Boundary: Quality and evidence_
  - _Depends: 7.5_
  - _Requirements: 1.1, 1.2, 1.3, 1.5, 1.6, 5.1, 5.2, 5.5, 5.6, 8.3, 8.6_

- [x] 8.2 MM2 Reopen a compact save on desktop
  - Save three distinct selections at 480 pixels and open a fresh authenticated desktop session.
  - Compare active role, geometry, shared dates, lists, order, filters, scale, scroll, benchmark and currency choice including legacy migration.
  - Back, Forward, theme, 200 percent zoom and template upgrade preserve readable content and personal edits.
  - Quality and evidence tests and evidence only. Production caps do not apply.
  - _Boundary: Quality and evidence_
  - _Requirements: 1.4, 5.7, 5.8, 8.1, 8.2, 8.3, 8.5, 8.6_

- [x] 8.3 MM3 Qualify economic series
  - Exercise DFII10, T10Y2Y, T10YIE, DTWEXBGS, STLFSI4 and NFCI against installed sources.
  - Independently recompute daily and Friday changes and inspect attribution and timing.
  - A gap, later revision or missing consensus cannot produce false precision or historical availability.
  - Quality and evidence tests and evidence only. Production caps do not apply.
  - _Boundary: Quality and evidence_
  - _Depends: 2.6, 7.5_
  - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 6.2, 6.3, 6.9, 8.6, 8.7_

- [x] 8.4 MM4 Qualify listings and handoffs
  - Exercise SPY, XLK, XLE, XLB, MSFT and another selected stock with installed FMP.
  - Change benchmark and symbol during delay and inject a split, missing session, tie and currency mismatch.
  - Check dated returns, ranks, counts, exclusions, both destination guards and return to the exact originating stock.
  - Quality and evidence tests and evidence only. Production caps do not apply.
  - _Boundary: Quality and evidence_
  - _Depends: 6.4, 7.5_
  - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 3.7, 3.8, 6.4, 7.7, 8.6, 8.7_

- [x] 8.5 MM5 Qualify commodity exposures
  - Exercise DCOILWTICO, DHHNGSP, DBC and GLD and check attribution, classification and native units.
  - Contrast negative, zero and missing prices and inspect the fallback without chain access.
  - Test two expiries, mismatched settlement and expiry retention with fixtures and keep live chain approval separate.
  - Quality and evidence tests and evidence only. Production caps do not apply.
  - _Boundary: Quality and evidence_
  - _Depends: 6.5, 7.5_
  - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7, 4.8, 8.6, 8.7_

- [x] 8.6 MM6 Challenge every displayed calculation
  - Recompute worked examples from exact source records independently of both product calculation paths.
  - Compare actual marks, tables, tooltips, substitutions, scales, exports and method hashes.
  - Corrupt each boundary in turn and prove the affected finding and release acceptance remain blocked until a regression passes.
  - Quality and evidence tests and evidence only. Production caps do not apply.
  - _Boundary: Quality and evidence_
  - _Depends: 5.8, 7.5_
  - _Requirements: 5.3, 5.4, 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.8, 8.6_

- [x] 8.7 MM7 Exercise access and recovery
  - Test missing credentials, anonymous requests, revoked access, origin bypass, throttling, late responses and provider loss.
  - Check scheduled refresh, pause and recovery and verify unaffected groups retain correct timestamps.
  - Restricted data disappears while identities remain and logs, exports and public artifacts contain no secrets.
  - Quality and evidence tests and evidence only. Production caps do not apply.
  - _Boundary: Quality and evidence_
  - _Depends: 7.5_
  - _Requirements: 6.4, 6.5, 6.6, 6.7, 6.8, 7.8, 8.4, 8.6_

- [x] 8.8 Verify integrated evidence and shared limits
  - Run the final combined size audit across all changed modules and both fork manifests.
  - Validate journey records for image digests, source revisions, cutoff, parameters, redacted requests, browser, viewport and actual results.
  - Check breadth references against reviewed tests and reject unsupported parity claims, missing core receipts or unresolved major inconsistencies.
  - Quality and evidence tests and evidence only. Production caps do not apply.
  - _Boundary: Quality and evidence_
  - _Depends: 8.1, 8.2, 8.3, 8.4, 8.5, 8.6, 8.7_
  - _Requirements: 7.6, 8.6, 8.7_

## Implementation Notes

- 2.1 requires fresh server resolution before using a saved identity. The installed FMP search and profile supplied a listing reference and ISIN without a share class for MSFT and AAPL.
- 2.2 in Workspace revision `fbc878a` expects template `market-monitor`, widget type and ID `qopenbb_market_monitor`, and `storage.monitor`. The shell adapter must supply copy permissions and the actual provisioned instance IDs.
- 2.3 requires one shared reader per service event loop for provider concurrency and cooldown. OpenBB supplies the decimal tokens retained by the monitor.
- 4.2 reads deployment provider names from `QOPENBB_MONITOR_PROVIDERS` and per-subject grants from `QOPENBB_MONITOR_ENTITLEMENTS`. Missing permissions deny access. Setup must forward the configured values privately to the modeling listener.
- 4.3 checks `QOPENBB_MONITOR_REDISTRIBUTION` separately from view access. Missing or invalid per-subject grants deny export.
- 4.4 in Workspace revision `564062e` requires a current Workspace session. A supplied Origin must match the configured public URL.
- 5.1 seeds a 90-day inclusive UTC window when creating the copy. A direct Apps import also needs to initialize this window. Tab IDs sort in native order. Setup preserves the source-qualified template ID.
- 5.2 in Workspace revision `3bc87ff` checks request digests and resets client state when the session changes. Each independently retried group needs its own client. Use a secure browser context for Web Crypto.
- 5.3 in Workspace revision `17e2230` measures the space below the 36 px native navigation strip. Only marked copies or actual monitor widgets enter validation. Preserve the ordinary grid for similar names.
- 5.4 in Workspace revision `8f8213b` passed isolated React geometry checks with synthetic rows and a simulated shell. The packaged sidebar and live evidence checks remain open.
- 5.5 in Workspace revision `575f697` uses callback props for search, add, compare, refresh, dates and inspection. The integration must supply them and save last_focus for restoration.
- 5.6 in Workspace revision `9b3a561` projects a client-validated snapshot. Check rendered equivalents with matchesDisplay before reveal. Prior sessions may precede the requested window.
- 5.7 in Workspace revision `e741e4b` links inspected marks to the source table. Supply snapshot.calendars to useHistory to preserve gaps.
- 5.8 in Workspace revision `4e1835f` exposes verifiedGuide for the publication gate. Supply the active checked Display to useInspector. The Workspace guide copy must match the source and bundle byte for byte.
- 6.1 in Workspace revision `0594305` passed independent review and 11 targeted tests. The combined checker covered 387 files without exceptions. Isolated browser checks found no clipped watchlist columns at 1440 or 1920 pixels. Verified releases and curves remain fixture-only.
- 6.2 in Workspace revision `ba180c4` passed independent review and seven targeted tests. The combined checker covered 387 files without exceptions. The role harness showed five live source rows at 1440 × 784. Sector coverage remains fixture-only.
- 6.3 in Workspace revision `4efb472` passed independent re-review after restricting alternatives to eligible fund pairs and requiring checked chain evidence. Seventeen tests passed and the combined checker covered 392 files without exceptions.
- 6.4 in Workspace revision `2651124` passed independent re-review with 119 monitor and company tests. The combined checker covered 393 files without exceptions. Connect useOpenIssuer inside IssuerBoundary. Recheck the exchange before presenting annual statements.
- 6.5 in Workspace revision `83720c4` passed independent re-review with 133 monitor tests. The combined checker covered 395 files without exceptions. Verified pair marks use spread.<deferred key> on the near instrument with near-first operands. Contract export remains unavailable.
- 7.1 in Workspace revision `13f6a16` passed independent review and 24 focused tests. The combined checker covered 401 files without exceptions. The shell adapter saves by outer dashboard ID. Pass evidence through Market inside IssuerBoundary.
- 7.2 in Workspace revision `f771c27` passed independent review and the combined checker across 404 files. The 90-day live browser probe measured 31 px rows and no clipped watchlist columns. Forward optional QOPENBB_MONITOR_REFRESH_FLOOR_MS to Workspace for scheduled refresh. Unknown budgets keep refresh manual.
- 7.4 in Workspace revision `f771c27` passed independent review and 34 focused checks. The maintained inventory covered 1,140 files in an isolated snapshot. The stricter audit covered 405 files without exceptions. The staged listener rejected altered guide bytes.
- 7.5 in Workspace revision `f771c27` passed independent review and 29 focused checks. Dagger 0.21.8 produced the three images in [the installation evidence](../../../docs/market-monitor.md#candidate-installation-check). Chromium verified both ordinary Apps with modeling stopped. Rollback preserved the edited private copy. The combined checker covered 411 files without exceptions.
- 8.3 in Workspace revision `f771c27` passed independent review and 85 focused checks. The [MM3 receipt](../../../docs/reference/market-monitor-mm3.json) covers all six series on rebuilt services cf6a52d. All three qualified changes matched exactly and three unreviewed calendars withheld changes. A gap and late revision were exercised separately with a fixture.
- 8.7 in Workspace revision `14611ce` passed independent review. The [MM7 receipt](../../../docs/reference/market-monitor-mm7.json) records five simulated recoveries, foreign-origin rejection and a revoked session. All three service logs passed credential screening after the Workspace logging repair.
- 8.5 in Workspace revision `14611ce` passed independent review. The [MM5 receipt](../../../docs/reference/market-monitor-mm5.json) covers four live exposures and the dated fallback. Contract chains remain fixture-only.
- 8.4 in Workspace revision `14611ce` passed independent review. The [MM4 receipt](../../../docs/reference/market-monitor-mm4.json) records six FMP listings, three comparisons, two delayed responses and return to MSFT from both destinations.
- 8.1 in Workspace revision `14611ce` passed independent review. The [MM1 receipt](../../../docs/reference/market-monitor-mm1.json) records 62 percent left width and 31 pixel pitch at both reference content sizes. Small seed lists did not scroll. All ten sidebar cycles retained full monitor width.
- 8.6 in Workspace revision `14611ce` passed independent review. The [MM6 receipt](../../../docs/reference/market-monitor-mm6.json) covers five live levels, five synthetic corruptions and three synthetic exports. Display guard tests reject altered chart coordinates, table labels and tooltips independently.
- 8.2 in Workspace revision `14611ce` passed independent review. The [MM2 receipt](../../../docs/reference/market-monitor-mm2.json) records five authenticated sessions, a compact save and fresh desktop restore. Simulated read-only membership produced no dashboard writes. A fresh owner session confirmed the saved state.
- 8.8 in Workspace revision `14611ce` passed independent review of all seven packaged receipts. Combined size audits covered 436 strict and 1168 total files without findings. The focused run passed 434 Python and 50 Node checks. Extended coverage remains open as listed in the [verification guide](../../../docs/market-monitor.md#packaged-verification).
