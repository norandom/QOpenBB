# First-slice factor requirements

An analyst comparing commodity and technology proxies needs to distinguish relative price performance, risk and the real-yield environment. Company FCF yield supplies a separate valuation drill-down. The modeling service owns calculations. The story App owns subject controls, charts and conclusions.

### 1. ETF price factors

1. When 64 consecutive trading-session closes are available for a selected proxy, the service shall report momentum as the ending split-adjusted close divided by the starting close minus one, expressed as a percentage.
2. Given the same 64 closes ordered by session, the service shall calculate 63 daily simple returns and report their sample standard deviation (divisor 62) multiplied by the square root of 252, expressed as annualized percentage volatility.
3. If a required session close is missing, the service shall return insufficient history for that proxy. A window spanning a gap between verified history segments fails this check.
4. When reporting either factor, the service shall identify the proxy, trading calendar, window endpoints, observation count and price-return basis, including the exclusion of dividends.

### 2. Real-yield regime

1. When DFII10 observations exist for the comparison session and the session 63 trading sessions earlier, the service shall classify the later value minus the earlier value as rising for a positive difference, falling for a negative difference and flat for zero.
2. If either endpoint lacks an observation available as of the evaluation time, the service shall report insufficient data and identify the missing endpoint. An interior gap alone shall not invalidate the endpoint comparison.
3. When reporting a classification, the service shall identify the trading calendar, FRED series, two observation dates, yield levels in percent and change in percentage points.

### 3. Company free cash flow yield

**Reopened for method review, 2026-12-06.** The starting income-statement line and signed adjustments require owner confirmation before implementation. The existing v1 factor and its saved runs document the earlier method. **Owner confirmation, 2026-12-06:** annual FCF starts from profit from continuing operations, adds back depreciation, amortization and named non-cash items, deducts the increase in operating working capital, and deducts gross capital spending and lease principal paid (indirect method). Interest stays in the starting line, so the figure is cash flow after financing costs and before net borrowing. Net borrowing enters only the valuation, which discounts FCF plus net borrowing at the cost of equity; a WACC bridge is outside this revision. [Design with the owner's decisions](../equity-analysis-storybook/design-annual-fcf.md)

1. Given the selected issuer’s annual model, the service shall use the FCF derived from earnings and signed adjustments for the fiscal year selected for yield. The underlying valuation covers the last three completed fiscal years, five annual forecasts and terminal value at the end of forecast year five. [Issuer FCF requirements](../equity-analysis-storybook/requirements.md#4-model-annual-fcf-and-interpret-yield) The analyst shall be able to inspect each source line, sign, period, intermediate amount and resulting FCF without supplying a market value.
2. When calculating a yield, the service shall identify the cash-flow period used as the numerator and the corresponding valuation denominator at the observation date. An equity yield requires cash flow attributable to equity and issuer equity market value. Firm cash flow requires enterprise value for a firm yield. Report the yield as 100 times period cash flow divided by the eligible denominator. Withhold a yield when the cash-flow basis and denominator cannot be matched.
3. Given a positive eligible denominator, the service shall preserve a negative or zero cash flow in the resulting yield.
4. If the annual cash-flow period is incomplete, point-in-time availability is uncertain, currencies cannot be reconciled or the denominator is missing or nonpositive, the service shall withhold the affected yield and identify the failed check.
5. The result shall identify the issuer, cash-flow basis, numerator components, corresponding denominator, currency, dates, sources and as-of basis.

### 4. Evidence and interpretation

1. When comparing two proxies, the service shall report their observation windows and check states beside the results. If either proxy lacks a valid result, the comparison shall identify which input prevents a conclusion.
2. When evaluating subsequent performance by regime, the service shall use only signals available before the evaluated return and disclose the evaluation period, sample count, universe and coverage limits.
3. When presenting timing diagnostics, the service shall disclose the outcome horizon, benchmark, hit-rate denominator, average winner and absolute average loser used for the slugging ratio, drawdown basis, and in-sample or out-of-sample status. If a ratio has no valid denominator, the service shall report it as undefined.
4. Before a model result is accepted, an independent recalculation shall verify the value and check state against the same dated inputs, including missing-history and boundary cases.

The [discovery brief](brief.md) retains later factor candidates. The [input checkpoint](../../../docs/provider-coverage.md#cross-asset-and-macro-inputs-checkpoint-2026-11-18) records the scope of verified provider history. Historical company market value and the publication dates of issuers' own reports require evidence before a historical FCF yield is accepted.
