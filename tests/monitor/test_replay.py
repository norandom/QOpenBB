"""Reconstruct the synthetic guide cases independently of the monitor evaluator."""

import json
from decimal import Decimal as D
from hashlib import sha256

from qopenbb_data.modeling.monitor import contracts as api

from tests.monitor.replay import export

REPLAY = json.loads(export())


def test_replay_round_trip():
    data = json.loads(export())
    assert (
        sha256((export() + "\n").encode()).hexdigest()
        == "72130bea0fe8f94f99e1c235b7048aca915e571d2442b907c546883d7741bc1d"
    )
    assert data["synthetic"] and data["extended_acceptance"] == "open"
    saved, copy = [
        api.SavedMonitor.model_validate_json(json.dumps(data[name]))
        for name in ("saved", "rewritten")
    ]
    assert saved.window == copy.window
    for tab, cloned in zip(saved.views, copy.views, strict=True):
        assert tab.role == cloned.role and tab.view == cloned.view
        assert tab.tab_id != cloned.tab_id and tab.widget_id != cloned.widget_id
        request = api.Request.model_validate_json(
            json.dumps(data["requests"][tab.role])
        )
        assert request.members == tab.view.members
        assert request.selected == tab.view.selected
        assert request.window == saved.window
    for name, case in data["cases"].items():
        evidence = case["evidence"]
        snapshot = api.Snapshot.model_validate_json(json.dumps(evidence))
        request = api.Request.model_validate_json(json.dumps(case["request"]))
        assert all(
            row.candidate.key in request.members for row in snapshot.observations
        )
        assert not snapshot.findings and not snapshot.capabilities
        assert snapshot.evaluation_id == "synthetic:" + name
        assert set(case["payloads"]) == {item.key for item in snapshot.receipts}
        for row in evidence["observations"]:
            (receipt,) = [
                r for r in evidence["receipts"] if r["key"] in row["receipts"]
            ]
            raw = case["payloads"][receipt["key"]]
            assert sha256(raw.encode()).hexdigest() == receipt["content_sha256"]
            assert row["content_sha256"] == receipt["content_sha256"]
            assert json.loads(raw) == {k: row[k] for k in json.loads(raw)}


def rows(case, symbol):
    evidence = REPLAY["cases"][case]["evidence"]
    return [
        r for r in evidence["observations"] if r["candidate"]["identifier"] == symbol
    ]


def values(case, symbol):
    return [D(r["amount"]) for r in rows(case, symbol)]


def test_three_screens_and_guide():
    for role, symbol, expected in (
        ("macro", "DFII10", "2.07 1.95 1.96 2.05 2.12"),
        ("equities", "MSFT", "393.69 387.52 407.25 400 408"),
        ("commodities", "DCOILWTICO", "71.73 73.49 73.47 75 73.50"),
    ):
        assert values(role, symbol)[-5:] == list(map(D, expected.split()))
        assert [r["observed"] for r in rows(role, symbol)[-5:]] == [
            f"2026-12-{day:02}" for day in range(7, 12)
        ]
    for case, symbol, factor in (
        ("macro", "DFII10", 100),
        ("decimal", "DFII10", 10000),
    ):
        a, b = values(case, symbol)[-2:]
        assert (b - a) * factor == 7
    long = values("macro", "DGS10")[-2:]
    short = values("macro", "DGS2")[-2:]
    assert [(a - b) * 100 for a, b in zip(long, short)] == [46, 48]
    a, b = values("macro", "STLFSI4")
    assert a < 0 and b - a == D("0.15")
    stock = values("equities", "MSFT")
    spy = values("equities", "SPY")
    assert stock[-1] * 100 == stock[0] * D("106.25")
    assert stock[-1] / stock[-2] - spy[-1] / spy[-2] == D("0.01")
    a, b = values("commodities", "DCOILWTICO")[-2:]
    assert b * 100 == a * 98
    near, far = [values("commodities", key)[-1] for key in ("JAN27", "FEB27")]
    assert far - near == D("-0.40")
    actual, revision = rows("release", "CPI")
    forecasts = rows("release", "CONSENSUS")
    assert (
        forecasts[-2]["published"] < actual["published"] <= forecasts[-1]["published"]
    )
    assert revision["published"] > actual["published"]
    assert D(actual["amount"]) - D(forecasts[-2]["amount"]) == D("0.2")


def test_breadth_and_ties():
    for case, counts in (
        ("equities", (3, 1, 2)),
        ("missing_prior", (3, 1, 1)),
        ("empty", (0, 0, 0)),
    ):
        moves = {}
        for symbol in ["MSFT", "NVDA", "ADBE", "ORCL", "AAPL", "META"]:
            prices = {r["observed"]: D(r["amount"]) for r in rows(case, symbol)}
            if "2026-12-10" in prices:
                moves[symbol] = prices["2026-12-11"] - prices["2026-12-10"]
        assert (
            tuple(
                sum((x > 0) - (x < 0) == sign for x in moves.values())
                for sign in (1, 0, -1)
            )
            == counts
        )
    a, b, c = [values("ties", s) for s in ("MSFT", "NVDA", "ADBE")]
    assert a[-1] / a[-2] == b[-1] / b[-2] < c[-1] / c[-2]
    assert round(a[-1] / a[-2], 4) == round(c[-1] / c[-2], 4)


def test_source_exceptions():
    assert values("duplicate", "DFII10")[-2:] == [D("2.12")] * 2
    assert values("conflict", "DFII10")[-2:] == [D("2.12"), D("2.13")]
    assert values("zero", "DCOILWTICO")[-1] == 0
    assert values("negative", "DCOILWTICO")[-1] < 0
    assert rows("missing_end", "DCOILWTICO")[-1]["observed"] == "2026-12-10"
    assert not rows("missing_tenor", "DGS10")
    assert not rows("no_chain", "JAN27")
    assert rows("no_chain", "GLD")


def test_clocks_permissions_and_optional_feeds():
    access = REPLAY["permissions"]
    assert "export" in access["owner"] and "export" not in access["reader"]
    assert "evaluate" in access["reader"] and "evaluate" not in access["no_credentials"]
    assert not access["anonymous"] and not access["revoked"]
    clocks = REPLAY["clocks"]
    assert (
        clocks["before_release"]
        < rows("release", "CPI")[0]["published"]
        == clocks["at_release"]
    )
    assert clocks["cutoff"] < rows("late", "DFII10")[-1]["published"] < clocks["stale"]
    assert rows("retrospective", "DFII10")[-1]["published"]["reason"]
    assert (
        rows("commodities", "JAN27")[-1]["candidate"]["expiry"] < clocks["expired"][:10]
    )
    assert (
        rows("incompatible", "JAN27")[-1]["candidate"]["settlement"]
        != rows("incompatible", "FEB27")[-1]["candidate"]["settlement"]
    )
    assert (
        rows("currency", "SPY")[-1]["currency"]
        != rows("currency", "MSFT")[-1]["currency"]
    )
    assert rows("split", "MSFT")[-1]["basis"] != rows("split", "MSFT")[-2]["basis"]
    assert rows("index", "INDEX")[0]["candidate"]["instrument_type"] == "index"
    assert values("sector", "ORCL") == [15]
    assert rows("intraday", "MSFT")[-1]["field"] == "trade"
    assert "2026-12-07" not in [r["observed"] for r in rows("interior_gap", "SPY")]
    assert values("zero_base", "DCOILWTICO")[0] == 0
    assert values("negative_base", "DCOILWTICO")[0] < 0
