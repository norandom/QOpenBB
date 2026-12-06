"""Resolve one child's slice of a frozen evidence bundle into a v2 input snapshot.

A child of an equity analysis is one issuer, one fiscal or scenario year and one
method. It reads only its slice (design, "Execution"): annual statement rows of its
issuer at or before the target period end, plus its listing's market value on the
cutoff date. Three exclusions carry the financial meaning of the slice:

- A later fiscal year never reaches an earlier child, so a historical figure cannot
  rest on a period that had not ended.
- Quarter and year-to-date rows never reach it, because the installed filing
  selector prefers quarter rows when present and would replace the annual figure.
  A balance-date stock counts as annual only when it is dated at a fiscal year end
  of its issuer: the end of one of the issuer's `fiscal_year` facts in the bundle,
  the day before the start of one (an opening balance), or the listing's
  `fiscal_year_end`. A `fiscal_year` slice must itself target such a date, so a
  quarter-end target cannot pass an interim balance off as an annual one; a
  `scenario_year` target adds no year end, since no actual balance is dated there.
- A quote from another day or another share class is never the slice's market
  value: the yield denominator is the equity value on the observation date.

Eligibility of what remains (publication before the cutoff, vintage) is decided by
the installed rules in the child, so a row without a receipt stays inspectable with
no `published_at` and is ineligible there, as the retained Apple case requires.

Every row keeps its capture and cites its fact: `record_id` is the bundle fact ID and
`source_record_id` the filing or quote receipt it was joined to, so cash flows from
one filing share a source as `issuer_fcf_yield@1` expects. Rows are ordered by fact
ID, so the snapshot bytes and its input fingerprint do not depend on bundle order.

A method's table plan is service code, checked when the method is bound
(`check_plan`): its tables select disjoint facts and each selection fits the
provenance query. A snapshot that still fails validation is therefore a service
defect (`invalid_input_snapshot`), not a request the caller could correct.
Verified parent outputs enter only tables that declare `predecessors`, through the
`predecessor_rows` seam (`service/predecessor_rows.py`).
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Annotated, Protocol, Self

from pydantic import Field, StrictBool, StringConstraints, ValidationError, model_validator

from ..contracts.common import Contract, Identifier, require_unique
from ..contracts.equity_capture import FilingFact, ProviderFact, Statement
from ..contracts.equity_evidence import EvidenceBundle, ListingProfile
from ..contracts.inputs import FinancialContext
from ..contracts.v2.inputs import (
    Capture,
    EvidenceSlice,
    InputSnapshotV2,
    ObservationTableV2,
    ObservationV2,
    ResolvedProvenance,
    ResolvedSource,
)
from .execution import ExecutionError
from .ports import Principal

Fact = FilingFact | ProviderFact
# Two captures of one line from one filing would share every key; the resolver
# refuses that table instead of choosing between them (see `SliceTable.captures`).
_KEYS = ("entity_id", "metric_id", "observation_date", "published_at")
_CAPTURES: tuple[Capture, ...] = ("provider_api", "reviewed_filing")
_SOURCE = "evidence_bundle"
# The snapshot contract's bounds, checked first so an oversized slice is refused by name.
_MAX_ROWS = 10_000
_MAX_TABLES = 64
# A table's description is a provenance query value, a `Description` of at most 4,096 characters.
_MAX_DESCRIPTION = 4_096
# The query entries that identify a slice; a parent run is matched to its reference by them.
SLICE_FIELDS = ("entity_id", "listing_id", "grain", "fiscal_period", "period_end", "scenario_id", "observation_date")
# Short enough that the provenance query name `table.<id>` is still an identifier.
TableId = Annotated[str, StringConstraints(strict=True, min_length=1, max_length=122, pattern=r"\S")]


class SliceUnavailable(ValueError):
    """The slice cannot be resolved from this bundle as requested."""


class SliceTable(Contract):
    """One named input table of a child and the bundle facts it selects.

    `statements` names the bundle statements the table reads; `market` selects the
    listing's market value on the cutoff date and is not combined with statements.
    `captures` selects provider rows, reviewed filing lines or both. A table that
    selects both must not receive two captures of one line from one filing; the
    issuer mapping decides between them, not the resolver. `metric_ids`, when given,
    restricts the table to those lines.

    `predecessors` opens the table to `house_verified` rows of parent outputs; a
    table without statements receives only those. `nullable` then also admits a
    withheld parent as a null row with its reason, so a method such as
    `peer_benchmark` can count and list exclusions; every other method's parents
    must be verified.
    """

    table_id: TableId
    statements: Annotated[tuple[Statement, ...], Field(max_length=8)] = ()
    captures: Annotated[tuple[Capture, ...], Field(min_length=1, max_length=2)] = _CAPTURES
    metric_ids: Annotated[tuple[Identifier, ...], Field(min_length=1, max_length=256)] | None = None
    predecessors: StrictBool = False
    nullable: StrictBool = False

    @model_validator(mode="after")
    def validate_selection(self) -> Self:
        require_unique(self.statements, "statement")
        require_unique(self.captures, "capture")
        require_unique(self.metric_ids or (), "metric")
        if "market" in self.statements and len(self.statements) > 1:
            raise ValueError("a market value table reads no statement rows")
        if not self.statements and not self.predecessors:
            raise ValueError("a table without statements must receive predecessor rows")
        return self

    def describe(self) -> str:
        captures = ",".join(sorted(self.captures))
        metrics = ",".join(sorted(self.metric_ids)) if self.metric_ids else "all"
        described = f"statements={','.join(self.statements) or 'none'}; captures={captures}; metrics={metrics}"
        if self.predecessors:
            described += f"; predecessors={'nullable' if self.nullable else 'required'}"
        return described

    def overlaps(self, other: "SliceTable") -> bool:
        """Whether both tables could select one bundle fact, which would repeat its record ID."""
        if set(self.captures).isdisjoint(other.captures) or set(self.statements).isdisjoint(other.statements):
            return False
        return self.metric_ids is None or other.metric_ids is None or not set(self.metric_ids).isdisjoint(other.metric_ids)


def check_plan(tables: Sequence[SliceTable]) -> None:
    """Refuse, when a method is bound, a plan whose snapshot could fail for no fault of the request."""
    names = [table.table_id for table in tables]
    if not 0 < len(names) <= _MAX_TABLES or len(set(names)) != len(names):
        raise ValueError(f"a plan names 1 to {_MAX_TABLES} distinct tables")
    for index, table in enumerate(tables):
        if len(table.describe()) > _MAX_DESCRIPTION:
            raise ValueError(f"table {table.table_id} cannot be described in the provenance query")
        for other in tables[index + 1:]:
            if table.overlaps(other):
                raise ValueError(f"tables {table.table_id} and {other.table_id} select the same bundle rows")


@dataclass(frozen=True)
class PredecessorRow:
    """A `house_verified` row and the named table that receives it."""

    table_id: str
    row: ObservationV2


# Builds the predecessor rows of a resolved source under the calling principal and the child's plan.
PredecessorRows = Callable[
    [EvidenceBundle, ResolvedSource, Principal, Sequence[SliceTable]], Sequence[PredecessorRow]
]


class EvidenceSource(Protocol):
    """The read side of the evidence store: load a bundle under its owner or raise `BundleNotFound`."""

    def load(self, bundle_id: str, principal: Principal) -> EvidenceBundle: ...


def resolve_owned_slice(
    store: EvidenceSource, principal: Principal, source: ResolvedSource, tables: Sequence[SliceTable], *,
    schema_id: str, predecessor_rows: PredecessorRows | None = None,
) -> InputSnapshotV2:
    """Load the caller's bundle and resolve the slice; a foreign or missing bundle is `BundleNotFound`."""
    bundle = store.load(source.bundle_id, principal)
    rows: Sequence[PredecessorRow] = ()
    if source.predecessors:
        if predecessor_rows is None:
            raise SliceUnavailable("this service resolves no predecessor references")
        rows = predecessor_rows(bundle, source, principal, tables)
    return resolve_slice(bundle, source, tables, schema_id=schema_id, predecessor_rows=rows)


