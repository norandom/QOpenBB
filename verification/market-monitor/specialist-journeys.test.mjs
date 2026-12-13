import assert from "node:assert/strict";
import test from "node:test";
import { checkOriginal } from "./specialist-journeys.mjs";

const period = "2024-12-31";
const field = "gross_profit_margin";
const id = JSON.stringify([["META"], "ratios", field, period, 0]);
const record = { id, period, field, symbol: "META", amount: "0.68", revision: "edition" };
const envelope = { results: [{ symbol: "META", period_ending: period, [field]: "0.68" }],
  extra: { results_metadata: { __qopenbb_financial__: { dataset: "ratios", retrieved_at: "edition" } } } };
test("peer inspection matches the original index, issue, field, period, amount and revision", () => {
  checkOriginal("peer", [envelope], record);
  for (const [key, value] of Object.entries({ period: "2023-12-31", field: "other", symbol: "OTHER", amount: "0.69", revision: "later" }))
    assert.throws(() => checkOriginal("peer", [envelope], { ...record, [key]: value }));
});

test("frozen annual amounts retain the dated issuer and provider field identities", () => {
  const view = { digest: "edition", issuer: "listing:msft", symbol: "MSFT", periodEnds: [period],
    lines: [{ id: "net_income", points: [{ field: "income", report: 60, provider: 65 }] }] };
  const bodies = [{ payload: JSON.stringify({ reviews: [view] }) }];
  for (const [dataset, field, amount] of [["annual report", "net_income", "60"], ["frozen annual statement", "income", "65"]]) {
    const row = { id: JSON.stringify([view.issuer, view.symbol, dataset, field, period, view.digest]),
      symbol: view.symbol, revision: view.digest, field, period, amount };
    checkOriginal("annual", bodies, row);
    assert.throws(() => checkOriginal("annual", bodies, { ...row, amount: "70" }));
  }
});

test("release estimate requires the same edition, exact digits and pre-publication vintage", () => {
  const retrieved = "2024-12-31T12:00:00Z";
  const revision = JSON.stringify(["fmp_calendar_earnings", retrieved, period, period]);
  const release = JSON.stringify(["META", period, revision, 0]);
  const field = "eps_consensus";
  const row = { id: JSON.stringify([release, field]), symbol: "META", revision, field, period, amount: "1.20" };
  const source = { symbol: "META", report_date: period, [field]: "1.20", published_at: retrieved, estimate_vintage: "2024-12-31T11:00:00Z" };
  const envelope = { results: [source], extra: { results_metadata: { __qopenbb_financial__: {
    dataset: "equity/calendar/earnings", retrieved_at: retrieved, effective_query: { start_date: period, end_date: period },
  } } } };
  checkOriginal("events", [envelope], row);
  assert.throws(() => checkOriginal("events", [envelope], { ...row, amount: "1.2" }));
  source.estimate_vintage = retrieved;
  assert.throws(() => checkOriginal("events", [envelope], row));
});
