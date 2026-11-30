# Design review

2026-11-30. Current verdict: GO WITH CONDITIONS from the third independent review, after two NO-GO rounds. The reviewer set nine required edits to [the design](design.md) and the proposed requirements amendment. All nine are applied by the controller. A fourth fresh-context checker then confirmed seven and found conditions 4 and 7 partly applied; its nine corrections are applied and have not themselves been re-checked. The owner approved the requirements amendment on 2026-11-30. Owner approval of the design is not recorded.

## Confirmation check of the applied conditions

The checker compared each condition with the current design and the installed code. Conditions 1, 2, 3, 5, 6, 8 and 9 were applied and agreed with the code. Two were partly applied:

- **Condition 4.** The API paragraph still took the decision instant from the request, and two other passages implied it. The request now carries no instant; a retained capture is requested by name and keeps its recorded decision time. `evaluated_at` is fixed at or after the instant.
- **Condition 7.** The plan withheld a whole child where the table withholds single outputs, which would have removed margin and growth from the benchmark on a balance sheet failure. Partial withholding now uses the installed blocked-output mechanism. The working-capital roll-forward had a failing band and a non-failing rule at once; it now has no failing band. The method table names `tie_result`.

Three smaller corrections: the v2 candidate output has a file, the v2 generator and adoption test have file names, and this record states the amendment as approved.


## Third review: focused recheck

A third fresh-context Claude subagent rechecked the third draft read-only against the installed code. It found the architecture sound: the v1 documents stay byte-identical because they are generated only from `installed_methods()`, `widgets()` and `apps()`; dispatch on the descriptor's `input_schema_version` works; and `issuer_fcf_yield@1` can run on a `service_acquired` v1 snapshot built from a bundle slice. The cutoff rule validates for a Xetra and a US listing, and the band arithmetic is correct.

| Condition | Status |
| --- | --- |
| 1. List the further existing files the v2 path changes: `execution_transport.py`, `orchestrator.py`, `run_store_transport.py`, `validation/outputs.py` | Applied |
| 2. State how a v2 output gets its financial context before the fingerprint is taken | Applied |
| 3. Add the v2 contract generator and adoption test | Applied |
| 4. Define the decision instant against row timestamps, and build the retained SAP analysis from the packaged capture | Applied |
| 5. Date forecast predecessor rows at the cutoff and qualify `metric_id` by parent model | Applied |
| 6. Keep computation time out of the row, require `service_acquired` v1 parents, reword the second disproof condition | Applied |
| 7. Name the tie result output and the withholding mechanism; make days depend on the balance sheet tie only; extend the filing-fact list; treat an undisclosed working-capital movement as visible, not failed; withhold enterprise value on a debt failure | Applied |
| 8. Add fixtures with a method path for a populated yield history (4.2) and a projected peer comparison (5.3), or change the amendment to defer both | Applied: the owner chose to defer both; amendment approved 2026-11-30 |
| 9. State that the trailing twelve-month period in 4.5 means the latest completed fiscal year in the first delivery | Applied in the amendment |

The blocking issue behind condition 4 was that the design took the decision instant from the request and acquired afterwards, so every row would have been published after the cutoff and every real yield withheld. The issue behind condition 7 was that the withholding table had no mechanism and would have withheld SAP's and ExxonMobil's days in most years.

Left to tasks, each with an acceptance test: the retained case returns 3.7855431005897290522658664811512252004 with no network call; cross-store run reads return not found; a capacity collision returns `capacity` and the runner completes; output IDs are frozen in the v2 descriptors document; the Workspace widget directory and bridge registration get a file-level split before UI tasks; the Qualtrics perimeter flag is confirmed from filings.

Not checked in this round: runtime behaviour, the Workspace fork and bridge, the data API allowlist for statement reads, image packaging of the evidence directory, and provider field coverage beyond one search.

## Second review of the revised design

