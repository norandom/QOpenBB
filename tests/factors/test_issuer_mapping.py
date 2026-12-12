from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from qopenbb_data.modeling.contracts.equity_capture import IssuerReportFact, ProviderFact
from qopenbb_data.modeling.contracts.equity_evidence import ListingProfile
from qopenbb_data.modeling.service.evidence_resolver import SliceUnavailable, _row
from qopenbb_data.modeling.service.issuer_mapping import map_annual_fcf_house_lines, supplement_allowed

START = date(2025, 1, 1)
END = date(2025, 12, 31)
OPENING = date(2024, 12, 31)
REPORT_ID = f"annual.{END}"
LISTING = ListingProfile(
    listing_id="listing:company", entity_id="issuer:company", symbol="CMP", exchange="XETRA",
    share_class="ordinary", trading_currency="EUR", reporting_currency="EUR",
    session_timezone="Europe/Berlin", accounting_standard="ifrs", fiscal_year_end=END,
    perimeter="issuer_consolidated", readiness=tuple(
        {"statement": statement, "status": "ready"} for statement in ("balance_sheet", "cash_flow", "income_statement")
    ),
)


def _provider(
    statement, field, value, *, balance_date=None, label=None, provider="fmp", currency="EUR",
):
    fact = ProviderFact(
        entity_id=LISTING.entity_id, metric_id=field, statement=statement, original_label=label or field,
        value=Decimal(value), unit="currency", currency=currency, sign="additive",
        quantity="flow" if balance_date is None else "stock",
        period_kind="fiscal_year" if balance_date is None else "balance_date",
        period_start=START if balance_date is None else None, period_end=balance_date or END,
        fiscal_period="FY2024" if balance_date == OPENING else "FY2025",
        perimeter="issuer_consolidated",
        retrieved_at=datetime(2026, 3, 5, tzinfo=timezone.utc),
        provider=provider, endpoint="/fundamental/" + statement, query=(), response_digest="0" * 64,
    )
    return fact, _row(LISTING, fact, True)


def _income(field, value, **details):
    return _provider("income_statement", field, value, **details)


def _cash(field, value, **details):
    return _provider("cash_flow", field, value, **details)


def _note(line, value, basis, *, scale=6):
    fact = IssuerReportFact(
        entity_id=LISTING.entity_id, metric_id=f"{line}@{REPORT_ID}", report_id=REPORT_ID,
        report_type="annual", statement="note", value=Decimal(value), unit="currency", currency="EUR",
        scale=scale, basis=basis, quantity="flow", period_kind="fiscal_year", period_start=START,
        period_end=END, fiscal_period="FY2025", report_title="Integrated Report", page=57,
    )
    return fact, _row(LISTING, fact, True)


def _named(rows):
    return {row.metric_id.partition("@")[0]: row for row in rows}


def test_fmp_direct_lines_preserve_capture_sign_and_field_provenance():
    income, _ = pair = _income("net_income_from_continuing_operations", "-23", label="incomeFromContinuingOperations")
    rows = _named(map_annual_fcf_house_lines((
        pair, _income("consolidated_net_income", "100"), _income("net_income_from_discontinued_operations", "123"),
        _cash("stock_based_compensation", "5"), _cash("deferred_income_tax", "-4"), _cash("acquisitions", "-310"),
    )))
    assert {name: row.value for name, row in rows.items()} == {
        "net_income": Decimal(-23), "discontinued_operations": Decimal(123),
        "noncash_stock_compensation": Decimal(5), "noncash_deferred_tax": Decimal(-4),
        "acquisitions": Decimal(-310),
    }
    mapped = rows["net_income"]
    assert mapped.metric_id == f"net_income@{REPORT_ID}"
    assert (mapped.capture, mapped.category, mapped.context.basis) == ("provider_api", "provider", "profit")
    assert mapped.record_id == income.fact_id
    assert mapped.source_record_id == income.fact_id
    (trace,) = mapped.transformations
    assert trace.transformation_id == "provider_to_house_line"
    assert "field=net_income_from_continuing_operations" in trace.description
    assert "original_label=incomeFromContinuingOperations" in trace.description
    assert "mapped_provider_rows=5; mapped_report_disclosure_rows=0" in trace.description


