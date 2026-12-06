"""A verified parent output enters a child as one `house_verified` row (requirements 3.4, 5.6, 6.1, 6.5).

The design ("The v2 path", "Predecessor rows") fixes what the row says. Its value and
financial context are the parent output's; a v1 parent contributes only dimensionless
outputs, and only when the service acquired its inputs on the bundle's acquisition, so
a caller-supplied number never becomes a service result. A historical row is dated at
its period end, a forecast row at the child's cutoff date with the forecast period in
its context. Its availability is the latest availability among the records the parent
cited, never the parent's computation time, and a parent citing an undated record
gives an undated row that the child's eligibility rules refuse. The row cites the
parent output fingerprint, so a duplicated parent run leaves the child unchanged.

Parents here are evaluated in process with the installed lifecycle and saved in the
real stores; `test_predecessor_chain` runs the same rules through real children.
"""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError
from qopenbb_data.modeling.contracts.descriptors import ModelDescriptor, OutputDescriptor
from qopenbb_data.modeling.contracts.inputs import (
    AssumptionSet,
    EvaluationCutoff,
    FinancialContext,
    InputSnapshot,
    Observation,
    ObservationTable,
    SourceProvenance,
)
from qopenbb_data.modeling.contracts.results import ModelRun, VerificationEvidence
from qopenbb_data.modeling.contracts.trace import TraceEntry
from qopenbb_data.modeling.contracts.v2 import (
    InputSnapshotV2,
    ModelRunV2,
    ObservationTableV2,
    ObservationV2,
    OutputContext,
    OutputResultV2,
    PredecessorReference,
    ResolvedProvenance,
    ResolvedSource,
)
from qopenbb_data.modeling.models.issuer.fixture_sum import ContextSumFixture
from qopenbb_data.modeling.models.protocol import CandidateOutput, CandidateResult
from qopenbb_data.modeling.models.protocol_v2 import CandidateOutputV2, CandidateResultV2
from qopenbb_data.modeling.models.registry import ModelRegistry
from qopenbb_data.modeling.service.evidence_resolver import SliceTable, resolve_slice, slice_restriction
from qopenbb_data.modeling.service.ports import Principal
from qopenbb_data.modeling.service.predecessor_rows import PredecessorRefused, PredecessorResolver
from qopenbb_data.modeling.service.run_store import FileRunStore
from qopenbb_data.modeling.validation.lifecycle import evaluate_run
from qopenbb_data.modeling.verification.issuer.fixture_sum_reference import fixture_sum_reference
from qopenbb_data.modeling.verification.reference import Reference
from test_equity_evidence_contracts import listing
from test_evidence_slice_resolution import evidence_slice, fy2024_receipt, synthetic_bundle

OWNER = Principal(subject="owner-1")
OTHER = Principal(subject="owner-2")
FIXTURE = ("test-only-context-sum", "1")
EXCLUSIONS = ("test-only-exclusion-count", "1")
LEVEL = ("test-only-level", "1")
TOTAL_AND_HALF = ("test-only-total-and-half", "1")
AMOUNT = ("test-only-amount", "1")
FIXTURE_SCHEMA = "test-only-observations"
V2_CLASSES = {"candidate_class": CandidateResultV2, "output_class": OutputResultV2, "run_class": ModelRunV2}
CREATED = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
# FY2024 operating cash flow less capex spending of the synthetic SAP bundle.
FY2024_TOTAL = Decimal("4400000000")
# Plans: a parent reads its slice only; a child's `observations` table also receives
# predecessor rows; the exclusion counter reads predecessors only and admits null rows.
PARENT_PLAN = (SliceTable(table_id="observations", statements=("cash_flow",), captures=("provider_api",)),)
CHILD_PLAN = (
    SliceTable(table_id="observations", statements=("cash_flow",), captures=("provider_api",), predecessors=True),
)
EXCLUSION_PLAN = (SliceTable(table_id="parents", predecessors=True, nullable=True),)


class ExclusionCount:
    """Test-only v2 method: counts the withheld predecessors of a nullable table and cites each one.

    It stands in for `peer_benchmark`, which counts and lists the parents it excludes.
    """

    def describe(self):
        return ModelDescriptor(
            model_id=EXCLUSIONS[0], method_version=EXCLUSIONS[1], input_schema_id="test-only-parents",
            input_schema_version="2", output_schema_id="test-only-exclusions", rule_set_version="1",
            reference_version="1", entity_types=("test-only-entity",), period_types=("cutoff_date",),
            input_ids=("parents",),
            outputs=(OutputDescriptor(
                output_id="excluded", unit="count", required_input_ids=("parents",),
                semantic_definition="TEST-ONLY: the number of withheld predecessor rows in table 'parents'",
            ),),
        )

    def calculate(self, inputs, assumptions):
        rows = tuple(row for table in inputs.tables if table.table_id == "parents" for row in table.rows)
        withheld = tuple(row for row in rows if row.value is None)
        listed = "; ".join(row.withheld_reason for row in withheld) or "none"
        trace = TraceEntry(
            trace_id="trace-excluded", formula_id="test_only_exclusion_count", formula_version="1",
            expression=f"count of withheld predecessors: {listed}", output_id="excluded", input_ids=("parents",),
            source_record_ids=tuple(row.record_id for row in withheld),
        )
        context = OutputContext(unit="count", currency=None, scale=0, quantity="stock",
                                period_end=inputs.cutoff.observation_date)
        return CandidateResultV2(
            outputs=(CandidateOutputV2(output_id="excluded", value=Decimal(len(withheld)), context=context),),
            trace=(trace,),
        )