A second fresh-context Claude subagent reviewed the revision read-only. Of the twelve first-review findings it rated six resolved, five partly resolved and one resolved for a single issuer only. The owner decisions were applied consistently. The controller rechecked the generator claim in finding 1.

| New blocking finding | Evidence | Repair required in the design |
| --- | --- | --- |
| **1. The v2 binding breaks the v1 freeze and has no execution path.** Affects 3.4, 4.5, 5.6, 6.1, 6.3, 6.5. | The v1 bundle documents are generated from `installed_methods()` and `widget_discovery` (`pipeline/qopenbb_ci/modeling_documents.py:5-6, 16`, rechecked), and the adoption check compares their bytes. Registering issuer methods through existing `bootstrap.py` therefore changes v1. The worker, lifecycle, `ModelRun` and store are all typed to the v1 snapshot (`service/execution_worker.py:23`, `validation/lifecycle.py:20`, `contracts/results.py:84, 89`, `service/run_store.py:127`). `OutputResult` has no currency, scale or period (`contracts/results.py:30-40`), so a parent output cannot fill a `house_verified` row. Rejecting withheld parents prevents the benchmark from listing excluded peers. | Put v2 methods and the App in a separate v2 registry and discovery documents. Name the v2 run contract, worker dispatch, store location and changed files. State how both orchestrators share one executor slot. Say where a predecessor row gets its financial context. Admit a withheld parent as a null row with its reason. Use the parent output fingerprint as the source ID. |
| **2. One cutoff does not serve a multi-venue peer set.** Affects 4.2, 4.4, 5.1, 5.2, 5.3, 6.4. | `issuer_fcf_yield@1` needs a market value observed on the cutoff date (`models/factors/fcf_yield.py:35-43`). The retained SAP case is dated 2026-11-26, the fourth Thursday of November, when US exchanges are closed; the [receipts](../../../verification/financial-real-inputs/README.md) already record that the Apple quote is from the previous day and unusable. A peer acquired later carries a vintage after the cutoff. | Use a new common trading day for the peer analysis. Carry each listing's session time zone per child. Reproduce the 2026-11-26 SAP case as its own single-issuer analysis for 4.4. Withhold the yield of a peer added after the cutoff until the set is reacquired. |
| **3. Defined inputs have no source, and the tie rule fails honest statements.** Affects 1.3, 2.1 to 2.5, 3.2, 5.2, 6.4. | The reviewer found no provider fields for operating lease cost, restricted cash, impairment or PP&E disposals; that search covered a virtualenv copy and may be incomplete. The design has a contract for publication receipts only. A residual over k independently rounded lines can reach 0.5 x (k + 1) presentation units, so a flat one-unit tolerance fails roughly a third of honest twelve-line ties. | Add a reviewed filing-fact contract and list the lines it supplies. Use three tie bands: pass at one unit, within rounding up to 0.5 x (k + 1) and labelled, fail above. Add a table of the outputs each tie withholds. |

Lesser findings from the second review, to be repaired with the above:

- **Method table.** No inputs column or per-method reference file; five methods have no reference. `issuer_performance` and `issuer_peer_factors` both define margin and growth. Reinvestment (4.3) is no method's output.
- **File size.** `forecast_reference.py`, `forecast_statements.py` and `issuer_mapping.py` are unlikely to fit the caps.
- **Forecast.** "Exact" tolerance is fragile where drivers divide. Five fiscal years give four growth intervals, so a five-year rate needs FY2020 revenue. The interest rate, depreciation, debt maturity and minimum cash drivers are unnamed.
- **Lease basis.** The adjustment is like for like only if operating lease cost excludes variable and short-term cost, and it double counts if provider D&A already contains right-of-use amortization. It does not reach the yield, where IFRS 16 moves lease principal into financing and overstates SAP against US GAAP peers, or the operating margin.
- **Other definitions.** Cash conversion has no nonpositive denominator rule. The enterprise-value bridge omits other claims named in 5.7 and pairs a cutoff-date capitalization with an older balance sheet without a label.
- **Slices.** The target slice wording would drop the market value row. A slice must be annual only, because the selector prefers quarter rows (`models/factors/filings.py:258-259`). A derived quarter must also satisfy the selector's frequency, day-count and basis constraints.
- **Service.** Capacity refusals reach public callers as 503 with no stated retry. A duplicated parent changes the child's input fingerprint. Receipt submission has no route, and nothing separates capturer from reviewer. The operation record must persist the subject, because identity assertions live 60 seconds.

