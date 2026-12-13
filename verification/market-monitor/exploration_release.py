"""Reconcile the redacted, candidate-only exploration evidence offline."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

from exploration_candidate import FORKS, ROOT, InvalidReceipt, exact_fields, read_json, require
from exploration_candidate import validate as validate_candidate

REFERENCE = ROOT / "docs/reference"
RELEASE = REFERENCE / "market-monitor-exploration-release.json"
BUILD_IDENTITY_SHA256 = "134a71dc201a5f3f2cec9e12d51bd53faf05113d3117d23c7d00b47314098d37"
CUTOFF = "2026-12-11T00:00:00Z"

# Canonical content hashes of the individual redacted run outputs. Review each
# replacement at source before accepting a new candidate or additional claims.
RUN_DIGESTS = {
    "receipt86": "5ac69718b6bdf37fa3026d5055e5dce0984b42a2bcb9c27c9e0fed3b384af386",
    "trial85": "5daebce9dadb505fdd302892857b54a82ff3044acba73df12c92f6735c710404",
    "damage85": "b956576df1985c4eaf0276a4ef34fec8e18b5d1dbe6e0c8fbf7cdce261ac1ee0",
    "trial87": "8291dbd6fb4fc1bcc7dac46169e57278e1bae5f8bce2bc05d30239c453898fa5",
    "controlled87": "1e07916fa536a2d9919192d1f7314252379547e6a2982e8cbf3370dd28ad685a",
    "trial88-starter": "3ad8b301c7379708a6b41885de8f61008a77159f388e67ef3653cec912fb50f2",
    "trial88-fred": "bb4297c5338802a2f5c49d5a924b8c53b820986333af1d3f8588daac0ce08e00",
    "trial88-gallery": "d64f44288dede0787b841c602851456d3c27bd5b56a9322ff2fd74aba5cebe76",
    "trial89-annual": "1c7ee0f08ac9d4388b71ac703c601f43b8620a7b440c70f3e9661a84a2382174",
    "trial89-peer": "0823d8f09ccf8145128e4e558191b4f1a40febc948644d5caa5f050925e9ef0e",
    "trial89-events": "ef33d3b47f9a88e23761fd78a3dcec85dede07b5370dfefed7f22089a8e95a63",
    "trial89-reopen": "42549069c5e0509dd8e860d0ddb4e9a2c6cc3bc8f8db157a96115b7e4c9514ad",
    "trial810": "c84c95ffa510cec7e5fd1ae8e24da2a56e7fcd605e9e93c3a8698f81103611dd",
    "trialnav": "c4f81328c97970ad7efc4afa28d86947a1b5064b813ea6d6ec3431837865773e",
}


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def check_identity(value):
    candidate = read_json(REFERENCE / "market-monitor-exploration-candidate.json")
    lock = read_json(ROOT / "sources.lock.json")
    validate_candidate(candidate, pins={name: lock[name]["revision"] for name in FORKS})
    identity = {key: candidate[key] for key in ("revision", "images", "pins")}
    require(hashlib.sha256(canonical(identity)).hexdigest() == BUILD_IDENTITY_SHA256, "observed build")
    for key, expected in identity.items():
        require(value[key] == expected, key)
    require(candidate["acquisitions"]["source"] == "upstream", "candidate acquisition source")
    contract = read_json(ROOT / "contracts/consumers/monitor-v1.json")
    guide_digest = hashlib.sha256(contract["guide"].encode()).hexdigest()
    require(value["guide_sha256"] == contract["guide_sha256"] == guide_digest, "method guide digest")
    request = contract["schemas"]["$defs"]["Request"]["properties"]
    require(value["method_version"] == request["method_version"]["const"] == "v1", "method version")


def check_navigation(value):
    recorded = read_json(REFERENCE / "market-monitor-exploration-navigation.json")
    require(canonical(value) == canonical(recorded), "navigation receipt")
    trip = value["trip"]
    require([leg["role"] for leg in trip] == ["macro", "equities", "commodities", "macro"], "navigation roles")
    require(all(leg["source"] == "upstream" for leg in trip), "navigation counter source")
    require(set(value["covered"]) == set(value["acquired"]) and bool(value["covered"]), "covered origins")
    attribution = value["returnAttribution"]
    require(set(value["uncovered"]) == set(attribution["uncoveredAcquired"]), "uncovered origins")
    require(not set(value["covered"]).intersection(value["uncovered"]), "overlapping origins")
    require(trip[-1]["counts"] == attribution["uncoveredCalls"], "return acquisitions")
    zero = {"fred": 0, "fmp": 0}
    require(value["eligibleOnly"]["counts"] == attribution["eligibleCalls"] == zero, "eligible warm acquisitions")


def check_run_links(value):
    macro = value["trial85"]["macro"]
    damaged = value["damage85"]
    require((damaged["revision"], damaged["restoredRows"]) == (macro["revision"], macro["eligible"]), "restored range")
    live, controlled = value["trial87"], value["controlled87"]
    for source in ("liveCompany", "liveProxy"):
        original, repeated = live[source], controlled[source]
        for field in ("symbol", "provider", "rangeRevision", "responseSha256"):
            require(original[field] == repeated[field], "repeated news source")
        require(original["cutoff"] == repeated["cutoff"] == value["cutoff"], "news cutoff")
        require(original["verified"] == 0 and original["zoneUnverified"] > 0, "live news timing")
    for result in controlled["controlled"].values():
        require(result["calculationSha256"] == live["liveProxy"]["calculationSha256"], "controlled calculation")
    require(value["trial89-annual"]["selected"] == value["trial89-reopen"]["selected"], "reopened annual selection")


def validate(value):
    fields = ("schema", "revision", "images", "pins", "guide_sha256", "method_version", "cutoff",
              "navigation", "liveRedistribution", "controlledExport", "publication")
    require(exact_fields(value, *fields, *RUN_DIGESTS), "release fields")
    require(type(value["schema"]) is int and value["schema"] == 1, "schema version")
    require(value["publication"] == "candidate-only" and value["cutoff"] == CUTOFF, "release scope")
    require(value["liveRedistribution"] == "denied", "live redistribution")
    require(canonical(value["controlledExport"]) == canonical({"damaged": 0, "allowed": 1}), "controlled export")
    check_identity(value)
    check_navigation(value["navigation"])
    for section, digest in RUN_DIGESTS.items():
        require(hashlib.sha256(canonical(value[section])).hexdigest() == digest, section)
    check_run_links(value)


def main(args=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", nargs="?", type=Path, default=RELEASE)
    options = parser.parse_args(args)
    try:
        validate(read_json(options.receipt))
    except InvalidReceipt as error:
        print(f"Exploration release evidence failed at {error}", file=sys.stderr)
        return 1
    except (OSError, KeyError, TypeError, ValueError, RecursionError):
        print("Exploration release evidence or reference input is invalid", file=sys.stderr)
        return 1
    print("Candidate-only exploration evidence validated")
    return 0


if __name__ == "__main__":
    sys.exit(main())
