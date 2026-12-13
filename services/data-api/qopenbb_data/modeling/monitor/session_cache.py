"""Bound successful monitor acquisitions by verified login, coverage, age and size."""

from __future__ import annotations

import json
import math
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from threading import RLock
from time import monotonic

from ..service.ports import Principal
from .acquisition import Read
from .contracts import Window
from .evidence import Observation, Receipt, Record
from .registry import Source

MAX_BYTES = 64 * 1024 * 1024
MAX_PER_SESSION = 64
MAX_ENTRIES = 4096
MAX_AGE = 60.0


def _digest(*parts: str) -> bytes:
    return sha256(json.dumps(parts, separators=(",", ":")).encode()).digest()


@dataclass(frozen=True, slots=True, repr=False)
class Partition:
    session: bytes
    source: bytes


@dataclass(frozen=True, slots=True, repr=False)
class CacheKey:
    partition: Partition
    identity: bytes
    start: date
    end: date

    @classmethod
    def from_authorized(
        cls,
        principal: Principal,
        *,
        reuse_allowed: bool,
        grant_generation: str,
        provider: str,
        dataset: str,
        instrument: str,
        field: str,
        window: Window,
        frequency: str,
        basis: str,
        currency: str,
        adjustment: str,
        transformation: str,
        calendar: str,
        method: str,
        guide_revision: str,
        source_version: str,
    ) -> CacheKey | None:
        """Build only after verifying the principal, current grant and provider terms."""
        scope = principal.monitor_scope
        dimensions = (
            grant_generation,
            dataset,
            field,
            frequency,
            basis,
            currency,
            adjustment,
            transformation,
            calendar,
            method,
            guide_revision,
            source_version,
            window.cutoff.isoformat(),
            window.zone,
        )
        if reuse_allowed is not True or not scope:
            return None
        if not all(
            isinstance(s, str) and s for s in (*dimensions, provider, instrument)
        ):
            return None
        partition = Partition(
            _digest(principal.subject, scope), _digest(provider, instrument)
        )
        return cls(partition, _digest(*dimensions), window.start, window.end)


class _Evidence(Record):
    source: Source
    rows: tuple[Observation, ...]
    receipts: tuple[Receipt, ...]


@dataclass(frozen=True, slots=True, repr=False)
class _Entry:
    payload: bytes
    revision: str
    expires_at: float

    def read(self) -> Read:
        evidence = _Evidence.model_validate_json(self.payload)
        return Read(evidence.source, evidence.rows, evidence.receipts)


class SessionCache:
    def __init__(
        self,
        *,
        clock: Callable[[], float] = monotonic,
        max_bytes: int = MAX_BYTES,
        max_entries: int = MAX_ENTRIES,
    ) -> None:
        if not 0 < max_bytes <= MAX_BYTES or not 0 < max_entries <= MAX_ENTRIES:
            raise ValueError("Monitor cache limits exceed the supported bounds")
        self._clock = clock
        self._max_bytes = max_bytes
        self._max_entries = max_entries
        self._entries: OrderedDict[CacheKey, _Entry] = OrderedDict()
        self._bytes = 0
        self._lock = RLock()

    @property
    def payload_bytes(self) -> int:
        with self._lock:
            return self._bytes

    def _remove(self, key: CacheKey) -> None:
        self._bytes -= len(self._entries.pop(key).payload)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
            self._bytes = 0

    def invalidate(self, partition: Partition) -> None:
        with self._lock:
            for key in tuple(self._entries):
                if key.partition == partition:
                    self._remove(key)

    def retire_conflicts(self, partition, revision):
        with self._lock:
            for key, entry in tuple(self._entries.items()):
                if key.partition == partition and revision.conflicts(entry.read()):
                    self._remove(key)

    def _make_room(self, key: CacheKey, size: int, now: float) -> None:
        same_session = []
        for prior, entry in tuple(self._entries.items()):
            if prior == key or entry.expires_at <= now:
                self._remove(prior)
            elif prior.partition.session == key.partition.session:
                same_session.append(prior)
        if len(same_session) >= MAX_PER_SESSION:
            self._remove(same_session[0])
        while (
            len(self._entries) >= self._max_entries
            or self._bytes + size > self._max_bytes
        ):
            self._remove(next(iter(self._entries)))

    def put(
        self,
        key: CacheKey | None,
        read: Read,
        *,
        complete: bool,
        expires_at: float | None = None,
    ) -> bool:
        """Require the caller's verified coverage, including comparison anchors."""
        if key is None or complete is not True or read.failure or not read.source:
            return False
        candidate = read.source.candidate
        if (
            not read.rows
            or not read.receipts
            or key.partition.source != _digest(candidate.provider, candidate.key)
        ):
            return False
        payload = _Evidence(source=read.source, rows=read.rows, receipts=read.receipts)
        encoded = payload.model_dump_json().encode()
        if len(encoded) > self._max_bytes:
            return False
        revisions = tuple(r.content_sha256 for r in read.receipts)
        revision = revisions[0] if len(revisions) == 1 else _digest(*revisions).hex()
        with self._lock:
            now = self._clock()
            deadline = now + MAX_AGE
            if expires_at is not None:
                if not math.isfinite(expires_at) or expires_at <= now:
                    return False
                deadline = min(deadline, expires_at)
            self._make_room(key, len(encoded), now)
            self._entries[key] = _Entry(encoded, revision, deadline)
            self._bytes += len(encoded)
        return True

    def get(
        self,
        key: CacheKey | None,
        *,
        known_revision: str | None = None,
        covers: Callable[[Read, CacheKey, CacheKey], bool] | None = None,
    ) -> Read | None:
        """Select containing evidence only after caller validation of coverage and anchors."""
        if key is None:
            return None
        with self._lock:
            candidates = [key] if key in self._entries else []
            if covers is not None:
                candidates.extend(
                    prior
                    for prior in reversed(self._entries)
                    if prior != key
                    and prior.partition == key.partition
                    and prior.identity == key.identity
                    and prior.start <= key.start
                    and prior.end >= key.end
                )
        for prior in candidates:
            with self._lock:
                entry = self._entries.get(prior)
                if entry is None:
                    continue
                if entry.expires_at <= self._clock() or (
                    known_revision is not None and known_revision != entry.revision
                ):
                    self._remove(prior)
                    continue
            read = entry.read()
            if prior != key and (
                covers is None or covers(read, prior, key) is not True
            ):
                continue
            with self._lock:
                # A refresh or eviction can retire the candidate during coverage checks.
                if self._entries.get(prior) is not entry:
                    continue
                if entry.expires_at <= self._clock():
                    self._remove(prior)
                    continue
                self._entries.move_to_end(prior)
                return read
        return None
