"""Coordinate authorized monitor acquisitions on the Gateway event loop."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING
from weakref import WeakValueDictionary

from .session_cache import CacheKey, Partition, SessionCache

if TYPE_CHECKING:
    from .gateway import Read

MAX_FLIGHTS = 256


class FlightCapacity(Exception):
    """The Gateway already has its maximum number of active acquisitions."""


class SupersededRead(Exception):
    """A refresh retired this evidence before the response was ready."""


@dataclass(eq=False, slots=True, weakref_slot=True)
class _Generation:
    current: bool = True

    def check(self) -> None:
        if not self.current:
            raise SupersededRead


@dataclass(frozen=True, slots=True, repr=False)
class FlightResult:
    _value: "Read"
    _generation: _Generation

    @property
    def read(self) -> "Read":
        """Resolve again immediately before returning a multi-instrument response."""
        self._generation.check()
        return self._value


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
        self._limit = max_flights
        self._flights: dict[tuple[CacheKey, str | None, _Generation], _Flight] = {}
        # Only active tasks and response handles need fencing. The cache holds evidence.
        self._generations: WeakValueDictionary[Partition, _Generation] = (
            WeakValueDictionary()
        )

    def _finished(self, identity, task):
        del self._flights[identity]
        if not task.cancelled():
            # A provider error can arrive after every waiter has disconnected.
            task.exception()

    async def _load(self, generation, key, load, complete, expires_at):
        try:
            value = await load()
        finally:
            generation.check()
        self._cache.put(key, value, complete=complete(value), expires_at=expires_at)
        return FlightResult(value, generation)

    async def acquire(
        self,
        key: CacheKey,
        load: Callable[[], Awaitable["Read"]],
        *,
        complete: Callable[["Read"], bool],
        refresh: bool = False,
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
                    return FlightResult(hit, generation)
            if len(self._flights) >= self._limit:
                raise FlightCapacity
            if refresh:
                generation.current = False
                generation = self._generations[key.partition] = _Generation()
                self._cache.invalidate(key.partition)
                identity = key, known_revision, generation
            task = asyncio.create_task(
                self._load(generation, key, load, complete, expires_at)
            )
            flight = self._flights[identity] = _Flight(task, refresh)
            task.add_done_callback(lambda t: self._finished(identity, t))
        result = await asyncio.shield(flight.task)
        generation.check()
        return result
