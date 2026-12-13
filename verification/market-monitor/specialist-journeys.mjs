import assert from "node:assert/strict";
import { expect } from "@playwright/test";
import { gridRowId } from "./native-journeys.mjs";
import { savedCopy } from "./investigation.mjs";

const apps = {
  annual: ["Annual Review", "issuer_annual_review"],
  peer: ["Company Research", "company_research"],
  events: ["Events and Documents", "events_documents_story"],
};
const sync = "/api/pro/dash/sync";
const button = (root, name) => root.getByRole("button", { name, exact: true }).first();
const cells = dialog => dialog.locator('.ag-row[row-id] [col-id="period"]');

function annualMatch(body, record, id) {
  const reviews = JSON.parse(body.payload ?? "{}").reviews ?? [];
  const [issuer, symbol, dataset, field, period, revision] = id;
  const report = dataset === "annual report";
  if (!report && dataset !== "frozen annual statement") return false;
  return reviews.some(r => r.digest === revision && r.issuer === issuer && r.symbol === symbol &&
    revision === record.revision && symbol === record.symbol && period === record.period && field === record.field &&
    r.lines.some(line => {
      const p = line.points[r.periodEnds.indexOf(period)];
      return p && (report ? line.id : p.field) === field &&
        String(report ? p.report : p.provider) === record.amount;
    }));
}

export function checkOriginal(app, bodies, record) {
  const id = JSON.parse(record.id);
  assert.ok(bodies.some(body => {
    if (app === "annual") return annualMatch(body, record, id);
    const meta = body.extra?.results_metadata?.__qopenbb_financial__;
    if (!meta) return false;
    if (app === "peer") {
      const [listing, dataset, field, period, index] = id;
      const row = body.results?.[index];
      return listing[0] === record.symbol && field === record.field && period === record.period &&
        dataset === meta.dataset && meta.retrieved_at === record.revision &&
        row?.symbol === record.symbol && row.period_ending === period && String(row[field]) === record.amount;
    }
    const [release, field] = id;
    const [symbol, period, revision, index] = JSON.parse(release);
    const [dataset, retrieved, start, end] = JSON.parse(revision);
    const row = body.results?.[index];
    return symbol === record.symbol && field === record.field && period === record.period &&
      revision === record.revision && dataset === "fmp_calendar_earnings" &&
      meta.dataset === "equity/calendar/earnings" && retrieved === meta.retrieved_at &&
      start === meta.effective_query?.start_date && end === meta.effective_query?.end_date &&
      row?.symbol === symbol && row.report_date === period && String(row[field]) === record.amount &&
      (!field.endsWith("_consensus") || (Date.parse(row.estimate_vintage) < Date.parse(row.published_at) &&
        Date.parse(row.published_at) <= Date.parse(retrieved)));
  }), "inspected row does not match opening source receipt");
}

function capture(page, origin) {
  const bodies = [];
  const writes = [];
  page.on("response", res => {
    const url = new URL(res.url());
    if (url.origin === origin && res.ok() && /review-|annual-|\/(metrics|ratios|calendar\/earnings)$/.test(url.pathname))
      bodies.push(res.text().then(text => JSON.parse(text, (key, value, context) =>
        typeof value === "number" && /^(eps|revenue)_(actual|consensus)$/.test(key) ? context.source : value)).catch(() => ({})));
  });
  page.on("request", req => {
    if (req.url() === origin + sync && req.method() === "POST") writes.push(req);
  });
  return { bodies, writes };
}

