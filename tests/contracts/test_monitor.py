"""Market Monitor v1 consumer and server contract checks."""

import json
from hashlib import sha256
from pathlib import Path

import pytest
from pydantic import ValidationError
from qopenbb_ci import monitor_documents as docs
from qopenbb_data.modeling.monitor import contracts as api
from qopenbb_data.modeling.monitor import evidence

ROOT = Path(__file__).resolve().parents[2]
GUIDE = (ROOT / "docs/market-monitor-methods.md").read_bytes()
PIN = {"schema_version": "monitor-v1", "guide_sha256": sha256(GUIDE).hexdigest()}
WINDOW = {
    "start": "2026-01-01",
    "end": "2026-01-02",
    "cutoff": "2026-01-03T00:00:00Z",
    "zone": "UTC",
}
LIST = {
    "members": ["fred:DFII10"],
    "active": ["fred:DFII10"],
    "selected": "fred:DFII10",
    "comparison": None,
    "currency_mode": "same_currency",
    "horizon": "window",
}
REQUEST = dict(
    **PIN,
    **LIST,
    role="macro",
    window=WINDOW,
    generation=2,
    scope="history",
    method_version="v1",
)


def parse(model, data):
    return model.model_validate_json(json.dumps(data))


def test_document_is_pinned_and_repeatable(tmp_path):
    output = tmp_path / "monitor.json"
    assert docs.publish(GUIDE, output, write=True)
    expected = (ROOT / "contracts/consumers/monitor-v1.json").read_bytes()
    assert output.read_bytes() == expected
    assert docs.publish(GUIDE, output, write=False)
    bundle = json.loads(expected)
    assert bundle["guide"].encode() == GUIDE
    assert bundle["guide_sha256"] == PIN["guide_sha256"]
    assert (
        bundle["schemas_sha256"]
        == sha256(
            json.dumps(
                bundle["schemas"],
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
            ).encode()
        ).hexdigest()
    )
    assert {
        "SavedMonitor",
        "Snapshot",
        "Request",
        "Mark",
        "Receipt",
        "Calendar",
        "ExportRows",
        "Intent",
        "Query",
        "Capabilities",
        "Display",
    } <= bundle["schemas"]["$defs"].keys()
    for model in bundle["schemas"]["$defs"].values():
        if model.get("type") == "object":
            assert model["additionalProperties"] is False
    output.write_bytes(expected + b" ")
    assert not docs.publish(GUIDE, output, write=False)
    with pytest.raises(ValueError, match="guide"):
        docs.publish(GUIDE + b"\n", output, write=True)
    assert output.read_bytes() == expected + b" "


@pytest.mark.parametrize(
    "change",
    [
        {"url": "https://invalid"},
        {"members": ["a", "a"], "active": [], "selected": None},
        {"generation": True},
        {"generation": -1},
        {"guide_sha256": "0" * 64},
        {"active": ["foreign"]},
        {"comparison": "foreign"},
        {"selected": "foreign"},
        {"window": WINDOW | {"start": "2027-01-01"}},
        {"window": WINDOW | {"cutoff": "2026-01-03T00:00:00"}},
        {"window": WINDOW | {"token": "secret"}},
        {"currency_mode": "auto_fx"},
    ],
)
def test_request_rejects_bad_inputs(change):
    assert parse(api.Request, REQUEST).generation == 2
    with pytest.raises(ValidationError):
        parse(api.Request, REQUEST | change)


def test_saved_copy():
    view = dict(
        **LIST,
        filters=["daily"],
        scale="native",
        context="history",
        scroll_anchor=None,
        last_focus=None,
        desktop={"upper_percent": 62, "left_percent": 62},
    )
    views = [
        {"role": role, "tab_id": f"tab-{i}", "widget_id": f"widget-{i}", "view": view}
        for i, role in enumerate(("macro", "equities", "commodities"))
    ]
    saved = {
        "schema_version": "monitor-v1",
        "version": 1,
        "window": WINDOW,
        "views": views,
    }
    assert parse(api.SavedMonitor, saved).active_role == "macro"
    for change in (
        {"role": "macro"},
        {"widget_id": "widget-0"},
        {"tab_id": "tab-0"},
        {"view": view | {"observations": []}},
    ):
        with pytest.raises(ValidationError):
            parse(
                api.SavedMonitor,
                saved | {"views": [views[0], views[1] | change, views[2]]},
            )


def test_mark_and_checked_evidence():
    mark = {
        "scope": "history",
        "instrument": "fred:DFII10",
        "observed": "2026-01-02",
        "measure": "level",
        "revision": "a" * 64,
    }
    finding = {
        "status": "checked",
        "mark": mark,
        "method_id": "level",
        "operands": [{"observation_key": "obs1", "amount": "2.00", "factor": "1"}],
        "expression": "2.00 × 1",
        "value": "2",
        "independent": "2.00",
        "residual": "0",
        "tolerance": "0",
        "exclusions": [],
    }
    assert parse(evidence.Checked, finding).mark.instrument == mark["instrument"]
    for change in (
        {"mark": mark | {"revision": None}},
        {"value": 2},
        {"independent": None},
        {"residual": "1"},
        {"value": {"numerator": "1", "denominator": "0"}},
    ):
        with pytest.raises(ValidationError):
            parse(evidence.Checked, finding | change)


