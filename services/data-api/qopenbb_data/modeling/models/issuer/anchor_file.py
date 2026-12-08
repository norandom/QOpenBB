"""The anchor file of one issuer report, parsed into anchor rows for `issuer_annual_fcf@1`.

An anchor is a figure typed from the issuer's own report, with report and page,
against which the report checks compare a supplied statement line. One plain
TOML file holds the anchors of one issuer and one fiscal year: the rounding
unit of the report and, per figure, its name, the value as printed, its unit,
the report and page, optionally the report's publication date, and for a
balance the balance date `as_of`. This module is a support module of
`issuer_annual_fcf@1` and no method of its own: it turns the file into the
`issuer_report` rows of the `anchors` table, and the method and its reference
read those rows and never the file.

The file names no issuer and no period. The caller states them: the issuer,
the fiscal period and its dates, and for an interim report the report type
and its cumulative interval. Every other field of a row comes from the file.

A value keeps the sign the report prints (decision 42). The parser never flips
a sign and does not judge whether a sign is legitimate for its line; that is
the line check's. The kind of a figure follows from its name alone. The names
and kinds below are typed from the accepted input-mapping.md and are not
shared with the method's reading of house lines, so that a change of one is
not silently a change of the other.

A file that cannot be read truthfully is refused as a whole, with one reason
per fault naming the figure or field, and no row is returned. An anchor file
holds no receipt, hash, review or approval record (decision 1) and names no
regulator filing: no SEC or EDGAR source, form type or accession number
(decision 25). The guarantee is the closed list of fields: a figure has the
seven fields of the format and nothing else, so no filing locator has a place.
The check of the texts catches common spellings of a filing in a name or a
report title as defence in depth; it is no guarantee, and a spelling it does
not know passes (decision 70).

One file is one report, so it has one publication date: either every figure
states the same `published` date or none states one (decision 69). Report
titles are free text.

Follows section 3 of design-annual-fcf.md and "Anchors, named items and share
counts" of input-mapping.md.
"""

import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from decimal import Decimal
from typing import Any

from pydantic import ValidationError

from ...contracts.inputs import FinancialContext, Transformation
from ...contracts.v2.inputs import ObservationV2

REPORT_TYPES = ("annual", "half_year", "quarterly")
# The power of ten each scale word of a unit text stands for.
SCALE_WORDS = {"units": 0, "thousand": 3, "million": 6, "billion": 9}
_FIELDS = ("name", "value", "unit", "report", "page", "published", "as_of")
_REQUIRED = ("value", "unit", "report", "page")
_UNIT_TEXTS = "'<currency> <scale word>', 'shares' or '<scale word> shares' (units, thousand, million, billion)"

# The kind of each house line and each anchor-only figure: how its printed sign is read
# (decision 42). A balance is a stock on its balance date; every other kind is a flow of the period.
_KINDS = {name: kind for kind, names in {
    "profit": ("net_income", "net_income_nci", "discontinued_operations"),
    "expense": ("da_ppe", "da_intangibles", "da_right_of_use", "noncash_stock_compensation",
                "noncash_stock_compensation_cash_settled", "noncash_deferred_tax", "noncash_impairment",
                "owc_write_down", "finance_cost_added_back", "current_tax_expense"),
    "balance": ("owc_trade_receivables", "owc_inventories", "owc_prepaid", "owc_trade_payables", "owc_accruals",
                "owc_contract_liabilities"),
    "movement": ("owc_movement_acquired", "owc_movement_disposed", "owc_movement_translation",
                 "owc_movement_reclassified"),
    "flow": ("stock_compensation_cash_paid", "capex_ppe", "capex_intangibles", "lease_principal", "net_borrowing",
             "asset_sale_proceeds", "acquisitions", "business_disposals", "reported_operating_cash_flow",
             "income_taxes_paid", "dividends_received_investing"),
}.items() for name in names}
_SHARES = "shares_outstanding"
# A non-cash item the report names has its own name under this prefix. These names are never
# one: the first is the provider's lump and the aggregate output, the others are cash costs
# or stay in net income (decision 60).
_NAMED_ITEM = re.compile(r"noncash_[^\s@]+")
_NOT_NAMED_ITEMS = frozenset({
    "noncash_other_named_items", "noncash_operating_lease_cost", "noncash_lease_cost", "noncash_interest_expense",
    "noncash_interest_paid", "noncash_finance_cost", "noncash_current_tax_expense", "noncash_income_taxes_paid",
})
_DECIMAL = re.compile(r"-?[0-9]+(?:\.[0-9]+)?")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_RECORD_FIELD = re.compile(r"receipt|hash|sha[0-9]|digest|checksum|review|approv")
_REGULATOR_FIELD = frozenset({"sec", "edgar", "form", "accession", "cik"})
# The regulator, its filing system, a form type such as 10-K, 10 K, 20-F or 10-KT, written with a
# hyphen, a non-breaking hyphen, a space or nothing, or an accession number.
_REGULATOR_TEXT = re.compile(
    r"(?<![a-z0-9])(?:sec|edgar|(?:10|20|40|8|6)[-\u2011 ]?[kqf](?:t|sb|405)?|[0-9]{10}-[0-9]{2}-[0-9]{6})(?![a-z0-9])",
    re.IGNORECASE)

