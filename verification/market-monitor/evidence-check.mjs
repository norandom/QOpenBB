import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { hash, requestHash } from "./equities-check.mjs";
import { calculate, period, reconstruct } from "./macro-check.mjs";

const digest = "6f97f8128606b7e8d2eb82da5992c9766a1e6eefe9039ae63c8423dac539c108";
const instrument = "fred:DFII10";
const symbol = "DFII10";
const window = period(symbol);

// Independent decimal arithmetic for the synthetic examples in sections 3 and 4.
// No provider values enter this process.
const worked = `
import json
from decimal import Decimal as D
def bp(a,b,base=100):
    return (D(b)-D(a))*base
def change(a,b):
    if a > 0 and b is not None and b >= 0:
        return 100*(D(b)/a-1)
def breadth(moves):
    valid = [v for v in moves if v is not None]
    counts = [valid.count(i) for i in [1,0,-1]]
    return counts+[len(moves)-len(valid),100*counts[0]//len(valid) if valid else None]
current, prior = bp('3.94','4.42'), bp('3.93','4.39')
stock = change(400,408)
assert current == 48 and prior == 46 and current-prior == 2
assert bp('2.05','2.12') == bp('0.0205','0.0212',10000) == 7
assert D('-0.15')-D('-0.30') == D('0.15')
assert stock == 2 and change(75,D('73.50')) == -2
assert change(75,0) == -100 and all(change(*p) is None for p in [(0,1),(-1,1),(1,-1),(1,None)])
assert D(408)*100/384 == D('106.25') and D(384)*100/384 == 100
assert stock-change(600,606) == 1 and change(600,606) == 1
assert D('3.2')-D('3.0') == D('0.2')
spread = D('73.60')-D('74.00')
assert -spread == D('0.40')
assert breadth([1,1,1,0,-1,-1]) == [3,1,2,0,50]
assert breadth([1,1,1,0,-1,None]) == [3,1,1,1,60]
assert breadth([None])[-1] is None
print(json.dumps(dict(spread=str(spread), guideSections=[3,4])))
`;
export function examples(guide) {
  assert.equal(hash(guide), digest);
  return JSON.parse(execFileSync("python3", ["-I", "-c", worked], {
    timeout: 5000, env: { PATH: process.env.PATH }, stdio: ["ignore", "pipe", "pipe"],
  }));
}

export function level(row, scale) {
  const places = { native: 0, million: 6, billion: 9 }[scale];
  assert.ok(Number.isInteger(places));
  const [whole, fraction = ""] = row.amount.replace(/^-/, "").split(".");
  const digits = whole.padStart(places + 1, "0");
  const sign = row.amount.startsWith("-") ? "-" : "";
  const amount = places ? sign + digits.slice(0, -places) + "." + digits.slice(-places) + fraction : row.amount;
  const unit = (places ? scale + " " : "") + row.unit;
  const label = calculate(amount, amount, "rate_bp").level;
  const value = Number(amount);
  const direction = value < 0 ? "negative" : value ? "positive" : "zero";
  const text = label + " " + unit;
  const expression = row.amount + " × 1";
  const substitution = (places ? "(" + expression + ") / 10^" + places : expression) + " ≈ " + text;
  return { amount, value, label, unit, substitution,
    tooltip: [instrument, row.observed, symbol, text, direction].join(" · ") };
}

export function expression(a, b) {
  return "(" + b.amount + " × 100) − (" + a.amount + " × 100) bp";
}

