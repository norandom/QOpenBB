"""An issuer's anchor file is parsed into the anchor rows of the input mapping.

The file is typed from the issuer's own report: the rounding unit and, per figure,
name, printed value, unit, report, page, an optional publication date and the
balance date of a balance. The parser turns it into `issuer_report` rows and adds
nothing the file or the year being checked does not state. It refuses a file that
cannot be read truthfully and names the figure or field in each reason.

Every figure here is invented and belongs to no issuer.
"""

import ast
import json
from datetime import UTC, date, datetime
from decimal import Decimal as D
from pathlib import Path
from unittest import mock

import pytest
from fixtures import issuer_example_data as data
from fixtures import issuer_example_tables as tables
from fixtures.issuer_example_rows import Report
from qopenbb_data.modeling.models.issuer.anchor_file import AnchorFileRefused, parse_anchor_file

ROOT = Path(__file__).resolve().parents[2]
MODELING = ROOT / "services/data-api/qopenbb_data/modeling"
ANCHOR_FILES = Path(__file__).parent / "fixtures/issuer-anchors/synthetic-issuer-a"
IDENTITY = tables.EXAMPLE_IDENTITY
Y1, Y2, Y3 = data.ACTUAL_YEARS


def file_text(year):
    return (ANCHOR_FILES / f"fy{year.period_end.year}.toml").read_text(encoding="utf-8")


def parse(text, year=Y3, **changed):
    stated = {"entity_id": IDENTITY.entity_id, "fiscal_period": year.label,
              "period_start": year.period_start, "period_end": year.period_end}
    return parse_anchor_file(text, **(stated | changed))


def figure(name="net_income", value="60", unit="XTS million", report="Annual report 2025", page=96, **more):
    """One figure of a file; a field set to None is left out, and extra fields are written as given."""
    return {key: item for key, item in
            {"name": name, "value": value, "unit": unit, "report": report, "page": page, **more}.items()
            if item is not None}


def document(*figures, rounding_unit="XTS million", head=""):
    """The text of an anchor file; `head` holds extra top-level lines."""
    lines = [head] if head else []
    if rounding_unit is not None:
        lines.append(f"rounding_unit = {json.dumps(rounding_unit)}")
    for item in figures:
        lines += ["", "[[figure]]", *(f"{key} = {json.dumps(value)}" for key, value in item.items())]
    return "\n".join(lines) + "\n"


def named(rows, name):
    (row,) = [row for row in rows if row.metric_id.partition("@")[0] == name]
    return row


def refusal(text, **changed):
    with pytest.raises(AnchorFileRefused) as caught:
        parse(text, **changed)
    assert caught.value.reasons and str(caught.value) == "; ".join(caught.value.reasons)
    return caught.value.reasons


# The example's files


@pytest.mark.parametrize("year", data.ACTUAL_YEARS, ids=lambda year: year.label)
def test_each_example_file_parses_to_exactly_the_builder_anchor_rows(year):
    rows = parse(file_text(year), year)
    assert rows == tables.anchor_rows(IDENTITY, year)
    assert rows == next(item for item in tables.actual_year_snapshot(IDENTITY, year).tables
                        if item.table_id == "anchors").rows
    assert {(row.capture, row.category, row.published_at) for row in rows} == {("issuer_report", "raw", None)}


@pytest.mark.parametrize("year", data.ACTUAL_YEARS, ids=lambda year: year.label)
def test_the_parser_reads_the_text_it_is_given_and_opens_no_file(year):
    # Decision 68: the parser is a pure text parser of the file's content. The file is read here, before the
    # parser runs; while it runs, any opening of a file fails the test.
    text = file_text(year)
    with mock.patch("builtins.open", side_effect=AssertionError("the parser opened a file")):
        rows = parse(text, year)
    assert rows == tables.anchor_rows(IDENTITY, year)


def test_the_year_three_share_count_is_one_hundred_million_shares_on_the_balance_date():
    shares = named(parse(file_text(Y3)), "shares_outstanding.ordinary")
    assert shares == tables.share_count_rows(IDENTITY, Y3)[0]
    assert (shares.value, shares.context.unit, shares.context.currency, shares.context.scale) == (D(100), "shares", None, 6)
    assert (shares.context.basis, shares.context.quantity, shares.observation_date) == ("balance", "stock", Y3.period_end)
    assert not [row for row in parse(file_text(Y1), Y1) if row.metric_id.startswith("shares_outstanding.")]


