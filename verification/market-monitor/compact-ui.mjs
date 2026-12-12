import assert from "node:assert/strict";
import { expect } from "@playwright/test";
import { activate, settled } from "./monitor-page.mjs";
export { activate, changeWindow } from "./monitor-page.mjs";
import { tabs } from "./compact-copy.mjs";

const button = (root, name) => root.getByRole("button", { name, exact: true });
const select = (root, name) => root.getByRole("combobox", { name, exact: true });
const local = root => root.getByRole("checkbox", { name: "Local returns" });
const current = root => root.locator('.monitor-row[aria-current="true"] [data-row]');

async function filters(root, view, edit) {
  await button(root, "Filter").click();
  const dialog = root.getByRole("dialog", { name: "Filter" });
  const toggles = dialog.locator("button[aria-pressed]");
  for (const [label, value] of [["Scale", view.scale], ["Change", view.horizon],
    ["Comparison", view.comparison ?? ""]]) {
    const field = select(dialog, label);
    if (edit) {
      await field.selectOption(value);
      await settled(root);
    }
    await expect(field).toHaveValue(value);
  }
  if (edit) {
    await toggles.last().click();
    await settled(root);
  }
  const states = await toggles.evaluateAll(nodes => nodes.map(node =>
    [node.textContent.replace(/^✓ /, ""), node.getAttribute("aria-pressed") === "true"]));
  assert.deepEqual(states, view.members.map(id => [id, view.active.includes(id)]));
  await button(dialog, "Close").click();
}

function currencyRequest(page, mode) {
  const origin = new URL(page.url()).origin;
  return page.waitForRequest(request => {
    if (request.method() !== "POST" ||
        request.url() !== origin + "/modeling/v1/monitor/v1/evaluate") return false;
    const body = request.postDataJSON();
    return body.role === "equities" && body.comparison === "fmp:XETRA:MM2:EUR:fund" &&
      body.currency_mode === mode;
  }, { timeout: 90000 });
}

async function legacyCurrency(root) {
  await expect(select(root, "Benchmark")).toHaveValue("fmp:XETRA:MM2:EUR:fund");
  await expect(local(root)).not.toBeChecked();
  await expect(root.locator(".equity-tools").first()).toContainText("Comparison unavailable");
  await expect(root.locator("footer")).toContainText("same currency");
  await Promise.all([currencyRequest(root.page(), "local_returns"), local(root).check()]);
  await settled(root);
  await expect(local(root)).toBeChecked();
}

async function stack(root, anchor) {
  const areas = await root.locator(":scope > [data-area]").evaluateAll(nodes =>
    nodes.map(n => [n.dataset.area, n.getBoundingClientRect()]));
  assert.deepEqual(areas.map(([id]) => id), ["monitor", "history", "source", "context", "verify"]);
  for (const [i, [, box]] of areas.entries()) {
    assert.ok(box.width > 0 && box.height > 0 && box.width < 720);
    if (i) assert.ok(areas[i - 1][1].bottom <= box.top);
  }
  const table = root.locator(".monitor-table");
  await table.evaluate((node, id) => {
    const row = [...node.querySelectorAll("[data-row]")].find(r => r.dataset.row === id);
    const top = node.getBoundingClientRect().top + node.querySelector("thead").offsetHeight;
    node.scrollTo({ left: 80, top: node.scrollTop + row.getBoundingClientRect().top - top - 1 });
  }, anchor);
  await expect.poll(() => table.evaluate(node => node.scrollLeft)).toBeGreaterThan(0);
  assert.ok(await table.evaluate(node => {
    const cell = node.querySelector("thead th").getBoundingClientRect();
    const box = node.getBoundingClientRect();
    return Math.abs(cell.x - box.x) < 2 && Math.abs(cell.y - box.y) < 2;
  }));
  await expect(root.getByRole("link", { name: /Evidence/ })).toBeVisible();
  await expect(root.locator(".monitor-selection")).toHaveCSS("position", "sticky");
}

export async function editTab(page, widget, first) {
  const { role, view } = widget.storage.monitor;
  const [root] = await Promise.all([activate(page, role, !first),
    role === "equities" && currencyRequest(page, "same_currency")]);
  if (role === "equities") await legacyCurrency(root);
  await filters(root, view, true);
  await root.locator('[data-row="' + view.selected + '"]').click();
  await settled(root);
  await expect(current(root)).toHaveAttribute("data-row", view.selected);
  await stack(root, view.scroll_anchor);
  if (role === "equities") await expect(local(root)).toBeChecked();
}

