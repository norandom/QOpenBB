"""Reconcile overlapping source editions across active readers and stored evidence."""

from dataclasses import dataclass, field
from itertools import count
from weakref import WeakSet, ref

from .acquisition import Read


class SupersededRead(Exception):
    """More recent evidence retired this response before publication."""


class ObservationRevision:
    def __init__(self, value):
        self.source = value.source
        self.rows = {row.observed: self._version(row) for row in value.rows}

    @staticmethod
    def _version(row):
        # The adapter's per-row digest covers identity, date, basis and amount.
        # Response hashes and acquisition times vary even for unchanged source values.
        return (
            row.content_sha256,
            row.amount,
            row.revision,
            row.scale,
            row.published,
            row.vintage,
        )

    def conflicts(self, other):
        if self.source != other.source:
            return False
        return any(
            row.observed in self.rows and self.rows[row.observed] != self._version(row)
            for row in other.rows
        )


@dataclass(eq=False, slots=True, weakref_slot=True)
class ReadTicket:
    key: object
    order: int
    value: Read | None = None
    current: bool = True
    newer: list = field(default_factory=list)

    def check(self):
        if not self.current:
            raise SupersededRead


class RevisionTracker:
    """Keep live-response fences weak and leave retained payload ownership in the cache."""

    def __init__(self, cache, witness_limit):
        self._cache = cache
        self._limit = witness_limit
        self._sequence = count()
        self._active = WeakSet()

    def ticket(self, key, value=None):
        ticket = ReadTicket(key, next(self._sequence), value)
        self._active.add(ticket)
        return ticket

    def _watch(self, earlier, latest):
        # Earlier flights have no normalized rows yet. Compare when they complete,
        # falling back to the bounded store if the newer response has been released.
        if len(earlier.newer) >= self._limit:
            earlier.current = False
        else:
            receipts = tuple(r.content_sha256 for r in latest.value.receipts)
            earlier.newer.append((latest.key, ref(latest.value), receipts))

    def finish(self, ticket, value, verified):
        ticket.check()
        if not value.rows or not value.source:
            ticket.value = value
            ticket.newer.clear()
            return
        revision = ObservationRevision(value)
        for key, witness, receipts in ticket.newer:
            newer = witness()
            if newer is None:
                newer = self._cache.get(key)
                if (
                    newer
                    and tuple(r.content_sha256 for r in newer.receipts) != receipts
                ):
                    raise SupersededRead
            if newer is None or revision.conflicts(newer):
                raise SupersededRead
        ticket.newer.clear()
        ticket.value = value
        if not verified:
            return
        self._cache.retire_conflicts(ticket.key.partition, revision)
        for held in list(self._active):
            if held is ticket or held.key.partition != ticket.key.partition:
                continue
            if held.value is not None:
                if revision.conflicts(held.value):
                    held.current = False
            elif held.order < ticket.order and self._overlaps(held.key, value):
                self._watch(held, ticket)

    @staticmethod
    def _overlaps(key, value):
        # Both history adapters request fourteen preceding days for prior anchors.
        first, last = key.start.toordinal() - 14, key.end.toordinal()
        return any(first <= row.observed.toordinal() <= last for row in value.rows)
