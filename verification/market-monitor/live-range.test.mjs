import test from "node:test";
import assert from "node:assert/strict";
import { rangeSource } from "./live-range.mjs";

const row = (key, observed, amount) => ({candidate: {key}, observed, amount});
const req = {selected: "A", comparison: "B", window: {start: "2026-12-01", end: "2026-12-03"}};
test("uses common dates and counts unmatched and out-of-window observations", () => {
  const rows = [row("A","2026-11-30","1"),row("A","2026-12-01","4"),
    row("B","2026-12-01","5"),row("A","2026-12-02","-2"),row("C","2026-12-01","1")];
  const result = rangeSource(req,rows);
  assert.deepEqual(result.rows,[rows[2],rows[1]]);
  assert.equal(result.excluded,2);
});
test("preserves signed decimal text and rejects duplicate instrument dates", () => {
  const single = {...req,comparison:null};
  const source = row("A","2026-12-02","-0.0025");
  assert.equal(rangeSource(single,[source]).rows[0].amount,"-0.0025");
  assert.throws(() => rangeSource(single,[source,source]));
});