def test_the_rows_do_not_depend_on_the_order_of_the_figures_in_the_file():
    head, *blocks = file_text(Y3).split("[[figure]]")
    reordered = head + "".join("[[figure]]" + block.rstrip("\n") + "\n\n" for block in reversed(blocks))
    assert reordered != file_text(Y3)
    assert parse(reordered) == parse(file_text(Y3)) == tables.anchor_rows(IDENTITY, Y3)
    assert parse(file_text(Y3)) == parse(file_text(Y3))


def test_a_value_keeps_the_sign_the_report_prints():
    # Decision 42: a payment is a negative flow and nothing flips it.
    assert named(parse(file_text(Y3)), "income_taxes_paid").value == D(-24)
    # Whether a sign is legitimate for the line is judged by the line check, not by the parser.
    rows = parse(document(figure("da_ppe", "-5"), figure("capex_ppe", "7.50")))
    assert (named(rows, "da_ppe").value, named(rows, "capex_ppe").value) == (D(-5), D("7.5"))


# Publication date


def test_a_supplied_publication_date_is_the_claimed_instant_at_midnight_utc():
    published = Report(kind="annual", period_end=Y3.period_end, title=data.report_title(Y3), published=date(2026, 2, 20))
    dated = "\n".join(line + '\npublished = "2026-02-20"' if line.startswith("page = ") else line
                      for line in file_text(Y3).splitlines())
    rows = parse(dated)
    assert rows == tables.anchor_rows(IDENTITY, Y3, report=published)
    assert {row.published_at for row in rows} == {datetime(2026, 2, 20, tzinfo=UTC)}


def test_a_file_whose_figures_all_state_one_date_or_none_is_one_report():
    # Decision 69: one file is one report, so the rounding unit carries the report's date too.
    dated = parse(document(figure(published="2026-02-20"), figure("da_ppe", "26", published="2026-02-20")))
    assert {row.published_at for row in dated} == {datetime(2026, 2, 20, tzinfo=UTC)} and len(dated) == 3
    undated = parse(document(figure(), figure("da_ppe", "26")))
    assert {row.published_at for row in undated} == {None} and len(undated) == 3


def test_two_publication_dates_in_one_file_are_refused_with_the_field_and_the_dates():
    reasons = refusal(document(figure(published="2026-02-21"), figure("da_ppe", "26", published="2026-02-20"),
                               figure("capex_ppe", "-7", published="2026-02-20")))
    assert reasons == ("'published' states different dates for one report: 2026-02-20 and 2026-02-21",)


def test_a_publication_date_on_only_some_figures_is_refused_with_the_field_and_the_date():
    reasons = refusal(document(figure(published="2026-02-20"), figure("da_ppe", "26")))
    assert reasons == ("'published' is stated by some figures (2026-02-20) and not by others; one file is one report",)
    # Report titles stay free: two titles in one file are no fault.
    assert parse(document(figure(), figure("da_ppe", "26", report="Annual report 2025, notes")))


# Units


@pytest.mark.parametrize(("word", "scale"), [("units", 0), ("thousand", 3), ("million", 6), ("billion", 9)])
def test_every_scale_word_is_read_for_money_and_for_share_counts(word, scale):
    count = figure("shares_outstanding.ordinary", "100", f"{word} shares", as_of="2025-12-31")
    rows = parse(document(figure(unit=f"XTS {word}"), count, rounding_unit=f"XTS {word}"))
    for name, expected in (("net_income", ("currency", "XTS", scale)), ("rounding_unit", ("currency", "XTS", scale)),
                           ("shares_outstanding.ordinary", ("shares", None, scale))):
        context = named(rows, name).context
        assert (context.unit, context.currency, context.scale) == expected


