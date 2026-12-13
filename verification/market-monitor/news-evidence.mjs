import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { expect } from "@playwright/test";
import { add, current } from "./equities-ui.mjs";
import { activate, settled } from "./monitor-page.mjs";

const day = 86400000;
const timeout = 90000;
const newsPath = "/data/api/v1/news/company";
const monitorPath = "/modeling/v1/monitor/v1/";
const rangeEnd = "2026-12-09";
const button = (root, name) => root.getByRole("button", { name, exact: true });
const newsPanel = root => root.getByRole("region", { name: "Related news" });
const isoDay = milliseconds => new Date(milliseconds).toISOString().slice(0, 10);
const digest = value => createHash("sha256").update(JSON.stringify(value)).digest("hex");

function dateInZone(date, zone) {
  const values = Object.fromEntries(new Intl.DateTimeFormat("en", {
    timeZone: zone, year: "numeric", month: "2-digit", day: "2-digit",
  }).formatToParts(new Date(date)).map(({ type, value }) => [type, value]));
  return [values.year, values.month, values.day].join("-");
}

export function newsInterval({ start, end, cutoff, zone }) {
  const last = [end, dateInZone(cutoff, zone)].sort()[0];
  return { start: [start, isoDay(Date.parse(last) - 30 * day)].sort().at(-1),
    end: last, cutoff, zone };
}

function timestamp(date) {
  const [whole, fraction = "", zone = "Z"] = date.match(
    /^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?)(?:\.(\d{1,9}))?(Z|[+-]\d{2}:\d{2})?$/,
  )?.slice(1) ?? [];
  const milliseconds = Date.parse(whole + (zone || "Z"));
  return Number.isFinite(milliseconds)
    ? BigInt(milliseconds) * 1000000n + BigInt(fraction.padEnd(9, "0"))
    : null;
}

function articleLink(value) {
  if (typeof value !== "string" || !/^https?:\/\/[^/]/i.test(value) || /[\s\x00-\x1f\x7f-\x9f\\]/.test(value)) return null;
  try {
    const url = new URL(value);
    return url.username || url.password ? null : url;
  } catch {
    return null;
  }
}

function deduplicate(candidates, ids, links) {
  return candidates.sort((a, b) => a.time === b.time ? 0 : a.time < b.time ? 1 : -1)
    .filter(({ row }) => {
      const id = typeof row.id === "number" || (typeof row.id === "string" && row.id.trim()) ? row.id : null;
      const link = articleLink(row.url);
      if (link) link.hash = "";
      const duplicate = ids.has(id) || links.has(link?.href);
      if (id !== null) ids.add(id);
      if (link) links.add(link.href);
      return !duplicate;
    }).map(({ row }) => row);
}

export function publications(rows, interval) {
  const cutoff = timestamp(interval.cutoff);
  assert.ok(cutoff !== null);
  const known = [];
  const ambiguous = [];
  for (const row of rows) {
    if (typeof row.date !== "string") continue;
    const uncertain = row.date.endsWith("-00:00") || !/(Z|[+-]\d\d:\d\d)$/.test(row.date);
    const time = timestamp(row.date);
    if (time === null) continue;
    const date = uncertain ? row.date.slice(0, 10) : dateInZone(row.date, interval.zone);
    // UTC−12 gives a conservative latest instant for a civil time with no source offset.
    const latest = uncertain ? time + 43200000000000n : time;
    if (date >= interval.start && date <= interval.end && latest <= cutoff)
      (uncertain ? ambiguous : known).push({ row, time });
  }
  const ids = new Set();
  const links = new Set();
  const verified = deduplicate(known, ids, links);
  const unverified = deduplicate(ambiguous, ids, links);
  return { verified, unverified, excluded: rows.length - verified.length - unverified.length };
}

