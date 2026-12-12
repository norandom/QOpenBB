"""Acquire one issuer's annual evidence through the installed data API."""

import asyncio
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from functools import partial
from math import isfinite
from threading import Event
from time import monotonic
from typing import Literal
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import TypeAdapter

from ..contracts.common import Currency, Identifier, parse_financial_date
from ..contracts.equity_capture import IssuerPerimeter, IssuerReportFact, ProviderFact
from ..contracts.equity_evidence import EvidenceBundle, ListingProfile
from ..contracts.inputs import EvaluationCutoff
from .acquisition import AcquisitionError, Transport, _remaining, _valid_origin
from .issuer_acquisition_http import RouteCapture, decode_capture, fetch
from .issuer_acquisition_statements import STATEMENT_ROUTES, StatementHistory, statement_history

_EQUITY = "/api/v1/equity"
_PROFILE = "/profile"
_PRICE = "/price/historical"
_MARKET_CAP = "/fundamental/historical_market_cap"
_ROUTES = {_PROFILE, _PRICE, _MARKET_CAP, *STATEMENT_ROUTES.values()}
_SYMBOL = re.compile(r"[A-Za-z0-9^][A-Za-z0-9.^_/-]{0,49}")
_INCOMPATIBLE_SECTORS = {"financial", "financials", "financial services", "finance"}
_INCOMPATIBLE_INDUSTRIES = re.compile(
    r"^(?:banks?\b|insurance\b|insurers?\b|reits?\b|asset management\b|"
    r"diversified financial\b|financial conglomerates?\b|mortgage finance\b|"
    r"credit services\b|capital markets\b)"
)
_IDENTIFIER = TypeAdapter(Identifier)
_CURRENCY = TypeAdapter(Currency)


@dataclass(frozen=True)
class ListingSpec:
    listing_id: str
    entity_id: str
    symbol: str
    exchange: str
    share_class: str
    session_timezone: str
    accounting_standard: Literal["ifrs", "us_gaap"]
    reporting_currency: str
    perimeter: IssuerPerimeter = "issuer_consolidated"


class IncompatibleIssuer(AcquisitionError):
    """The issuer's operating or capital definitions require a sector model."""

    def __init__(self, sector: str, industry: str):
        self.sector = sector
        self.industry = industry
        super().__init__("invalid_request")
        self.args = (
            f"Withheld industrial-company annual FCF for {sector} / {industry} because this "
            "classification requires a distinct treatment of operating working capital or financing.",
        )


@dataclass(frozen=True)
class _Profile:
    trading_currency: str
    industry_classification: str


@dataclass(frozen=True)
class _Acquisition:
    listings: tuple[ListingSpec, ...]
    cutoff: EvaluationCutoff
    owner_id: str
    statement_limit: int
    include_market_cap: bool
    report_facts: tuple[IssuerReportFact, ...]


class IssuerAcquisition:
    """Freeze raw provider facts and optional parsed issuer-report facts."""

    def __init__(
        self, base_url: str, *, timeout_seconds: float = 30, transport: Transport | None = None,
    ) -> None:
        if not isinstance(base_url, str) or not _valid_origin(base_url):
            raise ValueError("Configure an HTTP or HTTPS data API origin.")
        if not isfinite(timeout_seconds) or not 0 < timeout_seconds <= 30:
            raise ValueError("Set the acquisition timeout above zero and at most 30 seconds.")
        self._origin = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._transport = fetch if transport is None else transport

    def acquire_bundle(
        self,
        listings: tuple[ListingSpec, ...],
        cutoff: EvaluationCutoff,
        *,
        owner_id: str,
        include_market_cap: bool = False,
        statement_limit: int = 5,
        report_facts: tuple[IssuerReportFact, ...] = (),
        deadline: float | None = None,
        cancel: Event | None = None,
    ) -> EvidenceBundle:
        """Acquire synchronously. Async callers can run this method in a worker thread."""
        try:
            request = _Acquisition(tuple(listings), cutoff, owner_id, statement_limit, include_market_cap,
                                   tuple(report_facts))
            _validate_request(request)
            local = monotonic() + self._timeout_seconds
            if deadline is not None:
                if not isfinite(deadline):
                    raise ValueError("Invalid acquisition deadline.")
                local = min(local, deadline)
        except (TypeError, ValueError, ZoneInfoNotFoundError):
            raise AcquisitionError("invalid_request") from None
        return asyncio.run(self._acquire(request, local, cancel))

    async def _acquire(self, request: _Acquisition, deadline: float, cancel: Event | None) -> EvidenceBundle:
        checkpoint = partial(_remaining, deadline, cancel)
        capture = partial(self._capture, checkpoint, cancel)
        try:
            async with asyncio.timeout(checkpoint()):
                bundle = await _assemble(request, capture)
                checkpoint()
                return bundle
        except TimeoutError:
            raise AcquisitionError("timeout") from None
        except (TypeError, ValueError, ArithmeticError, RecursionError):
            raise AcquisitionError("invalid_response") from None
        except OSError:
            raise AcquisitionError("upstream") from None

    async def _capture(self, checkpoint, cancel, route, symbol, **parameters) -> RouteCapture | None:
        checkpoint()
        if route not in _ROUTES:
            raise AcquisitionError("invalid_request")
        query = tuple(sorted({"provider": "fmp", "symbol": symbol.upper(), **parameters}.items()))
        endpoint = _EQUITY + route
        task = asyncio.ensure_future(self._transport(self._origin + endpoint, query))
        try:
            while True:
                checkpoint()
                done, _ = await asyncio.wait((task,), timeout=0.05 if cancel is not None else None)
                if done:
                    return decode_capture(task.result(), endpoint, query, checkpoint)
        except LookupError:
            return None
        except AcquisitionError as exc:
            if exc.code != "missing_data":
                raise
            return None
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)


