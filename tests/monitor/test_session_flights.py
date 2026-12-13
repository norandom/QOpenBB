"""Exercise refresh fencing and shared acquisition under controlled interleavings."""

import asyncio
import gc
from dataclasses import replace
from datetime import date

import pytest
from qopenbb_data.modeling.monitor.session_cache import SessionCache
from qopenbb_data.modeling.monitor.session_flights import (
    FlightCapacity,
    SessionFlights,
    SupersededRead,
)

from tests.monitor import test_session_cache as evidence

key = evidence.key
read = evidence.read


class Loader:
    def __init__(self, value):
        self.value = value
        self.started = asyncio.Event()
        self.finish = asyncio.Event()
        self.calls = 0

    async def __call__(self):
        self.calls += 1
        self.started.set()
        await self.finish.wait()
        return self.value


def start(flights, item, load, refresh=False):
    return asyncio.create_task(
        flights.acquire(item, load, refresh=refresh, complete=lambda _: True)
    )


def test_cancellation_and_capacity(read):
    asyncio.run(check_cancellation(read))


async def check_cancellation(read):
    cache = SessionCache()
    flights = SessionFlights(cache, max_flights=1)
    load = Loader(read)
    first = start(flights, key(), load)
    await load.started.wait()
    shared = start(flights, key(), load)
    await asyncio.sleep(0)
    first.cancel()
    with pytest.raises(asyncio.CancelledError):
        await first
    assert load.calls == 1
    with pytest.raises(FlightCapacity):
        await flights.acquire(key(field="other"), load, complete=lambda _: True)
    load.finish.set()
    assert (await shared).read == read
    assert (await start(flights, key(), load)).read == read
    assert load.calls == 1
    assert (await start(flights, key(field="other"), load)).read == read


@pytest.mark.parametrize("old_first", [False, True])
def test_refresh_fences_partition_and_duplicate_dispatch(read, old_first):
    asyncio.run(check_race(read, old_first))


async def check_race(read, old_first):
    cache = SessionCache()
    flights = SessionFlights(cache)
    year = replace(key(), start=date(2025, 1, 1))
    month = replace(year, start=date(2025, 12, 1))
    disjoint = replace(year, end=date(2025, 2, 1))
    other_field = key(field="other")
    transformed = key(transformation="changed")
    for item in [disjoint, other_field, transformed]:
        cache.put(item, read, complete=True)
    old_load, new_load = Loader(read), Loader(read)
    held_hit = await start(flights, disjoint, old_load)
    old = start(flights, year, old_load)
    await old_load.started.wait()
    new = start(flights, month, new_load, refresh=True)
    await new_load.started.wait()
    duplicates = [start(flights, month, new_load, refresh=i) for i in [True, False]]
    await asyncio.sleep(0)
    for item in [disjoint, other_field, transformed]:
        assert cache.get(item) is None
    with pytest.raises(SupersededRead):
        _ = held_hit.read
    if not old_first:
        new_load.finish.set()
        assert (await new).read == read
    old_load.finish.set()
    with pytest.raises(SupersededRead):
        await old
    new_load.finish.set()
    for task in [new, *duplicates]:
        assert (await task).read == read
    assert new_load.calls == old_load.calls == 1
    assert cache.get(year) is None
    assert cache.get(month) == read


def test_failed_refresh_leaves_no_reusable_entry_or_idle_partition(read):
    async def exercise():
        cache = SessionCache()
        flights = SessionFlights(cache)
        item = key()
        assert cache.put(item, read, complete=True)
        other = key(instrument="other")
        other_load = Loader(read)
        other_load.finish.set()
        held = await start(flights, other, other_load)

        async def fail():
            raise TimeoutError

        with pytest.raises(TimeoutError):
            await start(flights, item, fail, refresh=True)
        assert cache.get(item) is None
        assert held.read == read
        del held
        await asyncio.sleep(0)
        gc.collect()
        assert not flights._flights
        assert not flights._generations

    asyncio.run(exercise())


def test_hit_obtained_after_correction_dispatch_retires_on_completion(read):
    async def exercise():
        flights = SessionFlights(SessionCache())
        narrow = key()
        wide = replace(narrow, start=date(2026, 12, 1))
        first = Loader(read)
        first.finish.set()
        await start(flights, narrow, first)
        rows = (
            read.rows[0].model_copy(update={"content_sha256": "c" * 64, "amount": "7"}),
            *read.rows[1:],
        )
        corrected = Loader(replace(read, rows=rows))
        pending = start(flights, wide, corrected)
        await corrected.started.wait()
        held = await start(flights, narrow, first)
        assert held.read.rows[0].amount != "7"
        corrected.finish.set()
        assert (await pending).read.rows[0].amount == "7"
        with pytest.raises(SupersededRead):
            _ = held.read

    asyncio.run(exercise())
