"""Equity FCF yield on an observation date: `issuer_equity_fcf_yield@1`.

This module owns the yield method: 100 times the parent's share of annual FCF,
divided by the equity market value on the observation date. The numerator is
the FCF of `issuer_annual_fcf@1` before stock-compensation cost, after interest
and before net borrowing, scaled by the share of consolidated profit that
belongs to the parent's shareholders. It is an equity cash flow and is never
paired with enterprise value.

The numerator is read from the latest completed fiscal year in the annual FCF
table. The parent share and parent FCF are outputs in their own right and are
shown whenever the annual FCF results support them, whatever the market side
says: a missing market value still shows parent FCF. Negative and zero FCF give
negative and zero yields.

Three things a reader needs have no output of their own. The reasons travel in
the reason of the withheld yield. The period travels in the context of
`parent_fcf` and `parent_share`: the fiscal year's label and interval. The
denominator date, the date of the closing price and the market value, is the
period end the yield states; when the yield is withheld it states no context,
and the date is read from `equity_market_value`. The older date of the share
counts stays in the share-count note.

Every reason the yield is withheld is returned, not only the first: FCF
withheld, with the parent's own reason; year not validated; market value
missing or nonpositive; an unlisted share class without a conversion ratio;
currencies differ; noncontrolling share undefined in a loss year or outside 0
to 1; period incomplete. "Currencies differ" is judged between FCF and every
closing price that can value a class, also when no market value is built; the
own price row of a class stated unlisted values nothing and is not compared
(decision 88). The first
reason under each of these words survives the length of a reason: a long
reason, the parent's own first, is shortened before any is left out
(decision 89). A year that is "calculated, not validated" has its
yield withheld and keeps its parent FCF shown (decision 9). The yield divides
the shown parent FCF by the market value, both in single currency units, and is
stated at 38 significant digits.

The equity market value is the closing price on the observation date times the
shares outstanding anchored from the issuer's latest report, per share class,
summed over the classes. A listed class is valued at its own closing price. An
unlisted class is valued at a supplied conversion ratio times the price of a
listed class; without the ratio the market value is withheld with that reason,
and no partial sum of the other classes is shown. Shares counted in millions
and a price in single units are brought to single units and multiplied
exactly; nothing is rounded, and a figure the result contract cannot state is
withheld with its reason (decision 61). A market value of zero or below is
withheld, because no yield divides by it.

The provider's market capitalization is only compared with the house figure:
the difference is an output of its own and the provider's figure enters
neither the market value nor its trace. A provider figure that is absent or in
another currency withholds the comparison alone.

`equity_fcf_yield_inputs.py` reads the market tables and the statements on the
share classes, or returns every reason the market value cannot be built.
`equity_fcf_yield_numerator.py` reads the annual FCF results, chooses the
fiscal year and judges the parent share and the validation status.
`equity_fcf_yield_outputs.py` names the outputs and states each figure's unit,
context, date and trace.

This identity is separate from the legacy factor `issuer_fcf_yield@1`, which
keeps its own method and acceptance history.

Follows section 6 of design-annual-fcf.md and the accepted input-mapping.md.
The independent recalculation lives in
`verification/issuer/equity_fcf_yield_reference.py`.
"""

from decimal import Context, Decimal, localcontext

from ...contracts.descriptors import ModelDescriptor
from ...contracts.inputs import AssumptionSet
from ...contracts.trace import TraceEntry
from ...contracts.v2.inputs import InputSnapshotV2
from ..protocol_v2 import CandidateOutputV2, CandidateResultV2
from .equity_fcf_yield_inputs import DIFFER, MARKET, TABLES, MarketReading, ShareClass, read_market
from .equity_fcf_yield_numerator import FCF, NCI, NET_INCOME, Numerator, read_numerator
from .equity_fcf_yield_outputs import (
    DIFFERENCE,
    MARKET_OUTPUTS,
    MARKET_VALUE,
    NONPOSITIVE,
    NOTE,
    NUMERATOR_OUTPUTS,
    OUTPUT_IDS,
    PARENT_FCF,
    PARENT_SHARE,
    TEXTS,
    YIELD,
    MarketValue,
    difference_trace,
    listed,
    market_value_trace,
    numerator_context,
    numerator_trace,
    output_of,
    share_count_note,
    shown,
    unstatable,
    yield_context,
    yield_trace,
)

# A share count, a price and a ratio have up to 38 significant digits each, so their exact product
# needs up to 114; the rest is room for the sum over the classes.
WIDE = Context(prec=200)
# A text output holds 4096 characters.
_NOTE_LIMIT = 4096
Stated = tuple[dict[str, CandidateOutputV2], list[TraceEntry]]