Requirement sentences the real acceptance case does not populate: 4.2 sentence 1 (historical yields shown), 4.3 sentence 3 (yield change attribution, fixture only), and the projected comparison in 5.3. The retrospective label in 4.2 and the duplicate share class exclusion in 5.3 have no fixture yet.

Owner decisions needed: whether reviewed hand-captured filing lines may enter the bundle; a new common trading day for the peer case; the three-band tie result; whether fixtures plus recorded withholding satisfy 4.2 and 4.3; a lease-basis qualifier on yield and margin; and the revenue driver for ExxonMobil.

## First review

Verdict at the time: NO-GO. The financial workflow and worked examples were sound. Three gaps prevented bounded tasks.

The review was independent and read-only: a fresh-context Claude subagent, because the gpt-6.2-astra reviewer named in [the delegation policy](../../steering/delegation.md) is unavailable in this harness. It read the approved [requirements](requirements.md), the design, [discovery notes](research.md) and the installed modeling code. No test, build or provider request ran. The controller rechecked the three load-bearing code claims marked below.

## Blocking findings

| Finding | Evidence | Repair required in the design |
| --- | --- | --- |
| **1. Child chaining and bundle reuse have no contract.** Affects 3.4, 4.5, 5.6, 6.1, 6.3, 6.5. | An evaluation accepts exactly one of `inputs` or `acquisition` (`service/evaluation.py:27-34`, rechecked). Supplied inputs are relabelled `user_supplied` (`service/orchestrator.py:139-144`). The acquisition port carries no principal (`service/ports.py:40-47`). Observation category and assumption origin are closed literals (`contracts/inputs.py:65, 171`). Every traced record must be a row of the child's own snapshot (`contracts/results.py:128-131`). | Define the mechanism that binds an owner's frozen bundle and verified parent outputs into a child evaluation. State the new category or origin, whether it is an additive v1 change or a v2 migration, the port signature, and the rule that keeps another owner's bundle unreachable. |
| **2. Point-in-time evidence for SAP.DE is absent and admits look-ahead.** Affects 1.3, 4.2, 4.3, 5.3, 6.4. | FMP reports `filingDate` and `acceptedDate` of 2025-12-31 for FY2025, the fiscal year end (`verification/financial-real-inputs/sap-de-fmp-capture.json:56-57`, rechecked). The guard rejects only a publication date strictly before period end (`models/factors/filings.py:70-73`, rechecked), so the placeholder passes. `issuer_fcf_yield@1` needs market value observed on the cutoff date (`models/factors/fcf_yield.py:35-37`) and cannot produce a retrospective yield. Historical FMP capitalization has no publication stamp ([receipts](../../../verification/financial-real-inputs/README.md)). | Name the publication-evidence source per issuer type. Reject a provider date equal to period end. Name the method that computes retrospective yields. State what the SAP.DE case will show: one verified current-date yield, with history labelled retrospective or withheld. |
| **3. Decisions the requirements assign to design are deferred, and the file boundaries will not fit the caps.** Affects 1.4, 2.5, 3.1, 3.3, 5.2, 5.7, 6.4, 6.5. | The requirements make issuer, peers and scenario assumptions design decisions (`requirements.md:70`). The design defers peers, the second issuer and scenarios to the task plan, and does not define debt, available cash, lease basis, EBITDA or any tolerance. Only `issuer_fcf_yield@1` has a method identity. One existing ratio already spans 703 lines across three files; `run_store.py` with its transport and worker spans 438 for save and get alone. | Add a method table: model ID, version, period, inputs, output IDs, tolerance and reference file. Write the leverage, enterprise-value and working-capital definitions, including averaging and IFRS 16 treatment. Split the store, coordinator, statement and forecast modules into named files. Name the peers, the second issuer and the base, upside and downside drivers. |

