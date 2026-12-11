"""The annual FCF example as v2 snapshots, built under the accepted input mapping.

`.kiro/specs/equity-analysis-storybook/input-mapping.md` is the authority for every
convention here. This is the module tests import. It builds, from the rows of
`issuer_example_rows.py` and the figures of `issuer_example_data.py`:

- the three actual years (`actual_year_snapshot`): house lines, anchors, named items;
- the five projected years (`projected_year_snapshot`);
- the valuation's five predecessor tables (`valuation_snapshot`) and the yield's
  tables (`yield_snapshot`), with the annual FCF results as `house_verified` rows;
- the assumption set of each.

Each snapshot records its bundle and slice the way the resolver does, so a run on it
passes predecessor admission. Read-only for the method lanes. A rerun for another
issuer replaces only the `Identity`; `Identity.of_bundle` reads it from a saved bundle.
"""

from collections.abc import Iterable

from qopenbb_data.modeling.contracts.inputs import Assumption, AssumptionSet
from qopenbb_data.modeling.contracts.v2 import (
    EvidenceSlice,
    InputSnapshotV2,
    ObservationTableV2,
    ObservationV2,
    ResolvedProvenance,
)
from qopenbb_data.modeling.service.evidence_resolver import slice_restriction

from . import issuer_example_data as data
from .issuer_example_data import Year
from .issuer_example_rows import (
    ANNUAL_FCF,
    CALCULATED_NOT_VALIDATED,
    EXAMPLE_IDENTITY,
    LAST_ACTUAL_YEAR_OUTPUTS,
    TIE_FAIL,
    TIE_PASS,
    TIE_WITHIN_ROUNDING,
    VALIDATED,
    VALUATION_OUTPUTS,
    YIELD_OUTPUTS,
    Identity,
    Report,
    actual_slice,
    anchor_rows,
    annual_fcf_rows,
    annual_report,
    house_line_rows,
    market_rows,
    output_context,
    predecessor_reference,
    projected_line_rows,
    projected_slice,
    share_count_rows,
    valuation_slice,
    yield_slice,
)

# The row builders are re-exported, so a test imports this one module.
__all__ = [
    "ANNUAL_FCF", "ANNUAL_FCF_SCHEMA", "CALCULATED_NOT_VALIDATED", "EXAMPLE_IDENTITY", "KEYS",
    "LAST_ACTUAL_YEAR_OUTPUTS", "TIE_FAIL", "TIE_PASS", "TIE_WITHIN_ROUNDING", "VALIDATED", "VALUATION_OUTPUTS",
    "VALUATION_SCHEMA", "YIELD_OUTPUTS", "YIELD_SCHEMA", "Identity", "Report", "actual_slice",
    "actual_year_assumptions", "actual_year_snapshot", "anchor_rows", "annual_fcf_rows", "annual_report",
    "house_line_rows", "market_rows", "output_context", "predecessor_reference", "projected_line_rows",
    "projected_slice", "projected_year_assumptions", "projected_year_snapshot", "share_count_rows",
    "valuation_assumptions", "valuation_slice", "valuation_snapshot", "yield_assumptions", "yield_slice",
    "yield_snapshot",
]

# The input schema each method declares; the lifecycle refuses a snapshot under another name.
ANNUAL_FCF_SCHEMA = "issuer_annual_fcf.inputs"
VALUATION_SCHEMA = "issuer_fcf_valuation.inputs"
YIELD_SCHEMA = "issuer_equity_fcf_yield.inputs"
# The resolver's table key. Two reports' versions of a line differ in `metric_id`, see `Report`.
KEYS = ("entity_id", "metric_id", "observation_date", "published_at")
_PREDECESSOR_GRAIN = "Verified outputs of parent children, one per parent listing, output and date."
_SUPPLIED = ("supplied_tables", "synthetic issuer-neutral example tables supplied by the test builder, not bundle facts")


# Assumptions


