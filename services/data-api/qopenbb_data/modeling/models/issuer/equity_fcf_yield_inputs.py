"""Reading of the market side of `issuer_equity_fcf_yield@1`: share counts, prices and share classes.

A support module of the yield method and no method of its own. It reads the
shares outstanding per class from table `share_counts`, the closing prices and
the provider's market capitalization from table `market`, and the analyst's
statements on the share classes. It returns either the classes ready to be
valued, or every reason the equity market value cannot be built, never only
the first.

The share count is anchored from the issuer's latest report. Only rows of the
snapshot's own issuer that are labelled `issuer_report` are read; any other row
is named and withholds the market value, because a denominator is checked like
the numerator and a provider's own figure checks nothing. When the table holds
more than one report, the reports are ordered as the annual FCF method orders
them: by publication date when every report states one, otherwise by period
end, an annual report ranking after an interim report of the same period end.
Only the latest report is read. A class that only an earlier report counts
withholds the market value with the class named, because the share classes
follow the latest report (decision 85). A report that ends after the
observation date, or a count dated after it, withholds as well: the count
could not have been known on that date (decision 84).

Whether a class is listed is stated by `listed.<class>` and never inferred from
a missing price. The statements are bound to one report by the version of
their set, `share-classes.<report id>`, and are read only for the latest
report. A listed class takes its own closing price of the observation date,
which is read only from a row labelled as a market source and is never zero.
An unlisted class takes the price of the listed class its
`conversion_ratio.<class>.<listed class>` names, and one ratio never values two
classes. The provider's market capitalization is handed on for comparison only
and decides nothing here.

A share class name holds no dot (decision 97). A class named with a dot is
refused wherever it is named: in a share-count row, in a price row of any day,
in a `listed.<class>` statement, and in a `conversion_ratio.` name that holds
more than one dot after its prefix. Such a name does not say which of its two
classes holds the dot, so the assumption is refused by its name. The refusal
is a reason of the market side, and it withholds the market value, the note,
the comparison and the yield. The method finds the ratio of an unlisted class
by the prefix `conversion_ratio.<class>.`, so a name with a dot would read as
two pairs of an unlisted and a listed class.

Follows section 6 of design-annual-fcf.md and the yield section of the accepted
input-mapping.md.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from ...contracts.inputs import Assumption, AssumptionSet
from ...contracts.v2.inputs import InputSnapshotV2, ObservationV2

ANNUAL_FCF, MARKET, SHARE_COUNTS = "annual_fcf", "market", "share_counts"
TABLES = (ANNUAL_FCF, MARKET, SHARE_COUNTS)
MARKET_TABLES = (MARKET, SHARE_COUNTS)
SHARES, PRICE, PROVIDER = "shares_outstanding.", "closing_price.", "provider_market_capitalization"
LISTED, RATIO = "listed.", "conversion_ratio."
# The words of design section 6 for why a yield has no denominator; each reason starts with one.
MISSING, NO_RATIO = "market value missing", "unlisted share class without a conversion ratio"
DIFFER = "currencies differ"
# A trace states at most 256 terms, and a class needs up to three: shares, price and ratio.
MAX_CLASSES = 80
_ISSUER_REPORT = "issuer_report"
# The labels of a market source: a price typed from a report or projected is no closing price.
_PRICE_LABELS = ("provider_api", "reviewed_filing")
# The version of the statement set names the report the statements are about.
_BOUND = "share-classes."
# The place of a report type in the report cycle among reports of one period end.
_CYCLE = {"quarterly": 0, "half_year": 0, "annual": 1}


@dataclass(frozen=True)
class ShareClass:
    """One share class ready to be valued: its anchored share count and the price that values it."""

    name: str
    count: ObservationV2
    price: ObservationV2  # its own closing price, or that of the listed class its ratio names
    ratio: Decimal | None  # listed-class shares per share of an unlisted class; none for a listed class
    stated_by: tuple[str, ...]  # the assumptions that say how the class is valued


@dataclass(frozen=True)
class MarketReading:
    """What the market value was given. With `reasons`, `classes` may not be used."""

    observation_date: date
    report_id: str | None  # the latest report, which the share counts were read from
    classes: tuple[ShareClass, ...]  # in class name order
    provider: tuple[ObservationV2, ...]  # the provider's capitalization on the observation date; compared only
    reasons: tuple[str, ...]
    currencies: tuple[str, ...]  # of the prices that can value a class, also with no market value built (decision 88)


def read_market(inputs: InputSnapshotV2, assumptions: AssumptionSet) -> MarketReading:
    """Read the share classes with their counts and prices, or every reason the market value cannot be built."""
    issuer = dict(inputs.provenance.query).get("entity_id")
    observed = inputs.cutoff.observation_date
    tables = {table.table_id: table.rows for table in inputs.tables}
    reasons: list[str] = []
    own_counts = _own(tables.get(SHARE_COUNTS, ()), issuer, "Share counts", True, reasons)
    report_id, counts = _share_counts(own_counts, observed, reasons)
    market = _own(tables.get(MARKET, ()), issuer, "Market rows", False, reasons)
    prices = _prices(market, observed, reasons)
    by_id = {item.assumption_id: item for item in assumptions.assumptions}
    listed = _listed(by_id, reasons)
    # A ratio name with more than one dot after its prefix names a class with a dot on one side or the
    # other (decision 97). The name does not say which, so the assumption is refused by its name.
    reasons += [f"Assumption '{name}' names a share class with a dot; a class name holds no dot"
                for name in sorted(by_id) if name.startswith(RATIO) and name.removeprefix(RATIO).count(".") > 1]
    if report_id is not None and assumptions.version != _BOUND + report_id:
        reasons.append(f"The share-class statements are bound to '{assumptions.version}' and the share counts are "
                       f"read from the latest report: the statements must be bound to it as '{_BOUND}{report_id}'")
    if not counts:
        reasons.append(f"{MISSING}: table '{SHARE_COUNTS}' holds no share count that is read")
    priced = {row.metric_id.removeprefix(PRICE) for row in market if row.metric_id.startswith(PRICE)}
    where = f"report {report_id}" if report_id else f"table '{SHARE_COUNTS}'"
    classes = []
    for name in sorted({*counts, *listed, *priced}):
        if name not in counts:
            reasons.append(f"{MISSING}: share class '{name}' has a listed statement or a price "
                           f"and no share count in {where}")
            continue
        valued = _share_class(name, counts[name], listed, prices, by_id, observed, reasons)
        if valued is not None:
            classes.append(valued)
    reasons += _class_faults(classes)
    if len(counts) > MAX_CLASSES:
        reasons.append(f"The latest report states {len(counts)} share classes, more than the {MAX_CLASSES} "
                       "whose shares, price and ratio one trace can state")
    provider = tuple(row for row in market if row.metric_id == PROVIDER and row.observation_date == observed)
    # A class stated unlisted is valued at the price of a listed class; a price row of its own values nothing.
    currencies = sorted({str(price.context.currency) for name, price in prices.items()
                         if price is not None and listed.get(name) is not False})
    return MarketReading(observed, report_id, tuple(classes), provider, tuple(reasons), tuple(currencies))


def _class_faults(classes: list[ShareClass]) -> list[str]:
    """Why classes that can each be valued cannot be added to one market value."""
    faults = []
    currencies = sorted({str(item.price.context.currency) for item in classes})
    if len(currencies) > 1:
        faults.append(f"{DIFFER}: the share classes are priced in {', '.join(currencies)}, "
                      "so their values are not added")
    return faults


def _own(rows: tuple[ObservationV2, ...], issuer: str | None, what: str, labelled: bool,
         reasons: list[str]) -> list[ObservationV2]:
    """The rows of the snapshot's own issuer in record order; with `labelled`, only those typed from its report."""
    own, foreign, mislabelled = [], [], []
    for row in sorted(rows, key=lambda row: row.record_id):
        if row.entity_id != issuer:
            foreign.append(row.record_id)
        elif labelled and row.capture != _ISSUER_REPORT:
            # A provider's share count would check the provider's capitalization against itself.
            mislabelled.append(row.record_id)
        else:
            own.append(row)
    if foreign:
        reasons.append(f"{what} of an issuer other than the snapshot's own are not read: {', '.join(foreign)}")
    if mislabelled:
        reasons.append(f"{what} that are not labelled '{_ISSUER_REPORT}' are not read: {', '.join(mislabelled)}")
    return own


