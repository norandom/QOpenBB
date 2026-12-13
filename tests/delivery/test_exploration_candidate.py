"""Verify that the offline check rejects inconsistent rollout evidence."""

import json
from importlib import import_module
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def verifier(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "verification/market-monitor"))
    return import_module("exploration_candidate")


def image_ids(workspace, data_api, modeling):
    return {
        key: "sha256:" + digit * 64
        for key, digit in (("workspace", workspace), ("data-api", data_api), ("modeling", modeling))
    }


@pytest.fixture
def receipt(verifier):
    previous = image_ids("a", "b", "c")
    mixed = image_ids("a", "e", "f")
    candidate = image_ids("d", "e", "f")
    return {
        "schema": 1,
        "revision": "1" * 40,
        "pins": {"workspace": "2" * 40, "data_api": "3" * 40},
        "images": candidate,
        "previousImages": previous,
        "phases": [
            {"phase": phase, "images": images.copy()}
            for phase, images in (
                ("previous", previous), ("reader-first", mixed), ("candidate", candidate),
                ("rollback-issuer", mixed), ("rollback-reader", previous),
                ("restore-reader", mixed), ("restore-candidate", candidate),
            )
        ],
        "catalog": verifier.expected_catalog(),
        "acquisitions": {
            "source": "upstream",
            "provider": "fred",
            "legacy": {"phase": "rollback-issuer", "reads": [1, 1]},
            "candidate": {"phase": "restore-candidate", "reads": [1, 0]},
        },
    }


def test_validate_complete_receipt(verifier, receipt):
    verifier.validate(receipt, revision=receipt["revision"], pins=receipt["pins"])
    assert len(receipt["catalog"]) == 7
    assert sum(len(report["bindings"]) for report in receipt["catalog"]) == 66


@pytest.mark.parametrize(
    "path,value,check",
    [
        (("schema",), True, "receipt schema"),
        (("revision",), "1" * 7, "root revision"),
        (("pins", "data_api"), "branch", "fork pins"),
        (("images", "modeling"), "modeling:latest", "candidate image IDs"),
        (("previousImages", "workspace"), "sha256:" + "d" * 64, "reader and issuer image changes"),
        (("phases", 1, "images", "workspace"), "sha256:" + "d" * 64, "reader-first images"),
        (("phases", 3, "images", "modeling"), "sha256:" + "c" * 64, "rollback-issuer images"),
        (("phases", 4, "phase"), "restore-reader", "phase order"),
        (("phases", 6, "images", "data-api"), "sha256:" + "b" * 64, "restore-candidate images"),
        (("catalog", 0, "bindings"), [], "installed catalog bindings"),
        (("catalog", 0, "bindings", 0, "family"), "line", "installed catalog bindings"),
        (("acquisitions", "source"), "browser", "acquisition counter"),
        (("acquisitions", "legacy", "reads"), [1, 0], "legacy session acquisitions"),
        (("acquisitions", "legacy", "reads"), [1, True], "legacy session acquisitions"),
        (("acquisitions", "legacy", "phase"), "previous", "legacy session acquisitions"),
        (("acquisitions", "candidate", "reads"), [0, 0], "candidate session acquisitions"),
        (("acquisitions", "candidate", "reads"), [1, 1], "candidate session acquisitions"),
        (("acquisitions", "candidate", "authorization"), "private-value", "candidate session acquisitions"),
    ],
)
def test_reject_inconsistent_receipt(verifier, receipt, path, value, check):
    item = receipt
    for key in path[:-1]:
        item = item[key]
    item[path[-1]] = value
    with pytest.raises(ValueError, match=check):
        verifier.validate(receipt)


def test_compare_expected_root_revision_and_fork_pins(verifier, receipt):
    with pytest.raises(ValueError, match="root revision mismatch"):
        verifier.validate(receipt, revision="4" * 40)
    with pytest.raises(ValueError, match="fork pin mismatch"):
        verifier.validate(receipt, pins={**receipt["pins"], "workspace": "4" * 40})


def test_cli_checks_committed_revision_and_current_pins(verifier, receipt, tmp_path, capsys):
    lock = json.loads((ROOT / "sources.lock.json").read_bytes())
    receipt["pins"] = {key: lock[key]["revision"] for key in receipt["pins"]}
    path = tmp_path / "receipt.json"
    path.write_text(json.dumps(receipt), encoding="utf-8")
    assert verifier.main([str(path), "--revision", receipt["revision"]]) == 0
    assert verifier.main([str(path), "--revision", "9" * 40]) == 1
    assert "root revision mismatch" in capsys.readouterr().err
    receipt["pins"]["workspace"] = "9" * 40
    path.write_text(json.dumps(receipt), encoding="utf-8")
    assert verifier.main([str(path), "--revision", receipt["revision"]]) == 1
    assert "fork pin mismatch" in capsys.readouterr().err


def test_cli_rejects_duplicate_fields_without_echoing_input(verifier, receipt, tmp_path, capsys):
    path = tmp_path / "receipt.json"
    path.write_text('{"private-value":1,"private-value":2,' + json.dumps(receipt)[1:], encoding="utf-8")
    assert verifier.main([str(path)]) == 1
    error = capsys.readouterr().err
    assert "duplicate JSON field" in error
    assert "private-value" not in error
