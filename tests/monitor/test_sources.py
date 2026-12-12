"""Resolve alternatives from synthetic OpenBB rows without trusting browser metadata."""

import asyncio
from unittest.mock import AsyncMock

import pytest
from qopenbb_data.modeling.monitor.contracts import GUIDE_SHA256
from qopenbb_data.modeling.monitor.evidence import Missing
from qopenbb_data.modeling.monitor.registry import CORE
from qopenbb_data.modeling.monitor.sources import resolve

QUERY = {
    "schema_version": "monitor-v1",
    "guide_sha256": GUIDE_SHA256,
    "text": "EX",
    "role": "equities",
    "limit": 2,
}
SEARCH = {
    "symbol": "EX",
    "name": "Example",
    "exchange_short_name": "NASDAQ",
    "exchange": "Nasdaq Global Select",
    "currency": "USD",
    "instrument_type": "stock",
}
PROFILE = {
    "symbol": "EX",
    "name": "Example",
    "stock_exchange": "NASDAQ",
    "currency": "USD",
    "is_etf": False,
    "is_fund": False,
    "price": 77,
}


def candidates(read, deployment=True, principal=True, **params):
    result = asyncio.run(
        resolve(QUERY | params, read, deployment=deployment, principal=principal)
    )
    assert "price" not in result.model_dump_json()
    return result.candidates


@pytest.mark.parametrize(
    "params",
    [
        {"url": "https://example.org"},
        {"price": 5},
        {"provider": "fred"},
        {"token": "x"},
        {"limit": 51},
        {"limit": True},
        {"role": "stocks"},
        {"text": "https://example.org"},
        {"text": "api_key=test"},
        {"text": " "},
    ],
)
def test_invalid_before_transport(params):
    read = AsyncMock()
    with pytest.raises(ValueError):
        candidates(read, **params)
    read.assert_not_called()


@pytest.mark.parametrize(
    "deployment,principal", [(False, True), (True, None), (1, True)]
)
def test_access_requires_both_proofs(deployment, principal):
    read = AsyncMock()
    assert not candidates(read, deployment, principal)
    read.assert_not_called()


def test_registered_roles_and_exposure():
    read = AsyncMock()
    for symbol, role in (
        ("DFII10", "macro"),
        ("DHHNGSP", "commodities"),
        ("GLD", "commodities"),
    ):
        assert candidates(read, role=role, text=symbol.lower()) == (
            CORE[symbol].candidate,
        )
    assert not candidates(read, role="commodities", text="SPY")
    assert not candidates(read, role="macro", text="DHHNGSP")
    read.assert_not_called()


def test_distinct_venues_and_classes_are_alternatives():
    second = SEARCH | {
        "exchange": "NYSE",
        "exchange_short_name": "NYSE",
        "share_class": "B",
    }
    rows = [SEARCH | {"share_class": "A"}, second]
    read = AsyncMock(
        side_effect=[
            rows,
            [
                PROFILE | {"share_class": "A"},
                PROFILE | {"stock_exchange": "NYSE", "share_class": "B"},
            ],
        ]
    )
    first, other = candidates(read)
    assert first.key != other.key
    assert (first.share_class, other.share_class) == ("A", "B")
    assert [call.args for call in read.await_args_list] == [
        (
            "/api/v1/equity/search",
            {"provider": "fmp", "query": "EX", "is_symbol": True, "limit": 2},
        ),
        ("/api/v1/equity/profile", {"provider": "fmp", "symbol": "EX"}),
    ]


def test_name_search_missing_class_is_explicit():
    read = AsyncMock(side_effect=[[SEARCH], [PROFILE]])
    (row,) = candidates(read, text="Example Inc")
    assert read.await_args_list[0].args[1]["is_symbol"] is False
    assert isinstance(row.share_class, Missing)
    assert row.issuer == "Example" and row.instrument_type == "stock"


@pytest.mark.parametrize(
    "change",
    [
        {"symbol": "OTHER"},
        {"name": "Other"},
        {"stock_exchange": "NYSE"},
        {"currency": "CAD"},
        {"is_etf": True},
        {"share_class": "B"},
        {"is_fund": "false"},
        {"instrument_type": "fund"},
        {"isin": "OTHER"},
    ],
)
def test_conflicts_never_promote_a_listing(change):
    row = SEARCH | {"share_class": "A", "isin": "XS0000000017"}
    read = AsyncMock(side_effect=[[row], [PROFILE | change]])
    assert not candidates(read)


def test_duplicate_profile_cannot_identify_listing():
    assert not candidates(AsyncMock(side_effect=[[SEARCH], [PROFILE, PROFILE]]))


def test_untrusted_search_symbol_cannot_expand_profile_request():
    read = AsyncMock(side_effect=[[SEARCH | {"symbol": "EX,X"}]])
    assert not candidates(read)
    assert read.await_count == 1


def test_short_ticker_not_shadowed_by_registered_fund_name():
    read = AsyncMock(
        side_effect=[[SEARCH | {"symbol": "A"}], [PROFILE | {"symbol": "A"}]]
    )
    (row,) = candidates(read, text="A")
    assert row.ticker == "A"


def test_single_word_name_fallback_and_bound():
    read = AsyncMock(side_effect=[[], [SEARCH, SEARCH | {"symbol": "EX2"}], [PROFILE]])
    (row,) = candidates(read, text="Example", limit=1)
    assert row.ticker == "EX"
    assert read.await_count == 3
    assert read.await_args_list[1].args[1]["is_symbol"] is False


def test_unreported_class_requires_stable_identity_for_stock_policy():
    from qopenbb_data.modeling.monitor.registry import stock_source

    search = SEARCH | {"listing_id": "fmp:symbol:EX:exchange:NASDAQ"}
    keys = set()
    for isin in ("XS0000000017", "XS0000000025"):
        (row,) = candidates(
            AsyncMock(side_effect=[[search], [PROFILE | {"isin": isin}]])
        )
        assert isinstance(row.share_class, Missing)
        assert stock_source(row).candidate == row
        keys.add(row.key)
    assert len(keys) == 2
    for hit, profile in ((SEARCH, PROFILE), (search, PROFILE)):
        (row,) = candidates(AsyncMock(side_effect=[[hit], [profile]]))
        with pytest.raises(ValueError):
            stock_source(row)


@pytest.mark.parametrize(
    "bad_id",
    [
        {"listing_id": "fmp:symbol:OTHER:exchange:NASDAQ"},
        {"listing_id": "fmp:symbol:EX:exchange:NYSE"},
        {"isin": "XS0000000018"},
        {"isin": "unknown"},
    ],
)
def test_bad_identifiers_rejected(bad_id):
    assert not candidates(AsyncMock(side_effect=[[SEARCH | bad_id], [PROFILE]]))


def test_isin_distinguishes_same_ticker_profiles_and_cik_changes_key():
    hit = SEARCH | {"listing_id": "fmp:symbol:EX:exchange:NASDAQ"}
    ids = ("XS0000000017", "XS0000000025")
    profiles = [PROFILE | {"isin": isin} for isin in ids]

    def keys(cik):
        hits = [hit | {"isin": isin, "cik": cik} for isin in ids]
        return {row.key for row in candidates(AsyncMock(side_effect=[hits, profiles]))}

    first = keys("0000000001")
    assert len(first) == 2 and first.isdisjoint(keys("0000000002"))