def _stated(assumption_id: str, value: object, value_type: str, rationale: str, unit: str | None = None) -> Assumption:
    return Assumption(assumption_id=assumption_id, value_type=value_type, value=value, origin="user_supplied",
                      rationale=rationale, author=data.AUTHOR, unit=unit)


def _stated_absent(year: Year, source: str) -> list[Assumption]:
    return [_stated(f"stated_absent.{name}", True, "boolean", f"{source} has no such line") for name in year.stated_absent]


def actual_year_assumptions(year: Year) -> AssumptionSet:
    """The lines the annual report of the year does not have, each stated as a boolean assumption.

    The set's version is the report identity and its effective date the period end,
    which binds every statement to that one report.
    """
    report = annual_report(year)
    return AssumptionSet(version=report.report_id, effective_date=year.period_end,
                         assumptions=_stated_absent(year, report.title))


def projected_year_assumptions(year: Year) -> AssumptionSet:
    """The projection's identity, owner and statements; the same for every projected year but its absent lines."""
    stated = [
        _stated("projection_owner", "Synthetic analyst projection, base case", "text",
                "The analyst who authored the projected lines owns them"),
        _stated("projected_net_income_excludes_interest_on_excess_cash", True, "boolean",
                "Excess cash is added by the valuation, so its interest is left out of projected profit"),
    ]
    return AssumptionSet(version=data.ASSUMPTION_IDENTITY, effective_date=data.ACTUAL_YEARS[-1].period_end,
                         assumptions=stated + _stated_absent(year, "The projection"))


def valuation_assumptions() -> AssumptionSet:
    """The valuation's rates, leverage policy and claims; each is stated by its owner and none has a default."""
    money = "currency"
    stated = [
        _stated("cost_of_equity", data.COST_OF_EQUITY, "decimal", "Stated by the analyst; not estimated here", "ratio"),
        _stated("terminal_growth", data.TERMINAL_GROWTH, "decimal", "Perpetual growth after year five", "ratio"),
        _stated("leverage_policy", "debt_grows_with_terminal_growth", "text",
                "Debt excluding lease liabilities grows with terminal growth"),
        _stated("debt_at_valuation_date", data.DEBT_AT_VALUATION_DATE, "decimal",
                "Debt excluding lease liabilities at the last fiscal year end", money),
        _stated("noncontrolling_interest_value", data.NONCONTROLLING_INTEREST_VALUE, "decimal",
                "Value of noncontrolling interests, deducted from the equity value", money),
        # The rationale of the excess cash is how it was determined; the result repeats it.
        _stated("excess_cash", data.EXCESS_CASH, "decimal", data.EXCESS_CASH_BASIS, money),
        _stated("preferred_equity_none", True, "boolean", "The issuer has no preferred equity"),
        # An assumption has no currency or scale of its own, so the set states them once.
        _stated("valuation_currency", data.CURRENCY, "text", "Currency of the monetary assumptions"),
        _stated("valuation_scale", data.SCALE, "integer", "Power-of-ten scale of the monetary assumptions"),
    ]
    return AssumptionSet(version=data.ASSUMPTION_IDENTITY, effective_date=data.ACTUAL_YEARS[-1].period_end,
                         assumptions=stated)


def yield_assumptions() -> AssumptionSet:
    """Which share classes are listed, stated per class and never inferred from a missing price.

    A listed class without a price then reads as "market value missing". An unlisted
    class states `listed.<class>` false and needs `conversion_ratio.<class>.<listed class>`.
    """
    last = annual_report(data.ACTUAL_YEARS[-1])
    stated = [_stated(f"listed.{data.SHARE_CLASS}", True, "boolean", f"{last.title} names the class as listed")]
    return AssumptionSet(version=f"share-classes.{last.report_id}", effective_date=last.period_end, assumptions=stated)


# Snapshots


def _table(table_id: str, grain: str, rows: Iterable[ObservationV2], nullable: bool = False) -> ObservationTableV2:
    ordered = tuple(sorted(rows, key=lambda row: row.record_id))
    return ObservationTableV2(table_id=table_id, grain=grain, keys=KEYS, nullable=nullable, rows=ordered)


