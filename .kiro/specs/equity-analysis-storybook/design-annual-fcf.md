# Annual FCF design revision: net income, indirect method

**Approved by the owner in conversation on 2026-12-07, with the requirements.** For requirement 4 and the parts named here it replaces the [earlier design](design.md). The owner approved tasks 4 to 10 of the [task plan](tasks.md) on 2026-12-07; tasks 11 and 12 are not authorized. Two lines were corrected when the plan was reviewed on 2026-12-07: the annual FCF outputs in section 8 name what the valuation and the yield read, and build step 6 names the test-only fixture in discovery. It covers [requirement 4](requirements.md#4-model-annual-fcf-and-interpret-yield), the reworded requirements 1.3, 1.5, 3.6 and 6.4, and the reopened [factor requirement 3](../factor-signals/requirements.md#3-company-free-cash-flow-yield). The owner's 56 decisions of 2026-12-06 and 2026-12-07 are recorded in section 10.

In brief: one method calculates annual FCF from house statement lines, for actual and projected years alike. A year is "validated" only when it ties to anchor figures typed from the issuer's own annual report; otherwise it is "calculated, not validated". One method values five projected years and a terminal value at the cost of equity, and one computes the current equity yield, each with an independent reference. Provider field mapping, the forecast driver model, peers and presentation are outside this revision. The [issuer-neutral example](annual-fcf-net-income-example.md) runs every formula.

## 1. Decision and scope

FCF is calculated, never read from a provider: consolidated profit from continuing operations, plus depreciation, amortization and named non-cash items, less the increase in operating working capital (giving operating cash flow), less gross capital spending and lease principal paid. Interest and the current tax expense stay in the starting line, so FCF is cash flow after financing costs and before net borrowing. The issuer's own reports are the only validation source and the report cycle gives the dates. No SEC or EDGAR source is used in FCF and valuation work for any issuer, US issuers included (decision 25). The events and company-filings document features are not FCF work and stay as they are (decision 34).

- **Owns.** Three method identities in seven new modules and their support modules (section 8): `issuer_annual_fcf@1`, `issuer_fcf_valuation@1` and `issuer_equity_fcf_yield@1`. The forecast yield `issuer_forecast_fcf_yield@1` is deferred, because the first delivery shows a current-date yield only.
- **Out of boundary.** Mapping data API fields to house lines and acquisition (a later revision); the driver model that produces projected lines (requirement 3 design); peers (5.x) and presentation (6.x); estimating the cost of equity, a stated assumption here; the share-count and buyback parts of 3.6; the historical yield series and the forecast yield, deferred by the [first-delivery scope](requirements.md#first-delivery-scope); a WACC valuation; entering anchors in the dashboard.
- **Allowed dependencies.** The v2 contracts and execution path of tasks 1 and 2, the installed validation and verification helpers, and the owner's three-band tie rule with its decimal code ([design.md](design.md), "Reconciliation result").
- **Revalidation triggers.** A change to a recorded decision, to the house line names or to the v2 contracts.

## 2. The calculation, stated once (4.1, 4.3, 1.2, 2.2, 3.6)

```text
Actual fiscal year or projected year, continuing operations, reporting currency, cash effect (inflow positive):

    NI        consolidated profit from continuing operations, after interest and current tax expense
  + DA        depreciation and amortization: PP&E, intangible assets, right-of-use assets
  + NC        stock compensation, deferred taxes, impairments of non-current assets and goodwill,
              other non-cash items named in the report, each its own line
  - dOWC      closing less opening operating working capital, less named non-cash movements
  - SBCPAID   cash paid to settle cash-settled stock compensation, when the report names it
  = OCF*      derived operating cash flow
  - CAPEX     cash paid for PP&E and intangible assets, including capitalized development (gross)
  - LEASE     lease principal paid: IFRS 16 leases and US GAAP finance leases
  = FCF       consolidated; the figure the yield and the valuation use
  - SBC       the equity-settled stock compensation added back in NC
  = FCF after stock-compensation cost, shown for information (3.6)
```

The method reads one supplied table per year, keyed by house line names:

| House line | Meaning |
| --- | --- |
| `net_income`, `net_income_nci` | Consolidated profit from continuing operations, and the profit attributable to noncontrolling interests (used by the yield) |
| `da_ppe`, `da_intangibles`, `da_right_of_use` | D&A per asset class; right-of-use for IFRS 16 leases and US GAAP finance leases only |
| `noncash_stock_compensation`, `noncash_deferred_tax`, `noncash_impairment`, `noncash_<named item>` | Each non-cash item as its own line with its source; impairment covers non-current assets and goodwill only |
| `owc_trade_receivables`, `owc_inventories`, `owc_prepaid`, `owc_trade_payables`, `owc_accruals`, `owc_contract_liabilities` | Opening and closing operating balances; cash, debt, leases and tax balances are excluded |
| `noncash_stock_compensation_cash_settled`, `stock_compensation_cash_paid` | The expense of cash-settled awards and the cash paid to settle them, each only when the report names it |
| `owc_movement_acquired`, `owc_movement_disposed`, `owc_movement_translation`, `owc_movement_reclassified` | Named non-cash movements without an income-statement counterpart; taken out of the balance change, so they enter FCF |
| `capex_ppe`, `capex_intangibles` | Cash paid per asset class, gross |
| `lease_principal` | Lease principal paid, IFRS 16 leases and US GAAP finance leases |
| `asset_sale_proceeds`, `acquisitions`, `business_disposals`, `discontinued_operations` | Shown, never in FCF |
| `net_borrowing` | Cash proceeds from borrowings less repayments, excluding lease liabilities; projected years, valuation only |

Rules:

- **Required and optional lines.** Net income, D&A, the opening and closing operating balances and capex are required. Stock compensation, cash-settled awards, deferred taxes, impairments, lease principal and other named items are optional. Each counts as zero only when the input states that the report has no such line. A line that is simply absent withholds FCF with the line named. The rule holds per line, not per group (decision 44): every line that can enter FCF or the yield, including each D&A class, each operating account, each capex class, the profit attributable to noncontrolling interests and each named movement, needs a row or a stated absence. The shown-only items may be absent and are then shown as not supplied. Projected years need no profit attributable to noncontrolling interests. Negative FCF and a genuine zero are results.
- **Signs and units.** Each row keeps the sign printed in the issuer's statements and declares its kind, which fixes how the sign is read (decision 42). A balance is positive, for assets and liabilities alike. A profit line is positive for a profit and negative for a loss. An expense is a positive charge, so a non-cash expense is added back and a gain or credit, printed negative, is deducted. A flow is in cash flow statement sign, inflow positive: capex, lease principal and cash paid for awards are negative, and proceeds are positive. A named working-capital movement is positive when it increases net operating working capital. The method converts each row once to cash effect and never flips a sign: a line that has one possible direction and arrives with the other, such as positive capex or negative D&A, withholds FCF with the line named. The block above shows the direction of each term, and the example prints magnitudes. All rows of one year share one currency and scale, or FCF is withheld (4.3).
- **One report per year.** All flows and balances of a fiscal year, opening balances included, come from the single report chosen for that year: the latest supplied report that shows the year's flows and both its balances. Another report's version of the same year is shown as a prior or alternative version and never mixed in. A provider's prior-year row can be the originally published version and create a false working-capital release after a restatement or an IFRS 5 reclassification. Without a same-basis opening balance, the year is withheld (1.2, 1.5).
- **Capex and acquisitions.** CAPEX deducts cash paid for PP&E and intangible investment, including capitalized development. Asset sale proceeds are shown separately and do not reduce it. Amortization of acquired intangibles and goodwill impairment are added back and shown separately, while acquisitions and business disposals are shown and not included (decisions 4 and 28). Known limitation: growth bought through acquisitions carries no investment charge in FCF.
- **Leases.** Right-of-use depreciation and lease principal cover IFRS 16 leases and US GAAP finance leases only. US GAAP operating lease cost stays in net income, with no non-cash add-back.
- **Working-capital write-downs.** A write-down of inventory or receivables lowers the balance and, through its expense, net income; the two offset inside that account's change. It is shown as a named part of the change, stays in it and is not added back, since an add-back would count it twice.
- **Taxes, discontinued operations and aggregates.** FCF keeps the current tax expense: deferred taxes are added back and tax balances stay outside working capital. Discontinued operations are shown separately, and continuing balances and cash flows are used (decision 32). A provider's lump "other non-cash items" figure never enters.
- **Stock compensation.** FCF adds it back as non-cash and is the figure the yield and the valuation use (decision 26), so dilution is not reflected in either. FCF after stock-compensation cost is shown beside it for information (3.6).
- **Cash-settled stock compensation.** When the report names it, the expense of cash-settled awards is added back in NC as its own line and the cash paid to settle awards is deducted in the year paid, before derived operating cash flow (decision 37). The award liability is not an operating working-capital account, so the payment is counted once. FCF after stock-compensation cost deducts the equity-settled expense only, because the cash-settled cost is already in FCF when paid. When the report does not separate cash-settled awards, the single stock-compensation line applies.

Example year one: 50 + 30 + 5 - 8 = 77 of derived operating cash flow, less investment of 35 and lease principal of 2, gives FCF of 40, or 36 after stock-compensation cost. In year two, the balance sheet grows by 10, of which 12 was acquired with a business. Operating working capital therefore fell by 2, and FCF is 59. The acquisition revision will map `/api/v1/equity/fundamental/income`, `/balance` and `/cash` to these lines; this revision assumes no provider field's meaning. The FMP adapter marks `operating_cash_flow` and `free_cash_flow` as calculated, and `otherNonCashItems` is a provider aggregate.

## 3. Validation against the issuer's reports (4.1 to 4.4, 1.3, 1.5, 2.3, 2.5)

**Anchors.** Every issuer, US issuers included, is validated against figures from its own reports (4.1, decision 25). Anchors are typed from the issuer's report with report and page and are never copied from a provider. Each issuer and fiscal year has one plain file, versioned with the code; the proposed path is `verification/issuer-anchors/<issuer>/fy<year>.toml`. The file holds no receipts, hashes or review records, and nothing is entered in the dashboard in this revision. The proposed minimal format, with placeholder values:

```toml
rounding_unit = "EUR million"   # the presentation unit u of the issuer's reports

[[figure]]
name = "net_income"             # house line name
value = "1234"                  # as printed
unit = "EUR million"
report = "Annual report <year>"
page = 87
published = "YYYY-MM-DD"        # optional: the report's publication date, when supplied
as_of = "YYYY-MM-DD"            # balances only: the balance date, which tells opening from closing
```

**Minimum anchor set.** Every formula input is anchored or derived from anchored figures: consolidated profit from continuing operations and the profit attributable to noncontrolling interests; each D&A and non-cash add-back line used; the cash paid to settle stock compensation when used; the opening (comparative column of the same report) and closing balance of every operating working-capital account; each named movement; capex as used (PP&E, intangible assets); lease principal paid; reported operating cash flow; the finance cost added back, current tax expense and income taxes paid for the comparison below; and, from the latest report, shares outstanding per share class for the market value (section 6). An optional line stated as absent needs no anchor. The balance-sheet identity of 2.1 belongs to the balance-sheet chapter.

**Status.** A fiscal year is "validated" only when its annual report anchors are supplied and every check passes or is within rounding (decision 14). Otherwise it is "calculated, not validated", and that status travels with every output built on it; a year without anchors therefore has its yield withheld (decisions 1 and 9). Each supplied line is checked against its anchor. The comparison of derived with reported operating cash flow remains the cross-statement check: it shows whether the account set and the named movements are complete.

**Named items.** Before that comparison is judged, the named items from the report are taken into account, each with its statement sign (decision 49): the finance cost that the issuer adds back in its own reconciliation, dividends received where the issuer classifies them in investing (IAS 7.33), and current tax expense less income taxes paid (decision 13). They never change FCF. Finance cost, current tax expense and income taxes paid are required, unless the input states that the report prints no such item; the item then counts as zero (decision 46). For an issuer with foreign subsidiaries or acquisitions, expect most years to need named movements before they tie.

**Tolerance.** The rounding band judges identities only, in the rounding unit u of the anchor file. A residual of at most u passes (code 0). One of at most half a unit per rounded figure in the identity, 0.5 x n x u with n counting every rounded figure including the total, is within rounding (code 1). Anything larger fails (code 2).

**Failure.** The year stays "calculated, not validated". Its FCF and residual stay visible, and that year's yield is withheld with the reason. No plug line exists.

**Interim reports.** Quarterly and half-year ties are required only for results that use interim periods, such as a trailing twelve months built from quarters. They tie to the cumulative year-to-date figures of the issuer's reports on the basis each report states, never inferred from the numbers. Standalone quarters are derived by subtraction on that basis (1.5), and sums of rounded figures are judged within the band. Many DAX issuers publish first- and third-quarter statements without a full cash-flow statement; those quarters have no cash-flow anchors.

**Dates.** Each figure carries its fiscal year, fiscal period, period end and report type (annual, half-year, quarterly); the report's publication date is shown when supplied and is not required (1.3). A current yield uses the latest report supplied (decision 2). Provider retrieval times and provider date fields are recorded for display and are not an eligibility test in this revision. Historical point-in-time yields stay withheld unless the publication date of the issuer's own report is supplied, and applying a restatement by its publication date returns only with the historical yield series (1.5). Without publication dates, "latest" means the report with the later period end, and an annual report ranks after an interim report of the same period end; the other version stays visible as the prior version (decision 35).

## 4. Projected years 1 to 5 (4.1, 3.2)

The same `issuer_annual_fcf@1` runs on supplied projected statement lines for continuing operations in years one to five. Each table carries an assumption identity and its source or analyst owner; the requirement 3 driver model produces these lines later. Projected lines use the house names and account set of the history, so year one does not mix definitions. Each year carries an explicit `net_borrowing`, excluding lease liabilities, and its own lease principal. Projected net income excludes interest on any excess cash supplied to the valuation. Year one starts only from a validated last actual year, as "last reconciled actual balances" in 3.2 reads; otherwise the forecast is withheld with that reason. In the example, FCF for years one to five is 55, 58, 61, 63 and 68.

## 5. Terminal value and present value (4.6)

FCF is after interest and the tax effect of interest. Its equity consistent form is FCF plus net borrowing, discounted at the cost of equity; discounting at WACC would count the cost of debt twice. Every cash flow carries a basis tag, and the valuation refuses a basis and rate that do not match.

- **Cash flow.** FCFE_y = FCF_y + net borrowing_y, discounted end of year at k_e from the last completed fiscal year end.
- **Terminal value.** Perpetual growth: TV_5 = FCFE_6 / (k_e - g), where FCFE_6 = (NI_5 + DA_5 + NC_5 - SBCPAID_5 - CAPEX_5 - LEASE_5) x (1 + g) - g x OWC_5 + terminal net borrowing (decision 43). The terminal net borrowing follows the leverage policy, an explicit input such as debt growing with g or held flat. Under growth with g it is g times debt at the end of year five, which is debt at the valuation date plus the net borrowing of the five forecast years; debt there excludes lease liabilities. When g is not below k_e, the terminal value is withheld.
- **Equity value.** Present values, plus excess cash at the valuation date when it is supplied as an explicit input with its amount and how it was determined (decision 30), less the value of noncontrolling interests (decision 7), less preferred equity when the issuer has any (decision 31). Without an excess-cash input, nothing is added and the result says so. Without preferred equity, the result states none.
- **No built-in defaults.** k_e, g, the leverage policy and the claims are supplied with an owner. While any is missing, the valuation is withheld and FCF still shows.
- **Payout.** Each forecast year's FCFE is treated as paid out in full in that year (decision 36). No retained cash accumulates in the valuation, and no return on it is assumed.
- **Dating.** The equity value is shown as of the last fiscal year end, with that date labelled. This revision has no roll-forward and no comparison with today's market value. Five years is a workflow target, not proof of steady state ([house reflection](../analyst-workspace/house-modeling-reflection.md#three-historical-years-and-five-forecast-years)).

**Example.** With k_e = 9%, g = 2%, debt of 100 at the last fiscal year end growing with g, FCFE for years one to five is 55, 68, 61, 53 and 68, after 10 is drawn in year two and repaid in year four. The year-six cash flow is 74.68 and the terminal value 1,066.86. Present values are 236.54 for the explicit years and 693.38 for the terminal value. After excess cash of 30 supplied by the analyst, noncontrolling interests of 20 and no preferred equity, parent equity value is 939.92.

## 6. Yield (4.2, 4.4, 4.5, factor 3.2 to 3.5)

- **Equity yield.** 100 x parent FCF / equity market value on the observation date (4.5). Parent FCF is FCF before stock-compensation cost, after interest and before net borrowing, times the parent share (net income - profit attributable to noncontrolling interests) / net income. Net borrowing enters only the valuation. The year used is the latest completed fiscal year under the date rule of section 3. It is never paired with enterprise value.
- **Market value.** The closing price on the observation date times the shares outstanding anchored from the issuer's latest report (decision 27). The provider's market capitalization is only compared with it and shown when it differs; it never enters a yield. With more than one share class, each class's shares outstanding are anchored separately. A listed class is valued at its own closing price. An unlisted class needs a supplied conversion ratio to a listed class and is valued at that ratio times the listed class's price; without the ratio the yield is withheld with that reason (decision 38). The share count is dated by its report, so later buybacks or issuance are not reflected.
- **Noncontrolling share.** When consolidated net income is zero or negative, the share is undefined (decision 16). When the parent share falls outside 0 to 1, it is unusable (decision 33). Either way the yield is withheld and consolidated FCF stays visible.
- **Withholding.** Every applicable reason is returned, not just the first: FCF withheld (missing line, contradictory units, arithmetic mismatch), year not validated, market value missing or nonpositive, an unlisted share class without a conversion ratio, currencies differ, noncontrolling share undefined or outside 0 to 1, or period incomplete. FCF stays visible without a denominator (4.4), and negative and zero FCF give negative and zero yields.
- **Deferred.** The forecast yield and the historical series stay deferred. The attribution of 4.3 is verified on a fixture of two dated yields, and a trailing period built from interim reports on one supplied half-year and first-quarter pair (first-delivery items 3 and 4). In the example, the year-three yield is 51.3 / 760 = 6.75%.

## 7. Independent verification (4.4, 6.5)

Each method has one reference under `modeling/verification/issuer/` that imports nothing from `modeling/models/issuer/`.

| Method | Production route | Reference route |
| --- | --- | --- |
| Annual FCF | Differences of working-capital totals less named movements; checks per table | Each account's change and each named movement as a separate cash effect; checks recomputed from the anchor file |
| Valuation | Closed-form present value of each year and of TV | Backward roll from TV, one year at a time |
| Yield | Market value, parent share and division on the predecessor output | The same recomputed, with every withholding reason, from the predecessor, price and anchored share count |

Sums must match exactly at Decimal precision. Divisions use a tolerance declared in the descriptor; the installed yield uses 0.00000001 percent. A mismatch withholds verification (6.5). Here "verified" means the independent recalculation agrees, while "validated" means the year ties to report anchors; the two are kept apart. A test reruns each method with only the issuer, symbol and listing replaced and expects output identical apart from those identifiers.

**Disproof conditions.** Any of the following sends the design back to review:

1. An output other than its identifiers changes when only the issuer identifier changes.
2. A provider aggregate, provider-calculated field or provider market capitalization reaches a house output.
3. A year shows "validated" without its annual anchors.
4. Derived OCF plus named items misses reported OCF beyond the band for a year whose report discloses every movement. That would mean the account set or the measurement is wrong.

## 8. Method identities and modules

| Identity | Grain | Reads | Outputs | Module |
| --- | --- | --- | --- | --- |
| `issuer_annual_fcf@1` | Actual or projected year | House line table, anchor file, named items | NI and the profit attributable to noncontrolling interests, each signed adjustment, dOWC, closing operating working capital, OCF*, CAPEX by class, LEASE, FCF, FCF after stock-compensation cost, net borrowing as supplied, shown items, residuals with codes, status | `models/issuer/annual_fcf.py`, `report_checks.py` |
| `issuer_fcf_valuation@1` | Scenario | Five annual FCF predecessors with net borrowing; k_e, g, leverage policy, excess cash, claims | Year-six cash flow, TV, present values, dated equity value, input notes | `models/issuer/fcf_valuation.py` |
| `issuer_equity_fcf_yield@1` | Observation date | Annual FCF predecessor, closing price and anchored share count per class, conversion ratios of unlisted classes, provider capitalization for comparison | Market value, parent FCF, yield, reasons, period, denominator date | `models/issuer/equity_fcf_yield.py` |

The seven new modules are the four above plus `verification/issuer/annual_fcf_reference.py`, `fcf_valuation_reference.py` and `equity_fcf_yield_reference.py`. A method may add support modules where the size caps require it; the method identities stay three (decision 52). The first is `models/issuer/annual_fcf_lines.py`, the reading of supplied lines for `issuer_annual_fcf@1`. Paths are relative to `services/data-api/qopenbb_data/modeling/`. The methods run on v2 snapshots, are registered in `service/issuer_bootstrap.py` and are listed only in v2 discovery. [`issuer_fcf_yield@1`](../../../services/data-api/qopenbb_data/modeling/models/factors/fcf_yield.py) stays the legacy factor with its own acceptance history. Its 14 adopted v1 documents stay byte-identical, and the storybook does not run it.

## 9. What happens to what was built

**Done, 2026-12-06.** The controller deleted the uncommitted leftovers of tasks 4.1 and 4.2; the list stays in the [handover](../../handover.md#state-of-the-repository).

**Planned: no SEC source in FCF work (decisions 20 and 25).** The legacy v1 records of SAP and Apple lose their SEC dating and references. Their cash-flow rows are dated by provider retrieval time, which fills the `published_at` that v1's own eligibility test requires. Planned removals:

- `verification/financial-real-inputs/README.md`: the SAP paragraph's SEC dating and links, and the Apple paragraph's SEC links (line 16).
- `sap-de-live-request.json`, `aapl-quote-request.json` and `aapl-strict-request.json` in the same folder: the SEC `source_record_id` and `published_at` of the cash-flow rows.
- `tests/factors/test_equity_evidence_contracts.py`, `test_evidence_slice_resolution.py` (around line 72) and `test_predecessor_rows.py` (line 302): SEC fixture identifiers, EDGAR locators and annual-report locators named by form.
- `services/data-api/qopenbb_data/modeling/contracts/equity_capture.py` (lines 104 and 117): the docstring's EDGAR example and the `regulator` channel. Removing the channel bumps the frozen `equity_evidence` family and its digest in `tests/factors/test_frozen_contract_versions.py`.

Outcomes: SAP stays verified with the same value and trace, because its cash-flow receipt time equals its decision cutoff. The `apple-quote-event` case goes from verified to withheld, because the cash-flow receipt (2026-11-26 09:22:55 UTC) falls after its decision time (2026-11-25 21:00:02 UTC). `aapl-expected.json` and `tests/factors/test_real_fmp_fcf_acceptance.py`, whose decimal-oracle test asserts the verified Apple value, change with it. `aapl-historical-strict` stays withheld, and the browser journey checks only that status. The 14 adopted v1 payload documents stay byte-identical: none of them, no consumer case and no lock names either case. SEC references of the filings and documents features, such as `verification/modeling-journey/earnings-review.spec.mts`, are not FCF work.

**Decided after the calculation core is accepted (decision 11).** The committed units 1.1 to 3.5 are listed in [tasks.md](tasks.md) and the [handover](../../handover.md#state-of-the-repository). Steps 1 to 5 of section 11 do not wait for that decision. Notes for it:

- Keep the v2 execution path (2.1 to 2.6), the evidence store (3.1) and predecessor rows (3.3).
- Decided on 2026-12-07 (decision 39): rows typed from an issuer's report carry the capture label `issuer_report` and projected lines `analyst_projection`, added to version 2 of the v2 input family, which is amended before its first publication.
- Dropping publication receipts (1.4) or the `publication_receipt` reference kind (1.5) bumps `equity_evidence` or `equity_revision`, the digest test and the v2 bundle.
- The slice resolver (3.2) would date rows by report period and admit interim anchors. The v1 yield run from a bundle slice (3.4) leaves the analysis path, which drops the owner decision of 9bc7f31; the disproof check (3.5) then rebuilds its condition 2 on a v2 method.

## 10. Owner decisions, 2026-12-06 and 2026-12-07

The owner decided each item by menu in conversation: 1 to 36 in rounds on 2026-12-06, 37 to 56 on 2026-12-07. Decisions 39 to 56 answer findings of the [input mapping](input-mapping.md), its reviews and the reviews of the first method task. Each entry ends with this design's one-line rationale.

1. **Validation by report anchors.** "Validated" requires the issuer's own report figures in a plain supplied file, with no receipts, hashes or review records; otherwise "calculated, not validated". Provider-to-provider comparison is outside this revision. Rationale: provider and model figures must tie to the issuer's own reports.
2. **Report period only.** Figures carry fiscal period and report type. A current yield uses the latest report supplied, which is the latest available when the data was retrieved. Historical point-in-time yields are withheld unless the issuer report's publication date is supplied, and provider date fields are display only. Rationale: no regulator filing dates a figure.
3. **Working capital as a balance-sheet change.** The operating accounts of section 2 are used, and named non-cash movements from the report enter FCF. Rationale: the comparison with reported operating cash flow stays a real check.
4. **Capex.** PP&E and intangible assets including capitalized development; acquisitions are shown, not deducted. Rationale: capitalized development is investment whose amortization is added back.
5. **Leases.** Lease principal paid is deducted for IFRS 16 issuers. Rationale: it pairs with the added-back right-of-use depreciation.
6. **Non-cash add-backs.** Stock compensation, deferred taxes, impairments and write-downs, and other items only when named in the report as their own sourced line; a provider lump never enters. Section 2 keeps working-capital write-downs inside the balance change. Rationale: every add-back is traceable to the report.
7. **Noncontrolling interests.** FCF is calculated and checked consolidated. The yield deducts the noncontrolling share in proportion to the profit attributable to noncontrolling interests, and the valuation deducts their value. Rationale: the denominator is the parent's market value.
8. **Net borrowing.** The yield uses FCF before net borrowing. The valuation uses FCF plus net borrowing at the cost of equity, with perpetual growth, the leverage policy as an explicit input and no built-in defaults; no WACC bridge in this revision. Rationale: FCF after interest is an equity cash flow.
9. **Failed report check.** The year stays "calculated, not validated", FCF and residual stay visible, and that year's yield is withheld with the reason. The rounding band applies to identities only. Rationale: method differences are explained, not rounded away.
10. **Forecast.** Supplied projected lines run through the same method, and year one starts only from a validated last actual year. The driver model comes with the requirement 3 design. Rationale: one calculation, not two engines.
11. **Stopped-run code.** The uncommitted 4.1 and 4.2 leftovers are deleted; the committed evidence machinery is decided after the core is accepted. Rationale: it does not block the core.
12. **Requirement leftovers.** The controller corrected 3.1, 4.6, 1.3, the acceptance issuers and First-delivery item 4 in `requirements.md` and `spec.json`. Rationale: the requirements match the decided method.
13. **Taxes.** FCF keeps the current tax expense; deferred taxes are added back and tax balances stay outside working capital. The gap to tax paid is a named item in the operating cash flow comparison and never changes FCF. Rationale: one tax basis, with the cash difference visible in the check.
14. **Interim ties.** A fiscal year is validated by its annual report anchors only; interim ties are required only for results that use interim periods. Rationale: many interim statements lack a full cash-flow statement.
15. **US GAAP finance leases.** Principal paid is deducted, the same rule as IFRS 16. Rationale: the same economics get the same treatment.
16. **Loss years.** With consolidated net income zero or negative, the noncontrolling share is undefined; consolidated FCF stays visible and that year's equity yield is withheld with the reason. Rationale: a proportional share needs positive profit.
17. **Anchor file.** One plain file per issuer and fiscal year in a verification folder, versioned with the code; no dashboard entry in this revision. Rationale: anchors are reviewed like code.
18. **Requirement 3.6.** FCF adds stock compensation back as non-cash, and the method also outputs FCF after stock-compensation cost; the storybook shows both, labelled. Rationale: both views stay visible.
19. **Requirement 4.5.** The equity yield uses FCF after interest and before net borrowing, less the noncontrolling share, over equity market value; net borrowing enters only the valuation. Rationale: a year's borrowing does not raise its yield.
20. **Legacy v1 SAP record.** Its SEC dating is removed, with the 14 adopted v1 documents byte-identical (section 9). Rationale: no regulator filing dates a figure.
21. **Requirements 1.3 and 1.5.** The report's publication date is shown when supplied, not required. All figures of a year come from the latest report supplied that shows it, and another report's version stays visible as a prior version, never mixed. Restatement by publication date returns only with the historical yield series. Rationale: no figure claims a date that was not supplied.
22. **Acceptance (6.4).** First on issuer-neutral supplied tables with an independent recalculation, then on one real issuer chosen by the owner as a placeholder case and validated against anchors from its own reports; peer acceptance stays with the later peer design. Rationale: the method is proved before any issuer is.
23. **Rounding unit.** Each issuer's anchor file states it; the tolerance is half a unit per rounded figure in the identity. Rationale: the report's own presentation sets the band.
24. **Valuation date.** The equity value is shown as of the last fiscal year end with that date labelled, without roll-forward or comparison with today's market value. Rationale: a roll-forward needs its own method.
25. **No SEC source.** "You don't need SEC filings for FCF, you have income statements." No SEC or EDGAR source is used in FCF work for any issuer, US issuers included. Rationale: the issuer's own statements carry every figure the method needs.
26. **Stock compensation in yield and valuation.** Both use FCF before stock-compensation cost, as the indirect method gives it; FCF after stock-compensation cost is shown for information only. Consequence: dilution is not reflected in the yield or the valuation.
27. **Market value.** Closing price times shares outstanding, with the share count anchored from the issuer's latest report; the provider's market capitalization is only compared and shown when it differs. Rationale: the denominator is checked like the numerator.
28. **Gross capex.** Cash paid for PP&E and intangibles; asset sale proceeds are shown separately and do not reduce it, and sales of businesses are shown, not included. Rationale: investment is measured before disposals.
29. **Required lines.** Net income, D&A, opening and closing operating balances and capex are required. Optional lines count as zero only when the input states that the report has no such line; a simply absent line withholds FCF. Rationale: zero is a statement, not a default.
30. **Excess cash.** An explicit input with its amount and basis, added at the valuation date; with no input, nothing is added and the result says so. Rationale: no built-in defaults.
31. **Preferred equity.** An explicit input deducted from the equity value when the issuer has any; stated as none otherwise. Rationale: every claim is stated.
32. **Discontinued operations.** Start from profit from continuing operations with continuing balances and cash flows; the discontinued part is shown separately. Rationale: FCF describes the business that continues.
33. **Noncontrolling proportion outside 0 to 100%.** Consolidated FCF stays visible and the equity yield is withheld with that reason. Rationale: the proportion has meaning only within that range.
34. **Scope of the no-SEC rule.** It covers FCF and valuation work only; the events and company-filings document features stay as they are. Rationale: decision 25 is about how FCF is sourced.
35. **Latest report without publication dates.** The report with the later period end is the latest, and an annual report ranks after an interim report of the same period end; the other version stays visible as the prior version. Rationale: the report cycle orders the reports when no date is supplied.
36. **Payout.** The valuation treats each forecast year's equity cash flow as paid out in full. Rationale: no retained cash and no return on it has to be assumed.
37. **Cash-settled stock compensation.** The expense is added back and the cash paid to settle awards is deducted in the year paid, both only when the report names them. Rationale: FCF carries the cost when the cash leaves.
38. **Share classes.** Each listed class is valued at its own closing price. An unlisted class needs a supplied conversion ratio to a listed class; without it the yield is withheld with that reason. Rationale: no class is priced by assumption.
39. **Capture labels.** A row typed from the issuer's own report, an anchor or an actual house line, is labelled `issuer_report`, and a projected line `analyst_projection`. Neither claims a provider response or a review record. The v2 input and result families stay at version 2 and their pinned digests move: the family version is the snapshot's schema version, and version 2 exists only in unpushed commits with no saved run, so it is amended before its first publication. Rationale: every row says truthfully how its value was captured.
40. **Balance anchors.** A balance figure in the anchor file carries its balance date in `as_of`; opening and closing balances differ by that date, as in the report's two columns. Flows carry none. Rationale: the date is what the report prints.
41. **Named items and status code.** The operating cash flow comparison reads `reported_operating_cash_flow`, `finance_cost_added_back`, `dividends_received_investing`, `current_tax_expense` and `income_taxes_paid`. The validation status travels as a decimal code: 1 for "validated", 0 for "calculated, not validated"; any other value and a null read as not validated. Rationale: an accidental zero never reads as validated.
42. **Statement sign as printed.** A supplied row keeps the sign of the issuer's statements, and its kind fixes how the sign is read: balance positive; profit positive and loss negative; expense a positive charge; flow in cash flow statement sign with inflow positive; a named working-capital movement positive when it increases net operating working capital. No sign is flipped before the method, and a one-direction line with the wrong sign withholds FCF. Rationale: report and provider rows arrive in statement sign, and requirement 1.3 keeps the original sign.
43. **Terminal year.** Year six deducts the year-five cash paid for cash-settled awards like the other cash items. Terminal net borrowing under growth with g is g times debt at the end of year five: debt at the valuation date plus the five years' net borrowing. Rationale: decision 37 holds in the terminal year, and the leverage policy applies to the debt the forecast ends with.
44. **Absent lines.** Decision 29 holds per line: a line that can enter FCF or the yield needs a row or a stated absence, and shown-only items may be absent. Rationale: an unmapped account must not silently count as zero.
45. **Labels in supplied tables.** Synthetic actual house lines are labelled `provider_api` and anchors `issuer_report`, so the validation compares two sources as the real case will. A publication date is carried as 00:00:00 UTC of that date; it is a claimed instant, so a report published on the decision date in a zone ahead of UTC can be refused. Rationale: the tests model the provider-against-report check.
46. **A named item the report does not print.** Finance cost added back, current tax expense and income taxes paid may each be stated absent for the report; the item then counts as zero in the operating cash flow comparison. One that is simply missing leaves the year "calculated, not validated". Reported operating cash flow and the rounding unit admit no stated absence. Rationale: a cash flow statement that starts from net income prints no finance-cost add-back, and such an issuer must be able to validate.
47. **Wrong sign on a shown-only line.** It never withholds FCF; the year is "calculated, not validated" with the line named. This narrows decision 42 to lines that enter FCF or the yield. Rationale: the line does not enter the figure.
48. **Restated year.** How a year taken from a later report's comparative columns is anchored to that report is decided when the real placeholder case is wired. Until then such a year stays "calculated, not validated". Rationale: the synthetic example has no such year.
49. **Direction of the named items.** operating cash flow residual = reported operating cash flow - derived operating cash flow - finance cost added back - current tax expense - income taxes paid + dividends received in investing, each in statement sign, so taxes paid is a negative flow. Rationale: dividends classified in investing are in net income and not in reported operating cash flow.
50. **Working-capital write-down.** A shown-only line `owc_write_down`, an expense that may be absent, never enters FCF and is never added back. Rationale: section 2 says the write-down is shown.
51. **Period incomplete.** The yield's period is incomplete when the FCF year ends after the observation date, or when its fiscal period is not a full fiscal year by its label. No day count is used. Rationale: a 52-week year is a full year.
52. **Support modules.** A method may be split over support modules where the size caps require it. Rationale: the caps are enforced per file, and the method identities are what the design fixes.
53. **Issuer of the supplied rows.** The annual FCF method withholds when the house lines belong to an issuer other than the snapshot's own. Rationale: rows that agree with each other can still be another issuer's.
54. **The latest complete report.** A report is chosen for a year only if it supplies every line the year needs: a flow, both balances of every operating account it supplies, and a row or a stated absence for every line that can enter FCF or the yield. A later report that restates only part of the year is kept apart as another version. If no report is complete, the latest that shows the year is read and the year is withheld with its missing lines named. Rationale: a partial restatement must not withhold a year its own report states completely, and nothing is mixed.
55. **Publication date before the report cycle.** When every report that shows the year states a publication date, the later date is the latest, also against the report cycle; otherwise the cycle orders them. This confirms decision 35. Rationale: the later publication is the issuer's latest statement of the year.
56. **Length of a fiscal year.** The flows of a year cover 350 to 380 days from the stated period start to the period end; another length withholds FCF with the period named. Rationale: the snapshot states the year's end and not its start, and 52 or 53 week years and calendar years fall inside the bound. A short or long year after a change of year end stays withheld in this revision.

## 11. Proposed build order

Steps 1 to 5 run on synthetic issuer-neutral tables and are accepted with the independent recalculation (decision 22). Each step passes an independent review and the [complexity caps](../../steering/complexity.md), and updates the inventory and breadth map.

1. **Annual FCF with its reference** (decisions 3 to 7, 13, 15, 18, 26, 28, 29, 32 and 37). Check: the example years; required lines, and optional lines stated absent versus simply absent; one report per year; wrong sign or mixed currency withheld; named movements entering FCF; a working-capital write-down not added back; gross capex with asset sale proceeds shown; US GAAP operating lease cost not added back; a provider lump refused; FCF after stock-compensation cost; cash-settled awards added back and deducted when paid (decision 37); and output identical apart from identifiers.
2. **Report checks inside the same method** (decisions 1, 3, 9, 14, 17, 21, 23 and 25). Check: anchor file parsing; every line against its anchor; an altered line never validated; the operating cash flow comparison with finance cost, dividends and tax items; each band; "validated" only with annual anchors; interim ties only for interim results, with the half-year and first-quarter fixture of first-delivery item 4; and a failed year keeping FCF and residual visible.
3. **Projected years through the same method** (decision 10). Check: the example's five years, the same account set as the history, and a refused start from a year that is not validated.
4. **Valuation with its reference** (decisions 7, 8, 24, 30, 31 and 36). Check: the example's figures; the backward roll; g at or above k_e withheld; a basis and rate mismatch refused; a missing input withholding the valuation; noncontrolling value deducted; excess cash added only from an explicit input, with the note otherwise; preferred equity deducted or stated none; and the fiscal-year-end date labelled.
5. **Equity yield with its reference** (decisions 2, 7, 9, 16, 19, 26, 27, 33, 35 and 38). Check: every reason returned; FCF visible without a market value; a negative yield kept; the market value from price and anchored shares, with the provider capitalization compared but never used; two listed classes at their own prices, and an unlisted class with and without its conversion ratio; the noncontrolling share deducted; loss years and shares outside 0 to 1 withheld; FCF before net borrowing; the denominator date labelled; and the 4.3 attribution fixture of first-delivery item 3.
6. **Registration** (decision 11). Register the three identities as v2 methods and chain them through predecessors. Check: v2 discovery lists the three beside the labelled test-only fixture; a saved run replays from its frozen inputs to identical outputs; the v2 bundle regenerates; the 14 v1 documents stay byte-identical. Then decide the committed evidence machinery.
7. **SEC removal** (decisions 20 and 25). Apply section 9's plan. Check: a search for SEC and EDGAR references, SEC form names and accession numbers in the maintained FCF code, tests and verification files returns nothing; the 14 v1 documents stay byte-identical; the legacy v1 tests pass with the new expectations.
8. **Real placeholder case** (decision 22), after the later acquisition revision. Run one real issuer chosen by the owner, with provider lines validated against its anchor files; lines copied from the same report would make that validation circular. Check: the case validates, and an altered provider line never shows "validated".
