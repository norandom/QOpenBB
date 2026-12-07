"""Equity value from five projected years and a terminal value: `issuer_fcf_valuation@1`.

This module owns the valuation method. It reads the five projected years of
`issuer_annual_fcf@1` as verified predecessor outputs, adds each year's net
borrowing to its FCF to obtain the cash flow to equity, and discounts it at the
cost of equity from the end of its year to the last completed fiscal year end.
FCF is already after interest, so discounting it at WACC would count the cost
of debt twice; a cash flow whose basis tag is not `after_interest` is refused.
Each year's equity cash flow is treated as paid out in full, so no retained
cash and no return on it enter the value.

The terminal value is a perpetual-growth value of the year-six cash flow. In
the statement sign of the rows, year six is year five's profit, charges added
back and negative payments, grown by g, less g times the closing operating
working capital, plus the terminal net borrowing. When debt grows with g, that
borrowing is g times the debt at the end of year five: debt at the valuation
date plus the five years' net borrowing, repayments being negative. Held flat,
it is zero. The terminal value is withheld when g is not below the cost of
equity. The equity value adds excess cash only from an explicit input and
deducts the value of noncontrolling interests and any preferred equity; two
notes say how excess cash was determined, or that none was added, and whether
preferred equity was deducted. It is dated at the last actual fiscal year end,
without roll-forward. The valuation uses FCF before stock-compensation cost, so
dilution is not reflected in it.

`fcf_valuation_inputs.py` reads the tables and the assumptions, or returns
every reason they cannot be read; any such fault withholds every output.
`fcf_valuation_outputs.py` names the outputs and states each figure's unit,
context, period and trace. Sums
and products here are exact and never rounded: a figure, or a term of its
trace, that the result contract cannot state withholds that output and the
outputs built from it. A quotient may have no finite decimal expansion, so the
terminal value and the present values are stated at the 38 significant digits
the result contract carries, half-even, and each later figure is built from the
figures as shown, so that a reader reproduces it from the result alone. The
equity value is the sum of the shown present values and the stated claims,
itself stated at 38 significant digits: two present values of different
magnitude can add to more digits than a result carries (decision 63). A nonzero
quotient below the smallest magnitude a result can state is withheld and never
shown as zero. The tolerance within which the independent recalculation must
agree on a quotient is declared with the reference binding (decision 64).

Follows section 5 of design-annual-fcf.md and the accepted input-mapping.md.
The independent recalculation lives in
`verification/issuer/fcf_valuation_reference.py`.
"""

from collections.abc import Callable
from decimal import Context, Decimal, localcontext
from functools import partial

from ...contracts.common import parse_decimal
from ...contracts.descriptors import ModelDescriptor
from ...contracts.inputs import AssumptionSet
from ...contracts.trace import TraceEntry
from ...contracts.v2.inputs import InputSnapshotV2
from ..protocol_v2 import CandidateOutputV2, CandidateResultV2
from .fcf_valuation_inputs import (
    CLOSING_OWC,
    COST_OF_EQUITY,
    DEBT,
    EXCESS_CASH,
    FCF,
    GROWS,
    GROWTH,
    NCI_VALUE,
    NET_BORROWING,
    POLICY,
    PREFERRED,
    PREFERRED_NONE,
    RECURRING,
    YEAR_TABLES,
    ProjectedYear,
    Reading,
    read_valuation,
)
from .fcf_valuation_outputs import (
    EQUITY,
    EXCESS_NOTE,
    FCFE,
    NOTES,
    OUTPUT_IDS,
    PV_EXPLICIT,
    PV_TERMINAL,
    TERMINAL,
    YEAR_SIX,
    Figure,
    context_of,
    listed,
    output_of,
    trace_of,
)

# An input has up to 38 significant digits between 1E-38 and 1E+38. A sum of such amounts times a
# rate needs about 115 digits to be exact; the rest are guard digits for the quotients.
WIDE = Context(prec=200)
# A text output holds 4096 characters.
_NOTE_LIMIT = 4096


