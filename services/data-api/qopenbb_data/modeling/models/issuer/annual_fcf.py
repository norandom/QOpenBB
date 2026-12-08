"""Annual free cash flow of an issuer from house statement lines: `issuer_annual_fcf@1`.

This module owns the method that calculates one fiscal year's FCF by the
indirect method, for an actual or a projected year of continuing operations.
It starts from consolidated profit, adds back depreciation, amortization and
each named non-cash item, deducts the increase in operating working capital net
of named non-cash movements and the cash paid to settle stock compensation,
and then deducts gross capital spending and lease principal paid. FCF is
calculated from the supplied lines and is never read from a provider field.

The result is consolidated and after interest, so it is the figure both the
equity yield and the valuation build on. Net borrowing is carried as supplied
for the valuation and never enters FCF. A missing required line, a
contradicting sign or mixed currencies withhold the year; negative FCF and a
genuine zero are results.

`annual_fcf_reports.py` chooses the one report the year is read from and
`annual_fcf_lines.py` reads that report's `house_lines` rows into lines in
statement sign, or into the reasons the year cannot be read. This module adds
the lines without turning a sign: a charge is positive and is added, a payment
is negative and is added, and the increase in net operating working capital is
positive and is deducted. That increase is the difference of the opening and
closing totals, operating assets less operating liabilities, less the named
non-cash movements. FCF after stock-compensation cost deducts the
equity-settled expense only, because the cost of cash-settled awards is in FCF
when it is paid. No figure is rounded: the sums are exact for every amount the
input contract admits, and a sum the result contract cannot state is withheld.
A figure whose trace would have to state such a sum, or cite more than 256
rows, is withheld as well, and so is a figure built from a withheld one.

A year that cannot be read withholds every output with its faults as the
reason, the items shown beside FCF included: such a year may not be this
year's, this issuer's or one report's. In a readable year a shown item or net
borrowing that is not supplied, or cannot be read, withholds only its own
output. Each figure is traced to the rows it was calculated from, a zero by
stated absence to its statement, and every other report's version of the year
is listed in the trace of FCF by report identity.

An actual year also states how it ties to the anchors of its annual report: the
residuals and tie codes of the report checks and the validation status, 1 for
"validated" and 0 for "calculated, not validated". The checks never withhold a
calculated figure, so a failed or unanchored year keeps its FCF. A projected
year has no report and none of these figures: its FCF is calculated from an
analyst's projection and is never validated. It is withheld as a whole when
the projection lacks its identity, its owner or its statement on interest on
excess cash, and year one when it does not start from a validated last actual
year; `annual_fcf_projection.py` holds these rules.

Follows section 2 of design-annual-fcf.md and the accepted input-mapping.md for
actual years and section 4 for projected years. The report checks of the same
method identity live in `report_checks.py` and `annual_fcf_status.py` states
them as outputs; the independent recalculation lives in
`verification/issuer/annual_fcf_reference.py`.
"""

from dataclasses import dataclass
from decimal import Decimal, localcontext

from ...contracts.descriptors import ModelDescriptor, OutputDescriptor
from ...contracts.inputs import AssumptionSet, FinancialContext, Transformation
from ...contracts.trace import TraceEntry, TraceValue
from ...contracts.v2.inputs import InputSnapshotV2
from ...contracts.v2.results import OutputContext
from ..protocol_v2 import CandidateOutputV2, CandidateResultV2
from .annual_fcf_lines import EXACT, HOUSE_LINES, LINE_RULES, OTHER_NAMED_ITEMS, Line, YearReading, read_year
from .annual_fcf_projection import LAST_ACTUAL_YEAR, projection_faults
from .annual_fcf_reports import ANCHORS
from .annual_fcf_status import CHECKED, MAX_CITED, REASON_LIMIT, STATUS_RULE, checked_outputs, listed, statable

_KEPT_APART = "Other reports' versions of the year, kept apart and never mixed into the calculation: "