def test_a_share_count_without_a_scale_word_is_in_single_shares():
    count = figure("shares_outstanding.preference", "2500", "shares", as_of="2025-12-31")
    context = named(parse(document(count)), "shares_outstanding.preference").context
    assert (context.unit, context.currency, context.scale) == ("shares", None, 0)


def test_the_rounding_unit_is_one_row_of_value_one_without_a_kind_or_a_citation():
    unit = named(parse(document(figure())), "rounding_unit")
    assert (unit.record_id, unit.value) == ("anchor.rounding_unit@annual.2025-12-31.2025-12-31", D(1))
    assert (unit.context.basis, unit.context.quantity, unit.transformations) == (None, "unknown", ())
    assert (unit.observation_date, unit.context.period_end, unit.context.period_start) == (Y3.period_end, Y3.period_end, None)


# Kinds, dates and the citation


@pytest.mark.parametrize(("name", "kind"), [
    ("net_income", "profit"), ("net_income_nci", "profit"), ("discontinued_operations", "profit"),
    ("da_right_of_use", "expense"), ("noncash_impairment", "expense"), ("noncash_interest_accretion", "expense"),
    ("owc_write_down", "expense"), ("finance_cost_added_back", "expense"), ("current_tax_expense", "expense"),
    ("owc_movement_translation", "movement"), ("lease_principal", "flow"), ("net_borrowing", "flow"),
    ("acquisitions", "flow"), ("reported_operating_cash_flow", "flow"), ("income_taxes_paid", "flow"),
    ("dividends_received_investing", "flow"),
])
def test_a_figure_without_a_balance_date_is_a_flow_of_the_year_with_the_kind_its_name_fixes(name, kind):
    row = named(parse(document(figure(name, "4", page=12))), name)
    context = row.context
    assert (context.basis, context.quantity, context.frequency, context.fiscal_period) == (kind, "flow", "annual", "FY2025")
    assert (context.period_start, context.period_end, row.observation_date) == (Y3.period_start, Y3.period_end, Y3.period_end)
    assert (row.record_id, row.source_record_id) == (f"anchor.{name}@annual.2025-12-31.2025-12-31", "annual.2025-12-31")
    (cited,) = row.transformations
    assert (cited.transformation_id, cited.version, cited.description) == (
        "issuer_report_citation", "1", "report=Annual report 2025; page=12")


def test_opening_and_closing_balance_are_two_figures_of_one_name_told_apart_by_their_dates():
    opening = figure("owc_prepaid", "8", as_of="2024-12-31")
    rows = parse(document(figure("owc_prepaid", "9", as_of="2025-12-31"), opening))
    first, second = [row for row in rows if row.metric_id == "owc_prepaid@annual.2025-12-31"]
    assert (first.value, first.observation_date, first.context.period_end) == (D(8), date(2024, 12, 31), date(2024, 12, 31))
    assert (second.value, second.observation_date) == (D(9), Y3.period_end)
    assert {(row.context.basis, row.context.quantity, row.context.period_start, row.context.fiscal_period)
            for row in (first, second)} == {("balance", "stock", None, "FY2025")}


# Interim files


@pytest.mark.parametrize(("report_type", "start", "end", "cumulative"), [
    ("quarterly", date(2026, 1, 1), date(2026, 3, 31), "14"),
    ("half_year", date(2026, 1, 1), date(2026, 6, 30), "29"),
])
def test_an_interim_file_carries_the_interim_report_its_frequency_and_its_cumulative_interval(
        report_type, start, end, cumulative):
    text = document(figure("net_income", cumulative, report="Interim report 2026", page=7),
                    figure("owc_inventories", "41", report="Interim report 2026", page=9, as_of=end.isoformat()))
    rows = parse(text, fiscal_period="FY2026", period_start=start, period_end=end, report_type=report_type)
    report_id = f"{report_type}.{end.isoformat()}"
    assert {row.source_record_id for row in rows} == {report_id}
    assert {row.context.frequency for row in rows} == {report_type}
    income = named(rows, "net_income")
    assert (income.metric_id, income.value) == (f"net_income@{report_id}", D(cumulative))
    assert (income.context.quantity, income.context.period_start, income.context.period_end) == ("flow", start, end)
    assert (income.context.fiscal_period, income.observation_date) == ("FY2026", end)
    balance = named(rows, "owc_inventories")
    assert (balance.context.quantity, balance.context.period_start, balance.observation_date) == ("stock", None, end)
    assert named(rows, "rounding_unit").record_id == f"anchor.rounding_unit@{report_id}.{end.isoformat()}"