def resolve_slice(
    bundle: EvidenceBundle, source: ResolvedSource, tables: Sequence[SliceTable], *,
    schema_id: str, predecessor_rows: Sequence[PredecessorRow] = (),
) -> InputSnapshotV2:
    """Emit the v2 snapshot of one slice; the same bundle and slice give identical bytes."""
    selected = _slice_scope(bundle, source)
    names = [table.table_id for table in tables]
    if len(set(names)) != len(names):
        raise SliceUnavailable(f"duplicate slice tables: {sorted(names)}")
    if not 0 < len(names) <= _MAX_TABLES:
        raise SliceUnavailable(f"a slice names 1 to {_MAX_TABLES} tables")
    extra = _predecessors_by_table(predecessor_rows, {table.table_id for table in tables if table.predecessors})
    built = tuple(
        _table(table, selected, extra.get(table.table_id, ()))
        for table in sorted(tables, key=lambda item: item.table_id)
    )
    if sum(len(table.rows) for table in built) > _MAX_ROWS:
        raise SliceUnavailable(f"the slice holds more than {_MAX_ROWS:,} observations")
    try:
        return InputSnapshotV2(
            schema_id=schema_id, provenance=_provenance(bundle, source.slice, tables),
            tables=built, cutoff=source.slice.cutoff,
        )
    except ValidationError:
        # The plan, the bundle and the predecessor rules exclude every caller-made cause.
        raise ExecutionError("invalid_input_snapshot") from None