# The outputs that are not a supplied line repeated: (definition, unit).
_DERIVED = {
    OTHER_NAMED_ITEMS: ("Sum of every other non-cash item the report names; each stays its own line in the trace",
                        "currency"),
    "owc_change": ("Closing less opening net operating working capital, less the named non-cash movements; "
                   "positive for an increase, which FCF deducts", "currency"),
    "derived_operating_cash_flow": (
        "Operating cash flow derived from net income, after interest and current tax expense", "currency"),
    "fcf": ("Consolidated free cash flow after interest and before net borrowing", "currency"),
    "fcf_after_stock_compensation_cost": (
        "FCF less the equity-settled stock compensation expense, shown for information", "currency"),
    "closing_operating_working_capital": (
        "Operating assets less operating liabilities at the year end", "currency"),
    "line_check_residual": ("Largest absolute residual of the supplied lines against their report anchors", "currency"),
    "line_check_code": ("Worst tie code of the line checks: 0 pass, 1 within rounding, 2 fail", "code"),
    "operating_cash_flow_residual": (
        "Reported operating cash flow less the derived figure and the named items of the comparison", "currency"),
    "operating_cash_flow_code": (
        "Tie code of the operating cash flow comparison: 0 pass, 1 within rounding, 2 fail", "code"),
    "validation_status": (
        "1 when the year ties to its annual report anchors (validated), 0 when calculated, not validated", "code"),
}
# The order of the mapping's output table.
OUTPUT_IDS = (
    "net_income", "net_income_nci", "da_ppe", "da_intangibles", "da_right_of_use",
    "noncash_stock_compensation", "noncash_stock_compensation_cash_settled", "noncash_deferred_tax",
    "noncash_impairment", OTHER_NAMED_ITEMS, "owc_movement_acquired", "owc_movement_disposed",
    "owc_movement_translation", "owc_movement_reclassified", "owc_change", "stock_compensation_cash_paid",
    "derived_operating_cash_flow", "capex_ppe", "capex_intangibles", "lease_principal", "fcf",
    "fcf_after_stock_compensation_cost", "net_borrowing", "closing_operating_working_capital",
    "asset_sale_proceeds", "acquisitions", "business_disposals", "discontinued_operations",
    "line_check_residual", "line_check_code", "owc_write_down", "operating_cash_flow_residual",
    "operating_cash_flow_code", "validation_status",
)
# The outputs this module calculates; the report checks state the others.
_CALCULATED = tuple(name for name in OUTPUT_IDS if name not in CHECKED)
# Profit and the charges added back, in statement sign, before the change in working capital.
_ADDED = ("net_income", "da_ppe", "da_intangibles", "da_right_of_use", "noncash_stock_compensation",
          "noncash_stock_compensation_cash_settled", "noncash_deferred_tax", "noncash_impairment")
_MOVEMENTS = ("owc_movement_acquired", "owc_movement_disposed", "owc_movement_translation",
              "owc_movement_reclassified")
_CASH_PAID, _EQUITY_SETTLED = "stock_compensation_cash_paid", "noncash_stock_compensation"
# Gross investment and lease principal: payments, printed negative.
_INVESTED = ("capex_ppe", "capex_intangibles", "lease_principal")
_OPENING, _CLOSING = "opening_operating_working_capital", "closing_operating_working_capital"
_DERIVED_OCF = "derived_operating_cash_flow"
# FCF is after interest, so it pairs with the cost of equity; the valuation reads this basis tag.
_AFTER_INTEREST = ("fcf", "fcf_after_stock_compensation_cost")
_STATED_ABSENT = "stated_absent."
_AS_SUPPLIED = "the house line as supplied, in statement sign"
# The outputs each sum is built from, in the order the sums are built. A reader must not see a
# figure without the figure it rests on, so a sum built from a withheld output is withheld too.
_BUILT_FROM = {
    "owc_change": (_CLOSING,),
    "derived_operating_cash_flow": (OTHER_NAMED_ITEMS, "owc_change"),
    "fcf": ("derived_operating_cash_flow",),
    "fcf_after_stock_compensation_cost": ("fcf",),
}


@dataclass(frozen=True)
class _Figure:
    """One calculated output: its value, how it reads and what it was calculated from."""

    value: Decimal
    expression: str
    terms: tuple[tuple[str, Decimal], ...]  # the figures the expression names, each in statement sign
    record_ids: tuple[str, ...]  # every row the value was calculated from
    stated: tuple[str, ...]  # the lines that are zero because the report is stated to have none