# A unit as a row states it: `currency` or `shares`, the currency of a monetary unit, the scale.
Unit = tuple[str, str | None, int]


class AnchorFileRefused(ValueError):
    """The anchor file cannot be read truthfully; `reasons` names every fault found."""

    def __init__(self, reasons: list[str]) -> None:
        self.reasons = tuple(reasons)
        super().__init__("; ".join(self.reasons))


@dataclass(frozen=True)
class _Period:
    """What the file does not say: whose report it is and which period the report covers."""

    entity_id: str
    fiscal_period: str
    period_start: date
    period_end: date
    report_type: str

    @property
    def report_id(self) -> str:
        return f"{self.report_type}.{self.period_end.isoformat()}"


def parse_anchor_file(text: str, *, entity_id: str, fiscal_period: str, period_start: date, period_end: date,
                      report_type: str = "annual") -> tuple[ObservationV2, ...]:
    """Return the anchor rows the file states, in record ID order, or refuse the whole file.

    `period_start` and `period_end` are the fiscal year of an annual report and the
    cumulative interval of an interim report (`half_year` or `quarterly`). The rows
    do not depend on the order of the figures in the file.
    """
    if report_type not in REPORT_TYPES:
        raise ValueError("the report type is annual, half_year or quarterly")
    # A fault of the caller is named once here, not once per figure as a fault of the file.
    for argument, stated_id in (("entity_id", entity_id), ("fiscal_period", fiscal_period)):
        if not isinstance(stated_id, str) or not stated_id.strip():
            raise ValueError(f"'{argument}' must be a non-empty identifier")
    if type(period_start) is not date or type(period_end) is not date or period_start > period_end:
        raise ValueError("'period_start' and 'period_end' must be calendar dates, the start on or before the end")
    try:
        stated = tomllib.loads(text)
    except tomllib.TOMLDecodeError as fault:
        raise AnchorFileRefused([f"the anchor file is not valid TOML: {fault}"]) from fault
    return _rows(stated, _Period(entity_id, fiscal_period, period_start, period_end, report_type))


def _rows(stated: Mapping[str, Any], period: _Period) -> tuple[ObservationV2, ...]:
    reasons = _field_faults(stated, ("rounding_unit", "figure"), "the anchor file", "top-level key")
    rounding = _rounding_unit(stated, reasons)
    figures = stated.get("figure", [])
    if not isinstance(figures, list):
        reasons.append("'figure' must be a list of tables, each written under [[figure]]")
    elif not figures:
        reasons.append("the anchor file states no figure")
    rows: dict[str, ObservationV2] = {}
    for index, entry in enumerate(figures if isinstance(figures, list) else (), start=1):
        row, faults = _figure_row(index, entry, period, rounding)
        if row is not None and row.record_id in rows:
            dated = f" for {row.observation_date.isoformat()}" if row.context.quantity == "stock" else ""
            faults = [f"figure '{entry['name']}' is stated twice{dated}"]
        elif row is not None:
            rows[row.record_id] = row
        reasons += faults
    stamps = {row.published_at for row in rows.values()}
    if len(stamps) > 1:
        reasons.append(_two_publication_dates(stamps))
    if reasons or rounding is None:
        raise AnchorFileRefused(reasons)
    # One file is one report (decision 69), so the rounding unit carries the report's date too.
    context = FinancialContext(unit="currency", currency=rounding[1], scale=rounding[2], period_end=period.period_end,
                               fiscal_period=period.fiscal_period, frequency=period.report_type)
    unit_row = _row(period, "rounding_unit", Decimal(1), context, stamps.pop() if len(stamps) == 1 else None, ())
    return tuple(sorted((unit_row, *rows.values()), key=lambda row: row.record_id))


