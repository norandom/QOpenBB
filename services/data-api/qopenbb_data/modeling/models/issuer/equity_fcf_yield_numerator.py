"""Reading of the numerator of `issuer_equity_fcf_yield@1`: the annual FCF results of one fiscal year.

A support module of the yield method and no method of its own. It reads table
`annual_fcf`, which holds results of `issuer_annual_fcf@1` as predecessor rows:
FCF before stock-compensation cost, after interest and before net borrowing,
consolidated net income, the profit attributable to noncontrolling interests
and the validation status of the year. FCF is calculated by the house method
and arrives as its result; no provider figure is read here.

The rows belong to the snapshot's own listing, not to the issuer. A row of
another listing is not read and withholds the numerator, because rows that
agree with each other can still be another company's (decisions 53 and 72).

The fiscal year is taken from each row's `fiscal_period` and `period_end`,
never from its observation date: a projected year's row is dated at the cutoff.
The year read is the latest completed fiscal year in the table. A period is
complete when its label begins with `FY` and it ends on or before the
observation date; no day count is used, so a 52-week year is a full year
(decision 51). Later projected years and interim periods are passed over. When
the table holds no completed year, the latest period is read and reported as
"period incomplete", so that every other reason it has is returned with it. An
older year never stands in for the latest one when that one is withheld.

Parent FCF needs the parent share: net income less the profit attributable to
noncontrolling interests, over net income. With net income zero or negative the
share is undefined (decision 16); with the noncontrolling profit below zero or
above net income it lies outside 0 to 1 (decision 33). Either way the numerator
is withheld and consolidated FCF stays visible in its own method's result. The
share is judged from net income and the noncontrolling profit alone: a fault of
the FCF row or a withheld noncontrolling profit does not hide a loss year. The
currency the FCF row states is handed on even when that row is withheld, so
that it can be compared with the prices that can value a class (decision 88).

Every comparison is exact. A figure is brought to single units without
rounding, and the loss year and both bounds of the range are judged by
comparing net income with the noncontrolling profit, never through a rounded
quotient.

The validation status is kept apart from the numerator. The year is validated
only when its status row exists and equals 1; zero, null, any other value and a
missing row read as "calculated, not validated", and the status is never
inferred from other rows. A year that is not validated has its yield withheld,
and its parent FCF stays shown.

Follows section 6 of design-annual-fcf.md and the accepted input-mapping.md.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Context, Decimal

from ...contracts.v2.inputs import InputSnapshotV2, ObservationV2
from .equity_fcf_yield_inputs import ANNUAL_FCF, DIFFER

_PARENT = "issuer_annual_fcf."
FCF, NET_INCOME, NCI, STATUS = "fcf", "net_income", "net_income_nci", "validation_status"
AMOUNTS = (FCF, NET_INCOME, NCI)
_LINES = (*AMOUNTS, STATUS)
# The basis tag of FCF after interest, the cash flow that belongs to the shareholders.
AFTER_INTEREST = "after_interest"
# The words of design section 6 for why a yield is withheld; each reason starts with one.
FCF_WITHHELD, NOT_VALIDATED, INCOMPLETE = "FCF withheld", "year not validated", "period incomplete"
NCI_UNDEFINED, NCI_OUTSIDE = "noncontrolling share undefined", "noncontrolling share outside 0 to 1"
# A figure has up to 38 significant digits, and a shift of scale adds none; the rest is room.
_EXACT = Context(prec=200)
Period = tuple[date, str]  # period end and fiscal period label
Held = dict[str, list[ObservationV2]]  # the rows of one period by line


@dataclass(frozen=True)
class Numerator:
    """What the numerator was given. With `reasons`, no figure may be built from `rows`."""

    label: str | None  # the fiscal period read; none when no period could be chosen
    rows: dict[str, ObservationV2]  # FCF, net income and the noncontrolling profit of the period, where usable
    reasons: tuple[str, ...]  # why parent FCF and the parent share cannot be stated
    not_validated: str | None  # why the yield is withheld although parent FCF stays shown
    # The currency the period's one FCF row states, also when that row is withheld and so not kept in
    # `rows`: it is compared with every price that can value a class, whatever else withholds the yield
    # (decision 88).
    currency: str | None

    def single(self, line: str) -> Decimal:
        """A line in single currency units, so that lines stated at different scales can be divided."""
        return _single(self.rows[line])


def _single(row: ObservationV2) -> Decimal:
    # Called only for a row that states a value: a withheld line is never kept for the arithmetic.
    # The shift is exact whatever decimal context is active: at the default 28 digits it would round a
    # longer figure, and net income would then compare equal to a noncontrolling profit just above it.
    return row.value.scaleb(row.context.scale, _EXACT)


def read_numerator(inputs: InputSnapshotV2) -> Numerator:
    """Read the latest completed fiscal year's results, or every reason parent FCF cannot be built."""
    observed = inputs.cutoff.observation_date
    listing = dict(inputs.provenance.query).get("listing_id")
    rows = next((table.rows for table in inputs.tables if table.table_id == ANNUAL_FCF), ())
    reasons: list[str] = []
    periods = _periods(rows, listing, reasons)
    chosen = _period_read(periods, observed, reasons)
    if chosen is None:
        if not periods:
            reasons.append(f"{FCF_WITHHELD}: table '{ANNUAL_FCF}' holds no annual FCF result that is read")
        # A missing status row reads as not validated, like a status of zero.
        return Numerator(None, {}, tuple(reasons), f"{NOT_VALIDATED}: table '{ANNUAL_FCF}' supplies no "
                         "validation status of a fiscal year that is read", None)
    ended, label = chosen
    held = periods[chosen]
    usable = _amounts(label, held, reasons)
    reasons += _measure_faults(label, usable)
    # The share is judged from net income and the noncontrolling profit alone, so that a fault of FCF
    # or a withheld line hides neither a loss year nor a share outside 0 to 1.
    reasons += _share_faults(label, usable.get(NET_INCOME), usable.get(NCI))
    reasons += _incomplete(label, ended, observed)
    stated = [row.context.currency for row in held.get(FCF, [])]
    currency = str(stated[0]) if len(stated) == 1 and stated[0] is not None else None
    return Numerator(label, usable, tuple(reasons), _status_reason(label, held.get(STATUS, [])), currency)


