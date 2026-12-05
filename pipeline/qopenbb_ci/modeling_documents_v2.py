"""Write or verify the v2 modeling contract bundle and its consumer mapping.

Usage: `python -m qopenbb_ci.modeling_documents_v2 write|check --output DIRECTORY`.

The bundle in `contracts/modeling/v2/` holds the documents of the read-only
`/modeling/v2` mount (OpenAPI, the v2 method listing and the response schemas), a
manifest of their SHA-256 digests and the consumer mapping that the Workspace
equity analysis App reads. JSON is sorted, compact UTF-8 with a trailing LF, as in
v1, so bytes are stable across runs and machines.

Unlike v1, the manifest carries no source revision. The v1 pin lets another
repository replay the v1 export from a named commit; nothing replays v2, and v2
documents change whenever a task adds a method or a route. The bundle is proven
instead by regenerating it from the code of the same tree: `check` fails on any
missing, differing or unexpected file, and `write` makes the directory equal to
the generated bundle in one step. Generate from a clean clone of the commit to be
adopted, so that uncommitted work of other tasks cannot enter the documents.

The consumer mapping pins the manifest digest and binds each operation the App may
call to its method, path, identity and response schema. It lies outside the
manifest, as the v1 `provider.lock.json` does, because it pins the manifest.
"""

import argparse
import hashlib
import os
import stat
import sys
import tempfile
from pathlib import Path

from qopenbb_data.modeling.service.issuer_bootstrap import installed_issuer_methods
from qopenbb_data.modeling.service.v2_discovery import v2_method_listing

from .modeling_bundle import REPOSITORY, _json_bytes
from .modeling_documents_v2_schemas import BASE_PATH, ROUTES, contract_families, openapi, standalone_schemas

BUNDLE = "contracts/modeling/v2"
MANIFEST = "manifest.json"
MAPPING = "consumer-mapping.json"
CONSUMER_ID = "workspace.equity-analysis"
# The Workspace bridge forwards the v1 signed assertion type; v2 verifies it unchanged.
IDENTITY = "qfm-identity"


def documents() -> dict[str, dict | list]:
    """Return fresh, deterministic payload documents keyed by bundle-root filename."""
    schemas = standalone_schemas()
    return {
        "openapi.json": openapi(schemas),
        **{f"{name}.schema.json": schema for name, schema in schemas.items()},
        "descriptors.json": v2_method_listing(installed_issuer_methods()[0]),
    }


def _manifest(payloads: dict[str, bytes]) -> dict:
    return {
        "format_version": 1,
        "hash_algorithm": "sha256",
        "repository": REPOSITORY,
        "api_version": "v2",
        "base_path": BASE_PATH,
        "contract_families": contract_families(),
        "files": {name: hashlib.sha256(data).hexdigest() for name, data in payloads.items()},
    }


def _mapping(manifest: bytes) -> dict:
    return {
        "mapping_version": 1,
        "consumer_id": CONSUMER_ID,
        "provider_api_version": "v2",
        "repository": REPOSITORY.removeprefix("https://github.com/").removesuffix(".git"),
        "bundle": BUNDLE,
        "manifest_sha256": hashlib.sha256(manifest).hexdigest(),
        "error_schema": "safe-error.schema.json",
        "operations": [
            {
                "id": route.operation_id,
                "method": "GET",
                "base_path": BASE_PATH,
                "path": route.path,
                "identity": IDENTITY,
                "path_parameters": [
                    {"parameter": name, "type": "string", "required": True, "semantic_id": semantic}
                    for name, semantic in route.path_parameters
                ],
                "response_schema": f"{route.schema}.schema.json",
            }
            for route in ROUTES
        ],
    }


def bundle() -> dict[str, bytes]:
    """Return every file of the bundle directory as exact bytes, sorted by name."""
    payloads = {name: _json_bytes(document) for name, document in sorted(documents().items())}
    manifest = _json_bytes(_manifest(payloads))
    return dict(sorted({**payloads, MANIFEST: manifest, MAPPING: _json_bytes(_mapping(manifest))}.items()))


def _found(output: Path) -> dict[str, bytes]:
    if output.is_symlink() or output.is_junction() or (output.exists() and not output.is_dir()):
        raise ValueError(f"bundle output must be a directory: {output}")
    found = {}
    for entry in sorted(output.iterdir()) if output.exists() else ():
        # Only regular files belong here; anything else needs a person, not a rewrite.
        if not stat.S_ISREG(entry.lstat().st_mode):
            raise ValueError(f"unexpected bundle entry: {entry.name}")
        found[entry.name] = entry.read_bytes()
    return found


def _drift(found: dict[str, bytes], expected: dict[str, bytes]) -> list[str]:
    return sorted(
        [f"missing {name}" for name in expected.keys() - found.keys()]
        + [f"unexpected {name}" for name in found.keys() - expected.keys()]
        + [f"differs {name}" for name in expected.keys() & found.keys() if found[name] != expected[name]]
    )


def _write(output: Path, found: dict[str, bytes], expected: dict[str, bytes]) -> None:
    output.mkdir(parents=True, exist_ok=True)
    for name, data in expected.items():
        if found.get(name) != data:
            with tempfile.NamedTemporaryFile(dir=output, prefix=".v2-", delete=False) as staged:
                staged.write(data)
            os.chmod(staged.name, 0o644)
            # Replacing publishes complete bytes; a reader never sees a partial document.
            os.replace(staged.name, output / name)
            print(f"wrote {name}")
    for name in sorted(found.keys() - expected.keys()):
        (output / name).unlink()
        print(f"removed {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("write", "check"))
    parser.add_argument("--output", required=True, type=Path, help="Bundle directory")
    args = parser.parse_args(argv)
    try:
        output = args.output.absolute()
        expected = bundle()
        found = _found(output)
        if args.action == "write":
            _write(output, found, expected)
        elif drift := _drift(found, expected):
            raise ValueError("bundle differs from the generated documents: " + ", ".join(drift))
    except (ImportError, OSError, TypeError, ValueError) as error:
        print(f"modeling v2 bundle: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
