import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";

const board = "Board of Governors of the Federal Reserve System (US)";
const stLouis = "Federal Reserve Bank of St. Louis";
const daily = ["2026-12-04", "2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10"];
const fridays = ["2026-11-20", "2026-11-27", "2026-12-04"];
const definitions = {
  DFII10: [board, "Percent", "10Y real yield", daily],
  T10Y2Y: [stLouis, "Percent", "10Y−2Y reported spread"],
  T10YIE: [stLouis, "Percent", "10Y breakeven"],
  DTWEXBGS: [board, "Index Jan 2006=100", "Broad dollar"],
  STLFSI4: [stLouis, "Index", "Financial stress", fridays],
  NFCI: ["Federal Reserve Bank of Chicago", "Index", "Financial conditions", fridays],
};
export const symbols = Object.keys(definitions);
export function period(symbol) {
  const dates = definitions[symbol][3] ?? daily;
  return { start: dates[0], end: dates.at(-1), cutoff: "2026-12-11T00:00:00Z", zone: "UTC" };
}

// Keep source decimals off the command line and independent of both product checkers.
const arithmetic = `
import json, sys
from decimal import Decimal, getcontext, ROUND_HALF_UP
getcontext().prec = 512
getcontext().rounding = ROUND_HALF_UP
a, b, bp = json.load(sys.stdin)
end = Decimal(b)
move = (end - Decimal(a)) * (100 if bp else 1)
def label(value, movement=False):
    p = 2
    while movement and bp and value and abs(value) < Decimal("0.5").scaleb(-p):
        p += 1
    text = format(abs(value), f".{p}f")
    sign = "-" if value < 0 else "+" if value and (movement or not Decimal(text)) else ""
    return sign + text
print(json.dumps(dict(level=label(end), amount=format(move, "f"),
                      change=label(move, True) + (" bp" if bp else " points"))))
`;
export function calculate(start, end, method) {
  for (const value of [start, end]) assert.match(value, /^-?\d+(?:\.\d+)?$/);
  return JSON.parse(execFileSync("python3", ["-I", "-c", arithmetic], {
    input: JSON.stringify([start, end, method === "rate_bp"]), timeout: 5000,
    env: { PATH: process.env.PATH }, stdio: ["pipe", "pipe", "pipe"],
  }));
}

function digest(value) {
  assert.match(value, /^[a-f0-9]{64}$/);
  return value;
}

function source(symbol, data) {
  const [institution, unit, name, dates] = definitions[symbol];
  const cadence = dates === fridays ? "Weekly, Ending Friday" : "Daily";
  const instrument = "fred:" + symbol;
  const { start, end } = period(symbol);
  assert.equal(data.method_version, "v1");
  const cap = dimension => data.capabilities.find(c => c.instrument === instrument && c.dimension === dimension);
  assert.ok(cap("access").status === "available" && cap("access").operations.includes("evaluate"));
  assert.equal(cap("timing").status, "unavailable");

  assert.equal(data.receipts.length, 1);
  const [receipt] = data.receipts;
  assert.equal(receipt.provider, "fred");
  assert.equal(receipt.operation, "economy/fred_series");
  assert.match(receipt.acquired, /T.*(Z|\+00:00)$/);
  assert.ok(Number.isFinite(Date.parse(receipt.acquired)));
  for (const o of data.observations) {
    assert.deepEqual(o.candidate, { kind: "series", identifier: symbol, key: instrument, provider: "fred",
      seasonal_adjustment: "Not Seasonally Adjusted", cadence });
    assert.deepEqual([o.provider, o.operation, o.acquired, o.receipts],
      ["fred", receipt.operation, receipt.acquired, [receipt.key]]);
    assert.deepEqual([o.field, o.unit, o.scale, o.basis, o.institution, o.cadence],
      [symbol, unit, "1", "native", institution, cadence]);
    assert.match(o.observed, /^\d{4}-\d\d-\d\d$/);
    assert.ok(o.observed <= end && o.observed <= o.acquired.slice(0, 10));
    const hash = createHash("sha256").update(instrument + ":" + o.observed + ":" + o.amount + ":native").digest("hex");
    assert.equal(o.content_sha256, hash);
    assert.equal(o.key, "native:" + hash);
    if (dates === fridays) assert.equal(new Date(o.observed).getUTCDay(), 5);
    // Native FRED v1 supplies neither a release instant nor a dated vintage.
    assert.ok(o.published.reason && o.vintage.reason);
  }
  const rows = data.observations.filter(o => o.observed >= start)
    .sort((a, b) => a.observed.localeCompare(b.observed));
  assert.ok(rows.length && new Set(rows.map(o => o.observed)).size === rows.length);
  if (dates) assert.ok(rows.every(o => dates.includes(o.observed)));
  return { institution, unit, name, cadence, dates, rows, instrument, timing: cap("timing").reason,
    sourceHash: digest(receipt.content_sha256) };
}

