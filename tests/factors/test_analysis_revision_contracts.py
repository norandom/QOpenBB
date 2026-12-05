"""Analysis revisions, analyst-owned peers and the linked finding."""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError
from qopenbb_data.modeling.contracts.equity_peers import (
    AnalystNote,
    ComparabilityQualifier,
    Finding,
    PeerEntry,
)
from qopenbb_data.modeling.contracts.equity_revision import (
    AnalysisRevision,
    ChildOutput,
    ChildReference,
    ChildRun,
    DependencyFingerprints,
    ListingIdentity,
    PeerRemoval,
    RuleVersion,
    ScenarioDrivers,
    SuccessorRecord,
    require_explained_peer_removals,
    revision_standing,
)
from qopenbb_data.modeling.contracts.equity_rows import RowKey, RowReference, WithholdingReason
from qopenbb_data.modeling.contracts.inputs import Assumption, AssumptionSet, EvaluationCutoff
from qopenbb_data.modeling.contracts.v2.inputs import EvidenceSlice, PredecessorReference, ResolvedSource

DECISION_AT = datetime(2026, 12, 3, 22, 0, tzinfo=UTC)
FINGERPRINT = "a" * 64


def cutoff(**changes):
    fields = {
        "observation_date": date(2026, 12, 3), "decision_at": DECISION_AT,
        "evaluated_at": datetime(2026, 12, 3, 22, 5, tzinfo=UTC), "session_timezone": "Europe/Berlin",
    }
    return EvaluationCutoff(**(fields | changes))


def peer(listing_id="ORCL", entity_id="oracle", **changes):
    fields = {
        "listing_id": listing_id, "entity_id": entity_id, "share_class": "common",
        "rationale": "enterprise application software with a database franchise",
        "operating_comparability": "license and cloud subscription revenue in enterprise software",
        "fiscal_period": "FY2025", "period_end": date(2025, 5, 31), "accounting_basis": "us_gaap",
        "as_of": date(2026, 12, 3), "author": "analyst-a",
        "qualifiers": (
            ComparabilityQualifier(dimension="fiscal_calendar", note="fiscal year ends in May, not December"),
            ComparabilityQualifier(dimension="accounting_basis", note="US GAAP operating leases stay outside FCF"),
        ),
    }
    return PeerEntry(**(fields | changes))


def link(**changes):
    fields = {
        "chapter": "peer_review", "entity_id": "SAP", "listing_id": "SAP.DE", "measure": "median",
        "basis": "house", "horizon": "actual", "fiscal_period": "FY2025", "period_end": date(2026, 12, 3),
        "factor": "fcf_yield", "origin": "service_result",
    }
    return RowReference.of(RowKey(**(fields | changes)))


def driver_link(**changes):
    fields = {"chapter": "balance_sheet", "measure": "trade_receivables", "factor": None,
              "period_end": date(2025, 12, 31)}
    return link(**(fields | changes))


def finding(**changes):
    fields = {
        "factor": "fcf_yield", "benchmark": link(), "spread": link(measure="spread"), "driver": driver_link(),
        "counterpoint": AnalystNote(kind="counter_explanation", author="analyst-a",
                                    text="IFRS 16 places lease principal in financing, which raises SAP's yield"),
        "summary": "SAP's cash yield sits above the peer median", "author": "analyst-a",
        "authored_revision_id": "rev-2", "authored_at": datetime(2026, 12, 3, 22, 20, tzinfo=UTC),
    }
    return Finding(**(fields | changes))


def scenario(**changes):
    growth = Assumption(assumption_id="revenue_growth", value_type="decimal", value=Decimal("0.0621"),
                        origin="method_default", rationale="compound rate over FY2021 to FY2025", unit="ratio")
    fields = {
        "scenario_id": "sap-base", "kind": "base", "baseline_fiscal_period": "FY2025",
        "baseline_period_end": date(2025, 12, 31),
        "assumptions": AssumptionSet(version="sap-base-1", effective_date=date(2026, 12, 3), assumptions=(growth,)),
    }
    return ScenarioDrivers(**(fields | changes))


def slice_(listing_id="SAP.DE", entity_id="SAP", **changes):
    fields = {"entity_id": entity_id, "listing_id": listing_id, "grain": "fiscal_year",
              "fiscal_period": "FY2025", "period_end": date(2025, 12, 31), "cutoff": cutoff()}
    return EvidenceSlice(**(fields | changes))


