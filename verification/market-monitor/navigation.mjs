import assert from "node:assert/strict";
import { expect } from "@playwright/test";
import { withSession } from "./session.mjs";
import { activate, changeWindow } from "./monitor-page.mjs";
import { roles, tabs } from "./compact-copy.mjs";
import { check, measure, widthCheck } from "./navigation-metrics.mjs";
import { commands, focus, switchTab, tab } from "./navigation-keys.mjs";

const sizes = [{ width: 1440, height: 784 }, { width: 1920, height: 1080 }];
const grid = page => page.locator("#workarea .monitor-grid");
const sidebar = (page, name) => page.getByRole("tree").first().getByText(name, { exact: true })
  .click({ timeout: 15000 });

async function dashboards(page, origin, headers) {
  const response = await page.request.get(origin + "/api/pro/dash/sync/owned", {
    headers, maxRedirects: 0,
  });
  assert.equal(response.status(), 200);
  const items = Object.values((await response.json()).owned);
  function seed(name) {
    const matches = items.filter(row => row.content.data?.name === name);
    assert.equal(matches.length, 1);
    assert.ok(matches[0].creator && !matches[0].is_shared);
    return matches[0].content;
  }
  const monitor = seed("Market Monitor");
  assert.equal(monitor.data.template, "market-monitor");
  const widgets = tabs(monitor);
  assert.equal(monitor.data.currentTab, widgets[0].innerTab);
  const annual = seed("Annual Review");
  return { origin, path: "/app/" + monitor.index, annual: "/app/" + annual.index, widgets };
}

async function active(page, app, role) {
  const widget = app.widgets[roles.indexOf(role)];
  await page.waitForURL(url => url.origin === app.origin && url.pathname === app.path &&
    url.searchParams.get("tab") === widget.innerTab);
  const root = await activate(page, role, false);
  await expect(page.locator(".monitor-surface")).toHaveCount(1);
  await expect(grid(page).locator(".monitor-content > [data-widget-id]"))
    .toHaveAttribute("data-widget-id", widget.id);
  await expect(tab(page, role)).toHaveClass(/\bfont-medium\b/);
  await expect(root.locator('.monitor-row[aria-current="true"] [data-row]'))
    .toHaveAttribute("data-row", widget.storage.monitor.view.selected);
  for (const value of Object.values(app.widgets[0].storage.monitor.window)) {
    await expect(root.getByRole("button", { name: "Edit window" })).toContainText(value);
  }
  await expect(root.getByRole("button", { name: /Find instrument/ })).toBeVisible();
  await expect(root.getByRole("button", { name: "Refresh", exact: true })).toBeEnabled();
  return root;
}

async function dimensions(page, size, content) {
  await page.setViewportSize(size);
  await page.evaluate(() => document.fonts.ready.then(() => true));
  if (content) {
    // The sidebar uses a share of the viewport, so a fixed chrome offset drifts.
    for (let i = 0; i < 4; i++) {
      const box = await grid(page).boundingBox();
      const outer = page.viewportSize();
      if (Math.abs(size.width - box.width) < 1 && Math.abs(size.height - box.height) < 1) break;
      await page.setViewportSize({ width: Math.round(outer.width * size.width / box.width),
        height: Math.round(outer.height + size.height - box.height) });
      await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    }
    await expect.poll(async () => {
      const current = await grid(page).boundingBox();
      return Math.max(Math.abs(size.width - current.width), Math.abs(size.height - current.height));
    }).toBeLessThan(1);
  }
  return page.viewportSize();
}

async function inspect(page, app, size, content, stage, save, responses) {
  const mode = size.width + (content ? " content" : " browser");
  stage(mode + " resize");
  const viewport = await dimensions(page, size, content);
  const views = [];
  let from = "macro";
  for (const keyboard of [true, false]) {
    if (!keyboard) responses.enable();
    const input = keyboard ? "keyboard" : "pointer";
    for (const role of ["equities", "commodities", "macro"]) {
      const step = name => stage([mode, input, role, name].join(" "));
      step("activate");
      await switchTab(page, from, role, keyboard);
      from = role;
      step("settle");
      const root = await active(page, app, role);
      step("measure");
      const metrics = await grid(page).evaluate(measure);
      save(metrics);
      const failure = content ? check(metrics) : widthCheck(metrics);
      if (failure) {
        step(failure);
        save(metrics);
        throw Error();
      }
      const controls = await focus(page, root, keyboard, step);
      const view = { role, input, metrics, controls };
      if (content && keyboard && size === sizes[0]) view.scrolled = await commands(page, root, role, step);
      views.push(view);
    }
  }
  return { viewport, mode, views };
}

