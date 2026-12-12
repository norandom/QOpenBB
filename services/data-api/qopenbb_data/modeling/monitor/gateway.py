"""Authorize acquisition and assemble a single immutable evaluation from fresh reads."""

import asyncio
import json
import os
import re
from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
from uuid import uuid4

from ..service.ports import Principal
from . import contracts as api
from . import economics, export, prices, schedule, sources
from .evidence import Listing, Observation, Receipt
from .ranking import ranking
from .reconciliation import Evidence, Publication, comparison, history
from .registry import CORE, FEEDS, Source, calendar_for, stock_source
from .transport import Reader, ReadError

_REGISTER = {s.candidate.key: s for s in CORE.values()}
_STOCK = re.compile(
    r"fmp:[A-Z0-9_]+:([A-Z0-9][A-Z0-9.-]{0,39}):[A-Z]{3}:(?:identified:)?[0-9a-f]{64}"
)
_OPTIONAL = {
    "macro": ("curve", "calendar"),
    "equities": ("sector",),
    "commodities": ("chain",),
}


def _digest(obj):
    return sha256(
        json.dumps(
            obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode()
    ).hexdigest()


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


@dataclass(frozen=True)
class Read:
    source: Source | None = None
    rows: tuple[Observation, ...] = ()
    receipts: tuple[Receipt, ...] = ()
    failure: api.Failure | None = None


def _denied(key, code, retry_at=None):
    return Read(
        failure=api.Failure(
            instruments=(key,),
            scope="history",
            code=code,
            retryable=code in {"timeout", "throttling", "upstream", "missing_data"},
            retry_at=retry_at,
        )
    )


async def _lookup(key, request, reader):
    source = _REGISTER.get(key)
    match = _STOCK.fullmatch(key)
    if source:
        query = api.Query(
            schema_version=request.schema_version,
            guide_sha256=request.guide_sha256,
            text=source.candidate.identifier,
            limit=50,
            role=request.role,
        )
        if source.candidate in sources._registered(query):
            return source
    elif match and request.role == "equities":
        query = api.Query(
            schema_version=request.schema_version,
            guide_sha256=request.guide_sha256,
            text=match[1],
            # History separately reconfirms that there is exactly one match across 50 hits.
            limit=1,
            role=request.role,
        )
        choices = await sources.resolve(query, reader, deployment=True, principal=True)
        for candidate in choices.candidates:
            if candidate.key == key:
                return stock_source(candidate)
    return None


async def _acquire(key, request, grants, reader):
    if key.partition(":")[0] not in grants:
        return _denied(key, "entitlement")
    try:
        async with asyncio.timeout(50):
            source = await _lookup(key, request, reader)
            if not source:
                return _denied(key, "unresolved_identity")
            item = source.candidate
            load = prices.closes if isinstance(item, Listing) else economics.native
            result = await load(item, request.window, reader)
            return Read(
                source,
                result.observations,
                (result.receipt,) if result.receipt else (),
                result.failure,
            )
    except ReadError as error:
        return _denied(key, error.code, error.retry_at)
    except TimeoutError:
        return _denied(key, "timeout")
    except (ValueError, KeyError, TypeError, ArithmeticError):
        return _denied(key, "invalid_response")


def _redistribution(principal):
    return _grants(principal) & _grants(principal, "QOPENBB_MONITOR_REDISTRIBUTION")


class Gateway:
    def __init__(self, reader: Reader):
        self.reader = reader

    async def export(
        self, payload: api.Export, principal: Principal
    ) -> api.ExportRows | api.ExportFailure:
        keys = export.selection(payload.request)
        if not keys:
            return export.failure(payload, "unsupported_selection")
        providers = {key.partition(":")[0] for key in keys}
        if not providers <= _redistribution(principal):
            return export.failure(payload, "entitlement")
        snapshot = await self.evaluate(payload.request, principal)
        if not providers <= _redistribution(principal):
            return export.failure(payload, "entitlement")
        return export.project(payload, snapshot, keys)

    async def resolve(self, query: api.Query, principal: Principal) -> api.Candidates:
        grants = _grants(principal)
        permitted = (
            bool(grants)
            if query.role == "commodities"
            else ("fred" if query.role == "macro" else "fmp") in grants
        )
        try:
            result = await sources.resolve(
                query, self.reader, deployment=permitted, principal=permitted
            )
        except (ReadError, ValueError):
            return api.Candidates(
                schema_version=query.schema_version,
                guide_sha256=query.guide_sha256,
                candidates=(),
            )
        return result.model_copy(
            update={
                "candidates": tuple(
                    c for c in result.candidates if c.provider in grants
                )
            }
        )

    async def evaluate(
        self, request: api.Request, principal: Principal
    ) -> api.Snapshot:
        grants = _grants(principal)
        async with asyncio.TaskGroup() as group:
            jobs = {
                key: group.create_task(_acquire(key, request, grants, self.reader))
                for key in request.members
            }
        reads = {key: task.result() for key, task in jobs.items()}
        result = Evaluation(request, reads, _redistribution(principal))
        for key, read in reads.items():
            result.member(key, read)
            await asyncio.sleep(0)
        result.groups()
        return result.snapshot()


class Evaluation(Publication):
    def __init__(self, request, reads, redistribution):
        self.redistribution = redistribution
        super().__init__(request)
        self.reads = reads
        self.observations = []
        self.receipts = []
        self.calendars = {}
        self.capabilities = []
        self.stale = set()

    def evidence(self, keys):
        reads = [self.reads[k] for k in keys]
        return Evidence.resolve(
            self.request.window,
            tuple(r.source for r in reads),
            tuple(row for r in reads for row in r.rows),
            tuple(rec for r in reads for rec in r.receipts),
        )

    def unavailable(self, key, dimension, reason):
        self.capabilities.append(
            api.Unavailable(
                instrument=key, dimension=dimension, status="unavailable", reason=reason
            )
        )

    def available(self, key, dimension, revision):
        self.capabilities.append(
            api.Available(
                instrument=key,
                dimension=dimension,
                status="available",
                evidence_revision=revision,
                operations=("export",)
                if dimension == "redistribution"
                else ("evaluate",),
            )
        )

    def member(self, key, read):
        if read.failure:
            self.failures.append(read.failure)
            self.unavailable(key, "access", read.failure.code)
            return
        source = read.source
        revision = _digest(source.model_dump(mode="json"))
        self.available(key, "access", revision)
        if source.candidate.provider in self.redistribution:
            self.available(key, "redistribution", revision)
        else:
            self.unavailable(key, "redistribution", source.redistribution.reason)
        evidence = self.evidence((key,))
        plan = evidence.schedule
        data = plan.qualified
        for reason in dict.fromkeys(ex.reason for ex in data.excluded):
            self.fail((key,), "history", reason, True)
        rows = data.point_in_time + data.retrospective
        if isinstance(source.candidate, Listing):
            # A date-only close cannot be used before the venue close instant.
            rows = evidence.rows
        self.receipts.extend(read.receipts)
        for row in rows:
            if isinstance(row.calendar, str):
                calendar = calendar_for(row.calendar, row.observed, row.observed)
                self.calendars[row.calendar] = calendar
        self.observations.extend(rows)
        if plan.dates.reason:
            self.unavailable(key, "method", plan.dates.reason)
            self.fail((key,), "history", plan.dates.reason)
        else:
            self.available(key, "method", self.request.guide_sha256)
            if plan.gaps:
                self.fail((key,), "history", "missing_data", True)
        self.timing(key, source, rows, data.retrospective)
        history(self, evidence)

    def timing(self, key, source, rows, retrospective):
        if not rows:
            self.unavailable(key, "timing", "missing_data")
            return
        latest = max(row.observed for row in rows)
        calendar = calendar_for(source.calendar, latest, latest)
        age = schedule.freshness(calendar, latest, self.request.window.cutoff, {})
        label = "retrospective" if retrospective else "point_in_time"
        self.unavailable(
            key, "timing", f"{label}, freshness {age.status}, age {age.age_days} days"
        )
        if age.status == "stale":
            self.stale.add(key)
            self.fail((key,), "history", "stale", True)

    def groups(self):
        request = self.request
        for scope in _OPTIONAL[request.role]:
            if request.scope in ("monitor", scope):
                self.fail(request.active, scope, "unsupported_feed")
        pair = (request.selected, request.comparison)
        if request.comparison:
            if (
                None in pair
                or pair[0] == pair[1]
                or any(
                    not self.reads[key].source
                    or not isinstance(self.reads[key].source.candidate, Listing)
                    for key in pair
                )
            ):
                self.fail(
                    tuple(dict.fromkeys(k for k in pair if k)),
                    "comparison",
                    "unavailable_comparison",
                )
            else:
                comparison(self, self.evidence(pair))
        if request.role != "equities":
            return
        by_type = defaultdict(list)
        for key in request.active:
            source = self.reads[key].source
            if source:
                by_type[source.candidate.instrument_type].append(key)
            else:
                self.fail((key,), "cohort", "unresolved_identity")
        for keys in by_type.values():
            ranking(self, self.evidence(keys), frozenset(self.stale))

    def snapshot(self):
        req = self.request
        digest = _digest(req.model_dump(mode="json", exclude={"generation"}))
        content = {
            "capabilities": tuple(self.capabilities),
            "observations": tuple(self.observations),
            "calendars": tuple(self.calendars.values()),
            "findings": tuple(self.findings),
            "cohorts": tuple(self.cohorts),
            "failures": tuple(dict.fromkeys(self.failures)),
        }
        semantic = {
            k: [
                v.model_dump(mode="json", exclude={"acquired", "receipts", "retry_at"})
                for v in group
            ]
            for k, group in content.items()
        }
        revision = _digest([digest, semantic])
        content["findings"] = tuple(
            f.model_copy(
                update={"mark": f.mark.model_copy(update={"revision": revision})}
            )
            for f in self.findings
        )
        return api.Snapshot(
            schema_version=req.schema_version,
            guide_sha256=req.guide_sha256,
            method_version=req.method_version,
            evaluation_id=uuid4().hex,
            generation=req.generation,
            request_digest=digest,
            revision=revision,
            receipts=tuple(self.receipts),
            **content,
        )
