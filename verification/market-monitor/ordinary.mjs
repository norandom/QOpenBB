import assert from "node:assert/strict";
import { expect } from "@playwright/test";
import { withSession } from "./session.mjs";

const viewport = { width: 1440, height: 784 };
const apps = [
  { name: "QOpenBB starter", tab: "Data", id: "equity_fundamental_income_fmp_obb",
    symbol: "AAPL", provider: "fmp", field: "revenue", date: "period_ending" },
  { name: "FRED", tab: "ReleaseTables", id: "economy_fred_series_fred_obb",
    symbol: "RSAFS", provider: "fred", field: "RSAFS", date: "date" },
];

export function seeds(owned) {
  return apps.map(app => {
    const matches = Object.entries(owned).filter(([, row]) => row.content?.data?.name === app.name);
    assert.equal(matches.length, 1);
    const [key, { creator, is_shared, content }] = matches[0];
    assert.ok(creator === true && is_shared === false && content.index === key);
    assert.equal(content.data.currentTab, app.tab);
    const widgets = content.data.widgets.filter(w => w.innerTab === app.tab && w.widgetId === app.id);
    assert.equal(widgets.length, 1);
    const params = widgets[0].storage.params;
    assert.equal(params.symbol, app.symbol);
    assert.equal(params.provider, app.provider);
    if (app.provider === "fmp") assert.equal(params.period, "annual");
    return key;
  });
}

export function paired(a, b) {
  return [a, b].every(box => box && box.width > 100 && box.height > 40)
    && Math.abs(a.y - b.y) < 2 && a.x + a.width <= b.x && b.x - a.x - a.width < 32;
}

export function amount(value) {
  const match = /^([\d.]+)[KMBT]?$/.exec(value.replace(/[,$\s]/g, "").toUpperCase());
  return Boolean(match && Number.isFinite(Number(match[1])) && Number(match[1]) > 0);
}

async function starterGeometry(page) {
  const panes = ["equity_profile", "equity_compare_peers"].map(id =>
    page.locator("#workarea .widget-" + id + "_fmp_obb").first());
  await expect.poll(async () => paired(...await Promise.all(panes.map(pane =>
    pane.boundingBox({ timeout: 2000 })))), { timeout: 15000 }).toBe(true);
}

async function sourceTable(page, app) {
  const panel = page.locator("#workarea .widget-" + app.id).first();
  const cell = field => panel.locator('.ag-row[row-index="0"] .ag-cell[col-id="' + field + '"]').first();
  await expect(cell(app.field)).toBeVisible({ timeout: 45000 });
  await expect.poll(async () => amount(await cell(app.field).innerText())).toBe(true);
  await expect(cell(app.date)).toBeVisible();
  await expect(cell(app.date)).toHaveText(/\d/);
  if (app.provider !== "fmp") return;
  await expect(cell("reported_currency")).toHaveText("USD");
  // Move the real viewport when AG Grid virtualizes the symbol column.
  for (let step = 0; step < 25 && !await cell("symbol").count(); step++) {
    await panel.locator(".ag-body-horizontal-scroll-viewport").first()
      .evaluate((element, offset) => { element.scrollLeft = offset; }, step * 400);
    await page.waitForTimeout(60);
  }
  await expect(cell("symbol")).toBeVisible();
  await expect(cell("symbol")).toHaveText(app.symbol);
  await starterGeometry(page);
}

export async function run(origin, session = withSession) {
  let phase = "session";
  try {
    return await session(origin, viewport, async (page, chromium, headers) => {
      phase = "owned dashboards";
      const response = await page.request.get(origin + "/api/pro/dash/sync/owned", {
        headers, maxRedirects: 0,
      });
      assert.equal(response.status(), 200);
      const ids = seeds((await response.json()).owned);
      const dialog = page.getByRole("dialog").filter({ hasText: "Changelog" });
      await page.addLocatorHandler(dialog, () =>
        dialog.getByRole("button", { name: "Close", exact: true }).click());
      const tree = page.getByRole("tree").first();
      for (const [i, app] of apps.entries()) {
        phase = app.name + " sidebar";
        await tree.getByText(app.name, { exact: true }).click({ timeout: 15000 });
        await page.waitForURL(url => url.origin === origin && url.pathname === "/app/" + ids[i]);
        phase = app.name + " table";
        await sourceTable(page, app);
      }
      phase = "diagnostics and logout";
      return { chromium, viewport, ordinaryApps: apps.length, sourceTables: apps.length,
        starterGeometry: true, providerEvidence: "open" };
    });
  } catch {
    return { failed: phase };
  }
}

if (import.meta.main) {
  const result = await run(process.argv[2]);
  if (result.failed) {
    console.error("Ordinary Apps check failed during " + result.failed);
    process.exitCode = 1;
  } else console.log(JSON.stringify(result));
}
