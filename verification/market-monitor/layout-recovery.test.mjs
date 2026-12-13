import test from "node:test";
import assert from "node:assert/strict";
import { checkStack, checkAttribution } from "./layout-recovery.mjs";

const stack = ["monitor", "history", "source", "context", "verify"].map((area, i) =>
  ({ area, left: 5, width: 380, top: i * 120, bottom: i * 120 + 110 }));

test("five full-width panels stack without overlap", () => {
  checkStack(stack, 390);
  for (const change of [{ width: 130 }, { left: 120 }, { top: 0 }, { area: "monitor" }]) {
    assert.throws(() => checkStack(stack.map((p, i) => i === 1 ? { ...p, ...change } : p), 390));
  }
  assert.throws(() => checkStack(stack.slice(1), 390));
});

test("series attribution requires distinct institution, unit, basis and date", () => {
  const observation = { provider: "FRED", institution: "Treasury", unit: "percent", basis: "level",
    observed: "2026-01-05" };
  const labels = ["DFII10", "FRED", "Treasury", "percent", "level"];
  checkAttribution(labels.join(" · "), "Inspected · 2026-01-05", observation, "DFII10");
  for (const label of labels) assert.throws(() => checkAttribution(
    labels.filter(x => x !== label).join(" · "), observation.observed, observation, "DFII10"));
  assert.throws(() => checkAttribution(labels.join(" · "), "yesterday", observation, "DFII10"));
});
