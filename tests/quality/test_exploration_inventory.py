"""Verify exploration ownership and combined size checks for the pinned inventories."""

import pytest
from test_monitor_inventory import check_snapshot

from tools.quality.complexity import ROOT, inventory
from tools.quality.scope import exclusion, load_inventory, owned

EXPLORATION = {
    "qopenbb": {
        "verification/market-monitor/dev-local.py",
    },
    "workspace": {
        "backend-api/backend/api/monitor_session.py",
        "terminalpro/src/components/General/Table/Chart/Explore.tsx",
        "terminalpro/src/components/General/Table/Chart/ExploreTable.tsx",
        "terminalpro/src/components/General/Table/Chart/explore.css",
        "terminalpro/src/components/General/Table/Chart/exploreProjection.ts",
        "terminalpro/src/components/General/Table/nativeTableRows.ts",
        "terminalpro/src/components/Widgets/CompanyResearch/PeerObservationDetail.tsx",
        "terminalpro/src/components/Widgets/EventsDocuments/earningsPresentation.ts",
        "terminalpro/src/components/Widgets/CompanyResearch/peerOrigin.ts",
        "terminalpro/src/components/Widgets/EventsDocuments/releaseIdentity.ts",
        "terminalpro/src/components/General/Table/nativeEdition.ts",
        "terminalpro/src/components/General/Table/Chart/SpecialistEntry.tsx",
        "terminalpro/src/components/General/Table/TableExploration.tsx",
        "terminalpro/src/lib/exploration/specialist.ts",
        "terminalpro/src/components/General/Table/Chart/ExploreExport.tsx",
        "terminalpro/src/components/dashboardGridLayout.ts",
        "terminalpro/src/lib/exploration/usePersonalReplay.ts",
        "terminalpro/src/components/General/Table/fredExploration.ts",
        "terminalpro/src/api/api.ts",
        "terminalpro/src/lib/exploration/personalFolders.ts",
        "terminalpro/src/components/General/Table/Chart/ExploreCopy.tsx",
        "terminalpro/src/components/General/Table/Chart/ExploreEntry.tsx",
        "terminalpro/src/components/General/Table/Chart/ExplorePersonal.tsx",
        "terminalpro/src/lib/exploration/personal.ts",
        "terminalpro/src/lib/exploration/recipeFields.ts",
        "terminalpro/src/components/General/Table/Chart/ExploreResearch.tsx",
        "terminalpro/src/components/General/Table/Chart/ExploreResearchWidget.tsx",
        "terminalpro/src/components/General/Table/Chart/useExploreAccess.ts",
        "terminalpro/src/lib/exploration/research.ts",
        "terminalpro/src/components/General/Table/Chart/exploreComparisonMarks.ts",
        "terminalpro/src/components/General/Table/Chart/exploreComparisonOptions.ts",
        "terminalpro/src/components/General/Table/Chart/exploreComparison.ts",
        "terminalpro/src/components/General/Table/Chart/echarts/linkedKeyboardCursor.ts",
        "terminalpro/src/components/General/Table/Chart/exploreKeyboardPlan.ts",
        "terminalpro/src/components/General/Table/Chart/ExploreControls.tsx",
        "terminalpro/src/components/General/Table/Chart/ExplorePanels.tsx",
        "terminalpro/src/components/General/Table/Chart/ExploreSources.tsx",
        "terminalpro/src/components/General/Table/Chart/echarts/navigatorCommand.ts",
        "terminalpro/src/components/General/Table/Chart/ExploreChartHost.tsx",
        "terminalpro/src/components/General/Table/Chart/ExploreInspector.tsx",
        "terminalpro/src/components/General/Table/Chart/ExploreLinks.ts",
        "terminalpro/src/components/General/Table/Chart/exploreMarks.ts",
        "terminalpro/src/lib/exploration/alignment.ts",
        "terminalpro/src/lib/exploration/exportRows.ts",
        "terminalpro/src/lib/exploration/recipe.ts",
        "terminalpro/src/lib/exploration/selection.ts",
    },
}


@pytest.mark.parametrize(
    "repo_id,path",
    [
        (repo_id, path)
        for repo_id, paths in EXPLORATION.items()
        for path in sorted(paths)
    ],
)
def test_exploration_production_paths_have_one_owner(repo_id, path):
    repo = next(
        repo for repo in load_inventory(ROOT)["repositories"] if repo["id"] == repo_id
    )
    assert not exclusion(repo, path)
    assert owned(repo, path) == "market-monitor-exploration"


def test_exploration_changes_pass_at_limits_and_fail_above(tmp_path):
    path = "verification/market-monitor/dev-local.py"
    at_limit = "def launch():\n" + "    pass\n" * 50 + "pass\n" * 249 + "#\n" * 100
    clean = check_snapshot(tmp_path / "clean", {"qopenbb": path}, at_limit)
    assert clean["limits"] == {"physical": 400, "logical": 300, "function": 50}
    assert clean["coverage"]["combined_acceptance"] == "passed"

    above_limit = at_limit.replace("def launch():\n", "def launch():\n    pass\n")
    oversized = check_snapshot(tmp_path / "oversized", {"qopenbb": path}, above_limit)
    assert not oversized["errors"]
    assert oversized["coverage"]["combined_acceptance"] == "failed"
    assert {
        (item["path"], item["metric"], item["actual"])
        for item in oversized["violations"]
    } == {(path, "physical", 401), (path, "logical", 301), (path, "function", 51)}


def test_exploration_style_is_measured_for_fork_changes(tmp_path):
    path = "terminalpro/src/components/General/Table/Chart/explore.css"
    report = check_snapshot(tmp_path, {"workspace": path}, "/* style */\n" * 401)
    assert not report["errors"]
    assert report["coverage"]["combined_acceptance"] == "failed"
    assert [
        (item["path"], item["metric"], item["actual"]) for item in report["violations"]
    ] == [(path, "physical", 401)]


def test_unlisted_exploration_file_blocks_acceptance(tmp_path):
    path = "terminalpro/src/components/General/Table/Chart/unlistedExploration.ts"
    report = check_snapshot(tmp_path, {"workspace": path}, "const value = 1;\n")
    assert report["coverage"]["combined_acceptance"] == "unverified"
    assert report["errors"] == [
        f"workspace:{path}: unmapped or ambiguous production file; ownership review required"
    ]


@pytest.mark.parametrize("missing", ["workspace", "data_api"])
def test_missing_fork_manifest_blocks_acceptance(tmp_path, missing):
    roots = {}
    changes = {}
    for repo in load_inventory(ROOT)["repositories"]:
        repo_id = repo["id"]
        root = roots[repo_id] = tmp_path / repo_id
        root.mkdir()
        for owner in repo["owners"]:
            for path in owner["files"]:
                target = root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.touch()
        if repo["mode"] == "changed" and repo_id != missing:
            changes[repo_id] = {
                "repository": repo["repository"],
                "base": repo["revision"],
                "head": repo["revision"],
                "changes": [],
            }

    report = inventory(ROOT, repository_roots=roots, changes=changes)
    assert report["coverage"]["combined_acceptance"] == "unverified"
    assert (
        f"{missing}: explicit changed-file manifest or base/head required"
        in report["errors"]
    )
