---
name: qopenbb-financial-modeling
description: Build or review the financial analysis behind a QOpenBB banker deliverable. Use for earnings variances, cash conversion, EBITDA adjustments, ratios and valuation assumptions, with source rows, calculation traces and independent numerical checks. Use alongside qopenbb-dashboard when the result will be presented in Workspace.
---

Start with the decision and the comparison. Identify the issuer and listing, fiscal period, as-of date, currency, scale and evidence available at that date. Classify the work as building a model, analyzing results, advising on a method or reviewing a calculation. Select the applicable [house methods](references/house-methods.md). Read the audit and verification sections for every derived financial measure.

1. Collect the minimum source observations. Record each field, date, provider or filing locator and the original value. Identify estimates, reported facts and analyst assumptions separately. Preserve source precision and signs.
2. Choose a method. Use signed discovery and the versioned modeling service for registered factors. Its saved outputs carry the run ID, output ID, trace and verification status. For a reported-versus-estimated comparison, pass the selected source row to the modeling service. Retain both operands, the returned signed difference, the independent check and the row identity. Describe any proposed method outside installed discovery as a specification until its calculation path exists. [Model API and saved-output contract](../../../docs/modeling-contract.md)
3. Verify the calculation independently in Python from the original inputs. State the formula and substitution, reconcile using the appropriate accounting identity or benchmark, and retain the tolerance. Withhold a dependent result on missing inputs, incompatible periods or unresolved differences. Record the reason beside the source figures.
4. Hand the verified observation rows and one bounded conclusion to the dashboard author. Each row needs the issuer, period or announcement date, measure, exact value and unit, evidence locator, operands or saved output identity, and check status. Reuse the existing response or saved-run schema. The analyst receives one earnings review, valuation or cash-flow analysis with the figures and evidence together. [Workspace presentation skill](../qopenbb-dashboard/SKILL.md)

## Exercise the handoff

For an earnings review, use `issuer_earnings_variance@1` to compare actuals with the FMP estimate for the same announcement. On Microsoft's July 30, 2025 release, EPS of 3.65 against 3.37 gives +0.28 per share. Revenue of 76,441,000,000 against 73,926,767,276 gives +2,514,232,724 in source monetary units. The row does not establish currency, scale or when the estimate was published. Give the presentation skill one row per metric and report event. Carry every unavailable operand through the handoff. Keep filing and transcript references with their actual issuer and period.

For a registered model, follow the SAP.DE cash-flow-yield example. The retained request has operating cash flow of EUR 9,156m and a signed capex outflow of EUR 739m for FY2025. The numerator is EUR 8,417m. Dividing by the November 26, 2026 equity value of EUR 222,345,903,252 gives 3.7855431% before display rounding. Preserve those different dates in the title or table. Use the saved result and its trace to present the figure. Run the independent Decimal check and signed listener replay from the checkout:

```bash
PYTHONPATH=services/data-api pipeline/.venv/bin/python -m pytest -q -n0 tests/factors/test_real_fmp_fcf_acceptance.py
```

[Captured input and expected result](../../../verification/financial-real-inputs/README.md)