def _two_publication_dates(stamps: set[datetime | None]) -> str:
    """Why the `published` fields contradict one report with one publication date (decision 69)."""
    dates = " and ".join(sorted(stamp.date().isoformat() for stamp in stamps if stamp is not None))
    if None in stamps:
        return f"'published' is stated by some figures ({dates}) and not by others; one file is one report"
    return f"'published' states different dates for one report: {dates}"


def _field_faults(table: Mapping[str, Any], known: tuple[str, ...], label: str, noun: str) -> list[str]:
    """Why the keys and texts of one table are refused: a record field, a regulator filing, an unknown key."""
    faults = []
    for key, value in table.items():
        lowered = key.lower()
        if _RECORD_FIELD.search(lowered):
            faults.append(f"'{key}' is a receipt, hash, review or approval field, which an anchor file never holds; "
                          f"found in {label}")
        elif _REGULATOR_FIELD & set(re.split(r"[^a-z0-9]+", lowered)):
            faults.append(f"'{key}' names a regulator filing, which is never a source of an anchor; found in {label}")
        elif key not in known:
            faults.append(f"{label} has the unknown {noun} '{key}'")
        # A unit text is three capital letters and a scale word and names no source.
        if isinstance(value, str) and key not in ("value", "unit", "rounding_unit") and _REGULATOR_TEXT.search(value):
            faults.append(f"'{key}' of {label} names a regulator filing, which is never a source of an anchor")
    return faults


def _unit(text: object) -> Unit | None:
    """Read a unit text: `<currency> <scale word>`, `shares` or `<scale word> shares`."""
    words = text.split(" ") if isinstance(text, str) else []
    if words == ["shares"]:
        return ("shares", None, 0)
    if len(words) != 2:
        return None
    if words[1] == "shares" and words[0] in SCALE_WORDS:
        return ("shares", None, SCALE_WORDS[words[0]])
    if re.fullmatch(r"[A-Z]{3}", words[0]) and words[1] in SCALE_WORDS:
        return ("currency", words[0], SCALE_WORDS[words[1]])
    return None


def _rounding_unit(stated: Mapping[str, Any], reasons: list[str]) -> tuple[str, str, int] | None:
    """The presentation unit u of the report, in which the rounding band is judged; always monetary."""
    text = stated.get("rounding_unit")
    unit = _unit(text)
    if "rounding_unit" not in stated:
        reasons.append("'rounding_unit' is missing: the file states the presentation unit of the report")
    elif not isinstance(text, str):
        reasons.append("'rounding_unit' must be a text such as 'EUR million'")
    elif unit is None or unit[1] is None:
        reasons.append(f"rounding unit '{text}' is not '<currency> <scale word>' (units, thousand, million, billion)")
    else:
        return (text, unit[1], unit[2])
    return None


def _kind_of(name: str) -> tuple[str | None, list[str]]:
    """The kind the figure's name fixes, or why the name is not a figure of the mapping."""
    if name in _KINDS:
        return _KINDS[name], []
    if name.startswith(_SHARES):
        if re.fullmatch(_SHARES + r"\.[^\s@]+", name):
            return "balance", []
        return None, [f"share count '{name}' names no share class; the figure is '{_SHARES}.<class>'"]
    if _NAMED_ITEM.fullmatch(name) and name not in _NOT_NAMED_ITEMS:
        return "expense", []
    return None, [f"'{name}' is neither a house line nor an anchor figure of the input mapping"]


def _unit_faults(name: str, text: object, rounding: tuple[str, str, int] | None) -> list[str]:
    unit = _unit(text)
    if unit is None:
        return [f"unit '{text}' of figure '{name}' is not {_UNIT_TEXTS}"]
    if name.startswith(_SHARES):
        # A share count is no monetary figure, so the rounding unit does not bind it.
        return [] if unit[0] == "shares" else [
            f"share count '{name}' is in '{text}' and a count is in 'shares' or '<scale word> shares'"]
    if unit[0] == "shares":
        return [f"figure '{name}' is in '{text}' and a monetary figure is in a currency"]
    if rounding is not None and unit[1:] != rounding[1:]:
        return [f"figure '{name}' is in '{text}' and the rounding unit is '{rounding[0]}'"]
    return []


