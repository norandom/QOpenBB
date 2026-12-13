"""Coordinate authorized monitor acquisitions on the Gateway event loop."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING
from weakref import WeakValueDictionary

from .observation_revisions import ReadTicket, RevisionTracker, SupersededRead
from .session_cache import MAX_PER_SESSION, CacheKey, Partition, SessionCache

if TYPE_CHECKING:
    from .acquisition import Read

MAX_FLIGHTS = 256


class FlightCapacity(Exception):
    """The Gateway already has its maximum number of active acquisitions."""


@dataclass(eq=False, slots=True, weakref_slot=True)
class _Generation:
    current: bool = True

    def check(self) -> None:
        if not self.current:
            raise SupersededRead


@dataclass(frozen=True, slots=True, repr=False)
class FlightResult:
    _ticket: ReadTicket
    _generation: _Generation

    @property
    def read(self) -> "Read":
        """Resolve again immediately before returning a multi-instrument response."""
        self._generation.check()
        self._ticket.check()
        return self._ticket.value


@dataclass(frozen=True, slots=True)
class _Flight:
    task: asyncio.Task
    refresh: bool


class SessionFlights:
    """One owner per Gateway event loop. Synchronous sections are atomic on that loop."""

    def __init__(self, cache: SessionCache, *, max_flights: int = MAX_FLIGHTS):
        if not 0 < max_flights <= MAX_FLIGHTS:
            raise ValueError("Monitor flight limit exceeds the supported bounds")
        self._cache = cache
        self._revisions = RevisionTracker(cache, MAX_PER_SESSION)
        self._limit = max_flights
        self._independent = 0
        self._flights: dict[tuple[CacheKey, str | None, _Generation], _Flight] = {}
        # Only active tasks and response handles need fencing. The cache holds evidence.
        self._generations: WeakValueDictionary[Partition, _Generation] = (
            WeakValueDictionary()
        )

    def invalidate(self, partition: Partition) -> None:
        generation = self._generations.pop(partition, None)
        if generation:
            generation.current = False
        self._cache.invalidate(partition)

    def invalidate_all(self) -> None:
        for generation in list(self._generations.values()):
            generation.current = False
        self._generations.clear()
        self._cache.clear()

    def _finished(self, identity, task):
        del self._flights[identity]
        if not task.cancelled():
            # A provider error can arrive after every waiter has disconnected.
            task.exception()

    async def _load(
        self, generation, key, load, complete, expires_at, *, store=True, observed=None
    ):
        ticket = self._revisions.ticket(key)
        try:
            value = await load()
        finally:
            generation.check()
        verified = complete(value)
        generation.check()
        self._revisions.finish(
            ticket, value, verified or (observed and observed(value))
        )
        if store and verified:
            self._cache.put(key, value, complete=True, expires_at=expires_at)
        return FlightResult(ticket, generation)

    async def independent(self, key, load, observed):
        """Export reacquires its own evidence and can establish a corrected source row."""
        generation = self._generations.setdefault(key.partition, _Generation())
        if len(self._flights) + self._independent >= self._limit:
            raise FlightCapacity
        self._independent += 1
        try:
            return await self._load(generation, key, load, observed, None, store=False)
        finally:
            self._independent -= 1

    async def acquire(
        self,
        key: CacheKey,
        load: Callable[[], Awaitable["Read"]],
        *,
        complete: Callable[["Read"], bool],
        observed: Callable[["Read"], bool] | None = None,
        refresh: bool = False,
        reserve_refresh: Callable[[], None] | None = None,
        covers: Callable[["Read", CacheKey, CacheKey], bool] | None = None,
        known_revision: str | None = None,
        expires_at: float | None = None,
    ) -> FlightResult:
        """Share exact eligible reads. The caller verifies grants before and after use."""
        generation = self._generations.setdefault(key.partition, _Generation())
        identity = key, known_revision, generation
        flight = self._flights.get(identity)
        if flight is None or (refresh and not flight.refresh):
            if not refresh:
                hit = self._cache.get(key, covers=covers, known_revision=known_revision)
                if hit is not None:
                    return FlightResult(self._revisions.ticket(key, hit), generation)
            if len(self._flights) + self._independent >= self._limit:
                raise FlightCapacity
            if refresh:
                if reserve_refresh is not None:
                    reserve_refresh()
                self.invalidate(key.partition)
                generation = self._generations[key.partition] = _Generation()
                identity = key, known_revision, generation
            task = asyncio.create_task(
                self._load(
                    generation, key, load, complete, expires_at, observed=observed
                )
            )
            flight = self._flights[identity] = _Flight(task, refresh)
            task.add_done_callback(lambda t: self._finished(identity, t))
        result = await asyncio.shield(flight.task)
        generation.check()
        return result