def _validate_request(request: _Acquisition) -> None:
    _IDENTIFIER.validate_python(request.owner_id)
    if (
        not 1 <= len(request.listings) <= 64
        or type(request.statement_limit) is not int or request.statement_limit < 4
        or type(request.include_market_cap) is not bool
        or not isinstance(request.cutoff, EvaluationCutoff)
        or not request.cutoff.decision_at <= min(request.cutoff.evaluated_at, datetime.now(UTC))
    ):
        raise ValueError("Invalid annual evidence request.")
    seen: set[str] = set()
    classes: set[str] = set()
    first = request.listings[0]
    for spec in request.listings:
        if not isinstance(spec, ListingSpec):
            raise TypeError("Expected a listing specification.")
        for field in (spec.listing_id, spec.entity_id, spec.exchange, spec.share_class, spec.session_timezone):
            _IDENTIFIER.validate_python(field)
        _CURRENCY.validate_python(spec.reporting_currency)
        ZoneInfo(spec.session_timezone)
        if (
            not _SYMBOL.fullmatch(spec.symbol) or "." in spec.share_class
            or spec.listing_id in seen or spec.share_class in classes
            or spec.accounting_standard not in {"ifrs", "us_gaap"}
            or spec.perimeter not in {"issuer_consolidated", "continuing_operations"}
            or (spec.entity_id, spec.accounting_standard, spec.reporting_currency, spec.perimeter)
            != (first.entity_id, first.accounting_standard, first.reporting_currency, first.perimeter)
        ):
            raise ValueError("Each listing must identify one share class of the same issuer.")
        seen.add(spec.listing_id)
        classes.add(spec.share_class)
    if len(request.report_facts) > 10_000 or any(
        not isinstance(fact, IssuerReportFact) or fact.entity_id != first.entity_id
        or (fact.published_at is not None and fact.published_at > request.cutoff.decision_at)
        for fact in request.report_facts
    ):
        raise ValueError("Invalid issuer report facts.")


async def _assemble(request: _Acquisition, capture) -> EvidenceBundle:
    profiles = [
        _profile(await capture(_PROFILE, spec.symbol), spec)
        for spec in request.listings
    ]
    local_dates = tuple(
        request.cutoff.decision_at.astimezone(ZoneInfo(spec.session_timezone)).date()
        for spec in request.listings
    )
    primary = request.listings[0]
    statements = {}
    for statement, route in STATEMENT_ROUTES.items():
        response = await capture(route, primary.symbol, period="annual", limit=str(request.statement_limit))
        if response is not None:
            if len(response.rows) > request.statement_limit:
                raise ValueError("Annual response exceeds the requested row limit.")
            statements[statement] = response
    history = statement_history(
        statements, symbol=primary.symbol.upper(), entity_id=primary.entity_id,
        perimeter=primary.perimeter, observation_date=max(local_dates),
    )
    listings = tuple(
        _listing_profile(spec, profile, history, local_date)
        for spec, profile, local_date in zip(request.listings, profiles, local_dates, strict=True)
    )
    market_facts = await _market_facts(request, capture, listings, local_dates)
    return EvidenceBundle(
        bundle_id=f"issuer-evidence-{uuid4().hex}", acquisition_id=uuid4().hex,
        owner_id=request.owner_id, decision_basis="retained_capture",
        decision_at=request.cutoff.decision_at, evaluated_at=request.cutoff.evaluated_at,
        frozen_at=datetime.now(UTC), listings=listings, provider_facts=history.facts + market_facts,
        report_facts=request.report_facts,
    )