class EquityFcfYield:
    """`issuer_equity_fcf_yield@1`: the equity FCF yield of one issuer on one observation date."""

    def describe(self) -> ModelDescriptor:
        return ModelDescriptor(
            model_id="issuer_equity_fcf_yield", method_version="1",
            input_schema_id="issuer_equity_fcf_yield.inputs", input_schema_version="2",
            output_schema_id="issuer_equity_fcf_yield.outputs", rule_set_version="1", reference_version="1",
            entity_types=("issuer",), period_types=("cutoff_date",), input_ids=TABLES,
            outputs=tuple(output_of(output_id) for output_id in OUTPUT_IDS),
        )

    def calculate(self, inputs: InputSnapshotV2, assumptions: AssumptionSet) -> CandidateResultV2:
        reading = read_market(inputs, assumptions)
        numerator = read_numerator(inputs)
        with localcontext(WIDE):
            outputs, trace, market, market_reasons = _market_side(reading)
            stated, parent_fcf = _numerator_side(numerator)
            valued = next((entry for entry in trace if entry.output_id == MARKET_VALUE), None)
            priced = _other_currency(numerator, reading)
            for more, entries in (stated, _yield(numerator, parent_fcf, market, (*market_reasons, *priced), valued)):
                outputs |= more
                trace += entries
        return CandidateResultV2(outputs=tuple(outputs[output_id] for output_id in OUTPUT_IDS), trace=tuple(trace))


def _market_side(reading: MarketReading) -> tuple[
        dict[str, CandidateOutputV2], list[TraceEntry], MarketValue | None, tuple[str, ...]]:
    """The market value outputs with their traces, the market value where one was built, and why it divides nothing.

    With reasons, the market value handed back is no denominator.
    """
    if reading.reasons:
        # No partial sum is shown: a class that cannot be valued leaves the denominator unknown.
        reason = listed(reading.reasons)
        return {output_id: _withheld(output_id, reason) for output_id in MARKET_OUTPUTS}, [], None, reading.reasons
    market = _market_value(reading)
    reason = _market_value_reason(market)
    outputs: dict[str, CandidateOutputV2] = {}
    trace: list[TraceEntry] = []
    if reason is None:
        outputs[MARKET_VALUE] = CandidateOutputV2(output_id=MARKET_VALUE, value=market.value, context=market.context())
        trace.append(market_value_trace(market))
    else:
        outputs[MARKET_VALUE] = _withheld(MARKET_VALUE, reason)
    for stated, entries in (_note(reading), _difference(reading, market if reason is None else None)):
        outputs |= stated
        trace += entries
    return outputs, trace, market, () if reason is None else (reason,)


def _numerator_side(numerator: Numerator) -> tuple[Stated, Decimal | None]:
    """The parent share and parent FCF with their traces, and parent FCF when it can be divided."""
    if numerator.reasons:
        reason = listed(numerator.reasons)
        return ({output_id: _withheld(output_id, reason) for output_id in NUMERATOR_OUTPUTS}, []), None
    income = numerator.single(NET_INCOME)
    parent_profit = income - numerator.single(NCI)
    scale = numerator.rows[FCF].context.scale
    # Parent FCF is built from the rows, not from the shown share, so it is rounded once.
    values = {PARENT_SHARE: shown(parent_profit / income),
              PARENT_FCF: shown((numerator.single(FCF) * parent_profit / income).scaleb(-scale))}
    outputs: dict[str, CandidateOutputV2] = {}
    trace: list[TraceEntry] = []
    for output_id, value in values.items():
        reason = unstatable(output_id, value)
        if reason is None:
            outputs[output_id] = CandidateOutputV2(output_id=output_id, value=value,
                                                   context=numerator_context(output_id, numerator))
            trace.append(numerator_trace(output_id, numerator))
        else:
            outputs[output_id] = _withheld(output_id, reason)
    return (outputs, trace), values[PARENT_FCF] if outputs[PARENT_FCF].value is not None else None


def _other_currency(numerator: Numerator, reading: MarketReading) -> tuple[str, ...]:
    """Why FCF and the prices do not divide: judged on every closing price that can value a class, also
    when no market value is built and when FCF is withheld but its row states a currency (decision 88)."""
    others = [currency for currency in reading.currencies if currency != numerator.currency]
    if numerator.currency is None or not others:
        return ()
    return (f"{DIFFER}: FCF is stated in {numerator.currency} and a closing price that was read in "
            f"{', '.join(others)}; no exchange rate is applied",)


