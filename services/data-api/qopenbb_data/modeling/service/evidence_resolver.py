"""Resolve one child's slice of a frozen evidence bundle (`equity_evidence@2`) into a v2 snapshot.

A child of an equity analysis is one issuer, one fiscal, scenario or cutoff-date
slice and one method. It reads only its slice (owner decisions 113 and 114):
statement and issuer-report rows of its issuer at or before the target period
end, plus the issuer's listed share-class market rows on the cutoff date.

Three boundaries protect the financial meaning of the slice:
- A later fiscal year or report ending after the target period end never reaches
  an earlier child, so a historical figure cannot rest on a period that had not
  ended (including comparative opening balances of a later report).
- Annual-only tables (`include_interim=False`) exclude interim rows and interim
  balances; tables with `include_interim=True` admit `half_year` and `quarterly`
  statement facts and parsed `issuer_report` anchors with truthful `frequency`.
  A `fiscal_year` slice must still target a fiscal year end of its issuer.
- A quote from another day is never the slice's market value; on the cutoff
  date, every listed share class of the issuer is exposed (closing input-mapping
  open point 2) and `SliceTable.share_classes` narrows when a single class is
  wanted.

Every row keeps its capture and cites its fact: `record_id` is `fact.fact_id`,
`source_record_id` is `fact.report_id`, and `published_at` is `fact.published_at`
(optional; undated rows remain inspectable). Parsed `issuer_report` rows carry
their house `basis`, `frequency` (`report_type`) and `issuer_report_citation`
transformation. Rows are ordered by fact ID so snapshot bytes and fingerprints
are independent of bundle order.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Protocol

from pydantic import ValidationError

from ..contracts.equity_capture import IssuerReportFact, ProviderFact, report_period_end
from ..contracts.equity_evidence import EvidenceBundle, ListingProfile
from ..contracts.inputs import FinancialContext, Transformation
from ..contracts.v2.inputs import (
    EvidenceSlice,
    InputSnapshotV2,
    ObservationTableV2,
    ObservationV2,
    ResolvedProvenance,
    ResolvedSource,
)
from .evidence_slice_tables import SliceTable
from .execution import ExecutionError
from .ports import Principal

Fact = ProviderFact | IssuerReportFact
TableMapper = Callable[[tuple[tuple[Fact, ObservationV2], ...]], tuple[ObservationV2, ...]]
# Two captures of one line for one period and publication share every key; the
# resolver refuses that table instead of choosing between them.
_KEYS = ("entity_id", "metric_id", "observation_date", "published_at")
_SOURCE = "evidence_bundle"
_MAX_ROWS = 10_000
_MAX_TABLES = 64
_MAX_DESCRIPTION = 4_096
SLICE_FIELDS = ("entity_id", "listing_id", "grain", "fiscal_period", "period_end", "scenario_id", "observation_date")


class SliceUnavailable(ValueError):
    """The slice cannot be resolved from this bundle as requested."""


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


PredecessorRows = Callable[
    [EvidenceBundle, ResolvedSource, Principal, Sequence[SliceTable]], Sequence[PredecessorRow]
]


class EvidenceSource(Protocol):
    """The read side of the evidence store: load a bundle under its owner or raise `BundleNotFound`."""

    def load(self, bundle_id: str, principal: Principal) -> EvidenceBundle: ...


def resolve_owned_slice(
    store: EvidenceSource, principal: Principal, source: ResolvedSource, tables: Sequence[SliceTable], *,
    schema_id: str, predecessor_rows: PredecessorRows | None = None,
    table_mappers: Mapping[str, TableMapper] | None = None,
) -> InputSnapshotV2:
    """Load the caller's bundle and resolve the slice; a foreign or missing bundle is `BundleNotFound`."""
    bundle = store.load(source.bundle_id, principal)
    rows: Sequence[PredecessorRow] = ()
    if source.predecessors:
        if predecessor_rows is None:
            raise SliceUnavailable("this service resolves no predecessor references")
        rows = predecessor_rows(bundle, source, principal, tables)
    return resolve_slice(bundle, source, tables, schema_id=schema_id, predecessor_rows=rows,
                         table_mappers=table_mappers)


