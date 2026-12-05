"""Chapter rows: one displayed number, its origin, status, checks and drill-down references."""

import re
from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError
from qopenbb_data.modeling.contracts.checks import CheckOutcome, Tolerance
from qopenbb_data.modeling.contracts.equity_rows import (
    ChapterRow,
    EvidenceReference,
    Qualifier,
    RowKey,
    RowReference,
    RunOutputReference,
    WithholdingReason,
)

FINGERPRINT = "a" * 64


def key(**changes):
    fields = {
        "chapter": "cash_yield", "entity_id": "SAP", "listing_id": "SAP.DE", "measure": "fcf_yield",
        "basis": "house", "horizon": "actual", "fiscal_period": "FY2025",
        "period_end": date(2026, 12, 3), "origin": "service_result",
    }
    return RowKey(**(fields | changes))


def run(**changes):
    fields = {
        "run_store": "v1", "run_id": "run-yield-1", "model_id": "issuer_fcf_yield",
        "method_version": "1", "output_id": "fcf_yield", "output_fingerprint": FINGERPRINT,
    }
    return RunOutputReference(**(fields | changes))


def check(status="pass", **changes):
    fields = {
        "rule_id": "cash_tie", "rule_version": "1", "severity": "blocking", "status": status,
        "explanation": None if status == "pass" else "cash residual of 12 exceeds 0.5 x (k + 1) units",
    }
    return CheckOutcome(**(fields | changes))


def row(row_key=None, **changes):
    row_key = row_key or key()
    fields = {
        "row_id": row_key.row_id, "key": row_key, "value": Decimal("3.7855431"), "withheld": None,
        "unit": "percent", "currency": None, "scale": 0, "quantity": "rate", "status": "verified",
        "reference_status": "match", "run": run(), "checks": (check(),), "trace_ids": ("trace-fcf-yield",),
        "evidence": (EvidenceReference(kind="provider_fact", record_id="provider_api-" + "b" * 64),),
    }
    return ChapterRow(**(fields | changes))


def provider_row(**changes):
    row_key = key(
        chapter="actuals", measure="cash_from_operations", basis="reported", origin="provider_api",
        period_start=date(2025, 1, 1), period_end=date(2025, 12, 31),
    )
    fields = {
        "value": Decimal("9156"), "unit": "currency", "currency": "EUR", "scale": 6, "quantity": "flow",
        "status": "observed", "reference_status": None, "run": None, "checks": (), "trace_ids": (),
    }
    return row(row_key, **(fields | changes))


def withheld_row(code="failed_tie", **changes):
    row_key = key(chapter="balance_sheet", measure="cash_residual", basis="house", period_start=date(2025, 1, 1),
                  period_end=date(2025, 12, 31))
    fields = {
        "value": None, "unit": "currency", "currency": "EUR", "scale": 6, "quantity": "flow",
        "withheld": WithholdingReason(code=code, explanation="cash tie failed in FY2025", check_ids=("cash_tie",)),
        "status": "withheld", "reference_status": "unavailable", "checks": (check("fail"),),
    }
    return row(row_key, **(fields | changes))


def analyst_row(**changes):
    row_key = key(
        chapter="forecast", measure="receivable_days", basis="analyst_driver", horizon="forecast",
        scenario_id="sap-downside", fiscal_period="FY2026", period_start=date(2026, 1, 1),
        period_end=date(2026, 12, 31), origin="analyst",
    )
    fields = {
        "value": Decimal("78"), "unit": "days", "quantity": "rate", "status": "analyst_owned",
        "reference_status": None, "run": None, "checks": (), "trace_ids": (), "evidence": (),
        "assumption_ids": ("receivable_days",), "author": "analyst-a",
    }
    return row(row_key, **(fields | changes))


def policy_row(**changes):
    fields = {
        "status": "policy_exception", "reference_status": "unavailable", "checks": (check("fail"),),
        "exception_ids": ("exception-cash-tie",), "note": "approved exception for a disclosed restricted-cash basis",
    }
    return row(**(fields | changes))


EXAMPLES = (row, provider_row, withheld_row, analyst_row, policy_row)


@pytest.mark.parametrize("build", EXAMPLES)
def test_chapter_rows_round_trip_through_json(build):
    example = build()

    restored = ChapterRow.model_validate_json(example.model_dump_json())

    assert restored == example
    assert restored.fingerprint() == example.fingerprint()


def test_row_value_is_an_exact_decimal_and_rejects_binary_floats():
    example = row(value=Decimal("3.78554310"))

    assert example.value == Decimal("3.7855431")
    assert '"value":"3.7855431"' in example.model_dump_json()
    with pytest.raises(ValidationError, match="finite Decimal"):
        row(value=3.7855431)


def test_row_identity_is_derived_from_its_key_and_shared_by_every_view():
    first, second = key(), key()

    assert re.fullmatch(r"row-[0-9a-f]{64}", first.row_id)
    assert first.row_id == second.row_id
    assert row(value=Decimal("4")).row_id == row().row_id
    assert key(scenario_id="sap-base", horizon="forecast").row_id != first.row_id
    assert key(origin="provider_api").row_id != first.row_id
    assert RowReference.of(first) == RowReference(row_id=first.row_id, key=first)


