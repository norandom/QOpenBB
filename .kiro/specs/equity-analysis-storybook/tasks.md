# Equity analysis storybook tasks

**Regenerated on 2026-12-07** from the approved [requirements](requirements.md) and the approved [annual FCF design revision](design-annual-fcf.md), whose 38 owner decisions it follows. The owner approved both on 2026-12-07. The owner approved tasks 4 to 10 on 2026-12-07, with Claude Fable subagents as implementers and independent reviewers, and one run through task 10 that stops at core acceptance or at any blocker or design question. The owner accepted the core and approved tasks 11 and 12 on 2026-12-09: one run through task 12 that stops at each slice close or at any blocker or design question, with GLM-5.4 subagents as implementers and Mistral Large 4 subagents as independent reviewers.

**Review record.** Three independent task-graph reviews on 2026-12-07 (fresh Claude subagents; the gpt-6.2-astra reviewer of the delegation policy is not available in this harness) each returned "needs fixes" and none asked for a return to design. All findings are applied. The fixes of the third round were not re-reviewed: the input tables of the valuation and the yield (tasks 4.3, 8.1, 9.1 and 10.1), the closing price in the bundle of task 11.2, share counts in the anchor parser (task 6.1) and the implementation notes. The owner chose to review the plan in this state.

The plan delivers the calculation core first: annual FCF, its report checks, the valuation and the equity yield, each on issuer-neutral supplied tables with an independent recalculation (tasks 4 to 10). The owner accepts the core before registration (task 11) and the removal of SEC sources from FCF work (task 12). Tasks 1 to 3 are the completed first slice and stay as recorded.

The [plan of 2026-11-30](tasks-2026-11-30.md) is superseded. Its tasks 4.1 to 10.6 rest on the stopped method and must not be implemented. A reference to task 4 or later in a commit, review or handover dated before 2026-12-07 means that earlier plan.

## Completion rules and execution lanes

- **Size.** Each sub-task is bounded to about 1 to 3 hours of focused work. If inspection shows it is larger, split the responsibility before editing.
- **Caps.** Every production task registers its files in the maintained inventory and passes whole-file limits of 400 physical lines, 300 logical units and 50 units per function, using the gate in [complexity checks](../../../docs/complexity.md) with a changed-file manifest for each fork. The line "Caps" in a task names the scope it must pass. The design fixes seven new modules; if an edit would take one past a cap, extract a cohesive part first and report the new file to the controller, who updates the inventory and the packaged runtime file list.
- **Review.** Each task needs fresh verification and an independent review before its checkbox and commit. A method reaches verified status only once its independent reference is registered, and a reference imports nothing from the method modules.
- **Two words kept apart.** "Verified" means the independent recalculation agrees with the method. "Validated" means a fiscal year ties to anchors typed from the issuer's own annual report. A test or a status that mixes them fails review.
- **Roles.** Follow [delegation](../../steering/delegation.md): at most four active slots including the controller, one heavy build or suite at a time, and bounded xdist workers under [testing](../../steering/testing.md). The controller owns the input mapping of task 4.3, the method descriptors once frozen in tasks 5.3, 6.4, 8.1 and 9.1, the packaged runtime file list, the v2 registration file, the v2 contract bundle, the frozen contract families, the v1 source pin, joins and commits.
- **Evidence.** A failed, missing or skipped check is never accepted evidence. Tasks 4 to 11 use synthetic issuer-neutral inputs only: no provider request, no real issuer and no figure copied from a provider. The [example](annual-fcf-net-income-example.md) supplies the expected figures.
- **No SEC source.** No task adds an SEC or EDGAR source, form name or accession number to FCF or valuation work. The events and company-filings document features are outside this plan.
- **Frozen first.** The 14 adopted v1 payload documents stay byte-identical throughout; a task that changes one stops and returns to design. After each accepted task that changes modeling source, the controller re-adopts the v1 source pin as the notes below describe. The frozen contract families change only in tasks 4.2 and 12.2, by the controller.
- **Slice close.** Tasks 10.2, 11.3 and 12.3 close a slice. Each updates the breadth map with the tests actually executed, the inventory and the modeling impact map, and reconciles the checkboxes of the maintained documentation.

| Lane | Opens after | Exclusive writable scope | Joins at |
| --- | --- | --- | --- |
| A. Annual FCF and report checks | 4.3 | The annual FCF method, the report checks, the annual FCF reference and their tests | 10.1 |
| B. Valuation | 5.3 | The valuation method, its reference and their tests | 10.1 |
| C. Equity yield | 6.4 | The yield method, its reference and their tests | 10.1 |

Lane B needs only the frozen outputs of annual FCF, which task 5.3 fixes. Lane C needs the validation status as well, which task 6.4 fixes. Inside a lane and outside these lanes, work is sequential. Lanes B and C share no writable file with lane A or with each other. The table builder of task 4.3 and the anchor parser of task 6.1 are read-only for them, and task 4.1 has already listed every new module for packaging.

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
  - Owner decision 108 (2026-12-09): this line named 6.6, which the task's tests touch only as the capacity gate; 6.6 stays planned and gets its tests with the presentation design.
  - _Requirements: none claimed_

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
  - Owner decision 108 (2026-12-09): this line named 4.1 and 4.5, but the task runs the legacy `issuer_fcf_yield@1`, a separate method identity. For the three new methods, 4.1 is covered by tasks 4 to 7 and 4.5 by tasks 9.1 to 10.1.
  - _Requirements: none claimed_

- [x] 3.5 Prove the three disproof conditions of the v2 path
  - One integration check covering: the adopted v1 bundle is byte-identical; no caller-supplied number enters a chain as a service result; the installed rule and reference helpers process a v2 snapshot without edits to v1 types.
  - Done: the check passes and is wired into the portable verification gate; the slice-close updates are made. If any condition fails, stop and return to design before starting task 4.
  - Caps: tests only; production caps do not apply.
  - _Depends: 2.6, 3.3, 3.4_
  - _Requirements: 6.5_

