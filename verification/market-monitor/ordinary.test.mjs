import assert from "node:assert/strict";
import test from "node:test";
import { amount, paired, run, seeds } from "./ordinary.mjs";

function dashboard(index, name, tab, widgetId, symbol, provider) {
  const params = { symbol, provider, period: "annual" };
  const widgets = [{ widgetId, innerTab: tab, storage: { params } }];
  return { creator: true, is_shared: false,
    content: { index, data: { name, currentTab: tab, widgets } } };
}

function owned() {
  return {
    one: dashboard("one", "QOpenBB starter", "Data", "equity_fundamental_income_fmp_obb", "AAPL", "fmp"),
    two: dashboard("two", "FRED", "ReleaseTables", "economy_fred_series_fred_obb", "RSAFS", "fred"),
  };
}

test("bind only the expected personal App, inner tab and source", () => {
  assert.deepEqual(seeds(owned()), ["one", "two"]);
  for (const mutate of [
    rows => delete rows.two,
    rows => rows.one.is_shared = true,
    rows => rows.two.content.data.widgets[0].storage.params.symbol = "RPI,PCE",
    rows => rows.one.content.data.widgets[0].storage.params.provider = "different",
    rows => rows.one.content.data.widgets[0].storage.params.period = "quarter",
    rows => rows.two.content.data.currentTab = "Search",
    rows => rows.other = rows.one,
  ]) {
    const rows = owned();
    mutate(rows);
    assert.throws(() => seeds(rows));
  }
});

test("Starter profile and peers must be adjacent desktop panels", () => {
  const a = { x: 200, y: 460, width: 720, height: 224 };
  const b = { x: 926, y: 461, width: 480, height: 224 };
  assert.ok(paired(a, b));
  for (const change of [{ x: 200 }, { y: 720 }, { width: 40 }, { height: 28 }]) {
    assert.equal(paired(a, { ...b, ...change }), false);
  }
  assert.equal(paired(a, null), false);
});

test("visible amounts reject empty, loading, text and zero placeholders", () => {
  for (const value of [" $121.23B ", "690,124.00", "1000"]) assert.ok(amount(value));
  for (const value of ["", "—", "Loading 1", "N/A", "0", "Infinity"]) assert.equal(amount(value), false);
});

test("never forward session exception payloads", async () => {
  const fail = async () => { throw new Error("private response"); };
  const result = await run("private origin", fail);
  assert.deepEqual(result, { failed: "session" });
});
