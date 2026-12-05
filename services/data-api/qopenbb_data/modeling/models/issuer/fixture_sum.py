"""A test-only v2 method that ships in the v2 registry. It never produces a financial result.

The v2 path needs one installed method before the real issuer methods arrive: to
prove that discovery, the run store and the reader carry a v2 run end to end, and
later to chain a parent's verified output into a child as a `house_verified` row.
This fixture sums the observation values that share one financial context. Its
model ID, schema IDs, entity type and output definition all say "test-only", so a
saved run can never be mistaken for an issuer figure. No public route evaluates it:
`/modeling/v2` only lists methods and reads saved runs.

Adding amounts is meaningful only when every row is the same kind of amount. A sum
of EUR millions and USD thousands, or of a stock and a flow, would be a number
without a meaning, so the fixture withholds instead of adding rows whose currency,
scale, quantity or period differ. Its independent reference lives under
`verification/issuer/` and recomputes the value without importing this module.
"""

from decimal import Decimal

from pydantic import ValidationError

from ...contracts.descriptors import ModelDescriptor, OutputDescriptor
from ...contracts.inputs import AssumptionSet
from ...contracts.trace import TraceEntry
from ...contracts.v2.inputs import InputSnapshotV2, ObservationV2
from ...contracts.v2.results import OutputContext
from ..protocol_v2 import CandidateOutputV2, CandidateResultV2

FIXTURE_TABLE = "observations"
# Trace entries cite at most 256 source records, so the fixture reads at most that many rows.
FIXTURE_MAX_ROWS = 256


class ContextSumFixture:
    """Test-only fixture: the sum of same-context currency amounts in one table."""

    def describe(self) -> ModelDescriptor:
        return ModelDescriptor(
            model_id="test-only-context-sum", method_version="1",
            input_schema_id="test-only-observations", input_schema_version="2",
            output_schema_id="test-only-context-sum-result", rule_set_version="1", reference_version="1",
            entity_types=("test-only-entity",), period_types=("fiscal_year",), input_ids=(FIXTURE_TABLE,),
            outputs=(OutputDescriptor(
                output_id="total", unit="currency", required_input_ids=(FIXTURE_TABLE,),
                semantic_definition=(
                    "TEST-ONLY FIXTURE, not a financial result: the sum of the non-null values in "
                    "table 'observations', stated in the single currency context the rows share."
                ),
            ),),
        )

    def calculate(self, inputs: InputSnapshotV2, assumptions: AssumptionSet) -> CandidateResultV2:
        rows = tuple(
            row for table in inputs.tables if table.table_id == FIXTURE_TABLE
            for row in table.rows if row.value is not None
        )
        context, reason = _shared_context(rows)
        if context is None:
            return CandidateResultV2(outputs=(
                CandidateOutputV2(output_id="total", value=None, reason=reason, context=None),
            ))
        trace = TraceEntry(
            trace_id="trace-total", formula_id="test_only_context_sum", formula_version="1",
            expression="sum of the observation values", output_id="total", input_ids=(FIXTURE_TABLE,),
            source_record_ids=tuple(row.record_id for row in rows),
        )
        total = sum((row.value for row in rows if row.value is not None), Decimal(0))
        return CandidateResultV2(
            outputs=(CandidateOutputV2(output_id="total", value=total, context=context),), trace=(trace,),
        )


def _shared_context(rows: tuple[ObservationV2, ...]) -> tuple[OutputContext | None, str | None]:
    """Return the one currency context every row shares, or the reason there is none."""
    if not rows:
        return None, "No observation in table 'observations' carries a value"
    if len(rows) > FIXTURE_MAX_ROWS:
        return None, f"More than {FIXTURE_MAX_ROWS} observations cannot be traced"
    contexts = {row.context for row in rows}
    if len(contexts) > 1:
        return None, "Observations differ in currency, scale, quantity or period and cannot be added"
    (shared,) = contexts
    if shared.unit != "currency":
        return None, "The fixture adds currency amounts only"
    try:
        return OutputContext.model_validate(shared.model_dump()), None
    except ValidationError:
        return None, "The observations do not state a currency, scale, quantity and period end"