## Lesser findings

- **Capacity.** The executor has one non-blocking slot (`service/execution.py:166-167`). The reviewer infers 60 to 150 serial children per analysis, during which other evaluations are refused. The design does not address this.
- **Compare-and-set.** The run store is append-only with `get(run_id)` only (`service/run_store.py:42-43, 80-88, 196`). A mutable current pointer departs from it. An exclusive successor record keyed by parent revision would fit the installed primitive.
- **Orphan runs.** A crash between child publication and recording its reference leaves an unfindable run, and a retry duplicates it. Pin dependencies to input, assumption, descriptor and output fingerprints.
- **Year-to-date derivation is new work.** The selector drops YTD rows (`models/factors/filings.py:61-67, 126`). [Discovery](research.md) describes a translation that does not exist. A derived quarter has two source filings, while an observation has one source ID.
- **SAP.DE target period.** With interim filings present, `@1` selects the latest eligible period end, not FY2025. The coordinator must restrict and trace the target. FY2025 cash flow over a November 2026 price is valid and about 11 months stale; label it.
- **Acquisition bounds.** Each call is capped at 30 seconds and 2 MiB (`service/acquisition.py:70`, `service/acquisition_http.py:10`), so a multi-issuer acquisition is many calls.
- **Forecast circularity.** Interest, debt and cash are circular within a year. The design needs a fixed convention, such as interest on opening balances.
- **Unforecast operating lines.** Other operating assets, accruals and contract liabilities have no driver, which invites a plug against 2.5.
- **Steering.** `product.md`, `tech.md` and `structure.md` are named as core steering and do not exist in `.kiro/steering/`.

## What held up

The reviewer recomputed every numeric example and found no error: SAP.DE at 3.7855431%, the withheld Apple case, the receivables shock from 5.0% to 4.5%, both peer medians and the yield decomposition, which sums exactly and is order dependent as the design discloses. The stated limits of 64 tables, 10,000 rows, 256 outputs and 1,024 trace entries match the code, as do the method lifecycle, registry, owner identity and immutable run reader. All 34 criteria have a release-evidence entry; 17 are rated covered and 17 partial.

## SAP.DE as acceptance issuer

The repository evidences one annual cash-flow row for FY2025, one hand-sourced publication time, one same-session quote and the independent check. It holds no SAP.DE balance sheet or income statement, no FY2021 to FY2024 data, no interim filings, no share-class basis and no peer. The reviewer notes from general knowledge, not from the repository, that SAP's Qualtrics disposal tests the continuing-operations perimeter in FY2021 to FY2023, and that SAP carries almost no inventory, so the inventory cycle would go unexercised.

## Owner decisions needed before revision

1. May the adopted v1 snapshot contract change additively, or must predecessor binding be a v2?
2. Which source supplies filing publication times for SAP.DE and non-US peers, and is a manually reviewed receipt acceptable?
3. Are historical SAP.DE yields shown as labelled retrospective values, which needs a new method, or withheld?
4. Do peers receive forecasts in the first slice?
5. Which three peers and which second issuer, and should one hold inventory?
6. Does net debt include lease liabilities, and is EBITDA measured after IFRS 16?
7. May a running analysis block other evaluations, or should capacity be raised?

## Not checked

Runtime behaviour, the Workspace fork sources, whether the data API allowlist exposes balance-sheet, income or filing reads, and the linked analyst-workspace and factor-signals specifications.
