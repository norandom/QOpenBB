"""Figures of the issuer-neutral annual FCF example, under the house line names.

Every amount is invented and belongs to no issuer. The source is
`.kiro/specs/equity-analysis-storybook/annual-fcf-net-income-example.md`; the test
`test_issuer_example_tables.py` runs that document and compares it with this module.
`issuer_example_rows.py` and `issuer_example_tables.py` turn these figures into v2
rows and snapshots under `.kiro/specs/equity-analysis-storybook/input-mapping.md`.

Read-only for the method lanes: change a figure here only together with the example
document and the synthetic anchor files.

Signs (decision 42). Every amount keeps the sign the issuer's statements print, and
the kind of its line says how to read it. The example document prints magnitudes,
so a payment it states as 30 is -30 here: capex, lease principal and income taxes
paid are negative flows. The builder never changes a sign.

What the example does not state is invented here and marked "invented": the
calendar (the example says year one to three), the split of each projected year's
D&A, capex and closing working capital into house lines, the report title and
pages, and the identifiers.
"""

from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from decimal import Decimal as D

# XTS is the ISO 4217 code reserved for testing, so no row can be read as a real currency amount.
CURRENCY = "XTS"
# Amounts are in millions; share counts are in millions of shares.
SCALE = 6
# The one share class of the example; it is the `share_class` of the example's listing.
SHARE_CLASS = "ordinary"
SCENARIO_ID = "base"
# The assumption identity of the projected lines; it is also the version of their assumption set.
ASSUMPTION_IDENTITY = "base.v1"
# The analyst who owns every stated assumption of the example.
AUTHOR = "analyst-a"

# The house line vocabulary of design section 2 and the named items of decision 41.
OPERATING_ACCOUNTS = (
    "owc_trade_receivables", "owc_inventories", "owc_prepaid",
    "owc_trade_payables", "owc_accruals", "owc_contract_liabilities",
)
# Liabilities: they reduce net operating working capital. Their balances are still printed positive.
OPERATING_LIABILITIES = ("owc_trade_payables", "owc_accruals", "owc_contract_liabilities")
MOVEMENTS = ("owc_movement_acquired", "owc_movement_disposed", "owc_movement_translation", "owc_movement_reclassified")
DA_LINES = ("da_ppe", "da_intangibles", "da_right_of_use")
CAPEX_LINES = ("capex_ppe", "capex_intangibles")
# Decision 37 lines. The synthetic issuer has no cash-settled awards and every year says so.
CASH_SETTLED_LINES = ("noncash_stock_compensation_cash_settled", "stock_compensation_cash_paid")
# The aggregate output of every `noncash_<named item>` line beyond the standard ones, and the
# statement "no other named item". Never the name of an input row: a row of this name is the
# provider lump "other non-cash items", which the method refuses.
OTHER_NAMED_ITEMS = "noncash_other_named_items"
_STANDARD_NONCASH = (
    "noncash_stock_compensation", "noncash_stock_compensation_cash_settled", "noncash_deferred_tax", "noncash_impairment",
)

# Decision 44. `net_income` always needs a value. Each line below needs a row or a stated absence,
# because it can enter FCF or the yield; projected years need no `net_income_nci`. An operating
# account is one line with two rows, opening and closing.
REQUIRED_LINES = ("net_income",)
ROW_OR_STATED_ABSENT = (
    "net_income_nci", *DA_LINES, "noncash_stock_compensation", "noncash_deferred_tax", "noncash_impairment",
    OTHER_NAMED_ITEMS, *CASH_SETTLED_LINES, *OPERATING_ACCOUNTS, *MOVEMENTS, *CAPEX_LINES, "lease_principal",
)
# Shown beside FCF and never in it; a year may simply not supply them, and none withholds FCF
# whatever its sign. A working-capital write-down stays inside its account's balance change.
WRITE_DOWN = "owc_write_down"
SHOWN_ONLY = ("asset_sale_proceeds", "acquisitions", "business_disposals", "discontinued_operations", WRITE_DOWN)

