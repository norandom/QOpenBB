"""Gate the reviewed Market Monitor journeys and their release claims."""

import json
import re
import tomllib
from datetime import date, datetime, timedelta
from hashlib import sha256
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


# Only separately reviewed, redacted captures may replace the public evidence.
REVIEWED = {
    1: "ad3859dba152a0ffaaad35ac2a2eb38ef8128c291bb3aa4957b92028a50ed2bf",
    2: "168d4fb61834dea539393b5176b279b52b89280229549fe1a3dbd2616a12b5d2",
    3: "4562fb0e39226bc933d2b176be18abbe7440efb993004e2e7a6842bdc85d31e9",
    4: "e353e8bdf6180aebf95a197cc45ac3a344b60e5207de0d798aa73a474293ac46",
    5: "5405310dee1fbe32913e86867b774591a9ce29924d339d9f2121e443b3391200",
    6: "fa185742fe3372170803220c37de222322a61f34dc422c181a9ae7c9a77e4fee",
    7: "9905aa1faae7827130c223361b3e37c26d6ad397d0ccaa3bd42ccd713c7488b0",
}


def unique_fields(pairs):
    assert len(dict(pairs)) == len(pairs)
    return dict(pairs)


@pytest.fixture
def records():
    captures = {
        i: json.loads(
            (ROOT / f"docs/reference/market-monitor-mm{i}.json").read_bytes(), object_pairs_hook=unique_fields
        )
        for i in range(1, 8)
    }
    check_redaction(captures)
    return captures


@pytest.fixture
def breadth():
    entries = tomllib.loads((ROOT / ".kiro/breadth.toml").read_text())["capabilities"]
    return {entry["id"]: entry for entry in entries}


def test_packaged_monitor_evidence(records, breadth):
    validate(records, breadth)


def test_historical_candidate_keeps_its_identity_after_fork_updates(tmp_path, monkeypatch, records):
    for path in ("docs/market-monitor-methods.md", "docs/reference/market-monitor-exploration-baseline.json",
                 "contracts/modeling/v1/manifest.json"):
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((ROOT / path).read_bytes())
    next_lock = {key: {"revision": "0" * 40} for key in ("workspace", "data_api")}
    (tmp_path / "sources.lock.json").write_text(json.dumps(next_lock))
    monkeypatch.setitem(check_candidate.__globals__, "ROOT", tmp_path)
    check_candidate(records[1]["candidate"])


@pytest.mark.parametrize(
    "index,path,replacement",
    [
        (1, "candidate.images.modeling", "sha256:" + "0" * 64),
        (1, "candidate.guide_sha256", "0" * 64),
        (1, "result.sidebarCycles", []),
        (2, "result.readOnly.dashboardWrites", 1),
        (2, "result.desktop.width", 0),
        (3, "result.series.0.moves.residual", "1"),
        (3, "result.windows.0.cutoff", "2026-12-01"),
        (4, "result.receipts.0.history", []),
        (4, "request.selection", "MSFT?token=example"),
        (5, "result.liveChain", "qualified"),
        (5, "result.fallback.symbol", "DBC"),
        (6, "result.live.revision", "f" * 64),
        (6, "result.liveExport.download", "passed"),
        (7, "result.revoked", 200),
        (7, "result.simulated.revokedValues", 1),
        (7, "request.authorization", "Bearer example"),
        (7, "result.majorDefects", ["open"]),
    ],
)
def test_reject_changed_evidence(records, breadth, index, path, replacement):
    item = records[index]
    *parents, field = path.split(".")
    for key in parents:
        item = item[int(key)] if isinstance(item, list) else item[key]
    item[field] = replacement
    with pytest.raises(AssertionError) as rejected:
        validate(records, breadth)
    if not path.startswith("request.") and path != "result.majorDefects":
        assert "requires independent" not in str(rejected.value)


def test_require_every_journey(records, breadth):
    del records[3]
    with pytest.raises(AssertionError):
        validate(records, breadth)


@pytest.mark.parametrize("filename,reviewed", [
    ("market-monitor-exploration-baseline.json", "172a5a8c7a325934709034708b1129bbaf19b24a5b9e90c663b02bcc100cbbcb"),
    ("market-monitor-exploration-editor.json", "d94e52d09baa5a7dfe104f93bf85270d24da672f3b30169ad99ab48e4c5ffbff"),
])
def test_reviewed_exploration_receipt(filename, reviewed):
    evidence = ROOT / "docs/reference" / filename
    assert evidence.is_file(), f"Missing reviewed exploration receipt: {filename}"
    assert sha256(evidence.read_bytes()).hexdigest() == reviewed


