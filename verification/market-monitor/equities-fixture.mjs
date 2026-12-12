import assert from "node:assert/strict";
import { dates, fundId, funds, hash, period, requestHash } from "./equities-check.mjs";

const missing = { reason: "Synthetic MM4 exercise" };
const revision = hash("MM4 synthetic split, missing session, tie and currency mismatch");
const acquired = period.cutoff;
const basis = "splits_only";
const provider = "fmp";
const operation = "equity/price/historical";
const receipt = { key: "mm4", provider, operation, acquired, content_sha256: revision };
const calendar = { key: "mm4", revision, zone: "America/New_York", cadence: "Daily",
  start: period.start, end: period.end, sessions: dates, holidays: [], delay_seconds: 0 };
function identity(ticker, key, exchange, currency, instrument_type) {
  return { ticker, key, exchange, currency, instrument_type, kind: "listing", provider, identifier: ticker,
    issuer: "Synthetic " + ticker, share_class: missing, exposure: missing };
}
export const euro = identity("MM4", "fmp:XETRA:MM4:EUR:stock", "XETRA", "EUR", "stock");
function prices(candidate, values) {
  return values.flatMap((amount, i) => {
    if (!amount) return [];
    const key = "sim:" + candidate.ticker + ":" + i;
    return [{ ...receipt, key, candidate, content_sha256: hash(key + amount), receipts: [receipt.key],
      field: "close", institution: "Synthetic", revision: null, amount, scale: "1", unit: "currency/share",
      currency: candidate.currency, basis, cadence: "Daily", session: dates[i], observed: dates[i],
      zone: calendar.zone, calendar: calendar.key, published: missing, vintage: missing }];
  });
}

function finding(instrument, measure, rows, value, expression, exclusions = [], scope = "cohort") {
  return { status: "checked", mark: { scope, instrument, measure, observed: period.end, revision },
    method_id: measure.split(".").at(-1), exclusions, expression, value, independent: value,
    operands: rows.map(o => ({ observation_key: o.key, amount: o.amount, factor: "1" })),
    residual: "0", tolerance: "0" };
}

function moves(paths, exclusions) {
  const pairs = paths.slice(0, 3).map(path => path.slice(-2));
  const results = pairs.flatMap(([a, b], i) => {
    const value = ["1", "1", "-2"][i];
    const expression = "100 × (" + b.amount + " / " + a.amount + " − 1) %";
    const key = a.candidate.key;
    return [finding(key, "return_pct", [a, b], value, expression),
      finding(key, "previous.return_pct", [a, b], value, expression, [], "history")];
  });
  const counts = { advancing: "2", unchanged: "0", declining: "1", excluded: "1" };
  for (const [name, value] of Object.entries(counts)) {
    const expression = name === "excluded" ? "4 − 3" : "count(" + name + ") = " + value + " of 3";
    results.push(finding("watchlist:fund", name, pairs.flat(), value, expression, exclusions));
  }
  return results;
}

// Exercise the installed renderer using invented prices only. A 2:1 split
// follows the third session. Unadjusted closes would imply a spurious loss.
export function replay(req) {
  assert.deepEqual([req.selected, req.comparison, req.currency_mode, req.horizon],
    [euro.key, fundId("XLK"), "same_currency", "previous"]);
  const adjusted = [198, 202, 200, 101].map((n, i) => String(i < 3 ? n / 2 : n));
  const amounts = [adjusted, ["98", "99", "100", "101"], ["80", "90", "100", "98"], ["10", "9", null, "11"]];
  const paths = funds.map((s, i) => prices(identity(s, fundId(s), "NYSE_ARCA", "USD", "fund"), amounts[i]));
  const exclusions = [{ instrument: fundId("XLB"), reason: "missing_endpoint" }];
  const capabilities = req.members.flatMap(instrument => ["access", "method"].map(dimension => ({
    instrument, dimension, status: "available", operations: ["evaluate"], evidence_revision: req.guide_sha256,
  })));
  return { schema_version: "monitor-v1", guide_sha256: req.guide_sha256, generation: req.generation,
    method_version: "v1", evaluation_id: "synthetic-mm4", request_digest: requestHash(req), revision, capabilities,
    receipts: [receipt], calendars: [calendar], observations: [...paths.flat(), ...prices(euro, ["12", "13", "14", "15"])],
    cohorts: [{ members: funds.map(fundId), horizon: req.horizon, start: dates[2], end: period.end,
      basis, membership: missing, included: funds.slice(0, 3).map(fundId), exclusions }],
    findings: moves(paths, exclusions), failures: [
      { instruments: [req.selected, req.comparison], scope: "comparison", code: "currency_mismatch", retryable: false },
      { instruments: [fundId("XLB")], scope: "history", code: "missing_endpoint", retryable: false },
    ] };
}
