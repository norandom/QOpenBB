"""Translate FMP's shared IFRS and US GAAP statement fields and cross-check disclosed splits."""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, localcontext

from ..contracts.common import canonical_decimal, parse_decimal
from ..contracts.equity_capture import HouseBasis, IssuerReportFact, ProviderFact
from ..contracts.inputs import Transformation
from ..contracts.v2.inputs import ObservationV2
from ..models.issuer.annual_fcf_lines import EXACT
from .evidence_resolver import SliceUnavailable

_BALANCE = "balance_sheet"
_CASH = "cash_flow"
_INCOME = "income_statement"
_NET_INCOME = "net_income_from_continuing_operations"
_CONSOLIDATED = "consolidated_net_income"
_DISCONTINUED = "net_income_from_discontinued_operations"
_TRADE_RECEIVABLES = "accounts_receivables"
_NET_RECEIVABLES = "net_receivables"
_OTHER_RECEIVABLES = "other_receivables"
_DA_TOTAL = "depreciation_and_amortization"
_CAPEX_TOTAL = "capital_expenditure"
_PPE_PURCHASE = "purchase_of_property_plant_and_equipment"

# Only these fields carry an independent house figure. Combined totals are indexed for ties.
_DIRECT: dict[tuple[str, str], tuple[str, HouseBasis]] = {
    (_INCOME, _NET_INCOME): ("net_income", "profit"),
    (_INCOME, _DISCONTINUED): ("discontinued_operations", "profit"),
    (_CASH, "stock_based_compensation"): ("noncash_stock_compensation", "expense"),
    (_CASH, "deferred_income_tax"): ("noncash_deferred_tax", "expense"),
    (_CASH, "acquisitions"): ("acquisitions", "flow"),
    (_BALANCE, _TRADE_RECEIVABLES): ("owc_trade_receivables", "balance"),
    (_BALANCE, "inventory"): ("owc_inventories", "balance"),
    (_BALANCE, "prepaid_expenses"): ("owc_prepaid", "balance"),
    (_BALANCE, "accounts_payable"): ("owc_trade_payables", "balance"),
    (_BALANCE, "accrued_expenses"): ("owc_accruals", "balance"),
    (_BALANCE, "current_deferred_revenue"): ("owc_contract_liabilities", "balance"),
}
_FALLBACKS = {(_INCOME, _CONSOLIDATED), (_BALANCE, _NET_RECEIVABLES), (_BALANCE, _OTHER_RECEIVABLES)}
_TOTALS = {(_CASH, _DA_TOTAL), (_INCOME, _DA_TOTAL), (_CASH, _CAPEX_TOTAL), (_CASH, _PPE_PURCHASE)}
_FIELDS = _DIRECT.keys() | _FALLBACKS | _TOTALS

ProviderRow = tuple[ProviderFact, ObservationV2]
Supplement = tuple[IssuerReportFact, ObservationV2]
_Rows = dict[tuple[tuple[str, str], date], ProviderRow]


@dataclass(frozen=True)
class AnnualPeriod:
    entity_id: str
    start: date
    end: date
    fiscal_period: str | None

    @property
    def report_id(self) -> str:
        return f"annual.{self.end}"

    @property
    def opening(self) -> date:
        return self.start - timedelta(days=1)

    def covers(self, fact: IssuerReportFact) -> bool:
        return (
            fact.entity_id == self.entity_id and fact.report_id == self.report_id
            and fact.report_type == "annual" and fact.period_kind == "fiscal_year"
            and (fact.period_start, fact.period_end, fact.fiscal_period) == (self.start, self.end, self.fiscal_period)
        )


