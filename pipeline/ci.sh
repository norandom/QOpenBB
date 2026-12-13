#!/bin/sh
# Portable entry point: dependencies are provisioned outside image builds.
set -eu
cd "$(dirname "$0")/.."
export QOPENBB_RUNTIME_READER="$PWD/verification/runtime-descriptor.ts"
export QOPENBB_RUNTIME_PYTHON="$PWD/pipeline/.venv/bin/python"
case "${1:-}" in
  check)
    pipeline/.venv/bin/python -m qopenbb_ci.quality_cli --output artifacts/ci-quality.json
    node --test --test-concurrency=2 verification/market-monitor/*.test.mjs
    (
      cd vendor/workspace/terminalpro
      node_modules/.bin/vitest run --maxWorkers=1 tests/unit/exploration tests/unit/explore*.test.* \
        tests/unit/monitor tests/unit/companyDocuments*.test.tsx tests/unit/events-documents-reader.test.ts \
        tests/unit/fredEvidence.test.ts tests/unit/routes/tab.test.tsx tests/unit/components/GridLayout.test.tsx \
        tests/unit/chart-compatibility/chartKeyboard.render.test.ts
    )
    compat_dir=$(mktemp -d)
    trap 'rm -rf "$compat_dir"' EXIT
    export QOPENBB_MODEL_COMPAT_BUNDLE="$compat_dir/bundle"
    export QOPENBB_MODEL_COMPAT_CONSUMER="$PWD/contracts/consumers/financial-modeling/saved-output.v1.json"
    PYTHONPATH="$PWD/services/data-api${PYTHONPATH:+:$PYTHONPATH}" \
      pipeline/.venv/bin/python -m qopenbb_ci.modeling_bundle write --revision "$(git rev-parse HEAD)" \
      --output "$QOPENBB_MODEL_COMPAT_BUNDLE" --consumer "$QOPENBB_MODEL_COMPAT_CONSUMER"
    PYTHONPATH="$PWD/services/data-api${PYTHONPATH:+:$PYTHONPATH}" \
    pipeline/.venv/bin/python -m pytest -c pipeline/pyproject.toml \
      tests/delivery/test_exploration.py tests/delivery/test_exploration_local.py tests/delivery/test_exploration_ci.py tests/delivery/test_exploration_candidate.py tests/delivery/test_exploration_release.py \
      tests/quality/test_exploration_inventory.py tests/monitor tests/contracts/test_monitor.py tests/contracts/test_monitor_catalog.py \
      tests/delivery/task25_dockerfile_test.py tests/delivery/test_monitor_candidate.py tests/delivery/test_monitor_receipts.py tests/delivery/test_monitor_pin.py tests/delivery/test_monitor_runtime.py tests/delivery/test_monitor_setup.py \
      tests/contracts/test_configuration.py::test_monitor_configuration_matches_the_private_overlay \
      tests/delivery/test_image_builds.py tests/delivery/test_workspace_image.py \
      tests/contracts/test_configuration.py::test_modeling_inventory_targets_workspace_and_keeps_listener_private \
      tests/delivery/test_modeling_publish.py tests/delivery/test_release_assets.py tests/delivery/test_modeling_image.py tests/delivery/test_modeling_candidate.py tests/delivery/test_setup_dashboards.py \
      tests/delivery/test_data_image.py tests/delivery/test_prototype_compose.py \
      tests/delivery/test_publication.py tests/delivery/test_build_cli.py \
      tests/delivery/test_quality_cli.py tests/delivery/test_alpha_cli.py tests/delivery/test_prototype_workflow.py \
      tests/delivery/test_native_environment.py tests/delivery/test_native_actions.py \
      tests/delivery/test_session_files.py tests/delivery/test_runtime_descriptor.py \
      tests/delivery/test_browser_runtime_reader.py tests/delivery/test_compose_runtime.py \
      tests/delivery/test_compose_lifecycle.py tests/delivery/test_workspace_runtime.py \
      tests/delivery/test_workspace_smoke.py tests/delivery/test_verification.py \
      tests/delivery/test_portable_runtime.py tests/delivery/test_financial_budget.py \
      tests/delivery/test_origin_routing.py::test_modeling_location_uses_session_bridge tests/contracts/test_workspace_modeling_bridge.py tests/contracts/test_modeling_adoption.py tests/contracts/test_modeling_v2_adoption.py tests/contracts/test_financial_compat*.py tests/contracts/test_modeling_impact*.py tests/factors -n0 -m 'not live'
    ;;
  modeling-impact)
    PYTHONPATH="$PWD/services/data-api${PYTHONPATH:+:$PYTHONPATH}" \
      pipeline/.venv/bin/python -m qopenbb_ci.financial_impact --base "$2" --output "$3"
    ;;
  build-modeling)
    shift
    pipeline/.venv/bin/python -m qopenbb_ci.build_model_image "$@"
    ;;
  build)
    shift
    pipeline/.venv/bin/python -m qopenbb_ci.build_cli "$@"
    ;;
  *) echo 'usage: pipeline/ci.sh check | modeling-impact BASE OUTPUT | build-modeling --output DIRECTORY | build [build_cli arguments]' >&2; exit 2 ;;
esac
