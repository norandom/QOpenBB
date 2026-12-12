# Annual cash flow, equity yield and valuation

QOpenBB derives annual free cash flow from continuing profit and signed statement lines. Use the resulting annual cash flow with dated market evidence for an equity yield, or with five explicitly supplied projection years for an equity valuation. These methods share the same annual FCF basis.

| Method | Question | Inputs |
| --- | --- | --- |
| `issuer_annual_fcf@1` | How much cash did continuing operations generate after interest, gross capex and lease principal? | One actual or analyst-projected fiscal year |
| `issuer_equity_fcf_yield@1` | What share of the dated equity market value did the latest completed fiscal year's FCF represent? | A validated annual year and eligible closing prices and share counts |
| `issuer_fcf_valuation@1` | What are five projected years and the cash flows beyond them worth to the parent's shareholders? | Five verified annual projections and explicit valuation assumptions |

The installed compatibility factor `issuer_fcf_yield@1` has its own operating-cash-flow and capex inputs, acceptance evidence and saved outputs. Cite the exact method ID and version for the number shown. See `docs/modeling-contract.md` in the QOpenBB checkout.

## Annual free cash flow

1. **Fix the fiscal year and evidence.** Record the issuer, listing, currency, scale, period start and end, report version and publication cutoff. Show the last three completed fiscal years available at cutoff for the historical analysis. Use one supplied report that presents the year's flows and both balances for each included operating account. The method prefers the latest complete version. A later report with all required lines but unstated absences can withhold the year. Keep alternate versions visible as comparisons. Retain the original value, sign, provider field or report page, and the mapped house line. A sourced zero is a value. A line eligible for a stated absence needs evidence for the explicit zero treatment. Missing, null and aggregated provider fields leave the affected line unresolved.
2. **Start from consolidated profit from continuing operations.** It includes profit attributable to noncontrolling interests and carries interest and tax. Show discontinued operations separately and use continuing operations for the other lines and balances. Keep current tax expense in profit. Add the signed deferred tax expense or benefit to remove the deferred component. Exclude income tax balances from operating working capital. Use current tax expense and cash taxes paid to reconcile reported operating cash flow.
3. **Add signed non-cash adjustments.** Use separate depreciation and amortization lines for owned PP&E, intangibles and eligible right-of-use assets. Add the equity-settled award charge and the non-cash charge for cash-settled awards separately. Add each sourced non-current impairment and other named non-cash item. An expense reversal or benefit reduces this sum. Keep working-capital write-downs in the balance movement and show them separately when available.
4. **Deduct the normalized increase in operating working capital.** At opening and closing, sum trade receivables, inventory and prepayments, then subtract trade payables, operating accruals and current contract liabilities. Read each opening and closing balance on the same perimeter and report basis. Deduct from the closing-minus-opening change the signed non-cash changes from acquisitions, disposals, translation and reclassification. A positive remaining increase uses cash. Subtract it in the cash flow bridge.
5. **Account for cash payments.** Add the signed cash paid for cash-settled awards to obtain derived operating cash flow. Add the signed gross PP&E purchases, gross intangible purchases and eligible lease principal to obtain FCF. Show asset-sale proceeds, acquisitions and business disposals separately. Net borrowing belongs to the valuation bridge. FCF after stock-compensation cost deducts the equity-settled charge only, since the cash settlement is already included.
6. **Reconcile and record the result.** Compare every supplied line with its independent report anchor. Check derived operating cash flow against the issuer's reported operating cash flow after the named presentation adjustments. Retain the residual and rounding tolerance at consistent scale. A complete calculation can retain a value with validation status 0 if an anchor is missing or a tie fails. Status 1 requires the original annual report anchors and both tie codes, with each code either pass (0) or within rounding (1). Arithmetic verification separately compares the production result with an independent calculation. Unreadable or missing required inputs withhold the affected calculation. A negative FCF and a verified zero FCF are valid outputs.

### Signs, tax and lease classifications

