"""Reconcile two US issuers' full-year statements and replay their installed annual FCF runs."""

import tomllib
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

from qopenbb_data.modeling.contracts.equity_evidence import EvidenceBundle
from qopenbb_data.modeling.contracts.inputs import AssumptionSet, EvaluationCutoff
from qopenbb_data.modeling.contracts.results import VerificationEvidence
from qopenbb_data.modeling.contracts.v2 import EvaluationRequestV2, EvidenceSlice, ResolvedSource
from qopenbb_data.modeling.service.evidence_store import FileEvidenceStore
from qopenbb_data.modeling.service.execution import CapacityGate
from qopenbb_data.modeling.service.issuer_acquisition import IssuerAcquisition, ListingSpec
from qopenbb_data.modeling.service.ports import Principal
from qopenbb_data.modeling.service.resolved_orchestrator import EVIDENCE_DIRECTORY, open_resolved_orchestrator

OWNER = Principal(subject="issuer-verification")
REPORTS = Path(__file__).resolve().parents[1] / "issuer-anchors"
COMPANIES = {"MSFT": ("microsoft", "Microsoft", "common", 6), "META": ("meta", "Meta Platforms", "class-a", 12)}
METRICS = {
    "noncash_deferred_tax": ("Deferred income taxes", "cash_flow", "deferred_income_tax",
                             "Signed deferred tax adjustment in the operating cash flow reconciliation."),
    "noncash_stock_compensation": ("Stock-based compensation", "cash_flow", "stock_based_compensation",
                                    "The reported compensation adjustment alone does not establish its settlement split."),
    "net_income": ("Consolidated net income", "income_statement", "consolidated_net_income",
                   "The cash flow reconciliation starts with consolidated net income."),
    "reported_operating_cash_flow": ("Cash from operations", "cash_flow", "net_cash_from_operating_activities", ""),
    "ppe_purchases": ("Property and equipment purchases", "cash_flow", "purchase_of_property_plant_and_equipment",
                      "Cash paid is negative. The line alone does not establish separate intangible purchases."),
    "acquisitions": ("Acquisitions and other assets", "cash_flow", "acquisitions", ""),
    "da": ("Depreciation and amortization", "cash_flow", "depreciation_and_amortization", ""),
}
SCOPES = {
    "MSFT": {"reported_operating_cash_flow": "Microsoft reports the total in each year's annual cash flows statement.",
             "acquisitions": "Microsoft includes acquired companies and purchases of intangible and other assets. "
                             "Its FY2025 and FY2026 captions also include divestitures.",
             "da": "Microsoft includes other adjustments. The original FY2024 and FY2025 figures differ from the recast comparatives in FY2026."},
    "META": {"reported_operating_cash_flow": "Meta's full-year earnings releases present unaudited consolidated cash flows.",
             "acquisitions": "Meta groups business acquisitions and purchases of intangible assets on this line.",
             "da": "Meta reports depreciation and amortization together. The asset-class split remains open."},
}


def listing_spec(symbol):
    slug, _, share_class, _ = COMPANIES[symbol]
    return ListingSpec(f"listing:{symbol.lower()}", f"issuer:{slug}", symbol, "NASDAQ", share_class,
                       "America/New_York", "us_gaap", "USD")


def fiscal_ends(symbol, cutoff_date):
    month = COMPANIES[symbol][3]
    latest = date(cutoff_date.year, month, 30 if month == 6 else 31)
    if latest > cutoff_date:
        latest = latest.replace(year=latest.year - 1)
    return tuple(latest.replace(year=latest.year - distance) for distance in (2, 1, 0))


def capture(symbol: str, origin: str, cutoff_date: date) -> EvidenceBundle:
    spec = listing_spec(symbol)
    decision = datetime.combine(cutoff_date, time(23, 59), ZoneInfo(spec.session_timezone))
    cutoff = EvaluationCutoff(observation_date=cutoff_date, session_timezone=spec.session_timezone,
                              decision_at=decision.astimezone(UTC), evaluated_at=datetime.now(UTC))
    ends = fiscal_ends(symbol, cutoff_date)
    bundle = IssuerAcquisition(origin).acquire_bundle((spec,), cutoff, owner_id=OWNER.subject)
    validate(bundle, spec, ends)
    return bundle


def validate(bundle, spec, ends):
    (listing,) = bundle.listings
    for name in vars(spec):
        if getattr(listing, name) != getattr(spec, name):
            raise ValueError(f"{spec.symbol} frozen listing differs on {name}")
    if listing.trading_currency != "USD" or listing.fiscal_year_end != ends[-1]:
        raise ValueError(f"{spec.symbol} has a different currency or latest fiscal year")
    if bundle.report_facts:
        raise ValueError(f"{spec.symbol} review requires a provider-only model bundle")
    if bundle.owner_id != OWNER.subject or any(row.provider != "fmp" or
            dict(row.query).get("symbol") != spec.symbol for row in bundle.provider_facts):
        raise ValueError(f"{spec.symbol} observations differ in source or owner")
    for end in ends:
        present = {row.statement for row in bundle.provider_facts if row.report_id == f"annual.{end}"}
        if not {"income_statement", "balance_sheet", "cash_flow"} <= present:
            raise ValueError(f"{spec.symbol} has incomplete statement coverage for FY{end.year}")


