import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { expect } from "@playwright/test";
import { activate, changeWindow } from "./monitor-page.mjs";
import { id, period, reconstruct, replay, symbols } from "./commodity-check.mjs";
import { withSession } from "./session.mjs";

const viewport = { width: 1440, height: 784 };
const endpoint = "/modeling/v1/monitor/v1/evaluate";
const button = (root, symbol) => root.locator('[data-row="' + id(symbol) + '"]');
const describe = v => typeof v === "string" ? v : "Unresolved (" + v.reason + ")";

async function selected(page, url, symbol, action, scope = "monitor") {
  const [response] = await Promise.all([
    page.waitForResponse(r => r.url() === url && r.request().method() === "POST" &&
      r.request().postDataJSON().selected === id(symbol), { timeout: 90000 }),
    action(),
  ]);
  assert.equal(response.status(), 200);
  const { generation, ...body } = response.request().postDataJSON();
  const members = id(symbol).startsWith("fred:") ? [id(symbol)] : [id("GLD"), id("DBC")];
  assert.deepEqual(body.window, period);
  assert.deepEqual([body.role, body.scope, body.horizon, body.comparison, body.active, body.members, body.currency_mode],
    ["commodities", scope, "previous", null, members, members, "same_currency"]);
  const snapshot = await response.json();
  const digest = createHash("sha256").update(JSON.stringify(body,
    [...Object.keys(body), ...Object.keys(body.window)].sort())).digest("hex");
  assert.deepEqual([snapshot.generation, snapshot.guide_sha256, snapshot.request_digest],
    [generation, body.guide_sha256, digest]);
  if (scope === "monitor") assert.ok(snapshot.failures.some(f => f.scope === "chain" &&
    f.code === "unsupported_feed" && f.instruments.includes(id(symbol))));
  const root = await activate(page, "commodities", false);
  await expect(root.locator('.monitor-row[aria-current="true"] [data-row]')).toHaveAttribute("data-row", id(symbol));
  return snapshot;
}

async function visible(root, info, stage, scope = "monitor") {
  const { symbol, rows, latest, fund, institution, unit, basis, level, changes, candidate: c } = info;
  const group = fund ? "Listed funds" : symbol === "DCOILWTICO" ? "Unresolved classification" : "Physical benchmarks";
  const name = fund ? "NYSE_ARCA · Share price · " + c.exposure : c.location + " · " + describe(c.convention);
  const display = fund ? "USD/share" : unit + " (USD)";
  const row = root.locator('.monitor-row[aria-current="true"]');
  stage(symbol + " watchlist");
  await expect(row.locator("xpath=preceding-sibling::tr[@class='monitor-group'][1]")).toHaveText(group);
  await expect(row.locator("td")).toHaveText([name, display, level, ...changes,
    rows.length > 1 ? /.+/ : "—", latest.observed]);
  if (rows.length > 1) await expect(row.getByRole("img")).toHaveAttribute("aria-label",
    rows.map(o => Number(o.amount)).join(", "));
  stage(symbol + " history");
  await expect(root.locator(".monitor-history strong")).toHaveText([symbol, level, display].join(" "));
  await expect(root.locator(".monitor-chart canvas").first()).toBeVisible();
  const table = root.locator(".monitor-source-row");
  await expect(table).toHaveCount(rows.length);
  for (const [i, o] of rows.toReversed().entries()) {
    await expect(table.nth(i).locator("th, td")).toHaveText([o.observed, o.amount, display,
      fund ? symbol + " · close" : symbol, /.*/]);
  }
  stage(symbol + " exposure");
  const context = root.locator(".commodity-context");
  await expect(context.locator("strong")).toHaveText(group + " · " + symbol);
  await expect(context).toContainText(institution + " · " + latest.observed);
  await expect(context).toContainText("Native unit · " + unit + " · USD · " + basis.replaceAll("_", " "));
  await expect(context.getByRole("button", {
    name: (fund ? "Share price" : symbol) + " · " + level + " " + display, exact: true,
  })).toBeVisible();
  if (fund) await expect(context).toContainText("Exposure · " + c.exposure + " · NYSE_ARCA");
  else {
    await expect(context).toContainText("Location · " + c.location + " · Grade · " + describe(c.grade));
    await expect(context).toContainText("Classification · " + describe(c.classification) +
      " · Convention · " + describe(c.convention));
  }
  await fallback(context, info, scope);
}

async function fallback(context, { fund, symbol, latest }, scope) {
  const reason = scope === "monitor" ? "unsupported feed" : "Fewer than two dated contracts in this window";
  await expect(context).toContainText("Chain unavailable · " + reason);
  await expect(context.locator(".commodity-curve")).toHaveCount(0);
  const name = fund ? "Compare " + symbol + " with " + (symbol === "GLD" ? "DBC" : "GLD")
    : "History · " + symbol + " · " + latest.observed;
  await expect(context.getByRole("button", { name, exact: true })).toBeVisible();
}

async function synthetic(page, root, url, oil, stage) {
  for (const empty of [false, true]) {
    const handler = route => {
      const req = route.request().postDataJSON();
      if (req.selected !== id("DCOILWTICO")) return route.fallback();
      return route.fulfill({ json: replay(oil, req.generation, empty) });
    };
    stage(empty ? "missing fixture" : "signed fixture");
    await page.route(url, handler);
    try {
      const snapshot = await selected(page, url, "DCOILWTICO", () => button(root, "DCOILWTICO").click());
      if (empty) {
        await expect(root.locator(".commodity-context")).toContainText("No validated price in this window.");
        await expect(root.locator(".monitor-source-row")).toHaveCount(0);
        await expect(root.locator('.monitor-row[aria-current="true"] td').nth(2)).toHaveText("—");
        await expect(root.locator(".monitor-history")).toHaveCount(0);
      } else {
        await visible(root, reconstruct("DCOILWTICO", snapshot), step => stage("fixture " + step));
        await root.locator(".monitor-source-row button").last().click();
        await expect(root.locator(".monitor-history strong")).toHaveText("DCOILWTICO -5.03 Dollars per Barrel (USD)");
        await selected(page, url, "DHHNGSP", () => button(root, "DHHNGSP").click());
      }
    } finally {
      await page.unroute(url, handler);
    }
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
      await activate(page, "macro", false);
      stage("commodities");
      const root = await activate(page, "commodities");
      const url = origin + endpoint;
      const series = [];
      let oil;
      for (const symbol of symbols) {
        stage(symbol + " response");
        const data = await selected(page, url, symbol, () => symbol === "DCOILWTICO"
          ? changeWindow(page, period) : button(root, symbol).click());
        if (symbol === "DCOILWTICO") oil = data;
        stage(symbol + " source and arithmetic");
        const info = reconstruct(symbol, data);
        await visible(root, info, stage);
        series.push(info.receipt);
      }
      await synthetic(page, root, url, oil, stage);
      stage("dated fallback");
      const gas = await selected(page, url, "DHHNGSP", () => root.getByRole("button",
        { name: /^History · DHHNGSP · / }).click(), "history");
      const info = reconstruct("DHHNGSP", gas);
      await visible(root, info, stage, "history");
      stage("diagnostics and logout");
      return { chromium, viewport, period, series, fallback: info.receipt, syntheticSignedAndMissing: true,
        liveChain: "open" };
    });
  } catch {
    return { failed: phase };
  }
}

if (import.meta.main) {
  const result = await run(process.argv[2]);
  if (result.failed) {
    console.error("Commodity check failed during " + result.failed);
    process.exitCode = 1;
  } else console.log(JSON.stringify(result));
}
