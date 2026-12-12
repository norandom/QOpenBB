import assert from "node:assert/strict";
import { expect } from "@playwright/test";
import { dates, fundId, period, reconstruct, stocks } from "./equities-check.mjs";
import { euro, replay } from "./equities-fixture.mjs";
import { add, benchmark, button, comparison, current, handoff, ranks, row, watchlist } from "./equities-ui.mjs";
import { activate, changeWindow, settled } from "./monitor-page.mjs";
import { withSession } from "./session.mjs";

const viewport = { width: 1440, height: 784 };

async function measure(page, url, listings, symbol, base, horizon, action, stage) {
  stage(symbol + "/" + base + " " + horizon + " response");
  const [response] = await Promise.all([
    page.waitForResponse(r => {
      if (r.url() !== url || r.request().method() !== "POST") return false;
      const req = r.request().postDataJSON();
      return req.selected === listings[symbol].key && req.comparison === fundId(base) && req.horizon === horizon;
    }, { timeout: 90000 }),
    action(),
  ]);
  assert.equal(response.status(), 200);
  const req = response.request().postDataJSON();
  const data = await response.json();
  stage(symbol + "/" + base + " " + horizon + " source and arithmetic");
  return reconstruct(req, data, listings, detail => stage(symbol + "/" + base + " " + detail));
}

// Delay delivery after the two authenticated response bodies arrive. This keeps
// transport cancellation from masking a client that accepts a stale publication.
function hold(url) {
  const read = Response.prototype.json;
  const waiting = [];
  Response.prototype.json = async function (...args) {
    const body = await read.apply(this, args);
    if (this.url === url && waiting.length < 2) {
      await new Promise(resolve => waiting.push(resolve));
    }
    return body;
  };
  window.mm4 = {
    waiting,
    release() {
      Response.prototype.json = read;
      for (const resolve of waiting.toReversed()) resolve();
      delete window.mm4;
    },
  };
}

async function empty(root, count) {
  await expect.poll(() => root.page().evaluate(() => window.mm4.waiting.length)).toBe(count);
  await expect(root.locator(".monitor-row td:nth-child(4)")).toHaveText(Array(6).fill("—"));
  await expect(root.locator(".monitor-source-row, .equity-cohort, .monitor-chart, .monitor-inspector")).toHaveCount(0);
  await expect(current(root)).toHaveText("AAPL");
}

async function changeBase(root) {
  await button(root, "Filter").click();
  const dialog = root.getByRole("dialog", { name: "Filter" });
  await dialog.getByRole("combobox", { name: "Comparison" }).selectOption(fundId("XLK"));
  await button(dialog, "Close").click();
}

async function delay(root, url, listings, stage) {
  const page = root.page();
  const evaluate = (symbol, base, action) => measure(page, url, listings, symbol, base, "previous", action, stage);
  await page.evaluate(hold, url);
  let live;
  const receipts = [];
  try {
    receipts.push((await evaluate("AAPL", "SPY", () => benchmark(root).selectOption(fundId("SPY")))).receipt);
    stage("clear prior stock");
    await empty(root, 1);
    receipts.push((await evaluate("AAPL", "XLK", () => changeBase(root))).receipt);
    stage("clear old benchmark");
    await empty(root, 2);
    live = await evaluate("MSFT", "XLK", () => row(root, listings.MSFT.key).click());
    stage("new comparison");
    await settled(root);
    await comparison(root, live);
  } finally {
    await page.evaluate(() => window.mm4.release());
  }
  stage("discard late comparisons");
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));
  await comparison(root, live);
  stage("previous ranking");
  await watchlist(root, live);
  return [...receipts, live.receipt];
}

