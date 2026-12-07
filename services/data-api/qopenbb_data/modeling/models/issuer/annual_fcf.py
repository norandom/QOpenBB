"""Annual free cash flow of an issuer from house statement lines: `issuer_annual_fcf@1`.

This module will own the method that calculates one fiscal year's FCF by the
indirect method, for an actual or a projected year of continuing operations.
It starts from consolidated profit, adds back depreciation, amortization and
each named non-cash item, deducts the increase in operating working capital net
of named non-cash movements and the cash paid to settle stock compensation,
and then deducts gross capital spending and lease principal paid. FCF is
calculated from the supplied lines and is never read from a provider field.

The result is consolidated and after interest, so it is the figure both the
equity yield and the valuation build on. Net borrowing is carried as supplied
for the valuation and never enters FCF. A missing required line, a
contradicting sign or mixed currencies withhold the year; negative FCF and a
genuine zero are results.

Follows section 2 of design-annual-fcf.md for actual years and section 4 for
projected years. The report checks of the same method identity live in
`report_checks.py`; the independent recalculation lives in
`verification/issuer/annual_fcf_reference.py`.
"""
