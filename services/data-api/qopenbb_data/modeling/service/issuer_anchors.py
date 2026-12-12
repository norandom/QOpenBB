"""Load the printed figures of one annual report without promoting disclosures to provider evidence."""

from datetime import date
from pathlib import Path

from ..contracts.equity_capture import IssuerReportFact
from ..contracts.v2.inputs import ObservationV2
from ..models.issuer.anchor_file import parse_anchor_file
from .issuer_mapping import supplement_allowed


def load_annual_report(
    directory: Path, *, entity_id: str, fiscal_period: str, period_start: date, period_end: date,
) -> tuple[IssuerReportFact, ...]:
    """Read the required comparison file and optional disclosures for the same report."""
    stem = f"fy{period_end.year}"

    def parse(path: Path) -> tuple[ObservationV2, ...]:
        return parse_anchor_file(
            path.read_text(encoding="utf-8"), entity_id=entity_id, fiscal_period=fiscal_period,
            period_start=period_start, period_end=period_end,
        )

    anchors = parse(directory / f"{stem}.toml")
    facts = [_fact(row, "supplementary") for row in anchors]
    path = directory / f"{stem}.supplements.toml"
    if path.exists():
        notes = parse(path)
        if _unit(anchors) != _unit(notes):
            raise ValueError("supplement and anchors must agree on currency, scale and publication date")
        for row in notes:
            name = row.metric_id.partition("@")[0]
            if name == "rounding_unit":
                continue
            if not supplement_allowed(name):
                raise ValueError(f"{name} cannot be supplied by a report supplement")
            facts.append(_fact(row, "note"))
    return tuple(facts)


def _unit(rows: tuple[ObservationV2, ...]) -> tuple:
    unit = next(row for row in rows if row.metric_id.startswith("rounding_unit@"))
    return unit.context.currency, unit.context.scale, unit.published_at


def _fact(row: ObservationV2, statement: str) -> IssuerReportFact:
    context = row.context
    title = page = None
    if row.transformations:
        citation = row.transformations[0].description
        # The title itself can contain the page delimiter. Only the final field is the citation.
        title, _, number = citation.removeprefix("report=").rpartition("; page=")
        page = int(number)
    name = row.metric_id.partition("@")[0]
    return IssuerReportFact(
        entity_id=row.entity_id, metric_id=row.metric_id, report_id=row.source_record_id,
        report_type="annual", statement=statement, value=row.value, unit=context.unit,
        currency=context.currency, scale=context.scale, basis=context.basis, quantity=context.quantity,
        period_kind="fiscal_year" if context.quantity == "flow" else "balance_date",
        period_start=context.period_start, period_end=context.period_end, fiscal_period=context.fiscal_period,
        share_class=name.partition(".")[2] if name.startswith("shares_outstanding.") else None,
        report_title=title, page=page, published_at=row.published_at,
    )
