"""Verify that the portable offline command dispatches the registered exploration checks."""

import json
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WORKSPACE = Path("vendor/workspace/terminalpro")


@pytest.mark.skipif(os.name != "posix", reason="The portable entry point runs under sh")
def test_portable_check_includes_exploration_regressions(tmp_path):
    pipeline = tmp_path / "pipeline"
    pipeline.mkdir()
    shutil.copyfile(ROOT / "pipeline/ci.sh", pipeline / "ci.sh")
    workspace = tmp_path / WORKSPACE
    workspace.mkdir(parents=True)
    for path in (Path("tests"), Path("verification"), WORKSPACE / "tests"):
        (tmp_path / path).symlink_to(ROOT / path, target_is_directory=True)

    subprocess.run(["git", "init", "-q", tmp_path], check=True)
    subprocess.run(["git", "-c", "user.name=CI", "-c", "user.email=ci@example.invalid",
                    "commit", "-qm", "candidate", "--allow-empty"], cwd=tmp_path, check=True)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=tmp_path, text=True).strip()
    calls = tmp_path / "commands.jsonl"
    for program in ("bin/node", "pipeline/.venv/bin/python", WORKSPACE / "node_modules/.bin/vitest"):
        binary = tmp_path / program
        binary.parent.mkdir(parents=True, exist_ok=True)
        binary.write_text(
            f"#!{sys.executable}\nimport json, os, sys\n"
            f"if 'pytest' in sys.argv:\n"
            f"    with open({str(tmp_path / 'compat.json')!r}, 'w') as stream:\n"
            "        json.dump([os.environ['QOPENBB_MODEL_COMPAT_BUNDLE'], "
            "os.environ['QOPENBB_MODEL_COMPAT_CONSUMER']], stream)\n"
            f"with open({str(calls)!r}, 'a') as log: print(json.dumps(sys.argv), file=log)\n"
        )
        binary.chmod(0o700)
    subprocess.run(["sh", pipeline / "ci.sh", "check"], cwd=tmp_path, check=True,
                   env={**os.environ, "PATH": f"{tmp_path}/bin:{os.defpath}"})
    commands = [json.loads(line) for line in calls.read_text().splitlines()]
    node, = [args for args in commands if "--test" in args]
    evidence = ROOT / "verification/market-monitor"
    assert {str(p.relative_to(ROOT)) for p in evidence.glob("*.test.mjs")} <= set(node)
    assert "verification/market-monitor/catalog.test.mjs" in node
    python, = [args for args in commands if "pytest" in args]
    bundle, = [args for args in commands if "qopenbb_ci.modeling_bundle" in args]
    assert bundle[bundle.index("--revision") + 1] == revision
    selected = json.loads((tmp_path / "compat.json").read_text())
    assert selected == [bundle[bundle.index(flag) + 1] for flag in ("--output", "--consumer")]
    assert not Path(selected[0]).parent.exists()
    assert commands.index(bundle) < commands.index(python)
    assert python[python.index("-m", python.index("pytest")) + 1] == "not live"
    assert {
        "tests/monitor", "tests/contracts/test_monitor.py", "tests/contracts/test_monitor_catalog.py",
        "tests/quality/test_exploration_inventory.py", "tests/delivery/test_exploration.py",
        "tests/delivery/test_exploration_local.py", "tests/delivery/test_monitor_receipts.py",
        "tests/delivery/test_exploration_ci.py",
        "tests/delivery/test_exploration_candidate.py", "tests/delivery/test_exploration_release.py",
    } <= set(python)

    vitest, = [args for args in commands if Path(args[0]).name == "vitest"]
    assert "--maxWorkers=1" in vitest
    selections = [arg for arg in vitest if arg.startswith("tests/")]
    capabilities = tomllib.loads((ROOT / ".kiro/breadth.toml").read_text())["capabilities"]
    for cap in capabilities:
        if cap["id"].startswith("market-monitor-exploration-"):
            for path in map(Path, cap["test_paths"]):
                if path.is_relative_to(WORKSPACE / "tests/unit"):
                    relative = path.relative_to(WORKSPACE)
                    assert any(relative.is_relative_to(item) for item in selections), str(relative)