@pytest.mark.parametrize(
    "key,value",
    [
        ("status", "complete"),
        ("test_paths", ["tests/delivery/test_monitor_pin.py"]),
        ("evidence", ["Extended parity verified"]),
    ],
)
def test_require_reviewed_coverage(records, breadth, key, value):
    breadth["market-monitor-cross-asset"][key] = value
    with pytest.raises(AssertionError):
        validate(records, breadth)


def check_breadth(breadth):
    for category, checks in {
        "workspace": {1: "navigation", 2: "compact"},
        "cross-asset": {3: "macro", 4: "equities", 5: "commodity"},
        "evidence": {6: "evidence", 7: "access"},
    }.items():
        entry = breadth[f"market-monitor-{category}"]
        assert entry["status"] == "partial"
        assert all((ROOT / path).is_file() for path in entry["test_paths"])
        evidence = " ".join(entry["evidence"])
        assert not re.search(
            r"(?:extended|full) parity (?:verified|achieved|complete|passed|accepted)"
            r"|(?:verified|achieved|complete|accepted) (?:extended|full) parity",
            evidence,
            re.IGNORECASE,
        )
        for number, name in checks.items():
            assert f"docs/reference/market-monitor-mm{number}.json" in evidence
            for suffix in (".mjs", ".test.mjs"):
                assert f"verification/market-monitor/{name}{suffix}" in entry["test_paths"]


def check_candidate(candidate):
    baseline = json.loads((ROOT / "docs/reference/market-monitor-exploration-baseline.json").read_bytes())
    runtime = json.loads((ROOT / "contracts/modeling/v1/manifest.json").read_bytes())
    assert candidate["runtime_revision"] == runtime["source_revision"]
    assert candidate["workspace"] == baseline["workspace_revision"]
    assert candidate["images"] == baseline["images"]
    assert candidate["data_api"] == "5efa7b6d24aae219a9dd80d4f61e0c6290f3368d"
    assert (
        candidate["guide_sha256"]
        == sha256((ROOT / "docs/market-monitor-methods.md").read_bytes()).hexdigest()
    )
    assert candidate["annual_overlay"] is True
    images = candidate["images"]
    assert set(images) == {"workspace", "data-api", "modeling"}
    assert len(set(images.values())) == 3
    assert all(re.fullmatch("sha256:[a-f0-9]{64}", digest) for digest in images.values())


def check_context(number, result):
    assert re.fullmatch(r"\d+(?:\.\d+){3}", result["chromium"])
    if number == 1:
        viewports = [row["viewport"] for row in result["results"]]
    elif number == 2:
        viewports = [result["compact"], result["desktop"]]
    else:
        viewports = [result["viewport"]]
    for viewport in viewports:
        assert viewport["width"] > 0 and viewport["height"] > 0
    periods = result["windows"] if number == 3 else [result["window" if number == 2 else "period"]]
    for window in periods:
        cutoff = datetime.fromisoformat(window["cutoff"])
        assert window["zone"] == "UTC" and cutoff.utcoffset() == timedelta(0)
        assert date.fromisoformat(window["start"]) <= date.fromisoformat(window["end"]) <= cutoff.date()


def check_workspace(navigation, save):
    roles = {"macro", "equities", "commodities"}
    assert navigation["deepLink"] and len(navigation["sidebarCycles"]) == 10
    for cycle in navigation["sidebarCycles"]:
        assert min(cycle["monitor"], cycle["annual"]) >= 0.9 and cycle["cells"] == 2
    assert {row["mode"] for row in navigation["results"]} == {
        "1440 content",
        "1920 content",
        "1440 browser",
        "1920 browser",
    }
    for row in navigation["results"]:
        assert {(v["role"], v["input"]) for v in row["views"]} == {
            (role, device) for role in roles for device in ("keyboard", "pointer")
        }
        for view in row["views"]:
            metrics = view["metrics"]
            assert metrics["cells"] == 2 and metrics["full"]
            assert 0 < 0.9 * metrics["available"] <= metrics["width"] <= metrics["available"] + 1
            # A browser viewport includes the sidebar. Only content sizes establish desktop geometry.
            if row["mode"].endswith("browser"):
                continue
            assert all(metrics[key] for key in ("aligned", "linked", "controls", "evidence", "readable"))
            assert metrics["sources"] >= 5 and metrics["visible"] == metrics["supplied"]
            assert 28 <= metrics["minPitch"] <= metrics["maxPitch"] <= 34
            assert 0 < metrics["strip"] <= 72 and metrics["headings"] == 5
            assert 60 <= metrics["share"] <= 64
    assert save["compact"]["width"] == 480 and save["desktop"]["width"] == 1920
    assert save["readOnly"]["dashboardWrites"] == 0 and save["readOnly"]["loads"] == 2
    assert {row["role"] for row in save["geometry"] if row["rows"] > 0} == roles
    assert save["display"]["cssZoom"] == 2
    assert navigation["providerEvidence"] == save["providerEvidence"] == "open"