def _yield(numerator: Numerator, parent_fcf: Decimal | None, market: MarketValue | None,
           market_reasons: tuple[str, ...], valued: TraceEntry | None) -> Stated:
    """100 x parent FCF / equity market value, or every reason it is withheld, the numerator's first."""
    reasons = list(numerator.reasons)
    if not reasons and parent_fcf is None:
        reasons.append(f"Output '{YIELD}' is withheld because it is built from output '{PARENT_FCF}', "
                       "which cannot be stated")
    if numerator.not_validated is not None:
        # The year's FCF stays shown; only a year tied to its annual report anchors gives a yield (decision 9).
        reasons.append(numerator.not_validated)
    reasons += market_reasons
    if not reasons and parent_fcf is not None and market is not None and valued is not None:
        scale = numerator.rows[FCF].context.scale
        # The shown parent FCF is divided, so a reader reproduces the yield from the shown figures.
        value = shown(100 * parent_fcf.scaleb(scale) / market.value.scaleb(market.scale))
        reason = unstatable(YIELD, value)
        if reason is None:
            return ({YIELD: CandidateOutputV2(output_id=YIELD, value=value,
                                              context=yield_context(market.observation_date))},
                    [yield_trace(numerator, parent_fcf, market, valued)])
        reasons.append(reason)
    return {YIELD: _withheld(YIELD, listed(tuple(reasons)))}, []


def _market_value(reading: MarketReading) -> MarketValue:
    """Price times shares per class, in single currency units, stated at the largest scale of the share counts."""
    scale = max(item.count.context.scale for item in reading.classes)
    classes = tuple((item, _class_value(item).scaleb(-scale)) for item in reading.classes)
    total = sum((value for _, value in classes), Decimal(0))
    return MarketValue(total, str(reading.classes[0].price.context.currency), scale, reading.observation_date, classes)


def _class_value(item: ShareClass) -> Decimal:
    """The value of one class in single currency units."""
    shares = item.count.value.scaleb(item.count.context.scale)
    price = item.price.value.scaleb(item.price.context.scale)
    # An unlisted class is worth its ratio in shares of the listed class whose price this is.
    return shares * price if item.ratio is None else shares * item.ratio * price


def _market_value_reason(market: MarketValue) -> str | None:
    """Why the market value cannot be a denominator or cannot be stated; none when it can."""
    if market.value <= 0:
        return (f"{NONPOSITIVE}: the equity market value is {market.value:f} {market.currency} at scale "
                f"{market.scale}, and a yield needs a positive denominator")
    return unstatable(MARKET_VALUE, market.value, market.terms())


def _note(reading: MarketReading) -> Stated:
    text, context, entry = share_count_note(reading)
    if len(text) > _NOTE_LIMIT:
        # The counts are shown whole or not at all; each stays in the trace of the market value.
        return {NOTE: _withheld(NOTE, (
            f"Output '{NOTE}' would hold {len(text)} characters and a note holds at most {_NOTE_LIMIT}"))}, []
    return {NOTE: CandidateOutputV2(output_id=NOTE, value_type="text", value=text, context=context)}, [entry]


def _difference(reading: MarketReading, market: MarketValue | None) -> Stated:
    """The provider's capitalization less the house figure. It is compared and enters no result."""
    reason = _comparison_reason(reading, market)
    if reason is None and market is not None:
        provider = reading.provider[0]
        value = provider.value.scaleb(provider.context.scale - market.scale) - market.value
        reason = unstatable(DIFFERENCE, value)
        if reason is None:
            return ({DIFFERENCE: CandidateOutputV2(output_id=DIFFERENCE, value=value, context=market.context())},
                    [difference_trace(provider, market)])
    return {DIFFERENCE: _withheld(DIFFERENCE, str(reason))}, []


def _comparison_reason(reading: MarketReading, market: MarketValue | None) -> str | None:
    """Why the provider's figure cannot be compared with the house figure; none when it can."""
    if market is None:
        return f"Output '{DIFFERENCE}' is withheld because it is built from output '{MARKET_VALUE}', which is withheld"
    if len(reading.provider) != 1:
        return (f"Table '{MARKET}' holds {len(reading.provider) or 'no'} provider market capitalization on "
                f"{reading.observation_date} where one is compared, so nothing is compared")
    context, value = reading.provider[0].context, reading.provider[0].value
    if context.unit != "currency" or value is None:
        return f"The provider market capitalization is not an amount in a currency (unit '{context.unit}')"
    if context.currency != market.currency:
        return (f"The provider market capitalization is stated in {context.currency} and the equity market value "
                f"in {market.currency}; amounts of two currencies are not compared")
    return None


def _withheld(output_id: str, reason: str) -> CandidateOutputV2:
    # A withheld candidate states no context: nothing was calculated in any currency.
    value_type = "text" if output_id in TEXTS else "decimal"
    return CandidateOutputV2(output_id=output_id, value_type=value_type, value=None, reason=reason, context=None)
