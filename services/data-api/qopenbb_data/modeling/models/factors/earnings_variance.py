"""Reported-minus-consensus comparisons within one FMP earnings calendar row."""

from decimal import Context, Decimal, localcontext

from ...contracts import AssumptionSet, InputSnapshot, ModelDescriptor, Observation, TraceEntry, TraceValue
from ...contracts.common import parse_decimal
from ..protocol import CandidateOutput, CandidateResult, Model
from .method_inputs import factor_descriptor, input_rows

MODEL_ID = "issuer_earnings_variance"
INPUT_SCHEMA = "fmp.earnings_calendar_row"
TABLE = "earnings_row"
SOURCE = "fmp.earnings_calendar"
EXPRESSION = "reported actual − provider consensus estimate"
OUTPUT_FIELDS = {
    "eps_variance": ("eps_actual", "eps_consensus", "currency_per_share"),
    "revenue_variance": ("revenue_actual", "revenue_consensus", "currency"),
}


def operand_pair(inputs: InputSnapshot, assumptions: AssumptionSet, output_id: str) -> tuple[Observation, Observation]:
    if (
        inputs.schema_id != INPUT_SCHEMA or inputs.provenance.source != SOURCE
        or inputs.provenance.origin != "user_supplied"
        or inputs.cutoff is not None or assumptions.assumptions or assumptions.version != "1"
    ):
        raise ValueError("The comparison requires one observed FMP calendar row without adjustments or a historical cutoff")
    actual_metric, estimate_metric, unit = OUTPUT_FIELDS[output_id]
    rows = input_rows(inputs, TABLE)
    actuals = [row for row in rows if row.metric_id == actual_metric]
    estimates = [row for row in rows if row.metric_id == estimate_metric]
    if len(actuals) != 1 or len(estimates) != 1:
        raise ValueError("Exactly one actual and one consensus observation are required")
    actual, estimate = actuals[0], estimates[0]
    query = dict(inputs.provenance.query)
    day = assumptions.effective_date
    if (
        actual.observation_date != day or estimate.observation_date != day
        or query.get("report_date") != day.isoformat() or day > inputs.provenance.retrieved_at.date()
        or not query.get("symbol") or actual.entity_id != query["symbol"] or estimate.entity_id != actual.entity_id
        or not query.get("locator") or not query.get("disclosure") or actual.source_record_id != query["locator"]
        or estimate.source_record_id != actual.source_record_id
    ):
        raise ValueError("Actual and consensus must share the selected listing, report date and source row")
    if actual.category != "provider" or estimate.category != "estimate":
        raise ValueError("Actual and consensus must retain their provider and estimate roles")
    if (
        actual.context != estimate.context or actual.context.unit != unit
        or actual.context.basis != "provider_reported"
        or query.get(f"{actual_metric}_source_scale") != query.get(f"{estimate_metric}_source_scale")
    ):
        raise ValueError("Actual and consensus have incompatible units, scale, currency, period or basis")
    if any(
        timestamp is not None and timestamp > inputs.provenance.retrieved_at
        for row in (actual, estimate) for timestamp in (row.published_at, row.vintage_at)
    ):
        raise ValueError("An operand timestamp is later than the source retrieval")
    if actual.value is None or estimate.value is None:
        raise ValueError("An actual or consensus value is unavailable")
    return actual, estimate


def exact_difference(actual: Decimal, estimate: Decimal) -> Decimal:
    # Two 38-digit inputs can span 76 decimal places. Check the exact result before encoding it.
    with localcontext(Context(prec=80)):
        try:
            return parse_decimal(actual - estimate)
        except ValueError as exc:
            raise ValueError("The exact variance is outside the financial decimal range") from exc


def _trace_value(row: Observation) -> TraceValue:
    context = row.context
    return TraceValue(
        name=row.record_id, value=row.value, unit=context.unit,
        currency=context.currency, scale=context.scale,
        period_start=context.period_start, period_end=context.period_end,
    )


class EarningsVarianceModel(Model):
    def describe(self) -> ModelDescriptor:
        return factor_descriptor(
            MODEL_ID, "listing", (TABLE,),
            tuple((output_id, EXPRESSION, unit, "decimal") for output_id, (_, _, unit) in OUTPUT_FIELDS.items()),
            period_type="report_event",
        ).model_copy(update={"input_schema_id": INPUT_SCHEMA})

    def input_issues(self, inputs: InputSnapshot, assumptions: AssumptionSet) -> dict[str, str]:
        issues = {}
        for output_id in OUTPUT_FIELDS:
            try:
                actual, estimate = operand_pair(inputs, assumptions, output_id)
                assert actual.value is not None and estimate.value is not None
                exact_difference(actual.value, estimate.value)
            except ValueError as exc:
                issues[output_id] = str(exc)
        return issues

    def calculate_subset(
        self, inputs: InputSnapshot, assumptions: AssumptionSet, eligible: tuple[str, ...]
    ) -> CandidateResult:
        outputs = []
        trace = []
        for output_id in eligible:
            actual, estimate = operand_pair(inputs, assumptions, output_id)
            assert actual.value is not None and estimate.value is not None
            variance = exact_difference(actual.value, estimate.value)
            outputs.append(CandidateOutput(output_id=output_id, value=variance))
            trace.append(TraceEntry(
                trace_id=output_id, formula_id=output_id, formula_version="1", expression=EXPRESSION,
                output_id=output_id, input_ids=(TABLE,), source_record_ids=(actual.record_id, estimate.record_id),
                substitutions=(_trace_value(actual), _trace_value(estimate)),
                check_ids=(f"eligible_inputs.{output_id}",),
            ))
        return CandidateResult(outputs=tuple(outputs), trace=tuple(trace))

    def calculate(self, inputs: InputSnapshot, assumptions: AssumptionSet) -> CandidateResult:
        issues = self.input_issues(inputs, assumptions)
        calculated = self.calculate_subset(inputs, assumptions, tuple(key for key in OUTPUT_FIELDS if key not in issues))
        return CandidateResult(
            outputs=(*calculated.outputs, *(CandidateOutput(output_id=key, value=None, reason=reason)
                                           for key, reason in issues.items())),
            trace=calculated.trace,
        )
