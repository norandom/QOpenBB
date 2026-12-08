"""How the figures of `issuer_equity_fcf_yield@1` are stated: unit, context, date and trace.

A support module of the yield method and no method of its own. It names the
outputs and their definitions and gives each figure the financial context a
reader needs to place it.

The equity market value is a value on the observation date, the date of the
closing price, in the currency of the price. It is stated at the largest scale
of the share counts, so shares counted in millions give a market value in
millions. The share-count note states, per class, the count with its balance
date and the report it was typed from: the count is as old as that report, and
later buybacks or issuance are not reflected. The provider difference is the
provider's market capitalization less the house figure, in the house figure's
currency and scale. It is a comparison and no result: zero says the two agree.
It is the one output a provider's capitalization reaches (decision 83).

The parent share and parent FCF state the fiscal year they are read from:
its label and its interval. Parent FCF keeps the currency and the scale of the
annual FCF result and the basis tag of a cash flow after interest. The yield is
a percentage on the observation date: that is the date of its denominator, the
closing price and the market value, and it is the period end the yield states.
The date of the share counts is older and stays in the share-count note. The
trace of the yield states parent FCF with its fiscal year and the market value
with its date, so the two dates are read side by side.

A quotient is stated at 38 significant digits, the most a result can state, so
a reader reproduces the yield from the shown parent FCF and market value
(decisions 61 and 63). Sums and products are exact and never rounded.

A list of reasons is one text of limited length. The first reason under each
of the design's phrases is always kept and shortened only as far as needed, a
reason that carries the parent's own reason first, with a note that the full
reason is in the parent run (decision 89). Further reasons follow as far as
there is room, and the rest are counted.

The trace of the market value states the shares, the price and any conversion
ratio of each class and the value of each class, and cites the share-count
rows, the price rows and the statements on the classes. It never cites the
provider's capitalization.

Follows section 6 of design-annual-fcf.md and the yield section of the accepted
input-mapping.md.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from ...contracts.common import parse_decimal
from ...contracts.descriptors import OutputDescriptor
from ...contracts.trace import TraceEntry, TraceValue
from ...contracts.v2.inputs import ObservationV2
from ...contracts.v2.results import OutputContext
from .equity_fcf_yield_inputs import (
    ANNUAL_FCF,
    DIFFER,
    MARKET,
    MARKET_TABLES,
    MISSING,
    NO_RATIO,
    PROVIDER,
    RATIO,
    SHARE_COUNTS,
    TABLES,
    MarketReading,
    ShareClass,
)
from .equity_fcf_yield_numerator import (
    AFTER_INTEREST,
    AMOUNTS,
    FCF,
    FCF_WITHHELD,
    INCOMPLETE,
    NCI,
    NCI_OUTSIDE,
    NCI_UNDEFINED,
    NET_INCOME,
    NOT_VALIDATED,
    Numerator,
)

# A reason holds 4096 characters; the rest is room for the count of what is left out.
_REASON_LIMIT = 4000
NONPOSITIVE = "market value nonpositive"
# The words of design section 6. The first reason under each is never left out of a list (decision 89).
_PHRASES = (FCF_WITHHELD, NOT_VALIDATED, MISSING, NONPOSITIVE, NO_RATIO, DIFFER, NCI_UNDEFINED, NCI_OUTSIDE,
            INCOMPLETE)
# The reasons that carry the parent's own reason, which is shortened before any other text.
_CARRIED = (FCF_WITHHELD, NOT_VALIDATED)
_CUT, _CUT_CARRIED = " ... (shortened)", " ... (shortened; the full reason is in the parent run)"
# What a shortened reason keeps at least: its phrase and the line, class or year it names.
_KEPT = 160
MARKET_VALUE, NOTE = "equity_market_value", "share_count_note"
DIFFERENCE = "provider_market_capitalization_difference"
MARKET_OUTPUTS = (MARKET_VALUE, NOTE, DIFFERENCE)
PARENT_SHARE, PARENT_FCF, YIELD = "parent_share", "parent_fcf", "equity_fcf_yield"
NUMERATOR_OUTPUTS = (PARENT_SHARE, PARENT_FCF)
OUTPUT_IDS = (*MARKET_OUTPUTS, *NUMERATOR_OUTPUTS, YIELD)
TEXTS = (NOTE,)
# Every other output is an amount in a currency.
_UNITS = {NOTE: "note", PARENT_SHARE: "ratio", YIELD: "percent"}
_FORMULA = "issuer_equity_fcf_yield"
_DEFINITIONS = {
    MARKET_VALUE: "Equity market value on the observation date: per share class the closing price times the "
                  "shares outstanding anchored from the issuer's latest report, an unlisted class at its "
                  "conversion ratio times the price of a listed class, summed over the classes",
    NOTE: "The shares outstanding per class with their balance date and the report they were typed from; "
          "later buybacks or issuance are not reflected",
    DIFFERENCE: "The provider's market capitalization less the equity market value, shown for comparison; "
                "the provider's figure enters no result",
    PARENT_SHARE: "The share of consolidated profit that belongs to the parent's shareholders in the latest "
                  "completed fiscal year: net income less the profit attributable to noncontrolling interests, "
                  "over net income",
    PARENT_FCF: "FCF of the latest completed fiscal year before stock-compensation cost, after interest and "
                "before net borrowing, times the parent share",
    YIELD: "Equity FCF yield in percent: 100 times parent FCF of the latest completed fiscal year over the "
           "equity market value at the closing price of the observation date",
}
_EXPRESSIONS = {
    PARENT_SHARE: "(net income - profit attributable to noncontrolling interests) / net income",
    PARENT_FCF: "FCF x (net income - profit attributable to noncontrolling interests) / net income",
}


@dataclass(frozen=True)
class MarketValue:
    """The equity market value and the value of each class, all in one currency at one scale."""

    value: Decimal
    currency: str
    scale: int
    observation_date: date
    classes: tuple[tuple[ShareClass, Decimal], ...]

    def context(self) -> OutputContext:
        # The date of the denominator is the date of the closing price, not of the share count.
        return OutputContext(unit="currency", currency=self.currency, scale=self.scale, quantity="stock",
                             period_end=self.observation_date)

    def terms(self) -> tuple[tuple[str, Decimal], ...]:
        """The value of each class as the trace names it."""
        return tuple((f"market_value.{item.name}", value) for item, value in self.classes)


def output_of(output_id: str) -> OutputDescriptor:
    # Parent FCF is shown without a denominator, so it needs the annual FCF table alone.
    needs = MARKET_TABLES if output_id in MARKET_OUTPUTS else (ANNUAL_FCF,) if output_id in NUMERATOR_OUTPUTS else TABLES
    return OutputDescriptor(
        output_id=output_id, unit=_UNITS.get(output_id, "currency"),
        value_type="text" if output_id in TEXTS else "decimal",
        semantic_definition=_DEFINITIONS[output_id], required_input_ids=needs,
        # The comparison rests on the house figure and is withheld whenever that figure is (decision 83).
        # The yield and parent FCF declare no such dependency: the method states every reason itself.
        required_output_ids=(MARKET_VALUE,) if output_id == DIFFERENCE else ())


def numerator_context(output_id: str, numerator: Numerator) -> OutputContext:
    """The fiscal year a numerator figure is read from; parent FCF in the currency and scale of FCF."""
    stated = numerator.rows[FCF].context
    year = {"period_start": stated.period_start, "period_end": stated.period_end,
            "fiscal_period": stated.fiscal_period}
    if output_id == PARENT_SHARE:
        return OutputContext(unit="ratio", currency=None, scale=0, quantity="rate", **year)
    return OutputContext(unit="currency", currency=stated.currency, scale=stated.scale, quantity="flow",
                         basis=AFTER_INTEREST, **year)


def yield_context(observed: date) -> OutputContext:
    # The yield is dated by its denominator: the closing price and the market value of the observation date.
    return OutputContext(unit="percent", currency=None, scale=0, quantity="rate", period_end=observed)


def _term(line: str, row: ObservationV2) -> TraceValue:
    context = row.context
    return TraceValue(name=line, value=row.value, unit="currency", currency=context.currency, scale=context.scale,
                      period_start=context.period_start, period_end=context.period_end)


def numerator_trace(output_id: str, numerator: Numerator) -> TraceEntry:
    """The evidence of the parent share or of parent FCF: the annual FCF results as their rows state them."""
    lines = AMOUNTS if output_id == PARENT_FCF else (NET_INCOME, NCI)
    return TraceEntry(
        trace_id=f"trace-{output_id}", formula_id=f"{_FORMULA}.{output_id}", formula_version="1",
        expression=_EXPRESSIONS[output_id], output_id=output_id, input_ids=(ANNUAL_FCF,),
        source_record_ids=tuple(numerator.rows[line].record_id for line in lines),
        substitutions=tuple(_term(line, numerator.rows[line]) for line in lines))


def yield_trace(numerator: Numerator, parent_fcf: Decimal, market: MarketValue, valued: TraceEntry) -> TraceEntry:
    """The evidence of the yield: parent FCF with its fiscal year and the market value with its date.

    `valued` is the trace of the market value, whose share counts, prices and statements the yield rests on.
    """
    year = numerator_context(PARENT_FCF, numerator)
    return TraceEntry(
        trace_id=f"trace-{YIELD}", formula_id=f"{_FORMULA}.{YIELD}", formula_version="1",
        expression="100 x parent FCF of the latest completed fiscal year / equity market value at the closing "
                   "price of the observation date, both in single currency units; the share counts are as old "
                   "as their report, whose date the share count note states",
        output_id=YIELD, input_ids=TABLES,
        source_record_ids=(*(numerator.rows[line].record_id for line in AMOUNTS), *valued.source_record_ids),
        assumption_ids=valued.assumption_ids,
        substitutions=(
            TraceValue(name=PARENT_FCF, value=parent_fcf, unit="currency", currency=year.currency, scale=year.scale,
                       period_start=year.period_start, period_end=year.period_end),
            TraceValue(name=MARKET_VALUE, value=market.value, unit="currency", currency=market.currency,
                       scale=market.scale, period_end=market.observation_date)))


def shown(quotient: Decimal) -> Decimal:
    """A quotient at the precision a result can state: 38 significant digits, at most 38 decimal places."""
    if quotient.is_zero():
        return Decimal(0)
    if quotient.adjusted() < -38:
        # Below the smallest magnitude a result states. Returned unrounded, it is withheld as
        # unstatable; rounded, it would read as a zero that was never calculated.
        return quotient
    return quotient.quantize(Decimal(1).scaleb(max(quotient.adjusted() - 37, -38)))


def market_value_trace(market: MarketValue) -> TraceEntry:
    """The formula evidence of the market value: shares, price and ratio per class, and each class's value."""
    stated: dict[str, TraceValue] = {}
    record_ids: list[str] = []
    assumption_ids: list[str] = []
    for item, _ in market.classes:
        count, price = item.count, item.price
        stated[count.metric_id.partition("@")[0]] = TraceValue(
            name=count.metric_id.partition("@")[0], value=count.value, unit="shares", scale=count.context.scale,
            period_end=count.observation_date)
        # An unlisted class is valued at the price of a listed class, which is stated once.
        stated[price.metric_id] = TraceValue(name=price.metric_id, value=price.value, unit=price.context.unit,
                                             currency=price.context.currency, scale=price.context.scale,
                                             period_end=price.observation_date)
        if item.ratio is not None:
            name = next(said for said in item.stated_by if said.startswith(RATIO))
            stated[name] = TraceValue(name=name, value=item.ratio, unit="ratio")
        record_ids += [count.record_id, price.record_id]
        assumption_ids += item.stated_by
    return TraceEntry(
        trace_id=f"trace-{MARKET_VALUE}", formula_id=f"{_FORMULA}.{MARKET_VALUE}", formula_version="1",
        expression="sum over the share classes of shares outstanding x closing price on the observation date; "
                   "an unlisted class at shares outstanding x conversion ratio x closing price of the listed class",
        output_id=MARKET_VALUE, input_ids=MARKET_TABLES, source_record_ids=tuple(dict.fromkeys(record_ids)),
        assumption_ids=tuple(dict.fromkeys(assumption_ids)), substitutions=tuple(stated.values()),
        intermediate_values=tuple(
            TraceValue(name=name, value=value, unit="currency", currency=market.currency, scale=market.scale,
                       period_end=market.observation_date) for name, value in market.terms()))