def test_fmp_opening_keeps_actual_comparative_date_and_cites_original_fact():
    opening, _ = opening_pair = _provider("balance_sheet", "accounts_receivables", "12", balance_date=OPENING)
    rows = map_annual_fcf_house_lines((
        opening_pair, _income("net_income_from_continuing_operations", "3"),
        _provider("balance_sheet", "accounts_receivables", "22", balance_date=END),
    ))
    balances = sorted((row for row in rows if row.context.basis == "balance"), key=lambda row: row.observation_date)
    assert [(row.observation_date, row.context.period_end, row.value) for row in balances] == [
        (OPENING, OPENING, Decimal(12)), (END, END, Decimal(22)),
    ]
    assert all(row.metric_id == f"owc_trade_receivables@{REPORT_ID}" for row in balances)
    assert all(row.context.fiscal_period == "FY2025" for row in balances)
    assert balances[0].source_record_id == opening.fact_id
    assert balances[0].transformations[-1].transformation_id == "fmp_prior_year_opening_balance"


def test_fmp_does_not_pair_quarterly_balances_at_a_fiscal_year_end():
    fact, _ = _provider("balance_sheet", "accounts_receivables", "12", balance_date=OPENING)
    quarterly = fact.model_copy(update={"report_type": "quarterly"})
    rows = _named(map_annual_fcf_house_lines((
        (quarterly, _row(LISTING, quarterly, True)), _income("net_income_from_continuing_operations", "3"),
    )))
    assert tuple(rows) == ("net_income",)


@pytest.mark.parametrize("discontinued", [None, "2"])
def test_consolidated_net_income_fallback_requires_explicit_zero(discontinued):
    total = _income("consolidated_net_income", "20")
    pairs = (total,) if discontinued is None else (total, _income("net_income_from_discontinued_operations", discontinued))
    with pytest.raises(SliceUnavailable, match="net_income"):
        map_annual_fcf_house_lines(pairs)


def test_explicit_zero_discontinued_operations_permits_consolidated_net_income_with_trace():
    rows = _named(map_annual_fcf_house_lines((
        _income("consolidated_net_income", "20"), _income("net_income_from_discontinued_operations", "0"),
    )))
    assert rows["net_income"].value == Decimal(20)
    assert "net_income_from_discontinued_operations=0" in rows["net_income"].transformations[0].description


@pytest.mark.parametrize("other", [None, "2"])
def test_net_receivables_cannot_replace_trade_receivables_without_explicit_zero(other):
    pairs = [
        _income("net_income_from_continuing_operations", "3"),
        _provider("balance_sheet", "net_receivables", "24", balance_date=END),
    ]
    if other is not None:
        pairs.append(_provider("balance_sheet", "other_receivables", other, balance_date=END))
    assert "owc_trade_receivables" not in _named(map_annual_fcf_house_lines(tuple(pairs)))


def test_net_receivables_fallback_records_zero_other_receivables():
    rows = _named(map_annual_fcf_house_lines((
        _income("net_income_from_continuing_operations", "3"),
        _provider("balance_sheet", "net_receivables", "24", balance_date=END),
        _provider("balance_sheet", "other_receivables", "0", balance_date=END),
    )))
    assert rows["owc_trade_receivables"].value == Decimal(24)
    assert "other_receivables=0" in rows["owc_trade_receivables"].transformations[0].description


@pytest.mark.parametrize("line", [
    "net_income", "noncash_stock_compensation", "owc_trade_receivables",
    "noncash_other_named_items", "reported_operating_cash_flow", "noncash_operating_lease_cost",
    "noncash_operating_lease_amortization", "noncash_interest_expense",
])
def test_refuses_supplements_for_independent_provider_lines_anchors_aggregates_and_operating_lease_cost(line):
    assert not supplement_allowed(line)
    with pytest.raises(SliceUnavailable, match=line):
        map_annual_fcf_house_lines((
            _income("net_income_from_continuing_operations", "3"), _note(line, "2", "expense"),
        ))


def test_refused_fields_and_unknown_provider_fields_do_not_enter_house_lines():
    fields = ("operating_cash_flow", "free_cash_flow", "net_cash_from_operating_activities",
              "change_in_other_non_cash_items", "change_in_working_capital", "an_unknown_field",
              "capital_expenditure", "purchase_of_property_plant_and_equipment", "depreciation_and_amortization")
    rows = _named(map_annual_fcf_house_lines((
        _income("net_income_from_continuing_operations", "3"), _income("ebitda", "555"),
        *(_cash(field, "10") for field in fields),
    )))
    assert tuple(rows) == ("net_income",)


