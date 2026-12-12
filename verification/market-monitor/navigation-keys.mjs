import assert from "node:assert/strict";
import { expect } from "@playwright/test";
import { activate } from "./monitor-page.mjs";

const button = (root, name) => root.getByRole("button", { name, exact: true });
export const tab = (page, role) => button(page.locator(".monitor-navigation"),
  role[0].toUpperCase() + role.slice(1));

export async function switchTab(page, from, to, keyboard) {
  const target = tab(page, to);
  if (!keyboard) return target.click();
  const start = tab(page, from);
  await start.focus();
  await page.keyboard.press("ArrowRight");
  await expect(target).toBeFocused();
  await expect(target).toHaveCSS("outline-style", "solid");
  await page.keyboard.press("ArrowLeft");
  await expect(start).toBeFocused();
  await page.keyboard.press("ArrowRight");
  await expect(target).toBeFocused();
  await expect(page.locator(".monitor-surface")).toHaveAttribute("data-role", from);
  await page.keyboard.press("Enter");
}

async function order(page, root) {
  const controls = root.locator(".monitor-controls button:visible:enabled");
  await controls.first().focus();
  for (const control of await controls.all()) {
    await expect(control).toBeFocused();
    await page.keyboard.press("Tab");
  }
  await expect(root.locator(".monitor-selection a")).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(root.locator('[data-area="monitor"]')).toBeFocused();
  return controls.count();
}

export async function focus(page, root, keyboard, stage) {
  stage("focus order");
  const controls = await order(page, root);
  const rows = root.locator("[data-row]");
  const first = rows.first();
  const state = () => root.evaluate(node => ({
    row: node.querySelector('.monitor-row[aria-current="true"] [data-row]').dataset.row,
    window: node.querySelector('[aria-label="Edit window"]').textContent,
    layout: [...node.querySelectorAll("[data-area]")].map(panel => panel.getBoundingClientRect().toJSON()),
  }));
  const before = await state();
  await first.focus();
  stage("focus panel");
  if (keyboard) await page.keyboard.press("f");
  else await button(root, "Focus").click();
  await expect(root).toHaveAttribute("data-focus", "monitor");
  await expect(root.locator("[data-area]:visible")).toHaveCount(1);
  await expect(page.locator(".monitor-navigation")).toBeVisible();
  if (keyboard) await page.keyboard.press("Escape");
  else await button(root, "Restore").click();
  await expect(first).toBeFocused();
  await expect(root.locator("[data-area]:visible")).toHaveCount(5);
  assert.deepEqual(await state(), before);
  return controls;
}

async function sticky(root) {
  const result = await root.locator(".monitor-table").evaluate(table => {
    const header = table.querySelector("thead th");
    const top = header.getBoundingClientRect().top;
    const initial = table.scrollTop;
    table.scrollTop = table.scrollHeight;
    const scrolled = table.scrollTop > initial;
    const pinned = Math.abs(header.getBoundingClientRect().top - top) <= 1;
    table.scrollTop = initial;
    const signs = [...table.querySelectorAll("[data-move]")];
    const signed = signs.length > 0 && signs.every(cell => {
      const style = getComputedStyle(cell);
      return style.textAlign === "right" && style.fontVariantNumeric.includes("tabular-nums")
        && /[+−-]/.test(cell.textContent);
    });
    return { signed, scrolled, pinned, identity: getComputedStyle(header).position === "sticky" };
  });
  assert.ok(result.signed && result.pinned && result.identity);
  return result.scrolled;
}

async function compare(root, role, row) {
  const read = async () => {
    await button(root, "Filter").click();
    const dialog = root.getByRole("dialog", { name: "Filter" });
    const value = await dialog.getByRole("combobox", { name: "Comparison" }).inputValue();
    await button(dialog, "Close").click();
    return value;
  };
  const id = await row.getAttribute("data-row");
  const before = await read();
  for (const expected of [before === id ? "" : id, before]) {
    await row.press("Shift+Enter");
    await activate(root.page(), role, false);
    assert.equal(await read(), expected);
  }
}

export async function commands(page, root, role, stage) {
  stage("sticky");
  const scrolled = await sticky(root);
  const rows = root.locator("[data-row]");
  stage("row keys");
  await rows.first().press("ArrowDown");
  await expect(rows.nth(1)).toBeFocused();
  await page.keyboard.press("ArrowUp");
  await expect(rows.first()).toBeFocused();
  stage("search");
  await page.keyboard.press("/");
  const field = root.getByRole("searchbox");
  await expect(field).toBeFocused();
  await page.keyboard.press("f");
  await expect(field).toHaveValue("f");
  await expect(root.getByText("Searching…", { exact: true })).toHaveCount(0, { timeout: 90000 });
  await expect(root.getByText("Search failed. Try again.", { exact: true })).toHaveCount(0);
  await expect(root).not.toHaveAttribute("data-focus", "monitor");
  await page.keyboard.press("Escape");
  await expect(rows.first()).toBeFocused();
  stage("compare");
  await compare(root, role, rows.nth(1));
  stage("select");
  const selected = root.locator('.monitor-row[aria-current="true"] [data-row]');
  await selected.press("Enter");
  await expect(root.locator('[data-area="verify"]')).toBeFocused();
  stage("refresh");
  const origin = new URL(page.url()).origin;
  await Promise.all([page.waitForRequest(request => request.method() === "POST" &&
    request.url() === origin + "/modeling/v1/monitor/v1/evaluate" && request.postDataJSON().role === role),
    page.keyboard.press("r")]);
  await activate(page, role, false);
  await expect(root.locator(".monitor-dates .monitor-source-row").first()).toBeVisible();
  return scrolled;
}