async function synthetic(root, resolve, evaluate, stage) {
  const page = root.page();
  const search = route => {
    const { guide_sha256, schema_version } = route.request().postDataJSON();
    return route.fulfill({ json: { guide_sha256, schema_version, candidates: [euro] } });
  };
  let served = false;
  const fixture = async route => {
    try {
      const json = replay(route.request().postDataJSON());
      await route.fulfill({ json });
      served = true;
    } catch { await route.abort().catch(() => {}); }
  };
  await page.route(resolve, search);
  await page.route(evaluate, fixture);
  try {
    stage("synthetic selection");
    await add(root, resolve, euro.ticker);
    assert.ok(served);
    stage("synthetic currency");
    await expect(root.locator(".equity-tools").first()).toContainText("Comparison unavailable · currency mismatch");
    await expect(root.getByRole("checkbox", { name: "Local returns" })).not.toBeChecked();
    await expect(root.locator(".monitor-source-row")).toHaveCount(4);
    await expect(root.locator(".monitor-source-row td:nth-child(3)")).toHaveText(Array(4).fill("EUR/share"));
    await expect(root.getByRole("button", { name: /Base 100/ })).toHaveCount(0);
    stage("synthetic split and gap");
    for (const [symbol, change] of [["SPY", "+1.00%"], ["XLK", "+1.00%"], ["XLE", "-2.00%"], ["XLB", "—"]]) {
      const entry = root.locator(".monitor-row").filter({ has: row(page, fundId(symbol)) });
      await expect(entry.locator("td:nth-child(5)")).toHaveText(change);
      if (symbol === "SPY") await expect(entry.getByRole("img")).toHaveAttribute("aria-label", "99, 101, 100, 101");
    }
    stage("synthetic tie and exclusions");
    await ranks(root, "fund", { order: ["SPY", "XLK", "XLE"], counts: [2, 0, 1, 1],
      directions: ["up", "up", "down"] }, ["+1.00%", "+1.00%", "-2.00%"], dates[2]);
    await expect(root.locator(".equity-cohort .equity-gap")).toHaveText("XLB · missing endpoint");
  } finally {
    await page.unroute(resolve, search);
    await page.unroute(evaluate, fixture);
  }
}

export async function run(origin, session = withSession) {
  let phase = "session";
  const stage = name => { phase = name; };
  try {
    return await session(origin, viewport, async (page, chromium) => {
      const base = origin + "/modeling/v1/monitor/v1/";
      stage("sidebar");
      const dialog = page.getByRole("dialog").filter({ hasText: "Changelog" });
      await page.addLocatorHandler(dialog, () => button(dialog, "Close").click());
      await page.getByRole("tree").first().getByText("Market Monitor", { exact: true }).click({ timeout: 15000 });
      await activate(page, "macro", false);
      stage("shared window");
      await changeWindow(page, period);
      const root = await activate(page, "equities");
      await expect(current(root)).toHaveText("SPY");
      for (const name of ["Company research", "Annual review"]) await expect(button(root, name)).toHaveCount(0);
      const listings = {};
      for (const symbol of stocks) {
        stage(symbol + " search and addition");
        listings[symbol] = await add(root, base + "resolve", symbol);
      }
      const receipts = await delay(root, base + "evaluate", listings, stage);
      for (const name of ["Company research", "Annual review"]) {
        for (const deny of [true, false]) {
          stage(name + (deny ? " mismatch" : " access and return"));
          await handoff(root, base + "resolve", listings.MSFT, name, deny);
        }
      }
      await synthetic(root, base + "resolve", base + "evaluate", stage);
      stage("diagnostics and logout");
      return { chromium, viewport, period, receipts, delayed: 2, returnedTo: "MSFT",
        destinations: ["Company Research", "Annual Review"], extendedCoverage: "open",
        syntheticPresentation: ["listing mismatch", "split", "missing session", "tie", "currency mismatch"] };
    });
  } catch {
    return { failed: phase };
  }
}

if (import.meta.main) {
  const result = await run(process.argv[2]);
  if (result.failed) {
    console.error("Equities check failed during " + result.failed);
    process.exitCode = 1;
  } else console.log(JSON.stringify(result));
}
