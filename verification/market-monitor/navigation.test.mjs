import test from "node:test";
import assert from "node:assert/strict";
import { check, widthCheck } from "./navigation-metrics.mjs";
import { run } from "./navigation.mjs";

const sample = { available: 1440, width: 1440, height: 784, cells: 2, full: true,
  share: 62, minPitch: 31, maxPitch: 31, strip: 72, visible: 9, supplied: 12, sources: 5,
  headings: 5, controls: true, aligned: true, readable: true, linked: true, evidence: true };

test("desktop tolerances are inclusive and apply to both pitch extremes", () => {
  for (const share of [60, 64]) assert.equal(check({ ...sample, share, minPitch: 28, maxPitch: 34 }), null);
  for (const patch of [{share:59.99}, {share:64.01}, {minPitch:27.9}, {maxPitch:34.1},
    {strip:73}, {visible:8}, {sources:4}, {headings:4}, {aligned:false}, {linked:false},
    {readable:false}, {controls:false}, {evidence:false}]) assert.ok(check({ ...sample, ...patch }));
  assert.equal(check({ ...sample, supplied: 4, visible: 4 }), null);
  assert.ok(check({ ...sample, supplied: 0, visible: 0 }));
});

test("narrow fallback layouts fail even if their inner columns look proportional", () => {
  assert.equal(widthCheck({ ...sample, width: 1296 }), null);
  for (const patch of [{width:1295}, {cells:3}, {full:false}, {available:0}, {width:NaN}]) {
    assert.ok(widthCheck({ ...sample, ...patch }));
    assert.ok(check({ ...sample, ...patch }));
  }
});

test("login and page exceptions cannot leak requests or session details", async () => {
  const fail = () => { throw Error("secret"); };
  assert.deepEqual(await run("origin", fail), { failed: "session" });
  assert.deepEqual(await run("origin", async (_, size, callback) => {
    assert.deepEqual(size, {width: 1440, height: 784});
    return callback({ request: { get: fail } }, "version", { token: "secret" });
  }), { failed: "dashboards" });
});

test("desktop recovery requires five displayed panels inside the measured content", async () => {
  const { checkDesktop } = await import("./navigation.mjs");
  const sample = { available: 1440, width: 1440, height: 784, panels: ["monitor", "history", "source", "context", "verify"], contained: true };
  checkDesktop(sample);
  for (const patch of [{width: 860}, {panels:sample.panels.slice(1)}, {contained:false}])
    assert.throws(() => checkDesktop({ ...sample, ...patch }));
});
