"""Capture once through the installed API, then replay SAP's three fiscal years without the network."""

import argparse
from collections import Counter
from datetime import UTC, date, datetime, time
from pathlib import Path
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

from qopenbb_data.modeling.contracts.equity_evidence import EvidenceBundle
from qopenbb_data.modeling.contracts.inputs import Assumption, AssumptionSet, EvaluationCutoff
from qopenbb_data.modeling.contracts.results import VerificationEvidence
from qopenbb_data.modeling.contracts.v2 import (
    EvaluationRequestV2, EvidenceSlice, PredecessorReference, ResolvedSource,
)
from qopenbb_data.modeling.service.evidence_store import FileEvidenceStore
from qopenbb_data.modeling.service.execution import CapacityGate
from qopenbb_data.modeling.service.issuer_acquisition import IssuerAcquisition, ListingSpec
from qopenbb_data.modeling.service.issuer_anchors import load_annual_report
from qopenbb_data.modeling.service.ports import Principal
from qopenbb_data.modeling.service.resolved_orchestrator import EVIDENCE_DIRECTORY, open_resolved_orchestrator

OWNER = Principal(subject="issuer-verification")
REPORTS = Path(__file__).resolve().parents[1] / "issuer-anchors" / "sap-se"
YEARS = (2023, 2024, 2025)
SAP = ListingSpec(listing_id="listing:sap-de", entity_id="issuer:sap-se", symbol="SAP.DE", exchange="XETRA",
                  share_class="ordinary", session_timezone="Europe/Berlin", accounting_standard="ifrs",
                  reporting_currency="EUR")


def report_facts():
    return tuple(fact for year in YEARS for fact in load_annual_report(
        REPORTS, entity_id=SAP.entity_id, fiscal_period=f"FY{year}",
        period_start=date(year, 1, 1), period_end=date(year, 12, 31),
    ))


def capture(origin, retrospective):
    facts = report_facts()
    now = datetime.now(UTC)
    zone = ZoneInfo(SAP.session_timezone)
    decision = now if retrospective is None else datetime.combine(retrospective, time(23, 59), zone).astimezone(UTC)
    cutoff = EvaluationCutoff(observation_date=decision.astimezone(zone).date(), session_timezone=SAP.session_timezone,
                              decision_at=decision, evaluated_at=now)
    bundle = IssuerAcquisition(origin).acquire_bundle((SAP,), cutoff, owner_id=OWNER.subject, report_facts=facts)
    counts = Counter(row.statement for row in bundle.provider_facts)
    print("Provider observations", counts)
    if any(not counts[name] for name in ("income_statement", "cash_flow", "balance_sheet")):
        raise ValueError("Missing statement response")
    if retrospective is not None and counts["market"] != 1:
        raise ValueError("Retrospective run requires a closing price on the requested date")
    return bundle


def fingerprints(run):
    return {out.output_id: VerificationEvidence.fingerprint_output(out, run.trace, run.checks)
            for out in run.outputs}


def annual(service, bundle, year):
    end = date(year, 12, 31)
    part = EvidenceSlice(entity_id=SAP.entity_id, listing_id=SAP.listing_id, grain="fiscal_year",
                         fiscal_period=f"FY{year}", period_end=end, cutoff=bundle.cutoff_for(SAP.listing_id))
    # No absence claims can be made from an omitted or null API field.
    request = EvaluationRequestV2(
        model_id="issuer_annual_fcf", method_version="1",
        assumptions=AssumptionSet(version=f"annual.{end}", effective_date=end),
        resolved=ResolvedSource(bundle_id=bundle.bundle_id, slice=part),
    )
    run = service.evaluate(request, OWNER)
    lines = next(table.rows for table in run.inputs.tables if table.table_id == "house_lines")
    if not any(row.capture == "provider_api" for row in lines):
        raise ValueError(f"No mapped provider evidence for {year}")
    anchors = next(table.rows for table in run.inputs.tables if table.table_id == "anchors")
    comparisons = {(row.metric_id, row.observation_date): row.value.scaleb(row.context.scale) for row in anchors}
    residuals = {}
    for row in lines:
        key = (row.metric_id, row.observation_date)
        if row.capture == "provider_api" and key in comparisons:
            residuals[key] = row.value.scaleb(row.context.scale) - comparisons[key]
    if not residuals:
        raise ValueError(f"No independent report comparisons for {year}")
    print(year, Counter(row.capture for row in lines), "independent comparisons", len(residuals))
    for (metric, observed), difference in sorted(residuals.items()):
        if difference:
            print(metric, observed, "provider less report in EUR", difference)
    return part, run


