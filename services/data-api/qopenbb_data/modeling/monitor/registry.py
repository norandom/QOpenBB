"""Reviewed source semantics for monitor acquisition. Access requires separate proof."""

import re
from datetime import date, time, timedelta
from importlib.resources import files
from types import MappingProxyType
from typing import Literal

from pydantic import PositiveInt

from .evidence import (
    Calendar,
    Candidate,
    Currency,
    Key,
    Listing,
    Missing,
    Record,
    Reference,
    Series,
    Text,
)

FRED_NOTICE = (
    "This product uses the FRED® API but is not endorsed or certified by the "
    "Federal Reserve Bank of St. Louis."
)
DAILY = "Daily"
WEEKLY = "Weekly, Ending Friday"
NO_CALENDAR = Missing(reason="No reviewed calendar for this source and interval.")
NO_RELEASE = Missing(reason="Publication schedule unverified.")


class _Schedule(Record):
    revision: Text
    start: date
    end: date
    zone: Text
    venues: dict[Key, Text]
    holidays: tuple[date, ...]
    regular_close: time
    early_close: time
    early_dates: tuple[date, ...]
    week_ending_friday: dict[Key, Text]
    h15_reference: Text
    h15_method: Text
    h15_release_date: date
    h15_headings: tuple[date, ...]
    h15_release: Text
    nfci_release: Text
    nfci_reference: Text
    delay_seconds: Missing


_RULES = _Schedule.model_validate_json(
    files(__package__).joinpath("calendars.json").read_bytes()
)


class Feed(Record):
    provider: Literal["fred", "fmp"]
    operations: tuple[tuple[Text, tuple[Key, ...]], ...]
    max_symbols: int = 1
    max_rows: int
    max_years: int | Missing
    requests_per_minute: PositiveInt | Missing = Missing(
        reason="Requires a verified plan quota."
    )
    entitlement: Missing = Missing(
        reason="Deployment and principal access require verification."
    )
    delay_seconds: Missing = _RULES.delay_seconds

    @property
    def routes(self) -> tuple[str, ...]:
        return tuple(path for path, _ in self.operations)

    def cost(self, route: str) -> int:
        """Reserve provider calls for a single uncached operation."""
        for path, charges in self.operations:
            if route == path:
                return len(charges)
        raise ValueError("Unregistered provider route.")

    @property
    def scheduled_refresh_budget_known(self) -> bool:
        return not isinstance(self.requests_per_minute, Missing)


FMP = Feed(
    provider="fmp",
    operations=(
        ("/api/v1/equity/search", ("search",)),
        ("/api/v1/equity/profile", ("profile",)),
        ("/api/v1/equity/price/historical", ("history",)),
    ),
    max_rows=5000,
    max_years=5,
)
FRED = Feed(
    provider="fred",
    operations=(("/api/v1/economy/fred_series", ("metadata", "observations")),),
    max_rows=100_000,
    max_years=Missing(reason="History depth depends on the series."),
)
FEEDS = MappingProxyType({feed.provider: feed for feed in (FMP, FRED)})


class SourceTerms(Record):
    institution: Text
    rights: Text
    permitted_uses: tuple[Literal["attributed_display"], ...] = ()
    notice: Text | None = None
    redistribution: Missing = Missing(reason="Redistribution rights unverified.")
    vintage: Missing = Missing(
        reason="Historical availability requires dated source evidence."
    )
    field: Key
    unit: Text
    currency: Currency | Missing
    basis: Text
    cadence: Text
    seasonal_adjustment: Text | Missing
    calendar: Key | Missing
    release: Text | Missing = NO_RELEASE


class Source(SourceTerms):
    candidate: Candidate

    @property
    def feed(self) -> Feed:
        return FEEDS[self.candidate.provider]


def _calendar(key: str, weekly: bool) -> Calendar:
    rules = _RULES
    holidays = () if weekly else rules.holidays
    days = (
        rules.start + timedelta(days=n)
        for n in range((rules.end - rules.start).days + 1)
    )
    # A weekly reference period can end on a market holiday.
    weekdays = (4,) if weekly else range(5)
    return Calendar(
        key=key,
        revision=rules.revision,
        zone=rules.zone,
        start=rules.start,
        end=rules.end,
        cadence=WEEKLY if weekly else DAILY,
        sessions=tuple(
            d for d in days if d.weekday() in weekdays and d not in holidays
        ),
        holidays=holidays,
        delay_seconds=rules.delay_seconds,
    )


_CALENDARS = {
    "DFII10": Calendar(
        key="DFII10",
        revision=_RULES.revision,
        zone=_RULES.zone,
        cadence=DAILY,
        start=_RULES.h15_headings[0],
        end=_RULES.h15_headings[-1],
        sessions=_RULES.h15_headings,
        holidays=(),
        delay_seconds=_RULES.delay_seconds,
    ),
    **{venue: _calendar(venue, False) for venue in _RULES.venues},
    **{series: _calendar(series, True) for series in _RULES.week_ending_friday},
}


def calendar_for(key: str | Missing, start: date, end: date) -> Calendar | Missing:
    calendar = _CALENDARS.get(key) if isinstance(key, str) else None
    if calendar and calendar.start <= start <= end <= calendar.end:
        return calendar
    return NO_CALENDAR