def _share_counts(rows: list[ObservationV2], observed: date,
                  reasons: list[str]) -> tuple[str | None, dict[str, ObservationV2]]:
    """The latest report among the share counts and its count per class."""
    by_report: dict[str, list[ObservationV2]] = {}
    for row in rows:
        name, _, report_id = row.metric_id.partition("@")
        fault = _count_fault(row, name, report_id)
        if fault is None:
            by_report.setdefault(report_id, []).append(row)
        else:
            reasons.append(fault)
    report_id = _latest(by_report, reasons)
    counts: dict[str, ObservationV2] = {}
    held: dict[str, list[ObservationV2]] = {}
    for row in by_report.get(report_id or "", ()):
        held.setdefault(row.metric_id.partition("@")[0].removeprefix(SHARES), []).append(row)
    for name, found in held.items():
        if len(found) > 1:
            reasons.append(f"Report {report_id} states {len(found)} share counts of class '{name}' "
                           "where one is expected")
        else:
            counts[name] = found[0]
    if report_id is not None:
        reasons += _look_ahead(report_id, counts, observed) + _left_behind(report_id, by_report, held)
    return report_id, counts


def _look_ahead(report_id: str, counts: dict[str, ObservationV2], observed: date) -> list[str]:
    """Why the share counts could not have been known on the observation date (decision 84)."""
    faults = []
    ended, _ = _place(report_id) or (observed, 0)
    if ended > observed:
        faults.append(f"The latest report {report_id} ends on {ended}, after the observation date {observed}, "
                      "so its share counts could not have been known on that date")
    faults += [f"Share count '{row.metric_id}' is dated {row.observation_date}, after the observation date {observed}"
               for row in counts.values() if row.observation_date > observed]
    return faults