def share_count_note(reading: MarketReading) -> tuple[str, OutputContext, TraceEntry]:
    """What the result says about the share counts: per class the count, its balance date and its report."""
    counts = [item.count for item in reading.classes]
    said = [f"{item.name}: {item.count.value:f} shares at scale {item.count.context.scale} "
            f"as of {item.count.observation_date}, from report {reading.report_id}" for item in reading.classes]
    text = "; ".join((*said, "later buybacks or issuance are not reflected"))
    # The note is as old as the latest balance date among the counts it states.
    context = OutputContext(unit="note", currency=None, scale=0, quantity="stock",
                            period_end=max(count.observation_date for count in counts))
    entry = TraceEntry(
        trace_id=f"trace-{NOTE}", formula_id=f"{_FORMULA}.{NOTE}", formula_version="1",
        expression="the shares outstanding per class as the issuer's latest report states them",
        output_id=NOTE, input_ids=(SHARE_COUNTS,), source_record_ids=tuple(count.record_id for count in counts))
    return text, context, entry


def difference_trace(provider: ObservationV2, market: MarketValue) -> TraceEntry:
    """The evidence of the comparison: the provider's figure as supplied and the house figure."""
    return TraceEntry(
        trace_id=f"trace-{DIFFERENCE}", formula_id=f"{_FORMULA}.{DIFFERENCE}", formula_version="1",
        expression="provider market capitalization - equity market value, in the currency and scale of the latter",
        output_id=DIFFERENCE, input_ids=(MARKET,), source_record_ids=(provider.record_id,),
        substitutions=(
            TraceValue(name=PROVIDER, value=provider.value, unit="currency", currency=provider.context.currency,
                       scale=provider.context.scale, period_end=provider.observation_date),
            TraceValue(name=MARKET_VALUE, value=market.value, unit="currency", currency=market.currency,
                       scale=market.scale, period_end=market.observation_date)))


