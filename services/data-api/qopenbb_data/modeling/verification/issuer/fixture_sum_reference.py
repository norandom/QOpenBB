"""Independent reference for the test-only context-sum fixture.

It recomputes the fixture's total by accumulating the stated values table by table,
without importing the fixture, so a changed fixture expression is withheld by the
comparison instead of being verified against itself. The reference does not judge
whether the rows may be added; the fixture withholds mixed contexts before a value
reaches verification. The comparison is exact: adding decimals involves no rounding.
"""

from decimal import Decimal

from ...contracts.inputs import AssumptionSet, InputSnapshot
from ..reference import Reference


def _observed_total(inputs: InputSnapshot, assumptions: AssumptionSet) -> Decimal | None:
    total, counted = Decimal(0), 0
    for table in inputs.tables:
        if table.table_id != "observations":
            continue
        for row in table.rows:
            if row.value is not None:
                total += row.value
                counted += 1
    return total if counted else None


def fixture_sum_reference() -> Reference:
    return Reference("1", {"total": _observed_total}, {})
