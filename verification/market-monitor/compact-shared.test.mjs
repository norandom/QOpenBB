import assert from "node:assert/strict";
import test from "node:test";
import { projectReader, readerRoutes } from "./compact-shared.mjs";

const origin = "http://127.0.0.1:19002";
const row = { creator: true, is_shared: false,
  content: { index: "copy", parentId: "root", data: { template: "market-monitor" } } };
const owner = { owned: { copy: row, root: { content: { children: ["copy", "other"] } } },
  shared: {}, entity_shared: {}, untouched: 1 };

test("only membership changes on the read-only dashboard projection", () => {
  const view = projectReader(owner, row);
  assert.deepEqual(view.owned.root.content.children, ["other"]);
  assert.ok(!view.owned.copy);
  assert.deepEqual(view.shared.copy, { ...row, creator: false, is_shared: true });
  assert.equal(view.untouched, 1);
  assert.equal(owner.owned.copy.creator, true);
  assert.deepEqual(owner.owned.root.content.children, ["copy", "other"]);
  assert.ok(!owner.shared.copy);
  assert.ok(!projectReader({ owned: owner.owned }, row).owned.copy);
  assert.ok(projectReader({ shared: {} }, row).shared.copy);
  assert.throws(() => projectReader(owner, { ...row, creator: false }));
});

function route(method, path, body) {
  const calls = [];
  return {
    calls,
    request: () => ({ method: () => method, url: () => origin + path }),
    fallback: async () => calls.push("fallback"),
    fetch: async ({ maxRedirects }) => {
      assert.equal(maxRedirects, 0);
      calls.push("fetch");
      return { status: () => 200, json: async () => body };
    },
    fulfill: async ({ json }) => calls.push(json),
    abort: async () => calls.push("abort"),
  };
}

test("project authenticated sync reads and fail closed on every attempted mutation", async () => {
  const guard = readerRoutes(origin, row);
  const read = route("GET", "/api/pro/dash/validate-and-sync", owner);
  await guard.handle(read);
  assert.equal(read.calls[1].shared.copy.creator, false);
  assert.equal(guard.loads, 1);
  const evaluate = route("POST", "/modeling/v1/monitor/v1/evaluate");
  await guard.handle(evaluate);
  assert.deepEqual(evaluate.calls, ["fallback"]);
  const preferences = route("POST", "/api/pro/display-settings");
  await guard.handle(preferences);
  assert.equal(guard.writes, 0);
  assert.equal(preferences.calls.length, 1);
  assert.equal(typeof preferences.calls[0], "object");
  for (const method of ["POST", "PUT", "DELETE", "PATCH"]) {
    const write = route(method, "/api/pro/dash/sync");
    await guard.handle(write);
    assert.deepEqual(write.calls, ["abort"]);
  }
  assert.equal(guard.writes, 4);
});

test("no route failure can expose upstream details or fall through", async () => {
  const guard = readerRoutes(origin, row);
  const read = route("GET", "/api/pro/dash/sync/shared");
  read.fetch = async () => { throw new Error("private"); };
  await guard.handle(read);
  assert.deepEqual(read.calls, ["abort"]);
  assert.equal(guard.failed, true);
});