def test_report_splits_keep_citation_scale_and_cross_check_difference():
    rows = _named(map_annual_fcf_house_lines((
        _income("net_income_from_continuing_operations", "3"),
        _cash("depreciation_and_amortization", "40000001"), _cash("capital_expenditure", "-9000000"),
        _note("da_ppe", "19", "expense"), _note("da_intangibles", "18", "expense"),
        _note("da_right_of_use", "3", "expense"), _note("capex_ppe", "-3", "flow"),
        _note("capex_intangibles", "-6", "flow"), _note("noncash_pension_remeasurement", "1.25", "expense"),
    )))
    assert [rows[name].value for name in ("da_ppe", "capex_ppe", "noncash_pension_remeasurement")] == [
        Decimal(19000000), Decimal(-3000000), Decimal(1250000),
    ]
    assert all(row.context.scale == 0 for row in rows.values())
    split = rows["da_ppe"]
    assert (split.capture, split.category) == ("issuer_report", "raw")
    assert tuple(trace.transformation_id for trace in split.transformations) == (
        "issuer_report_citation", "report_disclosure_supplement", "provider_split_check",
    )
    assert "page=57" in split.transformations[0].description
    assert "mapped_provider_rows=1; mapped_report_disclosure_rows=6" in split.transformations[1].description
    assert "provider_total=40000001" in split.transformations[-1].description
    assert "supplement_sum=40000000" in split.transformations[-1].description
    assert "difference=1" in split.transformations[-1].description
    assert "tolerance=1000000" in split.transformations[-1].description
    assert "difference=0" in rows["capex_ppe"].transformations[-1].description


def test_material_capex_split_mismatch_fails_closed():
    with pytest.raises(SliceUnavailable, match="capital_expenditure.*difference"):
        map_annual_fcf_house_lines((
            _income("net_income_from_continuing_operations", "3"), _cash("capital_expenditure", "-21000000"),
            _note("capex_ppe", "-3", "flow"), _note("capex_intangibles", "-6", "flow"),
        ))


def test_single_class_capex_requires_stated_absence_and_retains_the_ppe_source():
    fact, row = _cash("purchase_of_property_plant_and_equipment", "-12000000")
    pairs = (_income("net_income_from_continuing_operations", "3"), (fact, row),
             _cash("capital_expenditure", "-12000000"))
    assert "capex_ppe" not in _named(map_annual_fcf_house_lines(pairs))
    rows = _named(map_annual_fcf_house_lines(pairs, absent=frozenset({"capex_intangibles"})))
    assert rows["capex_ppe"].source_record_id == fact.fact_id
    assert rows["capex_ppe"].value == Decimal(-12000000)
    assert "stated_absent.capex_intangibles=true" in rows["capex_ppe"].transformations[0].description
    assert "capex_intangibles" not in rows
    with pytest.raises(SliceUnavailable, match="capex_ppe.*independent FMP house line"):
        map_annual_fcf_house_lines((*pairs, _note("capex_ppe", "-12", "flow")), absent=frozenset({"capex_intangibles"}))


def test_single_class_capex_withholds_when_the_combined_field_has_changed():
    with pytest.raises(SliceUnavailable, match="capital_expenditure.*difference.*stated_absent.capex_intangibles"):
        map_annual_fcf_house_lines((
            _income("net_income_from_continuing_operations", "3"),
            _cash("purchase_of_property_plant_and_equipment", "-12000000"),
            _cash("capital_expenditure", "-14000000"),
        ), absent=frozenset({"capex_intangibles"}))


def test_single_class_capex_accepts_a_cited_zero_intangible_disclosure():
    zero, row = _note("capex_intangibles", "0", "flow")
    rows = _named(map_annual_fcf_house_lines((
        _income("net_income_from_continuing_operations", "3"),
        _cash("purchase_of_property_plant_and_equipment", "-12000000"), (zero, row),
    )))
    assert rows["capex_ppe"].capture == "provider_api"
    assert f"capex_intangibles=0; zero_fact={zero.fact_id}" in rows["capex_ppe"].transformations[0].description
    assert rows["capex_intangibles"].capture == "issuer_report"
    assert rows["capex_intangibles"].value == 0


