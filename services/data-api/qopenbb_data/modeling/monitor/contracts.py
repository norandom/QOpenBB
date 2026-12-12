"""Saved widget state and signed monitor operations share the same selection rules."""

from datetime import date
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, model_validator

from .evidence import (
    Amount,
    Calendar,
    Candidate,
    Cohort,
    Digest,
    Exclusion,
    Finding,
    Instant,
    Key,
    Listing,
    Mark,
    Observation,
    Receipt,
    Record,
    Scale,
    Scope,
    Text,
)

GUIDE_SHA256 = "6f97f8128606b7e8d2eb82da5992c9766a1e6eefe9039ae63c8423dac539c108"
Role = Literal["macro", "equities", "commodities"]
Operation = Literal["resolve", "evaluate", "export"]
Version = Literal["monitor-v1"]
Counter = Annotated[int, Field(ge=0, le=9007199254740991)]
Members = Annotated[tuple[Key, ...], Field(max_length=256)]


class Pinned(Record):
    schema_version: Version
    guide_sha256: Literal[GUIDE_SHA256]


class Window(Record):
    start: date
    end: date
    cutoff: Instant
    zone: Text

    @model_validator(mode="after")
    def valid_interval(self):
        if self.end < self.start:
            raise ValueError("inverted window")
        try:
            ZoneInfo(self.zone)
        except ZoneInfoNotFoundError as error:
            raise ValueError("unknown time zone") from error
        return self


class Selection(Record):
    members: Members
    active: Members
    selected: Key | None
    comparison: Key | None
    horizon: Literal["previous", "window"]
    currency_mode: Literal["same_currency", "local_returns"]

    @model_validator(mode="after")
    def within_members(self):
        if len(set(self.members)) != len(self.members) or len(set(self.active)) != len(
            self.active
        ):
            raise ValueError("duplicate identity")
        if not set(self.active).issubset(self.members):
            raise ValueError("unknown active member")
        if any(
            key is not None and key not in self.members
            for key in (self.selected, self.comparison)
        ):
            raise ValueError("unknown selection")
        return self


class Desktop(Record):
    upper_percent: Annotated[int, Field(gt=0, lt=100)]
    left_percent: Annotated[int, Field(gt=0, lt=100)]


class View(Selection):
    filters: tuple[Key, ...]
    scale: Scale
    context: Scope
    scroll_anchor: Key | None
    last_focus: Key | None
    desktop: Desktop


class Tab(Record):
    role: Role
    tab_id: Key
    widget_id: Key
    view: View


class SavedMonitor(Record):
    schema_version: Version
    version: Counter
    active_role: Role = "macro"
    window: Window
    views: tuple[Tab, Tab, Tab]

    @model_validator(mode="after")
    def distinct_instances(self):
        for field in ("role", "tab_id", "widget_id"):
            if len({getattr(tab, field) for tab in self.views}) != 3:
                raise ValueError(f"duplicate {field}")
        return self


class Capabilities(Pinned):
    schemas_sha256: Digest
    operations: Annotated[tuple[Operation, ...], Field(max_length=3)]


class Query(Pinned):
    text: Annotated[str, Field(min_length=1, max_length=128, pattern=r"\S")]
    role: Role
    limit: Annotated[int, Field(ge=1, le=50)]


class Candidates(Pinned):
    candidates: Annotated[tuple[Candidate, ...], Field(max_length=50)]


class Request(Selection, Pinned):
    role: Role
    window: Window
    generation: Counter
    scope: Scope
    method_version: Literal["v1"]


class Capability(Record):
    instrument: Key
    dimension: Literal["access", "timing", "method", "redistribution"]


class Available(Capability):
    status: Literal["available"]
    evidence_revision: Text
    operations: Annotated[tuple[Operation, ...], Field(min_length=1)]


class Unavailable(Capability):
    status: Literal["unavailable"]
    reason: Text


class Failure(Record):
    instruments: Members
    scope: Scope
    code: Annotated[str, Field(pattern="^[a-z][a-z0-9_]{0,63}$")]
    retryable: bool
    retry_at: Instant | None = None


class Snapshot(Pinned):
    evaluation_id: Key
    generation: Counter
    request_digest: Digest
    revision: Digest
    method_version: Literal["v1"]
    capabilities: tuple[
        Annotated[Available | Unavailable, Field(discriminator="status")], ...
    ]
    observations: tuple[Observation, ...]
    receipts: tuple[Receipt, ...]
    calendars: tuple[Calendar, ...]
    cohorts: tuple[Cohort, ...]
    findings: tuple[Finding, ...]
    failures: tuple[Failure, ...]

    @model_validator(mode="after")
    def matching_evidence(self):
        receipts = {item.key: (item.provider, item.operation) for item in self.receipts}
        calendars = {item.key for item in self.calendars}
        observations = {item.key for item in self.observations}
        if (len(receipts), len(calendars), len(observations)) != (
            len(self.receipts),
            len(self.calendars),
            len(self.observations),
        ):
            raise ValueError("ambiguous evidence key")
        for item in self.observations:
            if (
                any(
                    receipts.get(key) != (item.provider, item.operation)
                    for key in item.receipts
                )
                or item.provider != item.candidate.provider
            ):
                raise ValueError("unmatched source evidence")
            if isinstance(item.calendar, str) and item.calendar not in calendars:
                raise ValueError("unknown calendar")
        for finding in self.findings:
            if finding.mark.revision != self.revision:
                raise ValueError("stale mark")
            if any(op.observation_key not in observations for op in finding.operands):
                raise ValueError("unknown operand")
        return self


class Intent(Record):
    destination: Literal["company_research", "annual_review"]
    listing: Listing
    origin_tab: Key
    origin_row: Key
    window: Window

    @model_validator(mode="after")
    def stock_only(self):
        if (
            self.listing.instrument_type != "stock"
            or self.listing.key != self.origin_row
        ):
            raise ValueError("handoff requires the selected stock")
        return self


class Export(Record):
    scope: Scope
    request: Request
    expected_revision: Digest
    scale: Scale

    @model_validator(mode="after")
    def requested_scope(self):
        if self.scope != self.request.scope:
            raise ValueError("scope mismatch")
        return self


class ExportRow(Record):
    mark: Mark
    field: Key
    amount: Amount
    unit: Text
    basis: Text


class ExportRows(Pinned):
    status: Literal["exported"]
    scope: Scope
    scale: Scale
    revision: Digest
    rows: tuple[ExportRow, ...]
    exclusions: tuple[Exclusion, ...]

    @model_validator(mode="after")
    def check_marks(self):
        if any(
            row.mark.scope != self.scope or row.mark.revision != self.revision
            for row in self.rows
        ):
            raise ValueError("unmatched export mark")
        return self


class ExportFailure(Pinned):
    status: Literal["failed"]
    failure: Failure