def test_a_report_type_outside_the_three_of_the_mapping_is_an_error_of_the_caller():
    with pytest.raises(ValueError, match="annual, half_year or quarterly"):
        parse(document(figure()), report_type="monthly")


@pytest.mark.parametrize(("changed", "named_argument"), [
    ({"entity_id": ""}, "entity_id"), ({"entity_id": " "}, "entity_id"), ({"entity_id": None}, "entity_id"),
    ({"fiscal_period": ""}, "fiscal_period"), ({"fiscal_period": 2025}, "fiscal_period"),
    ({"period_start": "2025-01-01"}, "period_start"), ({"period_end": datetime(2025, 12, 31)}, "period_end"),
    ({"period_start": date(2026, 1, 1)}, "period_start"),
])
def test_a_fault_of_the_caller_is_named_once_and_is_no_refusal_of_the_file(changed, named_argument):
    with pytest.raises(ValueError, match=named_argument) as caught:
        parse(file_text(Y3), **changed)
    assert not isinstance(caught.value, AnchorFileRefused)


# Refusals

BALANCE = {"as_of": "2025-12-31"}
REFUSED = {
    "not TOML": ('rounding_unit = "XTS million\n', "not valid TOML"),
    "unknown top-level key": (document(figure(), head='issuer = "SYNTHETIC-ISSUER-A"'), "top-level key 'issuer'"),
    "figure is not a list of tables": ('rounding_unit = "XTS million"\nfigure = "net_income"\n', "'figure' must be a list"),
    "figure entry is not a table": ('rounding_unit = "XTS million"\nfigure = [1]\n', "figure 1 is not a table"),
    "no figure": ('rounding_unit = "XTS million"\n', "states no figure"),
    "missing rounding unit": (document(figure(), rounding_unit=None), "'rounding_unit' is missing"),
    "rounding unit is a number": ("rounding_unit = 1\n" + document(figure(), rounding_unit=None), "'rounding_unit' must be a text"),
    "rounding unit of unknown text": (document(figure(), rounding_unit="XTS millions"), "rounding unit 'XTS millions'"),
    "rounding unit in shares": (document(figure(), rounding_unit="million shares"), "rounding unit 'million shares'"),
    "missing name": (document(figure(name=None)), "figure 1 has no 'name'"),
    "missing value": (document(figure(value=None)), "figure 'net_income' has no 'value'"),
    "missing unit": (document(figure(unit=None)), "figure 'net_income' has no 'unit'"),
    "missing report": (document(figure(report=None)), "figure 'net_income' has no 'report'"),
    "missing page": (document(figure(page=None)), "figure 'net_income' has no 'page'"),
    "empty report title": (document(figure(report=" ")), "'report' of figure 'net_income'"),
    "page as text": (document(figure(page="96")), "'page' of figure 'net_income'"),
    "page zero": (document(figure(page=0)), "'page' of figure 'net_income'"),
    "value as a number": (document(figure(value=60)), "'value' of figure 'net_income' must be the printed number as text"),
    "value with a thousands separator": (document(figure(value="1,234")), "value '1,234' of figure 'net_income'"),
    "value in parentheses": (document(figure(value="(24)")), "value '(24)' of figure 'net_income'"),
    "value with an exponent": (document(figure(value="1e3")), "value '1e3' of figure 'net_income'"),
    "value that is no number": (document(figure(value="NaN")), "value 'NaN' of figure 'net_income'"),
    "value beyond the contract": (document(figure(value="1" + "0" * 40)), "figure 'net_income'"),
    "unknown scale word": (document(figure(unit="XTS mn")), "unit 'XTS mn' of figure 'net_income'"),
    "lower-case currency": (document(figure(unit="xts million")), "unit 'xts million' of figure 'net_income'"),
    "unit without a currency": (document(figure(unit="million")), "unit 'million' of figure 'net_income'"),
    "duplicate flow": (document(figure(), figure(value="61")), "figure 'net_income' is stated twice"),
    "duplicate balance date": (
        document(figure("owc_prepaid", "8", **BALANCE), figure("owc_prepaid", "9", **BALANCE)),
        "figure 'owc_prepaid' is stated twice for 2025-12-31"),
    "another scale than the rounding unit": (
        document(figure(unit="XTS thousand")), "figure 'net_income' is in 'XTS thousand' and the rounding unit is 'XTS million'"),
    "another currency than the rounding unit": (
        document(figure(unit="XTA million")), "figure 'net_income' is in 'XTA million' and the rounding unit is 'XTS million'"),
    "unknown name": (document(figure("revenue")), "'revenue' is neither a house line nor an anchor figure"),
    "rounding unit as a figure": (document(figure("rounding_unit", "1")), "'rounding_unit' is neither a house line"),
    "provider lump": (document(figure("noncash_other_named_items")), "'noncash_other_named_items' is neither a house line"),
    "cash cost under a non-cash name": (document(figure("noncash_interest_paid")), "'noncash_interest_paid' is neither a house line"),
    "named item without a name": (document(figure("noncash_")), "'noncash_' is neither a house line"),
    "name with a report suffix": (document(figure("net_income@annual.2025-12-31")), "is neither a house line"),
    "balance without a date": (document(figure("owc_inventories", "40")), "balance 'owc_inventories' has no 'as_of'"),
    "share count without a date": (
        document(figure("shares_outstanding.ordinary", "100", "million shares")),
        "balance 'shares_outstanding.ordinary' has no 'as_of'"),
    "balance date on a flow": (document(figure(**BALANCE)), "figure 'net_income' carries 'as_of', which only a balance has; its kind is profit"),
    "balance date that is no date": (
        document(figure("owc_inventories", "40", as_of="31.12.2025")), "'as_of' of figure 'owc_inventories'"),
    "publication date that is no date": (document(figure(published="February 2026")), "'published' of figure 'net_income'"),
    "share count without its class": (
        document(figure("shares_outstanding", "100", "million shares", **BALANCE)), "share count 'shares_outstanding' names no share class"),
    "share count with an empty class": (
        document(figure("shares_outstanding.", "100", "million shares", **BALANCE)), "share count 'shares_outstanding.' names no share class"),
    "share count in money": (
        document(figure("shares_outstanding.ordinary", "100", **BALANCE)),
        "share count 'shares_outstanding.ordinary' is in 'XTS million'"),
    "money in shares": (document(figure(unit="million shares")), "figure 'net_income' is in 'million shares'"),
    "unknown field": (document(figure(note="typed by hand")), "figure 'net_income' has the unknown field 'note'"),
}


