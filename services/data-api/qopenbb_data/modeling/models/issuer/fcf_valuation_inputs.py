"""Reading of the inputs of `issuer_fcf_valuation@1`: five projected years and the stated assumptions.

A support module of the valuation method and no method of its own. It reads the
five tables `annual_fcf_year_1` to `annual_fcf_year_5`, each holding the verified
`issuer_annual_fcf@1` results of one projected year as predecessor rows, and the
assumptions the analyst states: cost of equity, terminal growth, leverage
policy, debt at the valuation date, the claims deducted from the equity value
and the currency and scale of those amounts. It returns either a complete
reading or every reason the valuation cannot be read, never only the first.

The reading is strict because a valuation adds figures of five different
years. Each table must hold exactly one year, with every line the valuation
reads, as verified annual FCF results. The five years must follow each other
without a gap, the first starting the day after the valuation date, which is
the effective date of the assumption set and the last actual fiscal year end.
Every row must be of the snapshot's own listing (decision 72): a predecessor
row names a listing, and rows that agree with each other can still be another
listing's years. All rows must share one currency and scale, and the monetary
assumptions must state that same currency and scale, because an assumption
carries none of its own. FCF must carry the basis tag `after_interest`: only a
cash flow after interest is discounted at the cost of equity.

No assumption has a built-in default. A rate must be a ratio supplied by its
owner: the cost of equity above zero, so that discounting is defined, and
terminal growth above -1, since a business cannot shrink by more than all of
itself in a year (decision 65). A monetary amount is stated zero or positive,
and preferred equity is stated once, as an amount or as none. Debt at the
valuation date is read only when the leverage policy lets debt grow with
terminal growth; held flat, the terminal year borrows nothing and the debt
figure is neither needed nor used.

Rows keep the statement sign of the annual FCF outputs: a payment and a
repayment are negative. Nothing is flipped here.

Follows section 5 of design-annual-fcf.md and the valuation section of the
accepted input-mapping.md.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from ...contracts.common import Scalar
from ...contracts.inputs import Assumption, AssumptionSet
from ...contracts.v2.inputs import InputSnapshotV2, ObservationV2

YEAR_TABLES = tuple(f"annual_fcf_year_{number}" for number in range(1, 6))
_PARENT = "issuer_annual_fcf."
# The lines of year five that recur in year six, each in statement sign: profit, the charges
# added back, and the negative payments for cash-settled awards, capex and lease principal.
RECURRING = (
    "net_income", "da_ppe", "da_intangibles", "da_right_of_use", "noncash_stock_compensation",
    "noncash_stock_compensation_cash_settled", "noncash_deferred_tax", "noncash_impairment",
    "noncash_other_named_items", "stock_compensation_cash_paid", "capex_ppe", "capex_intangibles", "lease_principal",
)
CLOSING_OWC, FCF, NET_BORROWING = "closing_operating_working_capital", "fcf", "net_borrowing"
LINES = (*RECURRING, CLOSING_OWC, FCF, NET_BORROWING)
# The basis tag of FCF after interest, the cash flow that pairs with the cost of equity.
AFTER_INTEREST = "after_interest"
COST_OF_EQUITY, GROWTH, POLICY = "cost_of_equity", "terminal_growth", "leverage_policy"
DEBT, NCI_VALUE, EXCESS_CASH = "debt_at_valuation_date", "noncontrolling_interest_value", "excess_cash"
PREFERRED, PREFERRED_NONE = "preferred_equity", "preferred_equity_none"
CURRENCY, SCALE = "valuation_currency", "valuation_scale"
GROWS, FLAT = "debt_grows_with_terminal_growth", "debt_held_flat"
RATES = (COST_OF_EQUITY, GROWTH)
_AMOUNTS = (DEBT, NCI_VALUE, EXCESS_CASH, PREFERRED)
# Absent, excess cash adds nothing and preferred equity is stated as none instead.
_MAY_BE_ABSENT = (EXCESS_CASH, PREFERRED)


@dataclass(frozen=True)
class ProjectedYear:
    """One projected year as its table states it: each line's row, and the fiscal year of its FCF."""

    number: int
    table_id: str
    rows: dict[str, ObservationV2]
    values: dict[str, Decimal]  # by line, in statement sign
    label: str | None
    start: date
    end: date


@dataclass(frozen=True)
class Reading:
    """What the valuation was given. With `faults`, nothing else in it may be used."""

    years: tuple[ProjectedYear, ...]
    stated: dict[str, Decimal]  # the rates and the monetary amounts that enter, by assumption
    policy: str
    excess_cash_basis: str
    currency: str
    scale: int
    valuation_date: date
    faults: tuple[str, ...]


