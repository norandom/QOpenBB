import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";

const dates = ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04"];
export const period = { start: dates[0], end: dates.at(-1), cutoff: "2026-12-11T00:00:00Z", zone: "UTC" };
const unknown = { reason: "The reviewed source does not establish this attribute." };
const funds = {
  GLD: ["SPDR Gold Shares", "bullion"],
  DBC: ["Invesco DB Commodity Index Tracking Fund", "futures"],
};
export const symbols = ["DCOILWTICO", "DHHNGSP", ...Object.keys(funds)];
export const id = s => funds[s] ? "fmp:NYSE_ARCA:" + s + ":USD:fund" : "fred:" + s;
const hash = value => createHash("sha256").update(value).digest("hex");

function expected(symbol) {
  assert.ok(symbols.includes(symbol));
  const common = { key: id(symbol), identifier: symbol };
  if (funds[symbol]) {
    const [issuer, exposure] = funds[symbol];
    return { ...common, kind: "listing", provider: "fmp", ticker: symbol, exchange: "NYSE_ARCA",
      instrument_type: "fund", currency: "USD", issuer, exposure,
      share_class: { reason: "No separate fund class in the coverage record." } };
  }
  const oil = symbol === "DCOILWTICO";
  return { ...common, kind: "reference", provider: "fred",
    location: oil ? "Cushing, Oklahoma" : "Henry Hub", grade: oil ? "West Texas Intermediate" : unknown,
    classification: oil ? unknown : "physical", convention: oil ? unknown : "spot" };
}

// Compare exact returns before applying the signed two-decimal display convention.
const arithmetic = `
import json, sys
from fractions import Fraction as F
values, fund = json.load(sys.stdin)
prices = list(map(F, values))
def label(n, signed=False):
    cents = int(abs(n)*100 + F(1,2))
    sign = "-" if n < 0 else "+" if n and (signed or not cents) else ""
    return sign + str(cents//100) + "." + str(cents%100).zfill(2)
moves = []
if fund:
    for base in [prices[-2], prices[0]]:
        x = (prices[-1]-base)*100/base
        moves.append([str(x.numerator), str(x.denominator), label(x, True)+"%"])
print(json.dumps(dict(level=label(prices[-1]), moves=moves)))
`;
export function calculate(values, fund = false) {
  assert.ok(values.length);
  for (const value of values) assert.match(value, fund ? /^\d+(?:\.\d+)?$/ : /^-?\d+(?:\.\d+)?$/);
  return JSON.parse(execFileSync("python3", ["-I", "-c", arithmetic], {
    input: JSON.stringify([values, fund]), timeout: 5000,
    env: { PATH: process.env.PATH }, stdio: ["pipe", "pipe", "pipe"],
  }));
}

function digest(value) {
  assert.match(value, /^[a-f0-9]{64}$/);
  return value;
}

function source(symbol, data) {
  const candidate = expected(symbol);
  const { key, provider } = candidate;
  const fund = provider === "fmp";
  const unit = fund ? "currency/share" : symbol === "DHHNGSP" ? "Dollars per Million BTU" : "Dollars per Barrel";
  const institution = fund ? "Financial Modeling Prep" : "U.S. Energy Information Administration";
  const operation = fund ? "equity/price/historical" : "economy/fred_series";
  const basis = fund ? "splits_only" : "native";
  const field = fund ? "close" : symbol;
  assert.equal(data.method_version, "v1");
  assert.ok(data.capabilities.some(c => c.instrument === key && c.dimension === "access" &&
    c.status === "available" && c.operations.includes("evaluate")));
  const all = data.observations.filter(o => o.candidate.key === key);
  const receipts = data.receipts.filter(r => r.key === all[0].receipts[0]);
  assert.equal(receipts.length, 1);
  const [r] = receipts;
  assert.ok(Number.isFinite(Date.parse(r.acquired)));
  assert.deepEqual([r.operation, r.provider], [operation, provider]);
  for (const o of all) {
    assert.deepEqual(o.candidate, candidate);
    assert.deepEqual([o.provider, o.operation, o.acquired, o.receipts], [provider, operation, r.acquired, [r.key]]);
    assert.deepEqual([o.field, o.unit, o.scale, o.currency, o.basis, o.cadence, o.institution],
      [field, unit, "1", "USD", basis, "Daily", institution]);
    assert.match(o.observed, /^\d{4}-\d\d-\d\d$/);
    assert.ok(o.observed <= period.end && o.observed <= r.acquired.slice(0, 10));
    if (fund) assert.equal(o.session, o.observed);
    const sha = hash([key, o.observed, o.amount, basis].join(":"));
    assert.deepEqual([o.content_sha256, o.key], [sha, (fund ? "close:" : "native:") + sha]);
  }
  const rows = all.filter(o => o.observed >= period.start).sort((a, b) => a.observed.localeCompare(b.observed));
  assert.ok(rows.length && new Set(rows.map(o => o.observed)).size === rows.length);
  assert.ok(rows.every(o => dates.includes(o.observed)));
  if (fund) assert.deepEqual(rows.map(o => o.observed), dates);
  return { rows, candidate, symbol, institution, basis, unit, fund, sourceHash: digest(r.content_sha256) };
}

