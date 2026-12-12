"""Resolve alternatives from the reviewed register or a server-owned OpenBB reader."""

import json
import re
from collections.abc import Awaitable, Callable
from hashlib import sha256
from urllib.parse import quote

from .contracts import Candidates, Query
from .evidence import Candidate, Listing, Missing, Reference, Series
from .registry import CORE, FMP

Row = dict[str, object]
Read = Callable[[str, Row], Awaitable[list[Row]]]
_SEARCH, _PROFILE, _ = FMP.routes
_SYMBOL = re.compile(r"[A-Z0-9][A-Z0-9.-]{0,39}")
_VENUES = {
    "Nasdaq Global Select": "NASDAQ",
    "New York Stock Exchange": "NYSE",
    "New York Stock Exchange Arca": "NYSE_ARCA",
    "NYSE Arca": "NYSE_ARCA",
}
_TYPES = {"etf": "fund", "fund": "fund", "stock": "stock", "equity": "stock"}
_UNKNOWN_CLASS = Missing(reason="Share class absent from listing metadata.")


def _registered(query: Query) -> list[Candidate]:
    matches = []
    for source in CORE.values():
        item = source.candidate
        role = "macro" if isinstance(item, Series) else "equities"
        labels = [item.identifier, source.institution]
        if isinstance(item, Reference):
            role = "commodities"
            labels.extend((item.grade, item.location))
        if isinstance(item, Listing):
            labels.append(item.issuer)
            if isinstance(item.exposure, str):
                role = "commodities"
                labels.append(item.exposure)
        if role == "equities" and query.text.strip().upper() != item.identifier:
            continue
        if role == query.role and any(
            query.text.strip().casefold() in label.casefold()
            for label in labels
            if isinstance(label, str)
        ):
            matches.append(item)
    return matches[: query.limit]


def _one(*values: object) -> str | None:
    present = [v for v in values if v is not None]
    if not present:
        return None
    if not all(isinstance(v, str) and v.strip() and v == present[0] for v in present):
        raise ValueError("Invalid or conflicting listing metadata.")
    return present[0]


def _exchange(search: Row, profile: Row) -> str:
    venues = []
    for value in (
        search.get("exchange"),
        search.get("exchange_short_name"),
        profile.get("stock_exchange"),
    ):
        if value is not None:
            code = _one(value)
            venues.append(_VENUES.get(code, code))
    venue = _one(*venues)
    if not venue or not re.fullmatch(r"[A-Z0-9_]+", venue):
        raise ValueError("Unsupported venue.")
    return venue


def _instrument(search: Row, profile: Row) -> str | Missing:
    flags = (profile.get("is_etf"), profile.get("is_fund"))
    if any(v is not None and type(v) is not bool for v in flags):
        raise ValueError("Invalid profile flags.")
    implied = "fund" if any(flags) else "stock" if flags == (False, False) else None
    types = []
    for row in (search, profile):
        label = _one(row.get("instrument_type"))
        if label:
            if label.lower() not in _TYPES:
                raise ValueError("Unsupported instrument.")
            types.append(_TYPES[label.lower()])
    return _one(*types, implied) or Missing(reason="No instrument type supplied.")


def _valid_isin(value: str) -> bool:
    if not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}[0-9]", value):
        return False
    digits = "".join(str(int(char, 36)) for char in value)
    total = 0
    for i, digit in enumerate(reversed(digits)):
        weight = 2 if i % 2 else 1
        tens, ones = divmod(int(digit) * weight, 10)
        total += tens + ones
    return total % 10 == 0


def _identifiers(
    search: Row, profile: Row
) -> tuple[str | None, str | None, str | None]:
    listing = _one(search.get("listing_id"), profile.get("listing_id"))
    if listing:
        exchange = _one(search.get("exchange_short_name") or search.get("exchange"))
        if (
            not exchange
            or listing
            != f"fmp:symbol:{search['symbol']}:exchange:{quote(exchange, safe='')}"
        ):
            raise ValueError("Invalid FMP listing reference.")
    isin = _one(search.get("isin"), profile.get("isin"))
    if isin and not _valid_isin(isin):
        raise ValueError("Invalid ISIN.")
    cik = _one(search.get("cik"), profile.get("cik"))
    if cik and not re.fullmatch(r"[0-9]{1,10}", cik):
        raise ValueError("Invalid CIK.")
    return listing, isin, cik


def _match(search: Row, profile: Row) -> Listing:
    symbol = search["symbol"]
    if profile.get("symbol") != symbol:
        raise ValueError("Profile symbol mismatch.")
    venue = _exchange(search, profile)
    currency = _one(search.get("currency"), profile.get("currency"))
    issuer = _one(search.get("name"), profile.get("name"))
    if not issuer or not currency:
        raise ValueError("Missing issuer or currency.")
    listing, isin, cik = _identifiers(search, profile)
    share = _one(search.get("share_class"), profile.get("share_class"))
    instrument = _instrument(search, profile)
    # A renamed issuer or newly identified class needs a new explicit selection.
    attributes = [
        listing,
        isin,
        cik,
        issuer,
        share,
        instrument if isinstance(instrument, str) else None,
    ]
    identity = sha256(json.dumps(attributes).encode()).hexdigest()
    # The exchange-qualified FMP reference alone cannot distinguish share classes.
    if listing and isin:
        identity = f"identified:{identity}"
    return Listing(
        kind="listing",
        provider=FMP.provider,
        identifier=symbol,
        ticker=symbol,
        key=f"fmp:{venue}:{symbol}:{currency}:{identity}",
        issuer=issuer,
        exchange=venue,
        currency=currency,
        instrument_type=instrument,
        share_class=share or _UNKNOWN_CLASS,
        exposure=Missing(reason="Exposure has no register entry."),
    )


def _unique(search: Row, profiles: list[Row]) -> Listing | None:
    matches = []
    for profile in profiles:
        try:
            matches.append(_match(search, profile))
        except ValueError:
            continue
    return matches[0] if len(matches) == 1 else None


async def _discover(query: Query, read: Read) -> list[Listing]:
    text = query.text.strip()
    modes = (True, False) if _SYMBOL.fullmatch(text.upper()) else (False,)
    for is_symbol in modes:
        rows = await read(
            _SEARCH,
            {
                "provider": FMP.provider,
                "query": text,
                "is_symbol": is_symbol,
                "limit": query.limit,
            },
        )
        if rows:
            break
    profiles = {}
    alternatives = {}
    for row in rows[: query.limit]:
        symbol = row.get("symbol")
        if not isinstance(symbol, str) or not _SYMBOL.fullmatch(symbol):
            continue
        if symbol not in profiles:
            profiles[symbol] = await read(
                _PROFILE, {"provider": FMP.provider, "symbol": symbol}
            )
        item = _unique(row, profiles[symbol])
        if item:
            alternatives[item.key] = item
    return list(alternatives.values())


async def resolve(
    payload: object, read: Read, *, deployment: bool = False, principal: bool = False
) -> Candidates:
    """The gateway supplies independent access decisions and a budgeted results reader."""
    query = Query.model_validate(payload)
    if not re.fullmatch(r"[\w .,'&()+-]+", query.text):
        raise ValueError("Unsupported search text.")
    items = []
    if deployment is True and principal is True:
        items = _registered(query)
        if query.role == "equities" and not items:
            items = await _discover(query, read)
    return Candidates(
        schema_version=query.schema_version,
        guide_sha256=query.guide_sha256,
        candidates=tuple(items),
    )