| Entry | House sign and treatment |
| --- | --- |
| Opening and closing operating balances | Both asset and liability balances are positive. Subtract liabilities when computing net operating working capital. |
| Non-cash charges and reversals | Add the signed amount. A positive expense increases the bridge and a permitted negative credit reduces it. |
| Non-cash working-capital movements | Positive when the movement increases net operating working capital. Subtract the signed movement from the balance-sheet change. |
| Cash payments | Negative for awards paid, gross capex and lease principal. Add these signed flows once. |
| Interest and deferred or current tax | Keep interest and current tax expense in FCF under both IFRS and US GAAP. Add signed deferred tax only. Bridge the issuer's interest, tax and dividend presentation when checking operating cash flow. |
| IFRS 16 and US GAAP finance leases | Add the eligible right-of-use depreciation and include the signed principal payment. Keep lease interest in the starting profit. |
| US GAAP operating leases | Keep operating lease expense in net income. Use no right-of-use add-back or additional principal deduction for those leases. |

Keep the raw source sign and basis visible even when the presentation uses a different convention. For example, a cash statement that prints gross purchases as `−35` contributes `+ (−35)` in the bridge. If source documentation establishes that a provider reports the same outflow as a positive magnitude of `35`, record that mapping to the signed house flow before adding it. Establish the economic basis from the source before applying a transformation.

### Worked annual example

Use the synthetic FY2025 example in millions of one currency. Closing operating working capital is `125 + 72 − 85 = 112`. Opening operating working capital is `118 + 70 − 80 = 108`. The disclosed non-cash movements sum to zero, so the increase is `112 − 108 = 4`.

| Bridge step | Substitution | Result |
| --- | --- | ---: |
| Profit and separate non-cash adjustments | `60 + 26 + 5 + 3 + 5 + 1 + 1` | 101 |
| Deduct the working-capital increase and add awards paid | `101 − 4 + 0` | 97 |
| Add signed PP&E purchases, intangible purchases and lease principal | `97 + (−35) + (−5) + (−3)` | 54 |
| Economic view after the equity-settled stock-compensation cost | `54 − 5` | 49 |

The first row adds PP&E depreciation, intangible amortization, right-of-use depreciation, the equity-settled charge, deferred tax and a named non-cash equipment disposal loss. The example supplies the remaining eligible absences. Reported operating cash flow is 99. Reported less derived, after removing the finance cost add-back and current tax expense and reversing the signed taxes paid, yields `99 − 97 − 4 − 22 − (−24) + 0 = 0`. The final zero term is investing dividends received. These presentation adjustments only enter the reconciliation.

## Equity FCF yield

1. **Select the cash-flow period.** Use the latest completed eligible fiscal year of the listing as of the market observation date. Read verified predecessor rows for FCF, consolidated continuing profit, profit attributable to noncontrolling interests and the validation code. Show the fiscal year, market observation date and information cutoff. Keep a withheld latest year visible.
2. **Allocate FCF to the parent.** Multiply consolidated FCF after interest and before borrowing by `(net income − noncontrolling profit) / net income`. Net income must be positive and noncontrolling profit must be within zero and net income. Withhold an undefined share and retain the annual consolidated result where available.
3. **Build equity market value.** Take shares outstanding per class from the latest eligible issuer report. Multiply each listed class by its own close on the observation date. Price an unlisted class using its documented ratio into a named listed class and that listed class's close. Sum all eligible class values in the FCF currency. Compare a provider market capitalization only as a cross-check.
4. **Divide and check.** Divide parent FCF by the positive equity market value. Keep the denominator date, share-count report, class coverage and currency visible. Withhold on an unvalidated or incomplete year, incompatible currency, an undefined parent share, an unavailable or nonpositive denominator, or missing class evidence. Disclose all applicable reasons. Use the signed yield and show a verified negative value or zero when supported.

In the same example, parent FCF is `54 × (60 − 3) / 60 = 51.3` million. A close of 7.60 in the same currency and 100 million anchored shares give a market value of `7.60 × 100 = 760` million. The yield is `51.3 / 760 = 6.75%`. A provider capitalization of 765 million produces a comparison of `765 − 760 = +5` million. A real point-in-time yield also needs publication evidence that the cash-flow inputs and share count were available by the market decision cutoff.

## Five-year equity valuation

