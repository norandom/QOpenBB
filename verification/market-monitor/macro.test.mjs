import assert from "node:assert/strict";
import test from "node:test";
import { createHash } from "node:crypto";
import { run, gap } from "./macro.mjs";
import { calculate, reconstruct } from "./macro-check.mjs";

const days = ["2026-12-04", "2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10"];
const fridays = ["2026-11-20", "2026-11-27", "2026-12-04"];

test("native precision, half-up rounding and signed subincrement moves", () => {
  assert.deepEqual(calculate("2.005", "2.00500000000000000001", "rate_bp"), {
    level: "2.01", amount: "0.00000000000000000100", change: "+0.000000000000000001 bp",
  });
  assert.equal(calculate("-0.41", "-0.414", "points").change, "-0.00 points");
  assert.equal(calculate("0", "0", "points").change, "0.00 points");
});

function snapshot(symbol = "DFII10", dates = days) {
  const weekly = symbol === "NFCI";
  const instrument = "fred:" + symbol;
  const unit = weekly ? "Index" : "Percent";
  const cadence = weekly ? "Weekly, Ending Friday" : "Daily";
  const institution = weekly ? "Federal Reserve Bank of Chicago" :
    "Board of Governors of the Federal Reserve System (US)";
  const candidate = { kind: "series", identifier: symbol, key: instrument, provider: "fred",
    seasonal_adjustment: "Not Seasonally Adjusted", cadence };
  const receipt = { key: "receipt", content_sha256: "a".repeat(64), provider: "fred",
    operation: "economy/fred_series", acquired: "2026-12-12T10:01:02Z" };
  const observations = dates.map((observed, i) => ({
    ...receipt, candidate, field: symbol, institution, cadence, unit, basis: "native", scale: "1",
    amount: String(-i), observed, key: observed, receipts: ["receipt"],
    published: { reason: "Unknown" }, vintage: { reason: "Unknown" },
  }));
  for (const o of observations) {
    o.content_sha256 = createHash("sha256").update([instrument, o.observed, o.amount, o.basis].join(":")).digest("hex");
    o.key = "native:" + o.content_sha256;
  }
  const revision = "b".repeat(64);
  const method_id = weekly ? "points" : "rate_bp";
  const factor = weekly ? "1" : "100";
  const end = observations.at(-1);
  const findings = ["previous", "window"].map((horizon, i) => {
    const start = i ? observations[0] : observations.at(-2);
    const value = String((+end.amount - +start.amount) * +factor);
    return { status: "checked", method_id, value, independent: value, tolerance: "0", residual: "0",
      mark: { measure: horizon + "." + method_id, instrument, scope: "history",
        observed: end.observed, revision },
      operands: [start, end].map(o => ({ observation_key: o.key, amount: o.amount, factor })) };
  });
  return { revision, observations, findings, receipts: [receipt], guide_sha256: "c".repeat(64),
    method_version: "v1", failures: [], capabilities: [
      { instrument, dimension: "access", status: "available", operations: ["evaluate"] },
      { instrument, dimension: "timing", status: "unavailable", reason: "retrospective, freshness unknown, age " + (weekly ? 6 : 0) + " days" },
    ] };
}

test("resolve previous and window from scheduled sessions, independent of wire order", () => {
  const data = snapshot();
  data.observations.reverse();
  const daily = reconstruct("DFII10", data);
  assert.equal(daily.previous, "-100.00 bp from 2026-12-09");
  assert.equal(daily.window, "-400.00 bp");
  const weekly = reconstruct("NFCI", snapshot("NFCI", fridays));
  assert.equal(weekly.previous, "-1.00 points from 2026-11-27");
  assert.equal(weekly.window, "-2.00 points");
  assert.doesNotMatch(JSON.stringify(weekly.receipt), /amount|acquired|candidate/);
});

test("reject substituted operands, wrong dates, late releases and false historical claims", () => {
  for (const change of [
    d => d.observations.splice(3, 1),
    d => d.observations[0].published = "2026-12-11T00:00:01Z",
    d => d.observations[2].vintage = "2026-12-12",
    d => d.capabilities[1].reason = "point_in_time",
    d => d.capabilities[1].reason = "retrospective, freshness fresh, age 0 days",
    d => d.capabilities[1].reason = "retrospective, freshness unknown, age 1 days",
    d => d.findings[0].operands[0].observation_key = days[0],
    d => d.findings[0].operands[1].factor = "1",
    d => d.findings[1].independent = d.findings[1].value = "400",
    d => d.findings[1].mark.revision = "d".repeat(64),
    d => d.observations[0].institution = "FRED",
    d => d.observations[1].amount = "0.001",
  ]) {
    const data = snapshot();
    change(data);
    assert.throws(() => reconstruct("DFII10", data));
  }
  assert.throws(() => reconstruct("NFCI", snapshot("NFCI", [...fridays, "2026-12-05"])));
});

test("an interior gap suppresses the trend without inventing a value", () => {
  const data = snapshot();
  data.observations.splice(2, 1);
  data.failures.push({ scope: "history", code: "missing_data", instruments: ["fred:DFII10"] });
  const result = reconstruct("DFII10", data);
  assert.deepEqual(result.receipt.gaps, ["2026-12-08"]);
  assert.equal(result.window, "-400.00 bp");
});


test("session failures expose only the fixed stage", async () => {
  const result = await run("private", async () => { throw Error("private session"); });
  assert.deepEqual(result, { failed: "session" });
});

test("synthetic replay isolates the missing date and later revision from the measured snapshot", () => {
  const original = snapshot();
  const synthetic = gap(original, 27);
  assert.notEqual(synthetic.revision, original.revision);
  assert.equal(synthetic.generation, 27);
  assert.deepEqual(reconstruct("DFII10", synthetic).receipt.gaps, ["2026-12-08"]);
  assert.equal(original.observations.length, 5);
  assert.deepEqual(original.failures, []);
  assert.ok(synthetic.failures.some(f => f.code === "vintage_after_cutoff"));
});

test("no reviewed calendar means levels only", () => {
  const data = snapshot();
  const symbol = "T10YIE";
  const instrument = "fred:" + symbol;
  for (const o of data.observations) {
    o.candidate.key = instrument;
    o.candidate.identifier = o.field = symbol;
    o.institution = "Federal Reserve Bank of St. Louis";
    o.content_sha256 = createHash("sha256").update([instrument, o.observed, o.amount, o.basis].join(":")).digest("hex");
    o.key = "native:" + o.content_sha256;
  }
  for (const cap of data.capabilities) cap.instrument = instrument;
  data.capabilities[1].reason = "retrospective, freshness unknown, age 1 days";
  for (const f of data.findings) {
    f.mark.instrument = instrument;
    Object.assign(f, { status: "blocked", value: null, independent: null, operands: [], reason: "unknown_schedule" });
  }
  assert.equal(reconstruct(symbol, data).previous, "—");
  data.findings[0].value = "0";
  assert.throws(() => reconstruct(symbol, data));
});
