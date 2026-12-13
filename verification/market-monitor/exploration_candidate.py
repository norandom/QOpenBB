"""Check the redacted candidate receipt against its image sequence and catalog."""

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SERVICES = ("workspace", "data-api", "modeling")
FORKS = ("workspace", "data_api")
REVISION = re.compile("[a-f0-9]{40}")
IMAGE = re.compile("sha256:[a-f0-9]{64}")
NATIVE_WIDGETS = {"company_research", "events_documents_story", "qopenbb_market_monitor"}


class InvalidReceipt(ValueError):
    """Report a fixed check name without exposing receipt values."""


def require(condition, check):
    if not condition:
        raise InvalidReceipt(check)


def unique_fields(pairs):
    value = dict(pairs)
    require(len(value) == len(pairs), "duplicate JSON field")
    return value


def read_json(path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique_fields)


def exact_fields(value, *keys):
    return isinstance(value, dict) and value.keys() == set(keys)


def identities(value, keys, pattern):
    return exact_fields(value, *keys) and all(
        isinstance(identity, str) and pattern.fullmatch(identity) for identity in value.values()
    )


def expected_catalog():
    # Compare only the public fields emitted by catalog.mjs checkInstalled.
    apps = read_json(ROOT / "contracts/apps.json")
    apps += read_json(ROOT / "contracts/gallery/catalog.json")["apps"]
    reports = []
    for app in apps:
        bindings = []
        for tab in app["tabs"].values():
            for item in tab["layout"]:
                widget = item["i"]
                view = item.get("state", {}).get("chartView")
                if widget in NATIVE_WIDGETS or view is not None:
                    bindings.append({"tab": tab["id"], "widget": widget, "family": (view or {}).get("chartType")})
        reports.append({"app": app["name"], "bindings": bindings})
    reports.append({
        "app": "Annual Review",
        "bindings": [{"tab": "Review", "widget": "issuer_annual_review", "family": None}],
    })
    return reports


def check_phases(phases, previous, candidate):
    mixed = {**candidate, "workspace": previous["workspace"]}
    order = (
        ("previous", previous), ("reader-first", mixed), ("candidate", candidate),
        ("rollback-issuer", mixed), ("rollback-reader", previous),
        ("restore-reader", mixed), ("restore-candidate", candidate),
    )
    require(isinstance(phases, list) and len(phases) == len(order), "phase count")
    for entry, (phase, images) in zip(phases, order, strict=True):
        require(exact_fields(entry, "phase", "images") and entry["phase"] == phase, "phase order")
        require(entry["images"] == images, f"{phase} images")


def session_reads(value, phases, check):
    require(exact_fields(value, "phase", "reads") and value["phase"] in phases, check)
    reads = value["reads"]
    require(
        isinstance(reads, list) and len(reads) >= 2
        and all(type(count) is int and 0 <= count < 2**53 for count in reads),
        check,
    )
    return reads


def check_acquisitions(value):
    require(
        exact_fields(value, "source", "provider", "legacy", "candidate")
        and value["source"] in ("upstream", "controlled") and value["provider"] in ("fred", "fmp"),
        "acquisition counter",
    )
    # Deltas cover repeated reads of the same eligible query within each signed session.
    legacy = "legacy session acquisitions"
    uncached = session_reads(value["legacy"], ("reader-first", "rollback-issuer"), legacy)
    require(all(uncached), legacy)
    candidate = "candidate session acquisitions"
    cold, *warm = session_reads(value["candidate"], ("candidate", "restore-candidate"), candidate)
    require(cold > 0 and not any(warm), candidate)


def validate(value, *, revision=None, pins=None):
    require(
        exact_fields(value, "schema", "revision", "pins", "images", "previousImages", "phases", "catalog", "acquisitions")
        and type(value["schema"]) is int and value["schema"] == 1,
        "receipt schema",
    )
    root_revision = value["revision"]
    require(isinstance(root_revision, str) and REVISION.fullmatch(root_revision), "root revision")
    require(revision is None or root_revision == revision, "root revision mismatch")
    require(identities(value["pins"], FORKS, REVISION), "fork pins")
    require(pins is None or value["pins"] == pins, "fork pin mismatch")

    previous, candidate = value["previousImages"], value["images"]
    require(identities(previous, SERVICES, IMAGE), "previous image IDs")
    require(identities(candidate, SERVICES, IMAGE), "candidate image IDs")
    by_service = [{previous[service], candidate[service]} for service in SERVICES]
    require(len(set.union(*by_service)) == sum(map(len, by_service)), "image assigned to multiple services")
    require(len(by_service[0]) == len(by_service[2]) == 2, "reader and issuer image changes")
    check_phases(value["phases"], previous, candidate)
    require(value["catalog"] == expected_catalog(), "installed catalog bindings")
    check_acquisitions(value["acquisitions"])


def main(args=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--revision", help="expected full build commit, with fork pins checked against sources.lock.json")
    options = parser.parse_args(args)
    try:
        pins = None
        if options.revision is not None:
            require(REVISION.fullmatch(options.revision), "expected root revision")
            lock = read_json(ROOT / "sources.lock.json")
            pins = {fork: lock[fork]["revision"] for fork in FORKS}
        validate(read_json(options.receipt), revision=options.revision, pins=pins)
    except InvalidReceipt as error:
        print(f"Exploration candidate receipt failed at {error}", file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError, TypeError):
        print("Exploration candidate receipt could not be read with its reference inputs", file=sys.stderr)
        return 1
    print("Exploration candidate receipt validated")
    return 0


if __name__ == "__main__":
    sys.exit(main())