def _left_behind(report_id: str, by_report: dict[str, list[ObservationV2]], latest: dict[str, object]) -> list[str]:
    """The classes an earlier report counts and the latest does not: the classes follow the latest report."""
    faults = []
    for other, rows in sorted(by_report.items()):
        names = sorted({row.metric_id.partition("@")[0].removeprefix(SHARES) for row in rows} - latest.keys())
        if other != report_id and names:
            quoted = ", ".join(f"'{name}'" for name in names)
            faults.append(f"Report {other} counts share class {quoted}, which the latest report {report_id} "
                          "does not count; share classes follow the latest report")
    return faults


def _count_fault(row: ObservationV2, name: str, report_id: str) -> str | None:
    """Why a row of the share-count table is no usable share count of a class; none when it is."""
    context = row.context
    if not name.startswith(SHARES) or name == SHARES or not report_id:
        return f"Table '{SHARE_COUNTS}' holds '{row.metric_id}', which is no share count of a class from a report"
    if "." in name.removeprefix(SHARES):
        # A class name holds no dot (decision 97): the row is not read as a share count of the class.
        return (f"Share count '{row.metric_id}' names share class '{name.removeprefix(SHARES)}' with a dot; "
                "a class name holds no dot")
    if _place(report_id) is None:
        return (f"Share count '{row.metric_id}' names the report '{report_id}', which is not a report type "
                "and a period end such as annual.2025-12-31")
    if (context.unit, context.basis, context.quantity) != ("shares", "balance", "stock"):
        return (f"Row '{row.metric_id}' is not a balance of shares outstanding: unit 'shares', kind 'balance', "
                "a stock on its balance date")
    if row.value is None or row.value < 0:
        stated = "states no value" if row.value is None else f"is negative ({row.value:f})"
        return f"Share count '{row.metric_id}' {stated}; shares outstanding are zero or positive"
    return None


def _place(report_id: str) -> tuple[date, int] | None:
    """Where a report stands in the report cycle: its period end, then interim before annual."""
    kind, _, ended = report_id.partition(".")
    try:
        return (date.fromisoformat(ended), _CYCLE[kind])
    except (KeyError, ValueError):
        return None


def _latest(by_report: dict[str, list[ObservationV2]], reasons: list[str]) -> str | None:
    """The latest report: by publication date when every report states one, otherwise by the report cycle."""
    stamps = {report_id: {row.published_at for row in rows} for report_id, rows in by_report.items()}
    dated = all(len(found) == 1 and None not in found for found in stamps.values())

    def order(report_id: str) -> tuple[object, ...]:
        published = tuple(stamps[report_id]) if dated else ()
        return (*published, *(_place(report_id) or ()))

    ordered = sorted(by_report, key=order)
    if len(ordered) > 1 and order(ordered[-1]) == order(ordered[-2]):
        reasons.append(f"The share counts come from reports {ordered[-2]} and {ordered[-1]}, "
                       "and neither is later than the other")
        return None
    return ordered[-1] if ordered else None


def _prices(market: list[ObservationV2], observed: date, reasons: list[str]) -> dict[str, ObservationV2 | None]:
    """The closing price of the observation date per class; none for a class whose price cannot be used."""
    # A price row names its class whatever its day (decision 100), and a class name holds no dot (decision 97).
    dotted = sorted({row.metric_id.removeprefix(PRICE) for row in market
                     if row.metric_id.startswith(PRICE) and "." in row.metric_id.removeprefix(PRICE)})
    reasons += [f"Row '{PRICE}{name}' names share class '{name}' with a dot; a class name holds no dot"
                for name in dotted]
    held: dict[str, list[ObservationV2]] = {}
    for row in market:
        # A price of another day is not the closing price on the observation date and is not read.
        if (row.metric_id.startswith(PRICE) and row.observation_date == observed
                and row.metric_id.removeprefix(PRICE) not in dotted):
            held.setdefault(row.metric_id.removeprefix(PRICE), []).append(row)
    prices: dict[str, ObservationV2 | None] = {}
    for name, rows in held.items():
        fault = _price_fault(rows)
        if fault is not None:
            reasons.append(fault)
        prices[name] = rows[0] if fault is None else None
    return prices