async function changeRange(page, root, origin, role, selected) {
  const start = "2026-11-01";
  await button(root, "Chart range").click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Start date").fill(start);
  await dialog.getByLabel("End date").fill(rangeEnd);
  const [response] = await Promise.all([
    page.waitForResponse(r => {
      if (r.url() !== origin + monitorPath + "evaluate" || r.request().method() !== "POST") return false;
      const req = r.request().postDataJSON();
      return req.role === role && req.window.start === start && req.window.end === rangeEnd &&
        (selected === undefined || req.selected === selected);
    }, { timeout }),
    button(dialog, "Apply custom dates").click(),
  ]);
  assert.equal(response.status(), 200);
  const snapshot = await response.json();
  assert.match(snapshot.revision, /^[a-f0-9]{64}$/);
  if (await dialog.isVisible()) await page.keyboard.press("Escape");
  await settled(root);
  return { interval: newsInterval(response.request().postDataJSON().window),
    revision: snapshot.revision };
}

async function expand(root) {
  const opener = button(newsPanel(root), "Expand related news");
  await opener.press("Enter");
  const dialog = root.page().getByRole("dialog", { name: "Related news" });
  await expect(dialog).toBeVisible();
  return { dialog, opener };
}

function isNews(url, origin, symbol) {
  const request = new URL(url);
  return request.origin === origin && request.pathname === newsPath &&
    (!symbol || request.searchParams.get("symbol") === symbol);
}

async function compareSection(dialog, label, expected, relevance) {
  const list = dialog.getByRole("region", { name: label, exact: true }).locator("li");
  await expect(list).toHaveCount(expected.length, { timeout });
  const observed = await list.evaluateAll(items => items.map(item => ({
    title: (item.querySelector("a")?.textContent ?? item.firstChild.textContent).trim(),
    detail: item.querySelector("small").textContent.replace(/\s+/g, " ").trim(),
    link: item.querySelector("a")?.href ?? null,
    rel: item.querySelector("a")?.rel ?? null,
  })));
  const match = expected.map(row => {
    const link = articleLink(row.url)?.href ?? null;
    return { title: row.title.trim(), detail: [
      row.publisher || row.source || "Publisher unavailable", row.date, relevance,
    ].join(" · ").replace(/\s+/g, " "), link, rel: link ? "noopener noreferrer" : null };
  });
  assert.equal(digest(observed), digest(match), label + " differ from the FMP response");
}

async function reconcile(dialog, response, interval, symbol, relevance) {
  assert.equal(response.status(), 200);
  const parameters = Object.fromEntries(new URL(response.url()).searchParams);
  assert.deepEqual(parameters, { provider: "fmp", symbol, start_date: interval.start,
    end_date: interval.end, page: "0", limit: "10" });
  const { results, extra } = await response.json();
  assert.ok(results.length > 0 && results.length <= 10, symbol + " live first page lacks eligible coverage");
  assert.ok(results.every(row => row.symbol === symbol));
  const metadata = extra?.results_metadata?.__qopenbb_financial__;
  assert.equal(metadata?.provider, "fmp");
  assert.equal(metadata.bounds.effective_limit, 10);
  assert.equal(metadata.bounds.returned_count, results.length);
  assert.ok(Number.isFinite(Date.parse(metadata.retrieved_at)));
  const { effective_query: effective } = metadata;
  assert.equal(effective.symbol, symbol);
  assert.equal(effective.start_date, interval.start);
  assert.equal(effective.end_date, interval.end);
  assert.equal(effective.page ?? 0, 0);
  const { verified, unverified, excluded } = publications(results, interval);
  assert.ok(verified.length + unverified.length > 0, symbol + " lacks cutoff-eligible headlines");
  const { start, end, zone, cutoff } = interval;
  await expect(dialog).toContainText("News window " + start + " – " + end + " · " + zone + " · cutoff " + cutoff);
  await expect(dialog.getByText(relevance, { exact: true })).toBeVisible();
  await compareSection(dialog, "Verified publications", verified, relevance);
  await compareSection(dialog, "Publication zone unverified", unverified, relevance);
  return { provider: "fmp", symbol, ...interval, page: 0, limit: 10, verified: verified.length,
    zoneUnverified: unverified.length, excluded, retrievedAt: metadata.retrieved_at,
    responseSha256: digest(results) };
}

async function chooseProxy(dialog, symbol, relationship) {
  const input = dialog.getByLabel("Search FMP listings");
  await input.fill(symbol);
  await input.press("Enter");
  await dialog.getByRole("button", { name: new RegExp("^" + symbol + " ·") }).click({ timeout });
  await dialog.getByLabel("Proxy relationship").fill(relationship);
}

