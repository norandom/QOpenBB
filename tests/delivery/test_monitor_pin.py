"""Verify the acquired Workspace before staging the native monitor."""

import json
from pathlib import Path

import pytest
from qopenbb_ci.sources import identity

ROOT = Path(__file__).resolve().parents[2]


def test_monitor_workspace_is_the_clean_locked_checkout():
    entry = json.loads((ROOT / "sources.lock.json").read_bytes())["workspace"]
    checkout = ROOT / entry["local_checkout"]
    inventory = json.loads((ROOT / ".kiro/complexity/workspace.json").read_bytes())
    assert identity(checkout, entry)["revision"] == inventory["revision"]
    assert (checkout / "terminalpro/src/components/Widgets/Monitor/Live.tsx").is_file()
    with pytest.raises(ValueError, match="HEAD differs"):
        identity(checkout, {**entry, "revision": "0" * 40})


def test_all_monitor_modules_enter_the_portable_fork_audit():
    inventory = json.loads((ROOT / ".kiro/complexity/workspace.json").read_bytes())
    workspace = ROOT / inventory["root"]
    measured = {name for owner in inventory["owners"] for name in owner["files"]}
    for directory in ("lib/monitor", "components/Widgets/Monitor"):
        modules = (workspace / "terminalpro/src" / directory).glob("*")
        assert {file.relative_to(workspace).as_posix() for file in modules if file.is_file()} <= measured
