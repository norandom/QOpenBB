import assert from "node:assert/strict";
import { acquireCounters } from "./exploration-counters.mjs";
import { activate, changeWindow } from "./monitor-page.mjs";

const route = "/modeling/v1/monitor/v1/evaluate";
const defaultWindow = { start: "2026-12-04", end: "2026-12-10", cutoff: "2026-12-11T00:00:00Z", zone: "UTC" };
const distinct = values => [...new Set(values)].sort();

function coversWindow(rows, calendars, window) {
  const inWindow = rows.filter(row => row.observed >= window.start && row.observed <= window.end);
  const calendar = calendars.find(item => item.key === inWindow[0]?.calendar);
  if (!calendar || calendar.start > window.start || calendar.end < window.end) return false;
  if (!inWindow.every(row => row.calendar === calendar.key && row.cadence === calendar.cadence)) return false;
  const sessions = calendar.sessions.filter(day => day <= window.end).sort();
  const expected = sessions.filter(day => day >= window.start);
  const previous = sessions.filter(day => day < expected.at(-1)).at(-1);
  const observed = new Set(rows.filter(row => row.calendar === calendar.key && row.cadence === calendar.cadence)
    .map(row => row.observed));
  return expected.length > 0 && Boolean(previous) && [previous, ...expected].every(day => observed.has(day));
}

export function summarize(request, snapshot) {
  const sources = new Map(snapshot.receipts.map(source => [source.key, source]));
  const origins = new Map();
  for (const row of snapshot.observations) {
    const key = row.candidate.key;
    assert.ok(row.receipts.length && Number.isFinite(Date.parse(row.acquired)));
    for (const id of row.receipts) {
      const source = sources.get(id);
      assert.ok(source && Number.isFinite(Date.parse(source.acquired)));
      const entries = origins.get(key) ?? new Set();
      entries.add(JSON.stringify([id, source.acquired, row.acquired]));
      origins.set(key, entries);
    }
  }
  const failed = snapshot.failures.filter(failure => failure.scope === "history" && failure.code !== "stale")
    .flatMap(failure => failure.instruments);
  const missing = request.members.filter(key => !origins.has(key) || request.role === "macro" &&
    !coversWindow(snapshot.observations.filter(row => row.candidate.key === key), snapshot.calendars, request.window));
  const uncovered = distinct([...failed, ...missing]);
  const receipts = snapshot.receipts.map(({ provider, key, acquired }) => ({ provider, key, acquired }));
  return { request, origins, uncovered, receipts };
}

export function compareReturn(cold, warm) {
  function merge(batch) {
    const origins = new Map();
    const uncovered = distinct(batch.flatMap(sample => sample.uncovered));
    for (const sample of batch) {
      for (const [key, entries] of sample.origins) {
        if (!uncovered.includes(key)) origins.set(key, distinct([...(origins.get(key) ?? []), ...entries]));
      }
    }
    return { origins, uncovered };
  }
  const before = merge(cold), after = merge(warm);
  assert.ok(before.origins.size, "No eligible Macro evidence");
  assert.deepEqual(after, before, "Macro coverage or original acquisition changed");
  return { covered: [...before.origins.keys()].sort(), uncovered: before.uncovered,
    acquired: Object.fromEntries([...before.origins].map(([key, entries]) =>
      [key, distinct(entries.map(entry => JSON.parse(entry)[1]))])) };
}

// A distinct signed FRED series receipt with a newer acquisition time accounts
// for one read. Reconcile all such receipts to the independent trip counters.
export function accountReturn(cold, warm, uncovered, counts) {
  const calls = { fmp: 0, fred: 0 };
  const acquired = {};
  const seen = new Set();
  for (const sample of warm) {
    const [key] = sample.request.members;
    if (!uncovered.includes(key)) continue;
    assert.equal(sample.request.members.length, 1);
    const previous = cold.find(item => item.request.members.length === 1 && item.request.members[0] === key);
    assert.ok(previous && sample.receipts.length === 1 && previous.receipts.length === 1);
    const [receipt] = sample.receipts;
    assert.equal(receipt.provider, "fred");
    assert.ok(!seen.has(receipt.key) && previous.receipts[0].key !== receipt.key);
    assert.ok(Date.parse(receipt.acquired) > Date.parse(previous.receipts[0].acquired));
    seen.add(receipt.key);
    acquired[key] = receipt.acquired;
    calls.fred++;
  }
  assert.deepEqual(Object.keys(acquired).sort(), uncovered);
  assert.deepEqual(calls, counts, "Unaccounted upstream calls on the warm return");
  return { uncoveredCalls: calls, uncoveredAcquired: acquired, eligibleCalls: { fmp: 0, fred: 0 } };
}

