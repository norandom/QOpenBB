"""What a projected year must state before `issuer_annual_fcf@1` calculates its FCF.

This is a support module of `issuer_annual_fcf@1` and no method of its own. A
projected year runs through the same reading and the same arithmetic as an
actual year. Its lines are an analyst's projection, so its FCF is calculated
and never validated. This module adds the rules that only a projection has,
and returns every reason a projected year is withheld for them:

- **One assumption identity.** The identity travels three times: after the
  `@` of every line name, as the source of every row and as the version of
  the assumption set. A set under another identity, or a row with another
  source, describes another projection.
- **An owner.** The text assumption `projection_owner` names the source of
  the projection, and its author is the analyst who owns it.
- **Interest on excess cash.** The valuation adds excess cash at the valuation
  date. Projected net income that included the interest on that cash would
  count it twice, so the input states that it is excluded: the boolean
  assumption `projected_net_income_excludes_interest_on_excess_cash`, true.
  A year whose statement is missing, not true or without an author is
  withheld (decision 90). The owner and the author of a statement must each
  exist and need not be the same person (decision 93).
- **A validated start.** Year one is the projected year whose opening balances
  are dated at the last actual fiscal year end, which is the effective date of
  the assumption set. It starts only from a validated last actual year: the
  table `last_actual_year` holds that year's validation status, which must
  equal 1, and its closing net operating working capital, which must equal the
  total of year one's own opening balances. That total is the only trace of
  the history's account set: an account left out or added changes it. A
  balance moved between accounts within the same total is not seen, because
  the predecessor carries no balance per account and only the total enters FCF.
  The two figures are compared in single currency units, whatever scale each
  is stated at, and never across currencies (decision 92).
- **The predecessor rows are the snapshot's own listing's.** A predecessor row
  names a listing as its entity. The status and the closing balance of another
  listing are not this issuer's own year, whatever they agree with, so year one
  is withheld with each such row named (decision 95, which extends decision 53
  to the rows of table `last_actual_year`). The check reads every row of the
  table and comes before the two figures are read.
- **No forecast skips the start.** A projected year that opens before the
  effective date is withheld, and so is a later year that carries rows of a
  last actual year (decision 91). A year one whose set names another date
  would otherwise be calculated without its start check.

Years two to five read no predecessor and are not compared with the year
before; that continuity is the supplier's, and the valuation checks that the
five years follow each other. Net borrowing is carried for the valuation and
is no part of FCF, so a year without it keeps its FCF. Lease principal follows
the presence rule of every line that enters FCF. A table that mixes projected
with reported lines is withheld by the reading before these rules apply.

Follows section 4 of design-annual-fcf.md and the accepted input-mapping.md
("Projected lines").
"""

from datetime import timedelta
from decimal import Decimal, localcontext

from ...contracts.inputs import AssumptionSet
from ...contracts.v2.inputs import InputSnapshotV2, ObservationV2
from .annual_fcf_lines import EXACT, HOUSE_LINES, YearReading

LAST_ACTUAL_YEAR = "last_actual_year"
OWNER = "projection_owner"
EXCLUDES_INTEREST = "projected_net_income_excludes_interest_on_excess_cash"
_PROJECTION = "analyst_projection"
# The two results of the last actual year that year one reads, as predecessor rows name them.
_STATUS = "issuer_annual_fcf.validation_status"
_CLOSING = "issuer_annual_fcf.closing_operating_working_capital"
_VALIDATED = Decimal(1)
_NEEDS_VALIDATED = "Forecast year one needs a validated last actual year"
_NEEDS_CLOSING = "Forecast year one starts from the last actual year's closing net operating working capital"
_OWN_LISTING = "Forecast year one starts only from the snapshot's own last actual year"