async function evidence(dialog, observed, app) {
  const records = [];
  const periods = cells(dialog);
  await periods.first().waitFor();
  const viewport = dialog.getByRole("region", { name: "Chart viewport", exact: true });
  await expect(viewport.locator("canvas").first()).toBeVisible();
  const plot = viewport.getByRole("application", { name: /^Chart observations:/ });
  await plot.focus();
  const inspector = dialog.locator(".explore-record");
  await expect(inspector).toHaveCount(0);
  await plot.press("Enter");
  await expect(inspector.first()).toBeVisible();
  const markedId = await inspector.first().locator("dd").nth(4).innerText();
  for (const cell of await periods.all()) {
    const id = gridRowId(await cell.evaluate(n => n.closest("[row-id]").getAttribute("row-id")));
    await cell.click();
    const record = dialog.locator(".explore-record").filter({ has: dialog.page().getByText(id, { exact: true }) }).first();
    await expect(record).toBeVisible();
    const [symbol, field] = (await record.locator("strong").innerText()).split(" · ");
    const row = { id, symbol, field, period: await cell.innerText(), amount: await record.locator("b").innerText(),
      revision: await record.locator("dd").last().innerText() };
    checkOriginal(app, await Promise.all(observed.bodies), row);
    records.push(row);
  }
  assert.ok(records.some(row => row.id === markedId), "first rendered mark must open a selected source row");
  return records;
}

async function plotted(dialog, rows) {
  const sources = dialog.getByRole("region", { name: "Series sources" }).locator("summary");
  await expect(sources).toHaveCount(rows.length);
  const expected = rows.map(r => [r.symbol + " · " + r.field, r.period]).sort();
  const actual = await sources.evaluateAll(nodes => nodes.map(n =>
    [n.querySelector("strong").textContent, n.querySelector("span:last-child").textContent]));
  assert.deepEqual(actual.sort(), expected);
  const viewport = dialog.getByRole("region", { name: "Chart viewport", exact: true });
  await expect(viewport.locator("canvas").first()).toBeVisible();
  const plot = viewport.getByRole("application", { name: /^Chart observations:/ });
  await plot.focus();
  // Each selected specialist series has one observation at the chosen date.
  await plot.press("ArrowUp");
  const ids = [];
  for (let i = 0; i < rows.length; i++) {
    if (i) await plot.press("ArrowDown");
    const label = await plot.getAttribute("aria-label");
    const row = rows.find(r => label.includes(r.period) && label.includes(r.field) &&
      label.includes(r.symbol) && label.endsWith(", " + r.amount));
    assert.ok(row, "rendered mark must identify its checked date, field, issuer and amount");
    await plot.press("Enter");
    await expect(dialog.locator(".explore-record dd").nth(4)).toHaveText(row.id);
    ids.push(row.id);
  }
  assert.deepEqual(ids.sort(), rows.map(r => r.id).sort());
  return dialog.locator(".explore-record dd").nth(4).innerText();
}

async function follow(page, dialog, rows) {
  const selected = await plotted(dialog, rows);
  const current = page.locator("dialog[open]").last();
  for (const label of ["Research widgets", "Preview Dated evidence", "Open widget"]) await button(current, label).click();
  await expect(current.getByRole("rowheader", { name: selected, exact: true })).toBeVisible({ timeout: 30000 });
  await button(current, "Back").click();
  await expect(cells(dialog)).toHaveCount(rows.length);
  const after = await cells(dialog).evaluateAll(nodes => nodes.map(n => n.closest("[row-id]").getAttribute("row-id")));
  assert.deepEqual(after.map(gridRowId).sort(), rows.map(r => r.id).sort());
  await expect(dialog.locator(".explore-record dd").nth(4)).toHaveText(selected);
}

async function visit(page, item, widget, origin) {
  await page.goto(origin + "/app/" + item.content.index + "?tab=" + encodeURIComponent(widget.innerTab));
  const first = page.locator("#workarea [data-widget-id]").first();
  await first.waitFor({ timeout: 60000 });
  if (widget.widgetId === apps.peer[1]) {
    // Let the initial listing lookups settle before virtualization unmounts those widgets.
    await page.waitForTimeout(18000);
    await page.waitForLoadState("networkidle", { timeout: 60000 });
    await first.evaluate(n => {
      for (let el = n.parentElement; el; el = el.parentElement)
        if (el.scrollHeight > el.clientHeight && ["auto", "scroll"].includes(getComputedStyle(el).overflowY))
          el.scrollTop = el.scrollHeight;
    });
  }
  const host = page.locator('[data-widget-id="' + widget.id + '"]');
  await host.waitFor({ timeout: 45000 });
  if (await page.getByText("Changelog", { exact: true }).filter({ visible: true }).count()) await page.keyboard.press("Escape");
  return host;
}

