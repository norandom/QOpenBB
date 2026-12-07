"""Equity FCF yield on an observation date: `issuer_equity_fcf_yield@1`.

This module will own the yield method: 100 times the parent's share of annual
FCF, divided by the equity market value on the observation date. The numerator
is the FCF of `issuer_annual_fcf@1` before stock-compensation cost, after
interest and before net borrowing, scaled by the share of consolidated profit
that belongs to the parent's shareholders. It is an equity cash flow and is
never paired with enterprise value.

The market value is the closing price times the shares outstanding anchored
from the issuer's latest report, per share class. A provider's market
capitalization is compared with it and never enters the yield. The yield is
withheld with every applicable reason, for example a year that is not
validated or an undefined noncontrolling share, while FCF stays visible.
Negative and zero FCF give negative and zero yields.

This identity is separate from the legacy factor `issuer_fcf_yield@1`, which
keeps its own method and acceptance history.

Follows section 6 of design-annual-fcf.md. The independent recalculation lives
in `verification/issuer/equity_fcf_yield_reference.py`.
"""
