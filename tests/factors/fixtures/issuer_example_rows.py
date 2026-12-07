"""Rows of the annual FCF example under the accepted input mapping.

`.kiro/specs/equity-analysis-storybook/input-mapping.md` is the authority for every
convention here; this module is its executable form for the synthetic figures of
`issuer_example_data.py`. It holds the identity a rerun replaces, the report
identity, the slices, and the rows: house lines, anchors, market rows and the annual
FCF results as `house_verified` predecessor rows. `issuer_example_tables.py` puts
them into snapshots and is the module tests import.

Nothing here calculates FCF. The predecessor rows carry the example's expected
figures, so the valuation and the yield can be built before annual FCF exists.

Read-only for the method lanes.
"""

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from decimal import Decimal
from hashlib import sha256

from qopenbb_data.modeling.contracts.equity_evidence import EvidenceBundle
from qopenbb_data.modeling.contracts.inputs import EvaluationCutoff, FinancialContext, Transformation
from qopenbb_data.modeling.contracts.v2 import EvidenceSlice, ObservationV2, OutputContext, PredecessorReference

from . import issuer_example_data as data
from .issuer_example_data import Year

# The validation status and the tie results travel as decimal codes (decision 41). Any other
# status value, and a null, reads as not validated; any other tie value is a failed check.
VALIDATED, CALCULATED_NOT_VALIDATED = Decimal(1), Decimal(0)
TIE_PASS, TIE_WITHIN_ROUNDING, TIE_FAIL = Decimal(0), Decimal(1), Decimal(2)

ANNUAL_FCF = ("issuer_annual_fcf", "1")

# The annual FCF outputs each child reads, by output ID.
VALUATION_OUTPUTS = (
    "net_income", "da_ppe", "da_intangibles", "da_right_of_use", "noncash_stock_compensation",
    "noncash_stock_compensation_cash_settled", "noncash_deferred_tax", "noncash_impairment",
    "noncash_other_named_items", "stock_compensation_cash_paid", "closing_operating_working_capital",
    "capex_ppe", "capex_intangibles", "lease_principal", "fcf", "net_borrowing",
)
YIELD_OUTPUTS = ("fcf", "net_income", "net_income_nci", "validation_status")
LAST_ACTUAL_YEAR_OUTPUTS = ("closing_operating_working_capital", "validation_status")
_CODE_OUTPUTS = ("validation_status", "line_check_code", "operating_cash_flow_code")
# FCF is after interest, so it pairs with the cost of equity; the valuation refuses another pairing.
_AFTER_INTEREST = ("fcf", "fcf_after_stock_compensation_cost")


@dataclass(frozen=True)
class Identity:
    """The identifiers a rerun replaces: the bundle, its freeze time and cutoff, the issuer and the listing."""

    bundle_id: str
    frozen_at: datetime
    cutoff: EvaluationCutoff
    entity_id: str
    listing_id: str

    @classmethod
    def of_bundle(cls, bundle: EvidenceBundle, listing_id: str) -> "Identity":
        """Read the identity as the resolver does: the bundle's cutoff for the listing and its freeze time."""
        return cls(
            bundle_id=bundle.bundle_id, frozen_at=bundle.frozen_at, cutoff=bundle.cutoff_for(listing_id),
            entity_id=bundle.listing(listing_id).entity_id, listing_id=listing_id,
        )


_DECISION = datetime(2026, 3, 31, 16, 0, tzinfo=UTC)
EXAMPLE_IDENTITY = Identity(
    bundle_id="bundle-synthetic-issuer-a-2026-03-31", frozen_at=datetime(2026, 3, 31, 16, 5, tzinfo=UTC),
    cutoff=EvaluationCutoff(
        observation_date=date(2026, 3, 31), decision_at=_DECISION, evaluated_at=_DECISION, session_timezone="UTC",
    ),
    entity_id="SYNTHETIC-ISSUER-A", listing_id="SYNA.TEST",
)


@dataclass(frozen=True)
class Report:
    """One issuer report. Its identity needs no receipt: the report type and the period end it covers."""

    kind: str  # annual, half_year or quarterly
    period_end: date
    title: str
    published: date | None = None

    @property
    def report_id(self) -> str:
        return f"{self.kind}.{self.period_end.isoformat()}"

    @property
    def published_at(self) -> datetime | None:
        # A report states a date, not a time. 00:00:00 UTC of that date is the claimed instant
        # (decision 45): it is in the table key and is compared with the decision instant.
        return None if self.published is None else datetime.combine(self.published, time(), tzinfo=UTC)