async function edit(page, trigger) {
  await trigger.click({ timeout: 60000 });
  const dialog = page.locator("dialog.qopenbb-explore[open]");
  await cells(dialog).first().waitFor({ timeout: 60000 });
  return dialog;
}

async function restore(dialog, trigger, url) {
  await button(dialog, "Return").click();
  await expect(dialog).toHaveCount(0);
  await expect(trigger).toBeFocused();
  assert.equal(trigger.page().url(), url);
}

function summary(rows) {
  return { count: rows.length, periods: [...new Set(rows.map(r => r.period))],
    fields: [...new Set(rows.map(r => r.field))], symbols: [...new Set(rows.map(r => r.symbol))] };
}

async function annual(page, host, get, before, observed, origin, parent, rememberCopy) {
  const pair = host.locator(".sap-review .pair");
  const fiscal = button(pair, "FY2023");
  await fiscal.click({ timeout: 60000 });
  await expect(fiscal).toHaveAttribute("aria-pressed", "true");
  const trigger = button(pair, "Explore");
  const url = page.url();
  const dialog = await edit(page, trigger);
  const originalCount = await cells(dialog).count();
  const selectedFamily = button(dialog, "Grouped Column. Selected");
  if (!(await selectedFamily.isVisible())) await button(dialog, "Grouped Column").click();
  await expect(selectedFamily).toBeVisible();
  const date = (await cells(dialog).allTextContents()).find(s => s.startsWith("2023-"));
  assert.ok(date);
  await button(dialog, "Filter Period").click();
  await page.getByLabel("Filter Value", { exact: true }).first().fill(date);
  await expect(cells(dialog)).toHaveCount(2);
  const rows = await evidence(dialog, observed, "annual");
  assert.ok(originalCount > rows.length && rows.every(r => r.period === date));
  await follow(page, dialog, rows);
  assert.equal(observed.writes.length, 0);
  const reply = page.waitForResponse(r => r.url() === origin + sync && r.request().method() === "POST");
  await button(dialog, "Save as personal copy").click();
  assert.equal((await reply).status(), 200);
  const copy = savedCopy(before, (await get(sync + "/owned")).owned, parent);
  assert.deepEqual(Object.keys(observed.writes[0].postDataJSON().items), [copy]);
  if (rememberCopy) await rememberCopy(copy);
  await restore(dialog, trigger, url);
  await expect(fiscal).toHaveAttribute("aria-pressed", "true");
  assert.equal(observed.writes.length, 1);
  return { originalCount, selected: summary(rows), renderedMarks: rows.length, researchReturned: true, explicitWrites: 1, parentWrites: 0 };
}

async function choosePeers(host) {
  const control = host.getByLabel("Find candidate peers");
  for (const [query, symbol] of [["Meta Platforms", "META"], ["Alphabet", "GOOGL"]]) {
    if (await host.getByLabel("Remove " + symbol, { exact: true }).count()) continue;
    await control.fill(query, { timeout: 60000 });
    await host.getByRole("button", { name: new RegExp("Add .*\\(" + symbol + "\\)") }).first().click({ timeout: 45000 });
    await host.getByLabel("Remove " + symbol, { exact: true }).waitFor();
  }
}

