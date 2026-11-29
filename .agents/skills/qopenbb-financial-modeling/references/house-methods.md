# House financial modeling notes

Selected passages copied from the owner’s corporate-finance skill v1.3.1 at commit `88b9528692ea4a96b3d65775dbf86cab3f62555c`. Each source link identifies the original note and its attribution. Apply the QOpenBB conventions below when a shorthand formula admits more than one interpretation.

## Auditability and math rigor

[Original note](https://github.com/norandom/Skills/blob/88b9528692ea4a96b3d65775dbf86cab3f62555c/corporate-finance/references/auditability-and-math-rigor.md)

### Non-negotiable rule

No numeric result may be stated as a fact unless it has a visible trace and a Python verification check:

| Trace field | Required content |
|---|---|
| Source | source document, workbook sheet/cell, user input, or explicitly labeled assumption |
| Formula | formula written in plain text and, for XLSX, as the cell formula |
| Inputs | source cells or named assumptions used by the formula |
| Substitution | the formula with actual input values inserted |
| Step-by-step calculation | arithmetic sequence from substitution to result, with intermediate values when useful |
| Result | calculated output |
| Units | currency, scale, period, percentage, days, or multiple |
| Check | tie-out, reasonableness check, sensitivity, or validation status |
| Python verification | independently recalculated Python result and comparison to the initial result |
| Mismatch status | match, resolved mismatch, or open item with the value withheld/downgraded |

If any field is missing, do **not** present the value as a concluded result. Label it as an assumption, estimate, placeholder, or open item. Never show a number without trace. Never skip the step-by-step calculation for material outputs.

### Python verification pass

After the initial pass, independently recalculate every material output in Python using the same inputs. The Python pass is a check against the initial artifact, not a replacement for the visible finance trace.

Minimum process:

1. Extract the source inputs used by the initial pass.
2. Recreate each formula in Python with named variables.
3. Print or record the Python result next to the initial result.
4. Compare using an explicit tolerance only when rounding, percentages, or currency display require it.
5. For any mismatch, check source values, signs, scale, units, period alignment, formula logic, and rounding.
6. Correct the initial artifact or mark the value as an open item. Do not present an unresolved mismatch as fact.

The final output must include either the Python verification result for each material number or a statement that the number is withheld/downgraded because verification is incomplete.

## EBITDA

[Original note](https://github.com/norandom/Skills/blob/88b9528692ea4a96b3d65775dbf86cab3f62555c/corporate-finance/references/ebitda.md)

### Two ways to calculate

- **Bottom-up:** Net Income + Interest + Taxes + Depreciation + Amortization.
- **Top-down:** Revenue − COGS − Operating expenses (before D&A). Equivalent to EBIT + D&A.

### Adjusted EBITDA (M&A / due diligence)

Normalizations: add back excess owner compensation, stock-based comp, one-off GAAP items, and restate related-party transfer pricing to arm's length. **Caveat:** management-adjusted EBITDA can flatter results — assess each add-back critically.

## Ratios and financial analysis

[Original note](https://github.com/norandom/Skills/blob/88b9528692ea4a96b3d65775dbf86cab3f62555c/corporate-finance/references/ratios-and-analysis.md)

### Horizontal (trend) analysis

Absolute change and % change across periods or against budget. Identifies improving vs deteriorating trends — revenue growth rate, salary growth rate, actual vs budget. Used for growth analysis and forecasting.

### The 6-step ratio workflow

1. Gather data (balance sheet + P&L). 2. Understand the ratio. 3. Apply the formula. 4. Interpret. 5. Comparative read (vs last period / budget / competitors). 6. Risk assessment and action plan.

Based on personal notes from Bojan Radojicic / bojanfin.com materials, including KPI and analysis materials; not an original-source excerpt.

## Cash flow and working capital

[Original note](https://github.com/norandom/Skills/blob/88b9528692ea4a96b3d65775dbf86cab3f62555c/corporate-finance/references/cash-flow-working-capital.md)

### Working capital

Two formulas, two purposes:

1. **Liquidity view:** NWC = Current Assets − Current Liabilities.
2. **Cash-planning view:** NWC = CA (excl. cash) − CL (excl. financial debt).

Components and projection drivers:

| Component | Projection |
|---|---|
| Accounts Receivable | AR = DSO × Revenue / 365 |
| Inventory | Inv = DIO × COGS / 365 |
| Accounts Payable | AP = DPO × COGS / 365 |

Direction of cash: a rise in CA (AR, Inventory) **ties up** cash (negative CF); a rise in AP **releases** cash (positive CF).

**Cash Conversion Cycle:** CCC = DIO + DSO − DPO. For cash sensitivities, supply the period length, relevant sales, costs or purchases and starting balances.

## The three-statement model

[Original note](https://github.com/norandom/Skills/blob/88b9528692ea4a96b3d65775dbf86cab3f62555c/corporate-finance/references/three-statement-model.md)

### Statement linkages with QOpenBB reconciliation requirements

1. **Cash** on the Balance Sheet is linked from the **Cash Flow Statement** (Cash end).
2. Model retained earnings from opening retained earnings, income, distributions and applicable adjustments. Roll forward total equity separately, including share issues, repurchases, other comprehensive income and other reported movements.
3. **Other current assets/liabilities** are projected as a share of total assets / driven by their working-capital ratio.

QOpenBB check: independently compute assets less liabilities less total equity in every period. A nonzero residual beyond the documented tolerance is a failed check. Reconcile cash and each equity component back to its reported movement schedule.

## Valuation: DCF, WACC, and method choice

[Original note](https://github.com/norandom/Skills/blob/88b9528692ea4a96b3d65775dbf86cab3f62555c/corporate-finance/references/valuation-dcf-wacc.md)

### Why FCFF (and when FCFE)

**FCFF** = cash to **both** equity and debt holders, unlevered, values the whole enterprise independent of capital structure → discount at **WACC**. **FCFE** = levered, equity-only → discount at **cost of equity** (more common for financial-sector firms).

FCFF = EBIT − cash taxes + non-cash add-backs − increase in NWC − CAPEX.

Equivalent NOPAT form: FCFF = EBIT × (1 − tax rate) + D&A − increase in NWC − CAPEX. Use a positive **increase in NWC** as a cash outflow; if NWC decreases, the subtraction becomes a cash inflow.

## QOpenBB application conventions

Reconcile EBITDA from reported operating income and eligible D&A. For the net-income route, bridge taxes, interest and nonoperating items explicitly. Show every proposed adjustment separately with its rationale. For working capital, define the included accounts and the sign of the change. Use the reported classification for interest and dividends and disclose any normalized mapping.

For a ratio, identify numerator, denominator, currency, period and whether a balance is average or closing. For a valuation, pair the cash-flow definition with its discount rate, require terminal growth below the discount rate and reconcile the signed enterprise-to-equity bridge. Source examples provide illustrations. The recorded bridge discrepancy and other method qualifications are documented in the [house-standard review](../../../../.kiro/specs/analyst-workspace/house-modeling-reflection.md#method-ambiguities-to-resolve-before-encoding-the-standard).

For an earnings release comparison, subtract the same row’s estimate from actual at source precision. A reported zero is eligible. A missing operand withholds the difference. EPS and revenue carry different units. Report dates identify announcements, and require separate evidence to identify fiscal periods. Call a value consensus only when the source establishes that definition.
