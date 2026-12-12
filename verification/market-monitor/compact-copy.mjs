import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";

export const roles = ["macro", "equities", "commodities"];
export function tabs(copy) {
  return roles.map(role => copy.data.widgets.find(w => w.storage?.monitor?.role === role));
}

function duplicate(seed) {
  const copy = structuredClone(seed);
  copy.index = randomUUID();
  copy.data.name = "MM2 " + copy.index.slice(0, 8);
  const ids = new Map(copy.data.widgets.map(w => [w.id, randomUUID()]));
  for (const w of copy.data.widgets) w.id = ids.get(w.id);
  for (const layout of Object.values(copy.data.gridLayout)) {
    for (const cell of layout) {
      assert.ok(ids.has(cell.i));
      cell.i = ids.get(cell.i);
    }
  }
  return copy;
}

// A saved list can outlive an entitlement. The extra unresolved identities
// exercise vertical scrolling without adding licensed observations.
function legacyView({ role, view }, index) {
  view.desktop = { left_percent: 56 + 4 * index, upper_percent: 63 + index };
  const [first, second, ...rest] = view.members;
  view.members = [...(role === "macro" ? [second, first] : [first, second]), ...rest.reverse()];
  if (role === "equities") {
    delete view.currency_mode;
    view.comparison = "fmp:XETRA:MM2:EUR:fund";
    view.members.push(view.comparison);
    for (let n = 0; n < 20; n++) view.members.push("mm2:unresolved:" + n + ":fund");
  }
  view.active = [...view.members];
  Object.assign(view, { filters: [], selected: view.members[0], scroll_anchor: null });
}

function edits({ role, view }, index) {
  const active = view.members.slice(0, -1);
  Object.assign(view, {
    active, filters: [...active], selected: active[1], comparison: role === "macro" ? null : active[0],
    scale: ["native", "billion", "million"][index], horizon: "window",
    currency_mode: role === "equities" ? "local_returns" : "same_currency",
    scroll_anchor: active[role === "equities" ? 1 : 0],
  });
}

export function scenario(seed) {
  const legacy = duplicate(seed);
  tabs(legacy)[0].storage.monitor.window = { start: "2026-12-03", end: "2026-12-10", cutoff: "2026-12-11T00:00:01Z", zone: "UTC" };
  tabs(legacy).forEach((w, index) => legacyView(w.storage.monitor, index));
  const expected = structuredClone(legacy);
  const widgets = tabs(expected);
  widgets.forEach((w, index) => edits(w.storage.monitor, index));
  const owner = widgets[0].storage.monitor;
  const { start, cutoff } = owner.window;
  owner.window.start = new Date(Date.parse(start) + 86400000).toISOString().slice(0, 10);
  owner.window.cutoff = new Date(Date.parse(cutoff) - 1000).toISOString();
  owner.active_role = "commodities";
  expected.data.currentTab = widgets[2].innerTab;
  return { legacy, expected };
}

export function verifyCopy(expected, actual) {
  assert.equal(actual.index, expected.index);
  assert.equal(actual.data.currentTab, expected.data.currentTab);
  assert.deepEqual(actual.data.gridLayout, expected.data.gridLayout);
  const current = tabs(actual);
  for (const [i, widget] of tabs(expected).entries()) {
    assert.equal(current[i].id, widget.id);
    assert.equal(current[i].innerTab, widget.innerTab);
    const saved = current[i].storage.monitor;
    const target = widget.storage.monitor;
    assert.equal(saved.active_role, target.active_role);
    assert.deepEqual(saved.window, target.window);
    // Focus can move when the analyst uses a control, independently of selection.
    assert.deepEqual({ ...saved.view, last_focus: null }, { ...target.view, last_focus: null });
  }
}
