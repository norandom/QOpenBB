import assert from "node:assert/strict";
import { expect } from "@playwright/test";
import { dates, fundId, period } from "./equities-check.mjs";
import { settled } from "./monitor-page.mjs";

export const button = (root, name) => root.getByRole("button", { name, exact: true });
export const row = (root, id) => root.locator('[data-row="' + id + '"]');
export const current = root => root.locator('.monitor-row[aria-current="true"] [data-row]');
export const benchmark = root => root.getByRole("combobox", { name: "Benchmark" });
const group = (root, type) => root.locator(".equity-cohort").filter({ hasText: type + " ·" });

export async function add(root, resolve, symbol) {
  await root.getByRole("button", { name: /Find instrument or series/ }).click();
  const dialog = root.getByRole("dialog");
  const [response] = await Promise.all([
    root.page().waitForResponse(r => r.url() === resolve && r.request().postDataJSON().text === symbol,
      { timeout: 90000 }),
    dialog.getByRole("searchbox").fill(symbol),
  ]);
  assert.equal(response.status(), 200);
  const items = (await response.json()).candidates.filter(c => c.ticker === symbol);
  assert.equal(items.length, 1);
  const [c] = items;
  assert.equal(c.instrument_type, "stock");
  assert.equal(typeof c.issuer, "string");
  const name = [symbol, c.issuer, c.exchange, c.currency, c.instrument_type,
    c.share_class.reason ?? c.share_class, "fmp", symbol].join(" · ");
  await button(dialog, name).click();
  await button(dialog, "+ Add row").click();
  await settled(root);
  await expect(current(root)).toHaveAttribute("data-row", c.key);
  return c;
}

export async function ranks(root, type, expected, labels, start) {
  const panel = group(root, type);
  const { order, counts, directions } = expected;
  await expect(panel).toContainText(type + " · " + start + " – " + period.end);
  await expect(panel).toContainText(order.length + " eligible · " + counts[3] + " excluded");
  await expect(button(panel, "Sectors")).toHaveCount(0);
  const items = panel.locator("[data-rank]");
  await expect(items.locator("span:first-child")).toHaveText(order);
  await expect(items.locator("strong")).toHaveText(labels);
  assert.deepEqual(await items.evaluateAll(nodes => nodes.map(n => n.dataset.rank)), directions);
  assert.ok(await items.evaluateAll(nodes => nodes.every(n => {
    const axis = n.querySelector(".equity-axis").getBoundingClientRect();
    const bar = n.querySelector("i").getBoundingClientRect();
    const edge = n.dataset.rank === "down" ? bar.right : bar.left;
    return axis.width > 0 && Math.abs(edge - axis.x - axis.width / 2) < 1 &&
      (n.dataset.rank === "flat" ? bar.width === 0 : bar.width > 0);
  })));
  await button(panel, "Breadth").click();
  await expect(panel).toContainText("Watchlist breadth");
  const names = ["Advancing", "Unchanged", "Declining", "Excluded"];
  const values = names.map((name, i) => name + " " + counts[i] + (i === 3 ? "" : " / " + order.length));
  await expect(panel.locator(".equity-tools").last().locator("button")).toHaveText(values);
  await button(panel, "Ranking").click();
}

export async function watchlist(root, { sources, view, receipt }) {
  await expect(root.locator(".monitor-group")).toHaveText(["Funds", "Stocks"]);
  for (const [symbol, { rows, listing, key }] of Object.entries(sources)) {
    const entry = root.locator(".monitor-row").filter({ has: row(root.page(), key) });
    const name = [listing.issuer, listing.exchange,
      typeof listing.share_class === "string" && listing.share_class, "splits only"].filter(Boolean).join(" · ");
    await expect(entry.locator("td")).toHaveText([name, "USD/share", ...view.rows[symbol], /.+/, period.end]);
    const values = (await entry.getByRole("img").getAttribute("aria-label")).split(", ").map(Number);
    assert.equal(values.length, rows.length);
    assert.ok(values.every((v, i) => Math.abs(v - Number(rows[i].amount)) <= 1e-12));
  }
  const i = receipt.horizon === "previous" ? 1 : 2;
  for (const type of ["fund", "stock"]) {
    await ranks(root, type, view[type], view[type].order.map(s => view.rows[s][i]), i === 1 ? dates[2] : dates[0]);
  }
}