_PROFITS = ("net_income", "net_income_nci", "discontinued_operations")
_EXPENSES = ("finance_cost_added_back", "current_tax_expense")
# One-direction lines (decision 42); nothing flips a sign. The other sign withholds FCF for a line
# that enters it. Disposals net of cash disposed can print negative, so they take either sign.
_NEVER_NEGATIVE = (*DA_LINES, "noncash_stock_compensation", "asset_sale_proceeds", WRITE_DOWN,
                   "dividends_received_investing", *OPERATING_ACCOUNTS)
_NEVER_POSITIVE = (*CAPEX_LINES, "lease_principal", "stock_compensation_cash_paid")


def kind_of(line: str) -> str:
    """The kind of a house line or named item: how its printed sign is read (decision 42).

    `balance`: positive, for assets and liabilities alike. `profit`: positive for a
    profit, negative for a loss. `expense`: a positive charge; a gain or credit is
    negative. `movement`: positive when it increases net operating working capital.
    `flow`: cash flow statement sign, inflow positive.
    """
    if line in _PROFITS:
        return "profit"
    if line.startswith(("da_", "noncash_")) or line in (*_EXPENSES, WRITE_DOWN):
        return "expense"
    if line.startswith("owc_movement_"):
        return "movement"
    if line.startswith(("owc_", "shares_outstanding.")):
        return "balance"
    return "flow"


def allowed_signs(line: str) -> str:
    """`non_negative` or `non_positive` for a one-direction line, `either` for a two-direction line."""
    if line in _NEVER_NEGATIVE or line.startswith("shares_outstanding."):
        return "non_negative"
    return "non_positive" if line in _NEVER_POSITIVE else "either"


@dataclass(frozen=True)
class Year:
    """One fiscal year of supplied lines: an actual year from its annual report, or a projected year."""

    label: str
    period_start: date
    period_end: date
    projected: bool
    # House line -> amount for the period, in statement sign.
    flows: dict[str, D]
    # Operating account -> (opening balance, closing balance); the opening balance is the comparative column.
    balances: dict[str, tuple[D, D]]
    # Lines the input states the report (or the projection) does not have.
    stated_absent: tuple[str, ...]
    # Actual years only: the items of the operating cash flow comparison, typed from the report.
    named_items: dict[str, D] = field(default_factory=dict)
    # Share class -> shares outstanding in millions, from the latest report only.
    shares_outstanding: dict[str, D] = field(default_factory=dict)
    # The presentation unit of the report in units of 10^SCALE; projected years have no report.
    rounding_unit: D | None = None

    @property
    def opening_date(self) -> date:
        """The balance date of the opening balances: the day before the year starts."""
        return self.period_start - timedelta(days=1)

    def supplies(self, line: str) -> bool:
        """Whether the year has a row for the line; any other named item counts for `OTHER_NAMED_ITEMS`."""
        if line == OTHER_NAMED_ITEMS:
            return any(name.startswith("noncash_") and name not in _STANDARD_NONCASH for name in self.flows)
        return line in self.flows or line in self.balances


def _balances(receivables: tuple[int, int], inventories: tuple[int, int], payables: tuple[int, int]) -> dict:
    stated = zip(("owc_trade_receivables", "owc_inventories", "owc_trade_payables"),
                 (receivables, inventories, payables), strict=True)
    return {name: (D(opening), D(closing)) for name, (opening, closing) in stated}


def _year(year: int, projected: bool, flows: dict[str, int], balances: dict, **more: object) -> Year:
    """A calendar year whose stated absences are every decision 44 line it does not supply."""
    built = Year(
        label=f"FY{year}", period_start=date(year, 1, 1), period_end=date(year, 12, 31), projected=projected,
        flows={name: D(value) for name, value in flows.items()}, balances=balances, stated_absent=(), **more,
    )
    needed = [line for line in ROW_OR_STATED_ABSENT if not (projected and line == "net_income_nci")]
    absent = tuple(line for line in needed if not built.supplies(line))
    return replace(built, stated_absent=absent)


def _actual(year: int, flows: dict[str, int], balances: dict, named: dict[str, int],
            shares: dict[str, int] | None = None) -> Year:
    return _year(
        year, False, flows, balances, named_items={name: D(value) for name, value in named.items()},
        shares_outstanding={name: D(value) for name, value in (shares or {}).items()}, rounding_unit=D(1),
    )