- [x] 4. Foundation for the annual FCF revision
- [x] 4.1 Register the annual FCF modules and their planned checks
  - Create the seven new modules of the design (three methods, the report checks and three references) as files that hold only their purpose statement, and add them to the packaged runtime file list, so that the image tests pass from the first lane task on and no lane edits that list. The controller re-adopts the v1 source pin once after this task.
  - Add the modules and the issuer anchor folder to the maintained inventory with this specification as owner, and record the anchor files and tests as documented exclusions. Add rows for the new paths to the modeling impact map.
  - Replace the breadth map's planned entries for requirement 4 with the three method identities, each marked planned with no test claimed. The retained v1 yield evidence stays recorded as the legacy factor.
  - Add criterion 4.6 (terminal value) to the breadth map and move the inventory test's criterion count from 34 to 35. That test has failed since the requirements gained 4.6 on 2026-12-06 (`test_breadth_map_covers_every_storybook_criterion_in_six_sections`), before this plan.
  - Done: the complexity gate, the inventory test and the image tests pass with the new files; the impact selection reports no unmapped path.
  - Caps: the seven new modules, which hold no logic yet.
  - _Requirements: 6.4_

- [x] 4.2 Add truthful capture labels for issuer-report rows and projected lines
  - Owner decision 39 of 2026-12-07, after the first attempt at the input mapping found that every captured row must be labelled `provider_api` or `reviewed_filing`, and neither is true for a figure typed from an issuer's report without a review record or for a projected line.
  - Add the capture labels `issuer_report` and `analyst_projection` to the v2 input contract. A projected line is an estimate; an `issuer_report` row is never labelled as provider data. The family version is the snapshot's schema version in this code, so a version 3 would be a new snapshot and run schema. The v2 families exist only in unpushed local commits and no v2 run is saved outside tests, so the owner chose on 2026-12-07 to amend version 2 in place: `modeling_v2_inputs` and `modeling_v2_results` stay at version 2, their pinned digests move, and the record says that version 2 was amended before its first publication. Slice table selection and the v2 contract bundle follow. This is a controller-owned contract change.
  - Done: a row with each new label validates and each mislabelled combination is refused; the frozen-contract test passes on the re-pinned digests at version 2, with the amendment and its reason stated beside the pins; the v2 adoption test passes on the regenerated bundle; every existing version 2 fixture still validates, since the label set only widens; the 14 adopted v1 payload documents are byte-identical and the pinned v1 modeling files are unchanged.
  - Caps: the v2 input contract module and every other production file touched, as whole files.
  - _Requirements: 1.3, 4.1_