def _date(entry: Mapping[str, Any], key: str, label: str, faults: list[str]) -> date | None:
    text = entry.get(key)
    try:
        if isinstance(text, str) and _DATE.fullmatch(text):
            return date.fromisoformat(text)
    except ValueError:
        pass
    if key in entry:
        faults.append(f"'{key}' of {label} must be a date written 'YYYY-MM-DD'")
    return None


def _entry_faults(entry: Mapping[str, Any], name: str, kind: str | None,
                  rounding: tuple[str, str, int] | None) -> list[str]:
    """Why the fields of one figure cannot be read; the two dates are read apart."""
    label = f"figure '{name}'"
    faults = _field_faults(entry, _FIELDS, label, "field")
    faults += [f"{label} has no '{key}'" for key in _REQUIRED if key not in entry]
    value, page, report = entry.get("value"), entry.get("page"), entry.get("report")
    if "value" in entry and not isinstance(value, str):
        faults.append(f"'value' of {label} must be the printed number as text, such as \"1234\"")
    elif "value" in entry and not _DECIMAL.fullmatch(value):
        faults.append(f"value '{value}' of {label} is not a decimal number as printed, in statement sign")
    if "unit" in entry:
        faults += _unit_faults(name, entry["unit"], rounding)
    if "report" in entry and not (isinstance(report, str) and report.strip()):
        faults.append(f"'report' of {label} must be the title of the report")
    if "page" in entry and not (type(page) is int and page >= 1):
        faults.append(f"'page' of {label} must be a whole page number")
    if kind == "balance" and "as_of" not in entry:
        faults.append(f"balance '{name}' has no 'as_of', the balance date that tells opening from closing")
    if kind not in (None, "balance") and "as_of" in entry:
        faults.append(f"{label} carries 'as_of', which only a balance has; its kind is {kind}")
    return faults


def _figure_row(index: int, entry: Any, period: _Period,
                rounding: tuple[str, str, int] | None) -> tuple[ObservationV2 | None, list[str]]:
    """One figure as its anchor row, or the reasons it cannot become one."""
    if not isinstance(entry, Mapping):
        return None, [f"figure {index} is not a table"]
    name = entry.get("name")
    if not isinstance(name, str) or not name.strip():
        return None, [f"figure {index} has no 'name'"] + _field_faults(entry, _FIELDS, f"figure {index}", "field")
    kind, faults = _kind_of(name)
    faults += _entry_faults(entry, name, kind, rounding)
    as_of = _date(entry, "as_of", f"figure '{name}'", faults)
    published = _date(entry, "published", f"figure '{name}'", faults)
    if faults:
        return None, faults
    unit, currency, scale = _unit(entry["unit"]) or ("", None, 0)
    shared = {"unit": unit, "currency": currency, "scale": scale, "basis": kind,
              "fiscal_period": period.fiscal_period, "frequency": period.report_type}
    cited = (Transformation(transformation_id="issuer_report_citation", version="1",
                            description=f"report={entry['report']}; page={entry['page']}"),)
    try:
        context = (
            FinancialContext(quantity="flow", period_start=period.period_start, period_end=period.period_end, **shared)
            if as_of is None else FinancialContext(quantity="stock", period_end=as_of, **shared)
        )
        # A report states a date, not a time: 00:00:00 UTC of it is the claimed instant (decision 45).
        stamp = None if published is None else datetime.combine(published, time(), tzinfo=UTC)
        return _row(period, name, Decimal(entry["value"]), context, stamp, cited), []
    except ValidationError as fault:
        return None, [f"figure '{name}' cannot be stated as a row: {fault.errors()[0]['msg']}"]


def _row(period: _Period, name: str, value: Decimal, context: FinancialContext, published_at: datetime | None,
         cited: tuple[Transformation, ...]) -> ObservationV2:
    metric_id = f"{name}@{period.report_id}"
    return ObservationV2(
        record_id=f"anchor.{metric_id}.{context.period_end.isoformat()}", entity_id=period.entity_id,
        metric_id=metric_id, observation_date=context.period_end, context=context, value=value, category="raw",
        capture="issuer_report", published_at=published_at, source_record_id=period.report_id, transformations=cited,
    )