def read_valuation(inputs: InputSnapshotV2, assumptions: AssumptionSet) -> Reading:
    """Read the five projected years and the stated inputs, or every reason they cannot be read."""
    faults: list[str] = []
    by_id = {item.assumption_id: item for item in assumptions.assumptions}
    policy = _supplied(by_id, POLICY, "text", faults)
    if policy is not None and policy not in (GROWS, FLAT):
        faults.append(f"Leverage policy '{policy}' is unknown: it is '{GROWS}' or '{FLAT}'")
    stated = _rates_and_amounts(by_id, policy == GROWS, faults)
    currency = _supplied(by_id, CURRENCY, "text", faults)
    scale = _supplied(by_id, SCALE, "integer", faults)
    tables = {table.table_id: table.rows for table in inputs.tables}
    faults += _listing_faults(tables, dict(inputs.provenance.query).get("listing_id"))
    read = [_year(number, table_id, tables.get(table_id, ()), faults) for number, table_id in enumerate(YEAR_TABLES, 1)]
    years = tuple(year for year in read if year is not None)
    if len(years) == len(YEAR_TABLES):
        faults += _sequence_faults(years, assumptions.effective_date)
        faults += _measure_faults(years, currency, scale)
    basis = by_id[EXCESS_CASH].rationale if EXCESS_CASH in stated else ""
    return Reading(years, stated, str(policy), basis, str(currency), scale if isinstance(scale, int) else 0,
                   assumptions.effective_date, tuple(faults))


def _supplied(by_id: dict[str, Assumption], name: str, kind: str, faults: list[str],
              required: bool = True) -> Scalar | None:
    """The value an owner states for one input; a missing or unusable one is named in `faults`."""
    item = by_id.get(name)
    if item is None:
        if required:
            faults.append(f"Assumption '{name}' is not supplied, and the valuation has no built-in default for it")
        return None
    if item.origin != "user_supplied" or item.value_type != kind:
        article = "an" if kind == "integer" else "a"
        faults.append(f"Assumption '{name}' must be {article} {kind} value supplied by its owner")
        return None
    return item.value


def _rates_and_amounts(by_id: dict[str, Assumption], debt_grows: bool, faults: list[str]) -> dict[str, Decimal]:
    """The rates and monetary amounts that enter the valuation, each checked for what it must be."""
    stated: dict[str, Decimal] = {}
    for name in (*RATES, *_AMOUNTS):
        if name == DEBT and not debt_grows:
            # Held flat, debt borrows nothing in the terminal year, so its amount does not enter.
            continue
        value = _supplied(by_id, name, "decimal", faults, required=name not in _MAY_BE_ABSENT)
        if isinstance(value, Decimal):
            stated[name] = value
    for name in RATES:
        if name in stated and by_id[name].unit != "ratio":
            faults.append(f"Assumption '{name}' must be stated as a ratio, such as 0.09 for nine percent")
    for name in _AMOUNTS:
        if stated.get(name, Decimal(0)) < 0:
            faults.append(f"Assumption '{name}' is negative ({stated[name]:f}); "
                          "a monetary amount is stated zero or positive")
    if stated.get(COST_OF_EQUITY, Decimal(1)) <= 0:
        faults.append(f"The cost of equity ('{COST_OF_EQUITY}') must be positive and is {stated[COST_OF_EQUITY]:f}")
    if stated.get(GROWTH, Decimal(0)) <= -1:
        faults.append(f"The terminal growth ('{GROWTH}') must be above -1, minus 100 percent, "
                      f"and is {stated[GROWTH]:f}")
    stated_none = _supplied(by_id, PREFERRED_NONE, "boolean", faults, required=False)
    if (PREFERRED in by_id) == (PREFERRED_NONE in by_id) or stated_none is False:
        faults.append(f"Preferred equity must be stated once: as its amount in '{PREFERRED}', "
                      f"or as none by '{PREFERRED_NONE}' with the value true")
    return stated


