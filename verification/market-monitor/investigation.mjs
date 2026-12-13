import { checkEntry } from "./catalog.mjs";
import assert from "node:assert/strict";
import { expect } from "@playwright/test";
import { activate } from "./monitor-page.mjs";
import { withSession } from "./session.mjs";
import { targetOrigin } from "./preflight.mjs";

const viewport = { width: 1440, height: 784 };
const sync = "/api/pro/dash/sync";
const button = (root, name) => root.getByRole("button", { name, exact: true }).first();

// Compare the opening response in memory. Publish only source identities and counts.
export function checkedObservation(bodies, { id, amount, period, revision }) {
  assert.ok(id && period && revision && amount);
  assert.ok(bodies.some(body => {
    if (body.extra?.results_metadata?.__qopenbb_financial__?.retrieved_at === revision) {
      return body.results.some((row, i) => row.date === period && row.RSAFS != null &&
        String(row.RSAFS) === amount && id === `fred:RSAFS:${period}:${i}`);
    }
    return body.revision === revision && body.observations?.some(row =>
      row.key === id && row.observed === period && row.amount === amount);
  }));
}

export function savedCopy(before, after, origin) {
  for (const id of Object.keys(before)) assert.deepEqual(after[id]?.content, before[id].content);
  const added = Object.keys(after).filter(id => !Object.hasOwn(before, id));
  assert.equal(added.length, 1);
  const copy = after[added[0]];
  assert.ok(copy.creator && copy.is_shared === false && copy.content.index === added[0]);
  const widgets = copy.content.data.widgets;
  assert.equal(widgets.length, 1);
  assert.equal(widgets[0].widgetId, "qopenbb_personal_investigation");
  const { investigation } = widgets[0].storage;
  assert.equal(investigation.version, 1);
  assert.equal(investigation.origin.dashboard, origin);
  assert.equal(investigation.chart.family, "groupedColumn");
  assert.doesNotMatch(JSON.stringify(copy.content), /https?:|sourceLink|Bearer |"token"|"rowId"|"amount"|"observations"/i);
  return added[0];
}

async function owned(page, origin, headers) {
  const res = await page.request.get(origin + sync + "/owned", { headers, maxRedirects: 0 });
  assert.equal(res.status(), 200);
  return (await res.json()).owned;
}

function track(page, origin) {
  const bodies = [];
  const writes = [];
  page.on("request", req => {
    const url = new URL(req.url());
    if (url.origin === origin && url.pathname === sync && req.method() === "POST") writes.push(req);
  });
  page.on("response", res => {
    const url = new URL(res.url());
    if (url.origin === origin && res.ok() && [
      "/data/api/v1/economy/fred_series", "/modeling/v1/monitor/v1/evaluate",
    ].includes(url.pathname)) bodies.push(res.json().catch(() => ({})));
  });
  return { bodies, writes };
}

async function dismissChangelog(page) {
  const title = page.getByText("Changelog", { exact: true }).filter({ visible: true });
  if (await title.count()) {
    await page.keyboard.press("Escape");
    await expect(title).toHaveCount(0);
  }
}

async function inspect(page, dialog, observed, stage) {
  stage("column chart and filter");
  await button(dialog, "Grouped Column").click();
  await expect(button(dialog, "Grouped Column. Selected")).toBeVisible();
  const cell = dialog.locator('.ag-row[row-id] [col-id="period"]').first();
  const period = await cell.innerText();
  const id = await cell.evaluate(node => node.closest("[row-id]").getAttribute("row-id"));
  await button(dialog, "Filter Period").click();
  await page.getByLabel("Filter Value", { exact: true }).first().fill(period);
  await expect(dialog.getByText(/^1 included .* [1-9]\d* excluded/).first()).toBeVisible();
  await cell.click();
  stage("checked observation");
  const record = dialog.locator(".explore-record").first();
  await expect(record.getByText(id, { exact: true })).toBeVisible();
  const amount = await record.locator("b").first().innerText();
  const revision = await record.locator("dd").last().innerText();
  checkedObservation(await Promise.all(observed.bodies), { id, period, amount, revision });
  await record.getByText("Checked observation", { exact: true }).click();
  await expect(record.locator("details")).toContainText(amount);
  await expect(record.locator("details")).toContainText(revision);
  return { id, period };
}

async function follow(page, id, stage) {
  const current = page.locator("dialog[open]").last();
  for (const name of ["Research widgets", "Preview Dated evidence", "Open widget"]) {
    stage(name);
    await button(current, name).click();
  }
  stage("dated evidence row");
  await expect(current.getByRole("rowheader", { name: id, exact: true })).toBeVisible({ timeout: 30000 });
  stage("return from evidence");
  await button(current, "Back").click();
  await expect(button(current, "Grouped Column. Selected")).toBeVisible();
}

