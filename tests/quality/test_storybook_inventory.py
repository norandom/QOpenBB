"""Equity storybook paths resolve to one owner before the files exist.

The storybook adds a v2 modeling path beside the adopted v1 path. Each new
production module must be measured under this specification, while tests,
reviewed filing evidence and generated v2 documents stay recorded exclusions.
The breadth map may list the storybook as planned, but a planned capability
must not claim an executed test.
"""

import re
import tomllib
from pathlib import Path

import pytest

from qopenbb_ci.runtime_inputs import RUNTIME_FILES
from tools.quality.scope import exclusion, load_inventory, owned

ROOT = Path(__file__).resolve().parents[2]
SPEC = "equity-analysis-storybook"
MODELING = "services/data-api/qopenbb_data/modeling/"
WIDGETS = "terminalpro/src/components/Widgets/EquityAnalysis/"

# New production files named in design.md "Implementation boundaries and
# verification" and "Methods". Package markers are included because each new
# directory becomes an importable package.
PLANNED = {"qopenbb": [MODELING + name for name in (
    "contracts/v2/__init__.py", "contracts/v2/inputs.py", "contracts/v2/results.py",
    "contracts/equity_evidence.py", "contracts/equity_revision.py", "models/protocol_v2.py",
    "service/issuer_bootstrap.py", "service/resolved_orchestrator.py",
    "service/evidence_resolver.py", "service/predecessor_rows.py",
    "service/issuer_acquisition.py", "service/issuer_acquisition_http.py",
    "service/issuer_mapping_ifrs.py", "service/issuer_mapping_us_gaap.py",
    "service/interim_derivation.py", "service/reviewed_evidence.py",
    "service/evidence_store.py", "service/revision_store.py", "service/operation_store.py",
    "service/equity_analysis_plan.py", "service/equity_analysis_runner.py",
    "service/equity_analysis_projection.py", "service/equity_analysis_http.py",
    "service/runs_v2_http.py", "service/v2_discovery.py",
    "models/issuer/__init__.py", "models/issuer/statement_lines.py",
    "models/issuer/balance_ties.py", "models/issuer/cash_ties.py",
    "models/issuer/reconciliation_bands.py", "models/issuer/working_capital.py",
    "models/issuer/fixed_assets_debt.py", "models/issuer/equity_roll.py",
    "models/issuer/performance.py", "models/issuer/sbc.py",
    "models/issuer/forecast_drivers.py", "models/issuer/forecast_revenue.py",
    "models/issuer/forecast_income.py", "models/issuer/forecast_balance.py",
    "models/issuer/forecast_cash_flow.py", "models/issuer/forecast_financing.py",
    "models/issuer/forecast_yield.py", "models/issuer/yield_attribution.py",
    "models/issuer/leverage.py", "models/issuer/lease_basis.py",
    "models/issuer/enterprise_value.py", "models/issuer/peer_benchmark.py",
    "verification/issuer/__init__.py", "verification/issuer/ties_reference.py",
    "verification/issuer/roll_reference.py", "verification/issuer/performance_reference.py",
    "verification/issuer/sbc_reference.py", "verification/issuer/forecast_income_reference.py",
    "verification/issuer/forecast_balance_reference.py",
    "verification/issuer/forecast_yield_reference.py",
    "verification/issuer/leverage_reference.py", "verification/issuer/benchmark_reference.py",
)] + ["pipeline/qopenbb_ci/modeling_documents_v2.py"],
    # The widget split is decided in task 9.1; these probes stand for any file
    # placed directly in the directory or in a subdirectory of it.
    "workspace": [WIDGETS + "EquityAnalysisApp.tsx", WIDGETS + "charts/CashWaterfall.tsx"]}

