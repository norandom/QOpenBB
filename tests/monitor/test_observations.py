"""Prove availability independently of the clock used to retrieve a response."""

import json
from datetime import date, datetime, timedelta

import pytest
from qopenbb_data.modeling.monitor.contracts import Request, Snapshot
from qopenbb_data.modeling.monitor.evidence import Missing
from qopenbb_data.modeling.monitor.observations import qualify

from tests.monitor import test_economics, test_prices
from tests.monitor.replay import export

CASES = json.loads(export())["cases"]


def case(name):
    data = CASES[name]
    snapshot = Snapshot.model_validate_json(json.dumps(data["evidence"]))
    request = Request.model_validate_json(json.dumps(data["request"]))
    return snapshot.observations, snapshot.receipts, request.window


def test_identical_repeats_retain_both_receipts_and_date_precision():
    rows, receipts, window = case("duplicate")
    result = qualify(rows, receipts, window)
    assert len(result.point_in_time) == len(rows) - 1
    last = result.point_in_time[-1]
    assert last.receipts == (receipts[-2].key, receipts[-1].key)
    assert type(last.observed) is date and type(last.vintage) is date
    assert last.published < window.cutoff < last.acquired
    assert not result.excluded and not result.retrospective


def test_quarantine_all_sides_without_losing_other_dates():
    rows, receipts, window = case("conflict")
    result = qualify(rows, receipts, window)
    assert result.point_in_time == rows[:-2]
    assert [item.observation for item in result.excluded] == list(rows[-2:])
    assert {item.reason for item in result.excluded} == {"conflicting_data"}


@pytest.mark.parametrize(
    "field", ["basis", "unit", "cadence", "content_sha256", "revision"]
)
def test_changed_terms_do_not_merge(field):
    rows, receipts, window = case("duplicate")
    value = "0" * 64 if field == "content_sha256" else "different"
    altered = rows[-1].model_copy(update={field: value})
    assert len(qualify((rows[-2], altered), receipts, window).excluded) == 2


def test_release_cutoff_preserves_initial_value_separately():
    rows, receipts, window = case("release")
    initial = next(
        row for row in rows if row.field == "CPI" and row.revision == "initial"
    )
    window = window.model_copy(update={"cutoff": initial.published})
    result = qualify(rows, receipts, window)
    assert [r for r in result.point_in_time if r.field == "CPI"] == [initial]
    assert [item.observation.revision for item in result.excluded] == ["revised"]
    assert initial.observed < window.start


def test_late_publication_and_missing_evidence():
    rows, receipts, window = case("late")
    result = qualify(rows, receipts, window)
    assert result.point_in_time == rows[:-1]
    assert result.excluded[0].reason == "published_after_cutoff"
    rows, receipts, window = case("retrospective")
    result = qualify(rows, receipts, window)
    assert result.retrospective == rows and not result.point_in_time


def test_vintage_precision_and_zone():
    rows, receipts, window = case("retrospective")
    row = rows[-1]
    cutoff = datetime.fromisoformat("2026-12-12T00:01:00Z")
    window = window.model_copy(update={"cutoff": cutoff})
    for vintage, partition in (
        (row.observed, "retrospective"),
        (cutoff, "point_in_time"),
        (cutoff + timedelta(seconds=1), "excluded"),
    ):
        changed = row.model_copy(update={"vintage": vintage})
        assert getattr(qualify((changed,), receipts, window), partition)
    prior = rows[-2].model_copy(update={"vintage": rows[-2].observed})
    assert qualify((prior,), receipts, window).point_in_time == (prior,)


def test_quote_timing_and_instant_boundary():
    rows, receipts, window = case("intraday")
    quote = rows[-1]
    result = qualify(rows, receipts, window)
    assert result.unknown_timing == (quote.key,)
    assert result.point_in_time == rows
    earlier = window.model_copy(
        update={"cutoff": quote.observed - timedelta(seconds=1)}
    )
    assert (
        qualify(rows, receipts, earlier).excluded[-1].reason == "observed_after_cutoff"
    )
    shorter = window.model_copy(update={"end": window.end - timedelta(days=1)})
    assert qualify(rows, receipts, shorter).excluded[-1].reason == "after_window"


def test_invalid_receipt_links_are_scoped():
    rows, receipts, window = case("macro")
    receipt = receipts[0]
    for evidence in (
        receipts[1:],
        (*receipts, receipt.model_copy(update={"content_sha256": "0" * 64})),
        (receipt.model_copy(update={"provider": "wrong"}), *receipts[1:]),
        (receipt.model_copy(update={"operation": "wrong"}), *receipts[1:]),
        (receipt.model_copy(update={"acquired": window.cutoff}), *receipts[1:]),
    ):
        result = qualify(rows, evidence, window)
        assert result.point_in_time == rows[1:]
        assert result.excluded[0].reason == "unmatched_receipt"


def test_adapter_receipt_digest_covers_entire_response(monkeypatch):
    prices, _ = test_prices.run(monkeypatch)
    data = test_economics.payload(test_economics.CORE["NFCI"], [("2026-12-04", 0)])
    series = test_economics.read(monkeypatch, "NFCI", data)
    for history, window in (
        (prices, test_prices.WINDOW),
        (series, test_economics.WINDOW),
    ):
        row = history.observations[0]
        assert isinstance(row.published, Missing)
        assert history.receipt.content_sha256 != row.content_sha256
        result = qualify(history.observations, (history.receipt,), window)
        assert result.retrospective == history.observations


def test_unavailable_source_chronology():
    rows, receipts, window = case("retrospective")
    row = rows[-1]
    future = date(2026, 12, 14)
    window = window.model_copy(
        update={"end": future, "cutoff": row.acquired + timedelta(days=4)}
    )
    for field in ("observed", "vintage", "published"):
        value = row.acquired + timedelta(seconds=1) if field == "published" else future
        altered = row.model_copy(update={field: value})
        result = qualify((altered,), receipts, window)
        assert result.excluded[0].reason == field + "_after_acquisition"


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("merged", [False, True])
def test_prepublication_receipt_cannot_contaminate_duplicate(reverse, merged):
    rows, receipts, window = case("duplicate")
    valid, early = rows[-2:]
    acquired = early.published - timedelta(seconds=1)
    early = early.model_copy(update={"acquired": acquired})
    evidence = (receipts[-2], receipts[-1].model_copy(update={"acquired": acquired}))
    pair = (early, valid) if reverse else (valid, early)
    if merged:
        refs = tuple(r.receipts[0] for r in pair)
        pair = (pair[0].model_copy(update={"receipts": refs}),)
    result = qualify(pair, evidence, window)
    assert len(result.point_in_time) == 1
    assert result.point_in_time[0].receipts == valid.receipts
    assert result.point_in_time[0].acquired == valid.acquired
    assert len(result.excluded) == 1
    assert result.excluded[0].reason == "published_after_acquisition"
    assert result.excluded[0].observation.receipts == early.receipts
    assert result.excluded[0].observation.acquired == early.acquired
