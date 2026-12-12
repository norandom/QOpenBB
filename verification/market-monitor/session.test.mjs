import test from "node:test";
import assert from "node:assert/strict";
import { withSession, redactedFailure } from "./session.mjs";

test("reject non-disposable origins before launching a browser", async () => {
  await assert.rejects(withSession("http://127.0.0.1:23003", {}, () => {}), /disposable/);
});

test("omit error text and untrusted fields from browser failures", () => {
  const err = new Error("private token");
  assert.deepEqual(redactedFailure("journey", err, [
    { kind: "network", status: 401, url: "private token" },
    { kind: "exception", text: "private token" },
  ]), { phase: "journey", diagnostics: [{ kind: "network", status: 401 }, { kind: "exception" }] });
});
