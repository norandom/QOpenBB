import assert from "node:assert/strict";
import { expect } from "@playwright/test";
import { scenario, tabs, verifyCopy } from "./compact-copy.mjs";
import { settled } from "./monitor-page.mjs";
import { appearance, changeWindow, desktopTab, editTab } from "./compact-ui.mjs";
import { withSession } from "./session.mjs";
import { targetOrigin } from "./preflight.mjs";

const desktop = { width: 1920, height: 920 };
const compact = { width: 480, height: 840 };
const sync = "/api/pro/dash/sync";
let phase = "target";

async function owned(page, origin, headers) {
  const response = await page.request.get(origin + sync + "/owned", { headers, maxRedirects: 0 });
  assert.equal(response.status(), 200);
  return (await response.json()).owned;
}

function personal(row) {
  assert.equal(row.creator, true);
  assert.equal(row.is_shared, false);
  return row.content;
}

async function setup(page, origin, headers) {
  const items = await owned(page, origin, headers);
  const seeds = Object.values(items).filter(({ content }) =>
    content.data?.name === "Market Monitor" && content.data.template === "market-monitor");
  assert.equal(seeds.length, 1);
  const { legacy, expected } = scenario(personal(seeds[0]));
  const root = legacy.parentId;
  const folder = items[root].content;
  assert.ok(folder.isRoot && !items[legacy.index]);
  const updates = {
    [legacy.index]: legacy,
    [root]: { ...folder, children: [...folder.children, legacy.index] },
  };
  const response = await page.request.post(origin + sync, {
    headers, maxRedirects: 0, data: { items: updates },
  });
  assert.equal(response.status(), 200);
  return { legacy, expected };
}

async function open(page, origin, copy) {
  const dialog = page.getByRole("dialog").filter({ hasText: "Changelog" });
  await page.addLocatorHandler(dialog, () =>
    dialog.getByRole("button", { name: "Close", exact: true }).click());
  // Allow the automatic dashboard restore to finish before following a different copy.
  await page.waitForLoadState("networkidle", { timeout: 90000 });
  const restored = page.locator(".monitor-surface");
  if (await restored.count()) await settled(restored);
  await page.goto(origin + "/app/" + copy.index);
  await page.locator(".monitor-grid").waitFor();
  assert.equal(await page.evaluate(() => innerWidth), page.viewportSize().width);
}

async function save(page, origin, headers, legacy, expected) {
  verifyCopy(legacy, personal((await owned(page, origin, headers))[legacy.index]));
  const previous = page.locator(".monitor-surface");
  await page.locator("#workarea [data-widget-id]").first().waitFor({ state: "attached" });
  if (await previous.count()) await settled(previous);
  await page.setViewportSize(compact);
  await open(page, origin, legacy);
  for (const [i, widget] of tabs(expected).entries()) {
    phase = "compact " + ["macro", "equities", "commodities"][i];
    await editTab(page, widget, i === 0);
  }
  phase = "shared window";
  await changeWindow(page, tabs(expected)[0].storage.monitor.window);
  phase = "compact save";
  await page.keyboard.press("Control+Shift+s");
  await expect(async () => {
    const row = (await owned(page, origin, headers))[expected.index];
    verifyCopy(expected, personal(row));
  }).toPass({ timeout: 15000 });
}

// Serve a changed bundled default on this browser only. The disposable
// Workspace must still return the original personal preferences and ownership.
async function upgradedCatalog(page, origin) {
  let served = false;
  async function upgrade(route) {
    const response = await route.fetch({ maxRedirects: 0 });
    if (response.status() !== 200) return route.fulfill({ response });
    const apps = await response.json();
    const app = apps.find(a => a.template === "market-monitor");
    if (app) {
      for (const tab of Object.values(app.tabs)) {
        const view = tab.layout[0].state.storage.monitor.view;
        view.desktop.left_percent = 50;
        view.selected = view.members.at(-1);
      }
      served = true;
    }
    await route.fulfill({ response, json: apps });
  }
  await page.route(url => url.origin === origin && url.pathname === "/data/apps.json",
    route => upgrade(route).catch(() => route.abort().catch(() => {})));
  return () => served;
}

async function reopen(page, origin, headers, expected) {
  const read = async () => personal((await owned(page, origin, headers))[expected.index]);
  verifyCopy(expected, await read());
  const served = await upgradedCatalog(page, origin);
  await open(page, origin, expected);
  phase = "desktop active role";
  const geometry = [await desktopTab(page, expected, 2, false)];
  phase = "desktop macro";
  geometry.push(await desktopTab(page, expected, 0, true));
  phase = "theme and zoom";
  const display = await appearance(page);
  phase = "desktop equities";
  geometry.push(await desktopTab(page, expected, 1, true));
  phase = "back";
  await page.goBack();
  assert.deepEqual(await desktopTab(page, expected, 0, false), geometry[1]);
  phase = "forward";
  await page.goForward();
  assert.deepEqual(await desktopTab(page, expected, 1, false), geometry[2]);
  phase = "sidebar";
  await desktopTab(page, expected, 2, true);
  const tree = page.getByRole("tree").first();
  await tree.getByText("Market Monitor", { exact: true }).click();
  await settled(page.locator(".monitor-surface"));
  await page.waitForURL(url => url.pathname !== "/app/" + expected.index);
  await tree.getByText(expected.data.name, { exact: true }).click();
  await page.waitForURL(url => url.pathname === "/app/" + expected.index);
  assert.deepEqual(await desktopTab(page, expected, 2, false), geometry[0]);
  phase = "catalog fixture";
  await expect.poll(served).toBe(true);
  verifyCopy(expected, await read());
  return { geometry, display, catalog: "browser fixture" };
}

async function journey() {
  const origin = targetOrigin(process.argv[2], process.env.PUBLIC_URL);
  phase = "disposable legacy copy";
  const { legacy, expected } = await withSession(origin, desktop,
    (page, _, headers) => setup(page, origin, headers));
  phase = "open compact";
  await withSession(origin, desktop, (page, _, headers) => save(page, origin, headers, legacy, expected));
  phase = "fresh desktop";
  const result = await withSession(origin, desktop, async (page, chromium, headers) => ({
    chromium, ...await reopen(page, origin, headers, expected),
  }));
  phase = "read-only session";
  const { shared } = await import("./compact-shared.mjs");
  const readOnly = await withSession(origin, desktop,
    (page, _, headers) => shared(page, origin, headers, expected));
  phase = "owner after read-only session";
  await withSession(origin, desktop, async (page, _, headers) => {
    verifyCopy(expected, personal((await owned(page, origin, headers))[expected.index]));
  });
  console.log(JSON.stringify({ journey: "MM2", compact, desktop, readOnly,
    window: tabs(expected)[0].storage.monitor.window, ...result,
    scroll: "saved row anchors", legacy: "unresolved EUR fixture, USD benchmark",
    providerEvidence: "open" }));
}

if (import.meta.main) {
  try {
    await journey();
  } catch {
    console.error("MM2 failed during " + phase);
    process.exitCode = 1;
  }
}
