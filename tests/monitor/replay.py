"""Export synthetic input evidence with python -m tests.monitor.replay for browser tests."""

import json
from hashlib import sha256

from qopenbb_data.modeling.monitor.contracts import GUIDE_SHA256
from qopenbb_data.modeling.monitor.registry import CORE, DAILY, WEEKLY

PIN = {"schema_version": "monitor-v1", "guide_sha256": GUIDE_SHA256}
UNKNOWN = {"reason": "Not supplied in synthetic feed"}
ZONE = "America/New_York"
DATES = [f"2026-12-{day:02}" for day in (1, 2, 3, 4, 7, 8, 9, 10, 11)]
WINDOW = {
    "start": DATES[0],
    "end": DATES[-1],
    "cutoff": "2026-12-11T23:00:00Z",
    "zone": ZONE,
}
CLOCKS = {
    "before_release": "2026-12-11T13:29:59Z",
    "at_release": "2026-12-11T13:30:00Z",
    "cutoff": WINDOW["cutoff"],
    "stale": "2026-12-14T23:00:00Z",
    "expired": "2027-01-21T23:00:00Z",
}
STOCKS = {
    "MSFT": "Microsoft",
    "AAPL": "Apple",
    "NVDA": "NVIDIA",
    "META": "Meta Platforms",
    "ORCL": "Oracle",
    "ADBE": "Adobe",
}
MONTHS = ["JAN27", "FEB27", "MAR27", "APR27", "MAY27"]
# Short histories supply the window start and the last two scheduled observations.
SCREENS = {
    "macro": {
        "DFII10": "1.90 1.94 1.98 2.00 2.07 1.95 1.96 2.05 2.12",
        "T10YIE": "2.25 2.34 2.30",
        "T10Y2Y": "0.54 0.46 0.48",
        "DGS2": "3.61 3.93 3.94",
        "DGS10": "4.15 4.39 4.42",
        "DGS30": "4.57 4.68 4.65",
        "DTWEXBGS": "119.60 120.78 121.24",
        "SOFR": "3.89 3.88 3.86",
        "EFFR": "3.83 3.83 3.83",
        "STLFSI4": "-0.30 -0.15",
        "NFCI": "-0.20 -0.23",
    },
    "equities": {
        "MSFT": "384.00 390.00 388.30 390.64 393.69 387.52 407.25 400.00 408.00",
        "AAPL": "207 204 202",
        "NVDA": "144 148 150",
        "META": "576 587 580",
        "ORCL": "161 159 159",
        "ADBE": "448 426 435",
        "SPY": "590 595 598 594 592 599 601 600 606",
        "XLK": "238 251 256",
        "XLE": "89 87.20 86",
        "XLB": "81.10 81 82",
    },
    "commodities": {
        "DCOILWTICO": "70.00 71.00 72.00 70.50 71.73 73.49 73.47 75.00 73.50",
        "DHHNGSP": "3.30 3.12 3.16",
        "DBC": "23.50 23.20 23.00",
        "GLD": "235 239 240",
        "JAN27": "71.60 75.10 74.00",
        "FEB27": "71.20 74.70 73.60",
        "MAR27": "70.90 74.10 73.20",
        "APR27": "70.60 73.80 73.00",
        "MAY27": "70.60 73.20 72.80",
    },
}


def attributes(symbol):
    if symbol in CORE:
        return CORE[symbol].model_dump(
            mode="json",
            include={
                "candidate",
                "institution",
                "currency",
                "field",
                "basis",
                "unit",
                "cadence",
            },
        )
    source = {"institution": "Synthetic exchange", "currency": "USD", "cadence": DAILY}
    if symbol in STOCKS or symbol == "INDEX":
        venue = "NYSE" if symbol == "ORCL" else "NASDAQ"
        kind = "index" if symbol == "INDEX" else "stock"
        candidate = {
            "kind": "listing",
            "provider": "fmp",
            "identifier": symbol,
            "key": f"fmp:{venue}:{symbol}:USD:{kind}",
            "ticker": symbol,
            "issuer": STOCKS.get(symbol, "Synthetic index"),
            "exchange": venue,
            "currency": "USD",
            "instrument_type": kind,
            "share_class": "A" if symbol == "META" else "common",
            "exposure": UNKNOWN,
        }
        return dict(
            source,
            candidate=candidate,
            field="close",
            basis="splits_only" if kind == "stock" else "native",
            unit="currency/share" if kind == "stock" else "Index",
            institution="Financial Modeling Prep",
        )
    if symbol in MONTHS:
        month = f"2027-{MONTHS.index(symbol) + 1:02}"
        candidate = {
            "kind": "contract",
            "provider": "example",
            "identifier": symbol,
            "key": "example:OIL:" + symbol,
            "exchange": "EXAMPLE",
            "product": "OIL",
            "month": month,
            "expiry": month + "-20",
            "multiplier": "1000",
            "settlement": "official",
            "specification": "1000 bbl per contract, USD per bbl",
        }
        return dict(
            source,
            candidate=candidate,
            field="settlement",
            unit="USD/bbl",
            basis="official",
        )
    release = symbol in ("CPI", "CONSENSUS")
    cadence = "Monthly" if release else DAILY
    provider = "example" if release else "fred"
    candidate = {
        "kind": "series",
        "provider": provider,
        "identifier": symbol,
        "key": f"{provider}:{symbol}",
        "cadence": cadence,
        "seasonal_adjustment": "Not Seasonally Adjusted",
    }
    return dict(
        source,
        candidate=candidate,
        field=symbol,
        currency=UNKNOWN,
        unit="Percent",
        basis="native",
        cadence=cadence,
        institution="Synthetic survey" if release else "Synthetic rates desk",
    )


