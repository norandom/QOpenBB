import assert from "node:assert/strict";
import test from "node:test";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { launchRecord, guardedRequest, verifySession } from "./dev-login.mjs";

const origin = "http://127.0.0.1:39101";
const record = { origin, email: "local@example.test", password: "example", headless: true };

test("only an exact disposable origin and typed launch parameters are accepted", () => {
  assert.deepEqual(launchRecord(JSON.stringify(record)), record);
  for (const change of [{origin: origin + "/"}, {origin: "http://127.0.0.1:23003"},
    {origin: "http://localhost:39101"}, {headless: "false"}, {password: ""}]) {
    assert.throws(() => launchRecord(JSON.stringify({...record, ...change})));
  }
});

test("off-origin requests and redirect responses never reach the browser", async () => {
  const calls = [];
  const route = url => ({request: () => ({url: () => url}), abort: () => calls.push("abort"),
    fetch: ({maxRedirects}) => {assert.equal(maxRedirects, 0); calls.push("fetch"); return {status: () => 307, dispose() {}};},
    fulfill: () => calls.push("fulfill")});
  await guardedRequest(route("http://127.0.0.1:39102/login"), origin);
  await guardedRequest(route(origin + "/api/pro/login"), origin);
  assert.deepEqual(calls, ["abort", "fetch", "abort"]);
});

test("normal session ends with revoked bearer and anonymous denials", async () => {
  const calls = [];
  await verifySession(async signed => {calls.push(signed); return calls.length === 1 ? 200 : 401;},
    async () => {calls.push("logout"); return 200;});
  assert.deepEqual(calls, [true, "logout", true, false]);
});

test("expiry during discovery fails closed without another login", async () => {
  let checks = 0;
  await assert.rejects(verifySession(async () => {checks++; return 401;}, () => assert.fail()));
  assert.equal(checks, 1);
});

test("malformed launch data produces only a fixed diagnostic", () => {
  const helper = fileURLToPath(new URL("./dev-login.mjs", import.meta.url));
  const result = spawnSync(process.execPath, [helper], {
    input: JSON.stringify({ ...record, origin: "private-fixture-input" }), encoding: "utf8",
    env: { HOME: process.env.HOME, PATH: process.env.PATH },
  });
  assert.equal(result.status, 1);
  assert.equal(result.stdout, "");
  assert.equal(result.stderr, "Developer browser session failed\n");
});
