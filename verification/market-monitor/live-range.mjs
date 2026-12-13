import assert from "node:assert/strict";
import { expect } from "@playwright/test";
import { activate } from "./monitor-page.mjs";
import { calculate as level } from "./commodity-check.mjs";
import { fundId, verify } from "./equities-check.mjs";

const button = (root, name) => root.getByRole("button", { name, exact: true });
const windows = {
  macro: ["2026-12-08", "2026-12-09"],
  equities: ["2026-12-08", "2026-12-09"],
  commodities: ["2026-12-02", "2026-12-03"],
};

export function rangeSource(req, observations) {
  const ids = [req.selected, req.comparison].filter(Boolean);
  const source = observations.filter(o => ids.includes(o.candidate.key));
  const dates = ids.map(id => {
    const all = source.filter(o => o.candidate.key === id).map(o => o.observed);
    assert.equal(new Set(all).size, all.length, "ambiguous source date");
    return new Set(all);
  });
  const rows = source.filter(o => req.window.start <= o.observed && o.observed <= req.window.end &&
    dates.every(set => set.has(o.observed))).sort((a, b) => b.observed.localeCompare(a.observed) ||
    ids.indexOf(b.candidate.key) - ids.indexOf(a.candidate.key));
  assert.ok(rows.length, "no eligible observations");
  return { rows, excluded: source.length - rows.length };
}

function fraction(amount) {
  assert.match(amount, /^-?\d+(?:\.\d+)?$/);
  return [BigInt(amount.replace(".", "")), 10n ** BigInt(amount.split(".")[1]?.length ?? 0)];
}

function plotted(req, data, rows, row) {
  assert.equal(row.scale, "1");
  if (!req.comparison) return level([row.amount]).level;
  const key = row.candidate.key;
  const first = rows.findLast(o => o.candidate.key === key);
  const [a, b] = fraction(first.amount);
  const [c, d] = fraction(row.amount);
  assert.ok(a > 0n && c >= 0n);
  const n = 100n * b * c;
  const denominator = d * a;
  verify(data, "comparison", key, "indexed", first === row ? [row] : [first, row], [n, denominator]);
  const cents = (200n * n + denominator) / (2n * denominator);
  return (cents / 100n) + "." + String(cents % 100n).padStart(2, "0");
}

async function settleNews(root) {
  const panel = root.getByRole("region", { name: "Related news" });
  await expect(panel).toContainText("Selected listing · SPY", { timeout: 90000 });
  await expect(panel).toContainText("News window");
  await expect(panel.getByText("Loading related news…", { exact: true })).toHaveCount(0, { timeout: 90000 });
}

async function benchmark(page, root, value, origin) {
  const select = root.getByRole("combobox", { name: "Benchmark" });
  const [response] = await Promise.all([
    page.waitForResponse(r => {
      if (r.url() !== origin + "/modeling/v1/monitor/v1/evaluate") return false;
      const req = r.request().postDataJSON();
      return req.role === "equities" && req.selected === fundId("SPY") && req.comparison === (value || null);
    }, { timeout: 90000 }),
    select.selectOption(value),
  ]);
  assert.equal(response.status(), 200);
  await expect(select).toHaveValue(value);
  await settleNews(root);
}

async function editRange(page, root, role, origin) {
  const [start, end] = windows[role];
  await button(root, "Chart range").click();
  const dialog = page.getByRole("dialog");
  const baseline = await dialog.getByRole("status").innerText();
  assert.ok(!baseline.includes("Chart range " + start + " to " + end));
  await dialog.getByLabel("Start date").fill(start);
  await dialog.getByLabel("End date").fill(end);
  const [res] = await Promise.all([
    page.waitForResponse(r => {
      if (r.url() !== origin + "/modeling/v1/monitor/v1/evaluate") return false;
      const req = r.request().postDataJSON();
      return req.role === role && req.window.start === start && req.window.end === end;
    }, { timeout: 90000 }),
    button(dialog, "Apply custom dates").click(),
  ]);
  assert.equal(res.status(), 200);
  const req = res.request().postDataJSON();
  assert.ok(baseline.includes("As of " + req.window.cutoff + " " + req.window.zone));
  const data = await res.json();
  const { rows, excluded } = rangeSource(req, data.observations);
  const coverage = dialog.getByRole("status");
  await expect(coverage).toContainText("Eligible observations " + rows.at(-1).observed + " to " + rows[0].observed);
  await expect(coverage).toContainText("· " + excluded + " excluded");
  await page.keyboard.press("Escape");
  return { req, data, rows, excluded };
}

