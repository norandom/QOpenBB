"""Generate or check the local monitor consumer bundle against reviewed method bytes."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from pydantic.json_schema import models_json_schema
from qopenbb_data.modeling.monitor import contracts as api
from qopenbb_data.modeling.monitor.evidence import Display

ROOT = Path(__file__).resolve().parents[2]
DOCUMENT = ROOT / "contracts/consumers/monitor-v1.json"
GUIDE = ROOT / "docs/market-monitor-methods.md"
MODELS = (
    api.SavedMonitor,
    api.Intent,
    Display,
    api.Capabilities,
    api.Query,
    api.Candidates,
    api.Request,
    api.Snapshot,
    api.Export,
    api.ExportRows,
    api.ExportFailure,
)


def canonical(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode()


def render(guide: bytes) -> bytes:
    digest = sha256(guide).hexdigest()
    if digest != api.GUIDE_SHA256:
        raise ValueError("monitor guide differs from the reviewed SHA-256")
    _, schemas = models_json_schema([(model, "validation") for model in MODELS])
    schemas["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    return (
        canonical(
            {
                "schema_version": "monitor-v1",
                "guide": guide.decode(),
                "guide_sha256": digest,
                "schemas": schemas,
                "schemas_sha256": sha256(canonical(schemas)).hexdigest(),
            }
        )
        + b"\n"
    )


def publish(guide: bytes, output: Path, *, write: bool) -> bool:
    document = render(guide)
    if write:
        output.write_bytes(document)
    return output.is_file() and output.read_bytes() == document


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    if not publish(GUIDE.read_bytes(), DOCUMENT, write=parser.parse_args().write):
        parser.error("monitor-v1 consumer document missing or stale")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