def history(symbol, amounts):
    source = attributes(symbol)
    cadence = source["cadence"]
    days = {2: [DATES[3], DATES[-1]], 3: [DATES[0], *DATES[-2:]], 9: DATES}[
        len(amounts.split())
    ]
    return [
        dict(
            source,
            amount=value,
            scale="1",
            observed=day,
            session=day,
            zone=ZONE,
            calendar="synthetic:weekly" if cadence == WEEKLY else "synthetic:daily",
            published=day + "T21:15:00Z",
            vintage=day,
            revision="initial",
        )
        for day, value in zip(days, amounts.split(), strict=True)
    ]


def release():
    return [
        dict(
            attributes(symbol),
            observed="2026-11-30",
            session=UNKNOWN,
            calendar=UNKNOWN,
            amount=value,
            scale="1",
            zone=ZONE,
            published="2026-12-11T" + time + ":00Z",
            vintage="2026-12-11",
            revision=revision,
        )
        for symbol, value, time, revision in (
            ("CONSENSUS", "2.9", "12:00", "early"),
            ("CONSENSUS", "3.0", "13:29", "latest"),
            ("CONSENSUS", "3.1", "13:30", "simultaneous"),
            ("CPI", "3.2", "13:30", "initial"),
            ("CPI", "3.3", "16:00", "revised"),
        )
    ]


def scenarios():
    screens = {
        role: {s: history(s, v) for s, v in table.items()}
        for role, table in SCREENS.items()
    }
    for role, table in screens.items():
        yield role, role, table
    macro, stocks, oil = screens["macro"], screens["equities"], screens["commodities"]
    rates = macro["DFII10"]
    yield (
        "decimal",
        "macro",
        {
            "DFII10": [
                dict(r, amount=v, unit="Decimal")
                for r, v in zip(rates[-2:], ("0.0205", "0.0212"))
            ]
        },
    )
    for name, value in (("duplicate", "2.12"), ("conflict", "2.13")):
        yield name, "macro", {"DFII10": [*rates, dict(rates[-1], amount=value)]}
    events = release()
    yield "release", "macro", {"CPI": events[-2:], "CONSENSUS": events[:-2]}
    yield "missing_tenor", "macro", dict(macro, DGS10=[])
    yield (
        "retrospective",
        "macro",
        {"DFII10": [dict(r, published=UNKNOWN, vintage=UNKNOWN) for r in rates]},
    )
    yield (
        "late",
        "macro",
        {"DFII10": [*rates[:-1], dict(rates[-1], published="2026-12-12T00:01:00Z")]},
    )
    for name, excluded in (("missing_prior", ["META"]), ("empty", STOCKS)):
        yield (
            name,
            "equities",
            {
                s: [
                    r
                    for r in stocks[s]
                    if s not in excluded or r["observed"] != DATES[-2]
                ]
                for s in STOCKS
            },
        )
    yield (
        "ties",
        "equities",
        {
            s: history(s, "99 100 " + v)
            for s, v in (("MSFT", "102"), ("NVDA", "102"), ("ADBE", "102.001"))
        },
    )
    yield (
        "interior_gap",
        "equities",
        dict(stocks, SPY=stocks["SPY"][:4] + stocks["SPY"][5:]),
    )
    yield (
        "split",
        "equities",
        dict(
            stocks,
            MSFT=[*stocks["MSFT"][:-1], dict(stocks["MSFT"][-1], basis="unadjusted")],
        ),
    )
    yield (
        "currency",
        "equities",
        dict(
            stocks,
            SPY=[
                dict(
                    r,
                    currency="EUR",
                    candidate=dict(
                        r["candidate"], currency="EUR", key="example:SPY:EUR"
                    ),
                )
                for r in stocks["SPY"]
            ],
        ),
    )
    yield "index", "equities", {"INDEX": history("INDEX", "100 101 102")}
    yield (
        "sector",
        "equities",
        {
            s: [
                dict(
                    stocks[s][-1],
                    field="weight",
                    unit="Percent",
                    currency=UNKNOWN,
                    basis="membership",
                    amount=v,
                )
            ]
            for s, v in zip(STOCKS, ("20", "40", "0", "-1", "15", "25"))
        },
    )
    quote = dict(
        stocks["MSFT"][-1],
        field="trade",
        basis="intraday",
        observed="2026-12-11T21:30:00Z",
        published="2026-12-11T21:30:01Z",
        amount="409.005",
    )
    yield "intraday", "equities", {"MSFT": [*stocks["MSFT"], quote]}
    wti = oil["DCOILWTICO"]
    for name, value in (("zero", "0"), ("negative", "-1.25")):
        yield (
            name,
            "commodities",
            {"DCOILWTICO": [*wti[:-1], dict(wti[-1], amount=value)]},
        )
        yield (
            name + "_base",
            "commodities",
            {"DCOILWTICO": [dict(wti[-2], amount=value), wti[-1]]},
        )
    yield "missing_end", "commodities", {"DCOILWTICO": wti[:-1]}
    yield "no_chain", "commodities", {s: v for s, v in oil.items() if s not in MONTHS}
    yield (
        "incompatible",
        "commodities",
        dict(
            oil,
            FEB27=[
                dict(
                    r,
                    basis="indicative",
                    candidate=dict(r["candidate"], settlement="indicative"),
                )
                for r in oil["FEB27"]
            ],
        ),
    )


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def digest(value):
    return sha256(encode(value).encode()).hexdigest()