class TotalAndHalf:
    """Test-only v2 method with two outputs, so one run can verify `total` and not `half`.

    It also has an output named `total`, so a fixture run named under this identity
    is decided by the method identity check alone.
    """

    def describe(self):
        outputs = tuple(OutputDescriptor(
            output_id=name, unit="currency", required_input_ids=("observations",),
            semantic_definition=f"TEST-ONLY: {meaning} of the values in table 'observations'",
        ) for name, meaning in (("total", "the sum"), ("half", "half the sum")))
        return ModelDescriptor(
            model_id=TOTAL_AND_HALF[0], method_version=TOTAL_AND_HALF[1], input_schema_id=FIXTURE_SCHEMA,
            input_schema_version="2", output_schema_id="test-only-total-and-half", rule_set_version="1",
            reference_version="1", entity_types=("test-only-entity",), period_types=("fiscal_year",),
            input_ids=("observations",), outputs=outputs,
        )

    def calculate(self, inputs, assumptions):
        base = ContextSumFixture().calculate(inputs, assumptions)
        (total,), (trace,) = base.outputs, base.trace
        half = TraceEntry.model_validate(
            trace.model_dump() | {"trace_id": "trace-half", "output_id": "half", "expression": "half the sum"})
        return CandidateResultV2(
            outputs=(total, CandidateOutputV2(output_id="half", value=total.value / 2, context=total.context)),
            trace=(trace, half),
        )


def observed_sum(inputs, assumptions):
    return sum((row.value for table in inputs.tables for row in table.rows if row.value is not None), Decimal(0))


def misstated_half(inputs, assumptions):
    """A reference that disagrees with `half` by one euro, so the lifecycle withholds it."""
    return observed_sum(inputs, assumptions) / 2 + 1


def count_withheld(inputs, assumptions):
    """Independent count: rows carrying a withholding reason, whatever their value field says."""
    return Decimal(sum(1 for table in inputs.tables for row in table.rows if row.withheld_reason is not None))


class SuppliedLevel:
    """Test-only v1 method: the sum of table 'observations' in the unit it declares."""

    def __init__(self, unit="percent", model_id=LEVEL[0]):
        self.unit, self.model_id = unit, model_id

    def describe(self):
        return ModelDescriptor(
            model_id=self.model_id, method_version="1", input_schema_id="test-only-level-inputs",
            output_schema_id="test-only-level", rule_set_version="1", reference_version="1",
            entity_types=("test-only-entity",), period_types=("fiscal_year",), input_ids=("observations",),
            outputs=(OutputDescriptor(
                output_id="level", unit=self.unit, required_input_ids=("observations",),
                semantic_definition="TEST-ONLY: the sum of table 'observations'",
            ),),
        )

    def calculate(self, inputs, assumptions):
        rows = tuple(row for table in inputs.tables for row in table.rows if row.value is not None)
        trace = TraceEntry(
            trace_id="trace-level", formula_id="test_only_level", formula_version="1", expression="sum",
            output_id="level", input_ids=("observations",), source_record_ids=tuple(row.record_id for row in rows),
        )
        total = sum((row.value for row in rows), Decimal(0))
        return CandidateResult(outputs=(CandidateOutput(output_id="level", value=total),), trace=(trace,))


def level_total(inputs, assumptions):
    return sum((row.value for table in inputs.tables for row in table.rows if row.value is not None), Decimal(0))


LEVEL_REFERENCE = Reference("1", {"level": level_total}, {})


def registry():
    return ModelRegistry((
        ContextSumFixture(), ExclusionCount(), TotalAndHalf(), SuppliedLevel(), SuppliedLevel("currency", AMOUNT[0]),
    ))


def assumptions():
    return AssumptionSet.model_validate({"version": "1", "effective_date": "2026-11-26"})


@pytest.fixture
def run_root(tmp_path):
    root = tmp_path / "runs"
    root.mkdir(mode=0o700)
    return root


def resolver(run_root):
    return PredecessorResolver(FileRunStore(run_root), FileRunStore(run_root / "v2", ModelRunV2), registry())


INSTALLED = object()


