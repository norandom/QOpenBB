import test from "node:test";
import assert from "node:assert/strict";
import { summarize, compareReturn, accountReturn } from "./warm-navigation.mjs";

const good = "fred:DFII10", missing = "fred:OTHER";
const request = { role: "macro", selected: good, members: [good, missing], active: [good, missing], scope: "monitor",
  window: {start: "2026-12-10", end: "2026-12-10"} };
function sample(time = "2026-12-11T00:00:00Z", selected = good, calendar = "daily") {
  return summarize({...request, selected}, {
    receipts: [{key: "x", provider: "fred", acquired: time}],
    observations: ["2026-12-09", "2026-12-10"].map(observed => ({
      candidate: {key: good}, acquired: time, receipts: ["x"], calendar, cadence: "Daily", observed,
    })),
    calendars: [{ key: "daily", start: "2026-12-09", end: "2026-12-10", cadence: "Daily",
      sessions: ["2026-12-09", "2026-12-10"] }],
    failures: [{instruments: [missing], scope: "history", code: "unavailable"},
      {instruments: [good], scope: "news", code: "unsupported_feed"}],
  });
}

test("preserves evidence origin and separates uncovered series", () => {
  const result = compareReturn([sample()], [sample()]);
  assert.deepEqual(result.covered, [good]);
  assert.deepEqual(result.uncovered, [missing]);
});
test("rejects a reset clock, missing return or absent receipt", () => {
  assert.throws(() => compareReturn([sample()], [sample("2026-12-12T00:00:00Z")]));
  assert.throws(() => compareReturn([sample()], []));
  assert.throws(() => summarize(request, { receipts: [], observations: [
    {candidate: {key: good}, acquired: "2026-12-11T00:00:00Z", receipts:["absent"]}], failures: [] }));
});

test("includes unselected members and excludes unverified calendars", () => {
  const unselected = sample(undefined, null);
  assert.deepEqual(compareReturn([unselected], [unselected]).covered, [good]);
  assert.deepEqual(sample(undefined, null, null).uncovered, [good, missing].sort());
});

test("reconciles changed singleton acquisitions to independent mixed-return counters", () => {
  function one(key, acquired) {
    return {request: {members: [missing]}, receipts: [{provider: "fred", key, acquired}]};
  }
  const cold = [one("old", "2026-12-10T00:00:00Z")], warm = [one("new", "2026-12-11T00:00:00Z")];
  const counts = { fmp: 0, fred: 1 };
  assert.deepEqual(accountReturn(cold, warm, [missing], counts).eligibleCalls, { fmp: 0, fred: 0 });
  assert.throws(() => accountReturn(cold, warm, [missing], { fmp: 0, fred: 2 }));
  assert.throws(() => accountReturn(cold, cold, [missing], counts));
});

test("uses the reviewed calendar for required dates despite unrelated lookback observations", () => {
  function verify(key, cadence, sessions, dates) {
    const acquired = "2026-12-11T00:00:00Z";
    const snapshot = { receipts: [{key: "x", provider: "fred", acquired}], failures: [],
      calendars: [{ key, cadence, start: sessions[0], end: "2026-12-10", sessions }],
      observations: [{candidate: {key}, acquired, receipts: ["x"], cadence,
        observed: "2026-11-20", calendar: { reason: "Unknown calendar" }},
        ...dates.map(observed => ({candidate: {key}, acquired, receipts: ["x"], cadence, observed, calendar: key}))] };
    return summarize({...request, members: [key], window: {start: "2026-12-04", end: "2026-12-10"}}, snapshot);
  }
  const daily = ["2026-12-04", "2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10"];
  assert.deepEqual(verify(good, "Daily", daily, daily).uncovered, []);
  for (const key of ["fred:NFCI", "fred:STLFSI4"]) {
    const weekly = ["2026-11-27", "2026-12-04"];
    assert.deepEqual(verify(key, "Weekly, Ending Friday", weekly, weekly).uncovered, []);
    assert.deepEqual(verify(key, "Weekly, Ending Friday", weekly, weekly.slice(1)).uncovered, [key]);
  }
});