export async function desktopTab(page, expected, index, click) {
  const widget = tabs(expected)[index];
  const { role, view } = widget.storage.monitor;
  const root = await activate(page, role, click);
  await expect(current(root)).toHaveAttribute("data-row", view.selected);
  assert.deepEqual(await root.locator("[data-row]").evaluateAll(nodes =>
    nodes.map(n => n.dataset.row)), view.active);
  for (const value of Object.values(tabs(expected)[0].storage.monitor.window)) {
    await expect(button(root, "Edit window")).toContainText(value);
  }
  if (role === "equities") {
    await expect(select(root, "Benchmark")).toHaveValue(view.comparison);
    await expect(local(root)).toBeChecked();
  }
  const bounds = await root.evaluate(n => {
    const area = key => n.querySelector('[data-area="' + key + '"]').getBoundingClientRect();
    const table = n.querySelector(".monitor-table");
    const top = table.getBoundingClientRect().top + table.querySelector("thead").offsetHeight;
    const anchor = [...table.querySelectorAll("[data-row]")].find(r =>
      r.getBoundingClientRect().bottom > top)?.dataset.row;
    const [list, history, lower] = ["monitor", "history", "verify"].map(area);
    return { anchor, width: list.width, height: list.height,
      share: 100 * list.width / (list.width + history.width),
      ratio: history.height / lower.height, aligned: list.y === history.y && list.right < history.left };
  });
  assert.equal(bounds.anchor, view.scroll_anchor);
  assert.ok(bounds.aligned && bounds.height > 0 && bounds.width > 0);
  assert.ok(Math.abs(bounds.share - view.desktop.left_percent) < 1);
  const upper = view.desktop.upper_percent;
  assert.ok(Math.abs(bounds.ratio - (270 * upper / 64) / (218 * (100 - upper) / 36)) < 0.02);
  await filters(root, view, false);
  return { role, width: bounds.width, height: bounds.height, rows: view.active.length };
}

async function readable(root) {
  await button(root, "Edit window").focus();
  await root.page().keyboard.press("Shift+Tab");
  const focus = root.locator(":focus-visible");
  await expect(focus).toHaveCSS("outline-style", "solid");
  await expect(focus).toBeInViewport();
  const signed = root.locator(".monitor-row [data-move]");
  await expect(signed.first()).toBeVisible();
  const text = await signed.allTextContents();
  assert.ok(text.every(label => /[+−-]/.test(label)));
  const units = await root.locator(".monitor-row td:nth-child(3)").allTextContents();
  assert.ok(units.some(unit => unit.trim() && unit !== "—"));
  assert.ok(await root.locator(".monitor-row td:nth-child(n+3):nth-child(-n+6)")
    .evaluateAll(cells => cells.every(c => c.scrollWidth <= c.clientWidth + 1)));
  await expect(root.locator(".monitor-chart")).toBeVisible();
  await expect(root.locator(".monitor-dates .monitor-source-row").first()).toBeVisible();
  const trends = await root.locator(".monitor-row svg").evaluateAll(nodes =>
    nodes.map(n => n.getAttribute("aria-label")));
  assert.ok(trends.length && trends.every(Boolean));
  return { text, units, trends, history: await root.locator(".monitor-dates").innerText() };
}

export async function appearance(page) {
  const root = page.locator(".monitor-surface");
  const baseline = await readable(root);
  const grid = page.locator(".monitor-grid");
  const color = await grid.evaluate(node => getComputedStyle(node).color);
  await page.keyboard.press("Control+m");
  await expect(grid).not.toHaveCSS("color", color);
  assert.deepEqual(await readable(root), baseline);
  await page.evaluate(() => { document.documentElement.style.zoom = "200%"; });
  assert.equal(await page.evaluate(() => document.documentElement.currentCSSZoom), 2);
  assert.deepEqual(await readable(root), baseline);
  await page.evaluate(() => { document.documentElement.style.zoom = ""; });
  await page.keyboard.press("Control+m");
  await expect(grid).toHaveCSS("color", color);
  return { signedCells: baseline.text.length, trends: baseline.trends.length, cssZoom: 2 };
}
