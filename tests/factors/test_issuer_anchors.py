"""One report may supply both comparison anchors and disjoint statement disclosures."""

from datetime import date
from decimal import Decimal

import pytest

from qopenbb_data.modeling.service.issuer_anchors import load_annual_report


def _file(name, extra=""):
    return f'''rounding_unit = "EUR million"
[[figure]]
name = "{name}"
value = "12.5"
unit = "EUR million"
report = "Annual report; page=8"
page = 11
{extra}'''


def _load(root):
    return load_annual_report(root, entity_id="issuer", fiscal_period="FY2025",
                              period_start=date(2025, 1, 1), period_end=date(2025, 12, 31))


def test_split_report_preserves_stock_date_citation_and_one_rounding_unit(tmp_path):
    (tmp_path / "fy2025.toml").write_text(_file("owc_trade_payables", 'as_of = "2024-12-31"'))
    (tmp_path / "fy2025.supplements.toml").write_text(_file("da_ppe"))
    rows = {r.metric_id.partition("@")[0]: r for r in _load(tmp_path)}
    assert set(rows) == {"rounding_unit", "owc_trade_payables", "da_ppe"}
    assert rows["owc_trade_payables"].period_end == date(2024, 12, 31)
    assert rows["rounding_unit"].statement == "supplementary"
    note = rows["da_ppe"]
    assert (note.statement, note.report_title, note.page) == ("note", "Annual report; page=8", 11)
    assert (note.value, note.scale, note.basis) == (Decimal("12.5"), 6, "expense")


@pytest.mark.parametrize("name", ["net_income", "reported_operating_cash_flow", "noncash_stock_compensation"])
def test_supplements_cannot_supply_provider_or_comparison_items(tmp_path, name):
    (tmp_path / "fy2025.toml").write_text(_file("net_income"))
    (tmp_path / "fy2025.supplements.toml").write_text(_file(name))
    with pytest.raises(ValueError, match="supplement"):
        _load(tmp_path)


def test_one_report_cannot_have_two_publication_dates(tmp_path):
    (tmp_path / "fy2025.toml").write_text(_file("net_income"))
    (tmp_path / "fy2025.supplements.toml").write_text(_file("da_ppe", 'published = "2026-03-01"'))
    with pytest.raises(ValueError, match="publication"):
        _load(tmp_path)


def test_sap_reports_distinguish_deferred_from_total_tax_and_keep_cash_spending_unsplit():
    from pathlib import Path

    root = Path(__file__).resolve().parents[2] / "verification/issuer-anchors/sap-se"
    for year, current, deferred, total in [(2023, 1952, -211, 1741), (2024, 1934, -320, 1614),
                                          (2025, 2998, -54, 2944)]:
        facts = load_annual_report(root, entity_id="issuer:sap-se", fiscal_period=f"FY{year}",
                                   period_start=date(year, 1, 1), period_end=date(year, 12, 31))
        figures = {row.metric_id.partition("@")[0]: row.value for row in facts if row.statement == "supplementary"}
        assert figures["noncash_deferred_tax"] == deferred
        assert figures["current_tax_expense"] == current
        assert current + deferred == total
        assert not any(row.metric_id.startswith("capex_") for row in facts)
        assert sum(row.statement == "note" for row in facts) == 4