export async function comparison(root, { sources, view, receipt }) {
  await expect(current(root)).toHaveAttribute("data-row", sources[receipt.selected].key);
  await expect(benchmark(root)).toHaveValue(fundId(receipt.benchmark));
  await expect(root.locator(".equity-tools").first()).toContainText(receipt.benchmark + " NYSE_ARCA");
  await expect(button(root, "Base 100 · " + period.start + " – " + period.end + " · " + view.relative + " pp"))
    .toBeVisible();
  await expect(root.locator(".monitor-chart canvas").first()).toBeVisible();
  await expect(root.locator(".monitor-source-row")).toHaveCount(2 * dates.length);
  for (const [symbol, path] of Object.entries(view.lines)) {
    const { rows, key } = sources[symbol];
    for (const [i, date] of dates.entries()) {
      const match = root.page().locator('[data-instrument="' + key + '"][data-observed="' + date + '"]');
      const source = root.locator(".monitor-source-row").filter({ has: match });
      await expect(source.locator("th, td")).toHaveText(
        [date, rows[i].amount, "USD/share", symbol + " · close", path[i] + " index"]);
    }
  }
}

async function destination(review, annual) {
  if (annual) {
    await expect(review.locator(".live-annual strong").first()).toHaveText("MSFT", { timeout: 90000 });
    return;
  }
  const article = review.getByRole("article", { name: "MSFT observations" });
  await expect(article.locator("h3")).toContainText("(MSFT) · NASDAQ");
  await expect(article).toContainText("listing currency USD");
  await expect(article.getByLabel("Original row").first()).toBeVisible({ timeout: 90000 });
  await expect(article.getByRole("status").filter({ hasText: /loading|queued/i })).toHaveCount(0, { timeout: 90000 });
  await expect(article.getByRole("alert")).toHaveCount(0);
}

export async function handoff(root, resolve, listing, name, deny) {
  const page = root.page();
  const origin = page.url();
  const review = page.getByRole("region", { name: "Issuer review" });
  const panels = review.locator('.annual-workbench, [aria-label="Peer observations"]');
  await button(root, name).click();
  await expect(review.locator("h2").first()).toHaveText(
    (name === "Annual review" ? "Annual Review" : "Company Research") + " · MSFT · NASDAQ · USD");
  await expect(review).toContainText("cannot apply " + period.start + " to " + period.end +
    ", cutoff " + period.cutoff + " (UTC)");
  await expect(panels).toHaveCount(0);
  const mismatch = route => {
    const { schema_version, guide_sha256 } = route.request().postDataJSON();
    return route.fulfill({ json: { schema_version, guide_sha256, candidates: [{ ...listing, exchange: "NYSE" }] } });
  };
  if (deny) await page.route(resolve, mismatch);
  try {
    const [response] = await Promise.all([
      page.waitForResponse(r => r.url() === resolve && r.request().postDataJSON().text === "MSFT", { timeout: 90000 }),
      button(review, "Continue with current evidence").click(),
    ]);
    assert.equal(response.status(), 200);
    const matches = (await response.json()).candidates.filter(c => c.ticker === "MSFT");
    assert.deepEqual(matches, [deny ? { ...listing, exchange: "NYSE" } : listing]);
    if (deny) {
      await expect(review.getByRole("alert")).toContainText("No default company was loaded");
      await expect(panels).toHaveCount(0);
    } else await destination(review, name === "Annual review");
  } finally {
    if (deny) await page.unroute(resolve, mismatch);
  }
  await button(review, "Return to Market Monitor").click();
  await expect(review).toHaveCount(0);
  assert.equal(page.url(), origin);
  await expect(current(root)).toHaveAttribute("data-row", listing.key);
  await expect(current(root)).toBeVisible();
  await expect(benchmark(root)).toHaveValue(fundId("XLK"));
}