def map_fmp(
    provider: tuple[ProviderRow, ...], *, capex_class_evidence: str | None,
) -> tuple[tuple[ObservationV2, ...], AnnualPeriod | None]:
    """Use explicit zero evidence for bounded fallbacks, preserving each provider capture."""
    standards = {row.context.accounting_standard for _, row in provider}
    if standards not in ({"ifrs"}, {"us_gaap"}):
        raise SliceUnavailable("FMP annual house lines require one IFRS or US GAAP accounting standard")
    periods = {(fact.entity_id, fact.period_start, fact.period_end, fact.fiscal_period)
               for fact, _ in provider if fact.period_kind == "fiscal_year"}
    if not periods:
        return (), None
    if len(periods) != 1:
        raise SliceUnavailable("FMP house lines require one selected annual period")
    entity_id, start, end, fiscal_period = periods.pop()
    if start is None:
        raise SliceUnavailable("FMP fiscal-year statements must state the period start")
    period = AnnualPeriod(entity_id, start, end, fiscal_period)
    rows = _index(provider, period)
    mapped = _direct_rows(rows, period)
    income = _fallback(rows, (_INCOME, _NET_INCOME), _CONSOLIDATED, _DISCONTINUED, period.end, period)
    if income is not None:
        mapped.append(income)
    for day in (period.opening, period.end):
        receivables = _fallback(
            rows, (_BALANCE, _TRADE_RECEIVABLES), _NET_RECEIVABLES, _OTHER_RECEIVABLES, day, period,
        )
        if receivables is not None:
            mapped.append(receivables)
    if capex_class_evidence is not None:
        ppe = _single_class_capex(rows, period, capex_class_evidence)
        if ppe is not None:
            mapped.append(ppe)
    return tuple(mapped), period


def _index(provider: tuple[ProviderRow, ...], period: AnnualPeriod) -> _Rows:
    rows: _Rows = {}
    for fact, row in provider:
        field = (fact.statement, fact.metric_id)
        if field not in _FIELDS:
            continue
        if fact.statement == _BALANCE:
            if (fact.period_kind != "balance_date" or fact.report_type not in (None, "annual")
                    or fact.period_end not in (period.opening, period.end)):
                continue
        elif fact.period_kind != "fiscal_year":
            continue
        key = (field, fact.period_end)
        if key in rows:
            raise SliceUnavailable(f"FMP supplied more than one {fact.metric_id} for {fact.period_end}")
        expected = "stock" if fact.statement == _BALANCE else "flow"
        if (fact.unit != "currency" or fact.quantity != expected or fact.entity_id != period.entity_id
                or fact.perimeter != "issuer_consolidated"):
            raise SliceUnavailable(f"FMP {fact.metric_id} is not a consolidated currency {expected}")
        rows[key] = (fact, row)
    return rows


def _direct_rows(rows: _Rows, period: AnnualPeriod) -> list[ObservationV2]:
    return [
        _mapped(fact, row, period, name, basis)
        for (field, _), (fact, row) in rows.items() if field in _DIRECT
        for name, basis in (_DIRECT[field],)
    ]


def _fallback(
    rows: _Rows, primary: tuple[str, str], alternative: str, exclusion: str, day: date, period: AnnualPeriod,
) -> ObservationV2 | None:
    statement, _ = primary
    aggregate = rows.get(((statement, alternative), day))
    if (primary, day) in rows or aggregate is None:
        return None
    proof = rows.get(((statement, exclusion), day))
    name, basis = _DIRECT[primary]
    fact, row = aggregate
    if proof is not None and proof[0].value.is_zero() and proof[0].currency == fact.currency:
        return _mapped(fact, row, period, name, basis, f"; {exclusion}=0; zero_fact={proof[0].fact_id}")
    if name == "net_income":
        raise SliceUnavailable("net_income requires continuing profit or explicit zero discontinued operations")
    return None


def _single_class_capex(rows: _Rows, period: AnnualPeriod, evidence: str) -> ObservationV2 | None:
    direct = rows.get(((_CASH, _PPE_PURCHASE), period.end))
    if direct is None:
        return None
    fact, row = direct
    combined = rows.get(((_CASH, _CAPEX_TOTAL), period.end))
    reason = f"; {evidence}"
    if combined is not None:
        total, _ = combined
        if total.currency != fact.currency:
            raise SliceUnavailable(f"FMP {_CAPEX_TOTAL} and the property purchases differ in reporting currency")
        with localcontext(EXACT):
            difference = total.value.scaleb(total.scale) - fact.value.scaleb(fact.scale)
        if not difference.is_zero():
            raise SliceUnavailable(
                f"FMP {_CAPEX_TOTAL} difference {canonical_decimal(difference)} from property purchases "
                f"contradicts the single capital spending class ({evidence})"
            )
        reason += f"; {_CAPEX_TOTAL}_fact={total.fact_id}; difference=0"
    return _mapped(fact, row, period, "capex_ppe", "flow", reason)