# Invented calendar: fiscal years equal calendar years, year one is 2023. The example uses three
# of the six operating accounts, so each year states the other three absent.
ACTUAL_YEARS = (
    _actual(
        2023,
        {"net_income": 50, "net_income_nci": 2, "da_ppe": 24, "da_intangibles": 4, "da_right_of_use": 2,
         "noncash_stock_compensation": 4, "noncash_deferred_tax": 1,
         "capex_ppe": -30, "capex_intangibles": -5, "lease_principal": -2},
        _balances((100, 110), (60, 64), (70, 76)),
        {"reported_operating_cash_flow": 80, "finance_cost_added_back": 3, "current_tax_expense": 18, "income_taxes_paid": -18},
    ),
    _actual(
        2024,
        {"net_income": 56, "net_income_nci": 2, "da_ppe": 25, "da_intangibles": 5, "da_right_of_use": 2,
         "noncash_stock_compensation": 5, "noncash_deferred_tax": 1, "noncash_impairment": 3,
         # Working capital acquired with a business: it raised net operating working capital without
         # cash from operations, so it is taken out of the balance change and enters FCF.
         "owc_movement_acquired": 12,
         "capex_ppe": -33, "capex_intangibles": -5, "lease_principal": -2},
        _balances((110, 118), (64, 70), (76, 80)),
        {"reported_operating_cash_flow": 102, "finance_cost_added_back": 3, "current_tax_expense": 20, "income_taxes_paid": -20},
    ),
    _actual(
        2025,
        {"net_income": 60, "net_income_nci": 3, "da_ppe": 26, "da_intangibles": 5, "da_right_of_use": 3,
         "noncash_stock_compensation": 5, "noncash_deferred_tax": 1, "noncash_loss_on_disposal_of_equipment": 1,
         "capex_ppe": -35, "capex_intangibles": -5, "lease_principal": -3,
         # Shown beside FCF; capex stays gross.
         "asset_sale_proceeds": 2},
        _balances((118, 125), (70, 72), (80, 85)),
        {"reported_operating_cash_flow": 99, "finance_cost_added_back": 4, "current_tax_expense": 22, "income_taxes_paid": -24},
        {SHARE_CLASS: 100},
    ),
)

# The example states per projected year: net income, D&A, stock compensation, deferred tax, closing
# working capital, capex, lease principal and net borrowing. The house lines need D&A and capex per
# asset class and working capital per account, so each total is split here. The splits are invented;
# only their sums are the example's. Columns: net income; D&A of PP&E, intangibles, right-of-use;
# stock compensation; deferred tax; closing receivables, inventories, payables; capex of PP&E,
# intangibles; lease principal; net borrowing (proceeds less repayments).
_PROJECTED = (
    (2026, 63, (28, 5, 3), 5, 1, (130, 75, 88), (-37, -5), -3, 0),
    (2027, 66, (29, 5, 3), 6, 1, (136, 78, 92), (-38, -6), -3, 10),
    (2028, 70, (30, 6, 3), 6, 1, (142, 82, 96), (-40, -6), -3, 0),
    (2029, 73, (32, 6, 3), 6, 1, (149, 85, 100), (-42, -7), -3, -10),
    (2030, 77, (33, 7, 3), 7, 1, (156, 88, 104), (-44, -7), -3, 0),
)


def _projected_years() -> tuple[Year, ...]:
    built = []
    opening = tuple(int(closing) for _, closing in ACTUAL_YEARS[-1].balances.values())
    for year, income, amortised, stock, deferred, closing, capex, lease, borrowing in _PROJECTED:
        flows = {
            "net_income": income, "da_ppe": amortised[0], "da_intangibles": amortised[1], "da_right_of_use": amortised[2],
            "noncash_stock_compensation": stock, "noncash_deferred_tax": deferred,
            "capex_ppe": capex[0], "capex_intangibles": capex[1], "lease_principal": lease, "net_borrowing": borrowing,
        }
        built.append(_year(year, True, flows, _balances(*zip(opening, closing, strict=True))))
        opening = closing
    return tuple(built)


