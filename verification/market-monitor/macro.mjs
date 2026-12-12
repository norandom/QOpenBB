import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { expect } from "@playwright/test";
import { activate, changeWindow } from "./monitor-page.mjs";
import { period, reconstruct, symbols } from "./macro-check.mjs";
import { withSession } from "./session.mjs";

const viewport = { width: 1440, height: 784 };
const endpoint = "/modeling/v1/monitor/v1/evaluate";
const notice = "This product uses the FRED® API but is not endorsed or certified by the Federal Reserve Bank of St. Louis.";
const button = (root, symbol) => root.locator('[data-row="fred:' + symbol + '"]');

async function selected(page, url, symbol, action) {
  const id = "fred:" + symbol;
  const [response] = await Promise.all([
    page.waitForResponse(r => r.url() === url && r.request().method() === "POST" &&
      r.request().postDataJSON().selected === id, { timeout: 90000 }),
    action(),
  ]);
  assert.equal(response.status(), 200);
  const req = response.request().postDataJSON();
  assert.deepEqual(req.window, period(symbol));
  assert.deepEqual([req.role, req.scope, req.horizon, req.comparison, req.active, req.members],
    ["macro", "monitor", "previous", null, [id], [id]]);
  const snapshot = await response.json();
  assert.equal(snapshot.generation, req.generation);
  assert.equal(snapshot.guide_sha256, req.guide_sha256);
  const root = await activate(page, "macro", false);
  await expect(root.locator('.monitor-row[aria-current="true"] [data-row]')).toHaveAttribute("data-row", id);
  return snapshot;
}

async function watchlist(root, symbol, expected) {
  const { institution, cadence, unit, name, level, previous, window, latest, dates, receipt } = expected;
  const row = root.locator(".monitor-row").filter({ has: button(root.page(), symbol) });
  await expect(row).toBeVisible();
  const group = row.locator("xpath=preceding-sibling::tr[@class='monitor-group'][1]");
  await expect(group).toHaveText(cadence + " · " + institution);
  const cells = row.locator("td");
  await expect(cells).toHaveText([name, unit, level, previous, window,
    dates && !receipt.gaps.length ? /.+/ : "—", latest.observed]);
  if (dates && !receipt.gaps.length) {
    await expect(row.getByRole("img")).toHaveAttribute("aria-label",
      expected.rows.map(o => Number(o.amount)).join(", "));
  }
  await expect(root.locator("footer")).toHaveText(notice);
  await expect(root.locator("footer")).toBeVisible();
}

async function detail(root, symbol, info) {
  const { institution, cadence, latest, timing, level, rows, dates, unit, previous } = info;
  await expect(root.locator('[data-area="history"] h2')).toHaveText("02 " + symbol + " · " + institution);
  await expect(root.locator(".monitor-history strong")).toHaveText([symbol, level, unit].join(" "));
  await expect(root.locator(".monitor-timing span")).toHaveText(["Published · Unknown", "Acquired · " + latest.acquired]);
  const interval = dates ? dates.at(-2) + " to " + latest.observed : "unavailable";
  await expect(root.locator(".macro-detail")).toHaveText([symbol, cadence, "Not Seasonally Adjusted",
    "Prior interval " + interval, "Publication " + latest.published.reason, timing].join(" · "));
  const table = root.locator(".monitor-source-row");
  await expect(table).toHaveCount(rows.length);
  for (const [index, o] of rows.toReversed().entries()) {
    await expect(table.nth(index).locator("th, td")).toHaveText([o.observed, o.amount, unit, symbol, /.*/]);
  }
  await expect(root.locator(".monitor-chart canvas").first()).toBeVisible();
  const context = root.locator('[data-area="context"]');
  await expect(context).toContainText("No matched nominal tenors on a verified common date.");
  await expect(context).toContainText("Release events and pre-release consensus are unverified.");
  await expect(context.getByRole("button", { name: /^(Curve|Releases)$/ })).toHaveCount(0);
  if (!dates) {
    await expect(context).toContainText(symbol + " · previous change unavailable · unknown schedule");
    return;
  }
  const change = previous.split(" from ")[0];
  const inspector = root.locator(".monitor-inspector");
  await expect(inspector).toContainText("previous." + info.receipt.moves.method);
  await expect(inspector.locator("strong").first()).toContainText("≈ " + change);
  if (unit === "Percent") {
    const rate = context.getByRole("row").filter({ hasText: symbol });
    await expect(rate.locator("td")).toHaveText([info.name, dates.at(-2), latest.observed, change]);
  } else {
    await expect(context).toContainText(symbol + " · " + interval + " · " + change);
  }
}

