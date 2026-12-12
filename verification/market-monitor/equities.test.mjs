import test from "node:test";
import assert from "node:assert/strict";
import { calculate, verify } from "./equities-check.mjs";

const days = ["2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10"];
const prices = {
  SPY: ["100", "99", "100", "101"], XLK: ["300", "303", "300", "303"],
  XLE: ["10", "9", "9", "9"], XLB: ["10", "12", "11", "10"],
  MSFT: ["10", "11", "11", "11"], AAPL: ["1", "2", "3", "1.01001"],
};

test("common sessions, exact ties, signed breadth and relative points", () => {
  const view = calculate(prices, "window", "MSFT", "SPY");
  assert.deepEqual(view.fund.order, ["SPY", "XLK", "XLB", "XLE"]);
  assert.deepEqual(view.fund.counts, [2, 1, 1, 0]);
  assert.deepEqual(view.stock.counts, [2, 0, 0, 0]);
  assert.equal(view.relative, "+9.00");
  assert.deepEqual(view.lines.SPY, ["100.00", "99.00", "100.00", "101.00"]);
  assert.deepEqual(view.rows.AAPL, ["1.01", "-66.33%", "+1.00%"]);
  assert.deepEqual(calculate(prices, "previous", "MSFT", "SPY").fund.counts, [2, 1, 1, 0]);
});

test("split-adjusted tie, absent prior close and exact ordering before rounding", () => {
  const split = ["200", "202", "200", "101"].map((p, i) => String(i < 3 ? p / 2 : p));
  const missing = { ...prices, XLK: split, XLB: ["10", "12", null, "10"] };
  const result = calculate(missing, "previous", "MSFT", "SPY");
  assert.deepEqual(result.fund.order, ["SPY", "XLK", "XLE"]);
  assert.deepEqual(result.fund.counts, [2, 1, 0, 1]);
  assert.equal(result.rows.XLB[1], "—");
  const different = { ...prices, XLK: ["300", "303", "300", "303.000000000000000001"] };
  assert.deepEqual(calculate(different, "previous", "MSFT", "SPY").fund.order,
    ["XLK", "SPY", "XLE", "XLB"]);
});

test("checked arithmetic must bind the exact operands, independent value and date", () => {
  const sources = days.map((observed, i) => ({ key: String(i), amount: prices.MSFT[i], observed }));
  const operands = [sources[0], sources[3]].map(o => ({ observation_key: o.key, amount: o.amount, factor: "1" }));
  const finding = { status: "checked", operands, value: "10", independent: "10", residual: "0", tolerance: "0",
    method_id: "return_pct", mark: { instrument: "MSFT", observed: days[3], scope: "history",
      measure: "window.return_pct", revision: "x" } };
  const check = f => verify({ findings: [f], revision: "x" }, "history", "MSFT", "window.return_pct",
    [sources[0], sources[3]], ["10", "1"]);
  check(finding);
  for (const patch of [{ status: "blocked" }, { independent: "11" }, { value: "9" }, { operands: operands.toReversed() },
    { mark: { ...finding.mark, observed: days[2] } }]) assert.throws(() => check({ ...finding, ...patch }));
});

test("injected fixture uses synthetic closes and withholds mixed currency", async () => {
  const { replay, euro } = await import("./equities-fixture.mjs");
  const { fundId, funds, period } = await import("./equities-check.mjs");
  const members = [...funds.map(fundId), "MSFT", "AAPL", euro.key];
  const req = { members, active: members, selected: euro.key, comparison: fundId("XLK"),
    generation: 9, window: period, currency_mode: "same_currency", horizon: "previous", guide_sha256: "1".repeat(64) };
  const fixture = replay(req);
  assert.deepEqual(fixture.cohorts[0].included, funds.slice(0, 3).map(fundId));
  assert.deepEqual(fixture.cohorts[0].exclusions, [{ instrument: fundId("XLB"), reason: "missing_endpoint" }]);
  assert.equal(fixture.findings.some(f => f.mark.scope === "comparison"), false);
  assert.equal(fixture.failures[0].code, "currency_mismatch");
  assert.equal(fixture.observations.find(o => o.candidate.key === euro.key).currency, "EUR");
  assert.throws(() => replay({ ...req, currency_mode: "local_returns" }));
});

test("browser failures never report private diagnostics", async () => {
  const { run } = await import("./equities.mjs");
  assert.deepEqual(await run("origin", async () => { throw Error("private diagnostic"); }), { failed: "session" });
});

test("FMP history requires one identified receipt and four eligible split-adjusted closes", async () => {
  const { history, hash, fundId } = await import("./equities-check.mjs");
  const key = fundId("SPY");
  const candidate = { key, kind: "listing", provider: "fmp", identifier: "SPY", ticker: "SPY",
    exchange: "NYSE_ARCA", currency: "USD", instrument_type: "fund", issuer: "Test fund" };
  const receipt = { key: "history", acquired: "2026-12-10T23:00:00Z", provider: "fmp",
    operation: "equity/price/historical", content_sha256: hash("fixture") };
  const observations = days.map((observed, i) => {
    const amount = prices.SPY[i];
    const digest = hash([key, observed, amount, "splits_only"].join(":"));
    return { ...receipt, candidate, observed, amount, receipts: [receipt.key], session: observed,
      field: "close", unit: "currency/share", scale: "1", currency: "USD", basis: "splits_only",
      cadence: "Daily", institution: "Financial Modeling Prep", key: "close:" + digest, content_sha256: digest };
  });
  const check = (rows, receipts = [receipt]) => history({ observations: rows, receipts }, "SPY");
  assert.equal(check(observations).revision, receipt.content_sha256);
  assert.throws(() => check(observations, [receipt, receipt]));
  assert.throws(() => check(observations.slice(1)));
  for (const patch of [{ basis: "total_return" }, { amount: "1.01" }, { currency: "EUR" }, { session: days[2] }]) {
    assert.throws(() => check([{ ...observations[0], ...patch }, ...observations.slice(1)]));
  }
});
