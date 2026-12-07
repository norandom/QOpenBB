"""Independent recalculation of the equity value for `issuer_fcf_valuation@1`.

This module will own the reference that the valuation must agree with before
its figures count as verified. The method takes the closed-form present value
of each year and of the terminal value; the reference rolls the value back
from the terminal value one year at a time, adding each year's cash flow to
equity and discounting once at the cost of equity. Both routes give the same
equity value only if the discounting and the terminal value are consistent.

Divisions are compared within the tolerance the method descriptor declares,
and a mismatch withholds verification. The reference imports nothing from
`models/issuer/`.

Follows section 7 of design-annual-fcf.md.
"""