@pytest.mark.parametrize("field,disclosed,absent", [
    ("capital_expenditure", (("capex_ppe", "-10", "flow"), ("capex_intangibles", "-1", "flow")), frozenset()),
    ("capital_expenditure", (("capex_ppe", "-10", "flow"),), frozenset({"capex_intangibles"})),
    ("depreciation_and_amortization", (("da_ppe", "10", "expense"),), frozenset({"da_right_of_use", "da_intangibles"})),
])
def test_complete_report_split_without_independent_provider_comparator_fails_closed(field, disclosed, absent):
    with pytest.raises(SliceUnavailable, match=field + ".*required.*report disclosures"):
        map_annual_fcf_house_lines((
            _income("net_income_from_continuing_operations", "3"), *(_note(*entry) for entry in disclosed),
        ), absent=absent)


@pytest.mark.parametrize("total,field,line,absence,note", [
    ("8000000", "depreciation_and_amortization", "da_ppe", {"da_intangibles", "da_right_of_use"}, ("4", "expense")),
    ("-8000000", "capital_expenditure", "capex_ppe", {"capex_intangibles"}, ("-4", "flow")),
])
def test_partial_split_checks_use_the_declared_absence_of_every_other_class(total, field, line, absence, note):
    pairs = (_income("net_income_from_continuing_operations", "3"), _cash(field, total), _note(line, *note))
    assert all(t.transformation_id != "provider_split_check"
               for t in _named(map_annual_fcf_house_lines(pairs))[line].transformations)
    with pytest.raises(SliceUnavailable, match=field + ".*difference"):
        map_annual_fcf_house_lines(pairs, absent=frozenset(absence))
    matching = (pairs[0], _cash(field, str(Decimal(note[0]) * 1000000)), pairs[-1])
    rows = _named(map_annual_fcf_house_lines(matching, absent=frozenset(absence)))
    check = rows[line].transformations[-1]
    assert check.transformation_id == "provider_split_check"
    assert "stated_absent=" + ",".join(sorted(absence)) in check.description
    assert not absence & rows.keys()


def test_split_tolerance_keeps_exact_difference_above_one_printed_unit():
    with pytest.raises(SliceUnavailable, match=r"capital_expenditure.*difference -1\.0+1"):
        map_annual_fcf_house_lines((
            _income("net_income_from_continuing_operations", "3"),
            _cash("capital_expenditure", "-3.00000000000000000000000000001"),
            _note("capex_ppe", "-1", "flow", scale=0), _note("capex_intangibles", "-1", "flow", scale=0),
        ))


def test_split_total_in_a_different_currency_cannot_check_the_notes():
    with pytest.raises(SliceUnavailable, match="capital_expenditure.*reporting currency"):
        map_annual_fcf_house_lines((
            _income("net_income_from_continuing_operations", "3"),
            _cash("capital_expenditure", "-2", currency="USD"),
            _note("capex_ppe", "-1", "flow", scale=0), _note("capex_intangibles", "-1", "flow", scale=0),
        ))


def test_us_gaap_maps_continuing_profit_and_refuses_an_operating_lease_add_back():
    fact, row = _income("net_income_from_continuing_operations", "3")
    selected = (fact, _row(LISTING.model_copy(update={"accounting_standard": "us_gaap"}), fact, True))
    assert tuple(_named(map_annual_fcf_house_lines((selected,)))) == ("net_income",)
    name = "noncash_amortization_of_operating_lease_assets"
    with pytest.raises(SliceUnavailable, match=name):
        map_annual_fcf_house_lines((selected, _note(name, "1", "expense")))


def test_synthetic_non_fmp_qualified_rows_pass_through_without_relabelling():
    _, row = pair = _income(f"net_income@{REPORT_ID}", "3", provider="synthetic")
    assert map_annual_fcf_house_lines((pair,)) == (row,)
    with pytest.raises(SliceUnavailable, match="unsupported provider"):
        map_annual_fcf_house_lines((_income("consolidated_net_income", "3", provider="synthetic"),))
    with pytest.raises(SliceUnavailable, match="provider"):
        map_annual_fcf_house_lines((pair, _income("net_income_from_continuing_operations", "3")))


@pytest.mark.parametrize("field,absent", [
    ("capital_expenditure", {"capex_ppe", "capex_intangibles"}),
    ("depreciation_and_amortization", {"da_ppe", "da_right_of_use", "da_intangibles"}),
])
@pytest.mark.parametrize("extra", [(), (_note("lease_principal", "-1", "flow"),)])
def test_total_disproves_absence_of_every_asset_class(field, absent, extra):
    with pytest.raises(SliceUnavailable, match=field + ".*absence"):
        map_annual_fcf_house_lines((
            _income("net_income_from_continuing_operations", "3"), _cash(field, "9000000"), *extra,
        ), absent=frozenset(absent))