def child(child_id="ties-sap-fy2025", source_slice=None, **changes):
    fields = {
        "child_id": child_id, "model_id": "issuer_statement_ties", "method_version": "1",
        "source": ResolvedSource(bundle_id="bundle-1", slice=source_slice or slice_()),
        "run": ChildRun(
            run_store="v2", run_id=f"run-{child_id}",
            fingerprints=DependencyFingerprints(input=FINGERPRINT, assumption="b" * 64, descriptor="c" * 64),
            outputs=(ChildOutput(output_id="cash_residual", status="verified", output_fingerprint="d" * 64),),
        ),
    }
    return ChildReference(**(fields | changes))


TIE_FAILED = WithholdingReason(code="failed_tie", explanation="balance sheet tie failed in FY2025",
                               check_ids=("balance_tie",))


def withheld_child():
    reference = PredecessorReference(
        input_id="ties", model_id="issuer_statement_ties", method_version="1", output_id="tie_result",
        parent_slice=slice_(), withheld_reason="balance sheet tie failed in FY2025",
    )
    return child(
        "performance-sap-fy2025", model_id="issuer_performance", run=None,
        source=ResolvedSource(bundle_id="bundle-1", slice=slice_(), predecessors=(reference,)),
        withheld_reason=TIE_FAILED,
    )


def revision(**changes):
    fields = {
        "revision_id": "rev-2", "analysis_id": "analysis-sap", "owner_id": "owner-1",
        "parent_revision_id": "rev-1", "bundle_id": "bundle-1", "decision_at": DECISION_AT,
        "created_at": datetime(2026, 12, 3, 22, 30, tzinfo=UTC),
        "subject": ListingIdentity(listing_id="SAP.DE", entity_id="SAP", share_class="ordinary"),
        "peers": (peer(), peer("CRM", "salesforce"), peer("WDAY", "workday"), peer("NOW", "servicenow")),
        "scenarios": (scenario(),),
        "rule_versions": (RuleVersion(rule_id="reconciliation_bands", version="1"),),
        "children": (child(), withheld_child()),
        "finding": finding(), "status": "published",
    }
    return AnalysisRevision(**(fields | changes))


def test_published_revision_round_trips_with_ordered_peers_and_finding():
    example = revision()

    restored = AnalysisRevision.model_validate_json(example.model_dump_json())

    assert restored == example
    assert restored.schema_version == "1"
    assert [item.listing_id for item in restored.peers] == ["ORCL", "CRM", "WDAY", "NOW"]
    assert restored.fingerprint() == example.fingerprint()


@pytest.mark.parametrize("build", [peer, finding, scenario])
def test_revision_parts_round_trip(build):
    example = build()

    assert type(example).model_validate_json(example.model_dump_json()) == example


def test_peers_are_unique_by_listing():
    with pytest.raises(ValidationError, match="duplicate peer listing"):
        revision(peers=(peer(), peer()))


def test_second_share_class_of_a_peer_is_a_separate_entry():
    peers = (peer(), peer("ORCL.B", "oracle", share_class="class_b"))

    assert revision(peers=peers, children=(child(),)).peers == peers


@pytest.mark.parametrize("listing_id, entity_id", [("SAP.DE", "sap-other"), ("SAP", "SAP")])
def test_subject_cannot_be_its_own_peer(listing_id, entity_id):
    with pytest.raises(ValidationError, match="subject cannot be its own peer"):
        revision(peers=(peer(listing_id, entity_id),))


def test_peer_entry_keeps_inclusion_apart_from_eligibility():
    with pytest.raises(ValidationError):
        peer(eligible=True)
    with pytest.raises(ValidationError, match="duplicate comparability dimension"):
        peer(qualifiers=(ComparabilityQualifier(dimension="size", note="a"),
                         ComparabilityQualifier(dimension="size", note="b")))


@pytest.mark.parametrize("missing", ["benchmark", "spread", "driver", "counterpoint"])
def test_finding_missing_a_required_link_is_rejected(missing):
    fields = finding().model_dump() | {missing: None}
    with pytest.raises(ValidationError):
        Finding.model_validate(fields)
    del fields[missing]
    with pytest.raises(ValidationError, match="Field required"):
        Finding.model_validate(fields)


