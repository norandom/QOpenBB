from datetime import date
from pathlib import Path
from runpy import run_path

import pytest

from qopenbb_data.modeling.service.issuer_anchors import load_annual_report

VERIFICATION = Path(__file__).resolve().parents[2] / "verification"


@pytest.fixture(scope="module")
def report_checks():
    return run_path(str(VERIFICATION / "issuer-evidence" / "sap_checks.py"))["report_checks"]


@pytest.mark.parametrize(
    ("year", "original", "received", "paid", "restated", "capex", "lease", "page", "difference"),
    (
        (2023, 6210, 469, -393, 6134, -785, -332, 157, 1),
        (2024, 5220, 563, -550, 5207, -797, -310, 238, -2),
        (2025, 9156, 0, 0, 9156, -739, -299, 215, 1),
    ),
)
def test_operating_interest_reconciles_to_2025_presentation(
    report_checks, year, original, received, paid, restated, capex, lease, page, difference,
):
    values = report_checks(year)
    assert values["operating"] == original
    assert values["received"] == received
    assert values["paid"] == paid
    assert values["restated"] == restated == original - received - paid
    assert values["capex"] == capex
    assert values["lease"] == lease
    assert values["operating_page"] == page
    assert values["sum_difference"] == difference


@pytest.mark.parametrize(
    ("year", "equity", "cash", "total", "page"),
    ((2023, 1414, 806, 2220, 172), (2024, 1591, 794, 2385, 254), (2025, 1331, 364, 1695, 232)),
)
def test_award_classes_tie_to_expense_and_anchor_the_equity_class(report_checks, year, equity, cash, total, page):
    values = report_checks(year)
    assert values["equity"] == equity
    assert values["cash"] == cash
    assert values["total"] == total == equity + cash
    assert values["awards_page"] == page

    facts = load_annual_report(
        VERIFICATION / "issuer-anchors" / "sap-se", entity_id="issuer:sap-se", fiscal_period=f"FY{year}",
        period_start=date(year, 1, 1), period_end=date(year, 12, 31),
    )
    by_name = {fact.metric_id.partition("@")[0]: fact for fact in facts}
    award = by_name["noncash_stock_compensation"]
    assert (award.value, award.currency, award.scale) == (equity, "EUR", 6)
    assert (award.report_title, award.page) == (f"SAP Integrated Report {year}", page)
    assert "noncash_stock_compensation_cash_settled" not in by_name
    assert "stock_compensation_cash_paid" not in by_name