@pytest.mark.parametrize(
    "cutoff",
    [
        "1735689600",
        "2026-01-03T00:00:00+00:99",
        "2026-01-03T00:00:00-24:00",
        "2026-01-03T00Z",
        "2026-01-03T00:00Z",
        "2026-01-03T00:00:00.1234567Z",
    ],
)
def test_cutoff_requires_complete_instant(cutoff):
    with pytest.raises(ValidationError):
        parse(api.Request, REQUEST | {"window": WINDOW | {"cutoff": cutoff}})


def test_cutoff_preserves_offset_and_microseconds():
    cutoff = "2026-01-03T13:45:59.123456+05:30"
    request = parse(api.Request, REQUEST | {"window": WINDOW | {"cutoff": cutoff}})
    assert request.window.cutoff.isoformat() == cutoff


def test_response_evidence_links():
    missing = {"reason": "not supplied"}
    receipt = {
        "key": "receipt1",
        "provider": "fred",
        "operation": "fred_series",
        "content_sha256": "a" * 64,
        "acquired": "2026-01-03T00:00:00Z",
    }
    series = {
        "key": "fred:DFII10",
        "identifier": "DFII10",
        "kind": "series",
        "provider": "fred",
        "cadence": "daily",
        "seasonal_adjustment": missing,
    }
    observation = receipt | {
        "key": "obs1",
        "candidate": series,
        "field": "value",
        "institution": "Federal Reserve",
        "receipts": ["receipt1"],
        "revision": None,
        "amount": "2.00",
        "scale": "1",
        "unit": "percent",
        "currency": missing,
        "basis": "real",
        "cadence": "daily",
        "observed": "2026-01-02",
        "zone": "UTC",
        "session": missing,
        "calendar": missing,
        "published": missing,
        "vintage": missing,
    }
    mark = {
        "instrument": series["key"],
        "observed": observation["observed"],
        "measure": "change",
        "scope": "history",
        "revision": "b" * 64,
    }
    blocked = {
        "status": "blocked",
        "mark": mark,
        "method_id": "delta",
        "operands": [],
        "exclusions": [],
        "reason": "missing prior endpoint",
    }
    snapshot = PIN | {
        "evaluation_id": "request1",
        "generation": 2,
        "request_digest": "a" * 64,
        "revision": mark["revision"],
        "method_version": "v1",
        "capabilities": [],
        "observations": [observation],
        "receipts": [receipt],
        "calendars": [],
        "cohorts": [],
        "findings": [blocked],
        "failures": [],
    }
    assert parse(api.Snapshot, snapshot).observations[0].amount == "2.00"
    for change in (
        {"receipts": []},
        {"revision": "c" * 64},
        {"guide_sha256": "a" * 64},
        {"observations": [observation | {"calendar": "unknown"}]},
        {"receipts": [receipt | {"provider": "fmp"}]},
        {"receipts": [receipt | {"acquired": "2026-01-03T00:00:00+02:00"}]},
    ):
        with pytest.raises(ValidationError):
            parse(api.Snapshot, snapshot | change)


def test_operation_bounds_and_export_scope():
    query = PIN | {"text": "MSFT", "role": "equities", "limit": 1}
    assert parse(api.Query, query).limit == 1
    for change in (
        {"limit": 0},
        {"limit": 51},
        {"text": " "},
        {"credentials": "forbidden"},
    ):
        with pytest.raises(ValidationError):
            parse(api.Query, query | change)
    export = {
        "scope": "history",
        "request": REQUEST,
        "expected_revision": "a" * 64,
        "scale": "native",
    }
    assert parse(api.Export, export).request.generation == 2
    with pytest.raises(ValidationError):
        parse(api.Export, export | {"scope": "curve"})


def test_compatibility_and_scoped_failure():
    document = json.loads(docs.render(GUIDE))
    capabilities = PIN | {
        "schemas_sha256": document["schemas_sha256"],
        "operations": ["resolve", "evaluate", "export"],
    }
    assert (
        parse(api.Capabilities, capabilities).schemas_sha256
        == document["schemas_sha256"]
    )
    failure = {
        "scope": "history",
        "code": "conflict",
        "retryable": False,
        "instruments": ["fred:DFII10"],
    }
    assert parse(api.Failure, failure).instruments == ("fred:DFII10",)
    with pytest.raises(ValidationError):
        parse(api.Failure, failure | {"body": "confidential"})
    mark = {
        "instrument": "fred:DFII10",
        "observed": "2026-01-02",
        "measure": "level",
        "scope": "history",
        "revision": "b" * 64,
    }
    conflict = {
        "status": "blocked",
        "mark": mark,
        "method_id": "level",
        "operands": [],
        "exclusions": [],
        "reason": "conflict",
        "value": "1",
        "independent": "2",
        "residual": "-1",
        "tolerance": "0",
    }
    assert parse(evidence.Blocked, conflict).residual == "-1"


def test_workspace_guide_matches_the_model_and_the_client_contract():
    workspace = ROOT / "vendor/workspace/terminalpro"
    served = workspace / "public/docs/market-monitor-methods.md"
    bundle = json.loads((ROOT / "contracts/consumers/monitor-v1.json").read_bytes())
    client = (workspace / "src/lib/monitor/contract.ts").read_text(encoding="utf-8")
    assert served.read_bytes() == GUIDE == bundle["guide"].encode()
    assert sha256(GUIDE).hexdigest() == bundle["guide_sha256"] == api.GUIDE_SHA256
    for digest in (bundle["guide_sha256"], bundle["schemas_sha256"]):
        assert f'"{digest}"' in client