function movements(data, info, moves) {
  const { rows, fund, candidate } = info;
  const method = fund ? "return_pct" : "native";
  return ["previous", "window"].map((horizon, index) => {
    const matches = data.findings.filter(({ mark }) => mark.instrument === candidate.key &&
      mark.scope === "history" && mark.measure === horizon + "." + method);
    assert.equal(matches.length, 1);
    const [f] = matches;
    assert.deepEqual([f.method_id, f.mark.revision], [method, data.revision]);
    if (!fund) {
      assert.deepEqual([f.status, f.reason, f.value, f.independent, f.operands],
        ["blocked", "unknown_schedule", null, null, []]);
      return "—";
    }
    const a = index ? rows[0] : rows.at(-2);
    const b = rows.at(-1);
    assert.deepEqual([f.status, f.mark.observed, f.residual, f.tolerance], ["checked", b.observed, "0", "0"]);
    assert.deepEqual(f.operands, [a, b].map(o => ({ observation_key: o.key, amount: o.amount, factor: "1" })));
    assert.equal(f.expression, "100 × (" + b.amount + " / " + a.amount + " − 1) %");
    const [numerator, denominator, label] = moves[index];
    for (const value of [f.value, f.independent]) assert.deepEqual(value, { numerator, denominator });
    return label;
  });
}

export function reconstruct(symbol, data) {
  const info = source(symbol, data);
  const { rows, fund, candidate, unit, institution, sourceHash } = info;
  const { level, moves } = calculate(rows.map(o => o.amount), fund);
  const changes = movements(data, info, moves);
  const receipt = { symbol, sourceHash, request: digest(data.request_digest), revision: digest(data.revision), guide: digest(data.guide_sha256),
    acquired: rows[0].acquired, operation: rows[0].operation,
    institution, unit, currency: "USD", basis: info.basis, dates: rows.map(o => o.observed),
    exposure: fund ? candidate.exposure : candidate.convention === "spot" ? "spot" : "unresolved",
    changes: fund ? { method: "return_pct", residual: "0", tolerance: "0" } : "unknown_schedule" };
  return { ...info, level, changes, latest: rows.at(-1), receipt };
}

// These browser-only fixtures retain the schema and never enter live evidence.
export function replay(original, generation, empty = false) {
  const data = structuredClone(original);
  data.generation = generation;
  data.evaluation_id = empty ? "synthetic-absent" : "synthetic-signed";
  data.revision = hash(data.evaluation_id);
  data.receipts[0].content_sha256 = hash(data.evaluation_id + "-input");
  for (const f of data.findings) f.mark.revision = data.revision;
  data.observations = empty ? [] : ["-5.025", "0"].map((amount, index) => {
    const observed = index ? period.end : period.start;
    const sha = hash([id("DCOILWTICO"), observed, amount, "native"].join(":"));
    return { ...data.observations[0], observed, amount, key: "native:" + sha, content_sha256: sha };
  });
  data.failures.push({ instruments: [id("DCOILWTICO")], scope: "history", code: "missing_data", retryable: true });
  return data;
}