def check_sources(rows, guide):
    for row in rows:
        assert row["guide"] == guide
        assert re.fullmatch("[a-f0-9]{64}", row["revision"])
        if "history" in row:
            for listing in row["history"]:
                assert re.fullmatch("[a-f0-9]{64}", listing["revision"])
        else:
            assert re.fullmatch("[a-f0-9]{64}", row["sourceHash"])


def check_assets(macro, stocks, commodities, guide):
    check_sources(
        macro["series"] + stocks["receipts"] + commodities["series"] + [commodities["fallback"]], guide
    )
    assert macro["extendedCoverage"] == stocks["extendedCoverage"] == commodities["liveChain"] == "open"
    assert {row["symbol"] for row in macro["series"]} == {
        "DFII10",
        "T10Y2Y",
        "T10YIE",
        "DTWEXBGS",
        "NFCI",
        "STLFSI4",
    }
    for row in macro["series"]:
        assert row["count"] > 0
        if row["symbol"] in {"DFII10", "STLFSI4", "NFCI"}:
            assert row["moves"]["residual"] == row["moves"]["tolerance"] == "0"
        else:
            assert row["moves"] == "unknown_schedule"
    assert [(r["selected"], r["benchmark"]) for r in stocks["receipts"]] == [
        ("AAPL", "SPY"),
        ("AAPL", "XLK"),
        ("MSFT", "XLK"),
    ]
    for row in stocks["receipts"]:
        assert row["datedReturns"] == 12
        assert {v["symbol"] for v in row["history"]} == {"SPY", "XLK", "XLE", "XLB", "AAPL", "MSFT"}
    assert stocks["delayed"] == 2 and stocks["returnedTo"] == "MSFT"
    assert set(stocks["destinations"]) == {"Company Research", "Annual Review"}
    assert {row["symbol"] for row in commodities["series"]} == {"DCOILWTICO", "DHHNGSP", "DBC", "GLD"}
    assert commodities["fallback"]["symbol"] == "DHHNGSP"
    for row in commodities["series"]:
        assert row["dates"] and row["currency"] == "USD"
        if row["symbol"] in {"GLD", "DBC"}:
            assert row["changes"]["residual"] == row["changes"]["tolerance"] == "0"
        else:
            assert row["changes"] == "unknown_schedule"


def check_evidence(macro, evidence, access):
    reference = next(row for row in macro["series"] if row["symbol"] == "DFII10")
    assert evidence["period"] == macro["windows"][0]
    # Acquisition hashes differ between requests for the same observation revision.
    assert evidence["live"] == {**reference, "sourceHash": evidence["live"]["sourceHash"]}
    assert evidence["worked"]["spread"] == "-0.40"
    assert evidence["liveExport"] == {"redistribution": "unavailable", "download": "untested"}
    assert evidence["synthetic"]["downloads"] == 3
    assert evidence["synthetic"]["corruptionsRecovered"] == 5
    assert access["access"] == {"anonymous": 401, "signed": 200, "alternateOrigin": 403, "dataBypass": 404}
    assert access["revoked"] == 401 and access["providerEvidence"] == "open"
    simulation = access["simulated"]
    assert simulation["recovered"] == len(set(simulation["faults"])) == 5
    assert simulation["restrictedExport"] == "blocked" and simulation["revokedValues"] == 0
    assert all(
        simulation[k] for k in ("unaffectedTimestamp", "lateDiscarded", "overlapPrevented", "pauseAndResume")
    )


def test_reject_added_parity_claim(records, breadth):
    breadth["market-monitor-evidence"]["evidence"].append("Extended parity verified")
    with pytest.raises(AssertionError):
        validate(records, breadth)


def validate(records, breadth):
    assert records.keys() == REVIEWED.keys()
    check_breadth(breadth)
    candidate = records[1]["candidate"]
    check_candidate(candidate)
    for number, record in records.items():
        assert record["journey"] == f"MM{number}" and record["candidate"] == candidate
        request = record["request"]
        assert request["method"] == "POST" and request["endpoint"] == "/modeling/v1/monitor/v1/evaluate"
        assert request["scope"] == "monitor" and request["selection"]
        check_context(number, record["result"])
    results = [records[i]["result"] for i in range(1, 8)]
    check_workspace(*results[:2])
    check_assets(*results[2:5], candidate["guide_sha256"])
    check_evidence(results[2], *results[5:])
    check_redaction(records)


def check_redaction(records):
    for number, record in records.items():
        digest = sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()
        assert digest == REVIEWED[number], f"MM{number} requires independent redaction and result review"
