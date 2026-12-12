"""Restrict a multi-year provider series to one fiscal year before annual FCF calculation."""

from datetime import timedelta

from ..contracts.equity_capture import IssuerReportFact, ProviderFact
from ..contracts.inputs import AssumptionSet
from ..contracts.v2.inputs import EvidenceSlice, ObservationV2
from .evidence_resolver import Fact, SliceUnavailable, TableMapper
from .issuer_mapping import map_annual_fcf_house_lines

Pairs = tuple[tuple[Fact, ObservationV2], ...]


def annual_mappers(part: EvidenceSlice, assumptions: AssumptionSet) -> dict[str, TableMapper]:
    """The report's comparative balance belongs to the year being tested, even on its prior date."""
    absent = frozenset(
        item.assumption_id.removeprefix("stated_absent.") for item in assumptions.assumptions
        if assumptions.version == f"annual.{part.period_end}" and item.assumption_id.startswith("stated_absent.")
        and item.value is True
    )

    def anchors(pairs: Pairs) -> tuple[ObservationV2, ...]:
        return tuple(row for fact, row in pairs if fact.fiscal_period == part.fiscal_period)

    def lines(pairs: Pairs) -> tuple[ObservationV2, ...]:
        if any(isinstance(f, ProviderFact) and f.provider == "fmp" for f, _ in pairs):
            pairs = _target_year(part, pairs)
        return map_annual_fcf_house_lines(pairs, absent=absent)

    return {"house_lines": lines, "anchors": anchors}


def _target_year(part: EvidenceSlice, pairs: Pairs) -> Pairs:
    end = part.period_end
    flows = [f for f, _ in pairs if isinstance(f, ProviderFact) and f.period_end == end
             and f.period_kind == "fiscal_year"]
    starts = {f.period_start for f in flows}
    if len(starts) > 1 or any(f.fiscal_period != part.fiscal_period for f in flows):
        raise SliceUnavailable("provider statements disagree on the requested fiscal period")
    openings = {start - timedelta(days=1) for start in starts if start is not None}
    return tuple(
        (fact, row) for fact, row in pairs
        if (isinstance(fact, IssuerReportFact) and fact.fiscal_period == part.fiscal_period)
        or (isinstance(fact, ProviderFact) and
            (fact.period_end == end or (fact.statement == "balance_sheet" and fact.period_end in openings)))
    )