1. **Supply an owned scenario.** The calculation accepts projected house lines rather than generating a forecast from actuals. Label the owner, assumption version and valuation date. Supply five consecutive years, starting immediately after the last actual fiscal year end. Year one requires a validated last actual year and an opening operating working-capital amount that equals the verified closing amount. The supplier owns the opening-to-closing links for later years. Supply an explicit statement that projected profit excludes interest on excess cash.
2. **Build annual FCF for each year.** Source drivers for sales, margins, receivables, inventory and payables, capital investment, depreciation, leases, taxes and financing from the analyst's scenario. Reconcile the projected statements and retain their assumptions. Run the signed annual method on each year's supplied lines and keep its status distinct from a historical report tie.
3. **Calculate the five equity cash flows.** For each year, add net borrowing to FCF after interest. Use positive proceeds and negative repayments, excluding lease liabilities. Treat the year's equity cash flow as fully paid out and discount it from the end of that year at the cost of equity. The valuation uses the annual FCF before the stock-compensation cost adjustment, so it leaves dilution outside the estimate.
4. **Build year six and terminal value.** Grow year five's continuing profit, D&A, named non-cash items and signed payments for cash-settled awards, gross capex and lease principal by `1 + g`. Deduct `g × year-five closing operating working capital`. Add terminal net borrowing. For debt held flat, terminal borrowing is zero. For debt growing at `g`, apply `g` to debt at the valuation date plus the five years of signed net borrowing. For this growing-debt policy the year-five closing debt must be nonnegative. Require positive cost of equity and `g` above −100% and below the cost of equity before dividing year-six equity cash flow by that rate spread.
5. **Discount and bridge the claims.** Present the sum of the five discounted cash flows and the separately discounted terminal value. Add excess cash only with a supplied amount and rationale. Deduct the stated value of noncontrolling interests and the preferred claim if present. Require an explicit preferred value or statement of absence. Report the resulting parent equity value as of the last actual year end. Keep the inputs and the independent reverse-discount check visible.

### Worked valuation example

The synthetic projection starts at `112` million of validated closing operating working capital. Year one ends at `117` with no named non-cash balance movements. Its FCF is `63 + 36 + 5 + 1 − (117 − 112) + (−42) + (−3) = 55`. The fifth year uses the same calculation with opening and closing operating working capital of `134` and `140`. Its FCF is `77 + 43 + 7 + 1 − (140 − 134) + (−51) + (−3) = 68`. The example's absences are explicit.

| Projected year | 1 | 2 | 3 | 4 | 5 |
| --- | ---: | ---: | ---: | ---: | ---: |
| FCF | 55 | 58 | 61 | 63 | 68 |
| Net borrowing | 0 | +10 | 0 | −10 | 0 |
| Equity cash flow | 55 | 68 | 61 | 53 | 68 |

At 9% cost of equity and 2% terminal growth, year five ends with debt of `100 + 10 − 10 = 100`. The chosen leverage policy gives terminal net borrowing of `2`. Year six is `(77 + 43 + 7 + 1 − 51 − 3) × 1.02 − 0.02 × 140 + 2 = 74.68`. Terminal value is `74.68 / (0.09 − 0.02) = 1,066.86` million at the end of year five, or `693.38` million discounted to the valuation date. The explicit-year present value is `236.54` million. Parent equity is `236.54 + 693.38 + 30 − 20 = 939.92` million at display precision, with stated excess cash of 30, noncontrolling interests of 20 and no preferred equity. The independent check discounts in reverse from the terminal value through the five annual flows.

Run the examples from the checkout root to review the inputs and independently check the calculations.

```bash
pipeline/.venv/bin/python -m doctest .kiro/specs/equity-analysis-storybook/annual-fcf-net-income-example.md
```

## SAP evidence and withholding

The frozen SAP SE review uses SAP.DE on XETRA, IFRS, and FY2023 through FY2025 in EUR millions. The December 11, 2026 close was acquired retrospectively in the December 12 capture. The dashboard compares FMP fields against SAP's Integrated Reports, shows the signed differences and keeps the reports and model checks reachable. Eight of 27 comparisons differ in the reviewed capture.

