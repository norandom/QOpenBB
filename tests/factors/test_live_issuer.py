"""Exercise live review projection and admitted annual model runs offline."""

import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

MODULES = Path(__file__).resolve().parents[2] / "verification/issuer-evidence"
ORIGIN = "http://127.0.0.1:6900"


@pytest.fixture
def live(monkeypatch):
    monkeypatch.syspath_prepend(str(MODULES))
    import live_issuer
    return live_issuer


def fake_source(live, monkeypatch, *, exchange="NASDAQ", wrong_income=False, capex=-21, currency="USD"):
    requests = []

    async def transport(url, query):
        path = urlsplit(url).path.rsplit("/", 1)[-1]
        parameters = dict(query)
        symbol = parameters["symbol"]
        requests.append((url, parameters))
        fields = {
            "income": {"consolidated_net_income": 105, "net_income_from_continuing_operations": 105},
            "cash": {"operating_cash_flow": 121, "capital_expenditure": capex, "free_cash_flow": 100,
                     "deferred_income_tax": -4, "stock_based_compensation": 0},
            "balance": {"total_current_assets": 180, "total_current_liabilities": 150},
        }
        if path == "profile":
            rows = [{"symbol": symbol, "name": f"{symbol} Example", "stock_exchange": exchange,
                     "currency": currency, "industry_category": "Software", "sector": "Technology"}]
        else:
            rows = [dict(symbol="WRONG" if path == "income" and wrong_income else symbol,
                         period_ending=f"{year}-06-30", fiscal_year=year, fiscal_period="FY",
                         reported_currency=currency, **fields[path]) for year in range(2025, 2020, -1)]
        return json.dumps({"provider": "fmp", "results": rows}).encode()

    monkeypatch.setattr(live, "fetch", transport)
    return requests


def test_unknown_issuer_keeps_exact_source_and_provider_identity(live, monkeypatch):
    requests = fake_source(live, monkeypatch)
    result = live.live_review(ORIGIN, " aapl ")
    assert result["symbol"] == "AAPL" and result["name"] == "AAPL Example"
    assert result["standard"] is None and not result["runs"]
    assert "accounting standard" in result["withholding"]
    assert result["periodEnds"] == ["2023-06-30", "2024-06-30", "2025-06-30"]
    lines = {line["id"]: line["points"] for line in result["lines"]}
    assert lines["stock_based_compensation"][0]["exact"] == "0"
    point = lines["capital_expenditure"][-1]
    assert (point["provider"], point["exact"], point["currency"]) == (-21, "-21", "USD")
    assert urlsplit(point["source"]).path == "/api/v1/equity/fundamental/cash"
    assert parse_qs(urlsplit(point["source"]).query) == {
        "provider": ["fmp"], "symbol": ["AAPL"], "period": ["annual"], "limit": ["5"],
    }
    assert len(requests) == 4 and all(params["symbol"] == "AAPL" for _, params in requests)
    assert result["providerChecks"][-1] == {
        "periodEnd": "2025-06-30", "currency": "USD", "operatingCashFlow": "121", "capitalExpenditure": "-21",
        "reported": "100", "calculated": "100", "delta": "0", "status": "pass",
    }


def test_generic_issuer_keeps_other_routes_when_one_response_has_wrong_listing(live, monkeypatch):
    fake_source(live, monkeypatch, wrong_income=True, capex=-20)
    result = live.live_review(ORIGIN, "AAPL")
    assert "consolidated_net_income" not in {line["id"] for line in result["lines"]}
    assert result["limitations"] == [{"route": "/api/v1/equity/fundamental/income",
                                      "reason": "The statement did not identify the requested listing."}]
    assert result["providerChecks"][-1]["delta"] == "-1"
    assert result["providerChecks"][-1]["status"] == "difference"


def test_positive_capex_cannot_pass_signed_provider_check(live, monkeypatch):
    fake_source(live, monkeypatch, capex=21)
    result = live.live_review(ORIGIN, "AAPL")
    assert not result["providerChecks"]
    assert next(line for line in result["lines"] if line["id"] == "capital_expenditure")["points"][0]["exact"] == "21"


def test_reviewed_identity_runs_the_house_method_without_filing_anchors(live, monkeypatch):
    requests = fake_source(live, monkeypatch)
    result = live.live_review(ORIGIN, "MSFT")
    assert result["standard"] == "US GAAP" and result["withholding"] is None
    assert [row["periodEnd"] for row in result["runs"]] == result["periodEnds"]
    assert all(row["status"] == "withheld" and row["value"] is None and row["reason"] and row["fingerprint"]
               for row in result["runs"])
    assert len({row["inputs"] for row in result["runs"]}) == 3
    assert len(requests) == 4


@pytest.mark.parametrize("exchange,currency,reason", [
    ("NYSE", "USD", "exchange"), ("NASDAQ", "GBP", "common annual period and currency"),
])
def test_mismatched_reviewed_listing_has_no_model_output(live, monkeypatch, exchange, currency, reason):
    fake_source(live, monkeypatch, exchange=exchange, currency=currency)
    result = live.live_review(ORIGIN, "MSFT")
    assert not result["runs"] and result["lines"] and reason in result["withholding"]


@pytest.mark.parametrize("symbol", ["", "NVDA,AMD", "https://example.test/", "AAPL?x=5", "ß"])
def test_invalid_symbol_cannot_start_a_provider_fetch(live, monkeypatch, symbol):
    requests = fake_source(live, monkeypatch)
    with pytest.raises(ValueError, match="listing symbol"):
        live.live_review(ORIGIN, symbol)
    assert not requests


def test_unavailable_source_uses_provider_failure_instead_of_empty_evidence(live, monkeypatch):
    async def throttled(_url, _query):
        raise live.AcquisitionError("throttling")

    monkeypatch.setattr(live, "fetch", throttled)
    with pytest.raises(live.AcquisitionError, match="rate limit"):
        live.live_review(ORIGIN, "AAPL")


def test_accounting_basis_comes_from_reviewed_metadata(live, tmp_path, monkeypatch):
    path = tmp_path / "listings.toml"
    template = (MODULES / "reviewed_listings.toml").read_text()
    path.write_text(template.replace("[MSFT]", "[EXAMPLE]").replace("listing:msft", "listing:example"))
    monkeypatch.setattr(live, "KNOWN", live.reviewed_listings(path))
    fake_source(live, monkeypatch)
    view = live.live_review(ORIGIN, "EXAMPLE")
    assert view["standard"] == "US GAAP" and len(view["runs"]) == 3
    path.write_text(template.replace("us_gaap", "inferred"))
    with pytest.raises(ValueError, match="Unverified"):
        live.reviewed_listings(path)
