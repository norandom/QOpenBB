"""Project live FMP annual statements and evaluate admitted house inputs."""

import asyncio
import re
import tomllib
from datetime import UTC, date, datetime
from decimal import Decimal, localcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode, urlsplit
from zoneinfo import ZoneInfo

from qopenbb_data.modeling.contracts.inputs import AssumptionSet, EvaluationCutoff
from qopenbb_data.modeling.contracts.results import VerificationEvidence
from qopenbb_data.modeling.contracts.v2 import EvaluationRequestV2, EvidenceSlice, ResolvedSource
from qopenbb_data.modeling.service.acquisition import AcquisitionError, _valid_origin
from qopenbb_data.modeling.service.evidence_store import FileEvidenceStore
from qopenbb_data.modeling.service.execution import CapacityGate, ExecutionError
from qopenbb_data.modeling.service.issuer_acquisition import IssuerAcquisition, ListingSpec
from qopenbb_data.modeling.service.issuer_acquisition_http import decode_capture, fetch
from qopenbb_data.modeling.service.issuer_acquisition_statements import STATEMENT_ROUTES
from qopenbb_data.modeling.service.ports import Principal
from qopenbb_data.modeling.service.resolved_orchestrator import EVIDENCE_DIRECTORY, open_resolved_orchestrator

EQUITY = "/api/v1/equity"
PROFILE = "/profile"
LIMIT = 5
OWNER = Principal(subject="live-issuer-review")
GATE = CapacityGate()
SYMBOL = re.compile(r"[A-Za-z0-9][A-Za-z0-9.^_/-]{0,49}", re.ASCII)
CURRENCY = re.compile(r"[A-Z]{3}", re.ASCII)
YEAR = re.compile(r"[0-9]{4}", re.ASCII)


def reviewed_listings(path):
    records = tomllib.loads(path.read_text(encoding="utf-8"))
    result = {}
    for symbol, fields in records.items():
        spec = ListingSpec(symbol=symbol, **fields)
        if (not SYMBOL.fullmatch(symbol) or symbol != symbol.upper()
                or spec.accounting_standard not in ("us_gaap", "ifrs")
                or not CURRENCY.fullmatch(spec.reporting_currency)
                or not all(isinstance(v, str) and v.strip() for v in fields.values())):
            raise ValueError(f"Unverified listing definition for {symbol}")
        ZoneInfo(spec.session_timezone)
        result[symbol] = spec
    if len({s.listing_id for s in result.values()}) != len(result):
        raise ValueError("Duplicate listing identity")
    return result


KNOWN = reviewed_listings(Path(__file__).with_name("reviewed_listings.toml"))
LINES = (
    ("cash_flow", "operating_cash_flow", "Operating cash flow", "FMP operating cash flow input."),
    ("cash_flow", "capital_expenditure", "Capital expenditure", "Preserves the sign returned by FMP."),
    ("cash_flow", "free_cash_flow", "FMP free cash flow", "Provider measure from the cash flow statement."),
    ("income_statement", "consolidated_net_income", "Consolidated net income", "Income statement amount."),
    ("cash_flow", "deferred_income_tax", "Deferred income tax", "Cash flow reconciliation adjustment."),
    ("cash_flow", "stock_based_compensation", "Stock-based compensation", "Cash flow reconciliation adjustment."),
    ("cash_flow", "depreciation_and_amortization", "Depreciation and amortization", "Combined cash flow adjustment."),
    ("cash_flow", "purchase_of_property_plant_and_equipment", "Property and equipment purchases", "Signed cash flow amount."),
    ("cash_flow", "acquisitions", "Acquisitions", "The provider line can combine different types of outlays."),
    ("balance_sheet", "total_current_assets", "Current assets", "Closing balance."),
    ("balance_sheet", "total_current_liabilities", "Current liabilities", "Closing balance."),
)


def query_for(route, symbol):
    parameters = {"provider": "fmp", "symbol": symbol}
    if route != PROFILE:
        parameters.update(period="annual", limit=str(LIMIT))
    return tuple(sorted(parameters.items()))


async def capture_route(origin, route, symbol):
    endpoint = EQUITY + route
    query = query_for(route, symbol)
    try:
        async with asyncio.timeout(12):
            raw = await fetch(origin + endpoint, query)
            capture = decode_capture(raw, endpoint, query, lambda: 0)
    except AcquisitionError as exc:
        return route, None, None, exc
    except LookupError:
        return route, None, None, AcquisitionError("missing_data")
    except TimeoutError:
        return route, None, None, AcquisitionError("timeout")
    except OSError:
        return route, None, None, AcquisitionError("upstream")
    except (ValueError, RecursionError, ArithmeticError):
        return route, None, None, AcquisitionError("invalid_response")
    return route, raw, capture, None