def annual_report(year: Year) -> Report:
    """The annual report of an actual year: the single report all its lines and anchors come from."""
    return Report(kind="annual", period_end=year.period_end, title=data.report_title(year))


# Slices


def actual_slice(identity: Identity, year: Year) -> EvidenceSlice:
    return EvidenceSlice(entity_id=identity.entity_id, listing_id=identity.listing_id, grain="fiscal_year",
                         fiscal_period=year.label, period_end=year.period_end, cutoff=identity.cutoff)


def projected_slice(identity: Identity, year: Year) -> EvidenceSlice:
    return EvidenceSlice(entity_id=identity.entity_id, listing_id=identity.listing_id, grain="scenario_year",
                         fiscal_period=year.label, period_end=year.period_end, scenario_id=data.SCENARIO_ID,
                         cutoff=identity.cutoff)


def valuation_slice(identity: Identity) -> EvidenceSlice:
    """The scenario valued as of the last actual fiscal year end, which is the date the equity value carries."""
    return projected_slice(identity, data.ACTUAL_YEARS[-1])


def yield_slice(identity: Identity) -> EvidenceSlice:
    return EvidenceSlice(entity_id=identity.entity_id, listing_id=identity.listing_id, grain="cutoff_date",
                         cutoff=identity.cutoff)


# Rows


def _context(year: Year, *, basis: str | None, balance_date: date | None = None, frequency: str = "annual",
             **unit: object) -> FinancialContext:
    """A monetary line of the year; with `balance_date`, a balance on that date.

    `frequency` is the type of the report the line comes from; a projected line has no report.
    """
    measure = {"unit": "currency", "currency": data.CURRENCY, "scale": data.SCALE} | unit
    period = (
        {"quantity": "flow", "period_start": year.period_start, "period_end": year.period_end} if balance_date is None
        else {"quantity": "stock", "period_end": balance_date}
    )
    # An opening balance is a figure of the year it opens, so it names that year.
    return FinancialContext(basis=basis, fiscal_period=year.label, frequency=frequency, **measure, **period)


def _row(prefix: str, entity_id: str, metric_id: str, observed: date, value: Decimal, context: FinancialContext,
         capture: str, source: str | None, published_at: datetime | None = None,
         transformations: tuple[Transformation, ...] = ()) -> ObservationV2:
    category = {"provider_api": "provider", "issuer_report": "raw", "analyst_projection": "estimate"}[capture]
    return ObservationV2(
        record_id=f"{prefix}.{metric_id}.{observed.isoformat()}", entity_id=entity_id, metric_id=metric_id,
        observation_date=observed, context=context, value=value, category=category, capture=capture,
        published_at=published_at, source_record_id=source, transformations=transformations,
    )


def _citation(report: Report, figure: str) -> tuple[Transformation, ...]:
    """Where the issuer's report prints a figure typed from it: the source locator of an `issuer_report` row."""
    return (Transformation(transformation_id="issuer_report_citation", version="1",
                           description=f"report={report.title}; page={data.page_of(figure)}"),)


def _line_rows(identity: Identity, year: Year, source: str, capture: str, flows: Mapping[str, Decimal],
               opening: bool, report: Report | None = None) -> tuple[ObservationV2, ...]:
    """House line rows in statement sign; the kind of each line says how its sign is read."""
    def row(name: str, value: Decimal, balance_date: date | None = None) -> ObservationV2:
        context = _context(year, basis=data.kind_of(name), balance_date=balance_date,
                           frequency="annual" if report is None else report.kind)
        # Only a line typed from the report cites its page; a provider line names the report it is assigned to.
        cited = _citation(report, name) if report is not None and capture == "issuer_report" else ()
        return _row("line", identity.entity_id, f"{name}@{source}", balance_date or year.period_end, value, context,
                    capture, source, None if report is None else report.published_at, cited)

    rows = [row(name, value) for name, value in flows.items()]
    for name, (opened, closed) in year.balances.items():
        if opening:
            rows.append(row(name, opened, year.opening_date))
        rows.append(row(name, closed, year.period_end))
    return tuple(rows)