def _price_fault(rows: list[ObservationV2]) -> str | None:
    row = rows[0]
    if len(rows) > 1:
        return (f"Table '{MARKET}' holds {len(rows)} rows of '{row.metric_id}' on the observation date "
                "where one closing price is expected")
    if row.context.unit != "currency_per_share" or row.context.currency is None:
        return (f"Row '{row.metric_id}' is not a closing price per share in a currency: "
                "unit 'currency_per_share' with its currency")
    if row.capture not in _PRICE_LABELS:
        return (f"Row '{row.metric_id}' is labelled '{row.capture}'; a closing price is read only from a row "
                f"labelled '{_PRICE_LABELS[0]}' or '{_PRICE_LABELS[1]}'")
    if row.value is None or row.value <= 0:
        # A price of zero would value a class at nothing and reads as a missing quote, not as a price.
        stated = "states no value" if row.value is None else "is zero" if row.value == 0 else f"is negative ({row.value:f})"
        return f"Closing price '{row.metric_id}' of share class '{row.metric_id.removeprefix(PRICE)}' {stated}"
    return None


def _listed(by_id: dict[str, Assumption], reasons: list[str]) -> dict[str, bool | None]:
    """Per class whether it is stated listed; none when the statement cannot be used."""
    listed: dict[str, bool | None] = {}
    for name, item in sorted(by_id.items()):
        if not name.startswith(LISTED):
            continue
        if "." in name.removeprefix(LISTED):
            # A class name holds no dot (decision 97). The statement still names the class (decision 100),
            # which has no share count that is read, so the market value is missing as well.
            reasons.append(f"Assumption '{name}' names share class '{name.removeprefix(LISTED)}' with a dot; "
                           "a class name holds no dot")
        usable = item.origin == "user_supplied" and item.value_type == "boolean"
        if not usable:
            reasons.append(f"Assumption '{name}' must be a boolean value supplied by its owner")
        listed[name.removeprefix(LISTED)] = item.value is True if usable else None
    return listed


def _share_class(name: str, count: ObservationV2, listed: dict[str, bool | None],
                 prices: dict[str, ObservationV2 | None], by_id: dict[str, Assumption], observed: date,
                 reasons: list[str]) -> ShareClass | None:
    """The class with the price that values it, or none with the reason added to `reasons`."""
    if name not in listed:
        reasons.append(f"{MISSING}: share class '{name}' has a share count and no '{LISTED}{name}' statement "
                       "saying whether it is listed")
        return None
    if listed[name] is None:
        return None
    priced_as, ratio, stated_by = name, None, (LISTED + name,)
    if not listed[name]:
        found = _ratio(name, listed, by_id, reasons)
        if found is None:
            return None
        priced_as, ratio = found
        stated_by = (LISTED + name, f"{RATIO}{name}.{priced_as}")
    if priced_as not in prices:
        if ratio is None:
            reasons.append(f"{MISSING}: listed share class '{name}' has no closing price on {observed}")
        # For an unlisted class the listed class it converts into states the missing price itself.
        return None
    price = prices[priced_as]
    return None if price is None else ShareClass(name, count, price, ratio, stated_by)


def _ratio(name: str, listed: dict[str, bool | None], by_id: dict[str, Assumption],
           reasons: list[str]) -> tuple[str, Decimal] | None:
    """The listed class an unlisted class converts into and the ratio; none with the reason added."""
    prefix = f"{RATIO}{name}."
    found = sorted(item for item in by_id if item.startswith(prefix))
    if not found:
        reasons.append(f"{NO_RATIO}: share class '{name}' is stated unlisted and no '{prefix}<listed class>' "
                       "is supplied")
        return None
    if len(found) > 1:
        reasons.append(f"Share class '{name}' has more than one conversion ratio: {', '.join(found)}")
        return None
    item, priced_as = by_id[found[0]], found[0].removeprefix(prefix)
    if "." in priced_as:
        # The listed class is named with a dot: the assumption was refused above by its name (decision 97).
        return None
    if item.origin != "user_supplied" or item.value_type != "decimal" or not isinstance(item.value, Decimal):
        reasons.append(f"Assumption '{found[0]}' of share class '{name}' must be a decimal value "
                       "supplied by its owner")
        return None
    if item.value <= 0:
        reasons.append(f"The conversion ratio '{found[0]}' of share class '{name}' must be positive "
                       f"and is {item.value:f}")
        return None
    if listed.get(priced_as) is not True:
        reasons.append(f"The conversion ratio of share class '{name}' names '{priced_as}', "
                       "which is not stated as a listed class")
        return None
    return priced_as, item.value