@dataclass(frozen=True)
class _Scope:
    statement_rows: tuple[tuple[Fact, ObservationV2], ...]
    market_rows: tuple[tuple[Fact, ObservationV2], ...]


def _slice_scope(bundle: EvidenceBundle, source: ResolvedSource) -> _Scope:
    if source.bundle_id != bundle.bundle_id:
        raise SliceUnavailable("the slice names another bundle")
    part = source.slice
    try:
        listing = bundle.listing(part.listing_id)
    except KeyError:
        raise SliceUnavailable(f"listing {part.listing_id} is not in the bundle") from None
    if listing.entity_id != part.entity_id:
        raise SliceUnavailable(f"listing {part.listing_id} belongs to another issuer")
    # The cutoff is the bundle's decision instant on the listing's session date; a
    # slice may not choose another, or as-of claims could rest on other information.
    if part.cutoff != bundle.cutoff_for(part.listing_id):
        raise SliceUnavailable("the slice cutoff differs from the bundle's decision instant")
    market = tuple(
        fact for fact in bundle.market_values(part.listing_id)
        if fact.period_end == part.cutoff.observation_date
    )
    return _Scope(
        statement_rows=tuple((fact, _row(bundle, listing, fact)) for fact in _statement_facts(bundle, part, listing)),
        market_rows=tuple((fact, _row(bundle, None, fact)) for fact in market),
    )


def _statement_facts(bundle: EvidenceBundle, part: EvidenceSlice, listing: ListingProfile) -> tuple[Fact, ...]:
    if part.period_end is None:
        return ()
    issuer = tuple(
        fact for fact in (*bundle.filing_facts, *bundle.provider_facts)
        if fact.entity_id == part.entity_id and fact.statement != "market"
    )
    years = tuple(fact for fact in issuer if fact.period_kind == "fiscal_year")
    year_ends = {fact.period_end for fact in years} | {listing.fiscal_year_end}
    year_ends |= {fact.period_start - timedelta(days=1) for fact in years if fact.period_start is not None}
    if part.grain == "fiscal_year" and part.period_end not in year_ends:
        raise SliceUnavailable(f"{part.period_end} is not a fiscal year end of {part.entity_id}")
    return tuple(
        fact for fact in issuer
        if fact.period_end <= part.period_end and (
            fact.period_kind == "fiscal_year"
            or (fact.period_kind == "balance_date" and fact.period_end in year_ends)
        )
    )


