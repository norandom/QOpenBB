"""Annual free cash flow of an issuer from house statement lines: `issuer_annual_fcf@1`.

This module owns the method that calculates one fiscal year's FCF by the
indirect method, for an actual or a projected year of continuing operations.
It starts from consolidated profit, adds back depreciation, amortization and
each named non-cash item, deducts the increase in operating working capital net
of named non-cash movements and the cash paid to settle stock compensation,
and then deducts gross capital spending and lease principal paid. FCF is
calculated from the supplied lines and is never read from a provider field.

The result is consolidated and after interest, so it is the figure both the
equity yield and the valuation build on. Net borrowing is carried as supplied
for the valuation and never enters FCF. A missing required line, a
contradicting sign or mixed currencies withhold the year; negative FCF and a
genuine zero are results.

Today the module states the method's inputs and outputs. `annual_fcf_reports.py`
chooses the one report the year is read from and `annual_fcf_lines.py` reads
that report's `house_lines` rows into lines in statement sign with their cash
effect, or into the reasons the year cannot be read. The arithmetic on
that reading is not built yet, so `calculate` withholds every output and says
which of the two is the cause.

Follows section 2 of design-annual-fcf.md and the accepted input-mapping.md for
actual years and section 4 for projected years. The report checks of the same
method identity live in `report_checks.py`; the independent recalculation lives
in `verification/issuer/annual_fcf_reference.py`.
"""

from ...contracts.descriptors import ModelDescriptor, OutputDescriptor
from ...contracts.inputs import AssumptionSet
from ...contracts.v2.inputs import InputSnapshotV2
from ..protocol_v2 import CandidateOutputV2, CandidateResultV2
from .annual_fcf_lines import HOUSE_LINES, LINE_RULES, OTHER_NAMED_ITEMS, read_year

ANCHORS, LAST_ACTUAL_YEAR = "anchors", "last_actual_year"
_REASON_LIMIT = 4000

# The outputs that are not a supplied line repeated: (definition, unit).
_DERIVED = {
    OTHER_NAMED_ITEMS: ("Sum of every other non-cash item the report names; each stays its own line in the trace",
                        "currency"),
    "owc_change": ("Closing less opening net operating working capital, less the named non-cash movements; "
                   "positive for an increase, which FCF deducts", "currency"),
    "derived_operating_cash_flow": (
        "Operating cash flow derived from net income, after interest and current tax expense", "currency"),
    "fcf": ("Consolidated free cash flow after interest and before net borrowing", "currency"),
    "fcf_after_stock_compensation_cost": (
        "FCF less the equity-settled stock compensation expense, shown for information", "currency"),
    "closing_operating_working_capital": (
        "Operating assets less operating liabilities at the year end", "currency"),
    "line_check_residual": ("Largest absolute residual of the supplied lines against their report anchors", "currency"),
    "line_check_code": ("Worst tie code of the line checks: 0 pass, 1 within rounding, 2 fail", "code"),
    "operating_cash_flow_residual": (
        "Reported operating cash flow less the derived figure and the named items of the comparison", "currency"),
    "operating_cash_flow_code": (
        "Tie code of the operating cash flow comparison: 0 pass, 1 within rounding, 2 fail", "code"),
    "validation_status": (
        "1 when the year ties to its annual report anchors (validated), 0 when calculated, not validated", "code"),
}
# The order of the mapping's output table.
OUTPUT_IDS = (
    "net_income", "net_income_nci", "da_ppe", "da_intangibles", "da_right_of_use",
    "noncash_stock_compensation", "noncash_stock_compensation_cash_settled", "noncash_deferred_tax",
    "noncash_impairment", OTHER_NAMED_ITEMS, "owc_movement_acquired", "owc_movement_disposed",
    "owc_movement_translation", "owc_movement_reclassified", "owc_change", "stock_compensation_cash_paid",
    "derived_operating_cash_flow", "capex_ppe", "capex_intangibles", "lease_principal", "fcf",
    "fcf_after_stock_compensation_cost", "net_borrowing", "closing_operating_working_capital",
    "asset_sale_proceeds", "acquisitions", "business_disposals", "discontinued_operations",
    "line_check_residual", "line_check_code", "owc_write_down", "operating_cash_flow_residual",
    "operating_cash_flow_code", "validation_status",
)
_CHECKED = ("line_check_residual", "line_check_code", "operating_cash_flow_residual", "operating_cash_flow_code",
            "validation_status")
_NOT_CALCULATED = (
    "The year's house lines are read; issuer_annual_fcf@1 does not calculate its outputs yet, so no figure is shown"
)


class AnnualFcf:
    """`issuer_annual_fcf@1`: the annual FCF of one actual or projected year from house statement lines."""

    def describe(self) -> ModelDescriptor:
        return ModelDescriptor(
            model_id="issuer_annual_fcf", method_version="1",
            input_schema_id="issuer_annual_fcf.inputs", input_schema_version="2",
            output_schema_id="issuer_annual_fcf.outputs", rule_set_version="1", reference_version="1",
            entity_types=("issuer",), period_types=("fiscal_year", "scenario_year"),
            input_ids=(ANCHORS, HOUSE_LINES, LAST_ACTUAL_YEAR),
            outputs=tuple(_output(output_id) for output_id in OUTPUT_IDS),
        )

    def calculate(self, inputs: InputSnapshotV2, assumptions: AssumptionSet) -> CandidateResultV2:
        reading = read_year(inputs, assumptions)
        reason = _reason(reading.faults) if reading.faults else _NOT_CALCULATED
        # A withheld candidate states no context: nothing was calculated in any currency.
        return CandidateResultV2(outputs=tuple(
            CandidateOutputV2(output_id=output_id, value=None, reason=reason, context=None)
            for output_id in OUTPUT_IDS
        ))


def _output(output_id: str) -> OutputDescriptor:
    if output_id in _DERIVED:
        definition, unit = _DERIVED[output_id]
    else:
        definition, unit = f"{LINE_RULES[output_id].meaning}; in statement sign as supplied", "currency"
    tables = (HOUSE_LINES, ANCHORS) if output_id in _CHECKED else (HOUSE_LINES,)
    return OutputDescriptor(output_id=output_id, unit=unit, semantic_definition=definition, required_input_ids=tables)


def _reason(faults: tuple[str, ...]) -> str:
    """Every fault of the year in one withholding reason, cut where a reason's length ends."""
    kept: list[str] = []
    for fault in faults:
        if len("; ".join((*kept, fault))) > _REASON_LIMIT:
            return "; ".join(kept or [fault[:_REASON_LIMIT]]) + f"; and {len(faults) - max(len(kept), 1)} more"
        kept.append(fault)
    return "; ".join(kept)