def annual(service, bundle, spec, end):
    part = EvidenceSlice(entity_id=spec.entity_id, listing_id=spec.listing_id, grain="fiscal_year",
                         fiscal_period=f"FY{end.year}", period_end=end, cutoff=bundle.cutoff_for(spec.listing_id))
    run = service.evaluate(EvaluationRequestV2(
        model_id="issuer_annual_fcf", method_version="1",
        assumptions=AssumptionSet(version=f"annual.{end}", effective_date=end),
        resolved=ResolvedSource(bundle_id=bundle.bundle_id, slice=part),
    ), OWNER)
    if not any(row.capture == "provider_api" for table in run.inputs.tables
               if table.table_id == "house_lines" for row in table.rows):
        raise ValueError(f"No mapped FMP rows for {spec.symbol} FY{end.year}")
    output = next(out for out in run.outputs if out.output_id == "fcf")
    if output.status != "withheld" or not output.reason or output.value is not None:
        raise ValueError(f"Review the changed FCF result for {spec.symbol} FY{end.year}")
    return dict(year=end.year, output=output.output_id, status=output.status, reason=output.reason,
                inputs=run.inputs.fingerprint(),
                fingerprint=VerificationEvidence.fingerprint_output(output, run.trace, run.checks),
                rules=[rule.model_dump(mode="json", exclude_none=True) for rule in run.checks])


def comparison_reports(spec, ends):
    directory = REPORTS / COMPANIES[spec.symbol][0]
    reports = []
    for end in ends:
        path = directory / f"fy{end.year}.comparison.toml"
        report = tomllib.loads(path.read_text(encoding="utf-8"))
        if report["period_end"] != end.isoformat() or report["unit"] != "USD m":
            raise ValueError(f"{path.name} has an incompatible period or currency scale")
        reports.append(report)
    return reports


def number(value):
    if value is None:
        return None
    return int(value) if value == int(value) else float(value)


def point(fact, metric, end, report):
    printed = report["amounts"].get(metric)
    provider = None
    if fact is not None:
        if (fact.unit, fact.currency, fact.period_kind, fact.quantity, fact.fiscal_period, fact.period_start) != (
            "currency", "USD", "fiscal_year", "flow", f"FY{end.year}", end.replace(year=end.year - 1) + timedelta(days=1),
        ):
            raise ValueError(f"Incompatible FMP field {fact.metric_id} for {end}")
        provider = fact.value.scaleb(fact.scale - 6)
    residual = None if printed is None or provider is None else provider - Decimal(printed)
    return dict(year=end.year, provider=number(provider), report=printed, delta=number(residual),
                field=METRICS[metric][2], page=report.get("page") if printed is not None else None,
                url=report["url"] if printed is not None else None)


def comparison_lines(bundle, spec, ends):
    reports = comparison_reports(spec, ends)
    facts = {}
    for fact in bundle.provider_facts:
        if fact.period_kind != "fiscal_year" or fact.period_end not in ends:
            continue
        key = fact.statement, fact.metric_id, fact.period_end
        if key in facts:
            raise ValueError(f"Duplicate annual FMP field {key}")
        facts[key] = fact
    lines = []
    for metric, (label, statement, provider_field, note) in METRICS.items():
        points = [point(facts.get((statement, provider_field, end)), metric, end, report)
                  for end, report in zip(ends, reports, strict=True)]
        lines.append(dict(id=metric, label=label, note=note or SCOPES[spec.symbol][metric], points=points))
    return lines


def snapshot(raw: bytes, symbol: str) -> dict:
    bundle = EvidenceBundle.model_validate_json(raw)
    spec = listing_spec(symbol)
    day = bundle.cutoff_for(spec.listing_id).observation_date
    ends = fiscal_ends(symbol, day)
    validate(bundle, spec, ends)
    with TemporaryDirectory() as directory:
        root = Path(directory)
        FileEvidenceStore(root / EVIDENCE_DIRECTORY).save(bundle, OWNER)
        service = open_resolved_orchestrator(root, CapacityGate())
        runs = [annual(service, bundle, spec, end) for end in ends]
    close = any(row.metric_id == f"closing_price.{spec.share_class}" and row.period_end == day
                for row in bundle.market_values(spec.listing_id))
    return dict(version=1, issuer=spec.listing_id, symbol=symbol, name=COMPANIES[symbol][1], standard="US GAAP",
                exchange=spec.exchange, unit="USD m", digest=sha256(raw).hexdigest(),
                close=str(day) if close else None, frozen=bundle.frozen_at.isoformat(),
                years=[end.year for end in ends], periodEnds=[str(end) for end in ends],
                lines=comparison_lines(bundle, spec, ends), runs=runs)
