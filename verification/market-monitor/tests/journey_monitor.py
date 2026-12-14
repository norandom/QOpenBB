"""Evaluate browser requests with the production gateway and synthetic provider rows."""

import asyncio
import json
import os
import sys
from unittest.mock import patch

from qopenbb_data.modeling.monitor import contracts, transport
from qopenbb_data.modeling.monitor.gateway import Gateway
from qopenbb_data.modeling.monitor.registry import CORE, FMP
from qopenbb_data.modeling.service.ports import Principal

from tests.monitor.replay import DATES, SCREENS, STOCKS
from tests.monitor.test_prices import reply


async def synthetic(url, params):
    def populate(route, rows, meta):
        symbol = params.get("symbol") or params["query"]
        if symbol not in SCREENS["equities"]:
            rows.clear()
        elif route == FMP.routes[-1]:
            values = SCREENS["equities"][symbol].split()
            days = DATES if len(values) == len(DATES) else [DATES[0], *DATES[-2:]]
            rows[:] = [
                {"date": day, "close": float(amount)}
                for day, amount in zip(days, values, strict=True)
                if params["start_date"] <= day <= params["end_date"]
            ]
        elif symbol in STOCKS:
            rows[0] = {
                "symbol": symbol,
                "name": STOCKS[symbol],
                "currency": "USD",
                "share_class": "common",
                "instrument_type": "stock",
            }
            rows[0]["exchange" if route == FMP.routes[0] else "stock_exchange"] = (
                "NASDAQ"
            )
        else:
            rows[0].update(symbol=symbol, name=CORE[symbol].candidate.issuer)
        meta["retrieved_at"] = "2026-12-11T22:00:00Z"
        meta["bounds"]["returned_count"] = len(rows)

    return reply(url, params, change=populate)


async def main():
    operation, body = json.load(sys.stdin)
    principal = Principal(subject="journey")
    gateway = Gateway(transport.Reader())
    with patch.object(transport, "_fetch", synthetic):
        if operation == "resolve":
            result = await gateway.resolve(
                contracts.Query.model_validate(body), principal
            )
        else:
            result = await gateway.evaluate(
                contracts.Request.model_validate_json(json.dumps(body)), principal
            )
    print(result.model_dump_json())


if __name__ == "__main__":
    os.environ.update(
        QOPENBB_MONITOR_PROVIDERS="fmp",
        QOPENBB_MONITOR_ENTITLEMENTS='{"journey":["fmp"]}',
    )
    asyncio.run(main())