def evidence(name, request, rows):
    payloads, receipts, observations = {}, [], []
    calendars = []
    for cadence, key, sessions in (
        (DAILY, "synthetic:daily", [*DATES, "2026-12-14"]),
        (WEEKLY, "synthetic:weekly", DATES[3::5]),
    ):
        if any(row["calendar"] == key for row in rows):
            calendars.append(
                {
                    "key": key,
                    "revision": "synthetic-v1",
                    "zone": ZONE,
                    "cadence": cadence,
                    "start": DATES[0],
                    "end": sessions[-1],
                    "sessions": sessions,
                    "holidays": [],
                    "delay_seconds": 900,
                }
            )
    for i, row in enumerate(rows):
        candidate = row["candidate"]
        key = f"{name}:receipt:{i}"
        payloads[key] = encode(row)
        receipt = {
            "key": key,
            "provider": candidate["provider"],
            "operation": {
                "weight": "membership",
                "trade": "quotes",
                "CPI": "releases",
                "CONSENSUS": "forecasts",
            }.get(
                row["field"],
                {
                    "listing": "history",
                    "series": "observations",
                    "reference": "observations",
                    "contract": "settlements",
                }[candidate["kind"]],
            ),
            "content_sha256": digest(row),
            "acquired": "2026-12-12T00:02:00Z",
        }
        receipts.append(receipt)
        observations.append(dict(receipt, **row, key=f"{name}:row:{i}", receipts=[key]))
    snapshot = dict(
        PIN,
        evaluation_id="synthetic:" + name,
        generation=request["generation"],
        request_digest=digest(request),
        revision=digest([request, rows, calendars]),
        method_version="v1",
        observations=observations,
        receipts=receipts,
        calendars=calendars,
        capabilities=[],
        findings=[],
        failures=[],
        cohorts=[],
    )
    return {"request": request, "evidence": snapshot, "payloads": payloads}


def export():
    cases, requests, views = {}, {}, []
    for name, role, table in scenarios():
        rows = [row for history_rows in table.values() for row in history_rows]
        members = [
            (items[0] if items else attributes(s))["candidate"]["key"]
            for s, items in table.items()
        ]
        selection = {
            "members": members,
            "active": members,
            "selected": members[0],
            "comparison": None,
            "horizon": "previous",
            "currency_mode": "same_currency",
        }
        request = dict(
            PIN,
            **selection,
            role=role,
            window=WINDOW,
            generation=1,
            scope="monitor",
            method_version="v1",
        )
        cases[name] = evidence(name, request, rows)
        if name == role:
            requests[role] = request
            view = dict(
                selection,
                filters=[],
                scale="native",
                context={
                    "macro": "curve",
                    "equities": "cohort",
                    "commodities": "chain",
                }[role],
                scroll_anchor=None,
                last_focus=None,
                desktop={"left_percent": 62, "upper_percent": 62},
            )
            views.append(
                {
                    "role": role,
                    "tab_id": "tab:" + role,
                    "widget_id": "widget:" + role,
                    "view": view,
                }
            )
    saved = {
        "schema_version": "monitor-v1",
        "version": 1,
        "active_role": "macro",
        "window": WINDOW,
        "views": views,
    }
    rewritten = dict(
        saved,
        views=[
            dict(v, tab_id=f"copy:t{i}", widget_id=f"copy:w{i}")
            for i, v in enumerate(views)
        ],
    )
    permissions = {
        "owner": ["view", "edit", "evaluate", "export"],
        "reader": ["view", "evaluate"],
        "revoked": [],
        "anonymous": [],
        "no_credentials": ["view"],
    }
    return encode(
        {
            "synthetic": True,
            "extended_acceptance": "open",
            "saved": saved,
            "rewritten": rewritten,
            "requests": requests,
            "clocks": CLOCKS,
            "permissions": permissions,
            "cases": cases,
        }
    )


if __name__ == "__main__":
    print(export())
