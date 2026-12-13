"""Bind authorized acquisitions to their exact policy, source semantics and coverage."""

import json
import os
from dataclasses import replace
from datetime import timedelta
from hashlib import sha256

from .acquisition import STOCK, _acquire, _denied, registered, registered_for_role
from .evidence import Missing
from .reconciliation import Evidence
from .refresh_budget import RefreshBudget, RefreshCooldown
from .registry import FEEDS, calendar_for, listing_terms
from .session_cache import CacheKey, SessionCache
from .session_flights import FlightCapacity, SessionFlights, SupersededRead

_POLICY = (
    "QOPENBB_MONITOR_PROVIDERS",
    "QOPENBB_MONITOR_ENTITLEMENTS",
    "QOPENBB_MONITOR_REDISTRIBUTION",
    "QOPENBB_MONITOR_REUSE_PROVIDERS",
)


def _unique_subjects(pairs):
    subjects = dict(pairs)
    if len(subjects) != len(pairs):
        raise ValueError("Ambiguous monitor entitlement")
    return subjects


def _grants(principal, variable="QOPENBB_MONITOR_ENTITLEMENTS"):
    deployed = set(os.environ.get("QOPENBB_MONITOR_PROVIDERS", "").split(","))
    try:
        by_subject = json.loads(
            os.environ.get(variable, "{}"),
            object_pairs_hook=_unique_subjects,
        )
        allowed = by_subject.get(principal.subject)
        if isinstance(allowed, list) and all(isinstance(s, str) for s in allowed):
            return deployed.intersection(allowed, FEEDS)
    except (ValueError, AttributeError, RecursionError):
        pass
    return set()


def _redistribution(principal):
    return _grants(principal) & _grants(principal, "QOPENBB_MONITOR_REDISTRIBUTION")


def _identity(key, request, principal, grants, observed=None):
    provider = key.partition(":")[0]
    allowed = os.environ.get("QOPENBB_MONITOR_REUSE_PROVIDERS")
    if allowed is not None and provider not in allowed.split(","):
        return None
    source = registered(key)
    stock = STOCK.fullmatch(key)
    if source:
        if observed is not None and observed != source:
            return None
        terms = source
        identity = source.model_dump_json()
    elif stock and request.role == "equities":
        # The key includes the provider's listing metadata digest. Cold acquisition
        # re-resolves and reconfirms it before any evidence can enter the cache.
        terms = listing_terms(stock["venue"], stock["currency"])
        if observed is not None and (
            observed.candidate.key != key
            or observed.model_dump(exclude={"candidate"}) != terms.model_dump()
        ):
            return None
        identity = terms.model_dump_json()
    else:
        return None
    window = request.window
    calendar = calendar_for(terms.calendar, window.start, window.end)
    calendar_id = (
        str(calendar)
        if isinstance(calendar, Missing)
        else f"{calendar.key}:{calendar.revision}"
    )
    feed = FEEDS[provider]
    version = sha256((identity + feed.model_dump_json()).encode()).hexdigest()
    return CacheKey.from_authorized(
        principal,
        reuse_allowed=True,
        grant_generation=",".join(sorted(grants)),
        provider=provider,
        dataset=feed.routes[-1],
        instrument=key,
        field=terms.field,
        window=window,
        frequency=terms.cadence,
        basis=terms.basis,
        currency=str(terms.currency),
        adjustment=str(terms.seasonal_adjustment),
        transformation="native",
        calendar=calendar_id,
        method=f"{request.schema_version}:{request.role}:{request.method_version}",
        guide_revision=request.guide_sha256,
        source_version=version,
    )


def project(read, window):
    # The two adapters acquire fourteen prior days for change calculations.
    # Preserve the contributing receipt of the wider acquisition on every retained row.
    if not read.rows:
        return read
    start = window.start - timedelta(days=14)
    rows = tuple(r for r in read.rows if start <= r.observed <= window.end)
    return read if len(rows) == len(read.rows) else replace(read, rows=rows)


def _normalized(read):
    if read.failure or not read.source or not read.rows or not read.receipts:
        return False
    dimensions = (
        "candidate",
        "field",
        "basis",
        "unit",
        "currency",
        "cadence",
        "institution",
    )
    return all(
        getattr(row, attr) == getattr(read.source, attr)
        for row in read.rows
        for attr in dimensions
    )


def _complete(read, window):
    read = project(read, window)
    evidence = Evidence.resolve(window, (read.source,), read.rows, read.receipts)
    plan = evidence.schedule
    return bool(
        plan.dates.previous
        and not plan.dates.reason
        and not plan.gaps
        and not plan.qualified.excluded
        and evidence.dates_match
        and all(evidence.supported((s.instrument,), s.day, s.day) for s in plan.slots)
    )


class Acquisition:
    def __init__(self, reader):
        self.reader = reader
        self._policy = None
        self._budget = RefreshBudget()
        self._flights = SessionFlights(SessionCache())

    def policy_generation(self):
        # Permission configuration is process-wide. Retire both stored evidence and
        # in-flight generations when an observed policy change could affect a login.
        policy = tuple(os.environ.get(name) for name in _POLICY)
        if policy != self._policy:
            self._policy = policy
            self._generation = object()
            self._flights.invalidate_all()
        return self._generation

    async def read(self, key, request, principal, grants, generation, refresh, reuse):
        provider = key.partition(":")[0]
        if provider not in grants or provider not in _grants(principal):
            return _denied(key, "entitlement")
        cache_key = None
        if generation and principal.monitor_scope:
            cache_key = _identity(key, request, principal, grants)

        async def load():
            return await _acquire(key, request, _grants(principal), self.reader)

        def reserve_refresh():
            self._budget.reserve(principal.subject, key)

        def observed(read):
            return (
                self.policy_generation() is generation
                and provider in _grants(principal)
                and _identity(key, request, principal, grants, observed=read.source)
                == cache_key
                and _normalized(read)
            )

        def complete(read):
            return observed(read) and _complete(read, request.window)

        try:
            if cache_key is None:
                if refresh:
                    reserve_refresh()
                return await load()
            if not reuse:
                return await self._flights.independent(cache_key, load, observed)
            return await self._flights.acquire(
                cache_key,
                load,
                complete=complete,
                observed=observed,
                refresh=refresh,
                reserve_refresh=reserve_refresh,
                covers=lambda read, prior, wanted: complete(read),
            )
        except SupersededRead:
            return _denied(key, "superseded")
        except RefreshCooldown as error:
            failure = _denied(key, "throttling", error.retry_at)
            # FRED identity is local; FMP requires a fresh upstream search and profile match.
            if provider == "fred" and provider in _grants(principal):
                return replace(failure, source=registered_for_role(key, request))
            return failure
        except FlightCapacity:
            return _denied(key, "throttling")