# design-annual-fcf.md section 8: the three methods, the report checks and one
# independent reference per method. Unlike PLANNED above, these files exist.
# `annual_fcf_lines.py` is the eighth file: the reading of supplied house lines,
# extracted from `annual_fcf.py` in task 5.1 to keep both within the size caps.
# It is a support module of `issuer_annual_fcf@1` and no method of its own.
# `annual_fcf_reports.py` is the ninth: the choice of the one report a year is
# read from, extracted in task 5.2 for the same reason and with the same standing.
# `fcf_valuation_inputs.py` is the tenth: the reading of the five projected years
# and the stated assumptions, a support module of `issuer_fcf_valuation@1` written
# in task 8.1 so that the method and its reading each stay within the size caps.
# `fcf_valuation_outputs.py` is the eleventh: how the valuation's figures are stated
# (unit, context, period and trace), extracted in task 8.1 with the same standing.
# `anchor_file.py` is the twelfth: the parsing of an issuer's anchor file into anchor
# rows, a support module of `issuer_annual_fcf@1` written in task 6.1 so that the
# report checks of tasks 6.2 to 6.5 have the whole of `report_checks.py`.
# `report_line_checks.py` is the thirteenth: the comparison of one supplied line with
# its anchor, extracted from `report_checks.py` in task 6.2 to keep it within the size
# caps. It is a support module of `issuer_annual_fcf@1` and no method of its own.
# `report_ocf_comparison.py` is the fourteenth: the comparison of derived with reported
# operating cash flow and its named items, written in task 6.3 as a support module of
# `issuer_annual_fcf@1` so that `report_checks.py` keeps room for tasks 6.4 and 6.5.
# `annual_fcf_status.py` is the fifteenth: the validation status of a year and the
# residuals and codes of its report checks as outputs, written in task 6.4 as a support
# module of `issuer_annual_fcf@1` so that `annual_fcf.py` stays within the size caps.
# `interim_ties.py` is the sixteenth: the ties of interim reports and the standalone
# quarters derived from them, written in task 6.5 as a support module of its own so
# that a fiscal year's status never depends on it.
# `annual_fcf_checks_reference.py` is the seventeenth: the independent recalculation of
# the report checks, a support module of the annual FCF reference written in task 6.6.
# `equity_fcf_yield_inputs.py` and `equity_fcf_yield_outputs.py` are the eighteenth and
# nineteenth: the reading and the presentation of `issuer_equity_fcf_yield@1`, written
# in task 9.1 so that the method stays within the size caps.
# `equity_fcf_yield_numerator.py` is the twentieth: the reading of the yield's numerator
# (predecessor rows, year, parent share and status), written in task 9.2.
# Task 7 adds three: `annual_fcf_projection.py` (the rules a projected year must meet),
# `annual_fcf_report_reference.py` (the report order, moved out of the reference) and
# `annual_fcf_projection_reference.py` (the reference's own statement of those rules).
# Task 9.3 adds `equity_fcf_yield_market_reference.py`: the market side of the yield's reference.
ANNUAL_FCF = [MODELING + name for name in (
    "models/issuer/annual_fcf.py", "models/issuer/annual_fcf_lines.py", "models/issuer/annual_fcf_reports.py",
    "models/issuer/annual_fcf_status.py",
    "models/issuer/interim_ties.py", "verification/issuer/annual_fcf_checks_reference.py",
    "models/issuer/equity_fcf_yield_inputs.py", "models/issuer/equity_fcf_yield_outputs.py",
    "models/issuer/equity_fcf_yield_numerator.py",
    "models/issuer/annual_fcf_projection.py", "verification/issuer/annual_fcf_report_reference.py",
    "verification/issuer/annual_fcf_projection_reference.py",
    "verification/issuer/equity_fcf_yield_market_reference.py",
    "models/issuer/report_checks.py", "models/issuer/report_line_checks.py", "models/issuer/report_ocf_comparison.py",
    "models/issuer/anchor_file.py",
    "models/issuer/fcf_valuation.py", "models/issuer/fcf_valuation_inputs.py",
    "models/issuer/fcf_valuation_outputs.py", "models/issuer/equity_fcf_yield.py",
    "verification/issuer/annual_fcf_reference.py",
    "verification/issuer/fcf_valuation_reference.py",
    "verification/issuer/equity_fcf_yield_reference.py")]