def session_close(calendar: Calendar, day: date) -> time | Missing:
    if (
        calendar.key not in _RULES.venues
        or calendar != _CALENDARS[calendar.key]
        or day not in calendar.sessions
    ):
        return Missing(reason="No covered venue close.")
    return _RULES.early_close if day in _RULES.early_dates else _RULES.regular_close


def listing_terms(exchange, currency) -> SourceTerms:
    return SourceTerms(
        institution="Financial Modeling Prep",
        rights="provider-licensed",
        field="close",
        unit="currency/share",
        currency=currency,
        basis="splits_only",
        cadence=DAILY,
        seasonal_adjustment=Missing(reason="Listing close."),
        calendar=exchange if exchange in _RULES.venues else NO_CALENDAR,
    )


def _listing(candidate: Listing) -> Source:
    terms = listing_terms(candidate.exchange, candidate.currency)
    return Source(candidate=candidate, **terms.model_dump())


def stock_source(candidate: Listing) -> Source:
    """Apply policy after server-side resolution. No listing or access proof is issued here."""
    attributes = (
        candidate.exchange,
        candidate.issuer,
        candidate.currency,
    )
    prefix = (
        f"fmp:{candidate.exchange}:{candidate.ticker}:{candidate.currency}:identified:"
    )
    qualified = re.fullmatch(re.escape(prefix) + r"[0-9a-f]{64}", candidate.key)
    if (
        candidate.provider != "fmp"
        or candidate.instrument_type != "stock"
        or any(isinstance(item, Missing) for item in attributes)
        or candidate.identifier != candidate.ticker
        or candidate.key == candidate.ticker
        or (isinstance(candidate.share_class, Missing) and not qualified)
    ):
        raise ValueError("Expected a resolved FMP stock listing.")
    return _listing(candidate)


def _fund(symbol: str, name: str) -> Source:
    return _listing(
        Listing(
            kind="listing",
            provider="fmp",
            key=f"fmp:NYSE_ARCA:{symbol}:USD:fund",
            ticker=symbol,
            identifier=symbol,
            issuer=name,
            exchange="NYSE_ARCA",
            currency="USD",
            instrument_type="fund",
            share_class=Missing(
                reason="No separate fund class in the coverage record."
            ),
            exposure={"GLD": "bullion", "DBC": "futures"}.get(
                symbol, Missing(reason="Exposure unreviewed.")
            ),
        )
    )


_BOARD = "Board of Governors of the Federal Reserve System (US)"
_ST_LOUIS = "Federal Reserve Bank of St. Louis"
_EIA = "U.S. Energy Information Administration"
_NSA = "Not Seasonally Adjusted"


def _fred(symbol: str, institution: str, unit: str) -> Source:
    weekly = symbol in _RULES.week_ending_friday
    cadence = WEEKLY if weekly else DAILY
    identity = {"key": f"fred:{symbol}", "provider": "fred", "identifier": symbol}
    unknown = Missing(reason="The reviewed source does not establish this attribute.")
    if institution == _EIA:
        wti = symbol == "DCOILWTICO"
        candidate = Reference(
            kind="reference",
            **identity,
            classification=unknown if wti else "physical",
            location="Cushing, Oklahoma" if wti else "Henry Hub",
            grade="West Texas Intermediate" if wti else unknown,
            convention=unknown if wti else "spot",
        )
    else:
        candidate = Series(
            kind="series", **identity, cadence=cadence, seasonal_adjustment=_NSA
        )
    return Source(
        candidate=candidate,
        institution=institution,
        rights="Public Domain: Citation Requested"
        if institution in (_BOARD, _EIA)
        else "Copyrighted: Citation Required",
        permitted_uses=("attributed_display",),
        notice=FRED_NOTICE,
        field=symbol,
        unit=unit,
        currency="USD" if institution == _EIA else Missing(reason="Rate or index."),
        basis="native",
        cadence=cadence,
        seasonal_adjustment=_NSA,
        calendar=symbol if symbol in _CALENDARS else NO_CALENDAR,
        release={"NFCI": _RULES.nfci_release, "DFII10": _RULES.h15_release}.get(
            symbol, NO_RELEASE
        ),
    )


CORE = MappingProxyType(
    {
        "DFII10": _fred("DFII10", _BOARD, "Percent"),
        "T10Y2Y": _fred("T10Y2Y", _ST_LOUIS, "Percent"),
        "T10YIE": _fred("T10YIE", _ST_LOUIS, "Percent"),
        "DTWEXBGS": _fred("DTWEXBGS", _BOARD, "Index Jan 2006=100"),
        "STLFSI4": _fred("STLFSI4", _ST_LOUIS, "Index"),
        "NFCI": _fred("NFCI", "Federal Reserve Bank of Chicago", "Index"),
        "DCOILWTICO": _fred("DCOILWTICO", _EIA, "Dollars per Barrel"),
        "DHHNGSP": _fred("DHHNGSP", _EIA, "Dollars per Million BTU"),
        "SPY": _fund("SPY", "State Street SPDR S&P 500 ETF"),
        "XLK": _fund("XLK", "State Street Technology Select Sector SPDR ETF"),
        "XLE": _fund("XLE", "State Street Energy Select Sector SPDR ETF"),
        "XLB": _fund("XLB", "State Street Materials Select Sector SPDR ETF"),
        "DBC": _fund("DBC", "Invesco DB Commodity Index Tracking Fund"),
        "GLD": _fund("GLD", "SPDR Gold Shares"),
    }
)