def v2_parent(run_root, snapshot, *, model=None, reference=INSTALLED, owner=OWNER, created=CREATED):
    """Evaluate a v2 parent with the installed lifecycle and save it under its owner."""
    model = model or ContextSumFixture()
    run = evaluate_run(
        model.describe(), snapshot, assumptions(), run_id="0" * 32, owner_id=owner.subject, created_at=created,
        rules=(), calculate=lambda inputs, assumption_set, eligible: model.calculate(inputs, assumption_set),
        reference=fixture_sum_reference() if reference is INSTALLED else reference, **V2_CLASSES,
    )
    run_id = FileRunStore(run_root / "v2", ModelRunV2).save(run, owner)
    return run.model_copy(update={"run_id": run_id})


def bundle_parent(run_root, evidence, part, **options):
    """A fixture parent on its own bundle slice, as the analysis plan would evaluate it."""
    source = ResolvedSource(bundle_id=evidence.bundle_id, slice=part)
    return v2_parent(run_root, resolve_slice(evidence, source, PARENT_PLAN, schema_id=FIXTURE_SCHEMA), **options)


def fingerprint(run, output_id=None):
    """The saved fingerprint of the named output, or of the run's only output."""
    if output_id is None:
        (output,) = run.outputs
    else:
        output = next(item for item in run.outputs if item.output_id == output_id)
    return VerificationEvidence.fingerprint_output(output, run.trace, run.checks)


def reference(run, part, *, input_id="observations", **changes):
    output_id = changes.pop("output_id", run.outputs[0].output_id)
    fields = {
        "input_id": input_id, "model_id": run.descriptor.model_id, "method_version": run.descriptor.method_version,
        "output_id": output_id, "parent_slice": part, "run_id": run.run_id,
        "output_fingerprint": fingerprint(run, output_id if len(run.outputs) > 1 else None),
    }
    return PredecessorReference(**(fields | changes))


def rows(run_root, evidence, references, *, child=None, tables=CHILD_PLAN, principal=OWNER):
    child = child or evidence_slice(evidence)
    source = ResolvedSource(bundle_id=evidence.bundle_id, slice=child, predecessors=tuple(references))
    return resolver(run_root)(evidence, source, principal, tables)


def amount(record_id, value, *, published_at, vintage_at=None, period=("2027-01-01", "2027-12-31"), **changes):
    """A synthetic EUR flow row of a hand-built parent snapshot."""
    fields = {
        "record_id": record_id, "entity_id": "SAP", "metric_id": f"line_{record_id}", "observation_date": period[1],
        "context": {"unit": "currency", "currency": "EUR", "quantity": "flow",
                    "period_start": period[0], "period_end": period[1]},
        "value": value, "category": "estimate", "capture": "provider_api", "published_at": published_at,
        "vintage_at": vintage_at, "source_record_id": f"source-{record_id}",
    }
    return ObservationV2.model_validate(fields | changes)


def parent_snapshot(evidence, part, observations):
    """A v2 parent snapshot recording the parent slice exactly as the resolver records it."""
    provenance = ResolvedProvenance(
        origin="service_resolved", source="evidence_bundle", query=slice_restriction(part),
        retrieved_at=evidence.frozen_at, bundle_id=evidence.bundle_id,
    )
    table = ObservationTableV2(
        table_id="observations", grain="Test-only parent rows", nullable=False,
        keys=("entity_id", "metric_id", "observation_date", "published_at"), rows=tuple(observations),
    )
    return InputSnapshotV2(schema_id=FIXTURE_SCHEMA, provenance=provenance, tables=(table,), cutoff=part.cutoff)


def forecast_slice(evidence):
    return evidence_slice(evidence, grain="scenario_year", period="FY2027", period_end="2027-12-31", scenario_id="base")


def v1_snapshot(evidence, part, *, origin="service_acquired", acquisition_id=None, cutoff=INSTALLED,
                published_at=None, vintage_at=None):
    """A v1 snapshot of the parent slice; `service_acquired` on the bundle acquisition is what task 3.4 emits.

    A v1 snapshot does not bound its rows by the cutoff, so `published_at` and
    `vintage_at` may date the second row after the decision instant.
    """
    context = FinancialContext(unit="percent", quantity="rate", period_end=date(2024, 12, 31))
    receipt = fy2024_receipt().accepted_at
    observed = tuple(
        Observation(record_id=f"level-{index}", entity_id="SAP", metric_id=f"level_part_{index}",
                    observation_date=date(2024, 12, 31), context=context, value=Decimal(value), category="provider",
                    published_at=(published_at or receipt) if index else receipt,
                    vintage_at=vintage_at if index else None, source_record_id="sec.sap-20f-fy2024")
        for index, value in enumerate(("3.5", "0.25"))
    )
    provenance = SourceProvenance(
        origin=origin, source="evidence_bundle", query=slice_restriction(part), retrieved_at=evidence.frozen_at,
        acquisition_id=None if origin == "user_supplied" else acquisition_id or evidence.acquisition_id,
    )
    return InputSnapshot(
        schema_id="test-only-level-inputs", provenance=provenance,
        cutoff=part.cutoff if cutoff is INSTALLED else cutoff,
        tables=(ObservationTable(table_id="observations", grain="Test-only level parts", nullable=False,
                                 keys=("entity_id", "metric_id", "observation_date"), rows=observed),),
    )