def test_finding_links_the_separating_factor_benchmark_and_spread():
    with pytest.raises(ValidationError, match="benchmark row of the separating factor"):
        finding(benchmark=link(factor="operating_margin"))
    with pytest.raises(ValidationError, match="spread row of the separating factor"):
        finding(spread=link(measure="spread", chapter="cash_yield", factor=None))
    with pytest.raises(ValidationError, match="distinct"):
        finding(spread=link())


@pytest.mark.parametrize("link_name", ["benchmark", "spread"])
def test_finding_benchmark_and_spread_are_service_results(link_name):
    measure = "median" if link_name == "benchmark" else "spread"
    with pytest.raises(ValidationError, match=f"{link_name} row of the separating factor"):
        finding(**{link_name: link(measure=measure, origin="analyst")})


def test_finding_records_its_authoring_revision_and_time():
    carried = revision(finding=finding(authored_revision_id="rev-1",
                                       authored_at=datetime(2026, 12, 2, 9, 0, tzinfo=UTC)))

    assert carried.finding_carried_forward
    assert not revision().finding_carried_forward
    with pytest.raises(ValidationError, match="authored after"):
        revision(finding=finding(authored_at=datetime(2026, 12, 4, 0, 0, tzinfo=UTC)))
    with pytest.raises(ValidationError, match="first revision"):
        revision(parent_revision_id=None, finding=finding(authored_revision_id="rev-0"))


def test_finding_driver_is_a_statement_line_and_not_an_analyst_entry():
    with pytest.raises(ValidationError, match="statement-level driver"):
        finding(driver=link(measure="rank"))
    with pytest.raises(ValidationError, match="statement-level driver"):
        finding(driver=driver_link(origin="analyst"))
    forecast = driver_link(chapter="forecast", horizon="forecast", scenario_id="sap-base",
                           fiscal_period="FY2026", period_end=date(2026, 12, 31))
    assert finding(driver=forecast).driver == forecast


def test_finding_carries_no_score_recommendation_or_service_authored_text():
    for name, value in (("composite_score", "7"), ("recommendation", "buy"), ("causal_claim", "x")):
        with pytest.raises(ValidationError, match="Extra inputs"):
            Finding.model_validate(finding().model_dump() | {name: value})
    with pytest.raises(ValidationError):
        AnalystNote(kind="counter_explanation", text="t", author="a", origin="service_result")
    question = AnalystNote(kind="open_question", text="Does FY2026 capex normalize?", author="analyst-a")
    assert finding(counterpoint=question).counterpoint.origin == "analyst"


def test_finding_links_must_belong_to_the_subject():
    with pytest.raises(ValidationError, match="subject listing"):
        revision(finding=finding(driver=driver_link(listing_id="ORCL", entity_id="oracle")))


def test_failed_refresh_keeps_partial_children_and_no_finding():
    unrecorded = child("forecast-sap-fy2026", run=None)
    failed = revision(status="failed", failure="provider timeout after 2 of 3 children",
                      children=(child(), unrecorded), finding=None)

    assert AnalysisRevision.model_validate_json(failed.model_dump_json()) == failed
    with pytest.raises(ValidationError, match="failed revision states its failure and has no finding"):
        revision(status="failed", failure="timeout")
    with pytest.raises(ValidationError, match="failed revision states its failure and has no finding"):
        revision(status="failed", finding=None)


@pytest.mark.parametrize("status", ["published", "stale"])
def test_complete_revision_records_every_child_outcome(status):
    with pytest.raises(ValidationError, match="every planned child"):
        revision(status=status, children=(child(), child("forecast-sap-fy2026", run=None)))
    with pytest.raises(ValidationError, match="only a failed revision"):
        revision(status=status, failure="timeout")


def test_child_outcome_is_a_run_or_a_withholding_reason():
    with pytest.raises(ValidationError, match="run or a withholding reason"):
        child(withheld_reason=TIE_FAILED)


def test_plan_withholding_keeps_its_typed_cause():
    restored = AnalysisRevision.model_validate_json(revision().model_dump_json())

    assert restored.children[1].withheld_reason.code == "failed_tie"
    with pytest.raises(ValidationError):
        child(run=None, withheld_reason="balance sheet tie failed")
    with pytest.raises(ValidationError, match="cites the failing parent checks"):
        child(run=None, withheld_reason=TIE_FAILED.model_copy(update={"check_ids": ()}))


