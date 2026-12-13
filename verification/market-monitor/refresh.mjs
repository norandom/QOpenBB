import { setTimeout as wait } from "node:timers/promises";
import contract from "../../contracts/consumers/monitor-v1.json" with { type: "json" };
import { acquireCounters, fileObserver, watchBrowser } from "./exploration-counters.mjs";
import { period } from "./macro-check.mjs";
import { withSession } from "./session.mjs";

const route = "/modeling/v1/monitor/v1/evaluate";
const series = "fred:DFII10";
const query = {
  schema_version: contract.schema_version, guide_sha256: contract.guide_sha256,
  role: "macro", scope: "monitor", horizon: "previous", selected: series,
  active: [series], members: [series], comparison: null, currency_mode: "same_currency",
  method_version: "v1", window: period("DFII10"),
};

function check(condition) {
  if (!condition) throw new Error("Unverified monitor refresh");
}

// Run on a disposable process with an explicitly configured refresh budget.
export async function verifyReads(read, observe, floor) {
  check(typeof observe === "function" && Number.isSafeInteger(floor) && floor > 0 && floor <= 2147483647);
  const receipts = [];
  let previous;
  for (const action of ["cold", "return", "manual", "return", "scheduled"]) {
    const intent = action === "manual" || action === "scheduled" ? action : undefined;
    if (intent) await wait(floor);
    const generation = receipts.length + 1;
    const finish = await acquireCounters(observe);
    const current = await read(generation, intent);
    const { source, counts } = await finish();
    const reused = action === "return";
    check(current.generation === generation && current.rows > 0 &&
      /^[a-f0-9]{64}$/.test(current.revision) && Number.isFinite(Date.parse(current.acquired)));
    check(counts.fmp === 0 && counts.fred === (reused ? 0 : 1));
    if (reused) check(previous.acquired === current.acquired &&
      previous.revision === current.revision && previous.rows === current.rows);
    if (intent) check(Date.parse(current.acquired) > Date.parse(previous.acquired));
    receipts.push({ action, source, counts, acquired: current.acquired, reused, rows: current.rows });
    previous = current;
  }
  return receipts;
}

function request(page, headers, generation, intent) {
  return page.evaluate(async ({ path, auth, payload, refresh }) => {
    const response = await fetch(path, {
      method: "POST", cache: "no-store", credentials: "omit", redirect: "error",
      headers: { ...auth, "Content-Type": "application/json",
        ...(refresh && { "X-QOpenBB-Refresh": refresh }) },
      body: JSON.stringify(payload),
    });
    if (!response.ok || !response.headers.get("cache-control")?.includes("no-store"))
      throw new Error("Monitor response unavailable");
    const result = await response.json();
    if (result.receipts?.length !== 1 || result.receipts[0].provider !== "fred" ||
        !result.observations?.every(row => row.candidate.key === payload.selected &&
          row.acquired === result.receipts[0].acquired)) throw new Error("Unexpected evidence");
    return { generation: result.generation, revision: result.revision,
      acquired: result.receipts[0].acquired, rows: result.observations.length };
  }, { path: route, auth: headers, payload: { ...query, generation }, refresh: intent });
}

export function run(origin, observe) {
  return withSession(origin, { width: 1440, height: 784 }, async (page, chromium, headers) => {
    const response = await page.request.get(origin + route.replace("evaluate", "capabilities"),
      { headers, maxRedirects: 0 });
    check(response.ok());
    const floor = Number(response.headers()["x-qopenbb-refresh-floor-ms"]);
    const browser = watchBrowser(page, origin, [route]);
    try {
      const reads = await verifyReads((n, intent) => request(page, headers, n, intent), observe, floor);
      const requests = browser.snapshot()[route];
      check(requests === reads.length);
      return { chromium, series, floor, requests, reads };
    } finally {
      browser.close();
    }
  });
}

if (import.meta.main) {
  try {
    const observe = fileObserver(process.env.QOPENBB_EXPLORATION_UPSTREAM_COUNTERS);
    console.log(JSON.stringify(await run(process.argv[2], observe)));
  } catch {
    console.error("Signed monitor refresh verification failed");
    process.exitCode = 1;
  }
}