- **Deferred tax.** In FY2025, the provider amount of 2,944 matches total tax expense. The report's deferred tax benefit is −54, giving `2,944 − (−54) = +2,998`, equal to current tax expense. Using total tax as the add-back would remove current tax incorrectly. [FY2025 income taxes](https://www.sap.com/docs/download/investors/2025/sap-2025-integrated-report.pdf#page=247)
- **Equity-settled awards.** The provider amount matches both award classes in these years. The report's FY2025 equity-settled amount of 1,331 is the eligible add-back for that line. Adding cash-settled expense to the provider total would count it twice. The expense also cannot establish cash paid. [FY2025 share-based payments](https://www.sap.com/docs/download/investors/2025/sap-2025-integrated-report.pdf#page=232)
- **Trade receivables and acquisitions.** The FY2025 receivables comparison has a scope difference of EUR 885 million. The FY2023 acquisition difference of EUR −91 million matches a separately reported derivative outflow, with the provider's grouping unresolved. [FY2025 receivables](https://www.sap.com/docs/download/investors/2025/sap-2025-integrated-report.pdf#page=227) · [FY2023 cash flows](https://www.sap.com/docs/download/investors/2023/sap-2023-integrated-report.pdf#page=157)
- **Interest presentation.** FY2025's report reclassifies interest. In the original FY2024 comparison, `5,220 − 563 − (−550) = 5,207` ties to the revised comparative. The signed lines and rounding residual establish the presentation bridge. Annual FCF requires its own house-line and report checks. [FY2024 cash flows](https://www.sap.com/docs/download/investors/2024/sap-2024-integrated-report.pdf#page=238) · [FY2025 revised comparatives](https://www.sap.com/docs/download/investors/2025/sap-2025-integrated-report.pdf#page=215)

SAP's three annual FCF results remain withheld. The reviewed disclosures combine cash purchases of tangible and intangible assets. A supported cash split, owned-asset depreciation and the relevant award cash flows remain open. Asset additions measure an accounting movement and cannot establish the cash spending split. The FY2025 equity yield is withheld with the annual numerator. The snapshot leaves the SAP forecast and terminal value unsupported. The example rates and other scenario inputs above are synthetic. The checkout records the source pages and replay in `.kiro/specs/equity-analysis-storybook/sap-review.md`.

Keep the three methods and their verification outcomes visible when reviewing adoption. The calculation core and chained valuation have verification on supplied synthetic statements. A complete real-issuer forecast, a supported historical yield series and eligible peer benchmarks have separate evidence requirements. See the owning specification's `requirements.md`, `input-mapping.md` and `acceptance-calculation-core.md` in `.kiro/specs/equity-analysis-storybook/`.

## US GAAP evidence and withholding

Microsoft reports fiscal years ending June 30. The review compares FY2024 through FY2026 with the cash flow tables in the [2024](https://www.microsoft.com/investor/reports/ar24/#cash-flows-statements), [2025](https://www.microsoft.com/investor/reports/ar25/#cash-flows-statements) and [2026](https://www.microsoft.com/investor/reports/ar26/#cash-flows-statements) annual reports. Use each year’s originally published column. Microsoft’s FY2026 cash flow statement recasts depreciation, amortization and other for FY2025 to 29,433 from 34,153 and for FY2024 to 20,958 from 22,287 in USD millions. The web sections supply direct evidence for the displayed comparisons. They do not provide the page numbers required by the annual model's report loader.

Meta reports fiscal years ending December 31. The review uses the twelve-month columns of its unaudited full-year results for [2023](https://s21.q4cdn.com/399680738/files/doc_financials/2023/q4/Meta-12-31-2023-Exhibit-99-1-FINAL.pdf#page=8), [2024](https://s21.q4cdn.com/399680738/files/doc_financials/2024/q4/Meta-12-31-2024-Exhibit-99-1-FINAL.pdf#page=7) and [2025](https://s21.q4cdn.com/399680738/files/doc_financials/2025/q4/Meta-12-31-2025-Exhibit-99-1-FINAL.pdf#page=7). These releases supply display comparisons only.

Each US dashboard compares seven reported totals in USD millions each year. Even exact matches leave the annual model without independent report anchors, the split of depreciation by asset class, and separate cash expenditure on intangible assets. Both issuers' annual FCF remains withheld. The provider field for deferred income taxes matched the signed adjustments in these US examples. SAP's mismatch does not establish a general rule for IFRS or US GAAP.
