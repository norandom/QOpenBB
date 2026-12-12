import assert from "node:assert/strict";
import test from "node:test";
import { targetOrigin, checkDiagnostics } from "./preflight.mjs";

const origin = "http://127.0.0.1:36553";

test("require a separately selected disposable loopback origin", () => {
  assert.equal(targetOrigin(origin, origin), origin);
  assert.throws(() => targetOrigin(origin, "http://127.0.0.1:36554"));
  for (const unsafe of [
    "http://127.0.0.1:23003", "http://127.0.0.1:023003", "http://localhost:36553",
    "http://127.0.0.1", "http://example.org:36553", origin + "/app",
    origin + "?secret=example", "http://user:pass@127.0.0.1:36553",
  ]) assert.throws(() => targetOrigin(unsafe, unsafe));
});

test("reject diagnostic leaks, missing CDP evidence and unexpected failures", () => {
  const consoleEvent = { kind: "console", failed: true };
  const denial = { kind: "network", failed: true, status: 401 };
  checkDiagnostics([consoleEvent, denial], []);
  for (const events of [[], [denial], [consoleEvent, { ...denial, url: "synthetic-secret" }]]) {
    assert.throws(() => checkDiagnostics(events, []));
  }
  assert.throws(() => checkDiagnostics([consoleEvent, denial], [denial]));
});
