"""Equity value from five projected years and a terminal value: `issuer_fcf_valuation@1`.

This module will own the valuation method. It reads the five projected years
of `issuer_annual_fcf@1` as verified predecessor outputs, adds each year's net
borrowing to obtain the cash flow to equity, and discounts it at the cost of
equity from the last completed fiscal year end. FCF is already after interest,
so discounting it at WACC would count the cost of debt twice; a cash-flow basis
and a rate that do not match are refused.

The terminal value is a perpetual-growth value of the year-six cash flow and is
withheld when growth is not below the cost of equity. The equity value adds
excess cash only from an explicit input and deducts the value of noncontrolling
interests and any preferred equity. The cost of equity, growth, leverage policy
and claims have no built-in default: while one is missing the valuation is
withheld and FCF still shows.

Follows section 5 of design-annual-fcf.md. The independent recalculation lives
in `verification/issuer/fcf_valuation_reference.py`.
"""