async function cycles(page, app, stage, save) {
  const results = [];
  for (let i = 1; i <= 10; i++) {
    stage("annual " + i);
    await sidebar(page, "Annual Review");
    await page.waitForURL(url => url.origin === app.origin && url.pathname === app.annual);
    await expect(grid(page)).toHaveCount(0);
    const annual = page.locator("#workarea .widget-issuer_annual_review, #workarea .widget-sap_annual_review");
    await expect(annual.first()).toBeVisible();
    const share = await annual.first().evaluate(node =>
      node.getBoundingClientRect().width / node.closest("#workarea").getBoundingClientRect().width);
    assert.ok(share >= .9);
    stage("monitor " + i);
    await sidebar(page, "Market Monitor");
    await active(page, app, "macro");
    await expect(annual).toHaveCount(0);
    const metrics = await grid(page).evaluate(measure);
    save(metrics);
    assert.equal(check(metrics), null);
    results.push({ annual: share, monitor: metrics.width / metrics.available, cells: metrics.cells });
  }
  return results;
}

// Freeze only repeated layout measurements in this disposable login. The first
// keyboard pass, including refresh, always reaches the signed gateway.
async function layoutResponses(page, origin) {
  const endpoint = origin + "/modeling/v1/monitor/v1/evaluate";
  const bodies = new Map();
  let replay = false;
  let reused = 0;
  page.on("response", async response => {
    if (response.url() !== endpoint || response.status() !== 200 || replay) return;
    try {
      const body = await response.body();
      bodies.set(response.request().postData(), body);
    } catch { /* A cancelled read never supplies a measurement. */ }
  });
  await page.route(endpoint, async route => {
    const body = replay && bodies.get(route.request().postData());
    try {
      if (!body) return await route.fallback();
      await route.fulfill({ contentType: "application/json", body });
      reused++;
    } catch { await route.abort().catch(() => {}); }
  });
  return { enable: () => { replay = true; }, count: () => reused };
}

export async function run(origin, session = withSession) {
  let phase = "session", metrics;
  const stage = value => { phase = value; metrics = undefined; };
  const save = value => { metrics = value; };
  try {
    return await session(origin, sizes[0], async (page, chromium, headers) => {
      stage("dashboards");
      const app = await dashboards(page, origin, headers);
      stage("initial macro");
      const dialog = page.getByRole("dialog").filter({ hasText: "Changelog" });
      await page.addLocatorHandler(dialog, () =>
        dialog.getByRole("button", { name: "Close", exact: true }).click());
      await sidebar(page, "Market Monitor");
      await active(page, app, "macro");
      const period = { start: "2026-11-20", end: "2026-12-10", cutoff: "2026-12-11T00:00:00Z", zone: "UTC" };
      await changeWindow(page, period);
      app.widgets[0].storage.monitor.window = period;
      const responses = await layoutResponses(page, origin);
      const results = [];
      for (const size of sizes) {
        for (const content of [true, false]) {
          results.push(await inspect(page, app, size, content, stage, save, responses));
        }
      }
      stage("saved link");
      await tab(page, "equities").click();
      await active(page, app, "equities");
      const link = page.url();
      await tab(page, "macro").click();
      await active(page, app, "macro");
      await page.waitForLoadState("networkidle", { timeout: 90000 });
      await page.goto(link);
      await active(page, app, "equities");
      await tab(page, "macro").click();
      await active(page, app, "macro");
      const sidebarCycles = await cycles(page, app, stage, save);
      stage("diagnostics and logout");
      return { chromium, results, sidebarCycles, period, repeatedResponses: responses.count(), deepLink: true, providerEvidence: "open" };
    });
  } catch {
    return metrics ? { failed: phase, metrics } : { failed: phase };
  }
}

if (import.meta.main) {
  const result = await run(process.argv[2]);
  if (result.failed) {
    console.error(JSON.stringify(result));
    process.exitCode = 1;
  } else console.log(JSON.stringify(result));
}
