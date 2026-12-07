"""The supplied house lines of one year, read for `issuer_annual_fcf@1`.

This module is the input half of the annual FCF method: it reads the year's
`house_lines` table into lines the arithmetic can add. It is a support module
of `issuer_annual_fcf@1` and no method of its own.

Every row keeps the sign the issuer's statements print (decision 42), so a
payment is negative and an expense is a positive charge. `LINE_RULES` is the
single statement of how each line's sign is read, which sign it can
legitimately have, whether the year must supply it and what one printed unit
does to cash. `read_year` converts each line once to that cash effect and
never corrects a sign or a declared kind.

A year that cannot be read truthfully is withheld with the line named: a
one-direction line with the other sign, a row of another kind, rows that
differ in currency or scale, a required line or group without a value, a line
that is neither supplied nor stated absent (zero is a statement, not a
default), a line both supplied and stated absent, an unknown name, a provider
lump of other non-cash items, a year that mixes projected with reported
lines, and rows of more than one issuer. Lines shown beside FCF and net
borrowing never withhold FCF, except through the year's currency and scale;
one of them that cannot be read is recorded apart, so that only its own output
stays empty. A statement of absence counts only for a line that needs a row or
a statement.

All figures of a year come from one report. This reading takes a table that
holds exactly one report and withholds any other, without choosing.

Follows section 2 of design-annual-fcf.md and the accepted input-mapping.md.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from ...contracts.inputs import AssumptionSet
from ...contracts.v2.inputs import InputSnapshotV2, ObservationV2

HOUSE_LINES = "house_lines"
# The aggregate output of the other named non-cash items and the statement that a report has
# none. As the name of an input row it is the provider's lump "other non-cash items".
OTHER_NAMED_ITEMS = "noncash_other_named_items"
_STATED_ABSENT = "stated_absent."
# Presence of a line in a year (decision 44). Zero is a statement, not a default.
VALUE = "a value, always"
STATED = "a row or a stated absence"
ACTUAL_STATED = "a row or a stated absence in an actual year"
SHOWN = "shown only, may be absent"
PROJECTED = "a row in a projected year, never in FCF"
_DA, _OWC, _CAPEX = "depreciation and amortization", "operating balances", "capital spending"


@dataclass(frozen=True)
class LineRule:
    """How one house line is read: the row of the mapping's table of kind, sign and presence."""

    kind: str  # balance, profit, expense, flow or movement: how the printed sign is read (decision 42)
    signs: int  # +1 never negative, -1 never positive, 0 legitimate in either sign
    presence: str
    # Cash effect of one printed unit, for a balance of one unit of increase over the year.
    # Zero for a line that never enters FCF.
    effect: int
    meaning: str
    group: str | None = None  # the required group that needs at least one member with a value


