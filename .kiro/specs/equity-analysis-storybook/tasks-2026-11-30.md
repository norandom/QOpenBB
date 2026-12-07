# Equity analysis storybook tasks

**Reopened December 6.** This document records the earlier design and execution plan. Resume FCF work from [the annual valuation requirements](requirements.md#4-model-annual-fcf-and-interpret-yield) and the [calculation example under review](annual-fcf-example.md). The previous approval covers the earlier revision.

Task plan generated on 2026-11-30 from the approved [requirements](requirements.md) and [design](design.md). The owner approved it on 2026-12-05 and authorized implementation by Claude Opus subagents at high or xhigh effort. The plan delivers the five slices of the design in order: the v2 prototype with its disproof tests, evidence capture and storage, the reconciled historical issuer, drivers and forecast, then yields and peer review.

## Completion rules and execution lanes

- **Size.** Each sub-task is bounded to about 1 to 3 hours of focused work. If inspection shows it is larger, split the responsibility before editing.
- **Caps.** Every production task registers its files in the maintained inventory and passes whole-file limits of 400 physical lines, 300 logical units and 50 units per function, using the gate in [complexity checks](../../../docs/complexity.md) with a changed-file manifest for each fork. The line "Caps" in a task names the scope it must pass. If an edit would take an existing file past a cap, extract a cohesive part first.
- **Review.** Each task needs fresh verification and an independent review before its checkbox and commit. A method reaches verified status only once its independent reference is registered, and the reference must not import the method's expressions.
- **Roles.** Follow [delegation](../../steering/delegation.md): at most four active slots including the controller, one heavy build or suite at a time, and bounded xdist and browser workers under [testing](../../steering/testing.md). The controller owns the frozen contracts of task 1, the files listed under "Existing files changed for v2" in the design, the v2 registration file, the v2 contract bundle and consumer mapping, the evidence pin, joins and commits.
- **Evidence.** A failed, missing or skipped check is never accepted evidence. Tests use recorded or synthetic inputs unless a task says otherwise. A live provider run happens only through the recording harness of task 4.2, whose independently reviewed acceptance record states its allowlist, request budget and outputs.
- **Slice close.** Tasks 3.5, 4.13, 6.12, 7.10 and 8.10 close a slice. Each updates the breadth map with the tests actually executed, regenerates the v2 contract bundle if it changed, and builds an image only if the slice changed one.
- **Frozen first.** The contracts of task 1 freeze before any lane fans out. The 14 adopted v1 payload documents and their hashes must stay byte-identical throughout; a task that changes one stops and returns to design. Owner amendment, 2026-12-05: `tests/factors/test_financial_compat_cases.py` pins all modeling source to the revision in the v1 manifest, so after each accepted task that changes source under `services/data-api/qopenbb_data/` or `pipeline/qopenbb_ci/modeling_*.py` the controller adds a re-adoption commit that moves only `source_revision` in `contracts/modeling/v1/manifest.json` and `contracts/consumers/financial-modeling/provider.lock.json` to that task's commit. Until that commit exists, the 12 compat cases fail on the uncommitted source; workers run the rest of the suite and the controller runs the compat cases after re-adoption.

| Lane | Opens after | Exclusive writable scope | Joins at |
| --- | --- | --- | --- |
| A. Mapping | 4.3 | The two statement mapping modules and the interim derivation module | 4.8 |
| B. Evidence capture | 4.3 | One issuer directory under `verification/issuer-evidence/` per task | 4.13 |
| C. Historical schedules | 6.1 | One schedule module and its tests per task | 6.7 |
| D. Workspace App | 2.6 | The Workspace fork widget directory and bridge registration | 10.2 |

Lanes B and D may overlap the others. Lane D tasks start when their declared dependencies are met. Outside these lanes, work is sequential. A `(P)` task outside a lane (5.2, 6.10, 8.4, 8.5) may run beside its preceding peer within the slot limit, inside the boundary it names.

## Tasks

- [x] 1. Foundation: ownership inventory and frozen contracts
- [x] 1.1 Register storybook ownership and planned checks
  - Add the new modeling paths, the v2 pipeline generator, the evidence directory and the Workspace widget directory to the maintained inventory with this specification as owner, and record documented exclusions for tests, evidence files and generated v2 documents.
  - Add planned capability entries for the six requirement sections to the breadth map, each marked planned and linked to its criteria.
  - Done: the complexity gate resolves the new scope without an unmapped path, and the breadth map lists the storybook capabilities as planned with no test claimed.
  - Caps: configuration only; production caps do not apply.
  - _Requirements: 6.4_

- [x] 1.2 Define the v2 snapshot, resolved source and predecessor reference
  - Version "2" snapshot with origin `service_resolved`, row category `house_verified`, and a capture label per row of `provider_api` or `reviewed_filing`.
  - A resolved source holding bundle, slice and predecessors; a predecessor reference holding parent run, output, method identity and output fingerprint.
  - Done: round-trip examples pass; a v1 snapshot is unchanged and still rejects the new literals; a request with two sources is rejected.
  - Caps: v2 input contracts.
  - _Requirements: 1.3, 3.4, 6.5_

- [x] 1.3 Define the v2 candidate output, output result and run
  - A v2 candidate output and output result carry currency, scale, period and stock or flow. The v2 run holds a v2 snapshot and v2 outputs.
  - Done: a v2 run round-trips with its context; the output fingerprint changes when the context changes; v1 result types are untouched.
  - Caps: v2 result contracts and v2 protocol.
  - _Requirements: 6.1, 6.5_

- [x] 1.4 Define the evidence contracts
  - Evidence bundle, publication receipt and filing fact, with stable fact identity, original label and value, locator, period or balance date, publication and retrieval times, perimeter, currency, scale and sign.
  - Done: examples round-trip; a receipt without an acceptance time, and a filing fact whose capturer equals its reviewer, are rejected.
  - Caps: evidence contracts.
  - _Requirements: 1.3_

- [x] 1.5 Define the revision, peer, finding and chapter row contracts
  - A revision stores owner, parent, bundle, decision instant, ordered peers, scenario drivers, rule versions, child references, status and dependency fingerprints.
  - A peer entry stores listing and share class, rationale, operating comparability, financial period, accounting basis, as-of date and its comparability qualifiers. A finding stores links to the separating factor's benchmark row, the spread, one statement-level driver row and a counter-explanation or open question.
  - A row stores issuer, period, actual or forecast status, measure, basis, value or withholding reason, unit, checks, qualifiers, trace and evidence references, and its origin.
  - Done: examples round-trip; a row with neither a value nor a withholding reason, and a finding missing any required link, are rejected; the contract versions are recorded as frozen.
  - Caps: revision contracts.
  - _Requirements: 5.1, 5.5, 6.1, 6.3_

- [x] 2. The v2 execution path beside an unchanged v1
- [x] 2.1 Admit v2 snapshots in the worker and its transport
  - The worker selects the snapshot class from the descriptor's declared input schema version, and the transport admits the v2 contract types.
  - Done: a test-only v2 method receives a v2 snapshot in the child process; a v1 method still rejects a v2 snapshot with the installed schema mismatch error; existing v1 execution tests pass unchanged.
  - Caps: the worker and transport files as whole files.
  - _Requirements: 6.5_

- [x] 2.2 Build v2 runs through the lifecycle
  - Make the run class and output class parameters of the lifecycle and output resolution, and write each v2 output's financial context before verification takes the fingerprint.
  - Done: the test-only method produces a verified v2 run whose output fingerprint covers its context; a perturbed reference yields a mismatch and a withheld display value; v1 lifecycle tests pass unchanged.
  - Caps: the lifecycle and output validation files as whole files.
  - _Requirements: 6.5_

- [x] 2.3 Store v2 runs separately
  - Give the run store and its worker process a run class, and place v2 runs in their own directory.
  - Done: a v2 run saves and reopens under its owner; a v2 run ID at the v1 reader and a v1 run ID at the v2 reader both return not found; another owner cannot read it.
  - Caps: the run store, its transport and its worker as whole files.
  - _Requirements: 6.3, 6.5_

- [x] 2.4 Share one capacity gate across both executors
  - Create the gate once at application start and inject it into the v1 and v2 executors.
  - Done: while a v2 child runs, a v1 evaluation receives the installed capacity refusal, and the reverse; after the child ends the next request is admitted.
  - Caps: the execution and orchestrator files as whole files.
  - _Requirements: 6.6_

- [x] 2.5 Mount the v2 registry, discovery and run reader
  - A separate v2 method registry holding one clearly labelled test-only method, a second application mounted beside v1, signed v2 discovery and an owner-checked v2 run reader. The v1 registration list is not edited.
  - Done: v2 discovery lists only v2 methods; v1 discovery output is unchanged; an unauthenticated v2 read is refused.
  - Caps: v2 registration, discovery and transport modules, and the application start file as a whole file.
  - _Requirements: 6.1, 6.5_

- [x] 2.6 Generate and adopt the v2 contract bundle
  - A v2 document generator and adoption test beside the v1 ones, producing the v2 provider bundle and its consumer mapping. The controller owns both from here on; later tasks that add methods or routes regenerate them through this generator.
  - Done: the v2 adoption test passes on the generated bundle, and the existing v1 adoption test still passes with the v1 documents byte-identical.
  - Caps: the v2 generator; generated documents are a recorded exclusion.
  - _Requirements: 6.5_

- [x] 3. Frozen evidence resolution and verified predecessors
- [x] 3.1 Store immutable owner-scoped evidence bundles
  - Save and load a bundle by ID under its owner, reusing the exclusive-publication primitive of the run store.
  - Done: a saved bundle reloads identically; a second write to the same ID fails; another owner receives the same error as for a missing bundle.
  - Caps: evidence store.
  - _Requirements: 1.3, 6.3_

- [x] 3.2 Resolve a bundle slice into a child snapshot
  - Under the calling principal, restrict a bundle to one issuer, a target period end and named tables, keep the market value row on the cutoff date, and emit a v2 snapshot. A yield slice holds annual statement rows only.
  - Done: on a synthetic bundle, the slice excludes rows after the target period end and keeps the cutoff-date market value; the restriction is recorded on the request; a public evaluation request carrying a resolved source, a `house_verified` row or a `service_resolved` origin is rejected.
  - Caps: evidence resolver and v2 orchestrator.
  - _Requirements: 1.3, 4.5, 6.5_

- [x] 3.3 Admit verified parent outputs as predecessor rows
  - Load each parent under the principal and write one `house_verified` row per predecessor: value and context from a v2 parent, dimensionless outputs only from a v1 parent that is `service_acquired` on the bundle's acquisition identity.
  - Date a historical row at its period end and a forecast row at the cutoff date with the forecast period in its context. Set availability to the latest availability among the parent's cited source records. Use the parent output fingerprint as the source identity.
  - A method that declares a nullable predecessor table receives a withheld parent as a null row with its reason; every other method rejects a withheld, unverified or fingerprint-mismatched parent.
  - Done: a two-child chain on the test-only method produces a verified child whose trace cites the predecessor row; a duplicated parent run leaves the child's input fingerprint unchanged; a caller-supplied v1 run is refused as a parent.
  - Caps: predecessor row module.
  - _Requirements: 3.4, 5.6, 6.1, 6.5_

- [x] 3.4 Run the installed FCF yield from a bundle slice
  - Bind the installed yield method in the v2 registry. For a method declaring snapshot version "1", emit the slice as a v1 snapshot with origin `service_acquired` and the bundle's acquisition identity, and publish an ordinary v1 run.
  - Done: a synthetic bundle yields a verified `fcf_yield` under the identity `issuer_fcf_yield@1`, readable at the v1 run reader and by the saved-output widget contract; quarter rows in the bundle do not reach the slice.
  - Caps: v2 orchestrator and resolver.
  - _Requirements: 4.1, 4.5_

- [x] 3.5 Prove the three disproof conditions of the v2 path
  - One integration check covering: the adopted v1 bundle is byte-identical; no caller-supplied number enters a chain as a service result; the installed rule and reference helpers process a v2 snapshot without edits to v1 types.
  - Done: the check passes and is wired into the portable verification gate; the slice-close updates are made. If any condition fails, stop and return to design before starting task 4.
  - Caps: tests only; production caps do not apply.
  - _Depends: 2.6, 3.3, 3.4_
  - _Requirements: 6.5_

- [ ] 4. Reviewed evidence, acquisition and freezing
- [ ] 4.1 Load the reviewed evidence set
  - Read receipts and filing facts from an evidence directory at a stated digest, which task 4.13 later fixes as the image pin, each with capturer, a different reviewer and a review record. Convert the retained SAP and Apple captures, including the SAP quote receipt and decision time, into the same format.
  - Done: the retained SAP and Apple evidence loads; a file with a missing review record, a matching capturer and reviewer, or a digest mismatch is rejected with a named reason.
  - Caps: reviewed evidence loader.
  - _Requirements: 1.3_

- [ ] 4.2 Deliver the recording harness and its acceptance record
  - A bounded script that calls only allowlisted data API statement, share and quote reads for named listings, enforces a stated request budget, and writes responses with endpoint, parameters, retrieval time and hashes and without credentials. An independent reviewer inspects it before any live run and records the acceptance.
  - Done: the harness passes a dry run against a stub; the acceptance record names the allowlist, the budget and the output location; a request outside the allowlist or above the budget is refused.
  - Caps: verification tooling only; production caps do not apply.
  - _Requirements: 6.4_

- [ ] 4.3 Record provider statement responses for the six issuers
  - With the accepted harness, record annual balance sheet, income, cash flow and share responses for SAP.DE, Oracle, Salesforce, Workday, ServiceNow and ExxonMobil, and one cumulative half-year and first-quarter cash flow pair for SAP.DE.
  - Done: the recordings exist as test inputs with their hashes and request count; the search for lease, restricted cash, impairment and disposal fields in the vendored provider source is repeated and its result recorded; an entitlement failure is recorded as a blocker for the affected issuer and not replaced by synthetic data.
  - Caps: no production code; production caps do not apply.
  - _Requirements: 6.4_

- [ ] 4.4 Acquire issuer statements and market value within bounds
  - Expand a request into allowlisted data API reads, one call per issuer and dataset, inside the installed time and size bounds: five completed fiscal years, the earlier opening balance sheet, the revenue of the year before the first, and the market value at the cutoff. Classify acquisition errors.
  - Done: against the recordings, the acquisition returns original values with field names, units, timestamps and coverage; a request above the issuer limit, an oversized response and a timeout each fail with a specific error; missing years are reported as gaps.
  - Caps: issuer acquisition client and its transport.
  - _Requirements: 1.1, 1.2_

- [ ] 4.5 (P) Map IFRS statements to house lines
  - Versioned mapping from provider and filing lines to the house balance sheet, income and cash flow lines, keeping original labels, signs, units and residual categories.
  - Done: a recorded SAP fiscal year maps with every material line assigned or placed in a named residual category, and the original value of each mapped line stays reachable.
  - Caps: IFRS mapping module.
  - _Boundary: IFRS mapping_
  - _Depends: 4.3_
  - _Requirements: 1.3, 2.1_

- [ ] 4.6 (P) Map US GAAP statements to house lines
  - The same mapping for US GAAP issuers, including the lease note lines the leverage factor needs.
  - Done: a recorded Oracle and a recorded ExxonMobil fiscal year map with every material line assigned or in a named residual category, including inventory for ExxonMobil.
  - Caps: US GAAP mapping module.
  - _Boundary: US GAAP mapping_
  - _Depends: 4.3_
  - _Requirements: 1.3, 2.1_

- [ ] 4.7 (P) Derive standalone quarters from cumulative filings
  - Subtract compatible cumulative amounts on the same basis. The derived row carries the later filing as its source, a versioned transformation naming both sources, quarterly frequency, no year-to-date marker, a period of 84 to 98 days and the capex sign basis.
  - Done: the recorded SAP half-year and first-quarter pair yields a second quarter that the installed selector accepts; a gap, an overlap and mixed restatement vintages are each rejected; a balance sheet stock keeps its observation date.
  - Caps: interim derivation module.
  - _Boundary: interim derivation_
  - _Depends: 4.3_
  - _Requirements: 1.5_

- [ ] 4.8 Freeze a bundle with publication and cutoff rules
  - Join provider rows, receipts and filing facts by financial identity and period. Only a receipt sets publication time; a provider date equal to period end is flagged as a placeholder; a fact without a receipt is ineligible for point-in-time measures. Keep provider and filing values that disagree, with the difference. Keep restatements as separate vintages.
  - Stamp the decision instant at freeze, at or after the last receipt and before local midnight in every listing's zone, with no row published or vintaged after it, and fix the evaluation time at or after it. For a retained capture, use its recorded decision time and acquire nothing.
  - Record issuer, share class, perimeter, currency, fiscal year end, latest available filing and the readiness of the three statements.
  - Done: a fixture freeze produces a bundle whose rows all satisfy the installed eligibility test at the stamped instant; a retained-capture freeze reproduces the recorded decision time; a restatement published after the instant is excluded; a missing opening balance is a visible gap; a partial current year is labelled separately.
  - Caps: bundle freeze module.
  - _Depends: 3.1, 4.1, 4.4, 4.5, 4.6, 4.7_
  - _Requirements: 1.1, 1.2, 1.3, 1.5, 4.2_

- [ ] 4.9 Reproduce the retained SAP and Apple cases from their converted captures
  - Freeze each single-issuer bundle from its converted capture and run the yield through the route of task 3.4.
  - Done: with no network call, the SAP analysis returns 3.7855431005897290522658664811512252004 percent, which rounds to 3.7855431%, and the saved v1 run names the publication receipt in a row transformation; the Apple case is withheld for missing market-value publication evidence.
  - Caps: tests and evidence files only; production caps do not apply.
  - _Depends: 3.4, 4.8_
  - _Requirements: 4.4_

- [ ] 4.10 Capture and review the SAP.DE evidence set
  - Publication receipts for each filing used, including the half-year and first-quarter filings, and the filing facts the design lists, for FY2021 to FY2025 with FY2020 revenue and the opening balance sheet. Each file has a capturer, a different independent reviewer and a review record. The recordings of task 4.3 serve as the comparison basis.
  - Done: the set loads through the loader of task 4.1, and every historical SAP row has a receipt showing publication by the intended cutoff.
  - Caps: evidence files only; production caps do not apply.
  - _Boundary: SAP.DE evidence directory_
  - _Depends: 4.1, 4.3_
  - _Requirements: 1.3, 6.4_

- [ ] 4.11 (P) Capture and review the peer evidence sets
  - For Oracle, Salesforce, Workday and ServiceNow, for the latest completed fiscal year and the year before: receipts, the lease note, the depreciation line, share class coverage, and the debt issuance, repayment and other movements their balance sheet tie and debt roll-forward need.
  - Done: each peer's set loads and supports its four factors, or names the factor expected to be withheld and why. Split this task per peer if one set exceeds the size bound.
  - Caps: evidence files only; production caps do not apply.
  - _Boundary: one evidence directory per peer_
  - _Depends: 4.1, 4.3_
  - _Requirements: 5.1, 6.4_

- [ ] 4.12 (P) Capture and review the ExxonMobil evidence set
  - Receipts and filing facts for five fiscal years, including inventory movements, production volumes and realized prices.
  - Done: the set loads and supports the reconciled history and the price and volume forecast.
  - Caps: evidence files only; production caps do not apply.
  - _Boundary: ExxonMobil evidence directory_
  - _Depends: 4.1, 4.3_
  - _Requirements: 6.4_

- [ ] 4.13 Package the evidence set in the modeling image and pin it
  - Add the evidence directory to the modeling image build inputs and record its digest as a pin that the loader checks. The controller updates the pin when lane B evidence is accepted.
  - Done: the staged image inputs contain the six issuers' evidence and the retained captures; the loader refuses a set whose digest differs from the pin; the slice-close updates are made.
  - Caps: build definition and pin only; production caps apply to any changed build code as whole files.
  - _Depends: 4.10, 4.11, 4.12_
  - _Requirements: 1.3, 6.4_

- [ ] 5. Analysis coordination
- [ ] 5.1 Store operations with idempotent starts
  - Persist an operation with its authenticated subject, plan, progress and outcome. Deduplicate identical retries by owner, idempotency key and payload digest.
  - Done: an identical retry returns the first operation; a different payload under the same key conflicts; the stored subject survives a process restart.
  - Caps: operation store.
  - _Boundary: operation store_
  - _Requirements: 6.3_

- [ ] 5.2 (P) Store revisions with exclusive successor records
  - Save an immutable revision manifest and make it current by exclusive creation of a successor record keyed by owner, analysis and parent revision.
  - Done: two edits from one parent leave exactly one current revision; the losing revision stays readable by ID; the previous revision stays current when publication does not complete.
  - Caps: revision store.
  - _Boundary: revision store_
  - _Requirements: 6.3, 6.5_

- [ ] 5.3 Expand an analysis into children and dependencies
  - Turn a listing, peers, scenarios and a bundle into an ordered plan of children, one issuer, one period or scenario year and one method each, with one multi-issuer child allowed. Read each parent's tie result: where every output of a dependent method is listed as withheld for that result, record a withheld child with the failed check as its reason instead of evaluating it.
  - Done: on fixture method descriptors, a failed tie result withholds the fully dependent child with its reason and still plans the partly dependent child; the plan stays within the provisional limits of eight issuers and 96 children and rejects a larger request.
  - Caps: analysis plan module.
  - _Depends: 3.3_
  - _Requirements: 2.5, 6.1_

- [ ] 5.4 Run a plan one child at a time and recover
  - A background worker executes the plan, holds the capacity slot for one child, waits and retries on refusal, records each outcome, and publishes only when every planned child has one. On startup it resumes operations with unrecorded children, recovering a published child by its run ID before retrying.
  - Done: a plan completes while a colliding v1 evaluation is refused once and then admitted; a restart in mid-plan resumes without re-running recorded children; an interrupted first analysis reports progress or failure and never a completed finding; a transient failure leaves the previous revision current with the attempt visible.
  - Caps: analysis runner module.
  - _Depends: 2.4, 5.1, 5.2, 5.3_
  - _Requirements: 6.3, 6.6_

- [ ] 5.5 Project a revision into chapter rows
  - Order observed, derived and forecast columns per chapter and return, for each displayed number, its row identity, source and run references, checks, qualifiers and status.
  - Done: from a fixture revision, every row reaches its signed output, assumptions, source rows and independent check; a withheld row carries its reason; reading a section performs no acquisition.
  - Caps: analysis projection module.
  - _Depends: 5.2_
  - _Requirements: 6.1, 6.5_

- [ ] 5.6 Serve analyses over the authenticated v2 listener
  - Start a revision, read an operation, read a manifest with section summaries, and page a section. The request carries no decision instant. A request may name a packaged retained capture instead of acquiring. Every read enforces the owner boundary. The controller regenerates the v2 contract bundle and consumer mapping with the new routes.
  - Done: the four routes work end to end on the test-only method; another owner's operation, revision, evidence and section each return not found; the v2 adoption test covers the new routes.
  - Caps: analysis transport module.
  - _Depends: 5.4, 5.5_
  - _Requirements: 6.1, 6.3_

- [ ] 5.7 Benchmark coordination overhead on a synthetic full plan
  - Run a synthetic plan of about 55 children through the real runner and executor and record request, execution and storage measurements.
  - Done: the measurements are recorded and the provisional limits are confirmed, or a revised limit is proposed to the owner before method work opens.
  - Caps: tests only; production caps do not apply.
  - _Requirements: 6.4_

- [ ] 6. The reconciled historical issuer
- [ ] 6.1 Classify reconciliation residuals into bands
  - The house statement line taxonomy and the three-band result: pass at one presentation unit, within rounding up to half a unit per summed line plus half, fail above.
  - Done: residuals of 1, 2 and 7 units over twelve lines classify as pass, within rounding and fail; the band is stated with its line count.
  - Caps: statement line and band modules.
  - _Requirements: 2.5_

- [ ] 6.2 Tie the balance sheet and the cash bridge
  - The `issuer_statement_ties` method for one fiscal year: assets less liabilities less total equity including noncontrolling interests, net income to reported operating cash flow through noncash items and operating movements, and opening cash plus all flows to closing cash on a common restricted-cash basis. Emit each residual, line count and tie result. No balancing line.
  - Done: a recorded SAP year ties with stated residuals; an injected residual above its band produces a fail with its sign; restricted cash appears as its own line.
  - Caps: balance tie and cash tie modules.
  - _Requirements: 2.1, 2.2, 2.5_

- [ ] 6.3 Verify the ties independently and register the method
  - An independent reference that recomputes each residual from the underlying rows, and the method's registration with its rules and tolerances.
  - Done: the method runs as a v2 child and reaches verified status; perturbing one mapped total makes the reference refuse verification.
  - Caps: ties reference and registration.
  - _Requirements: 2.5, 6.5_

- [ ] 6.4 (P) Roll operating working capital
  - Opening, movement and closing for receivables, inventory and payables, connected to the cash flow lines after disclosed FX and acquisition movements. An undisclosed difference is shown as an unexplained movement with its sign and is not a failure.
  - Done: one receivable balance is traceable from dated opening and closing balances to working capital and operating cash flow; operating movements are separated from cash and financing; ExxonMobil's recorded year shows a populated inventory schedule.
  - Caps: working capital module.
  - _Boundary: working capital schedule_
  - _Depends: 6.1_
  - _Requirements: 2.3, 2.4_

- [ ] 6.5 (P) Roll PP&E and debt
  - PP&E through additions, depreciation, disposals, impairment, right-of-use additions, FX and acquisitions; debt through borrowing and repayment. Each schedule emits its residual, line count and tie result.
  - Done: a recorded year rolls both schedules from filing facts; a missing movement leaves a visible residual and a fail above the band; debt and unrestricted cash are exposed for net debt.
  - Caps: fixed assets and debt module.
  - _Boundary: fixed assets and debt schedule_
  - _Depends: 4.10, 6.1_
  - _Requirements: 2.3, 2.4_

- [ ] 6.6 (P) Roll equity
  - Equity through income, distributions, issuance, repurchases, OCI and other movements, with parent equity and noncontrolling interests separate.
  - Done: a recorded year rolls equity from filing facts with its residual and tie result; reclassifications are identified where disclosed.
  - Caps: equity roll module.
  - _Boundary: equity schedule_
  - _Depends: 4.10, 6.1_
  - _Requirements: 2.3, 2.4_

- [ ] 6.7 Assemble the roll-forward method
  - Combine the three schedule modules into the `issuer_roll_forwards` method for one fiscal year, with fixed output identities for each schedule's opening, movements, closing, residual, line count and tie result, and the unexplained working-capital movement.
  - Done: one recorded year produces all six schedules from a single method call with opening equal to the prior year's closing.
  - Caps: roll-forward assembly module.
  - _Depends: 6.4, 6.5, 6.6_
  - _Requirements: 2.3, 2.4_

- [ ] 6.8 Verify the roll-forwards independently and register the method
  - An independent reference that recomputes each schedule's closing balance and residual from the underlying rows, and the method's registration.
  - Done: the method runs as a v2 child and reaches verified status; perturbing one movement makes the reference refuse verification.
  - Caps: roll reference and registration.
  - _Requirements: 2.3, 2.5, 6.5_

- [ ] 6.9 Compute performance ratios and apply the sector exclusion
  - The `issuer_performance` method: revenue growth, operating margin, EBITDA, cash conversion, capex to revenue and the three day counts on the closing-balance convention with actual fiscal days. Each ratio exposes numerator, denominator, averaging convention and unit. Growth flags a 53-week year, a perimeter change and a discontinued operation.
  - A blocking rule on the tie result predecessors withholds the days on a failed balance sheet tie and cash conversion on a failed cash or CFO tie, and leaves margin and growth available.
  - An issuer reporting net interest income or insurance premiums as primary revenue, or classified as a bank or insurer, has industrial measures withheld with the incompatible definitions named.
  - Done: five recorded years produce each ratio with its components; nonpositive revenue, prior revenue or EBITDA withholds the affected ratio only; a failed balance sheet tie withholds the days and not the margin; a bank fixture is withheld with the reason.
  - Caps: performance module.
  - _Depends: 6.3, 6.8_
  - _Requirements: 1.4, 2.5, 3.1, 4.3, 5.2_

- [ ] 6.10 (P) Bridge stock compensation and share count
  - The `issuer_sbc_bridge` method: reported basis, a separately labelled economic-cost adjustment, cash-settled awards separated, and issuance and repurchases reconciled to share count.
  - Done: where recurring SBC is already charged in the starting measure the adjustment is zero; an EBITDA that excludes SBC reconciles to one that includes it when SBC is the only adjustment; unknown treatment withholds the adjusted result only; repurchases without issuance, timing and price evidence are not assigned to dilution.
  - Caps: SBC module.
  - _Boundary: SBC bridge_
  - _Depends: 6.3_
  - _Requirements: 3.1, 3.6_

- [ ] 6.11 Verify performance and SBC independently and register both
  - Independent references for both methods, recomputing each ratio and the adjustment from the underlying rows, and their registration.
  - Done: both run as v2 children and reach verified status; a perturbed ratio and a perturbed adjustment are each refused.
  - Caps: performance and SBC references and registration.
  - _Depends: 6.9, 6.10_
  - _Requirements: 3.1, 3.6, 6.5_

- [ ] 6.12 Integrate the historical issuer on recorded evidence
  - Run a full historical analysis for SAP.DE and for ExxonMobil from bundles frozen out of the recordings and reviewed evidence, through the coordinator: ties, roll-forwards, performance and SBC for five years.
  - Done: each historical balance sheet, closing cash and schedule shows its residual and band; one injected failure withholds exactly the outputs in the design's table and leaves the independent observations inspectable; whether SAP's Qualtrics disposal raises the perimeter flag is confirmed from the filings and recorded; the slice-close updates are made.
  - Caps: tests and evidence only; production caps do not apply.
  - _Depends: 4.10, 4.12, 5.6, 6.11_
  - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 3.1_

- [ ] 7. Drivers and three forecast years
- [ ] 7.1 Define drivers and scenarios
  - Named, versioned, analyst-owned assumptions with rationale, unit and source or owner: growth or volume and price, margin, the three day counts, percentages for other operating lines, depreciation and capex ratios, interest rates on debt and cash, tax rate, distributions, minimum cash and any facility. Base, upside and downside as in the design for SAP.DE and for ExxonMobil.
  - Done: the base SAP growth equals the compound rate over the four intervals from FY2021 to FY2025; every balance sheet line has a named driver or is held at its last actual value with that stated; each scenario retains its assumptions and baseline.
  - Caps: forecast driver module.
  - _Requirements: 3.2, 3.3_

- [ ] 7.2 Project revenue from growth or from price and volume
  - Revenue from a stated growth rate, or from the last actual revenue scaled by a volume change and a realized price change relative to the last actual year.
  - Done: an ExxonMobil scenario with a 15 percent price change and flat volume moves revenue by 15 percent; a SAP scenario compounds its growth rate; units are stated for each driver.
  - Caps: forecast revenue module.
  - _Requirements: 3.2_

- [ ] 7.3 Project the income statement
  - Cost and margin assumptions set operating income; interest accrues on opening debt and opening cash; tax applies at the stated rate.
  - Done: one scenario year produces a complete income statement from the drivers and the prior closing balances, with no dependence on the same year's closing cash or debt.
  - Caps: forecast income module.
  - _Requirements: 3.2, 3.3_

- [ ] 7.4 Project the balance sheet and its roll-forwards
  - Operating balances from the day and percentage drivers; PP&E from capex and depreciation; equity from income, distributions and repurchases; debt held flat unless a repayment or draw is stated.
  - Done: one scenario year produces closing balances and the cash, debt and equity roll-forwards from supplied prior closing balances.
  - Caps: forecast balance module.
  - _Requirements: 3.2, 3.3_

- [ ] 7.5 Derive cash, the balance check and the funding need
  - Ending cash from the projected cash flow statement, an independent balance check on the projected balance sheet, and the funding need when cash falls below the stated minimum. A draw happens only with a stated facility, dated at year end. An unfunded shortfall carries forward as a labelled negative balance and marks the financing decision open.
  - Done: the projected balance sheet balances without a plug; a shortfall with no facility shows the funding need and the open decision; with a facility the draw appears at year end and its interest starts the next year.
  - Caps: forecast cash flow and financing modules.
  - _Requirements: 3.3, 3.4_

- [ ] 7.6 Assemble the forecast method
  - The `issuer_forecast` method for one scenario year, taking the prior year's closing balances as a predecessor table and emitting fixed output identities for the three statements, the roll-forwards, the balance check and the funding need.
  - Done: called directly with a fixture predecessor table, three successive scenario years chain from one year's closing balances to the next year's opening balances.
  - Caps: forecast assembly module.
  - _Requirements: 3.2, 3.3_

- [ ] 7.7 Verify the forecast independently and register the method
  - Independent references for the income statement and for the balance sheet and cash flow, recomputing each scenario year from the predecessor balances and assumptions, and the method's registration.
  - Done: three chained scenario years run as v2 children and reach verified status for each of three scenarios, starting from the last reconciled actual year; a forecast that would start from an actual year with a failed balance sheet or cash tie is withheld; a perturbed driver application is refused.
  - Caps: forecast income and balance references and registration.
  - _Depends: 6.3, 7.6_
  - _Requirements: 3.3, 6.5_

- [ ] 7.8 Compute, verify and register the forecast yield
  - The `issuer_forecast_fcf_yield` method on projected operating cash flow, capex and the stated current capitalization, with a method identity distinct from the historical yield, its independent reference in a forecast yield reference module, and its registration.
  - Done: the method runs as a v2 child on forecast predecessors and reaches verified status; each scenario year shows a yield labelled with the capitalization date; the method identity differs from `issuer_fcf_yield`.
  - Caps: forecast yield module, its reference and registration.
  - _Requirements: 4.2, 4.5_

- [ ] 7.9 Integrate driver edits and the collections example
  - Through the coordinator: a driver edit creates a new revision that reuses the frozen bundle, recomputes the affected forecast years, yields and conclusions, and keeps the original run.
  - Done: in the controlled example, one more unit of closing receivables raises operating working capital by one, lowers operating cash flow, FCF and closing cash by one, leaves revenue unchanged, keeps the balance sheet in balance, and moves the yield from 5.0% to 4.5% on a capitalization of 200; later years apply their own collection assumptions; the edit sends no data request and the source rows are identical across scenarios.
  - Caps: tests only; production caps do not apply.
  - _Depends: 5.6_
  - _Requirements: 3.4, 3.5, 6.3, 6.5_

- [ ] 7.10 Integrate the forecasts of both real issuers on recorded evidence
  - Through the coordinator, forecast three years in three scenarios for SAP.DE from growth and for ExxonMobil from price and volume, starting from the reconciled actuals of task 6.12.
  - Done: an independent recomputation from the frozen actuals and named assumptions matches every scenario year for both issuers; an ExxonMobil price change flows through the three statements; an unfunded shortfall scenario shows the funding need; the slice-close updates are made.
  - Caps: tests only; production caps do not apply.
  - _Depends: 6.12_
  - _Requirements: 3.2, 3.3, 3.4_

- [ ] 8. Yields, peer factors and the finding
- [ ] 8.1 Bind the current-date yield to its target period
  - Plan one yield child per issuer for its latest completed fiscal year, check the returned filing span against the target, and state the age of that fiscal year. Each real historical point is recorded as withheld with a specific reason.
  - Done: an incomplete target period with an older valid year present withholds the requested yield and shows the older result only under its own dates; negative and zero FCF are preserved; missing capex, an unusable capitalization, contradictory units, a filing without a receipt, and a year-end price paired with a filing published later each withhold with a specific reason.
  - Caps: analysis plan module.
  - _Depends: 3.4, 5.3_
  - _Requirements: 4.2, 4.3, 4.5_

- [ ] 8.2 Project the earnings to FCF bridge
  - In the chapter projection, compose the verified CFO tie rows and the yield trace into the bridge from earnings to operating cash to FCF, listing the included capex categories from the mapping, the single sign normalization, and the scope of interest, taxes and other material items.
  - Done: on a fixture revision the bridge rows sum to the FCF used by the yield, and each row reaches its source.
  - Caps: analysis projection module.
  - _Depends: 5.5, 6.3_
  - _Requirements: 4.1_

- [ ] 8.3 Attribute a change in yield
  - The `issuer_yield_attribution` method: the cash-flow effect at the old capitalization, then the capitalization effect at the new cash flow, with the ordering stated and the sign labelled when the new-period cash flow is negative. Its independent reference extends the forecast yield reference module of task 7.8, and the method is registered.
  - Done: the method runs as a v2 child on a fixture of two dated yields and reaches verified status; the two effects sum exactly to the change in percentage points; reinvestment is visible as capex to revenue.
  - Caps: yield attribution module, the reference module as a whole file and registration.
  - _Depends: 7.8_
  - _Requirements: 4.3_

- [ ] 8.4 (P) Compute leverage on a common lease basis
  - The `issuer_leverage` method: debt including lease liabilities, available cash, net debt, adjusted EBITDA and net debt to EBITDA. For a US GAAP issuer add operating lease liabilities to debt and fixed operating lease cost to EBITDA, once, using a depreciation line shown to exclude operating right-of-use amortization. Also emit lease principal paid.
  - A blocking rule on the tie result predecessors withholds leverage on a failed balance sheet tie or debt roll-forward.
  - Done: negative net debt is kept; nonpositive adjusted EBITDA is flagged and withholds leverage; a US GAAP issuer without both lease disclosures has leverage withheld and remains eligible for the other factors; a failed debt roll-forward withholds leverage.
  - Caps: leverage and lease basis modules.
  - _Boundary: leverage_
  - _Depends: 6.11_
  - _Requirements: 2.5, 5.2_

- [ ] 8.5 (P) Reconcile equity value to enterprise value
  - The `issuer_enterprise_value` method: dated equity capitalization plus debt, preferred equity, noncontrolling interests and disclosed pension deficits, less available cash and equity-accounted investments, with class coverage, dilution basis, price date and the balance sheet date stated. A blocking rule withholds it on a failed balance sheet tie or debt roll-forward.
  - Done: a fixture produces the signed claims bridge with no claim counted twice; a missing material claim, and a failed debt roll-forward, each withhold the result.
  - Caps: enterprise value module.
  - _Boundary: enterprise value_
  - _Depends: 6.8_
  - _Requirements: 2.5, 5.7_

- [ ] 8.6 Verify leverage and enterprise value independently and register both
  - An independent reference that recomputes net debt, the lease adjustment, adjusted EBITDA and each claim of the bridge from the underlying rows, and the registration of both methods.
  - Done: both run as v2 children and reach verified status; a perturbed lease add-back and a perturbed claim are each refused.
  - Caps: leverage reference and registration.
  - _Depends: 8.4, 8.5_
  - _Requirements: 5.2, 5.7, 6.5_

- [ ] 8.7 Benchmark the subject against eligible peers
  - The `peer_benchmark` method on nullable predecessors: an eligibility decision per issuer and factor, then per factor the eligible observations, median, spread with units, eligible count, exclusions with reasons, and competition rank with direction and population. The median excludes the subject and duplicate share classes of one economic issuer. Yield and margin carry the lease-basis qualifier with the subject's lease principal paid.
  - Done: eligible peer yields of 2%, 4% and 6% against a subject at 5% give a 4% median and a +1 point spread; removing the 6% peer gives 3% and +2 points with the subject unchanged; a second share class of one peer is excluded from the median; a peer missing EBITDA still counts in the other factors; one peer gives a bilateral comparison, none withholds the benchmark; equal unrounded values share a rank; the forecast benchmark is withheld with its reason.
  - Caps: peer benchmark module.
  - _Requirements: 5.2, 5.3, 5.4, 5.6_

- [ ] 8.8 Verify the benchmark independently and register it
  - An independent reference that recomputes eligibility counts, each median, spread and rank from the predecessor values, and the method's registration.
  - Done: the benchmark runs as a v2 child and reaches verified status; a perturbed median is refused.
  - Caps: benchmark reference and registration.
  - _Requirements: 5.3, 6.5_

- [ ] 8.9 Apply peer edits and save the finding through the coordinator
  - Using the frozen peer and finding contracts: keep analyst inclusion and rationale independently of eligibility; a peer edit creates a new revision that recomputes eligibility, benchmark and finding without a data request; a peer added after the cutoff shows no factors until the set is reacquired; a finding is saved only with its required links and carries no composite score, recommendation or causal claim.
  - Done: removing a peer through the coordinator changes the median and leaves the subject's own values and source rows unchanged; a finding without each required link is refused; a provider multiple without a verifiable basis stays inspectable with its exclusion reason.
  - Caps: analysis plan and transport modules.
  - _Depends: 5.6_
  - _Requirements: 5.1, 5.5, 5.6, 6.3_

- [ ] 8.10 Integrate peer factors and the benchmark on recorded evidence
  - Through the coordinator, compute margin, growth and leverage for SAP.DE and its four peers from bundles frozen out of the recordings and reviewed evidence, and benchmark them. The yield benchmark needs the dated market values of task 10.1 and is exercised in task 10.3.
  - Done: at least three eligible peers support the margin and growth benchmarks; each peer's leverage is computed or withheld with its stated reason; an independent recomputation matches each median; the slice-close updates are made.
  - Caps: tests only; production caps do not apply.
  - _Depends: 4.11, 6.12_
  - _Requirements: 5.2, 5.3, 5.6_

- [ ] 9. The Workspace storybook App
- [ ] 9.1 Split the App into components and reserve the bridge routes
  - Produce the file-level split of the widget directory, one responsibility per file, following [the Workspace experience rules](../../steering/workspace-experience.md): existing shell, widget framing, controls and themes, with no second toolbar or navigation layer. Reserve the v2 routes in the Workspace bridge. The App consumes the controller-owned v2 consumer mapping and does not edit it.
  - Done: the split is recorded in the inventory; an authenticated Workspace session reaches v2 discovery through the bridge and an unauthenticated one is refused.
  - Caps: bridge registration files as whole files.
  - _Boundary: Workspace fork_
  - _Depends: 2.5, 2.6_
  - _Requirements: 6.1_

- [ ] 9.2 Open the storybook and show five years of actuals
  - The opening view states the question, cutoff, security, perimeter, currency, fiscal year end, latest filing and readiness of the three statements. The actuals chapter shows five actual and three separately labelled forecast columns, gaps, the partial current year, and for each input its original line, period, filing and publication date, unit, sign, locator and mapping, with unresolved provider and filing differences.
  - Done: for a recorded revision, displayed values equal the section rows exactly and each drills to its source row; a listing without reviewed evidence shows which ties and factors are withheld.
  - Caps: the App's actuals components.
  - _Depends: 5.6, 6.12_
  - _Requirements: 1.1, 1.2, 1.3, 6.1_

- [ ] 9.3 Show the balance sheet schedules and the cash bridge
  - Opening, movement and closing per schedule, residuals and bands, and a cash waterfall beside the table of its exact signed movements.
  - Done: the waterfall marks equal the adjacent signed rows; a failed tie shows its residual, affected years and withheld findings.
  - Caps: the App's balance sheet components.
  - _Depends: 6.12_
  - _Requirements: 2.4, 2.5, 6.2_

- [ ] 9.4 Edit drivers and show the forecast
  - Scenario selection and driver editing with rationale, the three forecast statements with roll-forwards and balance check, and the five-actual and three-forecast trend with its boundary, units and dates.
  - Done: changing a collection assumption starts a new revision and updates every affected statement, year, yield and conclusion; a view that cannot recompute shows its unavailable status; a cash shortfall shows the funding need.
  - Caps: the App's forecast components.
  - _Depends: 7.9_
  - _Requirements: 3.3, 3.4, 6.2, 6.3_

- [ ] 9.5 Show yields, peers and the finding
  - The FCF bridge and current-date yield with its dates and age, withheld historical points with reasons, forecast yields labelled with the capitalization date, the SBC bridge, the subject's enterprise-value bridge, ordered peer dots beside the factor table with inputs, exclusions, qualifiers and benchmark, peer editing with rationale, and the dated finding with its links.
  - Done: plotted marks equal the adjacent rows; removing a peer updates the benchmark and finding; from the conclusion the analyst reaches the signed output, assumptions, source rows and independent check.
  - Caps: the App's yield and peer components.
  - _Depends: 8.2, 8.9_
  - _Requirements: 4.1, 4.2, 5.3, 5.5, 5.7, 6.1, 6.2_

- [ ] 9.6 Save, reopen and degrade visibly
  - Dashboard state keeps revision references, selections, layout and last-successful source dates. When the modeling listener is unavailable, show statement observations through the existing data connector as separately retrieved source facts with their dates, and mark modeled findings unavailable or stale. Template export carries configuration only. Declare the App in the v2 catalog; the controller regenerates the v2 contract bundle with that declaration.
  - Done: a saved analysis reopens with the same inputs, methods, assumptions, peers and run references and performs no acquisition; with the listener stopped the App shows source facts, the last successful analysis date and stale findings; changing issuer, scenario or peers recomputes dependent views or shows their unavailable status.
  - Caps: the App's state components and the catalog declaration.
  - _Requirements: 6.3, 6.6_

- [ ] 10. Live acquisition and acceptance
- [ ] 10.1 Acquire the peer analysis on a common trading day
  - With the accepted harness of task 4.2, whose allowlist already covers quotes, acquire SAP.DE and its four peers shortly after the US close on a day when both Xetra and the US exchanges traded, and acquire ExxonMobil. In the same session the harness serves its recordings as the data origin of a locally started modeling service, so the service's own acquisition and freeze stamp the decision instant. The frozen bundles are kept and loaded into the packaged service's evidence store for task 10.3.
  - Done: every quote is observed on its listing's local date and published by the stamped instant; the request count and retrieval times are recorded without credentials; a provider entitlement failure is recorded as a visible blocker and not replaced by synthetic data.
  - Caps: no production code; production caps do not apply.
  - _Depends: 4.8, 4.13_
  - _Requirements: 4.2, 5.1, 6.4_

- [ ] 10.2 Pin the Workspace fork and build the candidate images
  - Push the Workspace fork changes, update the source pin to that published commit, and build the modeling and Workspace images with the Dagger definitions, including the pinned evidence set.
  - Done: the images are identified by digest with their source revisions and the evidence digest; the portable checks pass on the integrated revision.
  - Caps: source pin and build inputs; the full complexity gate passes for both forks.
  - _Depends: 4.13, 9.6_
  - _Requirements: 6.4_

- [ ] 10.3 Trace the real case on the packaged images
  - With a background, isolated browser on the candidate images: trace SAP.DE and its four peers from filings to finding on the common trading day, remove a peer, switch to ExxonMobil, compare plotted marks with exact rows, save, and reopen after service recreation. Reproduce the 2026-11-26 SAP case as its own analysis.
  - Done: at least three eligible peers support the yield benchmark; the reopened analysis shows the same frozen run, assumptions, peers and rationales; the retained case shows 3.7855431%; a passing endpoint or rendered chart alone is not recorded as acceptance.
  - Caps: tests only; production caps do not apply.
  - _Depends: 7.10, 8.10, 10.1, 10.2_
  - _Requirements: 6.1, 6.2, 6.3, 6.4_

- [ ] 10.4 Exercise failures and isolation on the packaged images
  - An acquisition outage, a listener outage, a stale concurrent revision, a capacity collision and a second owner. Perturb one calculation.
  - Done: each outage shows the available source observations, the stale dates and the findings needing reevaluation; the stale writer does not replace the current revision; the second owner reads nothing of the first; the independent check refuses the perturbed calculation; the v1 bundle is unchanged.
  - Caps: tests only; production caps do not apply.
  - _Requirements: 6.3, 6.5, 6.6_

- [ ] 10.5 Reproduce the case independently
  - An independent reviewer reproduces the historical ties, the driver-change consequences, the yield, the peer medians and the visible values from the original evidence and named assumptions, and exercises a failed tie, an unavailable denominator and a peer exclusion.
  - Done: the reviewer's record states each reproduced value with its difference and tolerance before display rounding, and each exercised failure.
  - Caps: review record only; production caps do not apply.
  - _Requirements: 6.4, 6.5_

- [ ] 10.6 Close the inventory, breadth and shared-module audit
  - Run the complexity gate across every maintained file the storybook added or changed, including the existing files changed for v2, and reconcile the breadth map with the actual test paths and reviewed evidence. Reconcile the completion checklists in the README and maintained docs.
  - Done: the gate passes with no unreviewed exception; each storybook capability in the breadth map links to an executed test or stays marked unverified; no deferred clause of the first-delivery scope is marked complete.
  - Caps: the whole storybook scope.
  - _Requirements: 6.4_

## Deferred by the approved first-delivery scope

The populated historical yield series in 4.2 and the projected peer comparison in 5.3 have no task. Tasks 8.1 and 8.7 record their withholding reasons. The attribution in 4.3 is verified on a fixture in task 8.3. The trailing period in 4.5 is the latest completed fiscal year, and task 4.7 verifies interim derivation on one recorded pair.

## Implementation Notes

- Put Node 24.22.1 first on PATH (`/home/mc/.nvm/versions/node/v24.22.1/bin` on the Linux host); the size gate and `tests/quality` fail without it. The pipeline pytest configuration rejects `--no-cov`.
- A new or changed modeling source file fails the 12 cases of `tests/factors/test_financial_compat_cases.py` until the controller re-adopts the v1 source pin after the task commit. Run the full regression suite, not only focused files, and report that file separately.
- Task 2.1: choose the snapshot class so that a v1 method given a v2 payload returns the installed `input_schema_mismatch` error. Validating by the payload's `schema_version` achieves this; selecting only by the method's declared version returns `invalid_input_snapshot` instead.
- Tasks 3.3 and 8.7: two share classes of one issuer are two valid predecessor references, but rows with the same `entity_id` collide on the inherited table key. In multi-issuer tables, key the row by the parent slice's listing and take the economic issuer from the analyst-owned peer entries.
- Task 5.5: the source ID of a never-evaluated parent has the same form as an output fingerprint. Resolve drill-down through the request or manifest, not the run store. The plan must generate withholding reasons deterministically from the failed check, since the wording enters the row identity.
- Tasks 2.1 and 2.2: the candidate class is fixed to `CandidateResult` in `validation/lifecycle.py`, `service/execution_worker.py` and `service/execution.py` (`result_type=CandidateResult`), so both tasks must parameterise it, not only the run and output classes. The installed `resolve_outputs` builds v1 outputs and drops the context; only `verify_outputs` keeps it. Task 2.2 should also test that a context the candidate stated survives withholding by a rule and by a reference mismatch.
- Task 3.3: a withheld v2 output may have a null context. Build the null row's context from the descriptor unit and the parent slice, with quantity "unknown". Scenario and actual-or-forecast status are not in a run or its output context; read them from the child's slice.
- Contract freeze, 2026-12-05: `modeling_v2_inputs@2`, `modeling_v2_results@2`, `equity_evidence@1` and `equity_revision@1` are frozen. `tests/factors/test_frozen_contract_versions.py` pins each family's schema digest; a shape change fails it until the family's version moves, and that is a controller decision. Row and fact identities are pinned by golden IDs.
- Every new modeling `.py` file must be added to `RUNTIME_FILES` in `pipeline/qopenbb_ci/runtime_inputs.py` in the same task, or the packaged modeling service fails on import. `tests/delivery/test_modeling_image.py` and `tests/delivery/test_data_image.py` check this and are part of the regression run.
- Importing the worker now loads the v2 contract modules, which adds about 80 ms to each child start, v1 evaluations included (measured in the task 2.1 review). Accepted as a known cost.
- Tasks 5.2 and 8.9 must call `require_explained_peer_removals` with the real parent revision before saving an edit and test the refusal. A revision holds at most base, upside and downside scenarios, so the unfunded shortfall of task 7.10 is a driver edit inside one of them. Task 3.3 must build predecessor rows through validation, not `model_copy`, or the transport refuses the row.
- Task 2.2 left the installed child job v1-only on purpose: `service/evaluation.py` calls `evaluate_run` with the v1 classes, so a v2 method through it ends in `execution_failed` (pinned by `test_installed_v1_job_refuses_a_v2_method_instead_of_downgrading_it`). Task 3.2 needs its own child job that passes `CandidateResultV2`, `OutputResultV2` and `ModelRunV2`, and a v2 form of the partial-eligibility withheld candidates. The reference checks only the value; the context is stated by the method and sealed by the fingerprint.
- Task 2.3 names v2 run files `{run id}.v2.json` and v1 files `{run id}.json`, so the two stores cannot collide even on one directory. Task 2.5 must still build the v2 store on its own directory, `FileRunStore(<QOPENBB_MODEL_RUN_DIR>/v2, ModelRunV2)`, and test that directory. The v1 root must already exist, because missing parents are created without mode 0700.
- Task 3.1 wiring for later tasks: build the store as `FileEvidenceStore(<QOPENBB_MODEL_RUN_DIR>/evidence)` with the parent already present, and test that directory at application start. Each owner has a separate bundle ID space, so always load a bundle under the calling principal. Map `BundleNotFound` to 404 like `RunNotFound`, catch `BundleExists` before `EvidenceStoreError`, and keep the blocking write (up to 64 MiB with fsync) off the event loop.
- Task 2.4 gives the gate from `create_app` only to the v1 orchestrator, because no v2 executor exists yet. The task that first builds the v2 executor (2.5 or 3.2) must pass that same gate, extend `test_create_app_creates_one_gate_and_gives_it_to_the_v1_orchestrator` to assert the v2 executor holds the same object, and add one v1 against v2 collision through the application. The gate is process-local; the image starts one listener process. v1 data acquisition runs while the slot is held, so a slow v1 acquisition also refuses v2 children, bounded by the 60 second deadline.
- Task 2.5 does not create `<QOPENBB_MODEL_RUN_DIR>/v2` at start, because an installed listener test requires the run directory to be unchanged by start. Start refuses an unsafe existing `v2`; the first v2 save creates it with mode 0700. Task 3.2 must require the run root to exist and refuse a group- or other-writable root before the first v2 save, because the store's per-open check covers only the `v2` directory. A run root that is a file or unreadable now stops the listener at start; say so in the deployment notes at slice close.
- The v2 application serves only `GET /models` and `GET /runs/{run_id}`. Task 2.6 generates its documents from `v2_method_listing(installed_issuer_methods()[0])`. The test-only method `test-only-context-sum@1` appears in v2 discovery; the Workspace App of Lane D must not present it as an issuer result. It has no nullable predecessor table, so the withheld-parent case of task 3.3 needs its own fixture. `/modeling/v2` is reachable only on the internal listener until Lane D adds bridge routing.
- Task 3.2 handoffs. Nothing builds the resolved orchestrator at application start yet: the task that wires the analysis runner must call `open_resolved_orchestrator(run_root, gate)` inside `create_app` with the application gate, extend `test_create_app_creates_one_gate_and_gives_it_to_the_v1_orchestrator`, call `evaluate` from a worker thread, and map `BundleNotFound` to 404, `SliceUnavailable` to `invalid_request`, and `RunStoreError` and `EvidenceStoreError` to `storage_unavailable`.
- Task 3.3 owes three items from the 3.2 review. (1) `resolve_slice` wraps every snapshot validation error as `SliceUnavailable`, which would present a service defect as a caller error: check plan invariants when the method is bound (the tables of one plan select disjoint rows, each description fits the query) and map any other snapshot validation error to a service-side kind such as `ExecutionError("invalid_input_snapshot")`. (2) Add tests that a scenario target adds no fiscal year end and that the total row bound refuses a slice. (3) Do not date a predecessor from the latest receipt among its cited records while ignoring an undated one: rows without a receipt reach the child by design, and only a method's eligibility rules stop them. Predecessor rows enter through `predecessor_rows=`; a table that only receives predecessor rows is a `SliceTable` with no statements.
- Task 3.4 owes: the yield method's tables in `installed_slice_tables()`, a v1 output path (the v2 binding refuses a version "1" method), `context.basis` on the capex row equal to the `capex_sign` assumption, and a selector by perimeter, segment or share class, because two captures of one line in one table are refused.
- Mapping tasks 4.x: the resolver decides that a balance is annual from the issuer's `fiscal_year` facts and the listing's fiscal year end. A `fiscal_year` fact with a wrong start date, a segment fact on another fiscal calendar or a wrong listing year end would let a quarter-end balance count as annual, so the mappings must emit `fiscal_year` only for consolidated periods about one year long.
- Task 2.6: the v2 bundle in `contracts/modeling/v2/` has no source revision pin. `python -m qopenbb_ci.modeling_documents_v2 check --output contracts/modeling/v2` regenerates from the tree and fails on any drift, and `tests/contracts/test_modeling_v2_adoption.py` is in `pipeline/ci.sh check`. A task that adds a v2 method or route must add the route to `ROUTES` in `modeling_documents_v2_schemas.py` and a request recipe to `OBSERVATIONS` in the adoption test; the controller then regenerates the bundle after the task commit. Workers do not edit `contracts/modeling/v2/`; until the controller regenerates, the v2 adoption test fails on the changed documents and that is expected.
- Owed at slice close 3.5: a v2 section in `docs/modeling-contract.md`, breadth map entries for the new test files, and rows in `.kiro/modeling-impact.toml` for `contracts/modeling/v2/**`, the v2 adoption test and every v2 source and test path added since 50020c7. That gate (the "Verify affected modeling contracts" step) is not part of `pipeline/ci.sh check` and reported unmapped paths before task 2.6.
- Task 3.3 handoffs. Task 3.4 must emit its v1 snapshot with origin `service_acquired` and the bundle's acquisition identity, `cutoff` equal to the slice cutoff, and the provenance query fields built with `slice_restriction()`; otherwise the run is refused as a parent with `parent_slice` or `parent_source`. `evidence_resolver.py` stands at 341 of 400 lines, so the v1 emission goes in its own module. A parent must come from the child's bundle. A cited record later than the child's decision instant refuses the parent with `parent_availability`; an undated cited record leaves the row undated, and only a method's eligibility rules then stop it, so every method of tasks 6 to 8 must apply eligibility rules to its predecessor tables. Two forecast parents of one listing and output in one table share the table key and are refused: task 8.3 declares one predecessor table per compared date. Statement rows carry the issuer and predecessor rows carry the listing as entity; a method must not filter one mixed table by entity across both. A snapshot validation error left after the plan check is `ExecutionError("invalid_input_snapshot")`, a service-side kind.
- Owner decision, 2026-12-06 (raised in the 3.3 review): each `tie_result` is a dimensionless decimal code, 0 for `pass`, 1 for `within_rounding` and 2 for `fail`. The frozen contracts stay as they are. Tasks 6.x emit the code and state it in the method descriptor; the blocking rules of tasks 6.x, 8.4 and 8.5 and the plan of task 5.x read the code from the predecessor row; projections and the Workspace App show the three names. Any other code value is a failed rule, not a pass.
- Task 3.4, binding for task 8.1 (found in the 3.4 review). The installed yield falls back to the latest older complete year: on an FY2025 slice with FY2025 capex missing and FY2024 complete it returns a verified FY2024 yield, and predecessor admission would label that value FY2025, because a v1 parent takes its period from the parent slice. Task 8.1 must compare the period end of the cash-flow rows the run cites with the slice target before any reference is built and, on a mismatch, record the yield as withheld with a reason and no run. Tasks 8.3 and 8.7 take yield parents only from that plan. Task 8.1 also adds the same refusal to `_checked_output` in `predecessor_rows.py` for a v1 parent whose cited rows end before the parent slice's period end, with a test.
- Task 3.4 amends the earlier capex note. The capex row's `context.basis` comes from how the capture presents the line (added into the total gives `cash_outflow_negative`, deducted gives `spending_positive`), not from the `capex_sign` assumption; copying the assumption would verify a capex inflow as spending. Tasks 5.3 and 8.1 must set `capex_sign` from each issuer's capex layout, or the installed rule withholds the yield.
- Task 3.4: the yield plan selects the consolidated perimeter and the listing's share class. A provider row and a reviewed filing line for one consolidated operating cash flow or capex line of one filing still refuse the yield slice as ambiguous. Owner decision, 2026-12-06: the yield reads the reviewed filing line when one exists and falls back to the provider figure otherwise. Task 4.8 implements that preference in the yield plan (a capture order on `SliceTable`, not a caller choice), keeps the refusal for two captures of the same kind, and tests both orders and the fallback; the unused provider value stays in the bundle.
- The contract tests `tests/contracts/test_fmp_batch_b_coverage.py` (2 failures) and `test_fmp_batch_b_consumers.py` (14 errors, no `openbb_core` module) failed before this feature started, belong to another spec and are not part of `pipeline/ci.sh check`.
- Slice close 3.5 (2026-12-06). The three disproof conditions hold, so task 4 may start. Evidence: `tests/factors/test_v2_path_disproof_conditions.py` in `pipeline/ci.sh check` (exit 0, 2774 passed, 13 skipped); the modeling image built through Dagger with the pinned 0.21.8 CLI and the engine container `qopenbb-dagger-engine-events-mtu`, and `tests/delivery/test_modeling_image.py` passed against the loaded image (records under `artifacts/equity-analysis-storybook/task-3.5/image-build-r2/`). A build with a freshly started engine fails on a TLS timeout to GitHub; later slice closes pass `--engine-container`.
- Owner decision, 2026-12-06: `.kiro/modeling-impact.toml` is acceptance metadata outside the size caps, like `.kiro/breadth.toml`. Each task that adds a modeling path adds its map row; the selection from base 50020c7 must report no unmapped path before a push.
- The test of task 3.5 pins 53 v1 modeling files to their digests at 50020c7 and leaves out only the ten files the design lets v2 change. A later task, of this or another spec, that must edit a pinned v1 file returns to design first.
- Handoffs from the 3.5 review. The installed `issuer_reference` refuses snapshot versions other than "1" and leaves the run unverified: every v2 method registers its own independent reference. A resolved v2 slice leaves `context.basis` unset on the capex row; tasks 6.x and 8.1 derive it from the captured presentation as `evidence_v1_snapshot.py` does. The freezing step of task 4 mints the bundle's acquisition identity on the server and never takes it from a request; the parent gate rests on that.