async def capture_all(origin, symbol):
    return await asyncio.gather(*(capture_route(origin, route, symbol) for route in (PROFILE, *STATEMENT_ROUTES.values())))


def clean_text(value):
    return value.strip() if isinstance(value, str) and value.isprintable() and 0 < len(value.strip()) <= 160 else None


def profile_row(rows, symbol):
    if len(rows) == 1 and rows[0].get("symbol") == symbol:
        return rows[0]
    return {}


def dated_rows(rows, symbol, day):
    if len(rows) > LIMIT:
        raise ValueError("The statement exceeds the requested annual row limit.")
    result = {}
    for row in rows:
        if row.get("symbol") != symbol:
            raise ValueError("The statement did not identify the requested listing.")
        try:
            end = date.fromisoformat(row.get("period_ending", ""))
        except (ValueError, TypeError):
            raise ValueError("Invalid annual period end.") from None
        if end.isoformat() != row["period_ending"] or end in result:
            raise ValueError("The statement has an ambiguous period end.")
        if end > day:
            continue
        if row.get("fiscal_period") not in ("FY", None):
            raise ValueError("The annual request returned a non-annual period.")
        result[end] = row
    return result


def project_statements(responses, symbol, day):
    profile, statements, raw, limitations = {}, {}, {}, []
    for route, data, capture, error in responses:
        if error is not None:
            limitations.append({"route": EQUITY + route, "reason": str(error)})
            continue
        try:
            if route == PROFILE:
                profile = profile_row(capture.rows, symbol)
                if not profile:
                    raise ValueError("The FMP profile did not identify one matching listing.")
            else:
                statements[route] = dated_rows(capture.rows, symbol, day)
                if not statements[route]:
                    raise ValueError("No completed annual observations returned.")
            raw[route] = data
        except ValueError as exc:
            limitations.append({"route": EQUITY + route, "reason": str(exc)})
    return profile, statements, raw, limitations


def amount(value):
    if not isinstance(value, Decimal) or not value.is_finite() or not -50 <= value.adjusted() <= 100:
        return None
    if value.as_tuple().exponent < -150:
        return None
    return value


def line_points(rows, field, periods, source):
    for end in periods:
        row = rows.get(end, {})
        value = amount(row.get(field))
        currency = row.get("reported_currency")
        yield dict(periodEnd=str(end), provider=float(value) if value is not None else None,
                   exact=format(value, "f") if value is not None else None,
                   currency=currency if isinstance(currency, str) and CURRENCY.fullmatch(currency) else None,
                   field=field, source=source)


def lines_for(symbol, statements, periods):
    lines = []
    for statement, field, label, note in LINES:
        route = STATEMENT_ROUTES[statement]
        source = EQUITY + route + "?" + urlencode(query_for(route, symbol))
        points = list(line_points(statements.get(route, {}), field, periods, source))
        if any(point["exact"] is not None for point in points):
            lines.append(dict(id=field, label=label, note=note, points=points))
    return lines


def provider_checks(statements, periods):
    cash = statements.get(STATEMENT_ROUTES["cash_flow"], {})
    checks = []
    for end in periods:
        row = cash.get(end, {})
        ocf, capex, fcf = (amount(row.get(field)) for field in (
            "operating_cash_flow", "capital_expenditure", "free_cash_flow",
        ))
        currency = row.get("reported_currency")
        if ocf is None or capex is None or fcf is None or capex > 0 or not isinstance(currency, str) or not CURRENCY.fullmatch(currency):
            continue
        with localcontext() as context:
            context.prec = 256
            computed = ocf + capex
            delta = fcf - computed
        checks.append(dict(periodEnd=str(end), currency=currency, operatingCashFlow=format(ocf, "f"),
                           capitalExpenditure=format(capex, "f"), reported=format(fcf, "f"),
                           calculated=format(computed, "f"), delta=format(delta, "f"),
                           status="pass" if delta == 0 else "difference"))
    return checks


def fiscal_label(statements, end, currency):
    rows = [rows[end] for rows in statements.values() if end in rows]
    if len(rows) != len(STATEMENT_ROUTES) or any(row.get("fiscal_period") != "FY"
            or row.get("reported_currency") != currency for row in rows):
        return None
    labels = {str(row.get("fiscal_year")) for row in rows}
    label = next(iter(labels))
    return f"FY{label}" if len(labels) == 1 and YEAR.fullmatch(label) else None