LINE_RULES: dict[str, LineRule] = {name: LineRule(*rule) for name, *rule in (
    ("net_income", "profit", 0, VALUE, 1,
     "Consolidated profit from continuing operations, after interest and current tax expense"),
    ("net_income_nci", "profit", 0, ACTUAL_STATED, 0, "Profit attributable to noncontrolling interests"),
    ("da_ppe", "expense", 1, STATED, 1, "Depreciation of property, plant and equipment", _DA),
    ("da_intangibles", "expense", 1, STATED, 1, "Amortization of intangible assets", _DA),
    ("da_right_of_use", "expense", 1, STATED, 1,
     "Depreciation of right-of-use assets under IFRS 16 leases and US GAAP finance leases", _DA),
    ("noncash_stock_compensation", "expense", 1, STATED, 1, "Equity-settled stock compensation expense"),
    ("noncash_stock_compensation_cash_settled", "expense", 0, STATED, 1, "Expense of cash-settled stock awards"),
    ("noncash_deferred_tax", "expense", 0, STATED, 1, "Deferred tax expense"),
    ("noncash_impairment", "expense", 0, STATED, 1, "Impairment of non-current assets and goodwill"),
    # Balances are printed positive for assets and liabilities alike. A larger operating asset
    # has used cash and a larger operating liability has released it.
    ("owc_trade_receivables", "balance", 1, STATED, -1, "Trade receivables", _OWC),
    ("owc_inventories", "balance", 1, STATED, -1, "Inventories", _OWC),
    ("owc_prepaid", "balance", 1, STATED, -1, "Prepaid expenses", _OWC),
    ("owc_trade_payables", "balance", 1, STATED, 1, "Trade payables", _OWC),
    ("owc_accruals", "balance", 1, STATED, 1, "Accrued operating liabilities", _OWC),
    ("owc_contract_liabilities", "balance", 1, STATED, 1, "Contract liabilities", _OWC),
    # A named movement changed a balance without cash, so it is taken back out of the change.
    ("owc_movement_acquired", "movement", 0, STATED, 1, "Operating working capital acquired with a business"),
    ("owc_movement_disposed", "movement", 0, STATED, 1, "Operating working capital disposed of with a business"),
    ("owc_movement_translation", "movement", 0, STATED, 1, "Currency translation of operating working capital"),
    ("owc_movement_reclassified", "movement", 0, STATED, 1, "Reclassification of operating working capital"),
    ("stock_compensation_cash_paid", "flow", -1, STATED, 1, "Cash paid to settle cash-settled stock awards"),
    ("capex_ppe", "flow", -1, STATED, 1, "Cash paid for property, plant and equipment, gross", _CAPEX),
    ("capex_intangibles", "flow", -1, STATED, 1,
     "Cash paid for intangible assets including capitalized development, gross", _CAPEX),
    ("lease_principal", "flow", -1, STATED, 1,
     "Lease principal paid under IFRS 16 leases and US GAAP finance leases"),
    ("net_borrowing", "flow", 0, PROJECTED, 0,
     "Cash proceeds from borrowings less repayments, excluding lease liabilities; projected years only"),
    ("asset_sale_proceeds", "flow", 1, SHOWN, 0, "Proceeds from asset sales, shown beside FCF and never in it"),
    ("acquisitions", "flow", 0, SHOWN, 0, "Cash flow of business acquisitions, shown beside FCF and never in it"),
    ("business_disposals", "flow", 0, SHOWN, 0, "Cash flow of business disposals, shown beside FCF and never in it"),
    ("discontinued_operations", "profit", 0, SHOWN, 0,
     "Profit of discontinued operations, shown beside FCF and never in it"),
    ("owc_write_down", "expense", 1, SHOWN, 0,
     "Write-down of inventory or receivables, shown as part of the balance change and never added back"),
)}
# A non-cash item the report names beyond the standard ones: its own line with its own source.
_NAMED_ITEM = LineRule("expense", 0, STATED, 1, "A non-cash item the report names")


@dataclass(frozen=True)
class Line:
    """One house line of the year as read: its printed figure and what that figure does to cash."""

    name: str
    rule: LineRule
    value: Decimal  # statement sign; the closing balance of an operating account; zero when stated absent
    opening: Decimal | None  # the opening balance of an operating account, otherwise none
    # Inflow positive; none for a line that never enters FCF. For an operating account it is the
    # effect of that account's change alone. The method does not add these up for the change in
    # working capital: it differences the opening and closing totals from `value` and `opening`,
    # and the per-account route belongs to the independent reference.
    cash_effect: Decimal | None
    record_ids: tuple[str, ...]  # the rows read; empty for a line stated absent


@dataclass(frozen=True)
class YearReading:
    """The house lines of one year from one report, or the reasons the year cannot be read."""

    report_id: str | None
    lines: dict[str, Line]
    faults: tuple[str, ...]
    currency: str | None = None
    scale: int | None = None
    # Lines outside FCF (shown items, net borrowing) that could not be read, each with its reason.
    # They never withhold FCF: only the line's own output stays without a value.
    unread: dict[str, str] = field(default_factory=dict)


def read_year(inputs: InputSnapshotV2, assumptions: AssumptionSet) -> YearReading:
    """Read the year's house lines from the one report the table holds.

    A null row is not a statement about the report (a provider returns null for a
    field it does not have), so it is not read and its line counts as not supplied.
    """
    by_report: dict[str, dict[str, list[ObservationV2]]] = {}
    for table in inputs.tables:
        for row in table.rows if table.table_id == HOUSE_LINES else ():
            if row.value is not None:
                name, _, report_id = row.metric_id.partition("@")
                by_report.setdefault(report_id, {}).setdefault(name, []).append(row)
    report_id, fault = _report_of_the_year(by_report)
    if fault is not None:
        return YearReading(report_id=None, lines={}, faults=(fault,))
    return read_report(by_report[report_id], report_id, assumptions)