ANNUAL_FCF_METHODS = ("issuer_annual_fcf@1", "issuer_fcf_valuation@1",
                      "issuer_equity_fcf_yield@1")
ANCHORS = "verification/issuer-anchors/"

EXCLUDED = {"qopenbb": [
    "contracts/modeling/v2/manifest.json", "contracts/modeling/v2/descriptors.json",
    ANCHORS + "example-issuer/fy2025.toml", ANCHORS + "example-issuer/fy2025-h1.toml",
    "verification/issuer-evidence/sap-de/receipts.json",
    "verification/issuer-evidence/sap-de/filing-facts.json",
    "verification/issuer-evidence/sap-de/review.md",
    "tests/contracts/test_modeling_v2_adoption.py", "tests/factors/test_issuer_ties.py"],
    "workspace": [WIDGETS + "EquityAnalysisApp.test.tsx"]}

# design.md "Existing files changed for v2": the storybook edits them but the
# specifications that introduced them keep ownership.
EXISTING = {MODELING + "service/" + name: "financial-modeling" for name in (
    "execution_worker.py", "execution_transport.py", "run_store.py", "run_store_transport.py",
    "run_store_worker.py", "execution.py", "orchestrator.py", "bootstrap.py")}
EXISTING.update({MODELING + "validation/lifecycle.py": "factor-signals",
                 MODELING + "validation/outputs.py": "factor-signals",
                 "pipeline/qopenbb_ci/modeling_documents.py": "financial-modeling"})


def repositories() -> dict:
    return {repo["id"]: repo for repo in load_inventory(ROOT)["repositories"]}


@pytest.mark.parametrize("repository,path",
                         [(repo, path) for repo, paths in PLANNED.items() for path in paths])
def test_planned_storybook_production_paths_map_to_this_specification(repository, path):
    repo = repositories()[repository]
    assert exclusion(repo, path) is None
    assert owned(repo, path) == SPEC


@pytest.mark.parametrize("repository,path",
                         [(repo, path) for repo, paths in EXCLUDED.items() for path in paths])
def test_storybook_tests_evidence_and_generated_documents_are_recorded_exclusions(
        repository, path):
    recorded = exclusion(repositories()[repository], path)
    assert recorded is not None and recorded["reason"] and recorded["source"]


@pytest.mark.parametrize("path", ANNUAL_FCF)
def test_annual_fcf_modules_exist_as_measured_packaged_production_files(path):
    # A lane must find its module already owned, capped and copied into the image,
    # so that no lane edits the inventory or the packaged runtime file list.
    repo = repositories()["qopenbb"]
    assert (ROOT / path).is_file()
    assert exclusion(repo, path) is None
    assert owned(repo, path) == SPEC
    assert path in RUNTIME_FILES


@pytest.mark.parametrize("path", ["verification/issuer-evidence/digest.py",
                                  "verification/issuer-evidence/sap-de/capture.py",
                                  ANCHORS + "parse.py", ANCHORS + "example-issuer/check.py"])
def test_evidence_directory_measures_anything_other_than_evidence_data(path):
    # Receipts, filing facts and report anchors are data; any code placed beside
    # them, at the top level or inside an issuer directory, stays measured and capped.
    repo = repositories()["qopenbb"]
    assert exclusion(repo, path) is None
    assert owned(repo, path) == SPEC


@pytest.mark.parametrize("path,owner", sorted(EXISTING.items()))
def test_existing_files_changed_for_v2_keep_their_owner(path, owner):
    assert (ROOT / path).is_file()
    assert owned(repositories()["qopenbb"], path) == owner


def requirement_criteria() -> set[str]:
    text = (ROOT / f".kiro/specs/{SPEC}/requirements.md").read_text(encoding="utf-8")
    criteria, section = set(), None
    for line in text.splitlines():
        heading = re.match(r"## (\d+)\. ", line)
        if line.startswith("## "):
            section = heading.group(1) if heading else None
        elif section and (item := re.match(r"(\d+)\. ", line)):
            criteria.add(f"{section}.{item.group(1)}")
    return criteria