async function inspect(page, root, state) {
  const { req, data, rows } = state;
  const table = root.getByRole("table", { name: "Source observations" });
  const actual = table.locator("tbody tr");
  await expect(actual).toHaveCount(rows.length);
  for (const [i, row] of rows.entries()) {
    const line = actual.nth(i);
    const mark = line.getByRole("button");
    const display = plotted(req, data, rows, row);
    await expect(mark).toHaveAttribute("data-instrument", row.candidate.key);
    await expect(mark).toHaveText(row.observed);
    await expect(line.locator("td").first()).toHaveText(row.amount);
    assert.ok((await mark.getAttribute("aria-label")).includes(" · " + display + " "));
  }
  const i = rows.findIndex(o => o.candidate.key === req.selected);
  const row = rows[i];
  await actual.nth(i).getByRole("button").press("Enter");
  await expect(actual.nth(i)).toHaveAttribute("aria-current", "true");
  await expect(root.locator(".monitor-history")).toContainText("Inspected · " + row.observed);
  await expect(root.locator(".monitor-history canvas").first()).toBeVisible();
  await root.getByRole("button", { name: /Source rows/ }).click();
  const source = page.getByRole("dialog");
  for (const value of [row.key, row.acquired, row.amount, data.guide_sha256]) await expect(source).toContainText(value);
  await page.keyboard.press("Escape");
  await button(root.locator('[data-area="history"]'), "Explore").click();
  const editor = page.locator("dialog.qopenbb-explore[open]");
  const cell = editor.locator('.ag-row[row-id="' + row.key + '"] [col-id="period"]').first();
  await expect(cell).toHaveText(row.observed);
  await cell.click();
  const record = editor.locator(".explore-record").first();
  await expect(record).toContainText(row.key);
  await expect(record.locator("b").first()).toHaveText(row.amount);
  await expect(record.locator("dd").last()).toHaveText(data.revision);
  await button(editor, "Return").click();
}

export default async function trial(page, get, { PUBLIC_URL }) {
  const { owned } = await get("/api/pro/dash/sync/owned");
  const item = Object.values(owned).find(i => i.content?.data?.name === "Market Monitor");
  const widget = item.content.data.widgets.find(w => w.widgetId === "qopenbb_market_monitor");
  await page.goto(PUBLIC_URL + "/app/" + item.content.index + "?tab=" + encodeURIComponent(widget.innerTab));
  const receipt = {};
  for (const role of Object.keys(windows)) {
    const root = await activate(page, role, role !== "macro");
    if (await page.getByText("Changelog", { exact: true }).filter({ visible: true }).count()) await page.keyboard.press("Escape");
    const shared = button(root, "Edit window");
    const initial = await shared.innerText();
    if (role === "equities") {
      await settleNews(root);
      await benchmark(page, root, fundId("XLK"), PUBLIC_URL);
    }
    const state = await editRange(page, root, role, PUBLIC_URL);
    if (role === "equities") {
      assert.deepEqual([state.req.selected, state.req.comparison], [fundId("SPY"), fundId("XLK")]);
      await settleNews(root);
    }
    await inspect(page, root, state);
    if (role === "equities") await settleNews(root);
    assert.equal(await shared.innerText(), initial);
    const { req, rows, excluded, data } = state;
    receipt[role] = { start: req.window.start, end: req.window.end, first: rows.at(-1).observed,
      last: rows[0].observed, eligible: rows.length, excluded, revision: data.revision,
      calculation: req.comparison ? "indexed" : "native level" };
    await button(root, "Chart range").click();
    await button(page.getByRole("dialog"), "Reset to shared window").click();
    await page.keyboard.press("Escape");
    if (role === "equities") {
      await settleNews(root);
      await benchmark(page, root, "", PUBLIC_URL);
    }
  }
  return receipt;
}

// Confine the bad response to one local history request, then recheck the
// restored table against the next signed response on the same page.
export async function damageRecovery(page, get, { PUBLIC_URL }) {
  const { owned } = await get("/api/pro/dash/sync/owned");
  const item = Object.values(owned).find(i => i.content?.data?.name === "Market Monitor");
  const widget = item.content.data.widgets.find(w => w.widgetId === "qopenbb_market_monitor");
  await page.goto(PUBLIC_URL + "/app/" + item.content.index + "?tab=" + encodeURIComponent(widget.innerTab));
  const root = await activate(page, "macro", false);
  if (await page.getByText("Changelog", { exact: true }).filter({ visible: true }).count()) await page.keyboard.press("Escape");
  const url = PUBLIC_URL + "/modeling/v1/monitor/v1/evaluate";
  await page.route(url, route => {
    assert.equal(route.request().postDataJSON().scope, "history");
    return route.fulfill({ json: { revision: "damaged" } });
  }, { times: 1 });
  await button(root, "Chart range").click();
  const dialog = page.getByRole("dialog");
  await button(dialog, "1M").click();
  await expect(dialog.getByRole("status")).toContainText("invalid response");
  await expect(root.locator(".monitor-source-row button[data-observed]")).toHaveCount(0);
  await page.keyboard.press("Escape");
  const restored = await editRange(page, root, "macro", PUBLIC_URL);
  await inspect(page, root, restored);
  return { controlledDamage: "invalid response", restoredRows: restored.rows.length,
    revision: restored.data.revision };
}