def read_report(named: dict[str, list[ObservationV2]], report_id: str, assumptions: AssumptionSet) -> YearReading:
    """Read the lines one report states for the year: its rows by house line name."""
    absent = _stated_absent(assumptions, report_id)
    (currency, scale), faults = _currency_and_scale(named)
    _, *foreign = _lines_by(named, lambda row: row.entity_id)
    if foreign:
        strays = ", ".join(name for _, names in foreign for name in names)
        faults.append(f"House lines of the year are rows of more than one issuer: {strays}")
    lines: dict[str, Line] = {}
    unread: dict[str, str] = {}
    for name, rows in sorted(named.items()):
        rule, outcome = _rule_of(name), _read_line(name, rows)
        if isinstance(outcome, Line):
            lines[name] = outcome
        elif rule is not None and rule.presence in (SHOWN, PROJECTED):
            unread[name] = outcome
        else:
            faults.append(outcome)
    # A projected line is an analyst's estimate and a reported line is a statement figure.
    # A year is one or the other, so the rules of an actual and a projected year never blend.
    (estimate, _), *mixed = _lines_by(named, lambda row: row.capture == "analyst_projection")
    for other, names in mixed:
        faults.append(
            f"The year mixes projected and reported lines ({'projected' if other else 'reported'}: "
            f"{', '.join(names)}); a year is either projected or actual"
        )
    projected = bool(estimate) and not mixed
    # A mixed year is withheld as such; it is not also told that an actual year needs the
    # profit attributable to noncontrolling interests.
    faults += _presence_faults(set(named), absent, projected or bool(mixed))
    # A statement of absence is defined only for a line that needs a row or a statement,
    # and a projected year needs no profit attributable to noncontrolling interests.
    stated = (STATED,) if projected else (STATED, ACTUAL_STATED)
    lines |= {
        name: _absent_line(name) for name in absent - set(named)
        if name in LINE_RULES and LINE_RULES[name].presence in stated
    }
    ordered = {name: lines[name] for name in (*LINE_RULES, *sorted(lines)) if name in lines}
    return YearReading(report_id=report_id, lines=ordered, faults=tuple(faults), currency=currency, scale=scale,
                       unread=unread)


def _lines_by(named: dict[str, list[ObservationV2]], key: Callable[[ObservationV2], Any]) -> list[tuple[Any, list[str]]]:
    """The year's lines grouped by a property of their rows, the group with the most lines first."""
    groups: dict[Any, set[str]] = {}
    for name, rows in named.items():
        for row in rows:
            groups.setdefault(key(row), set()).add(name)
    largest_first = sorted(groups.items(), key=lambda item: (-len(item[1]), sorted(item[1])))
    return [(value, sorted(names)) for value, names in largest_first]


def _report_of_the_year(by_report: dict[str, dict[str, list[ObservationV2]]]) -> tuple[str, str | None]:
    """The report the year is read from, or the reason there is none.

    All figures of a year come from one report, and another report's version is
    never mixed in. This reading takes a table that holds exactly one report.
    """
    if not by_report:
        return "", f"Table '{HOUSE_LINES}' holds no house line of the year"
    if "" in by_report:
        return "", f"House lines name no report after '@': {', '.join(sorted(by_report['']))}"
    if len(by_report) > 1:
        return "", (
            f"Table '{HOUSE_LINES}' holds the year in {len(by_report)} reports ({', '.join(sorted(by_report))}); "
            "a year is read from one report and versions are never mixed"
        )
    (report_id,) = by_report
    return report_id, None


def _stated_absent(assumptions: AssumptionSet, report_id: str) -> set[str]:
    """The lines the input states the report does not have.

    The set's version names the one report its statements are about; they say
    nothing about another report's version of the year. A statement about a name
    the method does not know is ignored, so a misspelt statement leaves the line
    it meant simply absent, and that line then withholds FCF.
    """
    if assumptions.version != report_id:
        return set()
    return {
        item.assumption_id.removeprefix(_STATED_ABSENT) for item in assumptions.assumptions
        if item.assumption_id.startswith(_STATED_ABSENT) and item.value is True
    }


def _currency_and_scale(named: dict[str, list[ObservationV2]]) -> tuple[tuple[str | None, int | None], list[str]]:
    """The one currency and scale every row shares, or the fault naming the lines that differ."""
    (prevailing, _), *others = _lines_by(named, lambda row: (row.context.unit, row.context.currency, row.context.scale))
    if others:
        stray = "; ".join(f"{', '.join(names)} in {_unit_text(unit)}" for unit, names in others)
        return (None, None), [
            f"House lines of the year differ in currency or scale: {stray}; the other lines in {_unit_text(prevailing)}"
        ]
    if prevailing[0] != "currency" or prevailing[1] is None:
        return (None, None), ["House lines of the year state no currency amount"]
    return (prevailing[1], prevailing[2]), []


