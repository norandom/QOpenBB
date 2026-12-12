# Live annual statements and the FMP cash flow check

Use this check to reconcile the selected listing's provider figures. The analyst determines the business explanation for a discrepancy, selects independent reports and supplies forecast assumptions.

## Trace the inputs

1. Select the exchange listing by ticker or company name. A live selection requests FMP profile, annual income, balance sheet and cash flow data through QOpenBB. Each statement request asks for five annual rows. The display uses up to three most recent distinct completed period ends across the available responses.
2. Check the listing, date and reporting currency for each cell. Display divides the reported amount by 1,000,000 for millions or 1,000,000,000 for billions. The chart and table use the same scale and retain the reporting currency. Source amounts and the provider check stay in original units. Selecting a line and period reveals its original decimal amount and API field. The source link requests current data and may reflect a later revision.
3. Treat missing observations separately from zero. Do not compare unlike currencies or assume the trading currency is the reporting currency. A provider request can succeed when a field or an entire period is missing.

## Verify the provider calculation

For each common period and reporting currency, read these cash flow fields in original currency units.

- Operating cash flow comes from operating_cash_flow.
- Signed capital expenditure comes from capital_expenditure. A cash outflow is negative.
- Reported provider free cash flow comes from free_cash_flow.

Reconstructed FCF = operating cash flow + signed capital expenditure

Residual = reported FMP free cash flow − reconstructed FCF

The service uses decimal arithmetic. The browser independently scales the exact decimal strings to integers and checks both amounts and the residual before display. A match requires a zero residual before rounding. A difference preserves the provider values. Missing operands, inconsistent currency or positive capital expenditure prevent this check. A mismatch between the browser and the service blocks the view.

## Assess the house method separately

The registered issuer_annual_fcf@1 method requires an established accounting basis and listing. The live path reuses the captured statements for eligible listings and shows the returned decision and run fingerprints. The live request supplies no independent annual report anchors. Reconciliation of the provider metric alone cannot validate a house result or establish future cash flows.

See docs/annual-cash-flow.md for the house method, annual report requirements, equity yield and valuation. Document estimates and analyst judgments separately from observations.