function normalized(value) {
  assert.match(value, /^-?\d+(?:\.\d+)?$/);
  return value.replace(/(\.\d*?)0+$/, "$1").replace(/\.$/, "").replace(/^-0$/, "0");
}

function movement(data, info, horizon, method) {
  const { dates, rows, instrument } = info;
  const matches = data.findings.filter(f => f.mark.measure === horizon + "." + method);
  assert.equal(matches.length, 1);
  const [finding] = matches;
  const { mark, status, operands } = finding;
  assert.equal(finding.method_id, method);
  assert.deepEqual([mark.scope, mark.instrument, mark.revision], ["history", instrument, data.revision]);
  if (!dates) {
    assert.deepEqual([status, finding.reason, finding.value, finding.independent, operands],
      ["blocked", "unknown_schedule", null, null, []]);
    return "—";
  }
  const start = horizon === "previous" ? dates.at(-2) : dates[0];
  const a = rows.find(o => o.observed === start);
  const b = rows.find(o => o.observed === dates.at(-1));
  assert.ok(a && b);
  assert.equal(mark.observed, b.observed);
  assert.equal(status, "checked");
  assert.deepEqual(operands, [a, b].map(o => ({ observation_key: o.key, amount: o.amount,
    factor: method === "rate_bp" ? "100" : "1" })));
  const result = calculate(a.amount, b.amount, method);
  for (const amount of [finding.value, finding.independent]) {
    assert.equal(normalized(amount), normalized(result.amount));
  }
  assert.equal(normalized(finding.residual), "0");
  assert.equal(finding.tolerance, "0");
  return result.change + (horizon === "previous" ? " from " + start : "");
}

export function reconstruct(symbol, data) {
  const info = source(symbol, data);
  const { dates, rows, unit, sourceHash } = info;
  const gaps = dates?.filter(day => !rows.some(o => o.observed === day)) ?? [];
  if (gaps.length) assert.ok(data.failures.some(f => f.scope === "history" &&
    f.code === "missing_data" && f.instruments.includes(info.instrument)));
  const latest = rows.at(-1);
  // The approved calendars use New York civil dates. No provider delay is verified.
  const day = new Intl.DateTimeFormat("sv-SE", { timeZone: dates ? "America/New_York" : "UTC" })
    .format(new Date(period(symbol).cutoff));
  const ageDays = (Date.parse(day) - Date.parse(latest.observed)) / 86400000;
  assert.equal(info.timing, "retrospective, freshness unknown, age " + ageDays + " days");
  const method = unit === "Percent" ? "rate_bp" : "points";
  const level = calculate(latest.amount, latest.amount, method).level;
  const previous = movement(data, info, "previous", method);
  const window = movement(data, info, "window", method);
  const receipt = { symbol, sourceHash, revision: digest(data.revision), guide: digest(data.guide_sha256),
    last: latest.observed, ageDays, freshness: "unknown", count: rows.length, gaps, timing: "retrospective",
    moves: dates ? { method, previous: dates.at(-2), start: dates[0], residual: "0", tolerance: "0" }
      : "unknown_schedule" };
  return { ...info, latest, level, previous, window, receipt };
}
