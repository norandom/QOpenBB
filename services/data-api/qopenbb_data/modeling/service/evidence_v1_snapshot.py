"""Emit a child's bundle slice as the v1 snapshot an installed v1 method reads.

An analysis runs the installed `issuer_fcf_yield@1` itself rather than a copy (design,
"Installed v1 methods inside an analysis"). That method, its rules and its
independent reference read v1 snapshots and stay unedited, so the slice reaches it
as an ordinary v1 snapshot:

- The rows are exactly the v2 slice's rows (`resolve_slice`): annual statement rows
  of the issuer at or before the target period end and the listing's market value on
  the cutoff date. Quarter rows never arrive, because the installed selector prefers
  them over the annual figure when present.
- Provenance is `service_acquired` with the bundle's acquisition identity, the
  slice cutoff, and the slice restriction (`slice_restriction()`) leading the query,
  so the run can be admitted as a verified v1 parent of a later child
  (`predecessor_rows._checked_output`). The bundle ID follows in the query because
  a v1 provenance has no field for it. `retrieved_at` is the bundle's freeze time,
  so repeated runs of one child share an input fingerprint.
- The capture label goes: a v1 row has none. Category still keeps a reviewed filing
  line (`raw`) apart from a provider row (`provider`).

Sign convention of capex. `issuer_fcf_yield@1` accepts a capex row only when its
`context.basis` names the convention its sign follows and that equals the
`capex_sign` assumption. The captured fact states how the issuer's layout combines
the printed figure: a line the layout adds is printed negative for an outflow
(`cash_outflow_negative`), a line it deducts is printed positive (`spending_positive`).
The basis is derived from that evidence, never copied from the assumption, so a
mismatched assumption or a printed sign that contradicts its layout is withheld by
the installed rules instead of being made consistent here.
"""

from collections.abc import Sequence

from pydantic import ValidationError

from ..contracts.equity_capture import FilingFact, ProviderFact
from ..contracts.equity_evidence import EvidenceBundle
from ..contracts.inputs import FinancialContext, InputSnapshot, Observation, ObservationTable, SourceProvenance
from ..contracts.v2.inputs import InputSnapshotV2, ObservationV2, ResolvedSource
from .evidence_resolver import EvidenceSource, SliceUnavailable, resolve_slice
from .evidence_slice_tables import SliceTable
from .execution import ExecutionError
from .ports import Principal

# The house capex line and the convention each layout sign implies for it.
CAPEX_METRIC = "capital_expenditures"
CAPEX_SIGN_BASIS = {"additive": "cash_outflow_negative", "subtractive": "spending_positive"}


def resolve_owned_v1_slice(
    store: EvidenceSource, principal: Principal, source: ResolvedSource, tables: Sequence[SliceTable], *,
    schema_id: str,
) -> InputSnapshot:
    """Load the caller's bundle and emit the slice; a foreign or missing bundle is `BundleNotFound`."""
    return resolve_v1_slice(store.load(source.bundle_id, principal), source, tables, schema_id=schema_id)


def resolve_v1_slice(
    bundle: EvidenceBundle, source: ResolvedSource, tables: Sequence[SliceTable], *, schema_id: str,
) -> InputSnapshot:
    """The v1 snapshot of one slice; the same bundle and slice give identical bytes.

    A v1 snapshot holds no `house_verified` rows, so predecessors are refused by the
    caller before resolution; an empty `predecessors` is required here too.
    """
    if source.predecessors:
        raise SliceUnavailable("a version 1 snapshot holds no predecessor rows")
    resolved = resolve_slice(bundle, source, tables, schema_id=schema_id)
    facts = {fact.fact_id: fact for fact in (*bundle.filing_facts, *bundle.provider_facts)}
    try:
        return InputSnapshot(
            schema_id=resolved.schema_id, provenance=_provenance(bundle, resolved), cutoff=resolved.cutoff,
            tables=tuple(
                ObservationTable(
                    table_id=table.table_id, grain=table.grain, keys=table.keys, nullable=table.nullable,
                    rows=tuple(_row(row, facts[row.record_id]) for row in table.rows),
                )
                for table in resolved.tables
            ),
        )
    except ValidationError:
        # The v2 slice already validated; a v1 failure here is a service defect, not a caller error.
        raise ExecutionError("invalid_input_snapshot") from None


def _row(row: ObservationV2, fact: FilingFact | ProviderFact) -> Observation:
    fields = row.model_dump(exclude={"capture", "withheld_reason"})
    if fact.statement == "cash_flow" and fact.metric_id == CAPEX_METRIC:
        fields["context"] = FinancialContext.model_validate(fields["context"] | {"basis": CAPEX_SIGN_BASIS[fact.sign]})
    return Observation.model_validate(fields)


def _provenance(bundle: EvidenceBundle, resolved: InputSnapshotV2) -> SourceProvenance:
    recorded = resolved.provenance
    return SourceProvenance(
        origin="service_acquired", source=recorded.source, query=(*recorded.query, ("bundle_id", bundle.bundle_id)),
        retrieved_at=recorded.retrieved_at, acquisition_id=bundle.acquisition_id,
    )