- [x] 4.3 Fix how supplied tables, anchors and the status are carried by the v2 rows
  - State, for the controller's acceptance, how the frozen v2 input rows carry each input of the design: the house line name; balance, flow or expense; the printed sign; opening and closing balances; report type and publication date; the report identity, with two reports' versions of one line kept apart; an optional line stated absent; projected lines with their assumption identity and owner; the anchor figures of a year; and the validation status and tie codes as decimal codes. State also that annual FCF results reach the valuation and the yield as `house_verified` rows in exactly the shape predecessor admission builds, with the fiscal year read from the row context, and that the parsed anchor figures enter as anchor rows which the references read.
  - Deliver the shared synthetic table builder that produces the example's three actual years, their anchors and the five projected years under that mapping. The builder also emits annual FCF results as predecessor rows of that shape, and builds each snapshot's provenance from a bundle identity and slice the way the service does (`slice_restriction()` and the bundle's cutoff for the listing), so task 11.2 can reuse it and its parents pass admission. If the mapping needs an owner erratum, the builder is not started until the mapping is accepted. Lanes read the builder and do not edit it.
  - The [input mapping](input-mapping.md) holds the proposal and the owner's decisions 39 to 41: the capture labels of task 4.2, the balance date `as_of` in the anchor file, the five named item names and the status code (1 validated, 0 calculated, not validated). This task writes no production module. If any input still cannot be carried truthfully, stop and bring the finding to the owner before task 5 starts.
  - Done: the controller accepts the written mapping; the builder's snapshots validate against the frozen v2 contracts for every year of the example; the frozen contract digests are unchanged.
  - Caps: tests only; production caps do not apply.
  - _Requirements: 4.1, 1.3_

- [x] 5. Annual FCF from house statement lines
- [x] 5.1 Read one year's house-line table and state the method's inputs
  - Declare the method identity `issuer_annual_fcf@1` with its grain (one actual or projected year), input tables, house line names and units, as section 2 and section 8 of the design list them.
  - Each row declares whether it is a balance, a flow or an expense and its printed sign; convert it once to cash effect. A sign that contradicts the declared kind withholds FCF and is never flipped. Rows of one year that differ in currency or scale withhold FCF.
  - Net income, D&A, the opening and closing operating balances and capex are required. Stock compensation, cash-settled awards, deferred taxes, impairments, lease principal and other named items are optional and count as zero only when the input states the report has no such line; a simply absent line withholds FCF and names the line. A lump "other non-cash items" row without a named item is refused.
  - Read the rows under the mapping accepted in task 4.3.
  - Done: tests on the example's year one read every line with its cash effect; a contradicting sign, a mixed currency, a missing required line, an optional line simply absent and a provider lump each withhold with a specific reason.
  - Caps: annual FCF method module.
  - _Requirements: 4.1, 4.3_

- [x] 5.2 Take each year from one report
  - All flows and balances of a fiscal year, opening balances included, come from the single report chosen for that year: the latest supplied report that shows the year's flows and both balances. With publication dates supplied, the later date is the latest. Without them, the report with the later period end is the latest and an annual report ranks after an interim report of the same period end.
  - Another report's version of the same year is returned as the prior version and never mixed into the calculation. A year without a same-basis opening balance is withheld with that reason.
  - The flows' periods and the balance dates match the fiscal year of the snapshot, and the rows belong to the snapshot's own issuer (decision 53); a year that fails either is withheld with the line named.
  - Done: tests show a restated prior-year row from a later report kept apart as a prior version, a year withheld for a missing same-basis opening balance, and the latest report chosen in each of the three ordering cases.
  - Caps: annual FCF method module.
  - _Requirements: 1.2, 1.5_

- [x] 5.3 Calculate FCF, its adjustments and the shown items
  - Net income, plus D&A per asset class, plus each named non-cash item as its own line, less the change in operating working capital net of the named non-cash movements, less cash paid to settle cash-settled awards, gives derived operating cash flow; less gross capex per asset class and lease principal gives FCF. FCF after stock-compensation cost deducts the equity-settled expense only.
  - A working-capital write-down stays inside its account's change and is not added back. Asset sale proceeds, acquisitions, business disposals and discontinued operations are outputs shown beside FCF and never enter it. US GAAP operating lease cost is not added back. Negative FCF and a genuine zero are results.
  - Each output carries its currency, scale, period and a trace citing the source rows. The outputs include what the later methods read: closing operating working capital, the year's net borrowing passed through unchanged, and the profit attributable to noncontrolling interests. The output list of the method is frozen when this task is accepted; lane B opens then.
  - Done: tests reproduce the example: year one derived operating cash flow 77, FCF 40 and 36 after stock-compensation cost; year two FCF 59 and 54 after stock-compensation cost, with 12 of acquired working capital taken out of the balance change; year three FCF 54 and 49, with asset sale proceeds of 2 shown and capex unreduced. Further tests cover a cash-settled award added back and deducted when paid, a write-down not added back, US GAAP operating lease cost not added back, finance-lease principal deducted, discontinued operations shown and not included, a year with negative FCF and a genuine zero.
  - Caps: annual FCF method module.
  - _Requirements: 4.1, 4.3, 3.6, 2.2_

- [x] 5.4 Recalculate annual FCF independently
  - A reference that takes each account's change and each named movement as a separate cash effect and rebuilds every signed adjustment and the total, importing nothing from the method modules.
  - Sums must match the method exactly at Decimal precision; a mismatch leaves the run unverified. Bind the reference to the method for the lifecycle used in tests.
  - Rerun the method with only the issuer, symbol and listing replaced and compare the outputs.
  - Done: the example's three years verify; a method output altered by one unit in a test double leaves the year unverified; the identifier-swap run is identical apart from identifiers; an import check proves the reference does not import the method package.
  - Caps: annual FCF reference module.
  - _Requirements: 4.4, 6.5_

- [x] 6. Report checks inside the annual FCF method
- [x] 6.1 Parse an issuer's anchor file
  - Read the plain anchor file of one issuer and fiscal year in the design's format: the rounding unit, and per figure the house line name, value as printed, unit, report, page and an optional publication date. Refuse a malformed file, a duplicate figure, a monetary figure whose unit differs from the rounding unit's currency and scale, and any receipt, hash or review field.
  - The parser also reads the shares outstanding per share class, a count that is not a monetary figure and names its class in the figure. Its output becomes the anchor rows of the mapping of task 4.3; the references read those rows and never import the parser. Task 9.1 uses the share counts read-only. The synthetic anchor files of the example come from task 4.3. No file for a real issuer is added.
  - Done: the example's anchor files parse to the anchor rows the builder of task 4.3 emits, the year-three share count of 100 included, and each refusal case returns its reason.
  - Caps: report checks module.
  - _Requirements: 1.3, 4.1_

- [x] 6.2 Check every supplied line against its anchor within the rounding band
  - Classify a residual in the rounding unit u of the anchor file: at most u passes (code 0); at most 0.5 x n x u, with n counting every rounded figure of the identity including the total, is within rounding (code 1); anything larger fails (code 2). Any other code is a failed check.
  - Check each supplied line against its anchor and require the minimum anchor set of section 3 of the design. An optional line stated absent needs no anchor.
  - Done: tests cover each band at its boundary, a line altered by more than the band that can never show as tied, and a year with an incomplete anchor set reported as such.
  - Caps: report checks module.
  - Owner decision 108 (2026-12-09): this line also named 4.4, which the file tests neither by an identifier swap nor by recalculation; 4.4 is covered by tasks 5.4, 6.6, 9.2, 9.3 and 10.1.
  - _Requirements: 2.5_

- [x] 6.3 Compare derived with reported operating cash flow
  - Add the named items from the report before the comparison is judged: the finance cost the issuer adds back, dividends received that the issuer classifies in investing, and current tax expense less income taxes paid. They never change FCF.
  - Return the residual with its band code. No plug line exists.
  - Done: on the example the comparison ties at code 0 with the named items; without them the residuals are 3, 3 and 2 and FCF is unchanged. A fixture whose finance cost exceeds the band fails without the named item, and a fixture with dividends received classified in investing ties once they are added.
  - Caps: report checks module.
  - _Requirements: 2.2, 2.5_

- [x] 6.4 Give each year its status and keep a failed year visible
  - A fiscal year is "validated" only when its annual report anchors are supplied and every check passes or is within rounding. Otherwise it is "calculated, not validated". The status, each residual and each code are outputs of the method and travel with every result built on the year.
  - A failed or unanchored year keeps its FCF and residuals visible. Each figure carries its fiscal year, fiscal period, period end and report type, and the report's publication date only when supplied; provider date fields are display only.
  - The status output is frozen when this task is accepted; lane C opens then.
  - Done: tests show a validated year, a year without anchors, a year with a failed check and its visible residual, and that no input combination shows "validated" without annual anchors.
  - Caps: annual FCF method module and report checks module.
  - _Requirements: 1.3, 2.5, 4.1, 4.3_

- [x] 6.5 Tie interim periods only for results that use them
  - For a trailing period built from interim reports, tie to the cumulative year-to-date figures on the basis each report states, never inferred from the numbers. Derive standalone quarters by subtraction on that basis, judge sums of rounded figures within the band, and reject gaps, overlaps and reports on different bases. A quarter without a cash-flow statement has no cash-flow anchors.
  - A fiscal year's status never depends on an interim tie.
  - Done: on the example's cumulative net income of 14 and 29 for the first quarter and half-year, the pair ties and the standalone second quarter is 15; a gap, an overlap and a basis mismatch are each rejected with a reason; removing the interim anchors leaves the annual status unchanged.
  - Caps: report checks module.
  - _Requirements: 1.5, 4.5_

- [x] 6.6 Recalculate the report checks independently
  - Extend the annual FCF reference to recompute every line check, the operating cash flow comparison, the codes and the status from the anchor file and the source lines.
  - Done: the example's three years verify with their statuses; a status that disagrees with the reference leaves the run unverified.
  - Caps: annual FCF reference module.
  - _Requirements: 4.4, 6.5_

- [x] 7. Run projected years one to five through the same method
  - The method of task 5 runs on supplied projected statement lines for continuing operations. Each table carries an assumption identity and its source or analyst owner. Projected lines use the house names and account set of the history; a different account set withholds the forecast. Each year carries an explicit net borrowing, excluding lease liabilities, and its own lease principal. The input states that projected net income excludes interest on any excess cash supplied to the valuation.
  - Year one starts only from a validated last actual year; otherwise the forecast is withheld with that reason. Extend the reference with projected years; the projected tables come from the builder of task 4.3.
  - Done: the example's projected FCF is 55, 58, 61, 63 and 68 and verifies; a start from a year that is not validated and a changed account set are each withheld with a reason.
  - Caps: annual FCF method module and annual FCF reference module.
  - _Requirements: 4.1, 3.2_

- [x] 8. Valuation at the cost of equity
- [x] 8.1 (P) Value five projected years and the terminal value
  - Declare `issuer_fcf_valuation@1` at scenario grain, with one input table per forecast year, because two forecast results of one output in one table share the table key. It reads the five projected annual FCF results with their net borrowing and closing operating working capital, as task 5.3 froze them, and the supplied cost of equity, growth, leverage policy, excess cash and claims, each with its owner. No input has a built-in default.
  - Equity cash flow is FCF plus net borrowing, treated as paid out in full each year and discounted end of year from the last completed fiscal year end. Every cash flow carries a basis tag; a basis and rate that do not match are refused.
  - Terminal value by perpetual growth on the year-six cash flow of section 5 of the design, with terminal net borrowing from the leverage policy. Growth at or above the cost of equity withholds the terminal value.
  - Equity value is the present values, plus excess cash only from an explicit input, less the value of noncontrolling interests, less preferred equity or a statement that there is none. A missing input withholds the valuation and names it. The value is labelled as of the last fiscal year end.
  - Done: tests reproduce the example: equity cash flows 55, 68, 61, 53 and 68, year-six cash flow 74.68, terminal value 1,066.86, present values 236.54 and 693.38, and parent equity value 939.92; each withholding and refusal case returns its reason; a run without an excess-cash input adds nothing and says so; a run without preferred equity states none; the value carries the fiscal-year-end date. The tests take the five annual FCF results as predecessor rows from the builder of task 4.3, so this task does not wait for task 7; the real chain joins at 10.1.
  - Caps: valuation method module.
  - _Boundary: valuation method_
  - _Depends: 5.3_
  - _Requirements: 4.6_

- [x] 8.2 Recalculate the valuation independently
  - A reference that rolls back from the terminal value one year at a time, importing nothing from the method modules. Divisions use the tolerance declared with the reference binding (decision 64).
  - Done: the example verifies; a changed discount step leaves the run unverified; the import check passes.
  - Caps: valuation reference module.
  - _Boundary: valuation reference_
  - _Requirements: 4.6, 6.5_

- [x] 9. Current equity yield
- [x] 9.1 (P) Build equity market value from price and anchored shares
  - Declare `issuer_equity_fcf_yield@1` at observation-date grain, with its input tables: the annual FCF predecessor table, which admits a withheld parent as a null row with its reason so that "FCF withheld" can be returned, the market table with the closing price, and the share-count table. Market value is the closing price on the observation date times the shares outstanding anchored from the issuer's latest report, per share class. The share counts come from the anchor parser of task 6.1, which this lane uses and does not edit.
  - A listed class is valued at its own closing price. An unlisted class needs a supplied conversion ratio to a listed class; without it the market value is withheld with that reason. The provider's market capitalization is compared and shown when it differs, and never enters a result. The share count carries the date of its report.
  - Done: tests cover one class, two listed classes at their own prices, an unlisted class with and without its ratio, a nonpositive market value, and a provider capitalization that differs and leaves the result unchanged.
  - Caps: yield method module.
  - _Boundary: yield method_
  - _Depends: 6.1, 6.4_
  - _Requirements: 4.5, 5.7_

- [x] 9.2 Compute the yield and return every withholding reason
  - The yield is 100 x parent FCF / equity market value. Parent FCF is FCF before stock-compensation cost and before net borrowing, times (net income less profit attributable to noncontrolling interests) / net income. The year is the latest completed fiscal year under the date rule of task 5.2. It is never paired with enterprise value.
  - Return every applicable reason, not only the first: FCF withheld, year not validated, market value missing or nonpositive, unlisted class without a ratio, currencies differ, noncontrolling share undefined in a loss year or outside 0 to 1, period incomplete. FCF stays visible without a denominator. Negative and zero FCF give negative and zero yields. The denominator date is labelled.
  - Done: the example's year-three yield is 51.3 / 760 = 6.75%; each reason is returned alone and in combination; a missing market value still shows the verified FCF; a negative yield is kept; the denominator date is labelled.
  - Caps: yield method module.
  - _Boundary: yield method_
  - _Requirements: 4.2, 4.3, 4.4, 4.5_

- [x] 9.3 Recalculate the yield independently and attribute a change on a fixture
  - A reference that recomputes market value, parent share, the yield and every withholding reason from the annual FCF result, the prices and the anchored share counts, importing nothing from the method modules.
  - Owner decision 97: a share class name holds no dot; the method and the reference each refuse a class named with a dot with a reason that names it. Owner decision 99: the format of the note on the share counts is stated in the input mapping.
  - On a controlled fixture of two dated yields, show that the change is attributed to the numerator, the equity market value or both from the method's own outputs.
  - Owner decision 98: the attribution helper stays in the test tree for the first delivery.
  - Done: the example verifies; a reason the method omits leaves the run unverified; the two-date fixture reproduces a numerator-only, a denominator-only and a combined change.
  - Caps: yield reference module; the yield's input module as a whole file for owner decision 97.
  - _Boundary: yield reference, plus the yield's input reading for owner decision 97_
  - _Requirements: 4.3, 4.4, 6.5_

- [x] 10. Accept the calculation core on supplied tables
- [x] 10.1 Run the example through all three methods and test the disproof conditions
  - Owner decision 72: the valuation withholds every output when its year tables are not the snapshot's own listing; build and test it here with the listing checks.
  - Owner decisions 94 and 95: assert that the five projected years share one assumption set whose effective date is the valuation date, and that the year opening on it carried both predecessor rows; build the listing check of `last_actual_year` rows beside the valuation's, so that year one is withheld for a predecessor row of another listing.
  - One integration check runs the example through the lifecycle with each method's rules and reference: three actual years with their anchors, five projected years, the valuation and the yield, each result reaching verified status. The valuation and the yield receive the annual FCF results as predecessor rows of the shape fixed in task 4.3.
  - Test the disproof conditions of section 7 of the design: no output other than identifiers changes when only the issuer identifier changes, across all three methods; no provider aggregate, provider-calculated field or provider capitalization reaches a house output; no year shows "validated" without its annual anchors; derived operating cash flow with named items ties to reported operating cash flow on the example.
  - Done: the check passes and is part of the portable verification gate. If a condition fails, stop and return to design.
  - Caps: tests only; production caps do not apply.
  - _Depends: 6.6, 7, 8.2, 9.3_
  - _Requirements: 4.4, 6.4, 6.5_

- [x] 10.2 Close the calculation core
  - Record the executed tests in the breadth map and move the three method identities from planned to the status the evidence supports. Update the inventory and the modeling impact map for any file extracted since task 4.1, and audit the shared modules against the caps.
  - Run the full portable gate once and confirm the 14 adopted v1 payload documents are byte-identical.
  - Done: the gate passes; the impact selection reports no unmapped path; the owner receives the acceptance record for the calculation core. Task 11 starts only after the owner accepts the core.
  - Caps: configuration only; the shared-module audit covers the seven new modules.
  - _Requirements: 6.4_

- [x] 11. Register the three methods on the v2 path
- [x] 11.1 Register the identities with their table plans and list them in v2 discovery
  - Bind each method with its execution limits, rules and independent reference in the v2 registry, and add its discovery listing and adoption recipe.
  - Declare each method's slice table plan, because the resolved orchestrator refuses a bound method without one: the statement tables for annual FCF, predecessor-only tables for the valuation with one table per forecast year (two forecast parents of one output in one table share the table key), and a predecessor table plus the market table for the yield.
  - Owner decision 111: the valuation's year tables and the annual FCF method's `last_actual_year` are declared nullable in their table plans, as the yield's `annual_fcf` is. A withheld parent output reaches them as a null row with the parent's reason.
  - The controller regenerates the v2 contract bundle after the task commit.
  - Done: the resolved orchestrator builds with the three methods bound and the disproof test of task 3.5 still passes; v2 discovery lists the three identities as its issuer methods, beside the labelled test-only fixture; the v2 adoption test passes on the regenerated bundle; v1 discovery and the 14 adopted v1 payload documents are byte-identical; v2 discovery does not list the legacy `issuer_fcf_yield@1`, whose binding stays unchanged until the owner's decision on the evidence machinery.
  - Caps: v2 registration file and resolved orchestrator, as whole files.
  - _Depends: 10.2_
  - _Requirements: 6.1, 6.5_

- [x] 11.2 Chain the valuation and the yield through predecessor rows and replay a run
  - Save one synthetic bundle that holds the example's listing and, as its market fact, the closing price of 7.60 on the cutoff date, and no statement facts. The provider capitalization of 765 may sit beside it under its own line, for comparison only. Evaluate the annual FCF parents (the latest actual year and projected years one to five) through the lifecycle on snapshots from the builder of task 4.3 whose provenance names that bundle, the parent slice and the bundle's cutoff, and save them as v2 runs. A bundle cannot yet deliver house lines to an annual FCF child; task 11.3 reports on that.
  - Run the valuation and the yield as real children that read those runs as predecessor rows. The valuation's rates and claims come from the assumption set, and the yield's price from the bundle's market table. The yield is chained for one share class; the two-class cases stay with task 9.1.
  - State how the yield child receives the anchored share count under the mapping of task 4.3. If that carrier cannot reach a real child, the valuation is chained in full, the yield is run to its "market value missing" withholding, and task 11.3 reports the gap.
  - Owner decision 111: a withheld output of a parent reaches the child as a null row with the parent's reason, and the child withholds naming that cause, so the chain needs no planner that names only the outputs a saved run states. Eleven notes on the resolver are in the review of task 10.1 (`artifacts/equity-analysis-storybook/run-2026-12/reports/2026-12-08T2048-review-10.1-oc-da8be367.md`, section c).
  - Replay means evaluating the same resolved source again and comparing output fingerprints. No market-data request is made.
  - Done: the chained valuation verifies and cites its predecessor rows, and the yield verifies or is withheld as stated above; the replay returns identical output fingerprints; a parent that is not verified is refused, and a parent saved under another bundle is refused.
  - Caps: tests only, plus any registration or predecessor module touched, as whole files.
  - _Requirements: 4.5, 6.3, 6.5_

- [x] 11.3 Report whether the committed evidence bundles can feed the methods, and close the slice
  - Compare what the methods read with what a committed evidence bundle can deliver to a child: the printed sign and basis of a line, report identity without a receipt or review, interim rows, projected lines, anchors, and an optional line stated absent.
  - Deliver the finding to the owner with the notes of section 9 of the design. It is the input to the owner's decision on the committed evidence machinery (decisions 11 and 112: the owner decides after this report), and it changes no contract.
  - Done: the finding names, for each input, whether a bundle carries it today and which frozen family a change would move; the slice-close updates are made.
  - Caps: no production code; production caps do not apply.
  - _Requirements: 6.4_

- [x] 12. Remove SEC sources from FCF work
- [x] 12.1 Date the legacy v1 real-input records by provider retrieval time
  - In the retained SAP and Apple v1 records, remove the SEC dating, references and links, and date the cash-flow rows by the time the provider response was retrieved, as section 9 of the design lists file by file.
  - Update the expected records and the acceptance tests with the outcomes the design states: SAP stays verified with the same value and trace; the Apple quote-event case becomes withheld because its cash-flow receipt falls after its decision time; the Apple historical strict case stays withheld.
  - Done: the legacy v1 tests pass with the new expectations, and the 14 adopted v1 payload documents are byte-identical.
  - Caps: verification records and tests only; production caps do not apply.
  - _Depends: 11.3_
  - _Requirements: 4.1_

- [x] 12.2 Remove the SEC fixtures and the regulator channel from the evidence contracts
  - Remove the EDGAR example and the `regulator` publication channel from the capture contract, and the SEC fixture identifiers, EDGAR locators and form-named locators from the evidence tests section 9 of the design names. The controller makes the contract edit and moves the frozen `equity_evidence` family version and its pinned digest; the worker changes the tests.
  - Owner decisions 113 to 115 (2026-12-11): apply A1, B1 and C1 in one bump to `equity_evidence@2` so the family moves once instead of twice and dead v1 slice glue is not rewritten. Simplify `equity_capture.py` and `equity_evidence.py` by removing `regulator`, `PublicationReceipt`, `CaptureReview`, `FilingFact` and `reviewed_evidence_digest`, adding optional `report_id` and `published_at` on `ProviderFact` (keeping `retrieved_at` and `response_digest`), and adding `IssuerReportFact` (`capture="issuer_report"`) for parsed anchors and share counts; update `evidence_slice_tables.py` and `evidence_resolver.py` for interim facts, all listed share classes of the issuer (closing open point 2 of `input-mapping.md`) and `issuer_report` rows; retire `ANALYSIS_V1_METHODS`, `evidence_v1_snapshot.py`, `_YIELD` and `_resolve_v1` (dropping `9bc7f31`), rebuild disproof condition 2 of `tests/factors/test_v2_path_disproof_conditions.py` on a v2 method, and retire the v1-bundle-slice-only test files. Keep `equity_revision@1`, `modeling_v2_inputs@2`, `modeling_v2_results@2`, `contracts/modeling/v2/`, public `/modeling/v1` and all 14 adopted v1 payload documents unchanged and byte-identical.
  - Done: the frozen-contract test passes on `equity_evidence@2`; the evidence, resolver, orchestration and disproof tests pass without any SEC identifier; the v1 source pin is re-adopted with all 14 adopted v1 payload documents byte-identical; `contracts/modeling/v2/` stays unchanged and passes the v2 adoption test.
  - Caps: `equity_capture.py`, `equity_evidence.py`, `equity_contract_versions.py`, `evidence_store.py`, `evidence_slice_tables.py`, `evidence_resolver.py`, `issuer_bootstrap.py` and `resolved_orchestrator.py` as whole files.
  - _Requirements: 4.1_

- [x] 12.3 Prove that no SEC source remains in FCF work and close the slice
  - Add a check to the portable gate that searches the maintained FCF and valuation code, tests and verification files for SEC and EDGAR references, SEC form names and accession numbers. The events and company-filings document features are outside its scope and are listed as such.
  - Done: the search returns nothing in scope; the full gate passes; the slice-close updates are made.
  - Caps: tests only; production caps do not apply.
  - _Requirements: 4.1, 6.4_

## Not in this plan

- **Real placeholder issuer (design build step 8, requirement 6.4).** It follows the later acquisition revision, which maps provider fields to house lines, and needs the owner's choice of issuer and anchor files typed from that issuer's reports. It has no task here.
- **Deferred by the approved first-delivery scope.** The populated historical yield series in 4.2 and the forecast yield have no task; each real historical point is withheld with its reason. The attribution in 4.3 is verified on the fixture of task 9.3, and the interim trailing period in 4.5 on the pair of task 6.5.
- **Requirements awaiting their own design revision.** The annual FCF design covers requirement 4 and the parts of 1.2, 1.3, 1.5, 2.2, 2.5, 3.2, 3.6, 5.7, 6.4 and 6.5 named in the tasks. Requirements 1.1, 1.4, 2.1, 2.3, 2.4, 3.1, 3.3, 3.4, 3.5, 5.1 to 5.6, 6.1 to 6.3 and 6.6 belong to the acquisition, balance-sheet, driver-model, peer and presentation designs, which are reopened with the [earlier design](design.md). Tasks 1 to 3 cover their foundations only. They get tasks when their design is approved. Owner decisions 106 and 107 of 2026-12-09 add two parts that tasks named without covering them: the second sentence of 2.2, a reconciliation from opening cash through investing, financing and exchange effects to closing cash, and restricted cash, awaits the balance-sheet design; and the driver clauses of 3.2 (sales growth to revenue, cost to margin and collections to balances) await the driver-model design. Tasks 5.3, 6.3 and 7 cover the rest of those two sections only.
- **Design errata recorded with this plan.** Two lines of the design were corrected when the plan was reviewed: the annual FCF outputs in section 8 now name closing operating working capital, net borrowing and the profit attributable to noncontrolling interests, which the valuation and the yield read; and build step 6 says v2 discovery lists the three identities beside the labelled test-only fixture.
- **Committed evidence machinery.** Decided on 2026-12-11 after the task 11.3 report (decisions 113 to 115: A1, B1 and C1); folded into task 12.2's single bump to `equity_evidence@2` and retirement of the legacy v1 bundle-slice binding.

## Implementation notes

These notes bind tasks 4 to 12. The [plan of 2026-11-30](tasks-2026-11-30.md) keeps the full notes of the first slice; where one of them names a task numbered 4 or later, it means that earlier plan and is not an instruction for this one.

- Put Node 24.22.1 first on PATH (`/home/mc/.nvm/versions/node/v24.22.1/bin` on the Linux host); the size gate and `tests/quality` fail without it. The pipeline pytest configuration rejects `--no-cov`.
- A new or changed modeling source file fails the 12 cases of `tests/factors/test_financial_compat_cases.py` until the controller re-adopts the v1 source pin after the task commit: a commit that moves only `source_revision` in `contracts/modeling/v1/manifest.json` and `contracts/consumers/financial-modeling/provider.lock.json`. Run the full regression suite, not only focused files, and report that file separately.
- Every modeling `.py` file must be in `RUNTIME_FILES` in `pipeline/qopenbb_ci/runtime_inputs.py`, or the packaged modeling service fails on import; `tests/delivery/test_modeling_image.py` and `tests/delivery/test_data_image.py` check this. Task 4.1 lists the seven modules; the controller lists any file extracted later.
- `modeling_v2_inputs@2`, `modeling_v2_results@2`, `equity_evidence@1` and `equity_revision@1` are frozen, and `tests/factors/test_frozen_contract_versions.py` pins each family's schema digest. A shape change is a controller decision; in this plan only tasks 4.2 and 12.2 make one. Task 4.2 amends version 2 in place before its first publication; after any push of the v2 families, a shape change needs a new version.
- The test of task 3.5 pins 53 v1 modeling files to their digests at 50020c7. A task that must edit a pinned v1 file returns to design first.
- The installed `issuer_reference` refuses snapshot versions other than "1": every v2 method registers its own independent reference.
- The three new methods apply no publication-date eligibility rule. The report cycle orders the reports, and the publication date is shown only when supplied (design section 3). The earlier instruction that later methods apply eligibility rules to their predecessor tables belongs to the plan of 2026-11-30.
- Tie results are dimensionless decimal codes: 0 for pass, 1 for within rounding and 2 for fail. Any other value is a failed check. Row values are decimal or null, so the validation status travels as a decimal code as well; task 4.3 fixes the codes.
- Predecessor admission builds a forecast parent's row dated at the child's cutoff, with the listing as its entity and the parent's method and output as its line, so two forecast parents of one output in one table collide on the table key. The valuation therefore declares one input table per forecast year.
- A v2 parent is admitted only when its run names the child's bundle, records the parent slice's restriction and cutoff, and is verified. Build predecessor rows through validation, not `model_copy`, or the transport refuses the row.
- The v2 contract bundle in `contracts/modeling/v2/` has no source revision pin. A task that adds a v2 method adds its route to `ROUTES` in `modeling_documents_v2_schemas.py` and a request recipe to `OBSERVATIONS` in the adoption test; the controller regenerates the bundle after the task commit. Workers do not edit `contracts/modeling/v2/`, and until the regeneration the v2 adoption test fails on the changed documents, which is expected.
- `.kiro/modeling-impact.toml` and `.kiro/breadth.toml` are acceptance metadata outside the size caps. Each task that adds a modeling path adds its impact row; the selection from base 50020c7 must report no unmapped path before a push.
- The test-only method `test-only-context-sum@1` stays in v2 discovery and must never be presented as an issuer result.
- The contract tests `tests/contracts/test_fmp_batch_b_coverage.py` (2 failures) and `test_fmp_batch_b_consumers.py` (14 errors, no `openbb_core` module) failed before this feature started, belong to another spec and are not part of `pipeline/ci.sh check`.
- Task 4.2: an `issuer_report` row must have category `raw` and an `analyst_projection` row category `estimate`; a builder that labels a projected line `issuer_report` is refused. `SliceTable.captures` accepts only the two bundle captures, so no bundle-fed table can select the new labels. `RowOrigin` in the frozen `equity_revision@1` family has no origin for the two new labels; a later presentation task needs a decision there.
- Task 4.3: the [input mapping](input-mapping.md) is the accepted interface for tasks 5 to 10, after three independent reviews and owner decisions 39 to 45. Supplied rows carry statement sign and one of five kinds; the example prints magnitudes. The builder is `tests/factors/fixtures/issuer_example_tables.py` with its data and row modules, and the synthetic anchors are under `tests/factors/fixtures/issuer-anchors/synthetic-issuer-a/`. Lanes read them and do not edit them; a test that needs a variant builds it through the builder's parameters, for example `house_line_rows(restated=...)`.
- The owner decided the points raised by the reviews of tasks 4.3, 5.1 and 5.2 by menu on 2026-12-07: design decisions 46 to 67. Where an earlier note here says the report cycle orders the reports, decision 55 governs: publication dates first when every report showing the year states one. One stays open by decision 48: how a restated year from a later report's comparative columns is anchored, to settle with the real placeholder case.
- `issuer_annual_fcf@1` has a support module, `models/issuer/annual_fcf_lines.py` (decision 52): it reads the supplied lines, and `annual_fcf.py` holds the descriptor, the arithmetic and the trace. Where a task says "annual FCF method module", both files are meant.
- An image build with a freshly started Dagger engine fails on a TLS timeout to GitHub; slice closes that build an image pass `--engine-container`. Tasks 4 to 10 change no image content beyond the listed modules, so the image is built at the close of task 11 at the earliest.
- Task 7 review, 2026-12-08: every rule a reference states needs a test that fails when the rule is removed. Two rules survived the first review's 42 mutants because no test reached them: the reference's version identity, which only decides when every line is supplied, because a stated absence is bound to the set's version; and the origin of the projection owner and of the excess-cash statement, which only a house default that names an author reaches. A method mutant is closed when a wrong output stays unverified or a test fails. Later reference tasks benefit from the same mutation check before review.
- Task 9.3 review, 2026-12-08: a rule built in the method and in the reference needs literal tests beside the agreement search. When both routes drop the rule together, method and reference still agree, and only a test that states the expected withholding fails. Every statement of such a rule is therefore removed alone in each route, and both together, before review.
- Task 10.1 review and owner decision 104: the refusal of a provider's lump is by its reserved name. A row under any other `noncash_<named item>` name is a named item; an actual year that supplies it without an anchor is calculated, not validated, with FCF shown. The acquisition design therefore maps the provider's aggregate field and every provider-calculated field to the reserved name `noncash_other_named_items`, which is refused, or to no house line. This binds the acquisition design.
- Task 10.1: `PredecessorResolver` stops with `parent_withheld` or `parent_unverified` when a plan names such an output for a non-nullable table. The chain test's helper, `tests/factors/fixtures/issuer_example_chain.py`, names only the outputs a saved run states. Task 11.2 decides between such a planner and nullable year tables, which is a mapping change; the review of task 10.1 under `artifacts/equity-analysis-storybook/run-2026-12/reports/` holds eleven notes on the chain's use of the resolver.
- Predecessor tables are checked against the `listing_id` of the snapshot's provenance query, because a predecessor row carries the listing as its entity; house lines, anchors and market rows carry the issuer under `entity_id` (decisions 72 and 95).

## 13. Acquire and resolve annual issuer evidence

Owner direction on 2026-12-12 authorizes implementation, verification and live FMP use as needed. Keep automated tests offline. Preserve frozen contracts and v1. Each lane needs focused tests, independent review and fresh verification. The existing inventory and checker enforce 400 physical lines, 300 logical units per file and 50 per function for all new issuer modules.

- [x] 13.1 (P) Acquire raw annual statements and market evidence through installed routes (1.1 to 1.5, 6.4, design section 2).
  - Own service/issuer_acquisition*.py and tests/factors/test_issuer_acquisition*.py. Return EvidenceBundle with installed field names, exact decimals and no fabricated dates. Exercise refusal and transport failures.
- [x] 13.2 (P) Map selected facts to annual house lines (4.1, 4.4, 6.4, design section 4).
  - Own service/issuer_mapping*.py and tests/factors/test_issuer_mapping*.py. Consume selected fact and observation pairs. Check comparative balances, disjoint supplements, refused fields and combined totals.
- [x] 13.3 Load report files and join both lanes at the resolver (4.1, 6.4, design sections 3 and 4).
  - Controller owns issuer_anchors.py, resolver, orchestrator, integration tests and shared runtime, impact and breadth maps. Check real child execution and replay.
- [x] 13.4 Characterize SAP SE and verify acceptance (4.1 to 4.4, 6.4, design sections 5 and 6).
  - Join after 13.3. Record available issuer evidence and discrepancies. Withhold unsupported results. Run affected gates and check frozen versions.

[Implementation and verification record](slice-5-acquisition-report.md). Task 13.4 establishes reproducible withholding. Positive SAP financial acceptance remains open pending evidence for the missing splits, resolution of provider differences and review of the interest classification.

## 14. Explain the SAP differences in a compact evidence review

The owner requested continued investigation and a Bloomberg-style layout. Keep the existing method and its acceptance gates. Compare actual provider and report rows from a new frozen capture. Preserve earlier captures unchanged. This verification view makes no valuation claim. The combined checker covers maintained code at 400 physical lines and 300 logical units per file and 50 per function.

- [x] 14.1 Resolve the award comparison and reconcile the change in interest classification (4.1, 4.4, 6.4).
  - Financial lane owns the SAP anchor corrections, verification/issuer-evidence/sap_checks.py and tests/factors/test_sap_report_checks.py. Verify expense classes against reported total and operating cash flow against the restated comparative. Preserve signed printed figures and source pages. Keep the method withheld.
- [x] 14.2 Show the comparison in an issuer review App (6.1, 6.2, 6.4, 6.5).
  - Controller owns the frozen run adapter, presentation, connector template, browser checks and shared inventory. Join 14.1 by fiscal year and exact report observations. Compare chart and table, test keyboard access and small windows and keep withheld amounts visible. Require independent review.

[Dashboard and verification record](sap-review.md). Positive SAP financial acceptance remains open.

## 15. Preserve the issuer review inside QOpenBB

- [x] 15.1 Render one React widget inside the fork. Retain the reference layout, matrix navigation, fiscal source drill-down and disclosures. Load one replayed snapshot, verify the joins and calculations, and expose the model checks. Reject incomplete or inconsistent input. Verify the saved dashboard in the isolated Full shell.
- [x] 15.2 Apply QOpenBB identity through Workspace branding controls. Check the login, sidebar and browser title. Retain attribution and existing explicit branding settings.

Controller owns the projection, React data and interactions, branding and inventory. The visual lane owns Chart.tsx and review.css. The verification lane owns the disposable runtime and browser evidence. Require independent review and 400 physical, 300 logical and 50 per function across the fork and controller.

[Native dashboard, verification and release limits](sap-review.md#native-verification-on-december-12).

## 16. Deploy a consistent issuer review

- [x] 16.1 Update both skills, the dashboard standard and one maintained annual cash flow and valuation guide in docs. Bind the served method text and identifiers to the same review as the calculations.
- [x] 16.2 Acquire separate Microsoft and Meta US GAAP observations through QOpenBB, verify their fiscal boundaries, run the annual method and identify unavailable source comparisons. Preserve SAP IFRS evidence separately.
- [x] 16.3 Deploy a versioned review with issuer selection, shared Workspace presentation, source links, checks that reject inconsistencies, and a private refresh path. Exercise switching, saved state and the actual document against the deployed API.

The method lane owns skill and method pages. The US GAAP lane owns us_review and issuer-specific sources and tests. The controller owns cross-source joins, presentation, deployment, tests and inventory. Review independently before acceptance. Enforce 400 physical and 300 logical units per file and 50 per function.

[Private release, source versions, refresh and verification](../../../docs/issuer-review.md). The December 12 browser check matched 207 numeric cells, 138 bars and 69 equations and links. All ten withheld runs opened with their fingerprints. A fresh login preserved Microsoft, and a damaged response cleared the matrix before recovery.

## 17. Apply the annual review pattern across dashboards

- [x] 17.1 Establish always-loaded Kiro guidance covering ingestion, calculation, presentation and verification. Keep chart selection in the existing design guide. Reference the global from the dashboard skill.
- [x] 17.2 Remodel Starter, Company Research, FRED, Events and Documents, and the historical gallery. Preserve user copies, saved identifiers, chart assignments, provider semantics and controls.
- [x] 17.3 Verify the generated catalogs against the API, independent values against rendered evidence, and native layouts in the private Workspace. Record scope and unavailable data explicitly.

The controller owns guidance, shared style, gallery templates, deployment and verification. The layout lane owns the four base Apps and catalog tests. The events lane owns the events widget. Require independent review and the existing scope inventory and complexity checker with limits of 400 physical lines and 300 logical units per file and 50 per function.

[Starter verification](../../../verification/starter-layout.md) covers the narrow save and desktop reopen. Installed catalog checks covered all five Apps. The isolated browser loaded independent FRED series and exercised the earnings model with unknown reporting currency preserved.

## 18. Reuse annual review components across FMP listings

- [x] 18.1 Offer ticker and name search and a live annual data path. Reuse installed financial API observations, validate statement periods, preserve reporting currency and identify evidence limits.
- [x] 18.2 Derive the chart, matrix, provider cash flow check and decision details from the chosen listing. Leave interpretation, report selection and assumptions to the analyst. Keep published historical examples separate.
- [x] 18.3 Test changes between listings, rejected inputs and recovery against the running Workspace. Exercise the exact arithmetic, model status and cross-listing protections.

The ingestion lane owns the live provider projection. The verification lane owns the typed decoder and exact cash check. The controller owns the service boundary, reusable view, delivery, inventory and integration tests. Require independent review and 400 physical lines and 300 logical units per file with 50 per function.

[Live verification](../../../verification/issuer-evidence/check_live_workspace.mjs) checked 99 amounts and nine cash flow identities across NVDA, MSFT and AAPL. A fresh session restored AAPL. A mismatched response cleared the view. [The live guide](../../../docs/live-cash-flow.md) explains why provider arithmetic leaves report validation and forecast assumptions open. The example replay changed only the line notes.
