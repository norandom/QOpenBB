"""Verify earnings variance independently by reconciling integer minor units."""

from collections.abc import Callable
from decimal import Decimal
from functools import partial

from ...contracts import AssumptionSet, InputSnapshot, Observation
from ...contracts.common import parse_decimal
from ..reference import Reference


def _integer_at_scale(value: Decimal, exponent: int) -> int:
    sign, digits, original_exponent = value.as_tuple()
    coefficient = int("".join(str(digit) for digit in digits))
    return (-1 if sign else 1) * coefficient * 10 ** (int(original_exponent) - exponent)


def _reconcile(operands: tuple[Observation, ...]) -> Decimal:
    first, second = (item.value for item in operands)
    assert first is not None and second is not None
    exponent = min(int(operand.as_tuple().exponent) for operand in (first, second))
    result = _integer_at_scale(first, exponent) - _integer_at_scale(second, exponent)
    return parse_decimal(Decimal(f"{result}e{exponent}"))


def _expected(
    inputs: InputSnapshot, assumptions: AssumptionSet, *, prefix: str, unit: str,
) -> Decimal | None:
    if (
        inputs.schema_id != "fmp.earnings_calendar_row" or inputs.provenance.source != "fmp.earnings_calendar"
        or inputs.provenance.origin != "user_supplied"
        or inputs.cutoff is not None or assumptions.version != "1" or assumptions.assumptions
    ):
        return None
    report = assumptions.effective_date
    query = dict(inputs.provenance.query)
    if report > inputs.provenance.retrieved_at.date() or query.get("report_date") != report.isoformat():
        return None
    metrics = (prefix + "_actual", prefix + "_consensus")
    requested = tuple(
        row for table in inputs.tables if table.table_id == "earnings_row"
        for row in table.rows if row.metric_id in metrics
    )
    if len(requested) != 2:
        return None
    ordered = tuple(sorted(requested, key=lambda row: row.metric_id))
    if tuple((row.metric_id, row.category) for row in ordered) != tuple(zip(metrics, ("provider", "estimate"))):
        return None
    if not all(query.get(key) for key in ("symbol", "locator", "disclosure")) or any(
        (row.entity_id, row.source_record_id, row.observation_date) != (query["symbol"], query["locator"], report)
        or row.value is None for row in ordered
    ):
        return None
    contexts = {row.context.fingerprint() for row in ordered}
    if len(contexts) != 1 or (ordered[0].context.unit, ordered[0].context.basis) != (unit, "provider_reported"):
        return None
    if len({query.get(f"{metric}_source_scale") for metric in metrics}) != 1:
        return None
    timestamps = {value for row in ordered for value in (row.published_at, row.vintage_at)} - {None}
    if timestamps and max(timestamps) > inputs.provenance.retrieved_at:
        return None
    try:
        return _reconcile(ordered)
    except ValueError:
        return None


def earnings_variance_reference() -> Reference:
    calculations: dict[str, Callable[[InputSnapshot, AssumptionSet], Decimal | None]] = {
        "eps_variance": partial(_expected, prefix="eps", unit="currency_per_share"),
        "revenue_variance": partial(_expected, prefix="revenue", unit="currency"),
    }
    return Reference("1", calculations, {})