def v1_parent(run_root, evidence, part, *, model=None, owner=OWNER, **provenance):
    """A verified v1 run saved in the v1 store, built in process because task 3.4 does not exist yet."""
    model = model or SuppliedLevel()
    snapshot = v1_snapshot(evidence, part, **provenance)
    run = evaluate_run(
        model.describe(), snapshot, assumptions(), run_id="0" * 32, owner_id=owner.subject, created_at=CREATED,
        rules=(), calculate=lambda inputs, assumption_set, eligible: model.calculate(inputs, assumption_set),
        reference=LEVEL_REFERENCE,
    )
    assert type(run) is ModelRun and run.outputs[0].status == "verified"
    run_id = FileRunStore(run_root).save(run, owner)
    return run.model_copy(update={"run_id": run_id})


# --- Value, context, identity --------------------------------------------------------


def test_a_verified_v2_parent_becomes_one_house_verified_row_with_its_value_and_context(run_root):
    evidence = synthetic_bundle()
    part = evidence_slice(evidence)
    parent = bundle_parent(run_root, evidence, part)
    (output,) = parent.outputs
    assert (output.status, output.value) == ("verified", FY2024_TOTAL)
    (item,) = rows(run_root, evidence, [reference(parent, part)])
    row = item.row
    assert item.table_id == "observations" and type(row) is ObservationV2
    assert (row.category, row.capture, row.withheld_reason) == ("house_verified", None, None)
    assert row.value == output.value
    assert row.context == FinancialContext.model_validate(output.context.model_dump())
    assert row.metric_id == "test-only-context-sum.total"
    # Keyed by the parent slice's listing, so share classes of one issuer stay distinct rows.
    assert row.entity_id == "SAP.DE"
    assert row.observation_date == date(2024, 12, 31)
    assert row.source_record_id == fingerprint(parent)
    # Availability is the receipt of the cited FY2024 filing, not the parent's computation time.
    assert row.published_at == fy2024_receipt().accepted_at
    assert parent.run_id not in row.model_dump_json()
    # The row states whose output it is, for which listing, period and scenario.
    (stated,) = row.transformations
    assert "test-only-context-sum@1" in stated.description and "SAP.DE" in stated.description
    assert "FY2024" in stated.description


def test_a_duplicated_parent_run_yields_the_identical_row(run_root):
    evidence = synthetic_bundle()
    part = evidence_slice(evidence)
    first = bundle_parent(run_root, evidence, part)
    second = bundle_parent(run_root, evidence, part, created=datetime(2026, 12, 6, tzinfo=UTC))
    assert first.run_id != second.run_id and fingerprint(first) == fingerprint(second)
    (one,), (other,) = (rows(run_root, evidence, [reference(run, part)]) for run in (first, second))
    assert one.row.model_dump_json() == other.row.model_dump_json()


# --- Dating and information time --------------------------------------------------------


def test_a_forecast_parent_is_dated_at_the_childs_cutoff_with_the_forecast_period_in_its_context(run_root):
    evidence = synthetic_bundle()
    part = forecast_slice(evidence)
    snapshot = parent_snapshot(evidence, part, [
        amount("f1", "100", published_at="2025-02-27T12:00:00+00:00"),
        amount("f2", "25", published_at="2026-03-01T08:00:00+00:00"),
    ])
    parent = v2_parent(run_root, snapshot)
    (item,) = rows(run_root, evidence, [reference(parent, part)])
    child = evidence_slice(evidence)
    assert item.row.observation_date == child.cutoff.observation_date == date(2026, 11, 26)
    assert (item.row.context.period_start, item.row.context.period_end) == (date(2027, 1, 1), date(2027, 12, 31))
    assert item.row.value == Decimal(125)
    assert "scenario base" in item.row.transformations[0].description
    # Dated at the cutoff, the forecast row stays eligible for the child.
    assert child.cutoff.is_eligible(item.row)


def test_availability_is_the_latest_publication_or_vintage_among_the_cited_records(run_root):
    evidence = synthetic_bundle()
    part = forecast_slice(evidence)
    snapshot = parent_snapshot(evidence, part, [
        amount("f1", "100", published_at="2025-02-27T12:00:00+00:00", vintage_at="2026-06-30T09:00:00+00:00"),
        amount("f2", "25", published_at="2026-03-01T08:00:00+00:00"),
    ])
    (item,) = rows(run_root, evidence, [reference(v2_parent(run_root, snapshot), part)])
    assert item.row.published_at == datetime(2026, 6, 30, 9, 0, tzinfo=UTC)