class AnnualFcf:
    """`issuer_annual_fcf@1`: the annual FCF of one actual or projected year from house statement lines."""

    def describe(self) -> ModelDescriptor:
        return ModelDescriptor(
            model_id="issuer_annual_fcf", method_version="1",
            input_schema_id="issuer_annual_fcf.inputs", input_schema_version="2",
            output_schema_id="issuer_annual_fcf.outputs", rule_set_version="1", reference_version="1",
            entity_types=("issuer",), period_types=("fiscal_year", "scenario_year"),
            input_ids=(ANCHORS, HOUSE_LINES, LAST_ACTUAL_YEAR), rules=(STATUS_RULE,),
            outputs=tuple(_output(output_id) for output_id in OUTPUT_IDS),
        )

    def calculate(self, inputs: InputSnapshotV2, assumptions: AssumptionSet) -> CandidateResultV2:
        reading = read_year(inputs, assumptions)
        # A projected year is withheld as a whole like any year that cannot be read (decision 62).
        faults = reading.faults + projection_faults(reading, inputs, assumptions)
        if faults:
            reason = listed(faults)
            return CandidateResultV2(outputs=tuple(_withheld(output_id, reason) for output_id in OUTPUT_IDS))
        with localcontext(EXACT):
            figures = _figures(reading.lines)
        period = _period(inputs, reading.lines["net_income"])
        reasons: dict[str, str] = {}
        for output_id in (*(name for name in _CALCULATED if name not in _BUILT_FROM), *_BUILT_FROM):
            reason = _unavailable(output_id, figures.get(output_id), reading, reasons)
            if reason is not None:
                reasons[output_id] = reason
        # The report checks compare the method's own derived figure and never withhold a calculated one.
        derived = None if _DERIVED_OCF in reasons else figures[_DERIVED_OCF].value
        checked, check_trace = checked_outputs(reading, inputs, assumptions, derived, _context(_DERIVED_OCF, reading, period))
        outputs: list[CandidateOutputV2] = []
        trace: list[TraceEntry] = []
        for output_id in OUTPUT_IDS:
            figure = figures.get(output_id)
            if output_id in checked:
                outputs.append(checked[output_id])
            elif figure is None or output_id in reasons:
                outputs.append(_withheld(output_id, reasons[output_id]))
            else:
                context = _context(output_id, reading, period)
                outputs.append(CandidateOutputV2(output_id=output_id, value=figure.value, context=context))
                trace.append(_trace(output_id, figure, context, reading))
        return CandidateResultV2(outputs=tuple(outputs), trace=(*trace, *check_trace))


def _figures(lines: dict[str, Line]) -> dict[str, _Figure]:
    """Every figure a readable year gives, by output: its supplied lines repeated and the sums of design section 2."""
    figures = {name: _figure(line.value, _AS_SUPPLIED, (), line) for name, line in lines.items() if name in OUTPUT_IDS}
    # A non-cash item the report names beyond the standard ones is its own line; one output adds them.
    others = tuple(line for name, line in lines.items() if name not in LINE_RULES)
    other = _figure(_total(others), "sum of the other non-cash items the report names, each in statement sign",
                    _terms(others), *others, stated=() if others else (OTHER_NAMED_ITEMS,))
    accounts = tuple(line for line in lines.values() if line.rule.kind == "balance")
    # Balances are printed positive for assets and liabilities alike. An account whose increase uses
    # cash is an operating asset, so net operating working capital counts it positive and a liability
    # negative. The change is taken from these two totals, not account by account: that route is the
    # independent reference's.
    opening = sum((-line.rule.effect * (line.opening or Decimal(0)) for line in accounts), Decimal(0))
    closing = _Figure(
        sum((-line.rule.effect * line.value for line in accounts), Decimal(0)),
        "closing operating assets less closing operating liabilities, each balance as printed", _terms(accounts),
        tuple(line.record_ids[-1] for line in accounts if line.record_ids),
        tuple(line.name for line in accounts if not line.record_ids))
    movements = tuple(lines[name] for name in _MOVEMENTS)
    # A named movement changed a balance without cash from operations, so it is taken out of the change.
    change = _figure(
        closing.value - opening - _total(movements),
        "closing less opening net operating working capital, less the named non-cash movements",
        ((_OPENING, opening), (_CLOSING, closing.value), *_terms(movements)), *accounts, *movements)
    added, paid = tuple(lines[name] for name in _ADDED), lines[_CASH_PAID]
    operating = _figure(
        _total(added) + other.value - change.value + paid.value,
        "net income, plus D&A and each non-cash item, less the change in operating working capital, "
        "plus the negative cash paid to settle cash-settled awards",
        (*_terms(added), (OTHER_NAMED_ITEMS, other.value), ("owc_change", change.value), (_CASH_PAID, paid.value)),
        *added, other, change, paid)
    invested = tuple(lines[name] for name in _INVESTED)
    fcf = _figure(
        operating.value + _total(invested),
        "derived operating cash flow plus the negative gross capex per asset class and lease principal paid",
        (("derived_operating_cash_flow", operating.value), *_terms(invested)), operating, *invested)
    # The cost of cash-settled awards is in FCF when paid, so only the equity-settled expense is deducted.
    settled = lines[_EQUITY_SETTLED]
    after = _figure(fcf.value - settled.value, "FCF less the equity-settled stock compensation expense",
                    (("fcf", fcf.value), (_EQUITY_SETTLED, settled.value)), fcf, settled)
    return figures | {
        OTHER_NAMED_ITEMS: other, _CLOSING: closing, "owc_change": change, "derived_operating_cash_flow": operating,
        "fcf": fcf, "fcf_after_stock_compensation_cost": after,
    }


