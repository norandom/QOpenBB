import assert from "node:assert/strict";
import test from "node:test";
import { exactSource, gridRowId } from "./native-journeys.mjs";

const period = "2025-01-03";
const revision = "2025-02-01T10:00:00Z";
const cases = [
  ["fred", { date: period, PCE: 45 }, { dataset: "economy.fred_series" },
    "PCE", "PCE", "fred:PCE:" + period + ":0"],
  ["starter", { symbol: "AAPL", period_ending: period, revenue: 45 },
    { dataset: "equity/fundamental/income", statement_provenance: { rows: [{ row_index: 0, period_end: period, source_ordinal: 3 }] } },
    "AAPL", "revenue", JSON.stringify(["equity/fundamental/income", "AAPL", "revenue", period, 3])],
  ["gallery", { date: period, AAPL: 45 }, {}, "AAPL", "AAPL",
    JSON.stringify(["january-prices", "AAPL", "AAPL", period, 0])],
];
for (const [app, row, meta, instrument, field, id] of cases) {
  test(app + " binds field, value, period, edition and row identity", () => {
    const body = { results: [row], metadata: { id: "january-prices" },
      extra: { results_metadata: { __qopenbb_financial__: { ...meta, retrieved_at: revision } } } };
    const inspected = { instrument, field, id, amount: "45", period,
      revision: app === "gallery" ? "fmp-historical-2025-01-v1" : revision };
    assert.equal(exactSource(app, body, inspected), true);
    for (const key of Object.keys(inspected))
      assert.equal(exactSource(app, body, { ...inspected, [key]: "different" }), false, key);
  });
}

test("AG Grid row attributes escape the JSON identity once", () => {
  assert.equal(gridRowId("[&quot;A&amp;amp;B&quot;]"), '["A&amp;B"]');
  assert.equal(gridRowId("fred:PCE:2025-01-03:0"), "fred:PCE:2025-01-03:0");
});