async function open(page, origin, before, entry) {
  const fred = entry === "FRED";
  const name = fred ? "FRED" : "Market Monitor";
  const item = Object.values(before).find(i => i.content?.data?.name === name);
  assert.ok(item?.creator && item.is_shared === false);
  const widgetId = fred ? "economy_fred_series_fred_obb" : "qopenbb_market_monitor";
  const widget = item.content.data.widgets.find(w => w.widgetId === widgetId);
  const path = "/app/" + item.content.index + "?tab=" + encodeURIComponent(widget.innerTab);
  await page.goto(origin + path);
  if (fred) await page.locator(".ag-center-cols-container .ag-row").first().waitFor({ timeout: 60000 });
  else await activate(page, "macro", false);
  await dismissChangelog(page);
  const panel = entry === "history" ? '[data-area="history"]' : ".monitor-row";
  const trigger = await checkEntry(fred ? page : page.locator(panel));
  await expect(trigger).toBeEnabled({ timeout: 30000 });
  return { trigger, dashboard: item.content.index };
}

async function investigate(origin, entry, stage) {
  return withSession(origin, viewport, async (page, chromium, headers) => {
    const before = await owned(page, origin, headers);
    const observed = track(page, origin);
    const { trigger, dashboard } = await open(page, origin, before, entry);
    stage("open editor");
    await trigger.click();
    const dialog = page.locator("dialog.qopenbb-explore[open]");
    await dialog.waitFor({ timeout: 30000 });
    const row = await inspect(page, dialog, observed, stage);
    stage("dated evidence");
    await follow(page, row.id, stage);
    stage("implicit dashboard write");
    assert.equal(observed.writes.length, 0);
    let copy;
    if (entry === "FRED") {
      stage("explicit save");
      const reply = page.waitForResponse(r => r.url() === origin + sync && r.request().method() === "POST");
      await button(dialog, "Save as personal copy").click();
      assert.equal((await reply).status(), 200);
      copy = savedCopy(before, await owned(page, origin, headers), dashboard);
      assert.deepEqual(Object.keys(observed.writes[0].postDataJSON().items), [copy]);
    }
    stage("restore origin");
    await button(dialog, "Return").click();
    await expect(dialog).toHaveCount(0);
    await expect(trigger).toBeVisible();
    assert.equal(new URL(page.url()).pathname, "/app/" + dashboard);
    assert.equal(observed.writes.length, copy ? 1 : 0);
    return { copy, receipt: { entry, chromium, ...row, implicitWrites: 0, explicitWrites: Number(!!copy) } };
  });
}

async function reopen(origin, copy, period, stage) {
  return withSession(origin, viewport, async page => {
    const { writes } = track(page, origin);
    await page.goto(origin + "/app/" + copy);
    await dismissChangelog(page);
    await button(page, "Reopen investigation").click();
    stage("review coverage");
    const confirm = button(page, "Use current coverage");
    const family = button(page, "Grouped Column. Selected");
    await confirm.or(family).first().waitFor({ timeout: 60000 });
    const changed = await confirm.isVisible();
    if (changed) await confirm.click();
    await expect(family).toBeVisible();
    await expect(page.getByText(/^1 included .* [1-9]\d* excluded/).first()).toBeVisible();
    await expect(page.locator('dialog .ag-row [col-id="period"]').first()).toHaveText(period);
    await button(page, "Return").click();
    stage("autosave and unload");
    await page.waitForTimeout(62000);
    await page.reload({ waitUntil: "domcontentloaded" });
    assert.equal(writes.length, 0);
    return { freshLogin: true, changedCoverageReviewed: changed, autosaveAndUnload: true, implicitWrites: 0 };
  });
}

export async function verify(selected, save) {
  let phase = "disposable target";
  let entry;
  const stage = value => { phase = value; };
  try {
    assert.equal(save, "--save-personal");
    const origin = targetOrigin(selected, process.env.PUBLIC_URL);
    const paths = [];
    let reopenReceipt;
    for (entry of ["history", "watchlist", "FRED"]) {
      stage("load source");
      const { copy, receipt } = await investigate(origin, entry, stage);
      paths.push(receipt);
      if (copy) {
        stage("fresh login");
        reopenReceipt = await reopen(origin, copy, receipt.period, stage);
      }
    }
    assert.ok(reopenReceipt);
    assert.equal(paths[0].id, paths[1].id);
    return { viewport, paths, reopen: reopenReceipt };
  } catch {
    return { failed: phase, entry };
  }
}

if (import.meta.main) {
  const receipt = await verify(process.argv[2], process.argv[3]);
  if (receipt.failed) process.exitCode = 1;
  console.log(JSON.stringify(receipt));
}