class FcfValuation:
    """`issuer_fcf_valuation@1`: the equity value of one projection at the cost of equity."""

    def describe(self) -> ModelDescriptor:
        return ModelDescriptor(
            model_id="issuer_fcf_valuation", method_version="1",
            input_schema_id="issuer_fcf_valuation.inputs", input_schema_version="2",
            output_schema_id="issuer_fcf_valuation.outputs", rule_set_version="1", reference_version="1",
            entity_types=("issuer",), period_types=("scenario_year",), input_ids=YEAR_TABLES,
            outputs=tuple(output_of(output_id) for output_id in OUTPUT_IDS),
        )

    def calculate(self, inputs: InputSnapshotV2, assumptions: AssumptionSet) -> CandidateResultV2:
        reading = read_valuation(inputs, assumptions)
        if reading.faults:
            reason = listed(reading.faults)
            return CandidateResultV2(outputs=tuple(_withheld(output_id, reason) for output_id in OUTPUT_IDS))
        with localcontext(WIDE):
            figures, reasons = _figures(reading)
        outputs: list[CandidateOutputV2] = []
        trace: list[TraceEntry] = []
        for output_id in OUTPUT_IDS:
            context = context_of(output_id, reading)
            if output_id in reasons:
                outputs.append(_withheld(output_id, reasons[output_id]))
            elif output_id in figures:
                figure = figures[output_id]
                outputs.append(CandidateOutputV2(output_id=output_id, value=figure.value, context=context))
                trace.append(trace_of(output_id, figure, context))
            else:
                text, stated_by = _note(output_id, reading)
                if len(text) > _NOTE_LIMIT:
                    # The basis is the analyst's own wording, so it is shown whole or not at all.
                    outputs.append(_withheld(output_id, (
                        f"Output '{output_id}' would hold {len(text)} characters and a note holds at most "
                        f"{_NOTE_LIMIT}; shorten the rationale of assumption '{stated_by[0]}'")))
                    continue
                outputs.append(CandidateOutputV2(output_id=output_id, value_type="text", value=text, context=context))
                trace.append(TraceEntry(
                    trace_id=f"trace-{output_id}", formula_id=f"issuer_fcf_valuation.{output_id}",
                    formula_version="1", expression="what the stated inputs say about this claim on the equity value",
                    output_id=output_id, assumption_ids=stated_by))
        return CandidateResultV2(outputs=tuple(outputs), trace=tuple(trace))


def _figures(reading: Reading) -> tuple[dict[str, Figure], dict[str, str]]:
    """Every monetary figure in the order it is built, and the reason of each that cannot be shown."""
    figures: dict[str, Figure] = {}
    reasons: dict[str, str] = {}
    steps: list[tuple[str, tuple[str, ...], Callable[[Reading, dict[str, Figure]], Figure | str]]] = [
        (output_id, (), partial(_equity_cash_flow, year)) for output_id, year in zip(FCFE, reading.years, strict=True)
    ]
    steps += [
        (YEAR_SIX, (), _year_six), (TERMINAL, (YEAR_SIX,), _terminal_value),
        (PV_EXPLICIT, FCFE, _present_value_explicit), (PV_TERMINAL, (TERMINAL,), _present_value_terminal),
        (EQUITY, (PV_EXPLICIT, PV_TERMINAL), _equity_value),
    ]
    for output_id, built_from, build in steps:
        # A reader must not see a figure without the figure it rests on.
        missing = next((name for name in built_from if name in reasons), None)
        if missing is not None:
            reasons[output_id] = (f"Output '{output_id}' is withheld because it is built from output "
                                  f"'{missing}', which is withheld")
            continue
        built = build(reading, figures)
        reason = built if isinstance(built, str) else _unstatable(output_id, built)
        if reason is not None:
            reasons[output_id] = reason
        elif isinstance(built, Figure):
            figures[output_id] = built
    return figures, reasons