function capture(page, origin) {
  const requests = [];
  function record(request) {
    if (request.url() === origin + route && request.method() === "POST") requests.push(request);
  }
  page.on("request", record);
  return { close: () => page.off("request", record), requests };
}

async function readSamples(requests, role) {
  const samples = await Promise.all(requests.map(async request => {
    const body = request.postDataJSON();
    const response = await request.response();
    if (!response) return null;
    assert.equal(response.status(), 200);
    if (body.role !== role) return null;
    return summarize(body, await response.json());
  }));
  const batch = samples.filter(Boolean);
  assert.ok(batch.length, "No completed browser evaluation for " + role);
  return batch;
}

async function measure(trace, role, action, observe) {
  const start = trace.requests.length;
  const finish = await acquireCounters(observe);
  await action();
  const requests = trace.requests.slice(start);
  const samples = await readSamples(requests, role);
  const { counts, source } = await finish();
  return { role, browserRequests: requests.length, counts, source, samples };
}

function sameWindow(a, b) {
  return a.start === b.start && a.end === b.end && a.zone === b.zone && Date.parse(a.cutoff) === Date.parse(b.cutoff);
}

async function eligibleRead(page, headers, request, covered) {
  const body = { ...request, members: covered, active: covered, selected: covered[0], comparison: null };
  await page.evaluate(async ({ path, headers, body }) => {
    const result = await fetch(path, { method: "POST", cache: "no-store", credentials: "omit", redirect: "error",
      headers: { ...headers, "Content-Type": "application/json" }, body: JSON.stringify(body) });
    if (!result.ok) throw new Error("Eligible Macro read failed");
    await result.arrayBuffer();
  }, { path: route, headers, body });
}

async function warmTrip(page, trace, observe, headers, window) {
  const first = await measure(trace, "macro", () => changeWindow(page, window), observe);
  first.samples = first.samples.filter(sample => sameWindow(sample.request.window, window));
  const trip = [first];
  for (const role of ["equities", "commodities", "macro"]) {
    trip.push(await measure(trace, role, async () => {
      if (role !== "equities") return activate(page, role);
      const [news] = await Promise.all([
        page.waitForResponse(response => new URL(response.url()).pathname.endsWith("/news/company"), { timeout: 90000 }),
        activate(page, role),
      ]);
      assert.equal(await news.finished(), null);
    }, observe));
  }
  const last = trip.at(-1);
  assert.ok(last.samples.every(sample => sameWindow(sample.request.window, window)));
  const evidence = compareReturn(first.samples, last.samples);
  if (last.counts.fred + last.counts.fmp > 0) {
    assert.ok(evidence.uncovered.length, "Eligible warm trip added upstream calls");
    evidence.returnAttribution = accountReturn(first.samples, last.samples, evidence.uncovered, last.counts);
    const request = last.samples[0].request;
    const restricted = await measure(trace, "macro",
      () => eligibleRead(page, headers, request, evidence.covered), observe);
    assert.deepEqual(restricted.counts, { fmp: 0, fred: 0 });
    assert.equal(restricted.browserRequests, 1);
    const expected = first.samples.map(sample => ({
      origins: new Map([...sample.origins].filter(([key]) => evidence.covered.includes(key))), uncovered: [],
    }));
    compareReturn(expected, restricted.samples);
    evidence.eligibleOnly = { browserRequests: restricted.browserRequests, counts: restricted.counts };
  }
  return { trip: trip.map(({ samples, ...metrics }) => metrics), ...evidence };
}

export default async function warmNavigation(page, get, {
  PUBLIC_URL, headers, observeUpstream, window = defaultWindow,
}) {
  assert.equal(typeof observeUpstream, "function");
  const { owned } = await get("/api/pro/dash/sync/owned");
  const item = Object.values(owned).find(row => row.content?.data?.name === "Market Monitor");
  const widget = item.content.data.widgets.find(w => w.widgetId === "qopenbb_market_monitor");
  const trace = capture(page, new URL(PUBLIC_URL).origin);
  let original;
  try {
    await page.goto(PUBLIC_URL + "/app/" + item.content.index + "?tab=" + encodeURIComponent(widget.innerTab));
    await activate(page, "macro", false);
    if (await page.getByText("Changelog", {exact: true}).filter({visible: true}).count()) await page.keyboard.press("Escape");
    const initial = await readSamples(trace.requests, "macro");
    original = initial.at(-1).request.window;
    return await warmTrip(page, trace, observeUpstream, headers, window);
  } finally {
    trace.close();
    if (original) await changeWindow(page, original);
  }
}
