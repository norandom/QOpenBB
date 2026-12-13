import assert from "node:assert/strict";
import { EventEmitter } from "node:events";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { inventory, resolveEvidence, run } from "./exploration.mjs";
import { acquireCounters, upstreamCounter, watchBrowser } from "./exploration-counters.mjs";

const names = ["Annual Review", "Company Research", "Events and Documents", "FRED",
  "Market Monitor", "QOpenBB Historical Chart Gallery - January 2025", "QOpenBB starter"];
const widgets = JSON.parse(await readFile(new URL("../../contracts/widgets.json", import.meta.url)));
const apps = JSON.parse(await readFile(new URL("../../contracts/apps.json", import.meta.url)));
const owned = Object.fromEntries([...names, "Saved model output", "root"].map((name, i) => [i, {
  creator: true, is_shared: false,
  content: { index: String(i), isFolder: name === "root", data: { name, type: "template" } },
}]));

test("inventory projects the seven signed Apps and three registered provider bindings", () => {
  const receipt = inventory(owned, apps, widgets);
  assert.deepEqual(receipt.apps, names);
  assert.deepEqual(receipt.routes.map(({ provider, endpoint }) => [provider, endpoint]), [
    ["fmp", "/api/v1/equity/price/historical"],
    ["fred", "/api/v1/economy/fred_series"],
    ["fmp", "/api/v1/news/company"],
  ]);
});

test("inventory fails on a missing owned App, unbound route or unexpected endpoint", () => {
  const missing = { ...owned };
  delete missing[0];
  assert.throws(() => inventory(missing, apps, widgets));
  assert.throws(() => inventory(owned, apps.filter(a => a.name !== "FRED"), widgets));
  assert.throws(() => inventory(owned, apps, {
    ...widgets, news_company_fmp_obb: { ...widgets.news_company_fmp_obb, endpoint: "/secret" },
  }));
});

test("count-only wrapper forwards controlled reads once, including failed attempts", async () => {
  const counter = upstreamCounter("controlled");
  const secret = "PRIVATE-CONTROLLED-TEST-VALUE";
  const fred = counter.wrap("fred", value => Promise.resolve(value));
  const fmp = counter.wrap("fmp", () => Promise.reject(new Error(secret)));
  const finish = await acquireCounters(counter.observe);
  assert.equal(await fred(secret), secret);
  await assert.rejects(fmp(secret));
  assert.deepEqual(await finish(), { observed: true, source: "controlled", counts: { fmp: 1, fred: 1 } });
});

test("missing counters are explicit and a reset or injected data fails count validation", async () => {
  assert.deepEqual(await (await acquireCounters())(), { observed: false });
  await assert.rejects(acquireCounters(() => ({ fmp: 1, fred: 1, secret: "same" })), /counter/i);
  let fmp = 20;
  const finish = await acquireCounters(() => ({ fmp, fred: 0 }));
  fmp = 0;
  await assert.rejects(finish(), /counter/i);
});

test("browser counters use only allowlisted paths at the disposable origin", () => {
  const page = new EventEmitter();
  const origin = "http://127.0.0.1:38371";
  const path = "/data/api/v1/news/company";
  const browser = watchBrowser(page, origin, [path]);
  for (const url of [origin + path + "?apikey=secret", origin + "/secret", "http://elsewhere.test" + path]) {
    page.emit("request", { url: () => url });
  }
  assert.deepEqual(browser.snapshot(), { [path]: 1 });
  browser.close();
  assert.equal(page.listenerCount("request"), 0);
});

test("the public runner reports only the fixed phase when a secret-bearing session throws", async () => {
  const origin = "http://127.0.0.1:38371";
  const result = await run(origin, { configured: origin, inventoryOnly: true, session: () => { throw new Error("SECRET"); } });
  assert.deepEqual(result, { failed: "signed session" });
});

const origin = "http://127.0.0.1:38371";

function resolvePage(read, { ticker = "MSFT", requests = 1 } = {}) {
  const page = new EventEmitter();
  page.evaluate = async (_inBrowser, { path, headers, payload }) => {
    assert.equal(path, "/modeling/v1/monitor/v1/resolve");
    assert.equal(headers.Authorization, "Bearer mock");
    assert.equal(payload.text, "MSFT");
    assert.equal(payload.role, "equities");
    assert.equal(payload.limit, 1);
    for (let i = 0; i < requests; i++) page.emit("request", { url: () => origin + path });
    await read();
    return { status: 200, body: {
      schema_version: payload.schema_version, guide_sha256: payload.guide_sha256,
      candidates: [{ kind: "listing", provider: "fmp", ticker }],
    } };
  };
  return page;
}

test("resolve evidence requires a connected observer and one signed browser resolution", async () => {
  const counter = upstreamCounter("controlled");
  const read = counter.wrap("fmp", () => {});
  const searchAndProfile = () => { read(); read(); };
  const signed = { Authorization: "Bearer mock" };
  const result = await resolveEvidence(resolvePage(searchAndProfile), origin, signed, counter.observe);
  assert.deepEqual(result, { ticker: "MSFT", browserResolveRequests: 1,
    acquisitions: { boundary: "monitor-analytics-to-data-api", observed: true,
      source: "controlled", counts: { fmp: 2, fred: 0 } } });
  await assert.rejects(resolveEvidence(resolvePage(() => {}), origin, signed, counter.observe));
  await assert.rejects(resolveEvidence(resolvePage(searchAndProfile, { requests: 2 }), origin, signed, counter.observe));
  await assert.rejects(resolveEvidence(resolvePage(searchAndProfile, { ticker: "AAPL" }), origin, signed, counter.observe));
});

test("full scope refuses a missing counter source before any browser session", async () => {
  const result = await run(origin, { configured: origin, session: () => assert.fail() });
  assert.deepEqual(result, { failed: "counter configuration" });
});