def storybook_capabilities() -> list[dict]:
    breadth = tomllib.loads((ROOT / ".kiro/breadth.toml").read_text(encoding="utf-8"))
    prefix = f"{SPEC}/requirements.md:"
    return [item for item in breadth["capabilities"]
            if any(ref.startswith(prefix) for ref in item["requirements"])]


def test_breadth_map_covers_every_storybook_criterion_in_six_sections():
    prefix = f"{SPEC}/requirements.md:"
    capabilities = storybook_capabilities()
    referenced = {ref.removeprefix(prefix) for item in capabilities
                  for ref in item["requirements"]}
    assert len(requirement_criteria()) == 35
    assert referenced == requirement_criteria()
    # One capability per requirement section, so a section's status cannot be
    # carried by evidence recorded against another section.
    sections = [{ref.removeprefix(prefix).split(".")[0] for ref in item["requirements"]}
                for item in capabilities]
    assert all(len(section) == 1 for section in sections)
    assert sorted(next(iter(section)) for section in sections) == ["1", "2", "3", "4", "5", "6"]


def test_planned_storybook_capabilities_claim_no_executed_test():
    capabilities = storybook_capabilities()
    assert capabilities
    for item in capabilities:
        assert item["planned_checks"], item["id"]
        assert all((ROOT / path).is_file() for path in item["test_paths"]), item["id"]
        if item["status"] == "planned":
            assert item["test_paths"] == [], item["id"]


SLICE_3_TESTS = (
    "tests/factors/test_the_issuer_methods_are_registered_on_the_v2_path.py",
    "tests/factors/test_chained_valuation_and_yield_with_replay.py",
)
SLICE_4_TESTS = (
    "tests/factors/test_no_sec_sources_in_fcf_work.py",
)
RETIRED_V1_BUNDLE_SLICE_FILE = (
    "services/data-api/qopenbb_data/modeling/service/evidence_v1_snapshot.py"
)


def test_annual_fcf_capability_names_three_methods_and_keeps_the_legacy_yield_apart():
    # The v1 yield was accepted under its own method identity. Its evidence must
    # not read as verification of the annual FCF methods. Slice 2 (task 10.2),
    # Slice 3 (tasks 11.1 to 11.3) and Slice 4 (tasks 12.1 to 12.3) still run on
    # synthetic inputs only, so the capability stays partial.
    capability = next(item for item in storybook_capabilities()
                      if item["id"] == "equity-storybook-fcf-yield")
    assert capability["status"] == "partial" and capability["test_paths"]
    for method in ANNUAL_FCF_METHODS:
        assert sum(method in check for check in capability["planned_checks"]) == 1, method
    assert "tests/factors/test_the_example_through_the_three_methods.py" in capability["test_paths"]
    assert "tests/factors/test_the_disproof_conditions_of_the_calculation_core.py" in capability["test_paths"]
    for path in (*SLICE_3_TESTS, *SLICE_4_TESTS):
        assert path in capability["test_paths"], path
    legacy = [entry for entry in capability["evidence"] if "issuer_fcf_yield@1" in entry]
    assert legacy and all("legacy factor" in entry.lower() for entry in legacy)


def test_reproducible_finding_capability_records_slice_3_and_slice_4_tests():
    capability = next(item for item in storybook_capabilities()
                      if item["id"] == "equity-storybook-reproducible-finding")
    assert capability["status"] == "partial" and capability["test_paths"]
    for path in (*SLICE_3_TESTS, *SLICE_4_TESTS):
        assert path in capability["test_paths"], path


def test_retired_v1_bundle_slice_snapshot_is_absent_from_disk_and_runtime_files():
    # Owner decision 115 (C1): legacy v1 bundle-slice binding retired alongside task 12.2.
    assert not (ROOT / RETIRED_V1_BUNDLE_SLICE_FILE).exists()
    assert RETIRED_V1_BUNDLE_SLICE_FILE not in RUNTIME_FILES