def test_children_read_the_revision_bundle_at_its_decision_instant():
    with pytest.raises(ValidationError, match="bundle"):
        revision(children=(child(source=ResolvedSource(bundle_id="bundle-2", slice=slice_())),))
    late = cutoff(decision_at=datetime(2026, 12, 3, 22, 1, tzinfo=UTC))
    with pytest.raises(ValidationError, match="decision instant"):
        revision(children=(child(source_slice=slice_(cutoff=late)),))
    with pytest.raises(ValidationError, match="duplicate child"):
        revision(children=(child(), child()))


def test_children_cover_only_the_subject_and_its_peers():
    with pytest.raises(ValidationError, match="neither the subject nor a peer"):
        revision(children=(child(source_slice=slice_("MSFT", "microsoft")),))
    peer_child = child("ties-orcl-fy2025", source_slice=slice_("ORCL", "oracle"))
    assert len(revision(children=(child(), peer_child)).children) == 2


def test_scenario_children_name_a_stored_scenario():
    year = slice_(grain="scenario_year", fiscal_period="FY2026", period_end=date(2026, 12, 31),
                  scenario_id="sap-upside")
    with pytest.raises(ValidationError, match="unknown scenario"):
        revision(children=(child("forecast-sap-fy2026", source_slice=year),))
    assert revision(children=(child("forecast-sap-fy2026", source_slice=year.model_copy(
        update={"scenario_id": "sap-base"})),)).children


def test_a_revision_holds_at_most_base_upside_and_downside():
    three = (scenario(), scenario(scenario_id="sap-upside", kind="upside"),
             scenario(scenario_id="sap-downside", kind="downside"))

    assert len(revision(scenarios=three).scenarios) == 3
    with pytest.raises(ValidationError, match="at most 3"):
        revision(scenarios=(*three, scenario(scenario_id="sap-extra", kind="upside")))


def test_scenarios_are_unique_and_every_driver_states_its_unit():
    with pytest.raises(ValidationError, match="duplicate scenario"):
        revision(scenarios=(scenario(), scenario(kind="upside")))
    with pytest.raises(ValidationError, match="duplicate scenario kind"):
        revision(scenarios=(scenario(), scenario(scenario_id="sap-base-2")))
    unitless = Assumption(assumption_id="margin", value_type="decimal", value=Decimal("0.28"),
                          origin="user_supplied", author="analyst-a", rationale="latest actual margin")
    with pytest.raises(ValidationError, match="states its unit"):
        scenario(assumptions=AssumptionSet(version="2", effective_date=date(2026, 12, 3), assumptions=(unitless,)))


def test_rule_versions_are_unique():
    rule = RuleVersion(rule_id="reconciliation_bands", version="1")
    with pytest.raises(ValidationError, match="duplicate rule"):
        revision(rule_versions=(rule, rule.model_copy(update={"version": "2"})))


def test_revision_is_created_after_its_decision_instant():
    with pytest.raises(ValidationError, match="before its decision instant"):
        revision(created_at=datetime(2026, 12, 3, 21, 0, tzinfo=UTC))


def successor(**changes):
    fields = {"owner_id": "owner-1", "analysis_id": "analysis-sap", "parent_revision_id": "rev-2",
              "revision_id": "rev-3", "created_at": datetime(2026, 12, 4, 9, 0, tzinfo=UTC)}
    return SuccessorRecord(**(fields | changes))


def test_standing_distinguishes_current_superseded_failed_and_stale():
    assert revision_standing(revision(), None) == "current"
    assert revision_standing(revision(), successor()) == "superseded"
    failed = revision(status="failed", failure="timeout", finding=None)
    assert revision_standing(failed, None) == "failed"
    assert revision_standing(revision(status="stale"), None) == "stale"


def test_standing_rejects_a_successor_record_of_another_revision():
    with pytest.raises(ValueError, match="successor record"):
        revision_standing(revision(), successor(parent_revision_id="rev-1"))
    with pytest.raises(ValueError, match="successor record"):
        revision_standing(revision(), successor(owner_id="owner-2"))