def house_line_rows(identity: Identity, year: Year, *, report: Report | None = None, capture: object = "provider_api",
                    restated: Mapping[str, Decimal] | None = None, opening: bool = True) -> tuple[ObservationV2, ...]:
    """The house lines of an actual year as one report states them.

    `capture` is `provider_api` by default: the real case validates provider lines
    against anchors typed from the report, and lines typed from the same report would
    make that validation circular (decision 45). `issuer_report` builds the same lines
    as typed ones, each citing its report page as an anchor does.
    `report` and `restated` build another report's version of the year: a later report
    shows it in its comparative column, usually without that year's opening balances
    (`opening=False`).
    """
    if capture not in ("provider_api", "issuer_report"):
        raise ValueError("an actual house line is captured as provider_api or issuer_report")
    report = report or annual_report(year)
    flows = year.flows | dict(restated or {})
    return _line_rows(identity, year, report.report_id, str(capture), flows, opening, report)


def projected_line_rows(identity: Identity, year: Year) -> tuple[ObservationV2, ...]:
    """The projected lines of a year. The label is fixed: a projection is never a reported or provider figure."""
    return _line_rows(identity, year, data.ASSUMPTION_IDENTITY, "analyst_projection", year.flows, opening=True)


def anchor_rows(identity: Identity, year: Year, *, report: Report | None = None) -> tuple[ObservationV2, ...]:
    """The anchor rows of an actual year: what its anchor file states, in record ID order.

    An anchor is in statement sign and carries the kind of its figure, which the
    figure's name fixes, so a line is compared with its anchor as printed. The
    rounding unit is one row of value 1 in the file's unit, without a kind.
    """
    report = report or annual_report(year)
    source = report.report_id

    def row(name: str, value: Decimal, context: FinancialContext, cited: bool = True) -> ObservationV2:
        observed = context.period_end
        return _row("anchor", identity.entity_id, f"{name}@{source}", observed, value, context, "issuer_report",
                    source, report.published_at, _citation(report, name) if cited else ())

    unit = FinancialContext(unit="currency", currency=data.CURRENCY, scale=data.SCALE, period_end=year.period_end,
                            fiscal_period=year.label, frequency="annual")
    rows = [row("rounding_unit", year.rounding_unit, unit, cited=False)]
    rows += [row(name, value, _context(year, basis=data.kind_of(name)))
             for name, value in (year.flows | year.named_items).items()]
    for name, balances in year.balances.items():
        rows += [row(name, value, _context(year, basis="balance", balance_date=balance_date))
                 for value, balance_date in zip(balances, (year.opening_date, year.period_end), strict=True)]
    rows += [
        row(f"shares_outstanding.{share_class}", count,
            _context(year, basis="balance", balance_date=year.period_end, unit="shares", currency=None))
        for share_class, count in year.shares_outstanding.items()
    ]
    return tuple(sorted(rows, key=lambda item: item.record_id))


def share_count_rows(identity: Identity, year: Year) -> tuple[ObservationV2, ...]:
    """The anchored shares outstanding per class: the anchor rows themselves, unchanged."""
    return tuple(row for row in anchor_rows(identity, year) if row.metric_id.startswith("shares_outstanding."))


def market_rows(identity: Identity) -> tuple[ObservationV2, ...]:
    """The cutoff-date market rows as the resolver writes a provider market fact without a quote receipt.

    The issuer is the entity, the row has no fiscal period, and without a receipt it
    has no publication time and no source record.
    """
    observed = identity.cutoff.observation_date
    shared = {"currency": data.CURRENCY, "period_end": observed, "consolidation_scope": "issuer_consolidated"}
    price = FinancialContext(unit="currency_per_share", scale=0, quantity="rate", **shared)
    capitalization = FinancialContext(unit="currency", scale=data.SCALE, quantity="stock", **shared)
    return (
        _row("market", identity.entity_id, f"closing_price.{data.SHARE_CLASS}", observed, data.CLOSING_PRICE, price,
             "provider_api", None),
        _row("market", identity.entity_id, "provider_market_capitalization", observed,
             data.PROVIDER_MARKET_CAPITALIZATION, capitalization, "provider_api", None),
    )