def _figure(value: Decimal, expression: str, terms: tuple[tuple[str, Decimal], ...], *sources: Line | _Figure,
            stated: tuple[str, ...] = ()) -> _Figure:
    """A figure with the rows and the statements of absence of everything it was calculated from."""
    record_ids: list[str] = []
    absent = list(stated)
    for source in sources:
        record_ids += source.record_ids
        if isinstance(source, _Figure):
            absent += source.stated
        elif not source.record_ids:
            # A line without a row is zero because the input states that the report has no such line.
            absent.append(source.name)
    return _Figure(value, expression, terms, tuple(dict.fromkeys(record_ids)), tuple(dict.fromkeys(absent)))


def _total(lines: tuple[Line, ...]) -> Decimal:
    return sum((line.value for line in lines), Decimal(0))


def _terms(lines: tuple[Line, ...]) -> tuple[tuple[str, Decimal], ...]:
    return tuple((line.name, line.value) for line in lines)


def _unavailable(output_id: str, figure: _Figure | None, reading: YearReading, withheld: dict[str, str]) -> str | None:
    """Why a readable year has no value for one output, given the outputs already `withheld`; none when it has."""
    if output_id in reading.unread:
        return reading.unread[output_id]
    if figure is None:
        return f"House line '{output_id}' is not supplied"
    for name in _BUILT_FROM.get(output_id, ()):
        if name in withheld:
            return f"Output '{output_id}' is withheld because it is built from output '{name}', which is withheld"
    if len(figure.record_ids) > MAX_CITED:
        return (f"Output '{output_id}' is calculated from {len(figure.record_ids)} rows and a trace cites at most "
                f"{MAX_CITED}, so it cannot be traced and is not shown")
    # The exact figure is shown or nothing is: it is never rounded to fit. A figure whose terms
    # cannot be stated cannot be traced, so it is not shown either.
    for name, value in ((output_id, figure.value), *figure.terms):
        if not statable(value):
            what = "" if name == output_id else f"its term '{name}' of "
            return (f"Output '{output_id}' is withheld because {what}{value:f} cannot be stated exactly as a "
                    "financial decimal: 38 significant digits, 38 fractional places and a magnitude below 1E+38")
    return None


def _withheld(output_id: str, reason: str) -> CandidateOutputV2:
    # A withheld candidate states no context: nothing was calculated in any currency.
    return CandidateOutputV2(output_id=output_id, value=None, reason=reason, context=None)


def _period(inputs: InputSnapshotV2, line: Line) -> FinancialContext:
    """The fiscal year as the net income row states it; a readable year's flows all cover the snapshot's year."""
    return next(row.context for table in inputs.tables if table.table_id == HOUSE_LINES
                for row in table.rows if row.record_id == line.record_ids[0])


def _context(output_id: str, reading: YearReading, period: FinancialContext) -> OutputContext:
    """What the value is: a flow over the fiscal year, or the year-end stock, in the year's currency and scale."""
    stock = output_id == _CLOSING
    return OutputContext(
        unit="currency", currency=reading.currency, scale=reading.scale, quantity="stock" if stock else "flow",
        period_start=None if stock else period.period_start, period_end=period.period_end,
        fiscal_period=period.fiscal_period, basis="after_interest" if output_id in _AFTER_INTEREST else None,
    )


def _trace(output_id: str, figure: _Figure, context: OutputContext, reading: YearReading) -> TraceEntry:
    """The formula evidence of one output: its terms, the rows it cites and the statements behind its zeros."""
    kept_apart: tuple[Transformation, ...] = ()
    if output_id == "fcf" and reading.other_versions:
        versions = tuple(f"{report_id} ({len(rows)} rows)" for report_id, rows in reading.other_versions.items())
        kept_apart = (Transformation(
            transformation_id="other_report_versions_kept_apart", version="1",
            description=_KEPT_APART + listed(versions, REASON_LIMIT - len(_KEPT_APART))),)
    return TraceEntry(
        trace_id=f"trace-{output_id}", formula_id=f"issuer_annual_fcf.{output_id}", formula_version="1",
        expression=figure.expression, output_id=output_id, input_ids=(HOUSE_LINES,),
        source_record_ids=figure.record_ids, assumption_ids=tuple(_STATED_ABSENT + name for name in figure.stated),
        substitutions=tuple(
            TraceValue(name=name, value=value, unit="currency", currency=context.currency, scale=context.scale)
            for name, value in figure.terms),
        transformations=kept_apart,
    )


def _output(output_id: str) -> OutputDescriptor:
    if output_id in _DERIVED:
        definition, unit = _DERIVED[output_id]
    else:
        definition, unit = f"{LINE_RULES[output_id].meaning}; in statement sign as supplied", "currency"
    tables = (HOUSE_LINES, ANCHORS) if output_id in CHECKED else (HOUSE_LINES,)
    return OutputDescriptor(output_id=output_id, unit=unit, semantic_definition=definition, required_input_ids=tables)