@pytest.mark.parametrize(("text", "reason"), REFUSED.values(), ids=REFUSED.keys())
def test_a_file_that_cannot_be_read_truthfully_is_refused_with_its_reason(text, reason):
    reasons = refusal(text)
    assert any(reason in item for item in reasons), reasons


@pytest.mark.parametrize("field", ["receipt", "receipt_id", "sha256", "content_hash", "digest", "reviewed_by",
                                   "review", "approval", "approved_by"])
def test_a_receipt_hash_review_or_approval_field_is_refused_in_a_figure_and_at_the_top(field):
    expected = f"'{field}' is a receipt, hash, review or approval field"
    assert any(expected in item and "figure 'net_income'" in item for item in refusal(document(figure(**{field: "x"}))))
    assert any(expected in item for item in refusal(document(figure(), head=f'{field} = "x"')))
    assert any(expected in item for item in refusal(document(figure()) + f'\n[{field}]\nby = "x"\n'))


@pytest.mark.parametrize("fields", [
    {"sec_url": "x"}, {"edgar": "x"}, {"form": "x"}, {"form_type": "x"}, {"accession_number": "x"}, {"cik": "x"},
    {"report": "Form 10-K 2025"}, {"report": "Annual report on form 20-F"}, {"report": "10Q third quarter"},
    {"report": "SEC filing 2025"}, {"report": "Edgar full text"}, {"report": "Filing 0000000000-00-000000"},
    {"source": "EDGAR"},
], ids=lambda fields: "=".join(next(iter(fields.items()))))
def test_a_field_or_source_that_names_a_regulator_filing_is_refused(fields):
    # Decisions 25 and 34: no SEC or EDGAR source in FCF work, for any issuer.
    reasons = refusal(document(figure(**fields)))
    assert any("figure 'net_income'" in item and "regulator filing" in item for item in reasons), reasons