def _periods(rows: tuple[ObservationV2, ...], listing: str | None, reasons: list[str]) -> dict[Period, Held]:
    """The readable rows by fiscal period and line; every other row is named in `reasons`.

    The rows are read by line and period end, so the order of the reasons does not depend on the
    record IDs, which are hashes that cover the listing.
    """
    periods: dict[Period, Held] = {}
    foreign: dict[str, int] = {}
    for row in sorted(rows, key=lambda row: (row.metric_id, row.context.period_end or date.min, row.record_id)):
        line, context = row.metric_id.removeprefix(_PARENT), row.context
        if row.entity_id != listing:
            foreign[row.entity_id] = foreign.get(row.entity_id, 0) + 1
        elif not row.metric_id.startswith(_PARENT) or line not in _LINES:
            reasons.append(f"Table '{ANNUAL_FCF}' holds '{row.metric_id}', which the yield does not read")
        elif row.category != "house_verified":
            # FCF is calculated by the house method and never read from a provider or a typed figure.
            reasons.append(f"Row '{row.metric_id}' of table '{ANNUAL_FCF}' is not a result of the annual FCF method")
        elif context.fiscal_period is None or context.period_end is None:
            reasons.append(f"Row '{row.metric_id}' of table '{ANNUAL_FCF}' states no fiscal period with its "
                           "period end, so its fiscal year is unknown")
        else:
            periods.setdefault((context.period_end, context.fiscal_period), {}).setdefault(line, []).append(row)
    if foreign:
        named = ", ".join(f"{name} ({count} rows)" for name, count in sorted(foreign.items()))
        reasons.append(f"Annual FCF results of a listing other than the snapshot's own, {listing}, "
                       f"are not read: {named}")
    return periods


def _complete(period: Period, observed: date) -> bool:
    """A full fiscal year by its label that has ended on the observation date; no day count is used."""
    ended, label = period
    return label.startswith("FY") and ended <= observed


def _period_read(periods: dict[Period, Held], observed: date, reasons: list[str]) -> Period | None:
    """The latest completed fiscal year; without one, the latest period, which is then reported incomplete."""
    ordered = sorted(period for period in periods if _complete(period, observed)) or sorted(periods)
    if len(ordered) > 1 and ordered[-1][0] == ordered[-2][0]:
        reasons.append(f"Table '{ANNUAL_FCF}' holds the fiscal periods '{ordered[-2][1]}' and '{ordered[-1][1]}', "
                       f"which both end on {ordered[-1][0]}, and neither is later than the other")
        return None
    return ordered[-1] if ordered else None


def _incomplete(label: str, ended: date, observed: date) -> list[str]:
    said = []
    if ended > observed:
        said.append(f"fiscal period '{label}' ends on {ended}, after the observation date {observed}")
    if not label.startswith("FY"):
        said.append(f"fiscal period '{label}' is not a full fiscal year by its label, which does not begin with FY")
    return [f"{INCOMPLETE}: {' and '.join(said)}"] if said else []


