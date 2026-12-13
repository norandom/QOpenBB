import assert from "node:assert/strict";
import test from "node:test";
import { calculationDigest, newsInterval, publications } from "./news-evidence.mjs";

test("calculation evidence changes when a plotted mark or its source number changes", () => {
  const row = {
    instrument: "fred:DGS10", observed: "2026-12-09", selected: true,
    tooltip: "fred:DGS10 · 2026-12-09 · level · 4.12 % · flat",
    cells: ["4.123", "%", "DGS10 · value", "4.12"],
  };
  const selected = ["DGS10 4.12 %", "Inspected · 2026-12-09"];
  const baseline = calculationDigest([row], selected);
  assert.equal(baseline, calculationDigest([structuredClone(row)], [...selected]));
  assert.notEqual(baseline, calculationDigest([{ ...row, tooltip: row.tooltip.replace("4.12", "4.13") }], selected));
  assert.notEqual(baseline, calculationDigest([{ ...row, cells: ["4.124", ...row.cells.slice(1)] }], selected));
  assert.notEqual(baseline, calculationDigest([row], ["DGS10 4.13 %", selected[1]]));
  assert.throws(() => calculationDigest([], selected));
});

test("the market zone and earlier selection bound the query to 31 calendar days", () => {
  const view = { start: "2026-10-01", end: "2026-12-10", cutoff: "2026-12-10T02:00:00Z",
    zone: "America/New_York" };
  assert.deepEqual(newsInterval(view), { ...view, start: "2026-11-09", end: "2026-12-09" });
  assert.equal(newsInterval({ ...view, end: "2026-12-08" }).end, "2026-12-08");
});

test("publish only eligible unique articles with clear timing claims", () => {
  const story = (id, date, path) => ({ id, date, url: "https://example.com/" + path });
  const result = publications([
    story(1, "2026-12-09T01:00:00Z", "one"),
    story(2, "2026-12-09T06:00:00+02:00", "two"),
    story(2, "2026-12-09T03:00:00Z", "duplicate-id"),
    story(3, "2026-12-09T02:00:00Z", "two#duplicate-link"),
    story(4, "2026-12-09T11:00:00", "unknown-offset"),
    story(5, "2026-12-09T13:00:00", "possibly-late"),
    story(6, "2026-12-10T00:00:00.000002Z", "just-after-cutoff"),
    story(7, "", "undated"),
    story(8, "2026-12-03T10:00:00Z", "too-old"),
  ], { start: "2026-12-04", end: "2026-12-09", cutoff: "2026-12-10T00:00:00.000001Z", zone: "UTC" });
  assert.deepEqual(result.verified.map(r => r.id), [2, 1]);
  assert.deepEqual(result.unverified.map(r => r.id), [4]);
  assert.equal(result.excluded, 6);
});