# Annual FCF results as predecessor rows


def output_context(year: Year, output_id: str) -> OutputContext:
    """The financial context the annual FCF output of a year states, which its predecessor row repeats."""
    period = {"period_end": year.period_end, "fiscal_period": year.label}
    if output_id == "closing_operating_working_capital":
        return OutputContext(unit="currency", currency=data.CURRENCY, scale=data.SCALE, quantity="stock", **period)
    period |= {"quantity": "flow", "period_start": year.period_start}
    if output_id in _CODE_OUTPUTS:
        return OutputContext(unit="code", currency=None, scale=0, **period)
    basis = "after_interest" if output_id in _AFTER_INTEREST else None
    return OutputContext(unit="currency", currency=data.CURRENCY, scale=data.SCALE, basis=basis, **period)


def _parent_slice(identity: Identity, year: Year) -> EvidenceSlice:
    return projected_slice(identity, year) if year.projected else actual_slice(identity, year)


def predecessor_reference(identity: Identity, year: Year, *, table_id: str, output_id: str, run_id: str | None = None,
                          fingerprint: str | None = None, withheld_reason: str | None = None) -> PredecessorReference:
    """The reference a plan writes for one annual FCF output of a year.

    Without a saved parent run, the run ID and the output fingerprint are synthetic
    stand-ins derived from the year and the output, never from an identifier.
    """
    model_id, version = ANNUAL_FCF
    synthetic = sha256(f"synthetic {model_id}@{version} {year.label} {output_id}".encode()).hexdigest()
    return PredecessorReference(
        input_id=table_id, model_id=model_id, method_version=version, output_id=output_id,
        parent_slice=_parent_slice(identity, year), run_id=run_id or "0" * 32,
        output_fingerprint=fingerprint or synthetic, withheld_reason=withheld_reason,
    )


def annual_fcf_rows(identity: Identity, year: Year, *, table_id: str, output_ids: Iterable[str],
                    fingerprints: Mapping[str, str] | None = None, withheld_reason: str | None = None,
                    published_at: datetime | None = None) -> tuple[ObservationV2, ...]:
    """The rows predecessor admission builds from the year's verified annual FCF outputs, in `output_ids` order.

    The shape is that of `service/predecessor_rows.py`: the parent listing as entity,
    `<model>.<output>` as line, the output's context unchanged, and the parent output
    fingerprint as source. A forecast year is dated at the child's cutoff, so a reader
    takes the fiscal year from the context. The service dates a row at the latest
    publication time among the rows the parent cites, and leaves it undated when any
    of them is undated. The example's lines are undated, so the default is null; pass
    `published_at` for a parent built on dated reports. With `withheld_reason` the row
    is the null row of a withheld parent, which only a nullable table takes.
    """
    rows = []
    for output_id in output_ids:
        prints = fingerprints or {}
        item = predecessor_reference(identity, year, table_id=table_id, output_id=output_id,
                                     fingerprint=prints.get(output_id), withheld_reason=withheld_reason)
        context = FinancialContext.model_validate(output_context(year, output_id).model_dump())
        part = item.parent_slice
        stated = [f"{item.model_id}@{item.method_version} output {output_id}", f"listing {part.listing_id}",
                  f"grain {part.grain}", f"fiscal period {part.fiscal_period}", f"period end {part.period_end}"]
        stated += [f"scenario {part.scenario_id}"] if part.scenario_id else []
        plan_inputs = json.dumps(item.model_dump(mode="json", exclude={"run_id"}), sort_keys=True, separators=(",", ":"))
        rows.append(ObservationV2(
            record_id="predecessor." + sha256(plan_inputs.encode("utf-8")).hexdigest(), entity_id=part.listing_id,
            metric_id=f"{item.model_id}.{output_id}",
            observation_date=identity.cutoff.observation_date if year.projected else context.period_end,
            context=context, value=None if withheld_reason else data.EXPECTED_OUTPUTS[year.label][output_id],
            category="house_verified", capture=None, published_at=published_at, source_record_id=item.row_source_record_id(),
            withheld_reason=withheld_reason,
            transformations=(Transformation(transformation_id="house_verified_predecessor", version="1",
                                            description="; ".join(stated)),),
        ))
    return tuple(rows)
