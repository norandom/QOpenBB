"""Exercise the process-local acquisition store with a verified reader and controlled clock."""

from dataclasses import replace
from datetime import timedelta

import pytest
from qopenbb_data.modeling.monitor.contracts import Failure
from qopenbb_data.modeling.monitor.gateway import Read
from qopenbb_data.modeling.monitor.registry import CORE
from qopenbb_data.modeling.monitor.session_cache import CacheKey, SessionCache
from qopenbb_data.modeling.service.ports import Principal

from tests.monitor import test_economics as fred

USER = Principal(subject="alice", monitor_scope="a" * 64)
SOURCE = CORE["DFII10"]
IDENTITY = {
    "reuse_allowed": True,
    "grant_generation": "g1",
    "provider": "fred",
    "dataset": "fred_series",
    "instrument": SOURCE.candidate.key,
    "field": SOURCE.field,
    "window": fred.WINDOW,
    "frequency": SOURCE.cadence,
    "basis": SOURCE.basis,
    "currency": "native",
    "adjustment": "native",
    "transformation": "native",
    "calendar": "us",
    "method": "v1",
    "guide_revision": "guide",
    "source_version": "v1",
}


def key(principal=USER, **kwargs):
    return CacheKey.from_authorized(principal, **(IDENTITY | kwargs))


@pytest.fixture
def read(monkeypatch):
    payload = fred.payload(SOURCE, [("2026-12-04", 2.05), ("2026-12-10", 2.12)])
    result = fred.read(monkeypatch, SOURCE.field, payload)
    return Read(SOURCE, result.observations, (result.receipt,))


def test_immutable_receipt_and_early_expiry(read, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    now = [100.0]
    cache = SessionCache(clock=lambda: now[0])
    assert cache.put(key(), read, complete=True, expires_at=101.5)
    hit = cache.get(key(), known_revision=read.receipts[0].content_sha256)
    assert hit == read and hit is not read and hit.rows[0] is not read.rows[0]
    assert SessionCache().get(key()) is None
    now[0] = 101.5
    assert cache.get(key()) is None
    assert cache.put(key(), read, complete=True, expires_at=1000)
    now[0] += 59
    assert cache.get(key()) == read
    now[0] += 1
    assert cache.get(key()) is None
    assert not list(tmp_path.iterdir())


def test_eligibility_and_revision(read):
    cache = SessionCache()
    assert key(Principal(subject="alice")) is None
    assert key(grant_generation="") is None
    assert key(reuse_allowed=False) is None
    assert not cache.put(None, read, complete=True)
    denied = Failure(
        instruments=(SOURCE.candidate.key,),
        scope="history",
        code="entitlement",
        retryable=False,
    )
    assert not cache.put(key(), replace(read, failure=denied), complete=True)
    assert not cache.put(key(), read, complete=False)
    assert not cache.put(key(), replace(read, rows=()), complete=True)
    assert not cache.put(key(), replace(read, receipts=()), complete=True)
    assert not cache.put(key(instrument="other"), read, complete=True)
    assert cache.put(key(), read, complete=True)
    assert cache.get(key(), known_revision="changed") is None
    assert cache.get(key()) is None


def test_isolates_every_identity_dimension(read, caplog):
    cache = SessionCache()
    assert cache.put(key(), read, complete=True)
    for name in IDENTITY.keys() - {"window", "reuse_allowed"}:
        assert cache.get(key(**{name: "changed"})) is None
    for changes in (
        {"cutoff": fred.WINDOW.cutoff + timedelta(seconds=1)},
        {"zone": "Europe/Berlin"},
    ):
        assert cache.get(key(window=fred.WINDOW.model_copy(update=changes))) is None
    assert cache.get(key(Principal(subject="alice", monitor_scope="b" * 64))) is None
    assert cache.get(key(Principal(subject="bob", monitor_scope="a" * 64))) is None
    assert "alice" not in repr(key()) + caplog.text
    assert USER.monitor_scope not in repr(key()) + caplog.text


def test_coverage_and_partition(read):
    cache = SessionCache()
    short = key(window=fred.WINDOW.model_copy(update={"start": fred.WINDOW.end}))
    other = key(Principal(subject="bob", monitor_scope="b" * 64))
    for item in (key(), key(transformation="changed"), other):
        assert cache.put(item, read, complete=True)
    assert cache.get(short) is None
    assert cache.get(short, covers=lambda *_: False) is None
    assert (
        cache.get(
            short,
            covers=lambda evidence, original, requested: (
                evidence == read and original == key() and requested == short
            ),
        )
        == read
    )
    cache.invalidate(short.partition)
    assert cache.get(key()) is None
    assert cache.get(key(transformation="changed")) is None
    assert cache.get(other) == read


def test_session_and_global_lru(read):
    cache = SessionCache()
    keys = [key(transformation=str(i)) for i in range(65)]
    for item in keys[:-1]:
        assert cache.put(item, read, complete=True)
    assert cache.get(keys[0]) == read
    assert cache.put(keys[-1], read, complete=True)
    assert cache.get(keys[1]) is None
    assert cache.get(keys[0]) == read
    size = cache.payload_bytes // 64
    other = key(Principal(subject="bob", monitor_scope="b" * 64))
    cache = SessionCache(max_bytes=2 * size)
    for item in (keys[0], other, keys[1]):
        assert cache.put(item, read, complete=True)
    assert cache.payload_bytes == 2 * size
    assert cache.get(keys[0]) is None
    assert cache.get(other) == read
    assert not SessionCache(max_bytes=size - 1).put(key(), read, complete=True)
    cache = SessionCache(max_entries=1)
    assert cache.put(keys[0], read, complete=True)
    assert cache.put(other, read, complete=True)
    assert cache.get(keys[0]) is None


def test_retired_candidate_during_coverage_check(read):
    cache = SessionCache()
    assert cache.put(key(), read, complete=True)
    short = key(window=fred.WINDOW.model_copy(update={"start": fred.WINDOW.end}))

    def verify(evidence, original, requested):
        cache.invalidate(original.partition)
        return True

    assert cache.get(short, covers=verify) is None


def test_limits_and_expired_admission(read):
    with pytest.raises(ValueError):
        SessionCache(max_bytes=64 * 1024 * 1024 + 1)
    cache = SessionCache(clock=lambda: 10.0)
    for deadline in (9.0, 10.0, float("nan"), float("inf")):
        assert not cache.put(key(), read, complete=True, expires_at=deadline)
    assert cache.payload_bytes == 0
