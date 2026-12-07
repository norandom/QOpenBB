"""Independent recalculation of annual FCF and its report checks for `issuer_annual_fcf@1`.

This module will own the reference that the method must agree with before a
year's FCF counts as verified. It takes a different route from the method: the
change of each operating working-capital account and each named movement is a
separate cash effect, where the method differences the working-capital totals.
The report checks are recomputed from the anchor figures. Sums must match
exactly at Decimal precision, and a mismatch withholds verification.

The reference imports nothing from `models/issuer/`, so a changed method
expression cannot be verified against itself. Agreement here means "verified";
whether the year ties to the issuer's reports is the separate "validated"
status.

Follows section 7 of design-annual-fcf.md.
"""