# Derived outside the module from the documented payload: {"identity_version": "1", **key as JSON},
# keys sorted, separators (",", ":"), SHA-256 hex, prefixed "row-".
GOLDEN_ROW_ID = "row-a7cb87943e4b0f333b3baa6cb20495c240bf943cda14eb5bf9c13851508505d1"


def test_row_identity_matches_the_documented_version_1_payload():
    assert key().row_id == GOLDEN_ROW_ID


# Each case gives two valid keys that differ in exactly one field.
KEY_FIELD_CHANGES = {
    "chapter": ({}, {"chapter": "actuals"}),
    "entity_id": ({}, {"entity_id": "SAP-SE"}),
    "listing_id": ({}, {"listing_id": "SAP.US"}),
    "measure": ({}, {"measure": "fcf"}),
    "basis": ({}, {"basis": "lease_adjusted"}),
    "horizon": ({}, {"horizon": "partial_year"}),
    "fiscal_period": ({}, {"fiscal_period": "FY2024"}),
    "period_start": ({}, {"period_start": date(2025, 1, 1)}),
    "period_end": ({}, {"period_end": date(2026, 12, 4)}),
    "scenario_id": ({"horizon": "forecast", "scenario_id": "sap-base"},
                    {"horizon": "forecast", "scenario_id": "sap-upside"}),
    "factor": ({"chapter": "peer_review", "factor": "fcf_yield"},
               {"chapter": "peer_review", "factor": "operating_margin"}),
    "origin": ({}, {"origin": "provider_api"}),
}


def test_every_key_field_is_covered_by_an_identity_case():
    assert set(KEY_FIELD_CHANGES) == set(RowKey.model_fields)


@pytest.mark.parametrize("field", sorted(KEY_FIELD_CHANGES))
def test_each_key_field_changes_the_row_id(field):
    first, second = (key(**changes) for changes in KEY_FIELD_CHANGES[field])

    assert [name for name in RowKey.model_fields if getattr(first, name) != getattr(second, name)] == [field]
    assert first.row_id != second.row_id


def test_row_id_that_disagrees_with_its_key_is_rejected():
    with pytest.raises(ValidationError, match="row ID differs"):
        row(row_id=key(measure="operating_margin").row_id)


@pytest.mark.parametrize("field", ["currency", "scale"])
def test_row_states_currency_and_scale_explicitly(field):
    fields = provider_row().model_dump() | {"row_id": provider_row().row_id}
    del fields[field]
    with pytest.raises(ValidationError, match="Field required"):
        ChapterRow.model_validate(fields)


def test_row_with_neither_value_nor_withholding_reason_is_rejected():
    with pytest.raises(ValidationError, match="exactly one of a value or a withholding reason"):
        withheld_row(withheld=None)


def test_row_with_both_value_and_withholding_reason_is_rejected():
    with pytest.raises(ValidationError, match="exactly one of a value or a withholding reason"):
        withheld_row(value=Decimal("12"))


def test_withheld_status_requires_the_withholding_reason():
    with pytest.raises(ValidationError, match="withheld status"):
        row(status="withheld")


def test_service_row_value_must_cite_a_run_output_and_fingerprint():
    # The contract requires the citation; tying the value to that run is the projection's job (tasks 5.5, 3.5).
    with pytest.raises(ValidationError, match="cites its run output"):
        row(run=None, reference_status=None)


def test_plan_withheld_service_row_needs_no_run():
    example = withheld_row(run=None, reference_status=None, checks=(), withheld=WithholdingReason(
        code="missing_denominator", explanation="FY2024 revenue is not positive",
    ))

    assert example.run is None


@pytest.mark.parametrize("status", ["verified", "unverified", "policy_exception"])
def test_analyst_entry_is_never_a_service_result(status):
    with pytest.raises(ValidationError, match="origin analyst"):
        analyst_row(status=status)


def test_analyst_entry_names_its_author_and_one_assumption():
    with pytest.raises(ValidationError, match="author and exactly one assumption"):
        analyst_row(author=None)
    with pytest.raises(ValidationError, match="author and exactly one assumption"):
        analyst_row(assumption_ids=("receivable_days", "payable_days"))
    with pytest.raises(ValidationError, match="only an analyst row names an author"):
        row(author="analyst-a")


@pytest.mark.parametrize("status", ["verified", "unverified", "analyst_owned"])
def test_source_fact_row_is_observed_not_verified(status):
    with pytest.raises(ValidationError, match="origin provider_api"):
        provider_row(status=status)


def test_source_fact_row_cites_a_fact_of_its_own_capture():
    filing = EvidenceReference(kind="filing_fact", record_id="reviewed_filing-" + "c" * 64)
    with pytest.raises(ValidationError, match="cites a provider_fact"):
        provider_row(evidence=(filing,))
    with pytest.raises(ValidationError, match="cites a provider_fact"):
        provider_row(evidence=())