def projection_faults(reading: YearReading, inputs: InputSnapshotV2, assumptions: AssumptionSet) -> tuple[str, ...]:
    """Every reason a projected year is withheld beyond the reading of its lines; nothing for an actual year."""
    rows = [row for table in inputs.tables if table.table_id == HOUSE_LINES for row in table.rows
            if row.value is not None]
    if not rows or any(row.capture != _PROJECTION for row in rows):
        # An actual year, or a table that mixes the two, which the reading withholds as a whole.
        return ()
    faults = _identity_faults(reading, rows, assumptions) + _statement_faults(assumptions)
    if not reading.faults:
        # Only a year that was read states the opening date and the opening balances the start rests on.
        faults += _start_faults(reading, rows, inputs, assumptions)
    return tuple(faults)


def _identity_faults(reading: YearReading, rows: list[ObservationV2], assumptions: AssumptionSet) -> list[str]:
    """Why the lines, their sources and the assumption set do not name one projection."""
    faults = []
    # Two identities among the lines, or none, are faults of the reading, which then names no identity.
    if reading.report_id is not None and reading.report_id != assumptions.version:
        faults.append(f"Projected house lines name the assumption identity '{reading.report_id}' and the assumption "
                      f"set states '{assumptions.version}'; a projection has one identity")
    for identity in sorted({row.metric_id.partition("@")[2] for row in rows}):
        strays = sorted({row.metric_id.partition("@")[0] for row in rows
                         if row.metric_id.partition("@")[2] == identity and row.source_record_id != identity})
        if identity and strays:
            faults.append(f"Projected house lines state another source than the assumption identity '{identity}' "
                          f"they name: {', '.join(strays)}")
    return faults


def _statement_faults(assumptions: AssumptionSet) -> list[str]:
    """Why the projection lacks its owner or its statement on interest on excess cash."""
    by_id = {item.assumption_id: item for item in assumptions.assumptions}
    faults = []
    owner, statement = by_id.get(OWNER), by_id.get(EXCLUDES_INTEREST)
    if owner is None:
        faults.append(f"The projection states no source or analyst owner: assumption '{OWNER}' is not supplied")
    elif owner.value_type != "text" or owner.origin != "user_supplied" or owner.author is None:
        faults.append(f"Assumption '{OWNER}' must be a text supplied by the owner of the projection as its author")
    if statement is None:
        faults.append(f"The input does not state that projected net income excludes interest on excess cash: "
                      f"assumption '{EXCLUDES_INTEREST}' is not supplied, and the valuation adds excess cash itself")
    elif statement.value is not True or statement.origin != "user_supplied" or statement.author is None:
        faults.append(f"Assumption '{EXCLUDES_INTEREST}' must be stated true by its author: projected net income "
                      "that includes interest on excess cash would count that cash twice in the valuation")
    return faults


def _start_faults(reading: YearReading, rows: list[ObservationV2], inputs: InputSnapshotV2,
                  assumptions: AssumptionSet) -> list[str]:
    """Why the year does not start from a validated last actual year, or does not follow one that does."""
    cited = set(reading.lines["net_income"].record_ids)
    start = next(row.context.period_start for row in rows if row.record_id in cited)
    ended = assumptions.effective_date
    if start is None:
        return []
    opens = start - timedelta(days=1)
    held: dict[str, list[ObservationV2]] = {}
    for table in inputs.tables:
        for row in table.rows if table.table_id == LAST_ACTUAL_YEAR else ():
            held.setdefault(row.metric_id, []).append(row)
    # No forecast skips the start check (decision 91): a year is year one, or it follows year one
    # and carries no last actual year of its own.
    if opens < ended:
        return [f"The projected year opens on {opens}, before the last actual fiscal year end {ended} that its "
                "assumption set states; a forecast starts from the last actual year or follows it"]
    if opens > ended:
        count = sum(len(found) for found in held.values())
        return [f"The projected year opens on {opens}, after the last actual fiscal year end {ended}, and table "
                f"'{LAST_ACTUAL_YEAR}' holds {count} rows; only forecast year one, which opens on that date, reads "
                "the last actual year"] if count else []
    faults = _listing_faults(held, dict(inputs.provenance.query).get("listing_id"))
    status, fault = _result_of(held, _STATUS, ended.isoformat())
    faults += [f"{_NEEDS_VALIDATED}: {fault}"] if fault else []
    if status is not None and status.value != _VALIDATED:
        year = status.context.fiscal_period
        if status.value is None:
            why = f" ({status.withheld_reason})" if status.withheld_reason else ""
            fault = f"has no value{why}"
        else:
            fault = f"is {status.value:f}, " + ("calculated, not validated" if status.value == 0 else
                                                "which reads as not validated")
        faults.append(f"{_NEEDS_VALIDATED}: the status of the last actual year {year} {fault}")
    closing, fault = _result_of(held, _CLOSING, ended.isoformat())
    if fault:
        faults.append(f"{_NEEDS_CLOSING}: {fault}")
    elif closing is not None:
        faults += _opening_faults(reading, closing)
    return faults