def resolve_slice(
    bundle: EvidenceBundle, source: ResolvedSource, tables: Sequence[SliceTable], *,
    schema_id: str, predecessor_rows: Sequence[PredecessorRow] = (),
    table_mappers: Mapping[str, TableMapper] | None = None,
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
        _table(table, selected, extra.get(table.table_id, ()), (table_mappers or {}).get(table.table_id))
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
        raise ExecutionError("invalid_input_snapshot") from None


@dataclass(frozen=True)
class _Scope:
    statement_rows: tuple[tuple[Fact, bool, ObservationV2], ...]
    market_rows: tuple[tuple[ProviderFact, ObservationV2], ...]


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
    if part.cutoff != bundle.cutoff_for(part.listing_id):
        raise SliceUnavailable("the slice cutoff differs from the bundle's decision instant")
    market = tuple(
        fact for fact in bundle.issuer_market_values(part.entity_id)
        if fact.period_end == part.cutoff.observation_date
    )
    return _Scope(
        statement_rows=tuple(
            (fact, annual, _row(listing, fact, annual))
            for fact, annual in _statement_facts(bundle, part, listing)
        ),
        market_rows=tuple((fact, _row(None, fact, False)) for fact in market),
    )


def _report_fits(fact: IssuerReportFact, ceiling: date) -> bool:
    ended = report_period_end(fact.report_id)
    return ended is not None and ended <= ceiling and fact.period_end <= ceiling


def _statement_facts(
    bundle: EvidenceBundle, part: EvidenceSlice, listing: ListingProfile,
) -> tuple[tuple[Fact, bool], ...]:
    if part.period_end is None:
        observed = part.cutoff.observation_date
        return tuple(
            (fact, fact.report_type == "annual")
            for fact in bundle.report_facts
            if fact.entity_id == part.entity_id and fact.unit == "shares" and _report_fits(fact, observed)
        )
    provider = tuple(
        fact for fact in bundle.provider_facts
        if fact.entity_id == part.entity_id and fact.statement != "market"
    )
    reports = tuple(fact for fact in bundle.report_facts if fact.entity_id == part.entity_id)
    years = tuple(fact for fact in (*provider, *reports) if fact.period_kind == "fiscal_year")
    year_ends = {fact.period_end for fact in years} | {listing.fiscal_year_end}
    year_ends |= {fact.period_start - timedelta(days=1) for fact in years if fact.period_start is not None}
    if part.grain == "fiscal_year" and part.period_end not in year_ends:
        raise SliceUnavailable(f"{part.period_end} is not a fiscal year end of {part.entity_id}")
    selected: list[tuple[Fact, bool]] = []
    for fact in provider:
        if fact.period_end > part.period_end:
            continue
        annual = fact.period_kind == "fiscal_year" or (
            fact.period_kind == "balance_date"
            and fact.period_end in year_ends
            and fact.report_type in (None, "annual")
        )
        selected.append((fact, annual))
    for fact in reports:
        if _report_fits(fact, part.period_end):
            selected.append((fact, fact.report_type == "annual"))
    return tuple(selected)


def _row(listing: ListingProfile | None, fact: Fact, annual: bool) -> ObservationV2:
    """One fact as an observation; `listing` is given for statement/report rows, None for market."""
    if isinstance(fact, IssuerReportFact):
        context = FinancialContext(
            unit=fact.unit, currency=fact.currency, scale=fact.scale, quantity=fact.quantity,
            period_start=fact.period_start, period_end=fact.period_end,
            fiscal_period=fact.fiscal_period, frequency=fact.report_type, basis=fact.basis,
        )
        cited = (
            (Transformation(
                transformation_id="issuer_report_citation", version="1",
                description=f"report={fact.report_title}; page={fact.page}",
            ),)
            if fact.report_title is not None and fact.page is not None else ()
        )
        return ObservationV2(
            record_id=fact.fact_id, entity_id=fact.entity_id, metric_id=fact.metric_id,
            observation_date=fact.period_end, context=context, value=fact.value,
            category="raw", capture="issuer_report", published_at=fact.published_at,
            source_record_id=fact.report_id, transformations=cited,
        )
    frequency = fact.report_type if fact.report_type is not None else ("annual" if listing is not None and annual else None)
    context = FinancialContext(
        unit=fact.unit, currency=fact.currency, scale=fact.scale, quantity=fact.quantity,
        period_start=fact.period_start, period_end=fact.period_end, fiscal_period=fact.fiscal_period,
        accounting_standard=listing.accounting_standard if listing is not None else None,
        consolidation_scope=fact.perimeter, frequency=frequency,
    )
    return ObservationV2(
        record_id=fact.fact_id, entity_id=fact.entity_id, metric_id=fact.metric_id,
        observation_date=fact.period_end, context=context, value=fact.value,
        category="provider", capture="provider_api",
        published_at=fact.published_at, source_record_id=fact.report_id,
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
    mapper: TableMapper | None,
) -> ObservationTableV2:
    if "market" in table.statements:
        pairs = tuple((fact, row) for fact, row in scope.market_rows if table.selects(fact))
    else:
        pairs = tuple(
            (fact, row) for fact, annual, row in scope.statement_rows
            if (annual or table.include_interim) and table.selects(fact)
        )
    mapped = mapper(pairs) if mapper else tuple(row for _, row in pairs)
    rows = sorted((*mapped, *predecessors), key=lambda row: row.record_id)
    if len(rows) > _MAX_ROWS:
        raise SliceUnavailable(f"table {table.table_id} holds more than {_MAX_ROWS:,} observations")
    keys = [tuple(getattr(row, key) for key in _KEYS) for row in rows]
    if len(set(keys)) != len(keys):
        raise SliceUnavailable(
            f"table {table.table_id} holds two rows for one line, date and publication; "
            "select one capture, perimeter, segment or share class"
        )
    grain = (
        "The issuer's listed market rows on the cutoff date." if "market" in table.statements
        else (
            "Annual and interim statement or issuer-report rows of one issuer at or before the target period end."
            if table.include_interim
            else "Annual statement rows of one issuer at or before the target period end, one per line, date and publication."
        )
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
    includes_interim = any(table.include_interim for table in tables)
    query = list(slice_restriction(part))
    query += [
        ("statement_rows",
         "annual and interim rows at or before period_end" if includes_interim else "annual rows at or before period_end"),
        ("market_rows", "the issuer's listed share classes on observation_date"),
    ]
    query += [(f"table.{table.table_id}", table.describe())
              for table in sorted(tables, key=lambda item: item.table_id)]
    return ResolvedProvenance(
        origin="service_resolved", source=_SOURCE, query=tuple(query),
        retrieved_at=bundle.frozen_at, bundle_id=bundle.bundle_id,
    )
