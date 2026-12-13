import assert from "node:assert/strict";
import test from "node:test";
import templates from "../../contracts/apps.json" with { type: "json" };
import widgets from "../../contracts/widgets.json" with { type: "json" };
import gallery from "../../contracts/gallery/catalog.json" with { type: "json" };
import { checkEntry, checkInstalled } from "./catalog.mjs";

const annual = "issuer_annual_review";
const providers = { ...widgets, ...gallery.widgets, [annual]: { type: "table", endpoint: "annual/start" } };
function fixture() {
  const owned = { personal: { content: { data: { name: "Analyst", type: "dashboard", widgets: [] } } } };
  const apps = [...templates, ...gallery.apps,
    { name: "Annual Review", tabs: { Review: { id: "Review", layout: [{ i: annual }] } } }];
  for (const app of apps) {
    const data = { type: "template", name: app.name, widgets: [], gridLayout: {} };
    for (const tab of Object.values(app.tabs)) {
      data.gridLayout[tab.id] = [];
      for (const { i, state = {} } of tab.layout) {
        const id = String(data.widgets.length);
        const storage = { ...state.storage, chartView: state.chartView,
          default: { chartModel: state.chartModel }, params: { ...Object.fromEntries((providers[i]?.params ?? []).map(p => [p.paramName, p.value ?? null])), ...state.params } };
        data.widgets.push({ widgetId: i, innerTab: tab.id, sourceId: "local", id,
          type: providers[i]?.type, storage });
        data.gridLayout[tab.id].push({ i: id });
      }
    }
    owned[app.name] = { content: { data } };
  }
  return structuredClone(owned);
}

test("all seven template bindings are checked without rewriting personal copies", () => {
  const owned = fixture();
  const before = structuredClone(owned);
  assert.equal(checkInstalled(owned, providers).length, 7);
  assert.deepEqual(owned, before);
});

for (const [label, change] of [
  ["source fields", w => w.storage.default.chartModel.cellRange.columns.pop()],
  ["chart family", w => { w.storage.chartView.chartType = "unregistered"; }],
  ["source action", w => { w.storage.showSourceTable = false; }],
  ["disabled widget", w => { w.disabled = true; }],
  ["source parameters", w => { w.storage.params.provider = "other"; }],
  ["missing renderer", w => { w.type = "image"; }],
]) {
  test("rejects incorrect " + label, () => {
    const owned = fixture();
    change(owned["QOpenBB starter"].content.data.widgets.find(w => w.widgetId === "equity_fundamental_income_fmp_obb"));
    assert.throws(() => checkInstalled(owned, providers), /Invalid exploration binding/);
  });
}

test("the visible entry must be an enabled Explore button", async () => {
  const root = { getByRole(role, options) {
    assert.equal(role, "button");
    assert.deepEqual(options, { name: "Explore", exact: true });
    return { first: () => ({ waitFor: async () => {}, isEnabled: async () => false }) };
  } };
  await assert.rejects(checkEntry(root), /Explore/);
});

test("an installed split-adjusted daily chart cannot inherit a different provider basis", () => {
  const id = "equity_price_historical_fmp_obb";
  const changed = structuredClone(providers);
  changed[id].params.find(p => p.paramName === "adjustment").value = "unadjusted";
  assert.throws(() => checkInstalled(fixture(), changed), /Invalid exploration binding/);
  const owned = fixture();
  owned["QOpenBB starter"].content.data.widgets.find(w => w.widgetId === id).storage.params.interval = "1W";
  assert.throws(() => checkInstalled(owned, providers), /Invalid exploration binding/);
});

test("the saved price view must plot close even when the default chart model still does", () => {
  const owned = fixture();
  const price = owned["QOpenBB starter"].content.data.widgets.find(w => w.widgetId === "equity_price_historical_fmp_obb");
  price.storage.chartView.cellRangeCols.line = ["date", "volume"];
  assert.throws(() => checkInstalled(owned, providers), /Invalid exploration binding/);
});