def test_source_fact_row_cannot_carry_run_evidence():
    with pytest.raises(ValidationError, match="only a service result"):
        provider_row(run=run(), reference_status="match")
    with pytest.raises(ValidationError, match="only a service result"):
        provider_row(checks=(check(),))
    with pytest.raises(ValidationError, match="only a service result"):
        provider_row(trace_ids=("trace-1",))


def test_source_fact_row_cannot_cite_both_captures():
    filing = EvidenceReference(kind="filing_fact", record_id="reviewed_filing-" + "c" * 64)
    with pytest.raises(ValidationError, match="cites a provider_fact and no filing_fact"):
        provider_row(evidence=(*provider_row().evidence, filing))


def test_policy_exception_never_resolves_an_arithmetic_mismatch():
    with pytest.raises(ValidationError, match="mismatch withholds the row"):
        policy_row(reference_status="mismatch")
    mismatch = withheld_row(
        code="verification_mismatch", reference_status="mismatch", exception_ids=("exception-cash-tie",),
    )
    assert mismatch.status == "withheld" and mismatch.value is None


def test_verification_mismatch_code_requires_the_mismatch_evidence():
    with pytest.raises(ValidationError, match="mismatch withholds the row"):
        withheld_row(code="verification_mismatch")


def test_policy_exception_and_unverified_statuses_stay_distinct():
    with pytest.raises(ValidationError, match="policy_exception status requires"):
        policy_row(exception_ids=())
    with pytest.raises(ValidationError, match="unverified row with a policy exception"):
        policy_row(status="unverified")
    with pytest.raises(ValidationError, match="requires a note"):
        policy_row(note=None)


def test_failed_tie_cites_its_failing_check():
    with pytest.raises(ValidationError, match="cites its failing checks"):
        withheld_row(withheld=WithholdingReason(code="failed_tie", explanation="cash tie failed"))
    with pytest.raises(ValidationError, match="cites its failing checks"):
        withheld_row(checks=(check("pass"),))


@pytest.mark.parametrize("code", [
    "failed_tie", "missing_denominator", "unknown_applicability", "verification_mismatch",
    "missing_input", "information_time", "incompatible_basis", "dependency_withheld", "failed_check",
    "insufficient_peers", "deferred_scope", "incompatible_sector_model",
])
def test_withholding_codes_are_typed(code):
    assert WithholdingReason(code=code, explanation="reason").code == code


def test_unknown_withholding_code_is_rejected():
    with pytest.raises(ValidationError):
        WithholdingReason(code="override", explanation="analyst approved")


def test_verified_row_requires_matching_reference_passing_checks_and_trace():
    with pytest.raises(ValidationError, match="verified row requires"):
        row(reference_status="unavailable")
    with pytest.raises(ValidationError, match="verified row requires"):
        row(checks=(check("unknown"),))
    with pytest.raises(ValidationError, match="verified row requires"):
        row(trace_ids=())
    with pytest.raises(ValidationError, match="verified row requires"):
        row(exception_ids=("exception-cash-tie",))
    warning = check("fail", rule_id="lease_qualifier", severity="warning")
    assert row(checks=(check(), warning)).status == "verified"


def test_check_outcomes_keep_production_and_independent_values_with_tolerance():
    tolerance = Tolerance(unit="percent", absolute=Decimal("0.00000001"))
    outcome = check(observed_value=Decimal("3.7855431"), expected_value=Decimal("3.78554310"), tolerance=tolerance)

    restored = ChapterRow.model_validate_json(row(checks=(outcome,)).model_dump_json())

    assert restored.checks[0].tolerance == tolerance


def test_forecast_rows_name_their_scenario_and_actual_rows_do_not():
    with pytest.raises(ValidationError, match="scenario"):
        key(horizon="forecast")
    with pytest.raises(ValidationError, match="scenario"):
        key(scenario_id="sap-base")
    assert key(horizon="partial_year").horizon == "partial_year"


def test_factor_belongs_to_the_peer_review_chapter():
    with pytest.raises(ValidationError, match="peer factor"):
        key(factor="fcf_yield")
    assert key(chapter="peer_review", factor="fcf_yield", measure="median").factor == "fcf_yield"


def test_row_quantity_matches_its_period():
    with pytest.raises(ValidationError, match="balance date"):
        provider_row(quantity="stock")
    with pytest.raises(ValidationError, match="measurement interval"):
        row(quantity="flow")


def test_currency_amount_states_its_currency():
    with pytest.raises(ValidationError, match="states its currency"):
        provider_row(currency=None)


def test_qualifiers_are_unique_and_link_rows():
    lease = Qualifier(code="lease_basis", explanation="IFRS 16 lease principal is financing",
                      row_ids=(key(measure="lease_principal_paid").row_id,))
    assert row(qualifiers=(lease,)).qualifiers == (lease,)
    with pytest.raises(ValidationError, match="duplicate qualifier"):
        row(qualifiers=(lease, lease))
    with pytest.raises(ValidationError):
        Qualifier(code="lease_basis", explanation="x", row_ids=("not-a-row",))