def test_a_regulator_field_at_the_top_is_refused_and_ordinary_words_are_not():
    assert any("'accession_number' names a regulator filing" in item
               for item in refusal(document(figure(), head='accession_number = "x"')))
    # "second" and "section" hold the letters without naming the regulator.
    assert parse(document(figure(report="Annual report 2025, second section")))


def test_the_parser_and_the_method_know_the_same_house_lines_with_the_same_kinds():
    # A test-only import: the parser holds its names as data and must not drift from the method's reading.
    from qopenbb_data.modeling.models.issuer import anchor_file
    from qopenbb_data.modeling.models.issuer.annual_fcf_lines import LINE_RULES, OTHER_NAMED_ITEMS, RESERVED_NAMES

    assert len(LINE_RULES) == 29
    assert {name: kind for name, kind in anchor_file._KINDS.items() if name not in ANCHOR_ONLY} == {
        name: rule.kind for name, rule in LINE_RULES.items()}
    assert {name: anchor_file._KINDS[name] for name in ANCHOR_ONLY} == ANCHOR_ONLY
    assert anchor_file._NOT_NAMED_ITEMS == RESERVED_NAMES | {OTHER_NAMED_ITEMS}


ANCHOR_ONLY = {"reported_operating_cash_flow": "flow", "finance_cost_added_back": "expense",
               "current_tax_expense": "expense", "income_taxes_paid": "flow", "dividends_received_investing": "flow"}
KNOWN = {
    "profit": ("net_income", "net_income_nci", "discontinued_operations"),
    "expense": ("da_ppe", "da_intangibles", "da_right_of_use", "noncash_stock_compensation",
                "noncash_stock_compensation_cash_settled", "noncash_deferred_tax", "noncash_impairment",
                "owc_write_down", "finance_cost_added_back", "current_tax_expense", "noncash_interest_accretion"),
    "balance": ("owc_trade_receivables", "owc_inventories", "owc_prepaid", "owc_trade_payables", "owc_accruals",
                "owc_contract_liabilities", "shares_outstanding.ordinary"),
    "movement": ("owc_movement_acquired", "owc_movement_disposed", "owc_movement_translation",
                 "owc_movement_reclassified"),
    "flow": ("stock_compensation_cash_paid", "capex_ppe", "capex_intangibles", "lease_principal", "net_borrowing",
             "asset_sale_proceeds", "acquisitions", "business_disposals", "reported_operating_cash_flow",
             "income_taxes_paid", "dividends_received_investing"),
}


@pytest.mark.parametrize(("name", "kind"), [(name, kind) for kind, names in KNOWN.items() for name in names])
def test_every_known_figure_parses_with_its_kind(name, kind):
    more = BALANCE if kind == "balance" else {}
    unit = "million shares" if name.startswith("shares_outstanding.") else "XTS million"
    row = named(parse(document(figure(name, "4", unit, **more))), name)
    assert (row.context.basis, row.context.quantity) == (kind, "stock" if kind == "balance" else "flow")


@pytest.mark.parametrize("name", [
    "noncash_other_named_items", "noncash_operating_lease_cost", "noncash_lease_cost", "noncash_interest_expense",
    "noncash_interest_paid", "noncash_finance_cost", "noncash_current_tax_expense", "noncash_income_taxes_paid",
    "noncash_item@annual.2025-12-31", "noncash_two words",
])
def test_the_provider_lump_and_every_reserved_name_are_refused(name):
    assert refusal(document(figure(name))) == (f"'{name}' is neither a house line nor an anchor figure of the input mapping",)