export function calculationDigest(rows, selection) {
  assert.ok(rows.length && selection.length, "missing chart evidence");
  assert.equal(rows.filter(row => row.selected).length, 1, "missing or ambiguous inspected mark");
  for (const { instrument, observed, tooltip, cells } of rows) {
    const [plottedInstrument, plottedDate, measure, value] = tooltip.split(" · ");
    assert.ok(instrument && /^\d{4}-\d{2}-\d{2}/.test(observed));
    assert.equal(plottedInstrument, instrument);
    assert.equal(plottedDate, observed);
    assert.ok(measure && /\d/.test(value) && /\d/.test(cells[0]), "mark or source amount is missing");
    assert.equal(cells.length, 4);
  }
  return digest({ rows, selection });
}

async function financialState(root) {
  const history = root.locator('[data-area="history"] .monitor-history');
  await expect(history.locator("canvas").first()).toBeVisible();
  const rows = await root.locator('[data-area="source"] .monitor-source-row button[data-observed]')
    .evaluateAll(buttons => buttons.map(mark => ({
      instrument: mark.dataset.instrument,
      observed: mark.dataset.observed,
      tooltip: mark.getAttribute("aria-label") ?? "",
      selected: mark.getAttribute("aria-pressed") === "true",
      cells: [...mark.closest("tr").querySelectorAll("td")].map(cell => cell.textContent.trim()),
    })));
  const selection = await history.locator('div[aria-live="polite"] > :is(strong, span)').allTextContents();
  return calculationDigest(rows, selection);
}

async function company(page, root, origin) {
  const panel = newsPanel(root);
  const loading = panel.getByRole("status").filter({ hasText: "Loading related news…" });
  const initial = await current(root).innerText();
  await expect(panel).toContainText("Selected listing · " + initial, { timeout });
  await expect(loading).toHaveCount(0, { timeout });
  const listing = await add(root, origin + monitorPath + "resolve", "MSFT");
  await expect(panel).toContainText("Selected listing · MSFT", { timeout });
  await expect(loading).toHaveCount(0, { timeout });
  const [response, { interval, revision }] = await Promise.all([
    page.waitForResponse(r => isNews(r.url(), origin, "MSFT") &&
      new URL(r.url()).searchParams.get("end_date") === rangeEnd, { timeout }),
    changeRange(page, root, origin, "equities", listing.key),
  ]);
  const { dialog, opener } = await expand(root);
  const receipt = await reconcile(dialog, response, interval, "MSFT", "Selected listing · MSFT");
  await page.keyboard.press("Escape");
  await expect(opener).toBeFocused();
  return { ...receipt, rangeRevision: revision };
}

async function control(page, root, dialog, origin, status, message, delayed = false) {
  const match = url => isNews(url.href, origin, "SPY");
  let release;
  const gate = delayed && new Promise(resolve => { release = resolve; });
  let intercepts = 0;
  const handle = async route => {
    intercepts++;
    if (gate) await gate;
    await route.fulfill({ status });
  };
  await page.route(match, handle);
  const baseline = await financialState(root);
  try {
    const outcome = page.waitForResponse(r => match(new URL(r.url())) && r.status() === status, { timeout });
    await button(dialog, "Use proxy").click();
    if (delayed) {
      await expect.poll(() => intercepts).toBe(1);
      await expect(dialog).toContainText("Loading related news…");
      await expect(dialog.locator("li")).toHaveCount(0);
      assert.equal(await financialState(root), baseline, "delayed news changed calculations");
      release();
    }
    await outcome;
    await expect(dialog).toContainText(message);
    await expect(dialog.locator("li")).toHaveCount(0);
    if (delayed) await expect(button(dialog, "Retry news")).toBeVisible();
    assert.equal(await financialState(root), baseline, "news failure changed calculations");
    assert.equal(intercepts, 1);
    await button(dialog, "Remove proxy").click();
    await expect(dialog).toContainText("No related news coverage.");
  } finally {
    release?.();
    await page.unroute(match, handle);
  }
  return { status, delayed, unchangedCalculations: true, calculationSha256: baseline };
}

