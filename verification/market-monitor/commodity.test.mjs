import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import test from "node:test";
import { calculate, reconstruct, replay } from "./commodity-check.mjs";

test("exact price signs and fund ratios survive display rounding", () => {
  assert.deepEqual(calculate(["-5.025", "0"]), { level: "0.00", moves: [] });
  assert.equal(calculate(["-0.005"]).level, "-0.01");
  const result = calculate(["3", "7", "4"], true);
  assert.deepEqual(result.moves, [["-300", "7", "-42.86%"], ["100", "3", "+33.33%"]]);
  assert.throws(() => calculate(["3", null]));
  assert.throws(() => calculate(["0", "7", "4"], true));
});

function fixture() {
  const unknown = { reason: "The reviewed source does not establish this attribute." };
  const key = "fred:DCOILWTICO";
  const revision = "b".repeat(64);
  const candidate = { kind: "reference", key, identifier: "DCOILWTICO", provider: "fred",
    location: "Cushing, Oklahoma", grade: "West Texas Intermediate", classification: unknown, convention: unknown };
  const receipt = { key: "private", provider: "fred", operation: "economy/fred_series",
    acquired: "2026-12-11T00:00:00Z", content_sha256: "a".repeat(64) };
  return { revision, request_digest: "d".repeat(64), guide_sha256: "c".repeat(64), method_version: "v1", receipts: [receipt],
    capabilities: [{ instrument: key, dimension: "access", status: "available", operations: ["evaluate"] }],
    failures: [], observations: [{ provider: "fred", operation: receipt.operation, acquired: receipt.acquired,
      candidate, field: candidate.identifier, currency: "USD", scale: "1", unit: "Dollars per Barrel",
      institution: "U.S. Energy Information Administration", basis: "native", cadence: "Daily", receipts: [receipt.key] }],
    findings: ["previous", "window"].flatMap(h => ["native", "return_pct"].map(method_id => ({
      mark: { instrument: key, revision, measure: h + "." + method_id, scope: "history" },
      method_id, status: "blocked", reason: "unknown_schedule", operands: [], value: null, independent: null,
    }))) };
}

test("synthetic negative, zero and absent WTI leave the original receipt unchanged", () => {
  const original = fixture();
  const data = replay(original, 11);
  const info = reconstruct("DCOILWTICO", data);
  assert.deepEqual(info.rows.map(o => o.amount), ["-5.025", "0"]);
  assert.equal(data.generation, 11);
  assert.equal(original.observations.length, 1);
  assert.equal(original.receipts[0].content_sha256, "a".repeat(64));
  assert.doesNotMatch(JSON.stringify(info.receipt), /private|-5.025/);
  assert.equal(replay(original, 12, true).observations.length, 0);
  assert.throws(() => reconstruct("DCOILWTICO", replay(original, 12, true)));
});

test("reject reclassification, broken receipt joins, fabricated movement and corrupt signs", () => {
  for (const change of [
    o => { o.candidate.classification = "physical"; },
    o => { o.receipts = ["wrong"]; },
    o => { o.amount = "5.025"; },
    o => { o.unit = "USD/share"; },
    (_, data) => { data.findings[0].value = "0"; },
    (_, data) => { data.receipts[0].content_sha256 = "private"; },
  ]) {
    const data = replay(fixture(), 7);
    change(data.observations[0], data);
    assert.throws(() => reconstruct("DCOILWTICO", data));
  }
});

test("failed sessions disclose only the stage", async () => {
  const { run } = await import("./commodity.mjs");
  const result = await run("private", async () => { throw Error("secret"); });
  assert.deepEqual(result, { failed: "session" });
});

function listed(symbol) {
  const data = fixture();
  const key = "fmp:NYSE_ARCA:" + symbol + ":USD:fund";
  const candidate = { kind: "listing", provider: "fmp", key, identifier: symbol, ticker: symbol,
    currency: "USD", exchange: "NYSE_ARCA", instrument_type: "fund",
    share_class: { reason: "No separate fund class in the coverage record." },
    issuer: symbol === "GLD" ? "SPDR Gold Shares" : "Invesco DB Commodity Index Tracking Fund",
    exposure: symbol === "GLD" ? "bullion" : "futures" };
  data.capabilities[0].instrument = key;
  const [r] = data.receipts;
  r.provider = "fmp";
  r.operation = "equity/price/historical";
  data.observations = ["3", "5", "7", "4"].map((amount, i) => {
    const observed = "2026-12-0" + (i + 1);
    const sha = createHash("sha256").update([key, observed, amount, "splits_only"].join(":")).digest("hex");
    return { key: "close:" + sha, content_sha256: sha, amount, observed, session: observed, candidate,
      provider: "fmp", operation: r.operation, acquired: r.acquired, receipts: [r.key], field: "close",
      currency: "USD", unit: "currency/share", scale: "1", institution: "Financial Modeling Prep",
      cadence: "Daily", basis: "splits_only" };
  });
  const [a, , b, end] = data.observations;
  data.findings = [a, b].map((row, i) => {
    const value = i ? { numerator: "-300", denominator: "7" } : { numerator: "100", denominator: "3" };
    return { method_id: "return_pct", status: "checked", residual: "0", tolerance: "0",
      mark: { instrument: key, scope: "history", observed: end.observed, revision: data.revision,
        measure: i ? "previous.return_pct" : "window.return_pct" },
      operands: [row, end].map(o => ({ observation_key: o.key, amount: o.amount, factor: "1" })),
      expression: "100 × (4 / " + row.amount + " − 1) %", value, independent: { ...value } };
  });
  return data;
}

test("fund receipts distinguish bullion and futures and compare ratios before rounding", () => {
  for (const [symbol, exposure] of [["GLD", "bullion"], ["DBC", "futures"]]) {
    const data = listed(symbol);
    const info = reconstruct(symbol, data);
    assert.deepEqual(info.changes, ["-42.86%", "+33.33%"]);
    assert.equal(info.receipt.exposure, exposure);
    assert.doesNotMatch(JSON.stringify(info.receipt), /private|42.86|-300/);
    data.findings[0].independent = { numerator: "33333333", denominator: "1000000" };
    assert.throws(() => reconstruct(symbol, data));
    data.observations[0].candidate.exposure = "spot";
    assert.throws(() => reconstruct(symbol, { ...data, findings: listed(symbol).findings }));
  }
});

test("Henry Hub spot requires EIA attribution and its own gas quantity unit", () => {
  const data = replay(fixture(), 7);
  const key = "fred:DHHNGSP";
  data.capabilities[0].instrument = key;
  for (const f of data.findings) f.mark.instrument = key;
  for (const o of data.observations) {
    o.candidate = { kind: "reference", provider: "fred", identifier: "DHHNGSP", key,
      classification: "physical", location: "Henry Hub", convention: "spot",
      grade: { reason: "The reviewed source does not establish this attribute." } };
    o.field = "DHHNGSP";
    o.unit = "Dollars per Million BTU";
    o.amount = "3.25";
    o.content_sha256 = createHash("sha256").update([key, o.observed, o.amount, "native"].join(":")).digest("hex");
    o.key = "native:" + o.content_sha256;
  }
  assert.equal(reconstruct("DHHNGSP", data).receipt.exposure, "spot");
  for (const change of [{ unit: "Dollars per Barrel" }, { institution: "Federal Reserve" }]) {
    const corrupt = structuredClone(data);
    Object.assign(corrupt.observations[0], change);
    assert.throws(() => reconstruct("DHHNGSP", corrupt));
  }
});
