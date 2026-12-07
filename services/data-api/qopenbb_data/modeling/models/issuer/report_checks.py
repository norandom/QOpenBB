"""Checks of a fiscal year against the issuer's own reports, part of `issuer_annual_fcf@1`.

This module will own the validation half of the annual FCF method. Each
supplied statement line is compared with its anchor, a figure typed from the
issuer's report with report and page. Derived operating cash flow, with the
finance cost, dividends and tax items the report names, is compared with
reported operating cash flow; that cross-statement check shows whether the
working-capital account set and the named movements are complete.

A residual is judged in the rounding unit of the anchor file: within one unit
it passes, within half a unit per rounded figure it is within rounding, and
anything larger fails. A year is "validated" only when its annual anchors are
supplied and every check holds; otherwise it stays "calculated, not validated"
with FCF and residual visible, and no plug line closes the gap. "Validated"
says the year ties to the reports. It does not say the arithmetic was
independently recalculated, which is what "verified" means.

Follows section 3 of design-annual-fcf.md.
"""