@pytest.mark.parametrize(("fields", "reason"), [
    ({"page": True}, "'page' of figure 'net_income' must be a whole page number"),
    ({"published": "20260220"}, "'published' of figure 'net_income' must be a date written 'YYYY-MM-DD'"),
    ({"published": "2026-W08-5"}, "'published' of figure 'net_income' must be a date written 'YYYY-MM-DD'"),
    ({"published": "2026-02-30"}, "'published' of figure 'net_income' must be a date written 'YYYY-MM-DD'"),
    ({"checksum": "x"}, "'checksum' is a receipt, hash, review or approval field"),
    ({"report": "Form 40-F"}, "'report' of figure 'net_income' names a regulator filing"),
    ({"report": "Form 8-K"}, "'report' of figure 'net_income' names a regulator filing"),
    ({"report": "Form 6-K"}, "'report' of figure 'net_income' names a regulator filing"),
    ({"report": "Form 10 K 2025"}, "'report' of figure 'net_income' names a regulator filing"),
    ({"report": "Form 10\u2011K 2025"}, "'report' of figure 'net_income' names a regulator filing"),
    ({"report": "Transition report 10-KT"}, "'report' of figure 'net_income' names a regulator filing"),
    ({"report": "Report 10-QT"}, "'report' of figure 'net_income' names a regulator filing"),
    ({"unit": "million shares"}, "figure 'net_income' is in 'million shares' and a monetary figure is in a currency"),
], ids=lambda item: None if isinstance(item, str) else "=".join(map(str, next(iter(item.items())))).encode("ascii", "replace").decode())
def test_further_unreadable_fields_are_refused(fields, reason):
    reasons = refusal(document(figure(**fields)))
    assert len(reasons) == 1 and reason in reasons[0], reasons


@pytest.mark.parametrize("title", [
    "Annual report 2025, pages 110-K12", "Report A10-K", "Group 210-Q review of operations", "Annual report 10-Kx",
    "Annual report 2025, second section", "Securities and markets", "Volume 0000000000-00-0000001",
])
def test_letters_and_digits_around_a_form_type_do_not_name_a_filing(title):
    assert named(parse(document(figure(report=title))), "net_income").transformations[0].description.startswith(f"report={title};")


def test_a_unit_text_is_never_read_as_a_source_in_a_figure_or_as_the_rounding_unit():
    # `SEC` is no currency of the example, but a unit text is a currency and a scale word, never a locator.
    rows = parse(document(figure(unit="SEC million"), rounding_unit="SEC million"))
    assert {row.context.currency for row in rows} == {"SEC"}


def test_a_file_without_a_rounding_unit_returns_no_row_even_when_every_figure_reads():
    assert refusal(document(figure(), rounding_unit=None)) == (
        "'rounding_unit' is missing: the file states the presentation unit of the report",)


def test_every_fault_of_a_file_is_reported_and_no_row_is_returned():
    reasons = refusal(document(figure("revenue"), figure("owc_inventories", "40"), figure(unit="XTS thousand")))
    assert len(reasons) == 3
    assert [reason.partition("'")[2].partition("'")[0] for reason in reasons] == ["revenue", "owc_inventories", "net_income"]


# Independence


def imports_of(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            yield from (f"{'.' * node.level}{node.module or ''}.{alias.name}" for alias in node.names)


def test_the_parser_reads_no_reference_and_no_method_module_and_the_references_do_not_read_the_parser():
    parser = set(imports_of(MODELING / "models/issuer/anchor_file.py"))
    assert not [name for name in parser if "verification" in name]
    # The names and kinds are held as data from the mapping, not shared with the method's reading.
    assert {name for name in parser if name.startswith(".")} == {
        "...contracts.inputs.FinancialContext", "...contracts.inputs.Transformation", "...contracts.v2.inputs.ObservationV2"}
    assert {name.partition(".")[0] for name in parser if not name.startswith(".")} <= {
        "dataclasses", "datetime", "decimal", "re", "tomllib", "typing", "collections", "pydantic"}
    references = sorted((MODELING / "verification/issuer").glob("*.py"))
    assert len(references) >= 3
    for path in references:
        assert not [name for name in imports_of(path) if "anchor_file" in name or "report_checks" in name or "models" in name]
