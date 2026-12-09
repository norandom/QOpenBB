"""Whether a projected year may be recalculated, restated for the reference of annual FCF.

This is a support module of the reference of `issuer_annual_fcf@1` and no
reference of its own. A projected year is added up like an actual year. Before
the reference gives any figure for it, it asks one question of its own: is
this a projection the design lets a forecast rest on? The answer is written
here from design section 4 and the accepted input mapping, as conditions that
must all hold, and imports nothing from `models/issuer/`:

- The assumption set carries the identity the lines name, and every row names
  that identity as its source.
- The set names the projection's owner in `projection_owner`, a text with an
  author.
- The set states, with an author, that projected net income excludes interest
  on excess cash (decision 90). The valuation adds excess cash, so profit that
  included its interest would count that cash twice. The author need not be
  the owner (decision 93).
- Year one continues a validated history. Year one is the year with an
  operating account whose opening balance is dated at the last actual fiscal
  year end, the effective date of the set. The table `last_actual_year` then
  holds exactly one verified status of that year with the value 1, and
  exactly one verified closing net operating working capital of that year,
  in the currency of the lines and equal, once both are at one scale, to the
  net total of year one's opening balances (decision 92). An account that the
  history did not have, or one it had that is left out, moves that total.
- Year one continues the history of the snapshot's own listing only. A
  predecessor row names a listing as its entity, so every row of the table
  `last_actual_year` must be that listing's, under the line year one reads or
  another (decision 95). The status and the closing balance of another listing
  are not this issuer's own year, whatever they agree with.
- Any other year opens after the last actual fiscal year end and brings no
  rows of a last actual year (decision 91), so that no forecast is given a
  figure without its start having been checked.

A year that fails a condition has no reference figure (decision 67), so a
method that showed its FCF could not be verified. Years two to five read no
predecessor. Agreement here means "verified"; a projected year is never
"validated", because it has no report to tie to.

Follows sections 4 and 7 of design-annual-fcf.md and the accepted
input-mapping.md ("Projected lines").
"""

from collections.abc import Mapping
from decimal import Decimal

from ...contracts.inputs import Assumption, AssumptionSet, InputSnapshot
from ...contracts.v2.inputs import ObservationV2

_PREDECESSORS = "last_actual_year"
_STATUS, _CLOSING = "issuer_annual_fcf.validation_status", "issuer_annual_fcf.closing_operating_working_capital"
_OWNER, _NO_INTEREST = "projection_owner", "projected_net_income_excludes_interest_on_excess_cash"


def projection_stands(inputs: InputSnapshot, assumptions: AssumptionSet, identity: str,
                      rows: Mapping[str, list[ObservationV2]], opening_working_capital: Decimal) -> bool:
    """Whether the projected year read under `identity` may be given a reference figure.

    `rows` are the year's supplied rows by house line, and `opening_working_capital`
    is the net total of its opening operating balances, assets less liabilities.
    """
    supplied = [row for group in rows.values() for row in group]
    stated = {item.assumption_id: item for item in assumptions.assumptions}
    one_identity = assumptions.version == identity and all(row.source_record_id == identity for row in supplied)
    owned = _authored(stated.get(_OWNER)) and stated[_OWNER].value_type == "text"
    excludes_interest = _authored(stated.get(_NO_INTEREST)) and stated[_NO_INTEREST].value is True
    if not (one_identity and owned and excludes_interest):
        return False
    # The earlier of an account's two balance dates is its opening date.
    opened = {min(row.observation_date for row in group) for group in rows.values()
              if group[0].context.basis == "balance"}
    held = [row for table in inputs.tables if table.table_id == _PREDECESSORS for row in table.rows]
    last_actual_year_end = assumptions.effective_date
    if last_actual_year_end not in opened:
        # Not year one (decision 91): the year must follow the last actual year and bring none of its own.
        return all(day > last_actual_year_end for day in opened) and not held
    listing = dict(inputs.provenance.query).get("listing_id")
    if listing is None or {row.entity_id for row in held} - {listing}:
        # The history year one continues is another listing's, or the snapshot names none (decision 95).
        return False
    measure = supplied[0].context
    status = _of_last_actual_year(held, _STATUS, assumptions)
    closing = _of_last_actual_year(held, _CLOSING, assumptions)
    if status is None or closing is None or closing.value is None or status.value != 1:
        return False
    if (closing.context.unit, closing.context.currency) != (measure.unit, measure.currency):
        return False
    # One amount can be stated at two scales (decision 92): the closing figure is restated at the
    # scale of the lines before the two are compared, exactly.
    return closing.value.scaleb(closing.context.scale - measure.scale) == opening_working_capital


def _authored(item: Assumption | None) -> bool:
    """Whether an owner stated the assumption: supplied by a user, who is its author."""
    return item is not None and item.origin == "user_supplied" and item.author is not None


def _of_last_actual_year(held: list[ObservationV2], line: str, assumptions: AssumptionSet) -> ObservationV2 | None:
    """The single verified result of the last actual year under a line; none when there is not exactly one."""
    found = [row for row in held if row.metric_id == line]
    if len(found) != 1:
        return None
    (row,) = found
    of_that_year = row.context.period_end == assumptions.effective_date
    return row if row.category == "house_verified" and of_that_year else None