def _profile(capture: RouteCapture | None, spec: ListingSpec) -> _Profile:
    if capture is None or not capture.rows:
        raise AcquisitionError("missing_data")
    if len(capture.rows) != 1:
        raise ValueError("Profile must describe exactly one listing.")
    row = capture.rows[0]
    if row.get("symbol") != spec.symbol.upper() or row.get("stock_exchange") != spec.exchange:
        raise ValueError("Profile identifies a different listing.")
    sector, industry = row.get("sector"), row.get("industry_category")
    if not all(
        isinstance(value, str) and value.isprintable() and value.strip() and len(value) <= 120
        for value in (sector, industry)
    ):
        raise ValueError("Profile is missing an industry classification.")
    if sector.strip().casefold() in _INCOMPATIBLE_SECTORS or _INCOMPATIBLE_INDUSTRIES.match(industry.strip().casefold()):
        raise IncompatibleIssuer(sector, industry)
    return _Profile(_CURRENCY.validate_python(row.get("currency")), f"{sector} / {industry}")


def _listing_profile(spec: ListingSpec, profile: _Profile, history: StatementHistory, cutoff: date) -> ListingProfile:
    latest = next((end for end in reversed(history.ends) if end <= cutoff), None)
    if latest is None:
        raise AcquisitionError("missing_data")
    return ListingProfile(
        listing_id=spec.listing_id, entity_id=spec.entity_id, symbol=spec.symbol.upper(),
        exchange=spec.exchange, share_class=spec.share_class, session_timezone=spec.session_timezone,
        trading_currency=profile.trading_currency, reporting_currency=spec.reporting_currency,
        accounting_standard=spec.accounting_standard, perimeter=spec.perimeter,
        fiscal_year_end=latest, latest_report_id=f"annual.{latest}",
        industry_classification=profile.industry_classification, readiness=history.readiness(cutoff),
    )


async def _market_facts(request: _Acquisition, capture, listings, local_dates) -> tuple[ProviderFact, ...]:
    facts = []
    for listing, ended in zip(listings, local_dates, strict=True):
        query = {"start_date": (ended - timedelta(days=7)).isoformat(), "end_date": ended.isoformat()}
        reply = await capture(_PRICE, listing.symbol, **query)
        fact = _market_fact(reply, listing, ended, price=True)
        if fact is not None:
            facts.append(fact)
    if request.include_market_cap:
        listing, ended = listings[0], local_dates[0]
        query = {"start_date": (ended - timedelta(days=7)).isoformat(), "end_date": ended.isoformat()}
        reply = await capture(_MARKET_CAP, listing.symbol, **query)
        fact = _market_fact(reply, listing, ended, price=False)
        if fact is not None:
            facts.append(fact)
    return tuple(facts)


def _market_fact(
    reply: RouteCapture | None, listing: ListingProfile, cutoff: date, *, price: bool,
) -> ProviderFact | None:
    if reply is None:
        return None
    matches = [
        row for row in reply.rows if parse_financial_date(row.get("date")) == cutoff
    ]
    if len(matches) > 1:
        raise ValueError("Duplicate market observation date.")
    if not matches:
        return None
    row = matches[0]
    if row.get("symbol") not in (None, listing.symbol):
        raise ValueError("Market observation belongs to another listing.")
    field, alias, metric, unit = (
        ("close", "close", f"closing_price.{listing.share_class}", "currency_per_share")
        if price else ("market_cap", "marketCap", "provider_market_capitalization", "currency")
    )
    value = row.get(field)
    if value is None:
        return None
    if not isinstance(value, Decimal):
        raise ValueError("Market amount is not a JSON number.")
    return ProviderFact(
        entity_id=listing.entity_id, share_class=listing.share_class, perimeter=listing.perimeter,
        statement="market", metric_id=metric, original_label=alias, value=value,
        unit=unit, currency=listing.trading_currency, sign="additive",
        quantity="rate" if price else "stock", period_kind="balance_date", period_end=cutoff, **reply.provenance(),
    )