// Replay only the presentation contract after the live measurement. The gateway's
// date tests exercise exclusion of the late revision before publication.
export function gap(original, generation) {
  const data = structuredClone(original);
  data.observations = data.observations.filter(o => o.observed !== "2026-12-08");
  data.evaluation_id = "synthetic-gap";
  data.generation = generation;
  data.revision = createHash("sha256").update("gap:" + original.revision).digest("hex");
  for (const finding of data.findings) finding.mark.revision = data.revision;
  for (const code of ["missing_data", "vintage_after_cutoff"]) {
    data.failures.push({ instruments: ["fred:DFII10"], scope: "history", code, retryable: true });
  }
  return data;
}

// ECharts paints the series on a canvas. A missing middle session must separate
// the two visible line segments even when the remaining observations are flat.
function disconnected(canvas) {
  const { width, height } = canvas;
  const { data } = canvas.getContext("2d").getImageData(0, 0, width, height);
  const columns = new Set();
  for (let i = 0; i < data.length; i += 4) {
    const rgb = data[i] * 65536 + data[i + 1] * 256 + data[i + 2];
    if (rgb === 0x51d6dc || rgb === 0x006d79) columns.add((i / 4) % width);
  }
  if (columns.size < width / 4) return false;
  const left = Math.min(...columns);
  const right = Math.max(...columns);
  return right - left > width * 0.65 &&
    [...columns].every(x => Math.abs(x - (left + right) / 2) > (right - left) * 0.15);
}

async function replay(page, root, url, daily, stage) {
  stage("fixture request");
  const handler = route => {
    const req = route.request().postDataJSON();
    if (req.selected !== "fred:DFII10") return route.fallback();
    return route.fulfill({ json: gap(daily, req.generation) });
  };
  await page.route(url, handler);
  try {
    const snapshot = await selected(page, url, "DFII10", () => button(root, "DFII10").click());
    const info = reconstruct("DFII10", snapshot);
    assert.deepEqual(info.receipt.gaps, ["2026-12-08"]);
    stage("fixture table");
    await watchlist(root, "DFII10", info);
    await detail(root, "DFII10", info);
    stage("fixture chart");
    await expect.poll(() => root.locator(".monitor-chart canvas").first().evaluate(disconnected)).toBe(true);
    stage("fixture coverage");
    await root.getByRole("button", { name: /eligible/ }).click();
    const dialog = root.getByRole("dialog", { name: "Coverage" });
    for (const reason of ["missing data", "vintage after cutoff"]) {
      await expect(dialog).toContainText("DFII10 · history · " + reason);
    }
    await dialog.getByRole("button", { name: "Close", exact: true }).click();
  } finally {
    await page.unroute(url, handler);
  }
}

export async function run(origin, session = withSession) {
  let phase = "session";
  const stage = value => { phase = value; };
  try {
    return await session(origin, viewport, async (page, chromium) => {
      stage("sidebar");
      const dialog = page.getByRole("dialog").filter({ hasText: "Changelog" });
      await page.addLocatorHandler(dialog, () =>
        dialog.getByRole("button", { name: "Close", exact: true }).click());
      await page.getByRole("tree").first().getByText("Market Monitor", { exact: true }).click({ timeout: 15000 });
      const root = await activate(page, "macro", false);
      const url = origin + endpoint;
      const series = [];
      let daily;
      for (const symbol of symbols) {
        if (symbol === "STLFSI4") {
          await replay(page, root, url, daily, stage);
          stage("Friday window");
          await changeWindow(page, period(symbol));
        }
        stage(symbol + " response");
        const snapshot = await selected(page, url, symbol, () => symbol === "DFII10"
          ? changeWindow(page, period(symbol)) : button(root, symbol).click());
        if (symbol === "DFII10") daily = snapshot;
        stage(symbol + " source and arithmetic");
        const info = reconstruct(symbol, snapshot);
        stage(symbol + " watchlist");
        await watchlist(root, symbol, info);
        stage(symbol + " history and context");
        await detail(root, symbol, info);
        series.push(info.receipt);
      }
      stage("diagnostics and logout");
      return { chromium, viewport, windows: [period("DFII10"), period("NFCI")], series,
        syntheticGapAndExclusionDisplay: true, extendedCoverage: "open" };
    });
  } catch {
    return { failed: phase };
  }
}

if (import.meta.main) {
  const result = await run(process.argv[2]);
  if (result.failed) {
    console.error("Macro check failed during " + result.failed);
    process.exitCode = 1;
  } else console.log(JSON.stringify(result));
}