def test_a_parent_citing_an_undated_record_gives_an_undated_row_the_child_cannot_use(run_root):
    # The dated record's receipt must not stand in for the undated one: the row would look
    # available while part of its evidence has no publication time.
    evidence = synthetic_bundle()
    part = forecast_slice(evidence)
    snapshot = parent_snapshot(evidence, part, [
        amount("f1", "100", published_at="2025-02-27T12:00:00+00:00"),
        amount("f2", "25", published_at=None, source_record_id=None),
    ])
    (item,) = rows(run_root, evidence, [reference(v2_parent(run_root, snapshot), part)])
    assert item.row.value == Decimal(125) and item.row.published_at is None
    assert not evidence_slice(evidence).cutoff.is_eligible(item.row)


def test_a_bundle_parent_without_a_receipt_yields_an_undated_row(run_root):
    # ACME's FY2024 cash flow has no filing receipt in the bundle.
    evidence = synthetic_bundle()
    part = evidence_slice(evidence, entity_id="ACME", listing_id="ACME.US", cutoff=evidence.cutoff_for("ACME.US"))
    parent = bundle_parent(run_root, evidence, part)
    assert parent.outputs[0].status == "verified"
    (item,) = rows(run_root, evidence, [reference(parent, part)])
    assert (item.row.entity_id, item.row.published_at) == ("ACME.US", None)


def test_a_parent_from_a_later_bundle_cannot_enter_the_child(run_root):
    # A later decision instant could rest on information the child's cutoff excludes.
    evidence = synthetic_bundle()
    later = type(evidence).model_validate(evidence.model_dump() | {
        "bundle_id": "bundle-sap-later", "decision_at": "2026-11-26T15:00:00+00:00",
        "evaluated_at": "2026-11-26T15:00:00+00:00",
    })
    part = forecast_slice(later)
    snapshot = parent_snapshot(later, part, [amount("f1", "100", published_at="2026-11-26T14:00:00+00:00")])
    parent = v2_parent(run_root, snapshot)
    # Under its own slice the reference names another decision instant than this bundle's;
    # under the child bundle's slice, the run was resolved from another bundle.
    for parent_slice, code in ((part, "parent_slice"), (forecast_slice(evidence), "parent_source")):
        assert refusal(run_root, evidence, [reference(parent, parent_slice)]).code == code


# --- v1 parents ------------------------------------------------------------------------


def test_a_dimensionless_v1_parent_on_the_bundle_acquisition_takes_issuer_and_period_from_its_slice(run_root):
    evidence = synthetic_bundle()
    part = evidence_slice(evidence)
    parent = v1_parent(run_root, evidence, part)
    (item,) = rows(run_root, evidence, [reference(parent, part)])
    row = item.row
    assert (row.value, row.category, row.capture) == (Decimal("3.75"), "house_verified", None)
    assert row.context == FinancialContext(unit="percent", quantity="rate", period_end=date(2024, 12, 31),
                                           fiscal_period="FY2024")
    assert (row.entity_id, row.metric_id, row.observation_date) == ("SAP.DE", "test-only-level.level", date(2024, 12, 31))
    assert row.source_record_id == fingerprint(parent)
    assert row.published_at == fy2024_receipt().accepted_at


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"acquisition_id": "acq-another-2026-11-26"}, "parent_source"),
        ({"origin": "user_supplied"}, "parent_source"),
        ({"model": SuppliedLevel("currency", AMOUNT[0])}, "parent_unit"),
    ],
    ids=["other-acquisition", "caller-supplied", "currency-amount"],
)
def test_a_v1_parent_outside_the_bundle_acquisition_or_with_a_dimension_is_refused(run_root, changes, code):
    evidence = synthetic_bundle()
    part = evidence_slice(evidence)
    parent = v1_parent(run_root, evidence, part, **changes)
    with pytest.raises(PredecessorRefused) as refused:
        rows(run_root, evidence, [reference(parent, part)])
    assert refused.value.code == code


# --- Refusals ---------------------------------------------------------------------------


def refusal(run_root, evidence, references, **options):
    with pytest.raises(PredecessorRefused) as refused:
        rows(run_root, evidence, references, **options)
    return refused.value


def test_a_missing_and_a_foreign_parent_are_the_same_not_found(run_root):
    evidence = synthetic_bundle()
    part = evidence_slice(evidence)
    foreign = bundle_parent(run_root, evidence, part, owner=OTHER)
    absent = reference(foreign, part, run_id="a" * 32)
    errors = [refusal(run_root, evidence, [item]) for item in (reference(foreign, part), absent)]
    assert [(error.code, error.args) for error in errors] == [("parent_not_found", ("parent_not_found: predecessor run not found",))] * 2