# The example gives projected years no profit attributable to noncontrolling interests, and
# decision 44 requires none.
PROJECTED_YEARS = _projected_years()

# The annual FCF results the example expects, as the predecessor rows carry them. Columns: derived
# operating cash flow, FCF, FCF after stock-compensation cost, increase in net operating working
# capital net of named movements, closing net operating working capital.
_TOTALS = {
    "FY2023": (77, 40, 36, 8, 98), "FY2024": (99, 59, 54, -2, 108), "FY2025": (97, 54, 49, 4, 112),
    "FY2026": (100, 55, 50, 5, 117), "FY2027": (105, 58, 52, 5, 122), "FY2028": (110, 61, 55, 6, 128),
    "FY2029": (115, 63, 57, 6, 134), "FY2030": (122, 68, 61, 6, 140),
}
# Outputs that repeat a supplied line in its statement sign. A line stated absent counts as zero;
# a line the year neither supplies nor states absent has no result.
_PASSED_THROUGH = (
    "net_income", "net_income_nci", *DA_LINES, *_STANDARD_NONCASH, *MOVEMENTS, "stock_compensation_cash_paid",
    *CAPEX_LINES, "lease_principal", "net_borrowing", "asset_sale_proceeds",
)


def _expected(year: Year) -> dict[str, D]:
    derived, fcf, after_stock_cost, change, closing = (D(value) for value in _TOTALS[year.label])
    out = {name: year.flows[name] for name in _PASSED_THROUGH if name in year.flows}
    out |= {name: D(0) for name in _PASSED_THROUGH if name in year.stated_absent}
    # Named items beyond the standard ones share one result, because a descriptor's outputs are fixed.
    others = [value for name, value in year.flows.items()
              if name.startswith("noncash_") and name not in _STANDARD_NONCASH]
    out[OTHER_NAMED_ITEMS] = sum(others, D(0))
    out |= {
        "owc_change": change, "derived_operating_cash_flow": derived, "fcf": fcf,
        "fcf_after_stock_compensation_cost": after_stock_cost, "closing_operating_working_capital": closing,
    }
    if not year.projected:
        # 1 is "validated": each of the three years ties to its anchors in the example.
        out["validation_status"] = D(1)
    return out


EXPECTED_OUTPUTS = {year.label: _expected(year) for year in (*ACTUAL_YEARS, *PROJECTED_YEARS)}

# The yield's market inputs: the closing price per share on the cutoff date, and the provider's
# market capitalization in millions, which is compared and never used.
CLOSING_PRICE = D("7.60")
PROVIDER_MARKET_CAPITALIZATION = D(765)

# The valuation's stated inputs.
COST_OF_EQUITY = D("0.09")
TERMINAL_GROWTH = D("0.02")
DEBT_AT_VALUATION_DATE = D(100)
NONCONTROLLING_INTEREST_VALUE = D(20)
EXCESS_CASH = D(30)
EXCESS_CASH_BASIS = "analyst estimate of cash above operating needs"

# Invented report pages, by the statement or note the synthetic report prints a figure in.
_PAGES = {
    "net_income": 96, "net_income_nci": 96, "finance_cost_added_back": 100, "current_tax_expense": 127,
    "noncash_deferred_tax": 127, "noncash_stock_compensation": 133, "noncash_impairment": 121,
    "owc_movement_acquired": 140, "reported_operating_cash_flow": 100, "income_taxes_paid": 100,
    "capex_ppe": 100, "capex_intangibles": 100, "lease_principal": 100, "asset_sale_proceeds": 100,
}


def page_of(figure: str) -> int:
    """The invented page of the synthetic annual report that prints the figure."""
    if figure in _PAGES:
        return _PAGES[figure]
    if figure.startswith("owc_"):
        return 98
    if figure.startswith("da_"):
        return 121
    if figure.startswith("shares_outstanding."):
        return 136
    return 100


def report_title(year: Year) -> str:
    """The invented title of the synthetic annual report of an actual year."""
    return f"Annual report {year.period_end.year}"
