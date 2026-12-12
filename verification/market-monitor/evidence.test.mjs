import test from "node:test";
import assert from "node:assert/strict";
import { examples, level, audit, simulated, expectedExport } from "./evidence-check.mjs";
import { period } from "./macro-check.mjs";
import { hash } from "./equities-check.mjs";
import { readFileSync } from "node:fs";

const guide = readFileSync(new URL("../../docs/market-monitor-methods.md", import.meta.url));
const req = { selected: "fred:DFII10", guide_sha256: hash(guide), window: period("DFII10"),
  scope: "monitor", members: ["fred:DFII10"], generation: 1, method_version: "v1",
  active: ["fred:DFII10"], role: "macro", horizon: "previous", comparison: null, schema_version: "monitor-v1" };

test("recalculate all proposed examples and bind the actual guide", () => {
  assert.equal(examples(guide).spread, "-0.40");
  assert.throws(() => examples(Buffer.from("revised")));
});

test("levels retain precision, unit, direction, substitution and display scale", () => {
  const row = { amount: "2.125", unit: "Percent", field: "DFII10", observed: "2026-12-10" };
  assert.equal(level(row, "native").label, "2.13");
  assert.equal(level(row, "billion").substitution, "(2.125 × 1) / 10^9 ≈ +0.00 billion Percent");
  assert.equal(level(row, "million").amount, "0.000002125");
});

test("one discrepancy at a time blocks the receipt until corrected", () => {
  const source = simulated(req);
  const output = expectedExport(source, "million");
  const check = (s, e) => audit(req, s, guide, "million", e);
  assert.equal(check(source, output).revision, source.revision);
  for (const corrupt of [
    s => s.observations.at(-1).amount = "0",
    s => s.findings[0].value = "999",
    s => s.findings[0].expression = "wrong",
    s => s.findings[0].operands[0].factor = "1",
    s => s.guide_sha256 = hash("wrong"),
    s => s.capabilities.find(c => c.dimension === "method").evidence_revision = hash("wrong"),
    s => s.findings[0].mark.revision = hash("other"),
    s => s.findings[0].residual = "1",
    (_, e) => e.rows[0].unit = "USD",
    (_, e) => e.rows[0].amount = "999",
    (_, e) => e.scale = "native",
    (_, e) => e.rows[0].private = true,
    (_, e) => e.exclusions = [],
  ]) {
    const pair = structuredClone([source, output]);
    corrupt(...pair);
    assert.throws(() => check(...pair));
  }
  assert.equal(check(source, output).revision, source.revision);
});

import { checkPaint, run } from "./evidence.mjs";

test("axis, date and point corruption fail independently", () => {
  const ticks = [["2026-12-04", 0], ["2026-12-10", 0], ["3,000", 10], ["1,000", 110]];
  const marks = [[10, 110], [110, 60], [210, 10]];
  const values = [1000, 2000, 3000];
  checkPaint({ ticks, marks }, values);
  for (const change of [
    p => p.ticks[0][0] = "2026-12-03",
    p => p.ticks[2][0] = "30,000",
    p => p.marks[1][1] = 65,
    p => p.marks.pop(),
  ]) {
    const paint = structuredClone({ ticks, marks });
    change(paint);
    assert.throws(() => checkPaint(paint, values));
  }
});

test("CLI failures do not include session or response details", async () => {
  assert.deepEqual(await run("origin", async () => { throw Error("private"); }), { failed: "session" });
});

test("live export receipt requires explicit unavailable redistribution for this instrument", async () => {
  const { redistribution } = await import("./evidence-check.mjs");
  const denied = { instrument: req.selected, dimension: "redistribution", status: "unavailable", reason: "Restricted" };
  assert.deepEqual(redistribution({ capabilities: [denied] }), { redistribution: "unavailable", download: "untested" });
  for (const capabilities of [[], [denied, denied], [{ ...denied, instrument: "other" }],
    [{ ...denied, status: "available", operations: ["export"] }]]) {
    assert.throws(() => redistribution({ capabilities }));
  }
});

test("chart, table and tooltip discrepancies separately suppress Verify and export until repaired", async () => {
  const { project, historyPoints, historyOptions, checkedDatum, resolveDisplay, checkedExport } =
    await loadDisplayGuards();
  const data = simulated(req);
  const projection = project(data, "million", req);
  const points = historyPoints(projection, req, data.revision);
  const point = points.at(-1);
  const datum = historyOptions(points, point.id, true).series[0].data.at(-1);
  const output = expectedExport(data, "million");
  const expected = level(data.observations.at(-1), "million");
  const finding = projection.results.find(r => r.mark.measure === "previous.rate_bp");
  assert.equal(finding.label, "+7000000000.00");
  assert.deepEqual([datum.value, datum.label.formatter, datum.tooltip.formatter()],
    [expected.value, expected.label, expected.tooltip]);
  for (const [field, changed, corruptDatum] of [
    ["coordinate", 999, { value: 999 }],
    ["label", "999.00", { label: { ...datum.label, formatter: "999.00" } }],
    ["tooltip", "wrong date", { tooltip: { formatter: () => "wrong date" } }],
  ]) {
    assert.equal(checkedDatum(point, { ...datum, ...corruptDatum }), false);
    for (const original of [point.display, finding]) {
      const bad = { ...original, [field]: changed };
      assert.equal(resolveDisplay(bad, projection), undefined);
      assert.throws(() => checkedExport(bad, data, req, output));
      assert.equal(resolveDisplay(original, projection), original);
      assert.deepEqual(checkedExport(original, data, req, output), output);
    }
    assert.equal(checkedDatum(point, datum), true);
  }
});

// Load the actual guard implementations in the Node test process only. The
// arithmetic reference and browser receipt stay independent of Workspace code.
async function loadDisplayGuards() {
  const { registerHooks } = await import("node:module");
  const { transpileModule, JsxEmit, ModuleKind, ScriptTarget } = await import("typescript");
  const src = new URL("../../vendor/workspace/terminalpro/src/", import.meta.url);
  const monitor = new URL("components/Widgets/Monitor/", src);
  const hooks = registerHooks({
    resolve(specifier, context, next) {
      if (!context.parentURL?.startsWith(src.href) || !specifier.startsWith(".")) return next(specifier, context);
      const suffix = specifier === "./Tables" ? ".tsx" : ".ts";
      return { shortCircuit: true, url: new URL(specifier + suffix, context.parentURL).href };
    },
    load(url, context, next) {
      if (!url.startsWith(src.href)) return next(url, context);
      const { outputText } = transpileModule(readFileSync(new URL(url), "utf8"), {
        fileName: url, compilerOptions: { module: ModuleKind.ESNext, target: ScriptTarget.ESNext, jsx: JsxEmit.ReactJSX },
      });
      return { shortCircuit: true, format: "module", source: outputText };
    },
  });
  try {
    return Object.assign({}, ...await Promise.all(["display", "historyOptions", "selectionExport"]
      .map(name => import(new URL(name + ".ts", monitor)))));
  } finally {
    hooks.deregister();
  }
}