def _listing_faults(held: dict[str, list[ObservationV2]], listing: str | None) -> list[str]:
    """Why a row of table `last_actual_year` is not the snapshot's own listing's (decision 95).

    Every row of the table is judged, under the line year one reads or another, and each
    foreign row is named once. A snapshot that records no listing has no listing its rows
    could be of.
    """
    own = f"and not of the snapshot's own listing '{listing}'" if listing is not None else (
        "while the snapshot records no listing of its own")
    return [f"{_OWN_LISTING}: '{line}' in table '{LAST_ACTUAL_YEAR}' is a row of the listing "
            f"'{row.entity_id}' {own}: rows that agree with each other can still be another listing's"
            for line, found in sorted(held.items()) for row in found if row.entity_id != listing]


def _result_of(held: dict[str, list[ObservationV2]], line: str, ended: str) -> tuple[ObservationV2 | None, str | None]:
    """The one verified result of the last actual year under a line, or why the table does not give it."""
    found = held.get(line, [])
    if len(found) != 1:
        count = f"{len(found)} rows of" if found else "no"
        return None, f"table '{LAST_ACTUAL_YEAR}' holds {count} '{line}'"
    (row,) = found
    if row.category != "house_verified":
        # The status is the house method's own result and is never read from a provider or a typed figure.
        return None, f"'{line}' in table '{LAST_ACTUAL_YEAR}' is not a verified annual FCF result"
    stated = None if row.context.period_end is None else row.context.period_end.isoformat()
    if stated != ended:
        return None, (f"'{line}' in table '{LAST_ACTUAL_YEAR}' is of the year ending {stated} and the last actual "
                      f"fiscal year ends {ended}")
    return row, None


def _opening_faults(reading: YearReading, closing: ObservationV2) -> list[str]:
    """Why year one's opening balances are not what the last actual year closed with."""
    context, year = closing.context, closing.context.fiscal_period
    if closing.value is None:
        why = f" ({closing.withheld_reason})" if closing.withheld_reason else ""
        return [f"{_NEEDS_CLOSING}: '{_CLOSING}' of {year} has no value{why}"]
    if (context.unit, context.currency) != ("currency", reading.currency):
        return [f"{_NEEDS_CLOSING}: the figure of {year} is stated in {context.currency or context.unit} and the "
                f"projected year in {reading.currency}; figures in two currencies are not compared"]
    accounts = [line for line in reading.lines.values() if line.rule.kind == "balance" and line.record_ids]
    scale = reading.scale or 0
    with localcontext(EXACT):
        # Operating assets less operating liabilities, each balance as printed: an asset uses cash as it grows.
        opening = sum((-line.rule.effect * (line.opening or Decimal(0)) for line in accounts), Decimal(0))
        # Both figures in single currency units (decision 92): 112 million is 112,000 thousand.
        same = opening.scaleb(scale) == closing.value.scaleb(context.scale)
    if same:
        return []
    shown = ", ".join(f"{line.name} {line.opening:f}" for line in accounts)
    at, closed_at = (f" at scale {scale}", f" at scale {context.scale}") if scale != context.scale else ("", "")
    return [f"Forecast year one opens with net operating working capital of {opening:f}{at} ({shown}) and the last "
            f"actual year {year} closed with {closing.value:f}{closed_at}; the projection does not start from the "
            "account set and the balances of the history"]
