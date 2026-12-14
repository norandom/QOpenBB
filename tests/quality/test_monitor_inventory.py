"""Check the real ownership rules with isolated Market Monitor changes."""

from tools.quality.complexity import ROOT, inventory
from tools.quality.scope import load_inventory

UNLISTED = {
    "qopenbb": "services/data-api/qopenbb_data/unlisted_monitor.py",
    "workspace": "terminalpro/src/unlisted_monitor.tsx",
    "data_api": "openbb_platform/providers/fmp/openbb_fmp/models/unlisted_monitor.py",
}


def check_snapshot(tmp_path, edits, source=""):
    roots, changes = {}, {}
    config = load_inventory(ROOT)
    # These synthetic manifests exercise path ownership and size against the
    # reviewed fork head. The comparison base can predate that review.
    reviewed = {entry["repository"]: entry["revision"] for entry in config["exceptions"]}
    for repo in config["repositories"]:
        key = repo["id"]
        root = roots[key] = tmp_path / key
        root.mkdir(parents=True)
        # The checker requires every explicitly mapped path to exist, even in
        # forks whose manifests contain only one change.
        for owner in repo["owners"]:
            for name in owner["files"]:
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.touch()
        entries = []
        if key in edits:
            target = root / edits[key]
            target.parent.mkdir(parents=True, exist_ok=True)
            entries.append({"status": "M" if target.exists() else "A", "path": edits[key]})
            target.write_text(source, encoding="utf-8")
        if repo["mode"] == "changed":
            changes[key] = {
                "repository": repo["repository"], "base": repo["revision"],
                "head": reviewed.get(key, repo["revision"]), "changes": entries,
            }
    return inventory(ROOT, repository_roots=roots, changes=changes)



def test_unlisted_changes_block_all_three_inventories(tmp_path):
    report = check_snapshot(tmp_path, UNLISTED)
    assert report["coverage"]["combined_acceptance"] == "unverified"
    assert sorted(report["errors"]) == sorted(
        f"{repo}:{path}: unmapped or ambiguous production file; ownership review required"
        for repo, path in UNLISTED.items()
    )


def test_whole_file_limits_block_acceptance(tmp_path):
    path = "pipeline/qopenbb_ci/compose_checks.py"
    at_limit = "def monitor():\n" + "    pass\n" * 50 + "pass\n" * 249 + "#\n" * 100
    clean = check_snapshot(tmp_path / "limit", {"qopenbb": path}, at_limit)
    assert clean["coverage"]["combined_acceptance"] == "passed"

    source = at_limit.replace("def monitor():\n", "def monitor():\n    pass\n")
    report = check_snapshot(tmp_path, {"qopenbb": path}, source)
    assert not report["errors"]
    assert report["coverage"]["combined_acceptance"] == "failed"
    assert {(item["path"], item["metric"]) for item in report["violations"]} == {
        (path, "physical"), (path, "logical"), (path, "function")
    }


def test_monitor_bundle_is_generated_but_its_contract_and_generator_are_measured():
    from tools.quality.scope import exclusion, owned

    repo = next(r for r in load_inventory(ROOT)["repositories"] if r["id"] == "qopenbb")
    generator = "pipeline/qopenbb_ci/monitor_documents.py"
    for path in (generator, "services/data-api/qopenbb_data/modeling/monitor/contracts.py"):
        assert not exclusion(repo, path)
        assert owned(repo, path) == "market-monitor"
    generated = exclusion(repo, "contracts/consumers/monitor-v1.json")
    assert generated and generated["source"] == generator


def test_calendar_rules_are_maintained_inputs():
    from tools.quality.scope import exclusion, owned

    repo = next(r for r in load_inventory(ROOT)["repositories"] if r["id"] == "qopenbb")
    path = "services/data-api/qopenbb_data/modeling/monitor/calendars.json"
    assert not exclusion(repo, path)
    assert owned(repo, path) == "market-monitor"


def test_workspace_owns_monitor_state_but_excludes_test_fixtures():
    from tools.quality.scope import exclusion, owned

    repo = next(r for r in load_inventory(ROOT)["repositories"] if r["id"] == "workspace")
    path = "terminalpro/src/lib/monitor/state.ts"
    assert not exclusion(repo, path)
    assert owned(repo, path) == "market-monitor"
    assert exclusion(repo, "terminalpro/tests/unit/monitor/state.test.ts")


def test_independent_monitor_checks_share_the_same_limits():
    from tools.quality.scope import exclusion, owned

    repo = next(r for r in load_inventory(ROOT)["repositories"] if r["id"] == "qopenbb")
    for module in ("monitor", "monitor_dates"):
        path = f"services/data-api/qopenbb_data/modeling/verification/{module}.py"
        assert not exclusion(repo, path)
        assert owned(repo, path) == "market-monitor"


def test_private_monitor_routes_have_one_owner():
    from tools.quality.scope import owned

    repo = next(r for r in load_inventory(ROOT)["repositories"] if r["id"] == "qopenbb")
    assert owned(repo, "services/data-api/qopenbb_data/modeling/service/monitor_http.py") == "market-monitor"


def test_monitor_template_generator_is_measured():
    from tools.quality.scope import exclusion, owned

    repo = next(r for r in load_inventory(ROOT)["repositories"] if r["id"] == "qopenbb")
    path = "pipeline/qopenbb_ci/catalog_monitor.py"
    assert not exclusion(repo, path)
    assert owned(repo, path) == "market-monitor"


def test_workspace_measures_monitor_layout_styles_and_controls():
    from tools.quality.scope import exclusion, owned

    repo = next(r for r in load_inventory(ROOT)["repositories"] if r["id"] == "workspace")
    for filename in ("Surface.tsx", "surface.css", "keys.ts"):
        path = f"terminalpro/src/components/Widgets/Monitor/{filename}"
        assert not exclusion(repo, path)
        assert owned(repo, path) == "market-monitor"


def test_monitor_setup_is_a_measured_production_input():
    from tools.quality.scope import exclusion, owned

    repo = next(r for r in load_inventory(ROOT)["repositories"] if r["id"] == "qopenbb")
    path = "deploy/setup/provision_monitor.py"
    assert not exclusion(repo, path)
    assert owned(repo, path) == "market-monitor"
