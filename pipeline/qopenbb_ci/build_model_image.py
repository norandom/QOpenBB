"""Export and load the independently locked Modeling runtime with the pinned Dagger tools."""

import argparse
import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path

from .container_command import resolve_executable
from .image_cli import build_environment, verify_engine
from .images import inspect_archive, load
from .runtime_inputs import RUNTIME_FILES, copy_inputs

ROOT = Path(__file__).resolve().parents[2]
_MONITOR = "contracts/consumers/monitor-v1.json"
_MONITOR_SHA256 = "7b72d0b60f08fc6a255e499763cf5813a2d1b693426b48f75361146dfbc7361d"
MODELING_FILES = frozenset(name for name in RUNTIME_FILES
                          if name.startswith("services/data-api/qopenbb_data/modeling/")) | {
    _MONITOR,
    "services/data-api/qopenbb_data/__init__.py", "services/modeling/pyproject.toml", "services/modeling/uv.lock",
}


def stage_modeling(root, stage):
    inputs = copy_inputs(root, stage, MODELING_FILES)
    if inputs[_MONITOR] != _MONITOR_SHA256:
        raise ValueError("monitor bundle differs from reviewed bytes")
    guide = (root / "docs/market-monitor-methods.md").read_bytes()
    if guide != json.loads((stage / _MONITOR).read_bytes())["guide"].encode():
        raise ValueError("monitor guide differs from staged bundle")
    return inputs


def build(output, cli, sdk_python, engine_container=None):
    tools = json.loads((ROOT / "pipeline/tools.lock.json").read_bytes())
    reference = tools["base_images"]["dagger_engine"]
    env = build_environment(engine_container, reference)
    with tempfile.TemporaryDirectory(prefix="qopenbb-modeling-build-") as home:
        env.update(HOME=home, USERPROFILE=home, DOCKER_CONFIG=home, XDG_CONFIG_HOME=home)
        version = subprocess.check_output([cli, "version"], env=env, text=True)
        if not re.match(r"^dagger v" + re.escape(tools["tools"]["dagger_cli"]["version"]) + r"\s", version):
            raise ValueError("Dagger CLI differs from the tools lock")
        sdk = subprocess.check_output([sdk_python, "-c",
                                      "import importlib.metadata; print(importlib.metadata.version('dagger-io'))"],
                                     env=env, text=True).strip()
        if sdk != tools["tools"]["dagger_python_sdk"]["version"]:
            raise ValueError("Dagger SDK differs from the tools lock")
        output.mkdir(parents=True, exist_ok=False)
        archive = output / "modeling.tar"
        stage = Path(home) / "stage"
        inputs = stage_modeling(ROOT, stage)
        base = tools["base_images"]["python"]
        manifest = {"base": base, "runtime_inputs": inputs}
        (stage / "inputs.json").write_text(json.dumps(manifest, sort_keys=True) + "\n")
        (output / "inputs.json").write_bytes((stage / "inputs.json").read_bytes())
        initial = verify_engine(reference, engine_container, env) if engine_container else None
        subprocess.run([cli, "run", "--", sdk_python, "-m", "qopenbb.modeling_export",
                        "--stage", stage, "--archive", archive], env=env, check=True)
        engine = verify_engine(reference, engine_container, env, initial["container_id"] if initial else None)
    observed = inspect_archive(archive)
    fingerprint = hashlib.sha256((json.dumps(inputs, sort_keys=True) + "\n").encode()).hexdigest()
    if observed["labels"].get("org.qopenbb.runtime-inputs.sha256") != fingerprint:
        raise ValueError("Modeling image input fingerprint differs from its staged sources")
    report = {**load(archive, observed), "engine": engine, "runtime_inputs_sha256": fingerprint,
              "runtime_lock_sha256": inputs["services/modeling/uv.lock"], "sdk_version": sdk}
    (output / "image.json").write_text(json.dumps(report, indent=2) + "\n")
    return report["loaded_image_id"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--dagger-cli", default="dagger")
    parser.add_argument("--engine-container", help="Existing owner-labeled, digest-pinned Dagger engine")
    parser.add_argument("--sdk-python", default=str(ROOT / ".dagger/.venv/bin/python"))
    args = parser.parse_args()
    print(build(args.output.resolve(), str(resolve_executable(args.dagger_cli)),
                str(resolve_executable(args.sdk_python, preserve_symlinks=True)), args.engine_container))


if __name__ == "__main__":
    main()
