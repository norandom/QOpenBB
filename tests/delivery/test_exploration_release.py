"""Offline regression checks for the signed candidate release evidence."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CHECK = ROOT / "verification/market-monitor/exploration_release.py"
RECEIPT = ROOT / "docs/reference/market-monitor-exploration-release.json"


def run_check(path):
    return subprocess.run([sys.executable, CHECK, path], capture_output=True, text=True)


def test_installed_release():
    result = run_check(RECEIPT)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(("path", "replacement"), [
    (("revision",), "0" * 40),
    (("pins", "workspace"), "a" * 40),
    (("images", "modeling"), "sha256:" + "f" * 64),
    (("cutoff",), "2026-12-12T00:00:00Z"),
    (("guide_sha256",), "0" * 64),
    (("method_version",), "v2"),
    (("navigation", "eligibleOnly", "counts", "fred"), 1),
    (("receipt86", "paths", 0, "implicitWrites"), False),
    (("trial85", "macro", "eligible"), 0),
    (("damage85", "revision"), "a" * 64),
    (("trial87", "nativeTopicCoverage", "macro"), "accepted"),
    (("controlled87", "liveCompany", "secret"), "sensitive-test-marker"),
    (("trial89-reopen", "freshSession"), False),
    (("trial810", "sourceTableFallback"), "live"),
    (("trialnav", "sidebarCycles"), []),
    (("liveRedistribution",), "allowed"),
    (("controlledExport", "damaged"), False),
    (("publication",), "published"),
])
def test_changed_release_is_rejected(tmp_path, path, replacement):
    receipt = json.loads(RECEIPT.read_bytes())
    node = receipt
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = replacement
    changed = tmp_path / "receipt.json"
    changed.write_text(json.dumps(receipt))
    result = run_check(changed)
    assert result.returncode == 1
    assert "sensitive-test-marker" not in result.stderr


@pytest.mark.parametrize("section", [
    "receipt86", "trial88-starter", "trial88-fred", "trial88-gallery",
    "trial89-annual", "trial89-peer", "trial89-events",
])
def test_missing_app_journey(tmp_path, section):
    receipt = json.loads(RECEIPT.read_bytes())
    del receipt[section]
    changed = tmp_path / "receipt.json"
    changed.write_text(json.dumps(receipt))
    assert run_check(changed).returncode == 1