// Large synthetic magnitudes distinguish million and billion axis labels.
// The exercise never grants permissions to an acquired record.
export function simulated(req) {
  const revision = hash("simulated MM6 display scale");
  const missing = { reason: "Synthetic only" };
  const acquired = window.cutoff;
  const provider = "fred";
  const cadence = "Daily";
  const zone = "America/New_York";
  const receipt = { key: "mm6", provider, operation: "economy/fred_series", acquired, content_sha256: revision };
  const sessions = ["2026-12-04", "2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10"];
  const observations = sessions.map((observed, i) => {
    const amount = ["1000000000", "3000000000", "2000000000", "2050000000", "2120000000"][i];
    const content_sha256 = hash([instrument, observed, amount, "native"].join(":"));
    return { ...receipt, key: "native:" + content_sha256, content_sha256, receipts: ["mm6"], field: symbol,
      candidate: { kind: "series", provider, identifier: symbol, key: instrument, cadence,
        seasonal_adjustment: "Not Seasonally Adjusted" },
      institution: "Board of Governors of the Federal Reserve System (US)", amount, scale: "1",
      basis: "native", unit: "Percent", currency: missing, observed, session: observed, cadence, zone,
      revision: null, calendar: "mm6", published: missing, vintage: missing };
  });
  const capabilities = ["access", "method", "redistribution"].map(dimension => ({
    instrument, dimension, status: "available", evidence_revision: digest,
    operations: [dimension === "redistribution" ? "export" : "evaluate"],
  }));
  capabilities.push({ dimension: "timing", instrument, status: "unavailable",
    reason: "retrospective, freshness unknown, age 0 days" });
  const findings = ["previous", "window"].map((horizon, i) => {
    const rows = [observations[i ? 0 : 3], observations[4]];
    const value = i ? "112000000000" : "7000000000";
    return { status: "checked", mark: { scope: "history", instrument, observed: window.end, revision,
      measure: horizon + ".rate_bp" }, method_id: "rate_bp", value, independent: value, exclusions: [],
      expression: expression(...rows), residual: "0", tolerance: "0",
      operands: rows.map(o => ({ observation_key: o.key, amount: o.amount, factor: "100" })) };
  });
  return { schema_version: "monitor-v1", guide_sha256: digest, generation: req.generation, revision,
    evaluation_id: "synthetic-mm6", method_version: "v1", request_digest: requestHash(req), capabilities,
    receipts: [receipt], observations, findings, cohorts: [],
    failures: [{ instruments: [instrument], scope: "history", code: "synthetic_exclusion", retryable: false }],
    calendars: [{ key: "mm6", revision, zone, cadence, sessions, holidays: [], delay_seconds: 0,
      start: window.start, end: window.end }] };
}

export function expectedExport(data, scale) {
  assert.equal(data.evaluation_id, "synthetic-mm6");
  return { schema_version: "monitor-v1", guide_sha256: digest, revision: data.revision,
    status: "exported", scale, scope: "monitor",
    exclusions: [{ instrument, reason: "history.synthetic_exclusion" }],
    rows: data.observations.map(o => ({ field: symbol, basis: "native", unit: "Percent",
      amount: level(o, scale).amount, mark: { scope: "monitor", instrument, observed: o.observed,
        measure: symbol, revision: data.revision } })) };
}

export function audit(req, data, guide, scale, output) {
  assert.deepEqual([req.window, req.selected, req.members, req.active, req.scope, req.role, req.comparison, req.horizon],
    [window, instrument, [instrument], [instrument], "monitor", "macro", null, "previous"]);
  assert.deepEqual([req.guide_sha256, data.guide_sha256, hash(guide), data.request_digest, data.generation],
    [digest, digest, digest, requestHash(req), req.generation]);
  const methods = data.capabilities.filter(c => c.instrument === instrument && c.dimension === "method");
  assert.equal(methods.length, 1);
  assert.deepEqual([methods[0].status, methods[0].evidence_revision], ["available", digest]);
  const { rows, receipt } = reconstruct(symbol, data);
  assert.deepEqual(receipt.gaps, []);
  for (const [i, name] of ["previous", "window"].entries()) {
    const f = data.findings.find(f => f.mark.measure === name + ".rate_bp");
    assert.equal(f.expression, expression(rows[i ? 0 : rows.length - 2], rows.at(-1)));
  }
  if (output !== undefined) assert.deepEqual(output, expectedExport(data, scale));
  return receipt;
}

export function redistribution(data) {
  const grants = data.capabilities.filter(c => c.instrument === instrument && c.dimension === "redistribution");
  assert.equal(grants.length, 1);
  assert.equal(grants[0].status, "unavailable");
  assert.ok(grants[0].reason);
  return { redistribution: "unavailable", download: "untested" };
}
