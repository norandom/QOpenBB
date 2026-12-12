import assert from "node:assert/strict";
import { expect } from "@playwright/test";
import { tabs, verifyCopy } from "./compact-copy.mjs";
import { activate, settled } from "./monitor-page.mjs";
import { targetOrigin } from "./preflight.mjs";

const sync = "/api/pro/dash/sync";
const validate = "/api/pro/dash/validate-and-sync";
const reads = new Set([validate, sync, sync + "/owned", sync + "/shared"]);

export function projectReader(response, row) {
  assert.ok(row.creator === true && row.is_shared === false);
  const { index, parentId, data } = row.content;
  assert.ok(index && parentId && data.template === "market-monitor");
  const projected = structuredClone(response);
  if (projected.owned) {
    const parent = projected.owned[parentId].content;
    assert.ok(parent.children.includes(index) && projected.owned[index]?.creator);
    parent.children = parent.children.filter(child => child !== index);
    delete projected.owned[index];
  }
  if (projected.shared) {
    assert.ok(!projected.shared[index] && !projected.entity_shared?.[index]);
    projected.shared[index] = { ...row, creator: false, is_shared: true };
  }
  return projected;
}

// Only dashboard membership is synthetic. The application still receives its
// authenticated shell, real widgets and the original saved monitor storage.
export function readerRoutes(origin, row) {
  const guard = { writes: 0, loads: 0, failed: false, preferences: 0, handle };
  async function handle(route) {
    try {
      const request = route.request();
      const url = new URL(request.url());
      const method = request.method();
      assert.equal(url.origin, origin);
      if (method === "GET" && reads.has(url.pathname)) {
        const response = await route.fetch({ maxRedirects: 0 });
        assert.equal(response.status(), 200);
        const json = projectReader(await response.json(), row);
        if (url.pathname === validate) {
          assert.ok(json.shared[row.content.index] && !json.owned[row.content.index]);
          guard.loads++;
        }
        return await route.fulfill({ response, json });
      }
      if (["GET", "HEAD", "OPTIONS"].includes(method) ||
          (method === "POST" && url.pathname === "/modeling/v1/monitor/v1/evaluate")) {
        return await route.fallback();
      }
      // Workspace posts the current route as a display preference after navigation.
      if (method === "POST" && url.pathname === "/api/pro/display-settings") {
        guard.preferences++;
        return await route.fulfill({ json: { success: true } });
      }
      guard.writes++;
      await route.abort();
    } catch {
      guard.failed = true;
      await route.abort().catch(() => {});
    }
  }
  return guard;
}

function trace(phase) {
  if (process.env.MM2_DEBUG === "1") console.error("MM2 reader " + phase);
}

async function readerPage(page, expected, guard, reload, origin) {
  const before = guard.loads;
  if (reload) await page.reload();
  else await page.goto(new URL("/app/" + expected.index, origin).href);
  await expect.poll(() => guard.loads, { timeout: 30000 }).toBeGreaterThan(before);
  trace("membership delivered");
  const root = await activate(page, "commodities", false);
  assert.equal(new URL(page.url()).pathname, "/app/" + expected.index);
  const sharedItem = page.locator("#shared-tabs li.obb-navigation-item-active");
  await expect(sharedItem.getByText(expected.data.name, { exact: true })).toHaveCount(1);
  await expect(page.getByRole("tree").getByText(expected.data.name, { exact: true })).toHaveCount(0);
  const add = page.getByTestId("dashboard-toolbar-add-widget-button");
  if (await add.count()) await expect(add).toBeDisabled();
  await expect(page.locator(".monitor-content [data-widget-id]")).toHaveAttribute(
    "data-widget-id", tabs(expected)[2].id);
  return root;
}

const selected = root => root.locator('.monitor-row[aria-current="true"] [data-row]');

async function editReader(page, expected, guard, origin) {
  const root = await readerPage(page, expected, guard, false, origin);
  const view = tabs(expected)[2].storage.monitor.view;
  await expect(selected(root)).toHaveAttribute("data-row", view.selected);
  trace("change selection");
  const alternate = view.active.find(id => id !== view.selected && id !== view.comparison);
  assert.ok(alternate);
  await root.locator("[data-row]").nth(view.active.indexOf(alternate)).click();
  await settled(root);
  await expect(selected(root)).toHaveAttribute("data-row", alternate);
  trace("switch tabs");
  await activate(page, "macro");
  await activate(page, "commodities");
  await expect(selected(root)).toHaveAttribute("data-row", alternate);
  trace("save");
  const save = page.evaluate(() => new Promise(resolve => {
    const timer = setTimeout(() => resolve(false), 5000);
    window.addEventListener("saveWidgets", () => {
      clearTimeout(timer);
      resolve(true);
    }, { once: true });
  }));
  const [dispatched] = await Promise.all([save, page.keyboard.press("Control+Shift+s")]);
  assert.ok(dispatched);
  await page.waitForLoadState("networkidle", { timeout: 90000 });
  await expect(selected(root)).toHaveAttribute("data-row", alternate);
  trace("reload");
  const restored = await readerPage(page, expected, guard, true, origin);
  await expect(selected(restored)).toHaveAttribute("data-row", view.selected);
}

export async function shared(page, origin, headers, expected) {
  targetOrigin(origin, process.env.PUBLIC_URL);
  assert.equal(new URL(page.url()).origin, origin);
  assert.match(expected.index, /^[a-f0-9-]{36}$/);
  trace("initial restore");
  const dialog = page.getByRole("dialog").filter({ hasText: "Changelog" });
  await page.addLocatorHandler(dialog, () =>
    dialog.getByRole("button", { name: "Close", exact: true }).click());
  await page.waitForLoadState("networkidle", { timeout: 90000 });
  const previous = page.locator(".monitor-surface");
  if (await previous.count()) await settled(previous);
  const response = await page.request.get(origin + sync + "/owned", { headers, maxRedirects: 0 });
  assert.equal(response.status(), 200);
  const row = (await response.json()).owned[expected.index];
  verifyCopy(expected, row.content);
  // Finish the owner page unload before installing the reader write guard.
  await page.goto("about:blank");
  const guard = readerRoutes(origin, row);
  await page.route(url => url.origin === origin, guard.handle);
  trace("open");
  try {
    await editReader(page, expected, guard, origin);
    await page.waitForLoadState("networkidle", { timeout: 90000 });
    assert.equal(guard.writes, 0);
    assert.equal(guard.failed, false);
    return { membership: "browser fixture", loads: guard.loads, dashboardWrites: guard.writes,
      suppressedPreferences: guard.preferences, selection: "temporary across tabs, reset on reload" };
  } finally {
    trace("loads " + guard.loads + " blocked writes " + guard.writes + " failed " + guard.failed);
  }
}
