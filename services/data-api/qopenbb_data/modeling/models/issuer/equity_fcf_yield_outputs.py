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
from .equity_fcf_yield_inputs import MARKET, MARKET_TABLES, PROVIDER, RATIO, SHARE_COUNTS, MarketReading, ShareClass

# A reason holds 4096 characters; the rest is room for the count of what is left out.
_REASON_LIMIT = 4000
MARKET_VALUE, NOTE = "equity_market_value", "share_count_note"
DIFFERENCE = "provider_market_capitalization_difference"
MARKET_OUTPUTS = (MARKET_VALUE, NOTE, DIFFERENCE)
OUTPUT_IDS = MARKET_OUTPUTS
TEXTS = (NOTE,)
_FORMULA = "issuer_equity_fcf_yield"
_DEFINITIONS = {
    MARKET_VALUE: "Equity market value on the observation date: per share class the closing price times the "
                  "shares outstanding anchored from the issuer's latest report, an unlisted class at its "
                  "conversion ratio times the price of a listed class, summed over the classes",
    NOTE: "The shares outstanding per class with their balance date and the report they were typed from; "
          "later buybacks or issuance are not reflected",
    DIFFERENCE: "The provider's market capitalization less the equity market value, shown for comparison; "
                "the provider's figure enters no result",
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
    text = output_id in TEXTS
    return OutputDescriptor(
        output_id=output_id, unit="note" if text else "currency", value_type="text" if text else "decimal",
        semantic_definition=_DEFINITIONS[output_id], required_input_ids=MARKET_TABLES,
        # The comparison rests on the house figure and is withheld whenever that figure is (decision 83).
        required_output_ids=(MARKET_VALUE,) if output_id == DIFFERENCE else ())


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
    """Every reason in one text of at most the limit, with a count of what is left out."""
    kept: list[str] = []
    for reason in reasons:
        if len("; ".join((*kept, reason))) > _REASON_LIMIT:
            return "; ".join(kept or [reason[:_REASON_LIMIT]]) + f"; and {len(reasons) - max(len(kept), 1)} more"
        kept.append(reason)
    return "; ".join(kept)