def _equity_cash_flow(year: ProjectedYear, reading: Reading, figures: dict[str, Figure]) -> Figure:
    """FCF plus net borrowing of one year: proceeds are positive and a repayment is negative."""
    lines = (FCF, NET_BORROWING)
    return Figure(
        year.values[FCF] + year.values[NET_BORROWING],
        "FCF plus net borrowing of the year, each in statement sign; treated as paid out in full in the year",
        tuple((line, year.values[line]) for line in lines), tuple(year.rows[line].record_id for line in lines),
        (), (year.table_id,))


def _year_six(reading: Reading, figures: dict[str, Figure]) -> Figure | str:
    """The cash flow to equity of the first year beyond the forecast, in statement sign (decision 43)."""
    last, growth = reading.years[-1], reading.stated[GROWTH]
    lines = (*RECURRING, CLOSING_OWC)
    terms = [*((line, last.values[line]) for line in lines), (GROWTH, growth)]
    record_ids = [last.rows[line].record_id for line in lines]
    assumption_ids, tables, borrowed = [GROWTH, POLICY], (last.table_id,), Decimal(0)
    if reading.policy == GROWS:
        # The policy applies to the debt the forecast ends with: what the issuer owed at the
        # valuation date plus what it borrowed, less what it repaid, over the five years.
        flows = [(f"net_borrowing_year_{year.number}", year.values[NET_BORROWING]) for year in reading.years]
        debt = reading.stated[DEBT] + sum((value for _, value in flows), Decimal(0))
        if debt < 0:
            return (f"Debt at the end of year five is negative ({debt:f}): the repayments of the forecast exceed "
                    f"the debt at the valuation date, and the leverage policy '{GROWS}' does not say what a net "
                    "lending position borrows in the terminal year")
        borrowed = growth * debt
        terms += [(DEBT, reading.stated[DEBT]), *flows, ("debt_at_end_of_year_five", debt)]
        record_ids += [year.rows[NET_BORROWING].record_id for year in reading.years]
        assumption_ids, tables = [*assumption_ids, DEBT], YEAR_TABLES
    recurring = sum((last.values[line] for line in RECURRING), Decimal(0))
    # Working capital grows with the business, so year six invests g times the closing balance.
    value = recurring * (1 + growth) - growth * last.values[CLOSING_OWC] + borrowed
    return Figure(
        value, "(net income, D&A, non-cash items, and the negative cash paid for cash-settled awards, capex and "
        "lease principal of year five) x (1 + g) - g x closing operating working capital + terminal net borrowing",
        (*terms, ("terminal_net_borrowing", borrowed)), tuple(record_ids), tuple(assumption_ids), tables)


def _terminal_value(reading: Reading, figures: dict[str, Figure]) -> Figure | str:
    cost, growth = reading.stated[COST_OF_EQUITY], reading.stated[GROWTH]
    if growth >= cost:
        return (f"Terminal growth of {growth:f} is not below the cost of equity of {cost:f}, "
                "so a perpetual-growth terminal value does not exist and is withheld")
    year_six = figures[YEAR_SIX]
    return _built(_shown(year_six.value / (cost - growth)), "year-six equity cash flow / (cost of equity - g)",
                  ((YEAR_SIX, year_six.value), (COST_OF_EQUITY, cost), (GROWTH, growth)), year_six,
                  stated=(COST_OF_EQUITY,))


def _present_value_explicit(reading: Reading, figures: dict[str, Figure]) -> Figure:
    cost = reading.stated[COST_OF_EQUITY]
    flows = tuple(figures[name] for name in FCFE)
    # Each cash flow is received at the end of its year, so year n is discounted n full years.
    value = sum((flow.value / (1 + cost) ** year for year, flow in enumerate(flows, 1)), Decimal(0))
    terms = tuple((name, flow.value) for name, flow in zip(FCFE, flows, strict=True))
    return _built(_shown(value), "sum over the five years of equity cash flow of year n / (1 + cost of equity)^n",
                  (*terms, (COST_OF_EQUITY, cost)), *flows, stated=(COST_OF_EQUITY,))


