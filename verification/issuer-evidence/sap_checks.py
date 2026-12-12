"""Reconcile SAP's printed figures in EUR millions for issuer evidence review."""

_YEARS = (2023, 2024, 2025)

# Each column uses the original annual report (pages 157, 238 and 215).
# Interest is zero in this bridge when the operating section has no such line.
_OPERATING_COMPONENTS = {
    "profit_after_tax": (5964, 3150, 7326),
    "loss_after_tax_from_discontinued_operations": (-2363, 0, 0),
    "depreciation_and_amortization": (1373, 1280, 1311),
    "award_expense": (2220, 2385, 1695),
    "income_tax_expense": (1741, 1614, 2944),
    "net_financial_income_adjustment": (456, -398, -534),
    "change_in_receivable_allowances": (-10, 30, 11),
    "other_noncash_adjustments": (23, 110, 94),
    "change_in_trade_and_other_receivables": (-393, -247, -388),
    "change_in_other_assets": (-700, -632, -1315),
    "change_in_trade_payables_provisions_and_other_liabilities": (633, 603, -308),
    "change_in_contract_liabilities": (443, 869, 1336),
    "share_based_payments": (-1091, -1282, -817),
    "paid": (-393, -550, 0),
    "received": (469, 563, 0),
    "net_income_taxes_paid": (-2161, -2277, -2198),
}
_OPERATING = (6210, 5220, 9156)
_CAPEX = (-785, -797, -739)
_LEASE = (-332, -310, -299)
_OPERATING_PAGES = (157, 238, 215)

# The FY2025 report p215 prints all three periods on the new presentation basis.
# Its p219 locates interest received in investing and interest paid in financing.
_OPERATING_ON_2025_BASIS = (6134, 5207, 9156)

# Note B.3 gives expenses by settlement class. The payments above are cash flows.
_EQUITY_EXPENSE = (1414, 1591, 1331)
_CASH_EXPENSE = (806, 794, 364)
_TOTAL_EXPENSE = (2220, 2385, 1695)
_AWARDS_PAGES = (172, 254, 232)


def operating_components(year: int) -> dict[str, int]:
    column = _YEARS.index(year)
    return {name: amounts[column] for name, amounts in _OPERATING_COMPONENTS.items()}


def report_checks(year: int) -> dict[str, int]:
    """Return source observations and the signed component sum less printed operating cash flow."""
    column = _YEARS.index(year)
    operating = _OPERATING[column]
    received = _OPERATING_COMPONENTS["received"][column]
    paid = _OPERATING_COMPONENTS["paid"][column]
    restated = _OPERATING_ON_2025_BASIS[column]
    if operating - received - paid != restated:
        raise ValueError(f"SAP FY{year} interest reclassification does not reconcile")

    equity = _EQUITY_EXPENSE[column]
    cash = _CASH_EXPENSE[column]
    total = _TOTAL_EXPENSE[column]
    if equity + cash != total or total != _OPERATING_COMPONENTS["award_expense"][column]:
        raise ValueError(f"SAP FY{year} award expense does not reconcile")

    component_sum = sum(operating_components(year).values())
    return {
        "operating": operating,
        "received": received,
        "paid": paid,
        "restated": restated,
        "equity": equity,
        "cash": cash,
        "total": total,
        "capex": _CAPEX[column],
        "lease": _LEASE[column],
        "operating_page": _OPERATING_PAGES[column],
        "awards_page": _AWARDS_PAGES[column],
        "sum_difference": component_sum - operating,
    }