def test_successor_record_is_keyed_by_owner_analysis_and_parent():
    first = successor(parent_revision_id=None, revision_id="rev-1")

    assert first.key == ("owner-1", "analysis-sap", None)
    assert SuccessorRecord.model_validate_json(first.model_dump_json()) == first
    with pytest.raises(ValidationError, match="its own parent"):
        successor(revision_id="rev-2")


def removal(**changes):
    fields = {"listing_ids": ("NOW",), "author": "analyst-a",
              "rationale": "ServiceNow's workflow mix is less comparable than the application peers"}
    return PeerRemoval(**(fields | changes))


def parent_revision(**changes):
    fields = {"revision_id": "rev-1", "parent_revision_id": None, "finding": None,
              "created_at": datetime(2026, 12, 3, 22, 10, tzinfo=UTC)}
    return revision(**(fields | changes))


THREE_PEERS = (peer(), peer("CRM", "salesforce"), peer("WDAY", "workday"))


def test_peer_removal_records_its_rationale_and_round_trips():
    edited = revision(peers=THREE_PEERS, peer_removals=(removal(),), children=(child(),))

    assert AnalysisRevision.model_validate_json(edited.model_dump_json()) == edited
    assert edited.peer_removals[0].origin == "analyst"
    require_explained_peer_removals(edited, parent_revision())


def test_peer_removal_is_analyst_text():
    with pytest.raises(ValidationError):
        removal(origin="service_result")
    with pytest.raises(ValidationError):
        removal(listing_ids=())


def test_peer_removal_needs_a_parent_revision():
    with pytest.raises(ValidationError, match="removal needs a parent revision"):
        revision(parent_revision_id=None, peers=THREE_PEERS, peer_removals=(removal(),), finding=None,
                 children=(child(),))


def test_removed_peer_cannot_remain_a_peer_or_be_removed_twice():
    with pytest.raises(ValidationError, match="removed peer is still a peer"):
        revision(peer_removals=(removal(),))
    with pytest.raises(ValidationError, match="duplicate removed peer"):
        revision(peers=THREE_PEERS, children=(child(),),
                 peer_removals=(removal(), removal(rationale="second note for the same listing")))


def test_every_removal_from_the_parent_is_explained():
    unexplained = revision(peers=THREE_PEERS, children=(child(),))
    with pytest.raises(ValueError, match="without a removal rationale"):
        require_explained_peer_removals(unexplained, parent_revision())


def test_removal_names_only_peers_of_the_parent():
    edited = revision(peers=THREE_PEERS, peer_removals=(removal(listing_ids=("NOW", "MSFT")),), children=(child(),))
    with pytest.raises(ValueError, match="not a peer of the parent"):
        require_explained_peer_removals(edited, parent_revision())


def test_removal_is_checked_against_the_actual_parent():
    edited = revision(peers=THREE_PEERS, peer_removals=(removal(),), children=(child(),))
    with pytest.raises(ValueError, match="not the parent"):
        require_explained_peer_removals(edited, parent_revision(revision_id="rev-0"))
    with pytest.raises(ValueError, match="not the parent"):
        require_explained_peer_removals(edited, parent_revision(owner_id="owner-2"))


def test_removal_note_cannot_name_the_subject():
    with pytest.raises(ValidationError, match="removed peer is still a peer or is the subject"):
        revision(peers=THREE_PEERS, children=(child(),), peer_removals=(removal(listing_ids=("NOW", "SAP.DE")),))


def test_removal_is_checked_against_the_parent_analysis():
    edited = revision(peers=THREE_PEERS, peer_removals=(removal(),), children=(child(),))
    with pytest.raises(ValueError, match="not the parent"):
        require_explained_peer_removals(edited, parent_revision(analysis_id="analysis-other"))


def test_finding_written_in_its_revision_follows_the_decision_instant():
    at_decision = revision(finding=finding(authored_at=DECISION_AT))

    assert at_decision.finding.authored_at == DECISION_AT
    with pytest.raises(ValidationError, match="before the decision instant"):
        revision(finding=finding(authored_at=datetime(2026, 12, 3, 21, 59, tzinfo=UTC)))
    carried = finding(authored_revision_id="rev-1", authored_at=datetime(2026, 12, 2, 9, 0, tzinfo=UTC))
    assert revision(finding=carried).finding_carried_forward