def _mapped(
    fact: ProviderFact, row: ObservationV2, period: AnnualPeriod, name: str, basis: HouseBasis,
    fallback: str = "",
) -> ObservationV2:
    try:
        value = parse_decimal(fact.value.scaleb(fact.scale, EXACT))
        traces = (*row.transformations, Transformation(
            transformation_id="provider_to_house_line", version="1",
            description=(f"provider=fmp; endpoint={fact.endpoint}; field={fact.metric_id}; "
                         f"original_label={fact.original_label}{fallback}"),
        ))
    except ValueError:
        raise SliceUnavailable(f"FMP {fact.metric_id} cannot be represented in annual house-line units") from None
    if basis == "balance" and fact.period_end == period.opening:
        traces += (Transformation(
            transformation_id="fmp_prior_year_opening_balance", version="1",
            description="Paired the prior fiscal year-end balance with the annual report's comparative column for validation.",
        ),)
    context = row.context.model_copy(update={"basis": basis, "fiscal_period": period.fiscal_period, "scale": 0})
    return row.model_copy(update={
        "metric_id": f"{name}@{period.report_id}", "value": value, "context": context,
        "source_record_id": fact.fact_id, "transformations": traces,
    })


def reconcile_splits(
    provider: tuple[ProviderRow, ...], supplements: tuple[Supplement, ...], absent: frozenset[str],
) -> tuple[Supplement, ...]:
    """Tie complete splits to a compatible provider total within one printed monetary unit."""
    notes: dict[str, Supplement] = {}
    for fact, row in supplements:
        name = fact.metric_id.partition("@")[0]
        if name in notes:
            raise SliceUnavailable(f"report supplied more than one supplement for {name}")
        notes[name] = (fact, row)
    if conflicting := absent & notes.keys():
        raise SliceUnavailable(f"{min(conflicting)} has a report supplement and a statement of absence")
    totals = {(fact.statement, fact.metric_id): fact for fact, _ in provider
              if fact.period_kind == "fiscal_year" and (fact.statement, fact.metric_id) in _TOTALS}
    da = totals.get((_CASH, _DA_TOTAL)) or totals.get((_INCOME, _DA_TOTAL))
    capex = totals.get((_CASH, _CAPEX_TOTAL))
    intangibles = notes.get("capex_intangibles")
    if capex is None and ("capex_intangibles" in absent or (intangibles is not None and intangibles[0].value.is_zero())):
        capex = totals.get((_CASH, _PPE_PURCHASE))
    _split_check(da, _DA_TOTAL, notes, ("da_ppe", "da_intangibles", "da_right_of_use"), absent)
    _split_check(capex, _CAPEX_TOTAL, notes, ("capex_ppe", "capex_intangibles"), absent)
    return tuple(notes.values())


def _split_check(
    total: ProviderFact | None, field: str, notes: dict[str, Supplement], names: tuple[str, ...], absent: frozenset[str],
) -> None:
    if any(name not in notes and name not in absent for name in names):
        return
    present = tuple(name for name in names if name in notes)
    if not present:
        if total is not None and not total.value.is_zero():
            raise SliceUnavailable(f"FMP {field} contradicts the stated absence of every asset class")
        return
    if total is None:
        raise SliceUnavailable(f"FMP {field} is required to cross-check the report disclosures ({', '.join(present)})")
    split = [notes[name][0] for name in present]
    if any(fact.currency != total.currency for fact in split):
        raise SliceUnavailable(f"FMP {total.metric_id} and its report split differ in reporting currency")
    with localcontext(EXACT):
        amount = total.value.scaleb(total.scale)
        supplied = sum((fact.value.scaleb(fact.scale) for fact in split), Decimal(0))
        difference = amount - supplied
        tolerance = Decimal(1).scaleb(max(fact.scale for fact in split))
    if difference.copy_abs() > tolerance:
        raise SliceUnavailable(
            f"FMP {total.metric_id} split difference {canonical_decimal(difference)} "
            f"exceeds tolerance {canonical_decimal(tolerance)} {total.currency}"
        )
    trace = Transformation(
        transformation_id="provider_split_check", version="1",
        description=(f"field={total.metric_id}; provider_fact={total.fact_id}; "
                     f"provider_total={canonical_decimal(amount)}; supplement_sum={canonical_decimal(supplied)}; "
                     f"difference={canonical_decimal(difference)}; tolerance={canonical_decimal(tolerance)}; "
                     f"currency={total.currency}; stated_absent={','.join(sorted(absent.intersection(names)))}"),
    )
    for name in present:
        fact, row = notes[name]
        notes[name] = (fact, row.model_copy(update={"transformations": (*row.transformations, trace)}))
