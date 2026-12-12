"""Freeze annual statement facts and their observed fiscal-year coverage."""

import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from ..contracts.common import parse_financial_date
from ..contracts.equity_capture import CoreStatement, IssuerPerimeter, ProviderFact
from ..contracts.equity_evidence import StatementReadiness
from .issuer_acquisition_fields import STATEMENT_FIELDS
from .issuer_acquisition_http import RouteCapture

STATEMENT_ROUTES: dict[CoreStatement, str] = {
    "income_statement": "/fundamental/income",
    "balance_sheet": "/fundamental/balance",
    "cash_flow": "/fundamental/cash",
}
_DATE_FIELDS = {
    "filing_date": ("filingDate", "fillingDate"),
    "accepted_date": ("acceptedDate",),
}
_CASH_STOCKS = {"cash_at_beginning_of_period", "cash_at_end_of_period"}
_SHARES = {"weighted_average_basic_shares_outstanding", "weighted_average_diluted_shares_outstanding"}
_PER_SHARE = {"basic_earnings_per_share", "diluted_earnings_per_share"}
_DAY = timedelta(days=1)


@dataclass(frozen=True)
class _AnnualRow:
    end: date
    fiscal_period: str
    currency: str
    amounts: dict
    provider_dates: dict


@dataclass(frozen=True)
class StatementHistory:
    ends: tuple[date, ...]
    prior: dict[date, date]
    represented: dict[CoreStatement, set[date]]
    facts: tuple[ProviderFact, ...]

    def readiness(self, observation_date: date) -> tuple[StatementReadiness, ...]:
        dated = tuple(end for end in self.ends if end <= observation_date)
        expected = [dated[-1]] if dated else []
        while expected and len(expected) < 4 and expected[-1] in self.prior:
            expected.append(self.prior[expected[-1]])
        return tuple(self._readiness(statement, observation_date, expected) for statement in STATEMENT_ROUTES)

    def _readiness(
        self, statement: CoreStatement, observation_date: date, expected: list[date],
    ) -> StatementReadiness:
        available = {end for end in self.represented[statement] if end <= observation_date}
        required = 4 if statement == "balance_sheet" else 3
        if not available:
            return StatementReadiness(statement=statement, status="missing", reason="No usable annual facts at cutoff.")
        if len(expected) >= required and available.issuperset(expected[:required]):
            return StatementReadiness(statement=statement, status="ready")
        requirement = (
            "Three consecutive annual closing balances and the first opening balance are required."
            if statement == "balance_sheet"
            else "Three consecutive annual reporting windows with known starts are required."
        )
        return StatementReadiness(statement=statement, status="partial", reason=requirement)


def statement_history(
    captures: dict[CoreStatement, RouteCapture],
    *,
    symbol: str,
    entity_id: str,
    perimeter: IssuerPerimeter,
    observation_date: date,
) -> StatementHistory:
    series = {
        statement: _annual_rows(capture, symbol, observation_date)
        for statement, capture in captures.items()
    }
    fiscal_periods: dict[date, str] = {}
    for rows in series.values():
        for row in rows:
            if fiscal_periods.setdefault(row.end, row.fiscal_period) != row.fiscal_period:
                raise ValueError("Statements disagree on the fiscal label of one date.")
    if len(set(fiscal_periods.values())) != len(fiscal_periods):
        raise ValueError("A fiscal year has multiple statement end dates.")
    ends = tuple(sorted(fiscal_periods))
    prior = _prior_ends(ends, fiscal_periods)
    represented: dict[CoreStatement, set[date]] = {name: set() for name in STATEMENT_ROUTES}
    facts: list[ProviderFact] = []
    for statement, rows in series.items():
        provenance = captures[statement].provenance() | {"entity_id": entity_id, "perimeter": perimeter}
        for row in rows:
            opening = prior.get(row.end)
            if statement != "balance_sheet" and opening is None:
                continue
            emitted = _statement_facts(statement, row, opening, provenance)
            if emitted:
                represented[statement].add(row.end)
                facts.extend(emitted)
    return StatementHistory(ends, prior, represented, tuple(facts))


