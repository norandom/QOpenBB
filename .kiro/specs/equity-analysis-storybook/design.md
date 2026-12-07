# Equity analysis storybook design

**Reopened December 6.** This document records the earlier design and execution plan. Resume FCF work from [the annual valuation requirements](requirements.md#4-model-annual-fcf-and-interpret-yield) and the [calculation example under review](annual-fcf-example.md). The previous approval covers the earlier revision.

**Third draft, 2026-11-30, proposed for owner approval.** Two independent [reviews](design-review.md) returned NO-GO and the third returned GO WITH CONDITIONS. Its nine conditions are applied here. A separate confirmation check found seven applied and two partly applied, with nine leftovers; those are corrected, and the corrections themselves have not been re-checked. The v2 path leaves the v1 documents untouched and has a named execution route, the peer analysis has its own cutoff, and hand-captured filing lines have a contract. Owner design approval is required before task generation. Nothing here has been executed.

The analyst selects a listing, and the service fixes the cutoff when it freezes the evidence. The analyst then inspects five years of reconciled actuals, changes the assumptions behind three forecast years, and compares cash yield and equity factors with eligible peers. The building block is a verified calculation on a frozen financial input.

## Owner decisions and first-delivery scope

| Decision, 2026-11-30 | Effect on the first delivery |
| --- | --- |
| Subject issuer SAP.DE | Five completed fiscal years, FY2021 to FY2025, and three forecast years. Only FY2025 cash flow is evidenced today. |
| Peers Oracle, Salesforce, Workday and ServiceNow | Four nominations, so removing one leaves a three-peer median. All report under US GAAP with fiscal year ends that differ from SAP's. |
| Second issuer ExxonMobil, revenue from price and volume | Exercises inventory, heavy reinvestment and the second revenue driver. It has no nominated peers, so its benchmark is withheld. |
| v2 contract beside v1 | The adopted v1 documents, their hashes, the v1 registry and its consumers stay byte-identical. Owner amendment, 2026-12-05: the v1 manifest pins every modeling source file to one revision, so each accepted task that changes modeling source is followed by a re-adoption commit that moves only `source_revision` in the v1 manifest and the consumer `provider.lock.json`, as commit 56aa9ca did. A change to any of the 14 v1 payload documents still stops the work. |
| Publication times and missing lines from reviewed capture | Publication receipts and filing facts are captured by hand and independently reviewed. No second provider and no filings reader. |
| Historical yields withheld | Real issuers show one verified current-date yield. Historical points show a withholding reason. |
| Peers on historical factors only | Peers receive no forecast, and the forecast benchmark is withheld. |
| Leases inside net debt, with a qualifier on yield and margin | US GAAP peers are adjusted for leverage. Yield and margin keep the house definition and carry a lease-basis qualifier. |
| Peer analysis on a new common trading day | The retained 2026-11-26 SAP case is reproduced as a separate single-issuer analysis. |
| Three-band reconciliation result | Pass, within rounding, or fail. |
| Analyses yield capacity | One child at a time on the single executor slot. |

**Curated issuers.** Reviewed evidence exists only for issuers someone has captured. The first delivery supports SAP.DE, its four peers and ExxonMobil. Any other listing opens with its provider observations and shows which ties and factors are withheld for lack of reviewed evidence.

**Requirements amendment.** The owner chose to defer the populated yield history in 4.2 and the projected peer comparison in 5.3 outright. The yield-change attribution in 4.3 is verified on a fixture of two dated yields, and the trailing period in 4.5 means the latest completed fiscal year. This design builds no method for a yield series and gives `peer_benchmark` no forecast inputs. The owner approved [the amendment](requirements.md#first-delivery-scope) on 2026-11-30.

## Architecture and boundaries

```text
FMP statements and quotes ────┐
reviewed receipts and filing facts ─┴→ issuer acquisition → frozen evidence bundle (owner scoped)
                                                              ↓ resolved by the v2 service
                                     statement ties and roll-forwards, per fiscal year
                                                              ↓ verified predecessors
                              performance and SBC → forecast year 1 → year 2 → year 3
                                        ↓                                   ↓
                              current-date FCF yield                 scenario yield
                                        └─────────────┬─────────────────────┘
                                   per-issuer leverage → peer benchmark
                                                       ↓
                                    analysis revision → charts, tables and finding
```

| Component | Reads | Produces |
| --- | --- | --- |
| Installed provider adapters | Allowlisted statement, share and market observations | Original values, identifiers, units, timestamps and acquisition errors. Direct-data widgets use the same getters. |
| Reviewed evidence set | Receipts and filing facts shipped with the modeling image | Publication times and the statement lines the provider lacks, each with capturer, reviewer and locator. |
| v2 analysis service | Listing, scenario, peer choices and the v2 method registry | Frozen bundle, child evaluations and one immutable analysis revision. |
| House methods | Typed observations, assumptions and verified predecessor outputs | Reconciliations, schedules, factors, trace, eligibility and independent checks. |
| Workspace | Saved result rows, source locators and statuses | One decision workflow whose charts, tables and narrative share row IDs. |

A provider-reported ratio may appear beside a house result as a comparator with its provider basis. Extending a getter does not satisfy any calculation gate. The [discovery notes](research.md) record the installed interfaces; their statement that a year-to-date translation exists is wrong, and the selector drops those rows.

## The v2 path

The v1 provider documents are generated from `installed_methods()` and `widget_discovery`, and the adoption check compares their bytes. Every v1 stage is typed to the v1 snapshot. The v2 path is therefore additive at each stage.

| Stage | v1, unchanged | v2, new |
| --- | --- | --- |
| Registry and discovery | `installed_methods()`, `widget_discovery`, `contracts/modeling/v1/` | `installed_issuer_methods()` in `issuer_bootstrap.py`, v2 discovery and `contracts/modeling/v2/` with its own consumer mapping. `bootstrap.create_app` mounts a second application at `/modeling/v2`; `installed_methods()` is not edited. |
| Request | `inputs` or `acquisition` | `resolved`: a `bundle_id`, a `slice` and `predecessors`. It is constructed only by the analysis service. No public route accepts it. |
| Snapshot | `InputSnapshot`, version "1" | `InputSnapshotV2`, version "2". Provenance origin `service_resolved` with the bundle ID. Row category adds `house_verified`. Each row states its capture: `provider_api` or `reviewed_filing`. |
| Worker | Validates `InputSnapshot` | `execution_worker.py` selects the snapshot class from the descriptor's existing `input_schema_version`. This is one dispatch in an existing 76-line file. |
| Transport to the worker | Admits the exact v1 contract types | `execution_transport.py` also admits the v2 contract types. |
| Lifecycle and run | `evaluate_run` builds `ModelRun` | The run class and output class become parameters. A v2 method returns each output's financial context (currency, scale, period, stock or flow) on a v2 candidate output. `resolve_outputs` writes it into the v2 output before `verify_outputs` takes the fingerprint, so the context is part of the verified identity. |
| Store | `FileRunStore` on `QOPENBB_MODEL_RUN_DIR` | A second `FileRunStore` on a separate directory, with the run class as a constructor parameter that `run_store_transport.py` carries to the separate store worker process. A v2 run ID at the v1 route is not found, and the reverse. |
| Reads | `GET /modeling/v1/runs/{run_id}` | `GET /modeling/v2/runs/{run_id}` under the same owner check. |
| Capacity | One executor per orchestrator | The capacity gate is created once in `create_app` and injected into both executors, so v1 and v2 share the single slot. This needs a constructor parameter in existing `execution.py` (331 lines), forwarded by `orchestrator.py`, which builds its own executor today. |

**Predecessor rows.** A predecessor reference names the parent run, output, method identity and output fingerprint. The resolver loads the parent under the calling principal and writes one `house_verified` row into the child's snapshot, so the installed rule that traced records belong to the child's own tables still holds.

- **Value and context.** From a v2 parent, the row takes the output's value and financial context. From a v1 parent, only dimensionless outputs such as `fcf_yield` are admitted, with the issuer and period taken from the child's slice. A v1 parent must have origin `service_acquired` with the bundle's acquisition ID, because a public v1 run on caller-supplied inputs can also reach verified status.
- **Dating.** `metric_id` is the parent output ID qualified by the parent model ID. A row from a historical parent is dated at its period end. A row from a forecast parent is dated at the cutoff date with the forecast period in its context, since the installed eligibility test rejects an observation dated after the cutoff.
- **Information time.** `published_at` is the latest availability time among the parent's cited source records. The parent's computation time is kept in the manifest and not on the row, so it does not enter the child's input fingerprint. Using computation time as availability would make every predecessor ineligible, because analyses run after their decision instant.
- **Identity.** `source_record_id` is the parent output fingerprint, so a duplicated parent run leaves the child's input fingerprint unchanged. The run ID is kept in the manifest.
- **Withheld parents.** A method that declares a nullable predecessor table receives a withheld parent as a null row with its reason. `peer_benchmark` uses this to count and list exclusions. Every other method rejects a withheld or unverified parent.
- **Ownership.** A bundle or run owned by someone else returns the same error as one that does not exist.
- **Reference shape.** Clarified during the task 1.2 review, 2026-12-05. A reference carries the parent child's own slice, so each row states whose output it is, for which listing, period and scenario; a v1 parent's issuer and period therefore come from that parent slice, not from the consuming child's slice, which for `peer_benchmark` names only the subject. A reference also names the child table that receives the row. A parent that the plan withheld without evaluating it has no run or fingerprint: its reference carries a withholding reason, and its row cites the reference's own fingerprint, which depends only on plan inputs. A `house_verified` row has no capture label, because its value is a parent output and not a provider or filing capture.

**Installed v1 methods inside an analysis.** The v2 registry also binds the installed `FcfYieldModel` object. For a method whose descriptor declares snapshot version "1", the resolver emits the slice as a v1 snapshot with origin `service_acquired` and the bundle's acquisition identity, takes no predecessors, and publishes an ordinary v1 run to the v1 store. The yield keeps the identity `issuer_fcf_yield@1` and stays readable by the saved-output widget. Owner decision, 2026-12-06: where a bundle holds both a reviewed filing line and a provider figure for one consolidated cash-flow line of one filing, the yield reads the reviewed filing line and uses the provider figure only when no reviewed line exists.

Disproof conditions: any byte change in the adopted v1 bundle; a caller-supplied number that enters a revision as a service result; or a v2 snapshot that the installed rule and reference helpers cannot process without editing v1 types. The first slice is a prototype that tests all three before other work starts.

## Evidence

1. **Acquire.** Resolve issuer, listing and share class, fiscal calendar and currency. The service expands the request into allowlisted data API reads, one call per issuer and dataset, inside the installed 30 second and 2 MiB bounds, through its own client in `issuer_acquisition.py`. Existing `acquisition.py` and `SnapshotSource` are not changed. It obtains five completed fiscal years, the earlier opening balance sheet, FY2020 revenue for the first growth interval, and the market value at the cutoff. Only annual statement rows enter a yield slice, because the installed selector prefers quarter rows when present.
2. **Publication receipts.** A `PublicationReceipt` records issuer, filing identifier and form, regulator or issuer locator, acceptance time in UTC and content digest. Only a receipt populates `published_at`. Provider `filingDate` and `acceptedDate` are kept as provider fields, and one equal to the period end is flagged as a placeholder. A fact without a receipt is ineligible for any point-in-time measure.
3. **Filing facts.** A `FilingFact` records one line captured from a filing: issuer, filing, statement or note, the label as printed, value, unit, scale, sign, period and page locator. It supplies what the provider lacks: operating lease cost and operating lease liabilities, restricted cash, PP&E additions, disposals, impairment and right-of-use additions, FX translation, business combinations and transfers for each rolled schedule, debt issuance and repayment, equity movements including OCI, issuance, repurchases and distributions, the settlement type of stock awards, lease principal payments, share counts by class, and ExxonMobil's production volumes and realized prices. Where a provider line and a filing fact disagree, both are kept and the difference is shown.
4. **Review of captured evidence.** Receipts and filing facts are files under `verification/issuer-evidence/`, each with its capturer, a different independent reviewer and the review record, following the retained [SAP case](../../../verification/financial-real-inputs/README.md). They ship in the modeling image at a pinned digest. The first delivery has no route for submitting evidence. Rows from this set carry the capture `reviewed_filing` and are never labelled as provider data.
5. **Freeze.** The bundle is immutable and owner scoped. Each fact has a stable ID, original label and value, locator, period or balance date, publication and retrieval times, perimeter, currency, scale and sign. Restated figures are separate vintages. The five-year reconciliation is a retrospective view dated at the analysis cutoff, and every filing it uses needs a receipt showing publication by then.

**Cutoff.** An analysis has one UTC decision instant. Except for a retained capture, the service stamps it when it freezes the bundle, at or after the last acquisition receipt and before local midnight in every listing's time zone. No row in the bundle carries a `published_at` or `vintage_at` later than that instant, and `evaluated_at` is fixed per bundle at or after that instant so that repeated runs of one child share an input fingerprint. Each child carries its listing's session time zone, and its observation date is the local date of the instant. The peer analysis is acquired shortly after the US close on a day when both Xetra and the US exchanges traded, which leaves a window of about two hours before Berlin midnight. Each quote is observed on its listing's local date and published by the instant. The retained SAP analysis is built from the packaged capture, including its quote receipt and original decision time, with no network call. The retained 2026-11-26 case fell on a US market holiday; it is reproduced as its own single-issuer analysis for criterion 4.4 and still yields 3.7855431%. A peer added after the cutoff shows no factors until the whole set is reacquired at a new cutoff, which creates a new bundle and revision.

**Interim cash flows.** The issuer mapping derives a standalone quarter as the later cumulative amount less the earlier one on the same basis. The derived row carries the later filing as `source_record_id` and a versioned transformation naming both sources, so CFO and capex from one pair share a source ID as `issuer_fcf_yield@1` requires. To be selectable the row must also have quarterly frequency, no year-to-date marker, 84 to 98 days, and a basis equal to the capex sign convention. Gaps, overlaps and mixed vintages reject the derivation. Acceptance exercises it on one retained half-year and first-quarter pair. Real yields in the first delivery use completed fiscal years.

## Execution

Each child is one issuer, one fiscal year or scenario year, and one method. `peer_benchmark` is the exception: it takes predecessors from every issuer. A child's slice holds statement rows at or before its target period end plus the market value row on the cutoff date. The restriction is recorded in the request and the manifest. If the installed selector returns a span other than the target, the yield is withheld and the older result appears only under its own dates. A current-date yield shows the age of its fiscal year.

**API.** `POST /modeling/v2/equity-analyses` starts a revision from a listing, ordered peers with rationales, versioned assumptions, an optional parent revision and an idempotency key. The request carries no decision instant; the service stamps it at freeze and records it in the manifest. A request may instead name a packaged retained capture, in which case the service uses that capture's recorded decision time and acquires nothing. It returns an operation ID. `GET /modeling/v2/equity-analyses/operations/{id}` returns progress, failure or the revision ID. `GET /modeling/v2/equity-analyses/{id}` returns the manifest and section summaries, and a paged section read returns typed rows with drill-down references. Every read enforces the owner boundary. The routes are registered through the Workspace bridge and the v2 consumer contract before the App is enabled.

**Runner.** The operation record persists the authenticated subject, because identity assertions live 60 seconds. A background worker in the listener process executes the plan and, on startup, resumes operations that have unrecorded children. Publication happens only after every planned child has a recorded outcome; a withheld result is one. A transient failure leaves the previous revision current with the attempted refresh visible. Reopening a revision performs no acquisition.

**Concurrency.** Identical retries deduplicate by owner, idempotency key and payload digest; a different payload under the same key conflicts. A revision becomes current by exclusive creation of a successor record keyed by owner, analysis and parent revision. A second edit from the same parent fails that creation and stays readable by ID. Dependencies are pinned to input, assumption, descriptor and output fingerprints. A crash can leave an unreferenced run; it is inert.

**Capacity.** The executor refuses a second request instead of queueing it. The runner holds the slot for one child and waits and retries on refusal. Another caller that collides with a running child receives the installed `capacity` refusal for at most that child's duration, which the 60 second timeout bounds; the storybook widget retries it. The acceptance case is estimated at about 55 children. Provisional limits are eight issuers and 96 children per analysis, to be confirmed by a benchmark of one full case.

## Methods

All are version 1, entity `company`, on v2 snapshots unless noted. Monetary outputs keep the filing currency and scale. References live in `modeling/verification/issuer/`.

| Model ID | Period | Inputs | Outputs | Reference file | Reference tolerance |
| --- | --- | --- | --- | --- | --- |
| `issuer_statement_ties` | Fiscal year | Balance sheet, income, cash flow, filing facts | `balance_residual`, `cash_residual`, `cfo_residual`, line count and `tie_result` per tie, mapped totals | `ties_reference.py` | Exact |
| `issuer_roll_forwards` | Fiscal year | Opening and closing balance sheets, cash flow, filing facts | Opening, movements, closing, residual and line count for receivables, inventory, payables, PP&E, debt and equity; `tie_result` for PP&E, debt and equity; the unexplained movement for working capital | `roll_reference.py` | Exact |
| `issuer_performance` | Fiscal year | Ties and roll-forward predecessors, prior-year revenue | `revenue_growth`, `operating_margin`, `ebitda`, `cash_conversion`, `capex_to_revenue`, receivable, inventory and payable days | `performance_reference.py` | Money exact; ratios absolute 0.00000001 |
| `issuer_sbc_bridge` | Fiscal year | Income, cash flow, filing facts | Reported and adjusted earnings, SBC adjustment, share count movements | `sbc_reference.py` | Exact |
| `issuer_forecast` | Scenario year | Prior closing balances as predecessors, drivers | Projected income statement, balance sheet and cash flow, roll-forwards, `balance_check`, `funding_need` | `forecast_income_reference.py`, `forecast_balance_reference.py` | Absolute 0.000001 of the presentation unit |
| `issuer_forecast_fcf_yield` | Scenario year | Forecast predecessors, current capitalization | `forecast_fcf_yield` | `forecast_yield_reference.py` | Absolute 0.00000001 percent |
| `issuer_fcf_yield` (installed, v1) | Latest completed fiscal year | Annual cash flow, market value | `fcf_yield` | Installed `issuer_reference.py` | Installed: absolute 0.00000001 percent |
| `issuer_yield_attribution` | Two comparable dates | Two verified yields and their components | `cash_flow_effect`, `capitalization_effect` in percentage points | `forecast_yield_reference.py` | Absolute 0.00000001 |
| `issuer_leverage` | Latest completed fiscal year | Performance predecessors, balance sheet, lease filing facts | `net_debt`, `adjusted_ebitda`, `net_debt_to_ebitda`, `lease_principal_paid` | `leverage_reference.py` | Money exact; multiple absolute 0.00000001 |
| `issuer_enterprise_value` | Cutoff date | Market value, balance sheet, filing facts | The signed claims bridge and `enterprise_value` | `leverage_reference.py` | Exact |
| `peer_benchmark` | Cutoff date | Yield, margin, growth and leverage predecessors of all issuers, nullable | Per factor: `median`, `spread`, `eligible_count`, `rank`, exclusions | `benchmark_reference.py` | Absolute 0.00000001 |

Margin and growth are computed once, in `issuer_performance`, and reach the benchmark as predecessors. Forecast drivers divide, so the forecast uses a small absolute tolerance instead of strict equality, which is what the installed verifier applies when no tolerance is declared.

**Reconciliation result.** For a statement tie, or a PP&E, debt or equity roll-forward, summing k reported lines in presentation units:

| Residual | Result | Consequence |
| --- | --- | --- |
| At most 1 unit | Pass | None |
| Above 1 and at most 0.5 x (k + 1) units | Within rounding | Shown with the label and the residual; dependents proceed |
| Above 0.5 x (k + 1) units | Fail | Shown with its sign; dependents below are withheld |

Each tie and roll-forward emits a `tie_result` output per check with the value `pass`, `within_rounding` or `fail`. Owner decision, 2026-12-06: the output is a dimensionless decimal code, 0 for `pass`, 1 for `within_rounding` and 2 for `fail`, because a predecessor row carries only decimal values under the frozen `modeling_v2_inputs@2` contract; the method descriptor states the code, and readers show the three names. The analysis plan reads these results and applies the table below. Where every output of a dependent method is listed, it records a withheld child with the failed check as its reason instead of evaluating the method. Where only some are listed, as with days and cash conversion in `issuer_performance`, the child runs and a blocking rule on the failed `tie_result` predecessor withholds those outputs only, through the installed blocked-output mechanism. Margin and growth then still reach the benchmark.

| Failed check | Outputs withheld |
| --- | --- |
| Balance sheet tie | That year's days, leverage and enterprise value; the forecast if it is the last actual year |
| Cash tie or CFO tie | That year's cash conversion and cash bridge explanation; the forecast if it is the last actual year |
| Working-capital roll-forward | Nothing. It has no failing band; an undisclosed difference is shown as an unexplained movement in that year's cash bridge explanation |
| PP&E, debt or equity roll-forward | That schedule's movement explanation; leverage and enterprise value for a debt failure |

Days need only a closing balance and the annual flow, so they depend on the balance sheet tie alone. A working-capital roll-forward compares the balance sheet change with the cash flow line after the disclosed FX and acquisition movements. A remaining difference that the filing does not disclose is shown as an unexplained movement with its sign and is not a failed tie, since real issuers rarely disclose it fully. A current-date yield does not depend on these ties and is never withheld by them. No method emits a balancing line.

## Financial definitions

- **Operating working capital.** Receivables, inventory and other operating assets, less payables, accruals and contract liabilities. Cash, borrowings and lease liabilities are excluded.
- **Days.** Closing balance times fiscal days divided by the annual flow, on the actual day count. Receivables use revenue, inventory uses cost of sales, payables use cost of sales as the disclosed proxy for purchases. With the flow and day count unchanged, an unchanged day assumption reproduces the last actual balance.
- **Forecast drivers.** Other operating assets and contract liabilities are a percentage of revenue, accruals a percentage of operating expenses. Depreciation is a percentage of opening PP&E and capex a percentage of revenue. The interest rate on debt is the last actual interest expense over opening debt, and the rate on cash is the last actual interest income over opening cash. Debt is held flat unless the analyst states a repayment or draw. Every line has a named driver or is held at its last actual value with that stated.
- **Interest and funding.** Interest accrues on opening debt and opening cash, which removes circularity within a year. Minimum cash is an analyst assumption and is zero when unset. A shortfall is the funding need. It becomes a draw only with a stated facility, dated at year end. An unfunded shortfall carries forward as a labelled negative cash balance, and the finding is marked as having an open financing decision.
- **EBITDA.** Operating income plus depreciation, amortization and impairment of PP&E, right-of-use assets and intangibles, for the latest completed fiscal year. Stock compensation stays an expense.
- **Cash conversion.** Operating cash flow over EBITDA, withheld when EBITDA is not positive. It carries a qualifier where stock awards are equity settled, since those add back to operating cash flow while cash-settled awards do not.
- **Lease basis for leverage.** IFRS issuers are taken as reported. For a US GAAP issuer, operating lease liabilities are added to debt and operating lease cost is added to EBITDA. Operating lease cost is the fixed cost from the lease note, excluding variable and short-term cost and sublease income. The add-back is made once: the depreciation line must come from a filing fact that shows it excludes operating right-of-use amortization. Without both disclosures leverage is withheld for that issuer, which still counts in the other factors.
- **Lease qualifier on yield and margin.** IFRS 16 reports lease principal as financing, so an IFRS issuer's house yield and operating margin are higher than a US GAAP peer's on equal economics. Both keep the house definition. The comparison shows the qualifier and the issuer's lease principal paid, in currency and as a share of FCF.
- **Debt and available cash.** Debt is bonds, loans, commercial paper and lease liabilities, current and noncurrent. Available cash is cash and equivalents plus current time deposits and marketable debt securities, excluding restricted cash and equity investments. Net debt may be negative.
- **Enterprise value.** Dated equity capitalization plus debt, preferred equity, noncontrolling interests at book value and disclosed pension deficits, less available cash and equity-accounted investments. The bridge states the balance sheet date beside the capitalization date. The first delivery has no enterprise-value factor; the bridge is shown for the subject and verified on a fixture.
- **Revenue growth.** Fiscal-year revenue over the prior year's, less one, in the reporting currency. A 53-week year, a perimeter change or a discontinued operation is flagged. Whether SAP's Qualtrics disposal raises this flag in FY2021 to FY2023 must be confirmed from the filings.
- **Sector exclusion.** An issuer that reports net interest income or insurance premiums as primary revenue, or is classified by the provider as a bank or insurer, has industrial measures withheld with the incompatible definitions named.
- **Stock compensation.** The bridge first establishes whether recurring SBC is charged in the starting measure and separates cash-settled awards. Unknown treatment withholds the adjusted result only.

Operating margin needs positive revenue, growth needs comparable periods and positive prior revenue, leverage needs positive adjusted EBITDA. Negative net debt and negative FCF are valid. Monetary components combine only in one currency. Eligible observations rank descending for yield, margin and growth and ascending for leverage, with equal unrounded values sharing a competition rank. Two or more eligible peers give a median, one a bilateral comparison, none a withheld benchmark. The median excludes the subject and duplicate share classes of one economic issuer.

## Financial workflow

| Chapter | Calculation performed | What the analyst can challenge |
| --- | --- | --- |
| **Five years of actuals** | Versioned mappings distinguish stocks, flows, cumulative and standalone periods and show provider and filing values side by side. | Which filing and perimeter support this line at the cutoff? |
| **Balance sheet and cash bridge** | Tie assets less liabilities less total equity. Roll the six schedules. Reconcile net income to reported CFO, and opening cash plus all flows to closing cash on a common restricted-cash basis. | Was cash generated by operations, by slower supplier payments or by borrowing? |
| **Three forecast years** | Start from the last reconciled closing balances and apply the drivers above. Ending cash comes from the cash flow statement and the balance sheet is tested independently. | Change a collection, price or reinvestment assumption and inspect every affected statement and year. |
| **Cash yield** | `issuer_fcf_yield@1` for the current date. A separate method for forecast years on the stated current capitalization. Reinvestment appears as capex to revenue. | Is the yield moving because of operations, reinvestment or price? The attribution states its ordering, and labels the capitalization effect when the new-period cash flow is negative. |
| **Economic adjustments** | The SBC bridge, shown only when evidence establishes the adjustment, with issuance, dilution and repurchases reconciled separately. | Does the improvement persist after recurring equity compensation? |
| **Peer review and finding** | Four factors per issuer with an eligibility decision each, then the benchmark with its qualifiers. | Which factor separates the issuer, by how much, which statement line drives it, and what else could explain it? |

**Scenarios.** All values are analyst-owned, stored as named versioned assumptions with a rationale, and editable.

- **SAP.DE.** Base revenue growth is the compound rate over the four intervals from FY2021 to FY2025, with the latest actual margin, days, capex ratio, tax rate and distribution policy. Upside and downside move growth by two percentage points and operating margin by one point; downside adds five receivable days.
- **ExxonMobil.** Revenue is the last actual revenue scaled by a production volume change and a realized price change, both relative to the last actual year from filing facts. Base holds both flat. Upside and downside move the realized price by 15 percent. Scaling all revenue with upstream realizations is a stated simplification, since refining and chemical revenue do not move one for one with crude prices. With the margin held constant, a price move passes to operating income pro rata, which understates a producer's operating leverage; the analyst can state a different margin per scenario.

**Acceptance example for the modeling boundary.** The baseline forecast closes with cash of 20 and receivables of 30, CFO of 18 and capex spending of 8. Hold everything else fixed. One more unit outstanding at year end raises receivables to 31 and reduces cash to 19. CFO and FCF each fall by one. At an unchanged capitalization of 200, FCF falls from 10 to 9 and the yield from 5.0% to 4.5%, a change of -0.5 percentage points. Assets stay in balance and the source rows are identical across scenarios. Later years apply their own collection assumptions to the revised balances.

**What the real case will show.** SAP.DE: five reconciled years, three forecast years in three scenarios, one verified current-date yield and withheld historical yields. Each peer: latest completed fiscal year factors and a current-date yield on the common trading day. ExxonMobil: reconciled history, a populated inventory schedule, a price and volume forecast and a withheld benchmark. Beyond SAP's FY2025 cash flow, one publication time and one quote, none of this evidence exists yet. Every live provider run and every captured evidence set needs a reviewed harness acceptance.

## Storage, invalidation and presentation

`EvidenceBundle`, `PublicationReceipt`, `FilingFact`, `AnalysisRevision` and `ChapterRow` are typed, versioned contracts. A revision stores owner, parent, bundle, decision instant, ordered peers and rationales, scenario drivers, rule versions, child run and output references, status and dependency fingerprints. A row carries issuer, period, actual or forecast status, measure, basis, decimal value or withholding reason, unit, checks, qualifiers, trace and evidence references.

Editing a driver or removing a peer reuses frozen evidence and sends no data request. A peer edit recomputes the benchmark and finding. A driver edit recomputes the affected forecast years, projected yields and conclusions. A new vintage produces a new bundle. Failed ties, missing denominators, unknown applicability and policy exceptions keep separate statuses. An override never resolves an arithmetic mismatch.

Workspace opens with the question, cutoff and readiness of the three statements. A cash waterfall shares signed movements with its table. The five-actual and three-forecast trend marks the boundary, units and dates. Peer dot plots share population, exclusions and qualifiers with the factor table. No treemap or sunburst is planned. Dashboard state keeps revision references, selections, layout and last-successful source dates. If the modeling listener is unavailable, Workspace reads statement observations through its existing data connector, labels them as separately retrieved source facts, and marks modeled findings unavailable or stale. Template export carries configuration only.

## Implementation boundaries and verification

Paths starting with `modeling/` are relative to `services/data-api/qopenbb_data/`. Files are new unless marked existing. Each holds one responsibility so that it can meet the caps of 400 physical lines, 300 logical units and 50 units per function. If an edit would take an existing file past a cap, the task first extracts a cohesive part of it.

| Responsibility | Files |
| --- | --- |
| v2 contracts | `modeling/contracts/v2/inputs.py`, `v2/results.py`, `modeling/models/protocol_v2.py` (v2 candidate output and result), `modeling/contracts/equity_evidence.py` (bundle, receipt, filing fact), `equity_revision.py` |
| Existing files changed for v2 | `service/execution_worker.py` (snapshot dispatch), `service/execution_transport.py` (admit v2 types), `validation/lifecycle.py` and `validation/outputs.py` (run and output class parameters), `service/run_store.py`, `run_store_transport.py` and `run_store_worker.py` (run class parameter), `service/execution.py` and `service/orchestrator.py` (injected capacity gate), `service/bootstrap.py` (`create_app` mount only) |
| v2 contract bundle | New `pipeline/qopenbb_ci/modeling_documents_v2.py` beside the existing v1 generator, the generated `contracts/modeling/v2/`, and new `tests/contracts/test_modeling_v2_adoption.py` beside the existing v1 adoption test |
| Registration and v2 orchestration | `service/issuer_bootstrap.py`, `resolved_orchestrator.py`, `evidence_resolver.py`, `predecessor_rows.py` |
| Acquisition and mapping | `service/issuer_acquisition.py`, `issuer_acquisition_http.py`, `issuer_mapping_ifrs.py`, `issuer_mapping_us_gaap.py`, `interim_derivation.py`, `reviewed_evidence.py` |
| Storage | `service/evidence_store.py`, `revision_store.py`, `operation_store.py` |
| Coordination | `service/equity_analysis_plan.py`, `equity_analysis_runner.py`, `equity_analysis_projection.py` |
| Transport | `service/equity_analysis_http.py`, `runs_v2_http.py`, `v2_discovery.py` |
| Historical methods | `models/issuer/statement_lines.py`, `balance_ties.py`, `cash_ties.py`, `reconciliation_bands.py`, `working_capital.py`, `fixed_assets_debt.py`, `equity_roll.py`, `performance.py`, `sbc.py` |
| Forecast methods | `models/issuer/forecast_drivers.py`, `forecast_revenue.py`, `forecast_income.py`, `forecast_balance.py`, `forecast_cash_flow.py`, `forecast_financing.py`, `forecast_yield.py`, `yield_attribution.py` |
| Peer methods | `models/issuer/leverage.py`, `lease_basis.py`, `enterprise_value.py`, `peer_benchmark.py` |
| Reviewed evidence | `verification/issuer-evidence/<issuer>/` at the repository root, with capture and review records |
| Analyst workflow | `terminalpro/src/components/Widgets/EquityAnalysis/` in the pinned Workspace fork and a v2 App declaration |

| Requirements | Release evidence required |
| --- | --- |
| 1.1 to 1.5 | Replay original receipts. Exercise a provider date equal to period end, a restatement published after cutoff, a missing opening balance, the sector exclusion, the interim derivation with its selector constraints, fiscal gaps and class identity. |
| 2.1 to 2.5 | Independently tie each historical balance sheet, closing cash and schedule for SAP.DE and ExxonMobil. Show one tie in each band and the outputs a failure withholds. |
| 3.1 to 3.6 | Recompute three scenario years from frozen actuals for both issuers. Exercise the collections shock, an unfunded shortfall carried forward, a price change for ExxonMobil, and SBC bases that include and exclude the charge. |
| 4.1 to 4.5 | Reproduce the 2026-11-26 SAP.DE result as its own analysis and the withheld Apple case. On fixtures: negative and zero FCF, an incomplete target period with an older valid year, missing capex, contradictory units, a filing without a receipt, a filing published after its market observation (withheld), and the attribution of two dated yields. Show the withholding reason on each real historical point. Verify distinct method identities for forecast and actual yields. |
| 5.1 to 5.7 | Reproduce the 2%, 4%, 6% example before and after removal with the subject's 5% unchanged. Exercise a peer without lease disclosure, nonpositive EBITDA, ties, a single peer, an empty set, a duplicate share class, the lease qualifier, the withheld forecast benchmark and the signed claims bridge. |
| 6.1 to 6.6 | On packaged images trace SAP.DE and its four peers from filings to finding on the common trading day, remove a peer, switch to ExxonMobil, compare plotted marks with exact rows, save, reopen after recreation, and exercise acquisition and listener outages, a stale concurrent revision, a capacity collision and ownership isolation. Perturb a calculation and show the independent check refuses it. Show the v1 bundle unchanged. |

Deliver in five slices: the v2 prototype and its three disproof tests, then evidence capture and storage, then the reconciled historical issuer, then drivers and forecast, then yields and peer review. Each slice updates the complexity inventory and checker, breadth evidence and versioned contracts, and runs the protected portable checks, bounded browser verification and Dagger-only image builds when it changes an image. The core steering files `product.md`, `tech.md` and `structure.md` do not exist; this design relies on the eight steering files present.