def _present_value_terminal(reading: Reading, figures: dict[str, Figure]) -> Figure:
    cost, terminal = reading.stated[COST_OF_EQUITY], figures[TERMINAL]
    return _built(_shown(terminal.value / (1 + cost) ** len(FCFE)), "terminal value / (1 + cost of equity)^5",
                  ((TERMINAL, terminal.value), (COST_OF_EQUITY, cost)), terminal)


def _equity_value(reading: Reading, figures: dict[str, Figure]) -> Figure:
    explicit, terminal, stated = figures[PV_EXPLICIT], figures[PV_TERMINAL], reading.stated
    claims = tuple((name, stated[name]) for name in (EXCESS_CASH, NCI_VALUE, PREFERRED) if name in stated)
    # Nothing is added without an excess-cash input, and nothing is deducted for preferred equity stated as none.
    value = (explicit.value + terminal.value + stated.get(EXCESS_CASH, Decimal(0)) - stated[NCI_VALUE]
             - stated.get(PREFERRED, Decimal(0)))
    said = (*(name for name, _ in claims), *(() if PREFERRED in stated else (PREFERRED_NONE,)))
    # Two shown present values of different magnitude can add to more than 38 digits (decision 63).
    return _built(_shown(value), "present value of the explicit years + present value of the terminal value "
                  "+ excess cash - value of noncontrolling interests - preferred equity",
                  ((PV_EXPLICIT, explicit.value), (PV_TERMINAL, terminal.value), *claims), explicit, terminal,
                  stated=said)


def _built(value: Decimal, expression: str, terms: tuple[tuple[str, Decimal], ...], *sources: Figure,
           stated: tuple[str, ...] = ()) -> Figure:
    """A figure built from shown figures: it rests on every row and assumption they rest on."""
    return Figure(
        value, expression, terms, tuple(dict.fromkeys(item for source in sources for item in source.record_ids)),
        tuple(dict.fromkeys((*(item for source in sources for item in source.assumption_ids), *stated))),
        tuple(table for table in YEAR_TABLES if any(table in source.tables for source in sources)))


def _shown(quotient: Decimal) -> Decimal:
    """A figure at the precision the result can state: 38 significant digits, at most 38 decimal places."""
    if quotient.is_zero():
        return Decimal(0)
    if quotient.adjusted() < -38:
        # Below the smallest magnitude a result states. Returned unrounded, it is withheld as
        # unstatable; rounded, it would read as a zero that was never calculated.
        return quotient
    return quotient.quantize(Decimal(1).scaleb(max(quotient.adjusted() - 37, -38)))


def _unstatable(output_id: str, figure: Figure) -> str | None:
    """Why a figure, or a term its trace must state, does not fit the result contract; none when all fit."""
    for name, value in ((output_id, figure.value), *figure.terms):
        try:
            parse_decimal(value)
        except ValueError:
            # The exact figure is shown or nothing is: a sum or a product is never rounded to fit.
            what = "" if name == output_id else f"its term '{name}' of "
            return (f"Output '{output_id}' is withheld because {what}{value:f} cannot be stated exactly as a "
                    "financial decimal: 38 significant digits, 38 fractional places and a magnitude below 1E+38")
    return None


def _note(output_id: str, reading: Reading) -> tuple[str, tuple[str, ...]]:
    """What the result says about excess cash or preferred equity, and the assumption that says it."""
    if output_id == EXCESS_NOTE:
        if EXCESS_CASH not in reading.stated:
            return "no excess cash input: nothing added", ()
        # The rationale of the input is how the amount was determined.
        return f"excess cash: {reading.excess_cash_basis}", (EXCESS_CASH,)
    if PREFERRED in reading.stated:
        return "preferred equity deducted", (PREFERRED,)
    return "preferred equity: none", (PREFERRED_NONE,)


def _withheld(output_id: str, reason: str) -> CandidateOutputV2:
    # A withheld candidate states no context: nothing was calculated in any currency.
    value_type = "text" if output_id in NOTES else "decimal"
    return CandidateOutputV2(output_id=output_id, value_type=value_type, value=None, reason=reason, context=None)