def test_each_store_reads_only_its_own_run_class(run_root):
    evidence = synthetic_bundle()
    part = evidence_slice(evidence)
    v2_run, v1_run = bundle_parent(run_root, evidence, part), v1_parent(run_root, evidence, part)
    # A v1 run ID named under a v2 method, and a v2 run ID under a v1 method.
    crossed = (reference(v2_run, part, run_id=v1_run.run_id), reference(v1_run, part, run_id=v2_run.run_id))
    assert [refusal(run_root, evidence, [item]).code for item in crossed] == ["parent_not_found"] * 2


@pytest.mark.parametrize(
    ("case", "code"),
    [
        ("withheld-reference", "parent_withheld"),
        ("withheld-output", "parent_withheld"),
        ("unverified-output", "parent_unverified"),
        ("fingerprint", "parent_fingerprint"),
        ("method", "parent_method"),
        ("unknown-method", "parent_method"),
        ("table", "predecessor_table"),
        ("slice", "parent_slice"),
    ],
)
def test_an_unusable_parent_is_refused_for_a_method_without_a_nullable_predecessor_table(run_root, case, code):
    evidence = synthetic_bundle()
    part = evidence_slice(evidence)
    if case == "withheld-output":
        parent = bundle_parent(run_root, evidence, part, reference=Reference("1", {"total": lambda i, a: Decimal(1)}, {}))
        assert parent.outputs[0].status == "withheld"
    elif case == "unverified-output":
        parent = bundle_parent(run_root, evidence, part, reference=None)
        assert parent.outputs[0].status == "unverified"
    else:
        parent = bundle_parent(run_root, evidence, part)
    changes = {
        "withheld-reference": {"withheld_reason": "The plan withholds this parent"},
        "fingerprint": {"output_fingerprint": "0" * 64},
        "method": {"model_id": EXCLUSIONS[0], "output_id": "excluded"},
        "unknown-method": {"method_version": "2"},
        "table": {"input_id": "parents"},
        "slice": {"parent_slice": evidence_slice(evidence, period="FY2025", period_end="2025-12-31")},
    }.get(case, {})
    tables = (*CHILD_PLAN, SliceTable(table_id="parents", statements=("balance_sheet",)))
    assert refusal(run_root, evidence, [reference(parent, part, **changes)], tables=tables).code == code


def test_the_contract_refuses_the_same_parent_output_twice():
    evidence = synthetic_bundle()
    part = evidence_slice(evidence)
    twice = PredecessorReference(
        input_id="observations", model_id=FIXTURE[0], method_version=FIXTURE[1], output_id="total",
        parent_slice=part, run_id="b" * 32, output_fingerprint="e" * 64,
    )
    other_run = twice.model_copy(update={"run_id": "c" * 32})
    for pair in ((twice, twice), (twice, PredecessorReference.model_validate(other_run.model_dump()))):
        with pytest.raises(ValidationError, match="duplicate predecessor"):
            ResolvedSource(bundle_id=evidence.bundle_id, slice=part, predecessors=pair)


# --- Nullable predecessor tables -------------------------------------------------------


def cutoff_slice(evidence, listing_id="SAP.DE"):
    return evidence_slice(evidence, grain="cutoff_date", period=None, period_end=None, listing_id=listing_id,
                          cutoff=evidence.cutoff_for(listing_id))


def test_a_withheld_parent_becomes_a_null_row_with_its_reason_in_a_nullable_table(run_root):
    evidence = synthetic_bundle()
    # On a cutoff-date slice the fixture has no rows and withholds without stating a context.
    part = cutoff_slice(evidence)
    parent = bundle_parent(run_root, evidence, part)
    (output,) = parent.outputs
    assert (output.status, output.context) == ("withheld", None)
    reason = "Parent total withheld: no observation"
    (item,) = rows(run_root, evidence, [reference(parent, part, input_id="parents", withheld_reason=reason)],
                   child=cutoff_slice(evidence), tables=EXCLUSION_PLAN)
    row = item.row
    assert (row.value, row.withheld_reason, row.source_record_id) == (None, reason, fingerprint(parent))
    # Built from the descriptor unit and the parent slice; what the amount was is unknown.
    assert row.context == FinancialContext(unit="currency", quantity="unknown", period_end=date(2026, 11, 26))
    assert row.observation_date == date(2026, 11, 26)


def test_a_verified_parent_the_plan_withholds_keeps_its_stated_context(run_root):
    evidence = synthetic_bundle()
    part = evidence_slice(evidence)
    parent = bundle_parent(run_root, evidence, part)
    reason = "Filing span missed the target period"
    (item,) = rows(run_root, evidence, [reference(parent, part, input_id="parents", withheld_reason=reason)],
                   child=cutoff_slice(evidence), tables=EXCLUSION_PLAN)
    assert (item.row.value, item.row.withheld_reason) == (None, reason)
    assert item.row.context == FinancialContext.model_validate(parent.outputs[0].context.model_dump())