def unstatable(output_id: str, value: Decimal, terms: tuple[tuple[str, Decimal], ...] = ()) -> str | None:
    """Why a figure, or a term its trace must state, does not fit the result contract; none when all fit."""
    for name, stated in ((output_id, value), *terms):
        try:
            parse_decimal(stated)
        except ValueError:
            # The exact figure is shown or nothing is: a sum or a product is never rounded to fit.
            what = "" if name == output_id else f"its term '{name}' of "
            return (f"Output '{output_id}' is withheld because {what}{stated:f} cannot be stated exactly as a "
                    "financial decimal: 38 significant digits, 38 fractional places and a magnitude below 1E+38")
    return None


def listed(reasons: tuple[str, ...]) -> str:
    """Every reason in one text of at most 4096 characters, with a count of what is left out.

    The first reason under each of the design's phrases is always kept, shortened where the list
    would not fit, so that a long reason or many reasons of one kind hide no other kind. The other
    reasons follow in their order as far as there is room.
    """
    if len("; ".join(reasons)) <= _REASON_LIMIT:
        return "; ".join(reasons)
    first = {next((phrase for phrase in _PHRASES if reason.startswith(phrase)), None): index
             for index, reason in reversed(list(enumerate(reasons)))}
    first.pop(None, None)
    # A list without any of the phrases still shows its first reason.
    always = set(first.values()) or {0}
    short = _shortened(list(reasons), always)
    reserved = sum(len(short[index]) + 2 for index in always)
    kept: list[str] = []
    used = 0
    for index, reason in enumerate(short):
        if index in always:
            reserved -= len(reason) + 2
        elif used + reserved + len(reason) + 2 > _REASON_LIMIT:
            continue
        kept.append(reason)
        used += len(reason) + 2
    left = len(short) - len(kept)
    return "; ".join(kept) + (f"; and {left} more" if left else "")


def _shortened(reasons: list[str], always: set[int]) -> list[str]:
    """Cut the reasons that are always kept until they fit together: the longest first, and before any
    other those that carry the parent's own reason, whose full text stays in the parent run."""
    over = sum(len(reasons[index]) + 2 for index in always) - _REASON_LIMIT
    for carried, note in ((True, _CUT_CARRIED), (False, _CUT)):
        for index in sorted(always, key=lambda index: (-len(reasons[index]), index)):
            reason = reasons[index]
            cut = min(over, len(reason) - _KEPT - len(note))
            if cut > 0 and reason.startswith(_CARRIED) == carried:
                reasons[index] = reason[:len(reason) - cut - len(note)] + note
                over -= cut
    return reasons
