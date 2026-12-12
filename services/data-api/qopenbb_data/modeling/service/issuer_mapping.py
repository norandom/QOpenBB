"""Map selected statement facts and separately cited disclosures to annual FCF inputs."""

import re

from ..contracts.common import parse_decimal
from ..contracts.equity_capture import IssuerReportFact, ProviderFact
from ..contracts.inputs import Transformation
from ..contracts.v2.inputs import ObservationV2
from ..models.issuer.annual_fcf_lines import EXACT, LINE_RULES, OTHER_NAMED_ITEMS, RESERVED_NAMES
from .evidence_resolver import Fact, SliceUnavailable
from .issuer_mapping_fmp import map_fmp, reconcile_splits

_DISCLOSURES = frozenset({
    "da_ppe", "da_intangibles", "da_right_of_use", "capex_ppe", "capex_intangibles", "lease_principal",
    "net_income_nci", "noncash_impairment", "noncash_stock_compensation_cash_settled",
    "stock_compensation_cash_paid", "owc_movement_acquired", "owc_movement_disposed",
    "owc_movement_translation", "owc_movement_reclassified", "asset_sale_proceeds", "business_disposals",
    "owc_write_down",
})
_NAMED_ITEM = re.compile(r"noncash_[^\s@]+")
_OPERATING_LEASE = re.compile(r"noncash_.*operating_leases?(?:_|$)")


def supplement_allowed(name: str) -> bool:
    """Admit named disclosures without allowing a note to replace independent provider evidence."""
    if name in _DISCLOSURES:
        return True
    return (
        _NAMED_ITEM.fullmatch(name) is not None
        and name not in LINE_RULES and name not in RESERVED_NAMES and name != OTHER_NAMED_ITEMS
        and _OPERATING_LEASE.match(name) is None
    )


def map_annual_fcf_house_lines(
    pairs: tuple[tuple[Fact, ObservationV2], ...], *, absent: frozenset[str] = frozenset(),
) -> tuple[ObservationV2, ...]:
    """Keep the provider field and report page of each house line available for replay."""
    provider = tuple((fact, row) for fact, row in pairs if isinstance(fact, ProviderFact))
    notes = tuple((fact, row) for fact, row in pairs if isinstance(fact, IssuerReportFact))
    providers = {fact.provider for fact, _ in provider}
    if "fmp" in providers and len(providers) > 1:
        raise SliceUnavailable("annual house lines mix FMP and another provider")
    if "fmp" not in providers:
        for fact, row in provider:
            name, marker, report = row.metric_id.partition("@")
            if not (marker and report and (name in LINE_RULES or supplement_allowed(name))):
                raise SliceUnavailable(f"unsupported provider {fact.provider} for field {fact.metric_id}")
        return tuple(row if isinstance(fact, ProviderFact) else _supplement(fact, row, normalize=False)
                     for fact, row in pairs)

    supplements = tuple((fact, _supplement(fact, row, normalize=True)) for fact, row in notes)
    mapped, period = map_fmp(provider, capex_class_evidence=_capex_class_evidence(notes, absent))
    if period is not None and any(not period.covers(fact) for fact, _ in supplements):
        raise SliceUnavailable("report supplements and FMP statements cover different annual periods or issuers")
    overlap = {row.metric_id for row in mapped} & {row.metric_id for _, row in supplements}
    if overlap:
        raise SliceUnavailable(f"{min(overlap)} cannot replace an independent FMP house line")
    disclosures = tuple(row for _, row in reconcile_splits(provider, supplements, absent))
    output = (*mapped, *disclosures)
    currency = {row.context.currency for row in output}
    if len(currency) > 1:
        raise SliceUnavailable("FMP statements and report supplements differ in reporting currency")
    counts = f"mapped_provider_rows={len(mapped)}; mapped_report_disclosure_rows={len(disclosures)}"
    return tuple(_annotate_capture_counts(row, counts) for row in output)


def _capex_class_evidence(notes: tuple[tuple[IssuerReportFact, ObservationV2], ...], absent: frozenset[str]) -> str | None:
    if "capex_intangibles" in absent:
        return "stated_absent.capex_intangibles=true"
    for fact, _ in notes:
        if fact.metric_id.partition("@")[0] == "capex_intangibles" and fact.value.is_zero():
            return f"capex_intangibles=0; zero_fact={fact.fact_id}"
    return None


def _annotate_capture_counts(row: ObservationV2, counts: str) -> ObservationV2:
    try:
        traces = tuple(
            Transformation(transformation_id=trace.transformation_id, version=trace.version,
                           description=f"{trace.description}; {counts}")
            if trace.transformation_id in ("provider_to_house_line", "report_disclosure_supplement") else trace
            for trace in row.transformations
        )
    except ValueError:
        raise SliceUnavailable(f"{row.metric_id} mapping provenance exceeds the supported description size") from None
    return row.model_copy(update={"transformations": traces})


def _supplement(fact: IssuerReportFact, row: ObservationV2, *, normalize: bool) -> ObservationV2:
    name = fact.metric_id.partition("@")[0]
    if not supplement_allowed(name):
        raise SliceUnavailable(f"{name} cannot be supplied by a report supplement")
    if fact.statement != "note" or fact.unit != "currency" or fact.quantity != "flow":
        raise SliceUnavailable(f"{name} must be a monetary flow disclosed in a report note")
    if (fact.metric_id != f"{name}@{fact.report_id}" or fact.report_title is None or fact.page is None
            or fact.perimeter != "issuer_consolidated"):
        raise SliceUnavailable(f"{name} must cite the issuer's consolidated report and page")
    rule = LINE_RULES.get(name)
    if fact.basis != (rule.kind if rule else "expense"):
        raise SliceUnavailable(f"{name} has a report supplement with an incompatible basis")
    try:
        value = parse_decimal(fact.value.scaleb(fact.scale, EXACT)) if normalize else fact.value
        trace = Transformation(
            transformation_id="report_disclosure_supplement", version="1",
            description=f"{name}; statement=note; printed_scale={fact.scale}; mapped_scale={0 if normalize else fact.scale}",
        )
    except ValueError:
        raise SliceUnavailable(f"{name} cannot be represented in annual house-line units") from None
    context = row.context.model_copy(update={"scale": 0}) if normalize else row.context
    return row.model_copy(update={"context": context, "value": value, "transformations": (*row.transformations, trace)})