def _unit_text(unit: tuple[str, str | None, int]) -> str:
    return f"{unit[1] or unit[0]} at scale {unit[2]}"


def _rule_of(name: str) -> LineRule | None:
    """The rule of a house line, of a further named non-cash item, or none for a name the method does not read."""
    if name == OTHER_NAMED_ITEMS:
        return None
    return LINE_RULES.get(name) or (_NAMED_ITEM if name.startswith("noncash_") and name != "noncash_" else None)


def _read_line(name: str, rows: list[ObservationV2]) -> Line | str:
    """One line in statement sign with its cash effect, or the reason it cannot be read."""
    if name == OTHER_NAMED_ITEMS:
        return (
            f"House line '{name}' is a provider lump of other non-cash items; "
            "a non-cash item enters only as its own line 'noncash_<named item>' with its own source"
        )
    rule = _rule_of(name)
    if rule is None:
        return f"House line '{name}' is not a house line of the method"
    # A shown-only line with a wrong sign or kind is shown as supplied; it concerns the validation
    # status only. Every other line is checked: it enters FCF, the yield or the valuation.
    fault = next(filter(None, (_misread(name, rule, row) for row in rows)), None) if rule.presence != SHOWN else None
    if fault:
        return fault
    # Dated order, so that the reading does not depend on the order of the table's rows.
    rows = sorted(rows, key=lambda row: (row.observation_date, row.record_id))
    values = [row.value or Decimal(0) for row in rows]
    cited = tuple(row.record_id for row in rows)
    if rule.kind == "balance":
        if len(rows) != 2 or rows[0].observation_date == rows[1].observation_date:
            return f"Operating balance '{name}' needs one opening and one closing row and has {len(rows)}"
        opening, closing = values
        return Line(name, rule, closing, opening, rule.effect * (closing - opening), cited)
    if len(rows) != 1:
        return f"House line '{name}' has {len(rows)} rows where one is expected"
    return Line(name, rule, values[0], None, rule.effect * values[0] if rule.effect else None, cited)


def _misread(name: str, rule: LineRule, row: ObservationV2) -> str | None:
    """Why a row cannot be read as its line; a declared kind or a sign is never corrected."""
    if row.context.basis != rule.kind:
        return f"House line '{name}' is declared as '{row.context.basis}' and its kind is '{rule.kind}'"
    if (row.value or 0) * rule.signs < 0:
        direction = "negative" if rule.signs > 0 else "positive"
        return f"House line '{name}' is {row.value:f} and this {rule.kind} is never {direction}; the sign is not flipped"
    return None


def _absent_line(name: str) -> Line:
    rule, zero = LINE_RULES[name], Decimal(0)
    return Line(name, rule, zero, zero if rule.kind == "balance" else None, zero if rule.effect else None, ())


def _presence_faults(supplied: set[str], absent: set[str], projected: bool) -> list[str]:
    """Decision 44 per line and the required groups: an absent line is never read as zero."""
    others = sorted(name for name in supplied if _rule_of(name) is _NAMED_ITEM)
    needed = [(name, rule.presence, [name] if name in supplied else []) for name, rule in LINE_RULES.items()]
    faults = []
    for name, presence, rows in (*needed, (OTHER_NAMED_ITEMS, STATED, others)):
        shown, statement = "noncash_<named item>" if name == OTHER_NAMED_ITEMS else name, _STATED_ABSENT + name
        if presence in (SHOWN, PROJECTED) or (presence == ACTUAL_STATED and projected):
            continue
        if presence == VALUE and not rows:
            faults.append(f"Required house line '{name}' has no value")
        elif rows and name in absent:
            faults.append(f"House line '{shown}' has both a row and the statement '{statement}': {', '.join(rows)}")
        elif not rows and name not in absent:
            faults.append(
                f"House line '{shown}' has neither a row nor the statement '{statement}'; "
                "an absent line is not read as zero"
            )
    for group in dict.fromkeys(rule.group for rule in LINE_RULES.values() if rule.group):
        if not any(name in supplied for name, rule in LINE_RULES.items() if rule.group == group):
            faults.append(f"Required group '{group}' has no member with a value")
    return faults
