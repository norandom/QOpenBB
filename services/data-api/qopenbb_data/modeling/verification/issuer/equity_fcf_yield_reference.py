"""Independent recalculation of the equity FCF yield for `issuer_equity_fcf_yield@1`.

This module will own the reference that the yield must agree with before it
counts as verified. It recomputes the market value, the parent share and the
division from the annual FCF predecessor, the closing price and the anchored
share count, and it derives every withholding reason itself, so a yield the
method should have withheld cannot pass as a number.

The division is compared within the tolerance the method descriptor declares,
and a mismatch withholds verification. The reference imports nothing from
`models/issuer/`.

Follows section 7 of design-annual-fcf.md.
"""