async function discardLateReply(page, root, dialog, origin) {
  const match = url => isNews(url.href, origin, "SPY");
  const handle = route => route.fulfill({ status: 403, body: "{}" });
  const baseline = await financialState(root);
  await page.route(match, handle);
  await page.evaluate(path => {
    const read = Response.prototype.text;
    const trial = { release: null, delivered: false, restore: () => { Response.prototype.text = read; } };
    window.reportingTrial = trial;
    Response.prototype.text = async function (...args) {
      const body = await read.apply(this, args);
      if (new URL(this.url, location.origin).pathname === path) {
        await new Promise(resolve => { trial.release = resolve; });
        trial.delivered = true;
      }
      return body;
    };
  }, newsPath);
  try {
    await button(dialog, "Use proxy").click();
    await expect.poll(() => page.evaluate(() => Boolean(window.reportingTrial.release))).toBe(true);
    await button(dialog, "Remove proxy").click();
    await expect(dialog).toContainText("No related news coverage.");
    await page.evaluate(async () => {
      window.reportingTrial.release();
      await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    });
    assert.ok(await page.evaluate(() => window.reportingTrial.delivered));
    await expect(dialog).toContainText("No related news coverage.");
    await expect(dialog.locator("li")).toHaveCount(0);
    assert.equal(await financialState(root), baseline, "late news changed calculations");
  } finally {
    await page.evaluate(() => {
      window.reportingTrial.release?.();
      window.reportingTrial.restore();
      delete window.reportingTrial;
    });
    await page.unroute(match, handle);
  }
  return { status: 403, discardedAfterProxyRemoval: true, unchangedCalculations: true,
    calculationSha256: baseline };
}

async function macro(page, root, origin, controlledFailures) {
  const { interval, revision } = await changeRange(page, root, origin, "macro");
  const { dialog, opener } = await expand(root);
  await expect(dialog).toContainText("No related news coverage.");
  await expect(dialog.locator("li")).toHaveCount(0);
  const symbol = "SPY";
  const relationship = "Broad US equities exposure";
  await chooseProxy(dialog, symbol, relationship);
  const baseline = await financialState(root);
  const [response] = await Promise.all([
    page.waitForResponse(r => isNews(r.url(), origin, symbol), { timeout }),
    button(dialog, "Use proxy").click(),
  ]);
  const live = await reconcile(dialog, response, interval, symbol, "Related listing · SPY · " + relationship);
  assert.equal(await financialState(root), baseline, "live proxy headlines changed calculations");
  await button(dialog, "Remove proxy").click();
  await expect(dialog).toContainText("No related news coverage.");
  await expect(dialog.locator("li")).toHaveCount(0);
  let controlled;
  if (controlledFailures) {
    const empty = await control(page, root, dialog, origin, 204, "No verified stories in this interval.");
    const denied = await control(page, root, dialog, origin, 403, "News access denied.");
    const delayed = await control(page, root, dialog, origin, 503, "News temporarily unavailable.", true);
    const stale = await discardLateReply(page, root, dialog, origin);
    controlled = { empty, denied, delayed, stale };
  }
  await page.keyboard.press("Escape");
  await expect(opener).toBeFocused();
  return { live: { ...live, rangeRevision: revision, calculationSha256: baseline }, controlled };
}

export default async function trial(page, get, { PUBLIC_URL, controlledFailures = false }) {
  const origin = new URL(PUBLIC_URL).origin;
  const { owned } = await get("/api/pro/dash/sync/owned");
  const item = Object.values(owned).find(i => i.content?.data?.name === "Market Monitor");
  const widget = item.content.data.widgets.find(w => w.widgetId === "qopenbb_market_monitor");
  await page.goto(origin + "/app/" + item.content.index + "?tab=" + encodeURIComponent(widget.innerTab));
  const root = await activate(page, "macro", false);
  if (await page.getByText("Changelog", { exact: true }).filter({ visible: true }).count())
    await page.keyboard.press("Escape");
  const { live, controlled } = await macro(page, root, origin, controlledFailures);
  const equities = await company(page, await activate(page, "equities"), origin);
  const { dialog } = await expand(await activate(page, "commodities"));
  await expect(dialog).toContainText("No related news coverage.");
  await expect(dialog.locator("li")).toHaveCount(0);
  await page.keyboard.press("Escape");
  return { liveCompany: equities, liveProxy: live, controlled,
    nativeTopicCoverage: { macro: "open", commodities: "open" } };
}