async function peer(page, host, observed) {
  await choosePeers(host);
  const region = host.getByRole("region", { name: "Peer comparison" });
  const trigger = button(region, "Explore");
  await trigger.waitFor({ timeout: 90000 });
  const measure = region.getByLabel("Comparison measure");
  const date = region.getByLabel("Comparison date");
  await measure.selectOption("gross_profit_margin");
  await date.selectOption("2024-12-31");
  const url = page.url();
  const first = await edit(page, trigger);
  const opening = await evidence(first, observed, "peer");
  assert.deepEqual(opening.map(r => r.symbol).sort(), ["GOOGL", "META"]);
  await restore(first, trigger, url);
  await region.getByRole("checkbox", { name: "Compare META" }).uncheck();
  const dialog = await edit(page, trigger);
  const rows = await evidence(dialog, observed, "peer");
  assert.deepEqual(rows.map(r => [r.symbol, r.period, r.field]), [["GOOGL", "2024-12-31", "gross_profit_margin"]]);
  await follow(page, dialog, rows);
  await restore(dialog, trigger, url);
  await expect(region.getByRole("checkbox", { name: "Compare META" })).not.toBeChecked();
  assert.equal(await date.inputValue(), "2024-12-31");
  assert.equal(await measure.inputValue(), "gross_profit_margin");
  return { originalCount: opening.length, selected: summary(rows), renderedMarks: rows.length, researchReturned: true };
}

async function events(page, host, observed) {
  const releases = host.locator(".events-review-release");
  const url = page.url();
  const first = releases.first();
  const eps = button(first, "Explore");
  const opening = await edit(page, eps);
  const previous = await evidence(opening, observed, "events");
  await restore(opening, eps, url);
  const other = first.locator(".events-review-measures > div").nth(1);
  const trigger = button(other, "Explore");
  const dialog = await edit(page, trigger);
  const rows = await evidence(dialog, observed, "events");
  assert.ok(previous.every(r => r.field.startsWith("eps_")) && rows.every(r => r.field.startsWith("revenue_")));
  await follow(page, dialog, rows);
  await restore(dialog, trigger, url);
  return { opening: summary(previous), selected: summary(rows), renderedMarks: rows.length, researchReturned: true };
}

async function reopen(page, items, origin, observed, copyIndex) {
  const matches = Object.values(items).filter(i => i.content?.data?.widgets?.some(w =>
    w.storage?.investigation?.source?.widget === apps.annual[1] && w.widgetId === "qopenbb_personal_investigation"));
  const selected = copyIndex ? matches.filter(i => i.content.index === copyIndex) : matches;
  assert.equal(selected.length, 1, "supply the paired annual copy index when multiple copies exist");
  await page.goto(origin + "/app/" + selected[0].content.index);
  await button(page, "Reopen investigation").click({ timeout: 60000 });
  const confirm = button(page, "Use current coverage");
  const family = button(page, "Grouped Column. Selected");
  await confirm.or(family).first().waitFor({ timeout: 60000 });
  if (await confirm.isVisible()) await confirm.click();
  await expect(family).toBeVisible();
  const dialog = page.locator("dialog.qopenbb-explore[open]");
  await expect(cells(dialog)).toHaveCount(2);
  const rows = await evidence(dialog, observed, "annual");
  assert.ok(rows.every(r => r.period.startsWith("2023-")));
  await button(dialog, "Return").click();
  return { freshSession: true, selected: summary(rows) };
}

export default async function trial(page, get, { PUBLIC_URL, copyIndex, rememberCopy }) {
  const app = process.env.APP;
  const before = (await get(sync + "/owned")).owned;
  const observed = capture(page, PUBLIC_URL);
  let result;
  if (app === "reopen") result = await reopen(page, before, PUBLIC_URL, observed, copyIndex);
  else {
    assert.ok(Object.hasOwn(apps, app), "select annual, peer, events, or reopen");
    const [name, kind] = apps[app];
    const item = Object.values(before).find(i => i.content?.data?.name === name);
    const widget = item.content.data.widgets.find(w => w.widgetId === kind);
    const host = await visit(page, item, widget, PUBLIC_URL);
    if (app === "annual") return annual(page, host, get, before, observed, PUBLIC_URL, item.content.index, rememberCopy);
    result = await (app === "peer" ? peer : events)(page, host, observed);
  }
  assert.equal(observed.writes.length, 0, "implicit dashboard writes");
  const after = (await get(sync + "/owned")).owned;
  for (const id of Object.keys(before)) assert.deepEqual(after[id]?.content, before[id].content);
  return { ...result, parentWrites: 0 };
}
