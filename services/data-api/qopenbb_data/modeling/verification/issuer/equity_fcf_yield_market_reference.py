"""Independent recalculation of the market side of `issuer_equity_fcf_yield@1`.

This is a support module of the yield reference (decision 52) and no reference
of its own. It restates from design section 6, decisions 27, 38 and 83 to 88
and the accepted input mapping how the denominator of the yield is built, so
that the market value, the share-count note and the provider difference are
compared like every calculated figure.

The equity market value is the closing price on the observation date times the
shares outstanding of the issuer's latest report, class by class. A class
stated listed is valued at its own closing price. A class stated unlisted is
worth its conversion ratio in shares of a listed class and is valued at that
class's price. Every amount is brought to single units as an exact fraction,
the class values are added, and the sum is stated at the largest scale among
the share counts. Nothing is rounded. The provider's market capitalization is
only deducted from it for comparison (decision 83).

The rows are judged one by one, and what follows is judged on the rows that
were read:

- A share count is read when it is the snapshot's own issuer's, is labelled as
  typed from the issuer's report, names a class without a dot and a report of
  a known type with its period end, and is a zero or positive balance of
  shares.
- The latest report is the one published last when every report states one
  publication date, and otherwise the one with the later period end, an annual
  report after an interim report of the same period end (decisions 35 and 55).
  Only its counts are read, one per class.
- A closing price is read when it is the issuer's one row of its class on the
  observation date, is a positive price per share in a currency and is labelled
  as a market source (decision 86). A price of another day is not a closing
  price of the observation date.
- A class is stated listed or unlisted by a boolean of its owner, and a ratio
  is a positive decimal of its owner that names a class stated listed.

A class name holds no dot (decision 97). A class named with a dot is refused
wherever a class is named. Its share-count row is not read, and its price row
is not read whatever day the row is dated, so that price is compared with
nothing. A statement or a price row still names the class (decision 100),
which then has no share count that is read: the market value is missing. A
ratio whose name holds more than one dot after its prefix does not say which
of its two classes holds the dot: no figure is given while it is supplied.

Four of the design's reasons are decided here. "Market value missing": no
share count is read, a class named by a statement or a price has no count, a
counted class has no statement, or a class stated listed has no price row on
the observation date. "Unlisted share class without a conversion ratio".
"Currencies differ" when the classes are priced in more than one currency.
"Market value nonpositive" when a market value is built and is not above zero.

Any other fault gives no figure for the three market outputs (decision 67
applied to the market side): a row of another issuer in either table, a share
count that is not read, two reports of which neither is later, two counts of
one class, a report that ends or a count dated after the observation date
(decision 84), a class only another report counts and statements bound to
another report than the latest (decision 85), a closing price that is not
read, a statement or a ratio that cannot be used, two ratios of one class, a
ratio name that holds a dot, and a class left without a value. A figure the
result contract cannot state has none either (decision 61), nor has a note too
long for a text output.

Two limits are not judged here, because they belong to the trace contract and
not to the calculation: more than 80 share classes, and a class value that a
trace term cannot state although the sum can be stated. The method withholds
there, no figure is shown, and the saved evidence states the figure added here
as a mismatch.

The module shares the snapshot and the contract types with the method and
imports nothing from `models/issuer/`.

Follows sections 6 and 7 of design-annual-fcf.md and the accepted input-mapping.md.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from fractions import Fraction

from ...contracts.common import parse_decimal
from ...contracts.inputs import Assumption, AssumptionSet
from ...contracts.v2.inputs import InputSnapshotV2, ObservationV2

MISSING, NONPOSITIVE = "market value missing", "market value nonpositive"
NO_RATIO, DIFFER = "unlisted share class without a conversion ratio", "currencies differ"
_COUNT, _PRICE, _PROVIDER = "shares_outstanding.", "closing_price.", "provider_market_capitalization"
_LISTED, _RATIO, _BOUND_TO = "listed.", "conversion_ratio.", "share-classes."
# An interim report gives way to the annual report of the same period end (decision 35).
_AFTER_INTERIM = {"quarterly": 0, "half_year": 0, "annual": 1}
# A closing price comes from a market source, never from a typed or projected figure (decision 86).
_MARKET_SOURCES = ("provider_api", "reviewed_filing")
_TEXT_LENGTH = 4096


@dataclass(frozen=True)
class _Class:
    """One share class of the latest report with the price that values it."""

    name: str
    count: ObservationV2
    price: ObservationV2
    ratio: Fraction  # shares of the priced class per share of this class; one for a listed class


@dataclass(frozen=True)
class MarketSide:
    """The denominator as the reference read it."""

    sound: bool  # nothing supplied was left unread or contradicts the latest report
    reasons: frozenset[str]  # the design's reasons that leave no market value, before its sign is judged
    report_id: str | None
    counted: int  # the classes the latest report counts
    classes: tuple[_Class, ...]  # those that could be valued, in class name order
    currencies: frozenset[str]  # of every price read whose class is not stated unlisted (decision 88)
    provider: tuple[ObservationV2, ...]  # compared only

    def readable(self) -> bool:
        """Whether every class of the latest report was valued and nothing speaks against the sum."""
        return self.sound and not self.reasons and len(self.classes) == self.counted


def single(row: ObservationV2) -> Fraction:
    """A stated amount in single units, exactly."""
    return Fraction(row.value) * Fraction(10) ** row.context.scale


def exactly(value: Fraction) -> Decimal | None:
    """A sum or a product as a result states it, or none when it cannot: nothing is rounded (decision 61)."""
    shifted = value * 10**38
    if shifted.denominator != 1:
        return None
    digits = tuple(int(digit) for digit in str(abs(shifted.numerator)))
    try:
        return parse_decimal(Decimal((int(shifted < 0), digits, -38)))
    except ValueError:
        return None


def read_market_side(inputs: InputSnapshotV2, assumptions: AssumptionSet) -> MarketSide:
    """Read the share counts, the prices and the statements on the classes of one observation date."""
    issuer = dict(inputs.provenance.query).get("entity_id")
    observed = inputs.cutoff.observation_date
    tables = {table.table_id: table.rows for table in inputs.tables}
    market = [row for row in tables.get("market", ()) if row.entity_id == issuer]
    counts_sound, report_id, counts = _latest_counts(tables.get("share_counts", ()), issuer, observed)
    prices_sound, prices, priced_on_the_day = _closing_prices(market, observed)
    stated = {item.assumption_id: item for item in assumptions.assumptions}
    listed = {name.removeprefix(_LISTED): _stated_listed(item) for name, item in stated.items()
              if name.startswith(_LISTED)}
    sound = (counts_sound and prices_sound and len(market) == len(tables.get("market", ()))
             and None not in listed.values())
    # The statements are about the classes of one report (decision 85).
    sound = sound and (report_id is None or assumptions.version == _BOUND_TO + report_id)
    # A ratio name with more than one dot after its prefix names a class with a dot on one side or the
    # other and does not say which (decision 97): the assumption is refused wherever it is supplied.
    sound = sound and not any(len(name.removeprefix(_RATIO).split(".")) > 2
                              for name in stated if name.startswith(_RATIO))
    named = {*listed, *(row.metric_id.removeprefix(_PRICE) for row in market if row.metric_id.startswith(_PRICE))}
    reasons = {MISSING} if not counts or named - counts.keys() else set()
    classes: list[_Class] = []
    for name, count in sorted(counts.items()):
        if name not in listed:
            reasons.add(MISSING)
        elif listed[name] is True:
            if name not in priced_on_the_day:
                reasons.add(MISSING)
            elif name in prices:
                classes.append(_Class(name, count, prices[name], Fraction(1)))
        elif listed[name] is False:
            ratios = sorted(item for item in stated if item.startswith(f"{_RATIO}{name}."))
            if not ratios:
                reasons.add(NO_RATIO)
            # A class with two ratios, or with one that cannot be used, is left without a value.
            classes += _converted(name, count, ratios, stated, listed, prices)
    if len({str(item.price.context.currency) for item in classes}) > 1:
        reasons.add(DIFFER)
    currencies = {str(price.context.currency) for name, price in prices.items() if listed.get(name) is not False}
    provider = tuple(row for row in market if row.metric_id == _PROVIDER and row.observation_date == observed)
    return MarketSide(sound, frozenset(reasons), report_id, len(counts), tuple(classes), frozenset(currencies),
                      provider)


def _latest_counts(rows: Iterable[ObservationV2], issuer: str | None,
                   observed: date) -> tuple[bool, str | None, dict[str, ObservationV2]]:
    """Whether the share counts are sound, the latest report, and its one count per class."""
    reports: dict[str, dict[str, list[ObservationV2]]] = {}
    sound = True
    for row in rows:
        name, _, report_id = row.metric_id.partition("@")
        if row.entity_id == issuer and row.capture == "issuer_report" and _is_count(row, name, report_id):
            reports.setdefault(report_id, {}).setdefault(name.removeprefix(_COUNT), []).append(row)
        else:
            sound = False
    report_id = _latest(reports)
    if report_id is None:
        return sound and not reports, None, {}
    latest = reports[report_id]
    counts = {name: found[0] for name, found in latest.items() if len(found) == 1}
    # The share classes follow the latest report (decision 85), and its counts must have been
    # knowable on the observation date (decision 84).
    left_behind = any(names.keys() - latest.keys() for names in reports.values())
    ahead = _period_end(report_id) > observed or any(row.observation_date > observed for row in counts.values())
    return sound and len(counts) == len(latest) and not left_behind and not ahead, report_id, counts


def _is_count(row: ObservationV2, name: str, report_id: str) -> bool:
    """Whether a row states the shares outstanding of a class as a balance of a report."""
    context = row.context
    # A class named with a dot is no class the yield reads (decision 97).
    return (name.startswith(_COUNT) and name != _COUNT and "." not in name.removeprefix(_COUNT)
            and _period_end(report_id) is not None
            and (context.unit, context.basis, context.quantity) == ("shares", "balance", "stock")
            and row.value is not None and row.value >= 0)


def _period_end(report_id: str) -> date | None:
    """The period end a report identity names; none unless it is a known report type with a date."""
    kind, _, ended = report_id.partition(".")
    try:
        return date.fromisoformat(ended) if kind in _AFTER_INTERIM else None
    except ValueError:
        return None


def _latest(reports: Mapping[str, Mapping[str, list[ObservationV2]]]) -> str | None:
    """The latest report; none when there is no report or two of which neither is later."""
    stamps = {report_id: {row.published_at for rows in names.values() for row in rows}
              for report_id, names in reports.items()}
    # Publication dates order the reports only when every report states exactly one (decision 55).
    dated = all(len(found) == 1 and None not in found for found in stamps.values())

    def place(report_id: str) -> tuple[object, ...]:
        cycle = (_period_end(report_id), _AFTER_INTERIM[report_id.partition(".")[0]])
        return (*stamps[report_id], *cycle) if dated else cycle

    last = max(map(place, reports), default=None)
    latest = [report_id for report_id in reports if place(report_id) == last]
    return latest[0] if len(latest) == 1 else None


def _closing_prices(market: list[ObservationV2],
                    observed: date) -> tuple[bool, dict[str, ObservationV2], frozenset[str]]:
    """Whether every price row of the observation date is read, the prices read, and the classes with a row."""
    by_class: dict[str, list[ObservationV2]] = {}
    for row in market:
        # The price row of a class named with a dot is not read, whatever its day (decision 97), so it is
        # compared with nothing. The row still names its class (decision 100).
        if (row.metric_id.startswith(_PRICE) and "." not in row.metric_id.removeprefix(_PRICE)
                and row.observation_date == observed):
            by_class.setdefault(row.metric_id.removeprefix(_PRICE), []).append(row)
    read = {name: rows[0] for name, rows in by_class.items() if len(rows) == 1 and _is_price(rows[0])}
    return len(read) == len(by_class), read, frozenset(by_class)


def _is_price(row: ObservationV2) -> bool:
    context = row.context
    # A price of zero reads as a missing quote, not as a price (decision 86).
    return (context.unit == "currency_per_share" and context.currency is not None
            and row.capture in _MARKET_SOURCES and row.value is not None and row.value > 0)


def _stated_listed(item: Assumption) -> bool | None:
    """Whether a class is stated listed; none when the statement is no boolean of its owner."""
    return item.value is True if item.origin == "user_supplied" and item.value_type == "boolean" else None


def _converted(name: str, count: ObservationV2, ratios: list[str], stated: Mapping[str, Assumption],
               listed: Mapping[str, bool | None], prices: Mapping[str, ObservationV2]) -> list[_Class]:
    """An unlisted class at its one ratio and the price of the listed class the ratio names, when both hold."""
    if len(ratios) != 1:
        return []
    item, into = stated[ratios[0]], ratios[0].removeprefix(f"{_RATIO}{name}.")
    usable = (item.origin == "user_supplied" and item.value_type == "decimal" and type(item.value) is Decimal
              and item.value > 0 and listed.get(into) is True)
    return [_Class(name, count, prices[into], Fraction(item.value))] if usable and into in prices else []


def _value_in_single_units(side: MarketSide) -> Fraction | None:
    """The sum of the class values; none when the classes cannot all be valued and added."""
    if not side.readable():
        return None
    return sum((single(item.count) * item.ratio * single(item.price) for item in side.classes), Fraction(0))


def market_reasons(side: MarketSide) -> frozenset[str]:
    """Every design reason of the market side, the sign of a market value that was built included."""
    value = _value_in_single_units(side)
    return side.reasons | ({NONPOSITIVE} if value is not None and value <= 0 else frozenset())


def market_scale(side: MarketSide) -> int:
    """The scale the market value is stated at: the largest among the share counts."""
    return max(item.count.context.scale for item in side.classes)


def market_value(side: MarketSide) -> Decimal | None:
    """The equity market value at its scale; none without a positive value a result can state."""
    value = _value_in_single_units(side)
    if value is None or value <= 0:
        return None
    return exactly(value / Fraction(10) ** market_scale(side))


def share_count_note(side: MarketSide) -> str | None:
    """Per class the count, its balance date and its report: the count is as old as that report."""
    if not side.readable():
        return None
    said = [f"{item.name}: {item.count.value:f} shares at scale {item.count.context.scale} as of "
            f"{item.count.observation_date}, from report {side.report_id}" for item in side.classes]
    note = "; ".join((*said, "later buybacks or issuance are not reflected"))
    return note if len(note) <= _TEXT_LENGTH else None


def provider_difference(side: MarketSide) -> Decimal | None:
    """The provider's market capitalization less the house figure, at the house figure's scale."""
    house = market_value(side)
    if house is None or len(side.provider) != 1:
        return None
    provider = side.provider[0]
    # Amounts of two currencies are not compared, and a figure that is no amount is not one.
    if provider.value is None or provider.context.unit != "currency" or (
            provider.context.currency != side.classes[0].price.context.currency):
        return None
    return exactly(single(provider) / Fraction(10) ** market_scale(side) - Fraction(house))
