import assert from "node:assert/strict";
import test from "node:test";
import { scenario, verifyCopy } from "./compact-copy.mjs";

function seed() {
  const widgets = ["macro", "equities", "commodities"].map(role => {
    const members = [1, 2, 3, 4].map(n => role + n);
    const view = { members, active: members, selected: members[0], filters: [],
      comparison: null, currency_mode: "same_currency", scroll_anchor: null };
    return { id: role, innerTab: role, storage: { monitor: { role, view } } };
  });
  const window = { start: "2026-09-01", end: "2026-11-29", cutoff: "2026-11-29T13:40:00Z", zone: "UTC" };
  Object.assign(widgets[0].storage.monitor, { window, active_role: "macro" });
  const gridLayout = Object.fromEntries(widgets.map(w => [w.innerTab, [{ i: w.id }, { i: "nav" }]]));
  widgets.push({ id: "nav", widgetId: "navigation_bar" });
  return { index: "original", data: { widgets, gridLayout, currentTab: "macro" } };
}

test("legacy copy and expected edits stay independent of the installed seed", () => {
  const initial = seed();
  const { legacy, expected } = scenario(initial);
  assert.deepEqual(initial, seed());
  assert.notEqual(legacy.index, initial.index);
  assert.equal(legacy.data.widgets[1].storage.monitor.view.currency_mode, undefined);
  const views = expected.data.widgets.slice(0, 3).map(w => w.storage.monitor.view);
  assert.equal(views[1].currency_mode, "local_returns");
  assert.equal(new Set(views.map(v => v.selected)).size, 3);
  assert.equal(new Set(views.map(v => v.desktop.left_percent)).size, 3);
  assert.ok(views.every(v => v.selected !== v.members[0] && v.filters.length && v.scroll_anchor));
  assert.equal(expected.data.currentTab, "commodities");
  verifyCopy(expected, structuredClone(expected));
});

test("rejects state drift even if the selection still renders", () => {
  const { expected } = scenario(seed());
  for (const field of ["members", "active", "selected", "comparison", "filters", "scale",
    "currency_mode", "horizon", "scroll_anchor", "desktop"]) {
    const copy = structuredClone(expected);
    delete copy.data.widgets[1].storage.monitor.view[field];
    assert.throws(() => verifyCopy(expected, copy), undefined, field);
  }
  for (const change of [
    d => d.widgets[0].storage.monitor.window.start = "2020-01-01",
    d => d.widgets[0].storage.monitor.active_role = "macro",
    d => d.currentTab = "equities",
    d => d.gridLayout.equities = d.gridLayout.macro,
    d => d.widgets[1].storage.monitor.view.members.reverse(),
  ]) {
    const copy = structuredClone(expected);
    change(copy.data);
    assert.throws(() => verifyCopy(expected, copy));
  }
});

test("the CLI rejects a private target without printing its value", async () => {
  const { spawnSync } = await import("node:child_process");
  const { fileURLToPath } = await import("node:url");
  const command = fileURLToPath(new URL("./compact.mjs", import.meta.url));
  const privateTarget = "http://127.0.0.1:23003/?example=synthetic-secret";
  const result = spawnSync(process.execPath, [command, privateTarget], {
    env: { PUBLIC_URL: privateTarget }, encoding: "utf8", timeout: 10000,
  });
  assert.equal(result.status, 1);
  assert.equal(result.stdout, "");
  assert.equal(result.stderr.trim(), "MM2 failed during target");
});