def annual_run(service, bundle, spec, end, label):
    part = EvidenceSlice(entity_id=spec.entity_id, listing_id=spec.listing_id, grain="fiscal_year",
                         fiscal_period=label, period_end=end, cutoff=bundle.cutoff_for(spec.listing_id))
    run = service.evaluate(EvaluationRequestV2(
        model_id="issuer_annual_fcf", method_version="1",
        assumptions=AssumptionSet(version=f"annual.{end}", effective_date=end),
        resolved=ResolvedSource(bundle_id=bundle.bundle_id, slice=part),
    ), OWNER)
    output = next(out for out in run.outputs if out.output_id == "fcf")
    return dict(periodEnd=str(end), output=output.output_id, status=output.status,
                reason=output.reason, value=None if output.value is None else str(output.value),
                inputs=run.inputs.fingerprint(),
                fingerprint=VerificationEvidence.fingerprint_output(output, run.trace, run.checks))


def acquire_bundle(origin, spec, now, raw):
    base = origin.removesuffix("/data") if urlsplit(origin).path == "/data" else origin

    async def transport(url, query):
        route = url.removeprefix(base + EQUITY)
        if route not in raw or query != query_for(route, spec.symbol):
            raise LookupError
        return raw[route]

    day = now.astimezone(ZoneInfo(spec.session_timezone)).date()
    cutoff = EvaluationCutoff(observation_date=day, session_timezone=spec.session_timezone,
                              decision_at=now, evaluated_at=now)
    return IssuerAcquisition(base, transport=transport).acquire_bundle(
        (spec,), cutoff, owner_id=OWNER.subject, statement_limit=LIMIT,
    )


def house_runs(origin, symbol, now, profile, statements, periods, raw):
    spec = KNOWN.get(symbol)
    if spec is None:
        return [], None, "The FMP profile and statements do not establish an accounting standard for this listing."
    if profile.get("stock_exchange") != spec.exchange:
        return [], None, "The FMP profile did not confirm the reviewed listing and its exchange."
    standard = "IFRS" if spec.accounting_standard == "ifrs" else "US GAAP"
    admitted = [(end, label) for end in periods if (label := fiscal_label(statements, end, spec.reporting_currency))]
    if not admitted:
        return [], standard, "Income, cash flow and balance sheet records do not establish a common annual period and currency."
    runs = []
    try:
        bundle = acquire_bundle(origin, spec, now, raw)
        with TemporaryDirectory() as directory:
            root = Path(directory)
            FileEvidenceStore(root / EVIDENCE_DIRECTORY).save(bundle, OWNER)
            service = open_resolved_orchestrator(root, GATE)
            for end, label in admitted:
                runs.append(annual_run(service, bundle, spec, end, label))
    except AcquisitionError as exc:
        return runs, standard, str(exc)
    except (ExecutionError, ValueError, OSError):
        return runs, standard, "The annual FCF method could not evaluate all selected periods from the available evidence."
    reason = None if len(runs) == len(periods) else "Some periods lack aligned income, cash flow and balance sheet evidence."
    return runs, standard, reason


def live_review(origin, symbol):
    """Fetch one selected listing using only the configured QOpenBB API."""
    if not isinstance(symbol, str) or not SYMBOL.fullmatch(symbol.strip()):
        raise ValueError("Enter one valid FMP listing symbol.")
    if not isinstance(origin, str):
        raise ValueError("Configure a QOpenBB data API origin.")
    origin = origin.rstrip("/")
    base = origin.removesuffix("/data") if urlsplit(origin).path == "/data" else origin
    if not _valid_origin(base):
        raise ValueError("Configure a QOpenBB data API origin.")
    symbol = symbol.strip().upper()
    now = datetime.now(UTC)
    responses = asyncio.run(capture_all(origin, symbol))
    profile, statements, raw, limitations = project_statements(responses, symbol, now.date())
    periods = sorted({end for rows in statements.values() for end in rows})[-3:]
    lines = lines_for(symbol, statements, periods)
    if not lines:
        failure = next((error for route, _, _, error in responses
                        if route != PROFILE and error is not None and error.code != "missing_data"), None)
        raise failure or AcquisitionError("missing_data")
    runs, standard, withholding = house_runs(origin, symbol, now, profile, statements, periods, raw)
    return dict(version=1, mode="live", symbol=symbol, name=clean_text(profile.get("name")) or symbol,
                exchange=clean_text(profile.get("stock_exchange")), standard=standard,
                observedAt=now.isoformat(), periodEnds=[str(end) for end in periods], lines=lines,
                runs=runs, withholding=withholding, limitations=limitations,
                providerChecks=provider_checks(statements, periods))