def test_a_never_evaluated_parent_becomes_a_null_row_citing_its_reference(run_root):
    evidence = synthetic_bundle()
    part = evidence_slice(evidence)
    unevaluated = PredecessorReference(
        input_id="parents", model_id=FIXTURE[0], method_version=FIXTURE[1], output_id="total",
        parent_slice=part, withheld_reason="Balance sheet tie failed",
    )
    (item,) = rows(run_root, evidence, [unevaluated], child=cutoff_slice(evidence), tables=EXCLUSION_PLAN)
    assert item.row.source_record_id == unevaluated.row_source_record_id() == unevaluated.fingerprint()
    assert item.row.context == FinancialContext(unit="currency", quantity="unknown", period_end=date(2024, 12, 31),
                                                fiscal_period="FY2024")
    assert (item.row.value, item.row.published_at) == (None, None)
    # The same reason on a non-nullable table is refused.
    assert refusal(run_root, evidence, [unevaluated.model_copy(update={"input_id": "observations"})]).code == "parent_withheld"


# --- Multi-issuer keying ----------------------------------------------------------------


def test_parents_of_two_share_classes_and_two_issuers_are_distinct_rows_of_one_table(run_root):
    evidence = synthetic_bundle()
    slices = [evidence_slice(evidence, listing_id=listing_id, cutoff=evidence.cutoff_for(listing_id))
              for listing_id in ("SAP.DE", "SAPP.DE")]
    slices.append(evidence_slice(evidence, entity_id="ACME", listing_id="ACME.US", cutoff=evidence.cutoff_for("ACME.US")))
    parents = [bundle_parent(run_root, evidence, part) for part in slices]
    # Both share classes read one issuer's statements, so their outputs are identical.
    assert fingerprint(parents[0]) == fingerprint(parents[1])
    references = [reference(parent, part, input_id="parents") for parent, part in zip(parents, slices, strict=True)]
    found = rows(run_root, evidence, references, child=cutoff_slice(evidence), tables=EXCLUSION_PLAN)
    assert [item.row.entity_id for item in found] == ["SAP.DE", "SAPP.DE", "ACME.US"]
    assert len({item.row.record_id for item in found}) == 3
    snapshot = resolve_slice(
        evidence, ResolvedSource(bundle_id=evidence.bundle_id, slice=cutoff_slice(evidence), predecessors=tuple(references)),
        EXCLUSION_PLAN, schema_id="test-only-parents", predecessor_rows=found,
    )
    assert len(snapshot.tables[0].rows) == 3



# --- Review round 1: each gate check decides a case on its own ---------------------------


@pytest.mark.parametrize(
    ("status", "verifier"),
    [("unverified", Reference("1", {"total": observed_sum}, {})),
     ("withheld", Reference("1", {"total": observed_sum, "half": misstated_half}, {}))],
    ids=["unverified", "withheld"],
)
def test_the_named_output_must_be_verified_whatever_the_runs_other_outputs_say(run_root, status, verifier):
    evidence = synthetic_bundle()
    part = evidence_slice(evidence)
    parent = bundle_parent(run_root, evidence, part, model=TotalAndHalf(), reference=verifier)
    assert {item.output_id: item.status for item in parent.outputs} == {"total": "verified", "half": status}
    half = reference(parent, part, output_id="half")
    assert half.output_fingerprint == fingerprint(parent, "half")
    assert refusal(run_root, evidence, [half]).code == f"parent_{status}"
    # The verified output of the same run is admitted.
    (item,) = rows(run_root, evidence, [reference(parent, part, output_id="total")])
    assert item.row.value == FY2024_TOTAL


def test_a_run_named_under_another_method_with_the_same_output_is_refused(run_root):
    evidence = synthetic_bundle()
    part = evidence_slice(evidence)
    parent = bundle_parent(run_root, evidence, part)
    # The other method also defines `total`, and the fingerprint is the run's own.
    renamed = reference(parent, part, model_id=TOTAL_AND_HALF[0], method_version=TOTAL_AND_HALF[1])
    assert renamed.output_fingerprint == fingerprint(parent)
    assert refusal(run_root, evidence, [renamed]).code == "parent_method"


def test_a_parent_from_another_bundle_at_the_same_decision_instant_is_refused(run_root):
    evidence = synthetic_bundle()
    copy = type(evidence).model_validate(evidence.model_dump() | {"bundle_id": "bundle-sap-copy"})
    part = evidence_slice(evidence)
    assert evidence_slice(copy) == part
    parent = bundle_parent(run_root, copy, part)
    assert refusal(run_root, evidence, [reference(parent, part)]).code == "parent_source"


def test_a_v1_parent_citing_information_after_the_decision_instant_is_refused(run_root):
    evidence = synthetic_bundle()
    part = evidence_slice(evidence)
    later = "2026-11-26T12:00:00+00:00"
    for dates in ({"published_at": later}, {"vintage_at": later}):
        parent = v1_parent(run_root, evidence, part, **dates)
        assert refusal(run_root, evidence, [reference(parent, part)]).code == "parent_availability"


