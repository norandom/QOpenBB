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

export function checkDesktop(metrics) {
  assert.ok(metrics.available > 0 && metrics.width >= metrics.available * .9 &&
    metrics.width <= metrics.available + 1, "monitor width");
  assert.deepEqual([...metrics.panels].sort(), ["context", "history", "monitor", "source", "verify"]);
  assert.ok(metrics.contained, "panel outside monitor content");
}

async function desktopMetrics(page) {
  const metrics = await grid(page).evaluate(node => {
    const box = node.getBoundingClientRect();
    const panels = [...node.querySelectorAll(".monitor-surface > [data-area]")];
    return { width: box.width, height: box.height,
      available: node.closest("#workarea").getBoundingClientRect().width,
      panels: panels.map(p => p.dataset.area),
      contained: panels.every(p => {
        const b = p.getBoundingClientRect();
        return p.checkVisibility() && b.width > 0 && b.height > 0 && b.top >= box.top - 1 &&
          b.bottom <= box.bottom + 1 && b.left >= box.left - 1 && b.right <= box.right + 1;
      }) };
  });
  checkDesktop(metrics);
  return metrics;
}

// Packaged exploration has its own acceptance criteria. The compact navigation
// trial above additionally checks the historical density and action counts.
export default async function trial(page, get, { PUBLIC_URL }) {
  page.setDefaultTimeout(15000);
  page.setDefaultNavigationTimeout(45000);
  const items = Object.values((await get("/api/pro/dash/sync/owned")).owned);
  const seed = name => {
    const row = items.find(item => item.content?.data?.name === name);
    assert.ok(row?.creator && !row.is_shared, "owned seed missing: " + name);
    return row.content;
  };
  const monitor = seed("Market Monitor"), annual = seed("Annual Review");
  const macro = tabs(monitor)[0];
  const monitorPath = "/app/" + monitor.index;
  await page.goto(PUBLIC_URL + monitorPath + "?tab=" + encodeURIComponent(macro.innerTab));
  await activate(page, "macro", false);
  if (await page.getByText("Changelog", { exact: true }).filter({ visible: true }).count())
    await page.keyboard.press("Escape");
  const results = [];
  for (const size of sizes) {
    await dimensions(page, size, true);
    for (const [from, to] of [["macro", "equities"], ["equities", "commodities"], ["commodities", "macro"]]) {
      const reporting = to === "equities" && page.waitForResponse(response =>
        new URL(response.url()).pathname.endsWith("/news/company"), { timeout: 90000 });
      await switchTab(page, from, to, true);
      if (reporting) {
        const response = await reporting;
        assert.equal(response.status(), 200);
        assert.equal(await response.finished(), null);
      }
      await activate(page, to, false);
      await page.waitForLoadState("networkidle", { timeout: 90000 });
      results.push({ role: to, ...await desktopMetrics(page) });
    }
  }
  const color = await grid(page).evaluate(node => getComputedStyle(node).color);
  await page.keyboard.press("Control+m");
  await expect(grid(page)).not.toHaveCSS("color", color);
  await desktopMetrics(page);
  await page.keyboard.press("Control+m");
  await expect(grid(page)).toHaveCSS("color", color);
  const sidebarCycles = [];
  for (let i = 0; i < 10; i++) {
    await sidebar(page, "Annual Review");
    await page.waitForURL(url => url.pathname === "/app/" + annual.index);
    await expect(grid(page)).toHaveCount(0);
    const annualWidget = page.locator("#workarea .widget-issuer_annual_review, #workarea .widget-sap_annual_review").first();
    await expect(annualWidget).toBeVisible();
    await expect(annualWidget.locator(".sap-review .pair").first()).toBeVisible({ timeout: 60000 });
    await page.waitForLoadState("networkidle", { timeout: 90000 });
    const share = await annualWidget.evaluate(n => n.getBoundingClientRect().width /
      n.closest("#workarea").getBoundingClientRect().width);
    assert.ok(share >= .9, "annual dashboard width");
    await sidebar(page, "Market Monitor");
    await page.waitForURL(url => url.pathname === monitorPath);
    await activate(page, "macro", false);
    await page.waitForLoadState("networkidle", { timeout: 90000 });
    await expect(annualWidget).toHaveCount(0);
    sidebarCycles.push({ annualWidthFraction: share, monitor: await desktopMetrics(page) });
  }
  return { results, themeChangedAndRestored: true, sidebarCycles };
}