def _annual_rows(capture: RouteCapture, symbol: str, observation_date: date) -> tuple[_AnnualRow, ...]:
    provenance = _statement_provenance(capture)
    annual: dict[date, _AnnualRow] = {}
    for index, row in enumerate(capture.rows):
        if row.get("symbol") not in (None, symbol):
            raise ValueError("Statement row belongs to another listing.")
        end = parse_financial_date(row.get("period_ending"))
        if row.get("fiscal_period") != "FY" or end > observation_date:
            continue
        year = str(row.get("fiscal_year"))
        if re.fullmatch(r"[0-9]{4}", year) is None:
            raise ValueError("Annual statement row is missing its fiscal label.")
        currency = row.get("reported_currency")
        if not isinstance(currency, str) or re.fullmatch(r"[A-Z]{3}", currency) is None:
            raise ValueError("Annual statement row is missing its reported currency.")
        if end in annual:
            raise ValueError("Duplicate annual date does not identify a unique report version.")
        annual[end] = _AnnualRow(end, f"FY{year}", currency, row, _provider_dates(provenance.get(index), end))
    return tuple(annual[end] for end in sorted(annual))


def _statement_provenance(capture: RouteCapture) -> dict[int, dict]:
    node = capture.extra
    for key in ("results_metadata", "__qopenbb_financial__", "statement_provenance"):
        if node is None:
            return {}
        if not isinstance(node, dict):
            raise ValueError("Invalid statement provenance object.")
        node = node.get(key)
    if node is None:
        return {}
    if not isinstance(node, dict) or not isinstance(node.get("rows"), list):
        raise ValueError("Invalid statement provenance rows.")
    rows = {}
    for row in node["rows"]:
        index = row.get("row_index") if isinstance(row, dict) else None
        if (
            not isinstance(index, Decimal) or not 0 <= index < len(capture.rows)
            or index != index.to_integral_value() or index in rows
        ):
            raise ValueError("Invalid statement provenance row index.")
        statement = capture.rows[int(index)]
        if (row.get("coverage_status") == "conflicting" or row.get("requested_frequency", "annual") != "annual"
                or any(str(row[key]) != str(statement.get(key)) for key in ("fiscal_year", "fiscal_period")
                       if key in row)):
            raise ValueError("Statement metadata conflicts with the annual response.")
        rows[int(index)] = row
    return rows


def _provider_dates(provenance: dict | None, end: date) -> dict:
    if provenance is None:
        return {}
    if parse_financial_date(provenance.get("period_end")) != end:
        raise ValueError("Statement provenance names a different fiscal end.")
    facts = provenance.get("facts")
    if not isinstance(facts, list) or not all(isinstance(fact, dict) for fact in facts):
        raise ValueError("Invalid statement provenance facts.")
    dates = {}
    for fact in facts:
        key = fact.get("semantic_key")
        if isinstance(key, str) and key in _DATE_FIELDS and fact.get("source_field") in _DATE_FIELDS[key]:
            value = fact.get("value")
            name = f"provider_{key}"
            if name in dates or not isinstance(value, str):
                raise ValueError("Invalid statement provenance date.")
            dates[name] = value
    return dates


def _prior_ends(ends: tuple[date, ...], fiscal_periods: dict[date, str]) -> dict[date, date]:
    return {
        end: prior for prior, end in zip(ends, ends[1:])
        if 350 <= (end - prior).days <= 380
        and int(fiscal_periods[end][2:]) == int(fiscal_periods[prior][2:]) + 1
    }


def _statement_facts(
    statement: CoreStatement, row: _AnnualRow, opening: date | None, provenance: dict,
) -> tuple[ProviderFact, ...]:
    common = provenance | row.provider_dates | {
        "statement": statement, "fiscal_period": row.fiscal_period, "sign": "additive",
        "report_id": f"annual.{row.end}", "report_type": "annual",
    }
    return tuple(
        _statement_fact(row, opening, metric, alias, value, common)
        for metric, alias in STATEMENT_FIELDS[statement].items()
        if (value := row.amounts.get(metric)) is not None
    )


def _statement_fact(
    row: _AnnualRow, opening: date | None, metric: str, alias: str, value: object, common: dict,
) -> ProviderFact:
    if not isinstance(value, Decimal):
        raise ValueError("Statement amount is not a JSON number.")
    is_stock = common["statement"] == "balance_sheet" or metric in _CASH_STOCKS
    unit = "shares" if metric in _SHARES else "currency_per_share" if metric in _PER_SHARE else "currency"
    return ProviderFact(
        metric_id=metric, original_label=alias, value=value,
        unit=unit, currency=None if unit == "shares" else row.currency,
        quantity="stock" if is_stock else "flow",
        period_kind="balance_date" if is_stock else "fiscal_year",
        period_start=opening + _DAY if opening is not None and not is_stock else None,
        period_end=opening if metric == "cash_at_beginning_of_period" else row.end,
        **common,
    )