def _amounts(label: str, held: Held, reasons: list[str]) -> dict[str, ObservationV2]:
    """The row of each amount of the period that states a value; a line without one is named in `reasons`."""
    usable: dict[str, ObservationV2] = {}
    withheld: dict[str, list[str]] = {}
    for line in AMOUNTS:
        found = held.get(line, [])
        if len(found) > 1:
            reasons.append(f"Table '{ANNUAL_FCF}' holds {len(found)} rows of '{line}' for {label} "
                           "where one result is expected")
        elif not found:
            reasons.append(f"{FCF_WITHHELD}: table '{ANNUAL_FCF}' supplies no '{line}' for {label}")
        elif found[0].value is None:
            withheld.setdefault(found[0].withheld_reason or "no reason is stated", []).append(f"'{line}'")
        else:
            usable[line] = found[0]
    # One reason of the parent is stated once, with every line it withholds.
    reasons += [f"{FCF_WITHHELD}: the annual FCF method withholds {', '.join(lines)} of {label}: {why}"
                for why, lines in withheld.items()]
    return usable


def _measure_faults(label: str, rows: dict[str, ObservationV2]) -> list[str]:
    """Why the amounts are not flows of one fiscal year in one currency, with FCF after interest."""
    faults = []
    # The interval of the year is that of FCF, or of the first line read when FCF is withheld.
    start = next((row.context.period_start for row in rows.values()), None)
    for line, row in rows.items():
        context = row.context
        if (context.unit, context.quantity, context.period_start) != ("currency", "flow", start) or (
                context.currency is None):
            faults.append(f"Line '{line}' of {label} is not an amount in a currency over the fiscal year "
                          f"from {start} that the results of {label} cover")
    currencies = sorted({str(row.context.currency) for row in rows.values() if row.context.currency is not None})
    if len(currencies) > 1:
        faults.append(f"{DIFFER}: the annual FCF results of {label} are stated in {', '.join(currencies)}, "
                      "so no share of one is taken of another")
    if FCF in rows and rows[FCF].context.basis != AFTER_INTEREST:
        # A cash flow before interest belongs to lenders as well and pairs with enterprise value only.
        faults.append(f"FCF of {label} has the basis '{rows[FCF].context.basis}'; the equity yield divides only a "
                      "cash flow after interest by the equity market value")
    return faults


def _flow(row: ObservationV2 | None) -> bool:
    """Whether a line states an amount in a currency over a period, so that its sign and size can be judged."""
    return row is not None and (row.context.unit, row.context.quantity) == ("currency", "flow") and (
        row.context.currency is not None)


def _share_faults(label: str, income: ObservationV2 | None, minority: ObservationV2 | None) -> list[str]:
    """Why no share of FCF can be given to the parent's shareholders; none when the share is within 0 to 1.

    A loss year is judged from net income alone (decision 16). The range needs both lines as amounts
    of one currency over one interval; otherwise the fault already returned says why nothing is compared.
    """
    if income is None or not _flow(income):
        return []
    net_income = _single(income)
    stated = f"{income.value:f} {income.context.currency} at scale {income.context.scale}"
    if net_income <= 0:
        return [f"{NCI_UNDEFINED}: net income of {label} is {stated}, zero or negative, "
                "and a proportional share needs positive profit"]
    if minority is None or not _flow(minority) or (minority.context.currency, minority.context.period_start) != (
            income.context.currency, income.context.period_start):
        return []
    attributable = _single(minority)
    if not 0 <= attributable <= net_income:
        return [f"{NCI_OUTSIDE}: the profit attributable to noncontrolling interests of {label} is "
                f"{minority.value:f} at scale {minority.context.scale} beside net income of {stated}"]
    return []


def _status_reason(label: str, found: list[ObservationV2]) -> str | None:
    """Why the year is "calculated, not validated"; none only when its status row exists and equals 1."""
    if len(found) == 1:
        row = found[0]
        if row.value == 1 and (row.context.unit, row.context.scale) == ("code", 0):
            return None
        if row.value is None:
            detail = f"the validation status of {label} is null: {row.withheld_reason or 'no reason is stated'}"
        else:
            detail = (f"the validation status of {label} is {row.value:f} in unit '{row.context.unit}' at scale "
                      f"{row.context.scale}, and only the code 1 reads as validated")
    elif found:
        detail = f"table '{ANNUAL_FCF}' holds {len(found)} validation status rows for {label} where one is expected"
    else:
        detail = f"table '{ANNUAL_FCF}' supplies no '{STATUS}' for {label}"
    return f"{NOT_VALIDATED}: {detail}; the year is calculated and not validated against the annual report"
