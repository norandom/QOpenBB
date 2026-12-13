import assert from "node:assert/strict";
import test from "node:test";
import { checkedObservation, savedCopy } from "./investigation.mjs";

test("the receipt matches the inspected date, source key, amount and edition", () => {
  const snapshot = { revision: "v2", observations: [{ key: "native:x", observed: "2026-02-01", amount: "1.230" }] };
  const expected = { id: "native:x", period: "2026-02-01", revision: "v2", amount: "1.230" };
  checkedObservation([snapshot], expected);
  for (const key of Object.keys(expected)) {
    assert.throws(() => checkedObservation([snapshot], { ...expected, [key]: "other" }));
  }
  const fred = { results: [{ date: expected.period, RSAFS: 0 }], extra: { results_metadata: {
    __qopenbb_financial__: { retrieved_at: expected.revision },
  } } };
  const row = { ...expected, amount: "0", id: "fred:RSAFS:2026-02-01:0" };
  checkedObservation([fred], row);
  assert.throws(() => checkedObservation([fred], { ...row, id: "fred:RSAFS:2026-02-01:1" }));
});

test("only one private investigation may be added and every previous record must survive unchanged", () => {
  const before = { base: { content: { index: "base" } } };
  const widget = { widgetId: "qopenbb_personal_investigation", storage: { investigation: {
    version: 1, origin: { dashboard: "base" }, chart: { family: "groupedColumn" },
  } } };
  const copy = { creator: true, is_shared: false, content: { index: "copy", data: { widgets: [widget] } } };
  assert.equal(savedCopy(before, { ...before, copy }, "base"), "copy");
  assert.throws(() => savedCopy(before, { copy }, "base"));
  assert.throws(() => savedCopy(before, { ...before, copy, extra: copy }, "base"));
  assert.throws(() => savedCopy(before, { ...before, copy: { ...copy, is_shared: true } }, "base"));
  widget.storage.investigation.sourceLink = "https://example.invalid/";
  assert.throws(() => savedCopy(before, { ...before, copy }, "base"));
});

test("monitor rows must belong to the instrument selected on the opening tab", () => {
  const row = { id: "sample", period: "2026-02-01", amount: "12", revision: "r1" };
  const observations = [{ key: row.id, observed: row.period, amount: row.amount,
    candidate: { key: "fred:DHHNGSP" } }];
  const snapshots = [{ revision: row.revision, observations }];
  checkedObservation(snapshots, { ...row, instrument: "fred:DHHNGSP" });
  assert.throws(() => checkedObservation(snapshots, { ...row, instrument: "fred:DFII10" }));
});

test("a saved Monitor recipe retains its instrument and tab role", () => {
  const opening = { role: "macro", instrument: "fred:DFII10" };
  const investigation = { version: 1, origin: { dashboard: "base" }, chart: { family: "groupedColumn" },
    source: { widget: "qopenbb_market_monitor", ...opening } };
  const widgets = [{ widgetId: "qopenbb_personal_investigation", storage: { investigation } }];
  const after = { copy: { creator: true, is_shared: false, content: { index: "copy", data: { widgets } } } };
  assert.equal(savedCopy({}, after, "base", opening), "copy");
  investigation.source.role = "commodities";
  assert.throws(() => savedCopy({}, after, "base", opening));
});

test("failed investigation receipts preserve only allowlisted session diagnostics", async () => {
  const { failureDetails } = await import("./investigation.mjs");
  const error = new Error(JSON.stringify({ phase: "diagnostics", secret: "private",
    diagnostics: [{ kind: "network", status: 429, url: "private" }, { kind: "private" }] }));
  assert.deepEqual(failureDetails(error), {
    errorClass: "Error", sessionPhase: "diagnostics", diagnostics: [{ kind: "network", status: 429 }],
  });
  assert.deepEqual(failureDetails(new Error("private")), { errorClass: "Error" });
});
