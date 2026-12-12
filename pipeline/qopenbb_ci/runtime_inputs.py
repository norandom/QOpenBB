"""Explicit root runtime input boundary; no repository-directory uploads."""
import hashlib
import shutil
import stat
from pathlib import Path

RUNTIME_FILES = frozenset('services/data-api/' + name for name in (
    'pyproject.toml', 'uv.lock', 'qopenbb_data/__init__.py',
    'qopenbb_data/config.py', 'qopenbb_data/app.py', 'qopenbb_data/gallery.py',
    'qopenbb_data/financial_openapi.py', 'qopenbb_data/financial_catalog.py',
    'qopenbb_data/financial_policy.py', 'qopenbb_data/financial_errors.py',
    'qopenbb_data/financial_query_policy.py', 'qopenbb_data/financial_http_quarter.py',
    'qopenbb_data/modeling/__init__.py',
    'qopenbb_data/modeling/monitor/__init__.py',
    'qopenbb_data/modeling/monitor/calendars.json',
    'qopenbb_data/modeling/monitor/changes.py',
    'qopenbb_data/modeling/monitor/cohorts.py',
    'qopenbb_data/modeling/monitor/contracts.py',
    'qopenbb_data/modeling/monitor/curves.py',
    'qopenbb_data/modeling/monitor/economics.py',
    'qopenbb_data/modeling/monitor/evidence.py',
    'qopenbb_data/modeling/monitor/export.py',
    'qopenbb_data/modeling/monitor/gateway.py',
    'qopenbb_data/modeling/monitor/http_worker.py',
    'qopenbb_data/modeling/monitor/observations.py',
    'qopenbb_data/modeling/monitor/prices.py',
    'qopenbb_data/modeling/monitor/ranking.py',
    'qopenbb_data/modeling/monitor/reconciliation.py',
    'qopenbb_data/modeling/monitor/registry.py',
    'qopenbb_data/modeling/monitor/schedule.py',
    'qopenbb_data/modeling/monitor/sources.py',
    'qopenbb_data/modeling/monitor/transport.py',
    'qopenbb_data/modeling/service/monitor_http.py',
    'qopenbb_data/modeling/verification/monitor.py',
    'qopenbb_data/modeling/verification/monitor_curves.py',
    'qopenbb_data/modeling/verification/monitor_dates.py',
    'qopenbb_data/modeling/verification/monitor_groups.py',
    'qopenbb_data/modeling/service/ports.py',
    'qopenbb_data/modeling/service/run_store.py',
    'qopenbb_data/modeling/service/execution.py',
    'qopenbb_data/modeling/service/execution_decimal.py',
    'qopenbb_data/modeling/service/execution_worker.py',
    'qopenbb_data/modeling/service/execution_transport.py',
    'qopenbb_data/modeling/service/acquisition.py',
    'qopenbb_data/modeling/service/story_acquisition.py',
    'qopenbb_data/modeling/service/story_schedule.py',
    'qopenbb_data/modeling/service/calendars/nyse_arca.json',
    'qopenbb_data/modeling/service/acquisition_http.py',
    'qopenbb_data/modeling/service/evaluation.py',
    'qopenbb_data/modeling/service/orchestrator.py',
    'qopenbb_data/modeling/service/bootstrap.py',
    'qopenbb_data/modeling/service/identity.py',
    'qopenbb_data/modeling/service/http.py',
    'qopenbb_data/modeling/service/http_errors.py',
    'qopenbb_data/modeling/service/run_store_transport.py',
    'qopenbb_data/modeling/service/run_store_worker.py',
    'qopenbb_data/modeling/service/evidence_store.py',
    'qopenbb_data/modeling/service/evidence_resolver.py',
    'qopenbb_data/modeling/service/evidence_slice_tables.py',
    'qopenbb_data/modeling/service/resolved_orchestrator.py',
    'qopenbb_data/modeling/service/issuer_evaluation.py',
    'qopenbb_data/modeling/service/issuer_acquisition.py',
    'qopenbb_data/modeling/service/issuer_acquisition_fields.py',
    'qopenbb_data/modeling/service/issuer_acquisition_http.py',
    'qopenbb_data/modeling/service/issuer_acquisition_statements.py',
    'qopenbb_data/modeling/service/issuer_anchors.py',
    'qopenbb_data/modeling/service/issuer_annual_slice.py',
    'qopenbb_data/modeling/service/issuer_mapping.py',
    'qopenbb_data/modeling/service/issuer_mapping_fmp.py',
    'qopenbb_data/modeling/service/issuer_bootstrap.py',
    'qopenbb_data/modeling/service/predecessor_rows.py',
    'qopenbb_data/modeling/service/v2_discovery.py',
    'qopenbb_data/modeling/service/runs_v2_http.py',
    'qopenbb_data/modeling/service/widget_projection.py',
    'qopenbb_data/modeling/service/widget_discovery.py',
    'qopenbb_data/modeling/service/__init__.py',
    'qopenbb_data/modeling/contracts/__init__.py',
    'qopenbb_data/modeling/contracts/common.py',
    'qopenbb_data/modeling/contracts/inputs.py',
    'qopenbb_data/modeling/contracts/descriptors.py',
    'qopenbb_data/modeling/contracts/checks.py',
    'qopenbb_data/modeling/contracts/trace.py',
    'qopenbb_data/modeling/contracts/results.py',
    'qopenbb_data/modeling/contracts/v2/__init__.py',
    'qopenbb_data/modeling/contracts/v2/inputs.py',
    'qopenbb_data/modeling/contracts/v2/results.py',
    'qopenbb_data/modeling/contracts/equity_capture.py',
    'qopenbb_data/modeling/contracts/equity_evidence.py',
    'qopenbb_data/modeling/contracts/equity_rows.py',
    'qopenbb_data/modeling/contracts/equity_peers.py',
    'qopenbb_data/modeling/contracts/equity_revision.py',
    'qopenbb_data/modeling/contracts/equity_contract_versions.py',
    'qopenbb_data/modeling/models/__init__.py',
    'qopenbb_data/modeling/models/protocol.py',
    'qopenbb_data/modeling/models/protocol_v2.py',
    'qopenbb_data/modeling/models/registry.py',
    'qopenbb_data/modeling/models/issuer/__init__.py',
    'qopenbb_data/modeling/models/issuer/fixture_sum.py',
    'qopenbb_data/modeling/models/issuer/annual_fcf.py',
    'qopenbb_data/modeling/models/issuer/annual_fcf_lines.py',
    'qopenbb_data/modeling/models/issuer/annual_fcf_reports.py',
    'qopenbb_data/modeling/models/issuer/report_checks.py',
    'qopenbb_data/modeling/models/issuer/anchor_file.py',
    'qopenbb_data/modeling/models/issuer/report_line_checks.py',
    'qopenbb_data/modeling/models/issuer/report_ocf_comparison.py',
    'qopenbb_data/modeling/models/issuer/annual_fcf_status.py',
    'qopenbb_data/modeling/models/issuer/interim_ties.py',
    'qopenbb_data/modeling/models/issuer/fcf_valuation.py',
    'qopenbb_data/modeling/models/issuer/fcf_valuation_inputs.py',
    'qopenbb_data/modeling/models/issuer/fcf_valuation_outputs.py',
    'qopenbb_data/modeling/models/issuer/equity_fcf_yield.py',
    'qopenbb_data/modeling/models/issuer/equity_fcf_yield_inputs.py',
    'qopenbb_data/modeling/models/issuer/equity_fcf_yield_outputs.py',
    'qopenbb_data/modeling/models/issuer/equity_fcf_yield_numerator.py',
    'qopenbb_data/modeling/models/issuer/annual_fcf_projection.py',
    'qopenbb_data/modeling/models/factors/__init__.py',
    'qopenbb_data/modeling/models/factors/sessions.py',
    'qopenbb_data/modeling/models/factors/method_inputs.py',
    'qopenbb_data/modeling/models/factors/momentum.py',
    'qopenbb_data/modeling/models/factors/volatility.py',
    'qopenbb_data/modeling/models/factors/real_yield.py',
    'qopenbb_data/modeling/models/factors/filings.py',
    'qopenbb_data/modeling/models/factors/fcf_yield.py',
    'qopenbb_data/modeling/models/factors/earnings_variance.py',
    'qopenbb_data/modeling/models/factors/comparison.py',
    'qopenbb_data/modeling/models/factors/retrieved_history.py',
    'qopenbb_data/modeling/models/factors/retrospective.py',
    'qopenbb_data/modeling/verification/factors/retrospective_reference.py',
    'qopenbb_data/modeling/models/factors/study_schedule.py',
    'qopenbb_data/modeling/models/factors/study_groups.py',
    'qopenbb_data/modeling/models/factors/diagnostics.py',
    'qopenbb_data/modeling/validation/__init__.py',
    'qopenbb_data/modeling/validation/outputs.py',
    'qopenbb_data/modeling/validation/rules.py',
    'qopenbb_data/modeling/validation/tolerance.py',
    'qopenbb_data/modeling/verification/reference.py',
    'qopenbb_data/modeling/validation/lifecycle.py',
    'qopenbb_data/modeling/verification/__init__.py',
    'qopenbb_data/modeling/verification/factors/etf.py',
    'qopenbb_data/modeling/verification/factors/issuer_reference.py',
    'qopenbb_data/modeling/verification/factors/earnings_variance_reference.py',
    'qopenbb_data/modeling/verification/factors/regime_reference.py',
    'qopenbb_data/modeling/verification/factors/timing_inputs.py',
    'qopenbb_data/modeling/verification/factors/timing_reference.py',
    'qopenbb_data/modeling/verification/factors/__init__.py',
    'qopenbb_data/modeling/verification/issuer/__init__.py',
    'qopenbb_data/modeling/verification/issuer/fixture_sum_reference.py',
    'qopenbb_data/modeling/verification/issuer/annual_fcf_reference.py',
    'qopenbb_data/modeling/verification/issuer/annual_fcf_checks_reference.py',
    'qopenbb_data/modeling/verification/issuer/annual_fcf_report_reference.py',
    'qopenbb_data/modeling/verification/issuer/annual_fcf_projection_reference.py',
    'qopenbb_data/modeling/verification/issuer/fcf_valuation_reference.py',
    'qopenbb_data/modeling/verification/issuer/equity_fcf_yield_market_reference.py',
    'qopenbb_data/modeling/verification/issuer/equity_fcf_yield_reference.py')) | frozenset({
        'contracts/widgets.json', 'contracts/apps.json',
        'contracts/gallery/data.json', 'contracts/gallery/catalog.json',
        'docs/reference/provider-coverage.json'})


def copy_runtime(root: Path, destination: Path) -> dict[str, str]:
    return copy_inputs(root, destination, RUNTIME_FILES)


def copy_inputs(root: Path, destination: Path, names: frozenset[str]) -> dict[str, str]:
    files = {}
    for name in sorted(names):
        source = root / name
        if any(path.is_symlink() for path in [source, *source.parents]):
            raise ValueError('runtime input symlink rejected')
        if not stat.S_ISREG(source.stat().st_mode):
            raise ValueError('runtime input must be regular')
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target, follow_symlinks=False)
        files[name] = hashlib.sha256(target.read_bytes()).hexdigest()
    return files


def verify_runtime(root: Path, files: dict[str, str]) -> set[str]:
    if set(files) != RUNTIME_FILES:
        raise ValueError('runtime input allowlist differs')
    for name, digest in files.items():
        if hashlib.sha256((root / 'runtime' / name).read_bytes()).hexdigest() != digest:
            raise ValueError('runtime input hash mismatch')
    return {'runtime/' + name for name in files}
