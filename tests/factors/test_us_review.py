"""US issuer review distinguishes fiscal windows, source scopes and missing observations."""

import json
from datetime import UTC, date, datetime
from hashlib import sha256
from pathlib import Path

import pytest

MODULES = Path(__file__).resolve().parents[2] / "verification/issuer-evidence"
CLOSE = date(2026, 12, 11)


@pytest.fixture
def review(monkeypatch):
    monkeypatch.syspath_prepend(str(MODULES))
    import us_review
    return us_review


def sample(review, symbol):
    spec = review.listing_spec(symbol)
    ends = review.fiscal_ends(symbol, CLOSE)
    dates = [ends[0].replace(year=ends[0].year - n) for n in (2, 1)] + list(ends)
    columns = {
        "income": {"consolidated_net_income": 1250000, "net_income_from_continuing_operations": 1250000},
        "cash": {"deferred_income_tax": -500000, "acquisitions": 0},
        "balance": {"accounts_payable": 1000000},
    }

    async def transport(url, query):
        route = url.split("/")[-1]
        if route == "profile":
            rows = [{"symbol": symbol, "stock_exchange": "NASDAQ", "currency": "USD",
                     "sector": "Technology", "industry_category": "Software"}]
        elif route == "historical":
            rows = [{"date": CLOSE.isoformat(), "close": 19}]
        else:
            rows = [dict(period_ending=str(day), fiscal_year=str(day.year), symbol=symbol,
                         reported_currency="USD", fiscal_period="FY", **columns[route]) for day in reversed(dates)]
        return json.dumps({"provider": "fmp", "results": rows}).encode()

    cutoff = review.EvaluationCutoff(observation_date=CLOSE, session_timezone=spec.session_timezone,
                                     decision_at=datetime.fromisoformat("2026-12-11T23:59:00-05:00"),
                                     evaluated_at=datetime(2026, 12, 12, 12, tzinfo=UTC))
    return review.IssuerAcquisition("http://127.0.0.1", transport=transport).acquire_bundle(
        (spec,), cutoff, owner_id=review.OWNER.subject,
    )


@pytest.mark.parametrize(("symbol", "periods", "tax", "page"), [
    ("MSFT", ["2024-06-30", "2025-06-30", "2026-06-30"], 14189, None),
    ("META", ["2023-12-31", "2024-12-31", "2025-12-31"], 18738, 7),
])
def test_three_actual_annual_model_runs_keep_report_and_provider_evidence_distinct(review, symbol, periods, tax, page):
    bundle = sample(review, symbol)
    assert bundle.report_facts == ()
    raw = bundle.model_dump_json().encode()
    view = review.snapshot(raw, symbol)
    assert view["digest"] == sha256(raw).hexdigest()
    assert view["periodEnds"] == periods
    assert view["close"] == CLOSE.isoformat()
    assert view["standard"] == "US GAAP" and view["unit"] == "USD m"
    lines = {row["id"]: row["points"][-1] for row in view["lines"]}
    point = lines["noncash_deferred_tax"]
    assert (point["provider"], point["report"], point["delta"]) == (-0.5, tax, -0.5 - tax)
    assert point["url"].startswith("https://") and point["page"] == page
    assert lines["noncash_stock_compensation"]["provider"] is None
    assert lines["noncash_stock_compensation"]["delta"] is None
    assert lines["acquisitions"]["provider"] == 0
    assert len({run["inputs"] for run in view["runs"]}) == 3
    for run in view["runs"]:
        assert run["output"] == "fcf" and run["status"] == "withheld"
        assert "da_ppe" in run["reason"] and "capex_intangibles" in run["reason"]
        assert len(run["fingerprint"]) == 64 and run["rules"]
    assert review.snapshot(raw, symbol) == view


def test_replay_rejects_substituted_report_comparisons_and_a_different_symbol(review):
    bundle = sample(review, "META")
    payload = json.loads(bundle.model_dump_json())
    payload["report_facts"] = [dict(
        capture="issuer_report", entity_id="issuer:meta", metric_id="rounding_unit@annual.2023-12-31",
        report_id="annual.2023-12-31", report_type="annual", statement="supplementary", value="1",
        unit="currency", currency="USD", scale=6, quantity="unknown", period_kind="balance_date",
        period_end="2023-12-31", fiscal_period="FY2023",
    )]
    with pytest.raises(ValueError, match="provider-only"):
        review.snapshot(json.dumps(payload).encode(), "META")
    with pytest.raises(KeyError):
        review.snapshot(bundle.model_dump_json().encode(), "MSFT")
