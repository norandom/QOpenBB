import assert from "node:assert/strict";
import test from "node:test";
import { upstreamCounter } from "./exploration-counters.mjs";
import { verifyReads } from "./refresh.mjs";

function trial(fault) {
  const meter = upstreamCounter("controlled");
  const calls = [];
  let stamp = 0;
  let previous;
  const read = async (generation, intent) => {
    calls.push(intent);
    if (!previous || (intent && fault !== "ignored") || fault === "miss") {
      meter.wrap("fred", () => stamp++)();
      previous = { acquired: new Date(stamp * 1000).toISOString(), revision: "a".repeat(64) };
    }
    return { ...previous, generation, rows: 14, ...(generation === 2 ? {
      ...(fault === "shift" && { acquired: new Date(5000).toISOString() }),
      ...(fault === "revision" && { revision: "b".repeat(64) }),
    } : {}) };
  };
  return { calls, result: verifyReads(read, meter.observe, 1) };
}

test("a signed read returns the same evidence until an explicit or due refresh", async () => {
  const { calls, result } = trial();
  const receipt = await result;
  assert.deepEqual(calls, [undefined, undefined, "manual", undefined, "scheduled"]);
  assert.deepEqual(receipt.map(item => item.counts.fred), [1, 0, 1, 0, 1]);
  assert.ok(receipt.every(item => item.source === "controlled"));
  assert.ok(!JSON.stringify(receipt).includes("aaaa"));
});

for (const fault of ["shift", "revision", "miss", "ignored"]) {
  test("rejects " + fault, async () => assert.rejects(trial(fault).result));
}
