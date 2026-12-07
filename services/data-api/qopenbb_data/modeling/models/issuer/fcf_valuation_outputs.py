"""How the figures of `issuer_fcf_valuation@1` are stated: unit, context, period and trace.

A support module of the valuation method and no method of its own. It names the
outputs and their definitions, and gives each figure the financial context a
reader needs to place it. An equity cash flow is a flow over its forecast year
and carries the basis tag `after_interest`, the reason the cost of equity
discounts it. The year-six cash flow is a flow over the twelve months after
year five. The terminal value is a value at the end of year five. The present
values, the equity value and the two notes are stated as of the valuation
date, the last actual fiscal year end, without roll-forward. Every monetary
figure keeps the currency and scale of the projected years.

The trace of a figure states its terms, each amount in statement sign with
currency and scale and each rate as a ratio, and cites the predecessor rows
and the assumptions the figure rests on. A reading that cannot be used gives
one reason that lists every fault within the length a reason holds.

Follows section 5 of design-annual-fcf.md and the accepted input-mapping.md.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from ...contracts.descriptors import OutputDescriptor
from ...contracts.trace import TraceEntry, TraceValue
from ...contracts.v2.results import OutputContext
from .fcf_valuation_inputs import AFTER_INTEREST, RATES, YEAR_TABLES, Reading

# A reason holds 4096 characters; the rest is room for the count of what is left out.
_REASON_LIMIT = 4000
FCFE = tuple(f"equity_cash_flow_year_{number}" for number in range(1, 6))
YEAR_SIX, TERMINAL = "year_six_equity_cash_flow", "terminal_value"
PV_EXPLICIT, PV_TERMINAL = "present_value_explicit_years", "present_value_terminal_value"
EQUITY, EXCESS_NOTE, PREFERRED_NOTE = "equity_value", "excess_cash_note", "preferred_equity_note"
NOTES = (EXCESS_NOTE, PREFERRED_NOTE)
OUTPUT_IDS = (*FCFE, YEAR_SIX, TERMINAL, PV_EXPLICIT, PV_TERMINAL, EQUITY, *NOTES)
_DEFINITIONS = {
    YEAR_SIX: "Cash flow to equity of the year after forecast year five: year five's lines grown by terminal "
              "growth, less growth times closing operating working capital, plus the terminal net borrowing",
    TERMINAL: "Value at the end of forecast year five of the equity cash flows beyond it, by perpetual growth: "
              "the year-six cash flow over the cost of equity less terminal growth",
    PV_EXPLICIT: "Present value at the valuation date of the five forecast years' equity cash flows, each "
                 "discounted from the end of its year at the cost of equity",
    PV_TERMINAL: "Present value at the valuation date of the terminal value, discounted five years at the "
                 "cost of equity",
    EQUITY: "Equity value of the parent's shareholders as of the last actual fiscal year end: the two present "
            "values, plus excess cash when supplied, less noncontrolling interests and preferred equity",
    EXCESS_NOTE: "How the excess cash added to the equity value was determined, or that none was supplied",
    PREFERRED_NOTE: "Whether preferred equity was deducted from the equity value, or the issuer has none",
}


@dataclass(frozen=True)
class Figure:
    """One calculated output: its value, how it reads and what it was built from."""

    value: Decimal
    expression: str
    terms: tuple[tuple[str, Decimal], ...]  # the figures the expression names; an amount is in statement sign
    record_ids: tuple[str, ...]  # every predecessor row the value rests on
    assumption_ids: tuple[str, ...]
    tables: tuple[str, ...]


def context_of(output_id: str, reading: Reading) -> OutputContext:
    """What the value is: a year's flow, the value at the end of year five, or a value at the valuation date."""
    if output_id in NOTES:
        return OutputContext(unit="note", currency=None, scale=0, quantity="stock", period_end=reading.valuation_date)
    money = {"unit": "currency", "currency": reading.currency, "scale": reading.scale}
    last = reading.years[-1]
    if output_id in FCFE:
        year = reading.years[FCFE.index(output_id)]
        return OutputContext(**money, quantity="flow", basis=AFTER_INTEREST, period_start=year.start,
                             period_end=year.end, fiscal_period=year.label)
    if output_id == YEAR_SIX:
        return OutputContext(**money, quantity="flow", basis=AFTER_INTEREST,
                             period_start=last.end + timedelta(days=1), period_end=_a_year_after(last.end))
    if output_id == TERMINAL:
        return OutputContext(**money, quantity="stock", period_end=last.end, fiscal_period=last.label)
    # The present values and the equity value are as of the last actual fiscal year end, not rolled forward.
    return OutputContext(**money, quantity="stock", period_end=reading.valuation_date)


def _a_year_after(day: date) -> date:
    try:
        return day.replace(year=day.year + 1)
    except ValueError:
        # 29 February has no anniversary in a common year, so that year ends on the 28th.
        return day.replace(year=day.year + 1, day=28)


def trace_of(output_id: str, figure: Figure, context: OutputContext) -> TraceEntry:
    """The formula evidence of one figure: its terms, the predecessor rows and the assumptions it rests on."""
    return TraceEntry(
        trace_id=f"trace-{output_id}", formula_id=f"issuer_fcf_valuation.{output_id}", formula_version="1",
        expression=figure.expression, output_id=output_id, input_ids=figure.tables,
        source_record_ids=figure.record_ids, assumption_ids=figure.assumption_ids,
        substitutions=tuple(
            TraceValue(name=name, value=value, unit="ratio") if name in RATES
            else TraceValue(name=name, value=value, unit="currency", currency=context.currency, scale=context.scale)
            for name, value in figure.terms),
    )


def output_of(output_id: str) -> OutputDescriptor:
    if output_id in NOTES:
        return OutputDescriptor(output_id=output_id, unit="note", value_type="text",
                                semantic_definition=_DEFINITIONS[output_id])
    if output_id in FCFE:
        number = FCFE.index(output_id) + 1
        definition = (f"Cash flow to equity of forecast year {number}: FCF after interest plus net borrowing, "
                      "treated as paid out in full in the year")
        return OutputDescriptor(output_id=output_id, unit="currency", semantic_definition=definition,
                                required_input_ids=(YEAR_TABLES[number - 1],))
    return OutputDescriptor(output_id=output_id, unit="currency", semantic_definition=_DEFINITIONS[output_id],
                            required_input_ids=YEAR_TABLES)


def listed(faults: tuple[str, ...]) -> str:
    """Every fault of the reading in one reason of at most the limit, with a count of what is left out."""
    kept: list[str] = []
    for fault in faults:
        if len("; ".join((*kept, fault))) > _REASON_LIMIT:
            return "; ".join(kept or [fault[:_REASON_LIMIT]]) + f"; and {len(faults) - max(len(kept), 1)} more"
        kept.append(fault)
    return "; ".join(kept)