def equity_yield(service, bundle, part, run):
    hashes = fingerprints(run)
    parents = tuple(PredecessorReference(
        input_id="annual_fcf", model_id="issuer_annual_fcf", method_version="1",
        output_id=out.output_id, parent_slice=part, run_id=run.run_id, output_fingerprint=hashes[out.output_id],
        withheld_reason=out.reason if out.status == "withheld" else None,
    ) for out in run.outputs if out.output_id in ("fcf", "net_income", "net_income_nci", "validation_status"))
    listed = Assumption(assumption_id="listed.ordinary", value_type="boolean", value=True, origin="user_supplied",
                        rationale="Ordinary shares listed on XETRA", author=OWNER.subject)
    market = EvidenceSlice(entity_id=SAP.entity_id, listing_id=SAP.listing_id, grain="cutoff_date",
                           cutoff=bundle.cutoff_for(SAP.listing_id))
    return service.evaluate(EvaluationRequestV2(
        model_id="issuer_equity_fcf_yield", method_version="1",
        assumptions=AssumptionSet(version=f"share-classes.annual.{part.period_end}", effective_date=part.period_end,
                                  assumptions=(listed,)),
        resolved=ResolvedSource(bundle_id=bundle.bundle_id, slice=market, predecessors=parents),
    ), OWNER)


def replay(bundle):
    with TemporaryDirectory() as directory:
        root = Path(directory)
        FileEvidenceStore(root / EVIDENCE_DIRECTORY).save(bundle, OWNER)
        service = open_resolved_orchestrator(root, CapacityGate())
        years = [annual(service, bundle, year) for year in YEARS]
        result = equity_yield(service, bundle, *years[-1])
        runs = [run for _, run in years] + [result]
        for run in runs:
            for output in run.outputs:
                if output.output_id in ("fcf", "equity_fcf_yield"):
                    print(output.output_id, output.status, (output.reason or "")[:160])
                    if output.status != "withheld":
                        raise ValueError("Unresolved cash spending split must withhold the result")
        return [(run.inputs.fingerprint(), fingerprints(run)) for run in runs]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--capture-from", help="Local data API origin. Omit for offline replay.")
    parser.add_argument("--retrospective", type=date.fromisoformat, help="Historical close date, no availability claim")
    args = parser.parse_args()
    if args.retrospective and not args.capture_from:
        parser.error("Replay always uses the decision instant recorded in the bundle")
    if args.capture_from:
        if args.bundle.exists():
            parser.error("Choose a new file to preserve the previous capture")
        bundle = capture(args.capture_from, args.retrospective)
        with args.bundle.open("x", encoding="utf-8") as file:
            file.write(bundle.model_dump_json())
    frozen = EvidenceBundle.model_validate_json(args.bundle.read_bytes())
    print("Decision", frozen.decision_at, "frozen", frozen.frozen_at, "market facts",
          len(frozen.issuer_market_values(SAP.entity_id)))
    first = replay(frozen)
    if first != replay(frozen):
        raise ValueError("Output fingerprints changed across isolated replays")
    print("Identical output fingerprints", sum(len(hashes) for _, hashes in first))


if __name__ == "__main__":
    main()