def _snapshot(identity: Identity, schema_id: str, part: EvidenceSlice, built: Iterable[ObservationTableV2]) -> InputSnapshotV2:
    """Record the slice as the resolver does, so that predecessor admission accepts a run on this snapshot."""
    provenance = ResolvedProvenance(
        origin="service_resolved", source="evidence_bundle", query=(*slice_restriction(part), _SUPPLIED),
        retrieved_at=identity.frozen_at, bundle_id=identity.bundle_id,
    )
    ordered = tuple(sorted(built, key=lambda item: item.table_id))
    return InputSnapshotV2(schema_id=schema_id, provenance=provenance, tables=ordered, cutoff=part.cutoff)


def _annual_fcf_snapshot(identity: Identity, part: EvidenceSlice, lines: Iterable[ObservationV2],
                         anchors: Iterable[ObservationV2], last_actual: Iterable[ObservationV2]) -> InputSnapshotV2:
    return _snapshot(identity, ANNUAL_FCF_SCHEMA, part, (
        _table("house_lines", "House statement lines of one fiscal year, one per line, report and balance date.", lines),
        _table("anchors", "Anchor figures typed from the issuer's annual report, one per figure and balance date.", anchors),
        _table("last_actual_year", _PREDECESSOR_GRAIN, last_actual, nullable=True),
    ))


def actual_year_snapshot(identity: Identity, year: Year, *, capture: str = "provider_api", anchored: bool = True,
                         report: Report | None = None, other_versions: Iterable[ObservationV2] = ()) -> InputSnapshotV2:
    """One actual year for `issuer_annual_fcf@1`. `other_versions` adds another report's rows of the same year."""
    lines = (*house_line_rows(identity, year, report=report, capture=capture), *other_versions)
    anchors = anchor_rows(identity, year, report=report) if anchored else ()
    return _annual_fcf_snapshot(identity, actual_slice(identity, year), lines, anchors, ())


def projected_year_snapshot(identity: Identity, year: Year) -> InputSnapshotV2:
    """One projected year. Year one also reads the last actual year's status and closing working capital."""
    last = data.ACTUAL_YEARS[-1]
    first = year.label == data.PROJECTED_YEARS[0].label
    parents = annual_fcf_rows(identity, last, table_id="last_actual_year", output_ids=LAST_ACTUAL_YEAR_OUTPUTS) if first else ()
    return _annual_fcf_snapshot(identity, projected_slice(identity, year), projected_line_rows(identity, year), (), parents)


def valuation_snapshot(identity: Identity) -> InputSnapshotV2:
    """Five nullable tables, one forecast year each: two forecast years of one output would share the table key."""
    built = [
        _table(f"annual_fcf_year_{number}", _PREDECESSOR_GRAIN,
               annual_fcf_rows(identity, year, table_id=f"annual_fcf_year_{number}", output_ids=VALUATION_OUTPUTS),
               nullable=True)
        for number, year in enumerate(data.PROJECTED_YEARS, 1)
    ]
    return _snapshot(identity, VALUATION_SCHEMA, valuation_slice(identity), built)


def yield_snapshot(identity: Identity) -> InputSnapshotV2:
    """The latest actual year's results, the cutoff-date market rows and the anchored share counts."""
    last = data.ACTUAL_YEARS[-1]
    return _snapshot(identity, YIELD_SCHEMA, yield_slice(identity), (
        _table("annual_fcf", _PREDECESSOR_GRAIN,
               annual_fcf_rows(identity, last, table_id="annual_fcf", output_ids=YIELD_OUTPUTS), nullable=True),
        _table("market", "The listing's market value rows on the cutoff date.", market_rows(identity)),
        _table("share_counts", "Shares outstanding per share class, typed from the issuer's latest report.",
               share_count_rows(identity, last)),
    ))