def _year(number: int, table_id: str, rows: tuple[ObservationV2, ...], faults: list[str]) -> ProjectedYear | None:
    """One projected year from its table, or none with the reasons added to `faults`."""
    if not rows:
        faults.append(f"Projected year {number} is not supplied: table '{table_id}' holds no annual FCF result")
        return None
    found: dict[str, list[ObservationV2]] = {}
    known = len(faults)
    for row in rows:
        line = row.metric_id.removeprefix(_PARENT)
        if not row.metric_id.startswith(_PARENT) or line not in LINES:
            faults.append(f"Table '{table_id}' holds '{row.metric_id}', which the valuation does not read")
        elif row.category != "house_verified":
            # FCF is calculated by the house method and never read from a provider or a typed figure.
            faults.append(f"Row '{row.metric_id}' of projected year {number} is not a verified annual FCF result")
        else:
            found.setdefault(line, []).append(row)
    for line in LINES:
        held = found.get(line, [])
        if len(held) > 1:
            faults.append(f"Table '{table_id}' holds {len(held)} rows of '{line}' where one projected year is expected")
        elif not held:
            faults.append(f"Projected year {number} supplies no '{line}', so the valuation is withheld")
        elif held[0].value is None:
            why = f": {held[0].withheld_reason}" if held[0].withheld_reason else ""
            faults.append(f"Line '{line}' of projected year {number} is withheld{why}")
    if len(faults) > known:
        return None
    chosen = {line: found[line][0] for line in LINES}
    fault = _period_fault(number, chosen)
    period = chosen[FCF].context
    if fault is not None or period.period_start is None or period.period_end is None:
        faults.append(fault or f"FCF of projected year {number} states no fiscal period")
        return None
    values = {line: row.value for line, row in chosen.items() if row.value is not None}
    return ProjectedYear(number, table_id, chosen, values, period.fiscal_period, period.period_start, period.period_end)


def _period_fault(number: int, rows: dict[str, ObservationV2]) -> str | None:
    """Why the rows are not one fiscal year whose FCF pairs with the cost of equity; none when they are."""
    period = rows[FCF].context
    for line, row in rows.items():
        context, stock = row.context, line == CLOSING_OWC
        same_year = (context.fiscal_period, context.period_end) == (period.fiscal_period, period.period_end)
        if context.quantity != ("stock" if stock else "flow") or not same_year or (
                not stock and context.period_start != period.period_start):
            kind = "the balance at the end" if stock else "a flow"
            return (f"Line '{line}' of projected year {number} is not {kind} of the fiscal period "
                    f"{period.fiscal_period} ({period.period_start} to {period.period_end}) its FCF states")
    if period.basis != AFTER_INTEREST:
        return (f"FCF of projected year {number} has the basis '{period.basis}'; only a cash flow after "
                "interest is discounted at the cost of equity, and no other pairing of basis and rate is accepted")
    return None


def _sequence_faults(years: tuple[ProjectedYear, ...], valuation_date: date) -> list[str]:
    """Each year must start the day after the one before ends, and year one the day after the valuation date."""
    faults = []
    before, ended = "the valuation date", valuation_date
    for year in years:
        if year.start != ended + timedelta(days=1):
            faults.append(f"Projected year {year.number} ({year.label}) starts on {year.start} "
                          f"and not on the day after {before}, {ended}")
        before, ended = f"the end of projected year {year.number}", year.end
    return faults


def _listing_faults(tables: dict[str, tuple[ObservationV2, ...]], listing: str | None) -> list[str]:
    """Why a year table holds rows that are not the snapshot's own listing (decision 72).

    The check comes before the years are read, so a row of another listing is named
    also in a year that is withheld for another reason. A snapshot that records no
    listing has no listing its rows could be of.
    """
    found = sorted({row.entity_id for name in YEAR_TABLES for row in tables.get(name, ()) if row.entity_id != listing})
    if not found:
        return []
    foreign = " and ".join(f"listing '{name}'" for name in found)
    own = (f"and not to the snapshot's own listing '{listing}'" if listing is not None
           else "while the snapshot records no listing of its own")
    return [f"Rows of the projected years belong to {foreign} {own}: rows that agree with each other can still be "
            "another listing's, so no figure is valued from them"]


def _measure_faults(years: tuple[ProjectedYear, ...], currency: Scalar | None, scale: Scalar | None) -> list[str]:
    """Amounts of five years are added, so every row and the monetary assumptions share one measure."""
    rows = [row for year in years for row in year.rows.values()]
    faults = []
    measures = sorted({(row.context.unit, row.context.currency, row.context.scale) for row in rows}, key=str)
    shown = ", ".join(f"{money} at scale {power}" if unit == "currency" else f"unit '{unit}'"
                      for unit, money, power in measures)
    if len(measures) > 1 or measures[0][0] != "currency":
        faults.append(f"The projected years are not stated in one currency and scale: {shown}")
    elif currency is not None and scale is not None and measures[0][1:] != (currency, scale):
        faults.append(f"The monetary assumptions are stated in {currency} at scale {scale} "
                      f"and the projected years in {shown}")
    return faults
