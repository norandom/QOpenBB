---
name: qopenbb-financial-modeling
description: Build or review the financial analysis behind a QOpenBB banker deliverable. Use for earnings variances, cash conversion, EBITDA adjustments, ratios and valuation assumptions, with source rows, calculation traces and independent numerical checks. Use alongside qopenbb-dashboard when the result will be presented in Workspace.
---

Apply [global financial dashboard steering](../../../.kiro/steering/financial-dashboards.md) across the provider, calculation, API and display. Start with the decision and the comparison. Identify the issuer and listing, fiscal period, as-of date, currency, scale and evidence available at that date. Classify the work as building a model, analyzing results, advising on a method or reviewing a calculation. Select the applicable [house methods](references/house-methods.md). Read the audit and verification sections for every derived financial measure.

1. Collect the minimum source observations. Record each field, date, provider or filing locator and the original value. Identify estimates, reported facts and analyst assumptions separately. Preserve source precision and signs.
2. Choose a method. Use signed discovery and the versioned modeling service for registered factors. Its saved outputs carry the run ID, output ID, trace and verification status. For a reported-versus-estimated comparison, pass the selected source row to the modeling service. Retain both operands, the returned signed difference, the independent check and the row identity. Describe any proposed method outside installed discovery as a specification until its calculation path exists. [Model API and saved-output contract](../../../docs/modeling-contract.md)
3. Verify the calculation independently in Python from the original inputs. State the formula and substitution, reconcile using the appropriate accounting identity or benchmark, and retain the tolerance. Withhold a dependent result on missing inputs, incompatible periods or unresolved differences. Record the reason beside the source figures.
4. Hand the verified observation rows and one bounded conclusion to the dashboard author. Each row needs the issuer, period or announcement date, measure, exact value and unit, evidence locator, operands or saved output identity, and check status. Reuse the existing response or saved-run schema. The analyst receives one earnings review, valuation or cash-flow analysis with the figures and evidence together. [Workspace presentation skill](../qopenbb-dashboard/SKILL.md)

## Exercise the handoff

For an earnings review, use `issuer_earnings_variance@1` to compare actuals with the FMP estimate for the same announcement. On Microsoft's July 30, 2025 release, EPS of 3.65 against 3.37 gives +0.28 per share. Revenue of 76,441,000,000 against 73,926,767,276 gives +2,514,232,724 in source monetary units. The row does not establish currency, scale or when the estimate was published. Give the presentation skill one row per metric and report event. Carry every unavailable operand through the handoff. Keep filing and transcript references with their actual issuer and period.

## Analyze annual FCF, yield and valuation

Use the [annual cash-flow method](../../../docs/annual-cash-flow.md) as the shared, analyst-facing contract. Start with three completed fiscal years available at cutoff. For each year, bind the flow and stock rows to one eligible report and show the signed bridge from consolidated continuing profit to `issuer_annual_fcf@1`. Record the original source sign and any house mapping. Use the report's accounting basis when treating deferred tax, lease payments and share awards. Require independent source anchors and keep the calculated amount, report validation status and withholding reason distinct. A provider aggregate, asset additions or a missing component cannot establish signed gross cash spent by asset class.

Use `issuer_equity_fcf_yield@1` for the latest completed fiscal year, the proportional parent share and the market value built from dated closes and anchored share counts. Withhold yield when that year is unvalidated. Never substitute an older validated year. Parent FCF may remain available separately. Use `issuer_fcf_valuation@1` only with five verified annual projections and explicit, owned assumptions. Check the validated year-one opening bridge, net borrowing, year-six cash flow, cost of equity, terminal growth and claim adjustments. The method evaluates supplied projections. The analyst owns the drivers, projected statements and continuity. Leave the conclusion withheld when evidence or assumptions do not support it. [Current method requirements](../../../.kiro/specs/equity-analysis-storybook/requirements.md#4-model-annual-fcf-and-interpret-yield)

For each conclusion, hand the dashboard author the exact method version, output identity, status, assumptions, units, effective dates, source citations and the independent check at source precision. For a frozen view, preserve the snapshot identity and the identity of the method document displayed with it. Review SAP for an example where source comparisons and presentation checks remain available with annual FCF and yield withheld. The synthetic example carries a supported forecast and valuation with its own inputs and provenance. [SAP evidence review](../../../.kiro/specs/equity-analysis-storybook/sap-review.md) · [Executable synthetic example](../../../.kiro/specs/equity-analysis-storybook/annual-fcf-net-income-example.md)

For compatibility testing of the installed `issuer_fcf_yield@1` factor, replay its retained examples with the command below. Its verification covers a supplied operating cash flow and capex pair. The annual valuation has its own acceptance criteria.

```bash
PYTHONPATH=services/data-api pipeline/.venv/bin/python -m pytest -q -n0 tests/factors/test_real_fmp_fcf_acceptance.py
```

[Captured input and expected result](../../../verification/financial-real-inputs/README.md)