def _row(bundle: EvidenceBundle, listing: ListingProfile | None, fact: Fact) -> ObservationV2:
    """One fact as an observation; `listing` is given for statement rows, None for a market value."""
    receipt = bundle.receipt_for(fact)
    annual = listing is not None
    context = FinancialContext(
        unit=fact.unit, currency=fact.currency, scale=fact.scale, quantity=fact.quantity,
        period_start=fact.period_start, period_end=fact.period_end, fiscal_period=fact.fiscal_period,
        accounting_standard=listing.accounting_standard if annual else None,
        consolidation_scope=fact.perimeter, frequency="annual" if annual else None,
    )
    return ObservationV2(
        record_id=fact.fact_id, entity_id=fact.entity_id, metric_id=fact.metric_id,
        observation_date=fact.period_end, context=context, value=fact.value,
        category="provider" if fact.capture == "provider_api" else "raw", capture=fact.capture,
        published_at=None if receipt is None else receipt.accepted_at,
        source_record_id=None if receipt is None else receipt.filing_id,
    )


def _predecessors_by_table(
    rows: Sequence[PredecessorRow], names: set[str],
) -> dict[str, tuple[ObservationV2, ...]]:
    grouped: dict[str, list[ObservationV2]] = {}
    for item in rows:
        if item.table_id not in names:
            raise SliceUnavailable(f"table {item.table_id} does not receive predecessor rows")
        if type(item.row) is not ObservationV2 or item.row.category != "house_verified":
            raise SliceUnavailable("a predecessor row must be a house_verified observation")
        grouped.setdefault(item.table_id, []).append(item.row)
    return {name: tuple(found) for name, found in grouped.items()}


def _table(
    table: SliceTable, scope: _Scope, predecessors: tuple[ObservationV2, ...],
) -> ObservationTableV2:
    candidates = scope.market_rows if "market" in table.statements else scope.statement_rows
    rows = [
        row for fact, row in candidates
        if fact.statement in table.statements and fact.capture in table.captures
        and (table.metric_ids is None or fact.metric_id in table.metric_ids)
    ]
    rows = sorted((*rows, *predecessors), key=lambda row: row.record_id)
    if len(rows) > _MAX_ROWS:
        raise SliceUnavailable(f"table {table.table_id} holds more than {_MAX_ROWS:,} observations")
    keys = [tuple(getattr(row, key) for key in _KEYS) for row in rows]
    if len(set(keys)) != len(keys):
        raise SliceUnavailable(
            f"table {table.table_id} holds two rows for one line, date and publication; select one capture"
        )
    grain = (
        "The listing's market value rows on the cutoff date." if "market" in table.statements
        else "Annual statement rows of one issuer at or before the target period end, one per line, date and publication."
        if table.statements else "Verified outputs of parent children, one per parent listing, output and date."
    )
    return ObservationTableV2(
        table_id=table.table_id, grain=grain, keys=_KEYS, nullable=table.nullable, rows=tuple(rows),
    )


def slice_restriction(part: EvidenceSlice) -> tuple[tuple[str, str], ...]:
    """The query entries naming a slice, in `SLICE_FIELDS` order; absent fields are omitted."""
    values = (
        part.entity_id, part.listing_id, part.grain, part.fiscal_period, part.period_end,
        part.scenario_id, part.cutoff.observation_date,
    )
    return tuple(
        (name, value.isoformat() if isinstance(value, date) else value)
        for name, value in zip(SLICE_FIELDS, values, strict=True) if value is not None
    )


def _provenance(bundle: EvidenceBundle, part: EvidenceSlice, tables: Sequence[SliceTable]) -> ResolvedProvenance:
    """Record the restriction on the snapshot, so the saved run states what its child could read."""
    query = list(slice_restriction(part))
    query += [
        ("statement_rows", "annual rows at or before period_end"),
        ("market_rows", "the listing's share class on observation_date"),
    ]
    query += [(f"table.{table.table_id}", table.describe())
              for table in sorted(tables, key=lambda item: item.table_id)]
    return ResolvedProvenance(
        origin="service_resolved", source=_SOURCE, query=tuple(query),
        retrieved_at=bundle.frozen_at, bundle_id=bundle.bundle_id,
    )
