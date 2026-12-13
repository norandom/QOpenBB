import assert from "node:assert/strict";
import { expect } from "@playwright/test";

const edition = "fmp-historical-2025-01-v1";
const apps = {
  starter: ["QOpenBB starter", "equity_fundamental_income_fmp_obb", "/equity/fundamental/income"],
  fred: ["FRED", "economy_fred_series_fred_obb", "/economy/fred_series"],
  gallery: ["QOpenBB Historical", "qopenbb_gallery_line", "/gallery/data/january-prices"],
};
const button = (root, name) => root.getByRole("button", { name, exact: true }).first();
const metaOf = body => body.extra?.results_metadata?.__qopenbb_financial__;

export function gridRowId(value) {
  const entities = { quot: '"', amp: "&", lt: "<", gt: ">", "#39": "'" };
  return value.replace(/&(quot|amp|lt|gt|#39);/g, (_, key) => entities[key]);
}

export function exactSource(app, body, record) {
  const { field, period, amount, instrument, id, revision } = record;
  const meta = metaOf(body);
  if (revision !== (app === "gallery" ? edition : meta?.retrieved_at)) return false;
  return body.results.some((row, i) => {
    if (row[field] == null || String(row[field]) !== amount) return false;
    if (app === "fred") return meta?.dataset === "economy.fred_series" && instrument === field &&
      row.date === period && id === `fred:${field}:${period}:${i}`;
    if (app === "gallery") return body.metadata?.id === "january-prices" && instrument === field &&
      row.date === period && id === JSON.stringify(["january-prices", field, field, period, i]);
    const source = meta?.statement_provenance?.rows[i];
    return source?.row_index === i && row.period_ending === period && source.period_end === period &&
      row.symbol === instrument && meta.dataset === "equity/fundamental/income" &&
      id === JSON.stringify([meta.dataset, instrument, field, period, source.source_ordinal]);
  });
}

function track(page, origin, suffix) {
  const bodies = [], writes = [], liveReads = [];
  page.on("response", res => {
    const url = new URL(res.url());
    if (url.origin === origin && url.pathname.endsWith(suffix) && res.ok()) bodies.push(res.json());
  });
  page.on("request", req => {
    const url = new URL(req.url());
    if (url.origin !== origin) return;
    if (url.pathname === "/api/pro/dash/sync" && req.method() === "POST") writes.push(1);
    if (url.pathname.startsWith("/data/api/")) liveReads.push(1);
  });
  return { bodies, writes, liveReads };
}

async function switchFred(dialog) {
  const sources = dialog.getByRole("region", { name: "Series sources" });
  await expect(sources).toContainText("RPI");
  await dialog.getByRole("tab", { name: "Set Up", exact: true }).click();
  const remove = name => dialog.getByRole("button", { name: new RegExp("^Remove .*" + name) });
  if (!await remove("PCE").count()) {
    const add = dialog.getByLabel("Add a series", { exact: true });
    const option = add.locator("option").filter({ hasText: "PCE" });
    await add.selectOption(await option.getAttribute("value"));
  }
  await remove("RPI").press("Enter");
  await expect(sources.locator("summary strong")).toHaveText(["PCE · PCE"]);
}

async function inspect(page, dialog, app, observed) {
  const sources = dialog.getByRole("region", { name: "Series sources" });
  await expect(sources.locator("summary").first()).toBeVisible({ timeout: 30000 });
  if (app === "fred") await switchFred(dialog);
  if (app === "gallery") {
    await expect(button(dialog, "Line. Selected")).toBeVisible();
    await button(dialog, "Grouped Column").press("Enter");
    await expect(button(dialog, "Grouped Column. Selected")).toBeVisible();
    await expect(dialog.getByText(new RegExp(edition)).filter({ visible: true }).first()).toBeVisible();
  }
  const firstSource = sources.locator("summary").first();
  const [instrument, field] = (await firstSource.locator("strong").innerText()).split(" · ");
  const dates = firstSource.locator("span").last();
  await expect(dates).toHaveText(/^\d{4}-\d{2}-\d{2} – \d{4}-\d{2}-\d{2}$/);
  const period = (await dates.innerText()).split(" – ")[0];
  await button(dialog, "Filter Period").click();
  await page.getByLabel("Filter Value", { exact: true }).first().fill(period);
  const counts = dialog.getByText(/^\d+ included · [1-9]\d* excluded$/).first();
  await expect(counts).toBeVisible();
  await expect(dates).toHaveText(period);
  const responses = await Promise.all(observed.bodies);
  const rows = dialog.locator(".ag-center-cols-container .ag-row[row-id]");
  const attributes = await rows.evaluateAll(nodes => nodes.map(n => n.getAttribute("row-id")));
  const ids = attributes.map(gridRowId);
  const id = ids.find(value => app === "fred" ? value.startsWith(`fred:${field}:${period}:`) :
    JSON.parse(value)[2] === field && JSON.parse(value)[3] === period);
  assert.ok(id);
  const viewport = dialog.getByRole("region", { name: "Chart viewport", exact: true });
  await expect(viewport.locator("canvas").first()).toBeVisible();
  const plot = viewport.getByRole("application", { name: /^Chart observations:/ });
  await plot.focus();
  await expect(plot).toHaveAccessibleName(new RegExp(period));
  const record = dialog.locator(".explore-record").first();
  await expect(record).toHaveCount(0);
  await plot.press("Enter");
  await expect(record.locator("dd").nth(4)).toHaveText(id);
  const cell = rows.nth(ids.indexOf(id)).locator('[col-id="period"]');
  await cell.click();
  await expect(record.locator("strong")).toHaveText(instrument + " · " + field);
  const values = record.locator("dd");
  await expect(values.nth(4)).toHaveText(id);
  await expect(values.nth(0)).toHaveText(period);
  const amount = await record.locator("b").innerText();
  const revision = await values.last().innerText();
  assert.ok(responses.some(body => exactSource(app, body, { instrument, field, period, amount, revision, id })));
  await record.getByText("Checked observation", { exact: true }).click();
  await expect(record.locator("details p").last()).toContainText(revision);
  return { field, period, coverage: await counts.innerText(), exactSource: true, keyboardChartDatum: true };
}

export default async function trial(page, get, { PUBLIC_URL }) {
  const app = process.env.APP;
  assert.ok(Object.hasOwn(apps, app));
  const [name, widgetId, suffix] = apps[app];
  const { owned } = await get("/api/pro/dash/sync/owned");
  const item = Object.values(owned).find(i => i.content?.data?.name?.startsWith(name));
  const widget = item.content.data.widgets.find(w => w.widgetId === widgetId &&
    (app !== "fred" || w.storage?.params?.symbol === "RPI,PCE"));
  assert.ok(widget);
  const observed = track(page, PUBLIC_URL, suffix);
  await page.goto(PUBLIC_URL + "/app/" + item.content.index + "?tab=" + encodeURIComponent(widget.innerTab));
  const host = page.locator('[data-widget-id="' + widget.id + '"]');
  const action = button(host, "Explore");
  await host.scrollIntoViewIfNeeded({ timeout: 50000 });
  await expect(action).toBeEnabled({ timeout: 65000 });
  if (await page.getByText("Changelog", { exact: true }).filter({ visible: true }).count())
    await page.keyboard.press("Escape");
  const caption = host.locator(".qopenbb-fred-selection > span").first();
  const opening = await caption.innerText();
  const path = page.url();
  if (app === "gallery") assert.ok(opening.includes(edition));
  await action.press("Enter");
  const dialog = page.locator("dialog.qopenbb-explore[open]");
  const proof = await inspect(page, dialog, app, observed);
  await button(dialog, "Return").click();
  await expect(dialog).toHaveCount(0);
  await expect(action).toBeFocused();
  await expect(caption).toHaveText(opening);
  assert.equal(page.url(), path);
  assert.equal(observed.writes.length, 0);
  if (app === "gallery") assert.equal(observed.liveReads.length, 0);
  return { app, ...proof, restored: true, implicitWrites: 0, ...(app === "gallery" && { edition, liveReads: 0 }) };
}
