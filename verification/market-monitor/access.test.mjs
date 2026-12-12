import assert from "node:assert/strict";
import test from "node:test";
import { fixture, safe, exportReply } from "./access-fixture.mjs";
import { gateway, run } from "./access.mjs";

const req = {
  schema_version: "monitor-v1", guide_sha256: "a".repeat(64), generation: 1, method_version: "v1",
  members: ["fred:DFII10"], selected: "fred:DFII10", scope: "monitor",
  window: { start: "2026-03-02", end: "2026-03-03", cutoff: "2026-03-03T22:00:00.123Z", zone: "UTC" },
};

test("synthetic response pins context independently of generation", () => {
  const { json } = fixture(req);
  assert.equal(json.request_digest, fixture({ ...req, generation: 2 }).json.request_digest);
  assert.notEqual(json.request_digest, fixture({ ...req, selected: null }).json.request_digest);
  assert.equal(json.observations[0].candidate.key, req.selected);
  assert.equal(json.observations[0].observed, req.window.end);
  assert.equal(json.capabilities.find(c => c.dimension === "redistribution").status, "unavailable");
});

test("provider faults withhold observations and remain scoped", () => {
  for (const code of ["missing_credentials", "authentication", "entitlement", "timeout"]) {
    const { json } = fixture(req, code);
    assert.deepEqual(json.observations, []);
    assert.deepEqual(json.receipts, []);
    assert.deepEqual(json.failures, [{ code, instruments: req.members, scope: "history", retryable: code === "timeout" }]);
    assert.equal(json.capabilities[0].status, "unavailable");
  }
  assert.equal(fixture(req, "throttling").status, 429);
  assert.equal(fixture(req, "revoked").status, 403);
});

test("export response blocks disclosure and rejects credential-bearing requests", () => {
  const body = { request: req, expected_revision: fixture(req).json.revision, scale: "native", scope: "monitor" };
  const result = exportReply(body);
  assert.equal(result.status, "failed");
  assert.equal(result.rows, undefined);
  assert.throws(() => exportReply({ ...body, request: { ...req, token: "private" } }));
  assert.throws(() => exportReply({ ...body, expected_revision: "stale" }));
});

test("logs and public evidence reject secrets, credentials and restricted amounts", () => {
  assert.doesNotThrow(() => safe({ anonymous: 401 }, ["private"]));
  for (const text of ["private", "Bearer value", "api_key=123", "access_token", "713.42"]) {
    assert.throws(() => safe({ text }, ["private"]), { message: "unsafe output" });
  }
});

test("gateway requires each expected denial independently of signed discovery", async () => {
  const posts = [];
  const simulated = wrong => ({
    get: async (url, { headers, maxRedirects }) => {
      assert.equal(maxRedirects, 0);
      const status = url.includes("/data/") ? 404 : !headers?.Authorization ? 401 : headers.Origin ? 403 : 200;
      return { status: () => wrong === status ? 202 : status, json: async () => ({ operations: ["resolve", "evaluate", "export"] }) };
    },
    post: async (url, { headers, maxRedirects, data }) => {
      assert.equal(maxRedirects, 0);
      assert.equal(headers.Origin, "https://elsewhere.invalid");
      assert.equal(headers.Authorization, auth.Authorization);
      assert.deepEqual(data, {});
      posts.push(new URL(url).pathname);
      return { status: () => url.endsWith("/" + wrong) ? 422 : 403 };
    },
  });
  const auth = { Authorization: "Bearer simulated" };
  const origin = "http://127.0.0.1:1234";
  assert.deepEqual(await gateway(simulated(), origin, auth),
    { anonymous: 401, signed: 200, alternateOrigin: 403, dataBypass: 404 });
  const operations = ["evaluate", "export", "resolve"];
  assert.deepEqual(posts.sort(), operations.map(operation => "/modeling/v1/monitor/v1/" + operation));
  for (const wrong of [401, 200, 403, 404, ...operations]) {
    await assert.rejects(gateway(simulated(wrong), origin, auth), { code: "ERR_ASSERTION" });
  }
});

test("phase alone crosses the failure boundary", async () => {
  const result = await run("", async () => { throw new Error("private token"); });
  assert.deepEqual(result, { failed: "session" });
});

test("service logs reject sessions, provider queries and empty captures", async () => {
  const { auditLog } = await import("./access-log.mjs");
  const secrets = ["private"];
  for (const text of ["", "GET /?apikey=private", "Bearer identifier", "token=abc", "713.42",
    "Cookie: session=a", "private", "Request headers: {}"]) {
    assert.throws(() => auditLog(text, secrets), { message: "unsafe or missing capture" });
  }
  assert.doesNotThrow(() => auditLog("POST /modeling/v1/monitor/v1/evaluate 200", secrets));
});