class RedatedRuns:
    """Serves saved v2 runs with every input row re-dated after validation.

    The v2 run contract cannot hold such a row; this stands for a defect elsewhere
    that the predecessor check must still refuse as a typed caller-side error.
    """

    def __init__(self, store, published_at):
        self._store, self._published_at = store, published_at

    def get(self, run_id, principal):
        run = self._store.get(run_id, principal)
        tables = tuple(table.model_copy(update={"rows": tuple(
            row.model_copy(update={"published_at": self._published_at}) for row in table.rows
        )}) for table in run.inputs.tables)
        return run.model_copy(update={"inputs": run.inputs.model_copy(update={"tables": tables})})


def test_a_v2_parent_citing_information_after_the_decision_instant_is_refused(run_root):
    evidence = synthetic_bundle()
    part = evidence_slice(evidence)
    parent = bundle_parent(run_root, evidence, part)
    redated = RedatedRuns(FileRunStore(run_root / "v2", ModelRunV2), datetime(2026, 11, 26, 12, 0, tzinfo=UTC))
    source = ResolvedSource(bundle_id=evidence.bundle_id, slice=part, predecessors=(reference(parent, part),))
    with pytest.raises(PredecessorRefused) as refused:
        PredecessorResolver(FileRunStore(run_root), redated, registry())(evidence, source, OWNER, CHILD_PLAN)
    assert refused.value.code == "parent_availability"


@pytest.mark.parametrize("cutoff", ["absent", "other-decision"])
def test_a_v1_parent_without_the_slice_cutoff_is_refused(run_root, cutoff):
    evidence = synthetic_bundle()
    part = evidence_slice(evidence)
    # Same local date, so the recorded query still matches; only the cutoff differs.
    other = EvaluationCutoff(observation_date=part.cutoff.observation_date, decision_at="2026-11-26T10:00:00+00:00",
                             evaluated_at="2026-11-26T10:00:00+00:00", session_timezone="Europe/Berlin")
    parent = v1_parent(run_root, evidence, part, cutoff=None if cutoff == "absent" else other)
    assert refusal(run_root, evidence, [reference(parent, part)]).code == "parent_slice"


@pytest.mark.parametrize("wrong", ["unknown-listing", "other-cutoff"])
def test_a_never_evaluated_parent_must_name_a_slice_of_this_bundle(run_root, wrong):
    evidence = synthetic_bundle()
    other = EvaluationCutoff(observation_date="2026-11-26", decision_at="2026-11-26T10:00:00+00:00",
                             evaluated_at="2026-11-26T10:00:00+00:00", session_timezone="Europe/Berlin")
    part = (evidence_slice(evidence, listing_id="NOPE.DE") if wrong == "unknown-listing"
            else evidence_slice(evidence, cutoff=other))
    unevaluated = PredecessorReference(
        input_id="parents", model_id=FIXTURE[0], method_version=FIXTURE[1], output_id="total",
        parent_slice=part, withheld_reason="Balance sheet tie failed",
    )
    refused = refusal(run_root, evidence, [unevaluated], child=cutoff_slice(evidence), tables=EXCLUSION_PLAN)
    assert refused.code == "parent_slice"


def test_a_forecast_row_is_dated_at_the_childs_cutoff_date_not_the_parents(run_root):
    # Nothing in a bundle keeps every listing on one local date: at 15:30 UTC it is
    # already the next day in Tokyo, so a Tokyo parent's cutoff date follows Berlin's.
    base = synthetic_bundle()
    tokyo = listing(listing_id="TKY.T", entity_id="TKY", symbol="TKY", exchange="XTKS", session_timezone="Asia/Tokyo",
                    trading_currency="JPY", reporting_currency="JPY", latest_filing_id=None)
    evidence = type(base).model_validate(base.model_dump() | {
        "decision_at": "2026-11-26T15:30:00+00:00", "evaluated_at": "2026-11-26T15:30:00+00:00",
        "listings": [*base.model_dump()["listings"], tokyo.model_dump()],
    })
    child = evidence_slice(evidence)
    part = evidence_slice(evidence, entity_id="TKY", listing_id="TKY.T", grain="scenario_year", period="FY2027",
                          period_end="2027-12-31", scenario_id="base", cutoff=evidence.cutoff_for("TKY.T"))
    assert (child.cutoff.observation_date, part.cutoff.observation_date) == (date(2026, 11, 26), date(2026, 11, 27))
    parent = v2_parent(run_root, parent_snapshot(evidence, part, [
        amount("t1", "100", published_at="2026-03-01T08:00:00+00:00", entity_id="TKY"),
    ]))
    (item,) = rows(run_root, evidence, [reference(parent, part)], child=child)
    assert item.row.observation_date == date(2026, 11, 26)
    assert child.cutoff.is_eligible(item.row)
