"""Confirm the journey implementation is measured alongside its shared Workspace hosts."""

from pathlib import Path

import pytest

from tools.quality.complexity import ROOT
from tools.quality.scope import exclusion, load_inventory, owned


@pytest.mark.parametrize(
    "relative_path",
    [
        "lib/exploration/journey/types.ts",
        "lib/exploration/journey/transfer.ts",
        "lib/exploration/journey/mappings.ts",
        "lib/exploration/journey/history.ts",
        "lib/exploration/journey/follow.ts",
        "lib/exploration/journey/evidence.ts",
        "lib/exploration/journey/recipe.ts",
        "components/General/Table/Chart/JourneyHost.tsx",
        "components/General/Table/Chart/JourneyMenu.tsx",
        "components/General/Table/Chart/JourneyDestination.tsx",
    ],
)
def test_journey_production_path_has_one_owner(relative_path):
    repo = next(repo for repo in load_inventory(ROOT)["repositories"] if repo["id"] == "workspace")
    path = (Path("terminalpro/src") / relative_path).as_posix()
    assert not exclusion(repo, path)
    assert owned(repo, path) == "analyst-exploration-journeys"
