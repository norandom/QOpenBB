"""Follow a multi-year installed response through the actual annual and yield children."""

import json
from datetime import date
from decimal import Decimal

import pytest
from fixtures import issuer_example_chain as chain
from fixtures import issuer_example_data as data
from fixtures import issuer_example_tables as tables
from fixtures.issuer_example_rows import Identity
from qopenbb_data.modeling.contracts.v2 import EvaluationRequestV2, ResolvedSource
from qopenbb_data.modeling.service.evidence_resolver import SliceUnavailable
from qopenbb_data.modeling.service.evidence_store import FileEvidenceStore
from qopenbb_data.modeling.service.execution import CapacityGate
from qopenbb_data.modeling.service.issuer_acquisition import IssuerAcquisition, ListingSpec
from qopenbb_data.modeling.service.issuer_anchors import load_annual_report
from qopenbb_data.modeling.service.resolved_orchestrator import EVIDENCE_DIRECTORY, open_resolved_orchestrator
from test_the_disproof_conditions_of_the_calculation_core import named_trace
from test_chained_valuation_and_yield_with_replay import _output_fingerprints, _predecessor_refs

YEAR = data.ACTUAL_YEARS[-1]
M = 1_000_000


def _reports(root, entity):
    # Report disclosures are independent of the simulated responses, including on the mutation runs.
    for year in (2024, 2025):
        path = f"fy{year}.toml"
        (root / path).write_bytes((chain.ANCHOR_FILES / path).read_bytes())
    disclosures = dict(net_income_nci=3, da_ppe=26, da_right_of_use=3, da_intangibles=5,
                       noncash_loss_on_disposal_of_equipment=1, capex_ppe=-35, capex_intangibles=-5,
                       lease_principal=-3, asset_sale_proceeds=2)
    text = 'rounding_unit = "XTS million"\n'
    for name, value in disclosures.items():
        text += (f'[[figure]]\nname = "{name}"\nvalue = "{value}"\nunit = "XTS million"\n'
                 'report = "Annual report 2025"\npage = 101\n')
    (root / "fy2025.supplements.toml").write_text(text)
    return tuple(fact for year in (2024, 2025) for fact in load_annual_report(
        root, entity_id=entity, fiscal_period=f"FY{year}",
        period_start=date(year, 1, 1), period_end=date(year, 12, 31),
    ))


def _response(route, symbol, changed):
    if route == "profile":
        return [dict(symbol=symbol, currency="XTS", stock_exchange="XTST", sector="Technology",
                     industry_category="Software")]
    if route == "historical":
        return [dict(date="2026-03-31", close=7.6)]
    rows = []
    for year in range(2025, 2021, -1):
        fields = {
            "income": dict(net_income_from_continuing_operations=60 if year == 2025 else 42),
            "balance": dict(accounts_receivables=125 if year == 2025 else 118,
                            inventory=72 if year == 2025 else 70, accounts_payable=85 if year == 2025 else 80),
            "cash": dict(stock_based_compensation=5, deferred_income_tax=1, capital_expenditure=-40,
                         depreciation_and_amortization=34, free_cash_flow=900, operating_cash_flow=950),
        }[route]
        if changed == "missing_total" and route == "cash":
            del fields["capital_expenditure"]
        if changed in fields and year == (2024 if changed == "accounts_receivables" else 2025):
            fields[changed] += 10
        rows.append(dict(symbol=symbol, reported_currency="XTS", fiscal_period="FY", fiscal_year=str(year),
                         period_ending=f"{year}-12-31", **{k: v * M for k, v in fields.items()}))
    return rows


def _freeze(root, symbol, changed):
    async def transport(url, query):
        rows = _response(url.split("/")[-1], dict(query)["symbol"], changed)
        return json.dumps({"provider": "fmp", "results": rows}).encode()

    listing = ListingSpec(listing_id=symbol + ".TEST", entity_id="issuer-" + symbol, symbol=symbol,
                          exchange="XTST", share_class="ordinary", session_timezone="UTC",
                          accounting_standard="ifrs", reporting_currency="XTS")
    bundle = IssuerAcquisition("http://127.0.0.1:9", transport=transport).acquire_bundle(
        (listing,), tables.EXAMPLE_IDENTITY.cutoff, owner_id=chain.OWNER.subject,
        report_facts=_reports(root, listing.entity_id),
    )
    FileEvidenceStore(root / EVIDENCE_DIRECTORY).save(bundle, chain.OWNER)
    return Identity.of_bundle(bundle, listing.listing_id)


def _evaluate(root, identity):
    service = open_resolved_orchestrator(root, CapacityGate())
    annual = service.evaluate(EvaluationRequestV2(
        model_id="issuer_annual_fcf", method_version="1", assumptions=tables.actual_year_assumptions(YEAR),
        resolved=ResolvedSource(bundle_id=identity.bundle_id, slice=tables.actual_slice(identity, YEAR)),
    ), chain.OWNER)
    refs = _predecessor_refs(identity, YEAR, annual, "annual_fcf", tables.YIELD_OUTPUTS)
    result = service.evaluate(EvaluationRequestV2(
        model_id="issuer_equity_fcf_yield", method_version="1", assumptions=tables.yield_assumptions(),
        resolved=ResolvedSource(bundle_id=identity.bundle_id, slice=tables.yield_slice(identity), predecessors=refs),
    ), chain.OWNER)
    return annual, result


def test_replay_and_identifier_swap_keep_the_signed_values(tmp_path):
    for symbol in ("SYNA", "SYNB"):
        root = tmp_path / symbol
        root.mkdir(mode=0o700)
        identity = _freeze(root, symbol, None)
        annual, result = _evaluate(root, identity)
        assert chain.values_of(annual)["fcf"] == 54 * M
        assert chain.values_of(annual)["validation_status"] == 1
        assert chain.values_of(result)["equity_fcf_yield"] == Decimal("6.75")
        assert chain.output_of(result, "equity_fcf_yield").unit == "percent"
        if symbol == "SYNA":
            original_runs = (annual, result)
            replay = _evaluate(root, identity)
            for original, repeated in zip((annual, result), replay, strict=True):
                assert _output_fingerprints(original) == _output_fingerprints(repeated)
                assert original.inputs.fingerprint() == repeated.inputs.fingerprint()
        else:
            for initial, swapped in zip(original_runs, (annual, result), strict=True):
                assert initial.outputs == swapped.outputs
                assert initial.checks == swapped.checks
                assert named_trace(initial) == named_trace(swapped)


@pytest.mark.parametrize("changed", ["accounts_receivables", "net_income_from_continuing_operations"])
def test_changed_opening_balance_or_profit_loses_validation(tmp_path, changed):
    tmp_path.chmod(0o700)
    identity = _freeze(tmp_path, "SYNA", changed)
    annual, _ = _evaluate(tmp_path, identity)
    assert chain.values_of(annual)["validation_status"] == 0


def test_copied_capex_split_cannot_validate_without_a_provider_total(tmp_path):
    tmp_path.chmod(0o700)
    identity = _freeze(tmp_path, "SYNA", "missing_total")
    with pytest.raises(SliceUnavailable, match="capital_expenditure"):
        _evaluate(tmp_path, identity)
