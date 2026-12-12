import assert from "node:assert/strict";
import { expect, request } from "@playwright/test";
import { exportReply, fixture, safe } from "./access-fixture.mjs";
import { exercise } from "./access-ui.mjs";
import { activate } from "./monitor-page.mjs";
import { withSession } from "./session.mjs";

const viewport = { width: 1440, height: 784 };
const path = "/modeling/v1/monitor/v1/";
const discovery = path + "capabilities";

export async function gateway(api, origin, headers) {
  const url = origin + discovery;
  const get = (url, headers) => api.get(url, { headers, maxRedirects: 0 });
  const anonymous = (await get(url)).status();
  const signed = await get(url, headers);
  const foreign = { ...headers, Origin: "https://elsewhere.invalid" };
  const alternateOrigin = (await get(url, foreign)).status();
  const dataBypass = (await get(origin + "/data" + discovery)).status();
  assert.deepEqual([anonymous, signed.status(), alternateOrigin, dataBypass], [401, 200, 403, 404]);
  const operations = ["evaluate", "export", "resolve"];
  assert.deepEqual((await signed.json()).operations.sort(), operations);
  // Origin rejection must precede payload validation. An empty object cannot trigger acquisition.
  for (const operation of operations) {
    const response = await api.post(origin + path + operation, { headers: foreign, data: {}, maxRedirects: 0 });
    assert.equal(response.status(), 403);
  }
  return { anonymous, signed: signed.status(), alternateOrigin, dataBypass };
}

// Resolve the old fetch even after abort to exercise the generation guard.
// Only synthetic evaluate and export calls are intercepted. The guide and
// discovery still come from the packaged application.
function intercept(path) {
  const send = window.fetch.bind(window);
  const state = window.monitorProbe = { counts: {}, exports: 0 };
  window.fetch = async (input, options) => {
    const url = new URL(input instanceof Request ? input.url : input, location.href);
    if (url.origin !== location.origin || !url.pathname.startsWith(path)) return send(input, options);
    const operation = url.pathname.slice(path.length);
    if (operation === "capabilities") {
      const result = await send(input, options);
      const headers = new Headers(result.headers);
      headers.set("X-QOpenBB-Refresh-Floor-Ms", "90000");
      return new Response(await result.arrayBuffer(), { headers, status: result.status });
    }
    if (!["evaluate", "export"].includes(operation)) return send(input, options);
    const req = JSON.parse(options.body);
    let fault;
    if (operation === "evaluate") {
      const id = req.members[0];
      state.period ??= req.window;
      state.counts[id] = (state.counts[id] ?? 0) + 1;
      if (id === "fred:DFII10") {
        fault = state.fault;
        state.fault = undefined;
      }
    } else state.exports++;
    const { json, status } = await window.simulateMonitor(operation, req, fault);
    if (fault === "late" || fault === "hold") {
      await new Promise(resolve => { state.release = resolve; });
      state.aborted = options.signal.aborted;
    }
    return Response.json(json, { status });
  };
}

async function open(page, secrets) {
  await page.clock.install();
  await page.exposeFunction("simulateMonitor", (operation, req, fault) => {
    safe(req, secrets);
    if (operation === "evaluate") return fixture(req, fault === "hold" ? undefined : fault);
    const json = exportReply(req);
    safe(json, secrets);
    return { status: 200, json };
  });
  await page.addInitScript(intercept, path);
  await page.reload();
  const dialog = page.getByRole("dialog").filter({ hasText: "Changelog" });
  await page.addLocatorHandler(dialog, () =>
    dialog.getByRole("button", { name: "Close", exact: true }).click());
  await page.getByRole("tree").first().getByText("Market Monitor", { exact: true }).click({ timeout: 15000 });
  const root = await activate(page, "macro", false);
  await expect(root.locator(".monitor-history strong")).toHaveText("DFII10 713.42 Percent");
  return root;
}

function watch(page, secrets) {
  let leaked = false;
  let downloads = 0;
  page.on("console", event => {
    try { safe(event.text(), secrets); } catch { leaked = true; }
  });
  page.on("download", () => { downloads++; });
  return () => {
    assert.equal(downloads, 0);
    assert.equal(leaked, false);
  };
}

export async function run(origin, session = withSession) {
  let phase = "session";
  let api;
  let signed;
  try {
    const receipt = await session(origin, viewport, async (page, chromium, headers) => {
      phase = "gateway";
      signed = headers;
      api = await request.newContext();
      const access = await gateway(api, origin, headers);
      const secrets = [headers.Authorization.slice(7), process.env.OPENBB_ADMIN_PASSWORD,
        process.env.FMP_API_KEY, process.env.FRED_API_KEY];
      const check = watch(page, secrets);
      phase = "sidebar";
      const root = await open(page, secrets);
      const simulated = await exercise(page, root, value => { phase = value; });
      phase = "console and downloads";
      check();
      const period = await page.evaluate(() => window.monitorProbe.period);
      assert.ok(period.cutoff);
      const result = { chromium, viewport, period, access, simulated, providerEvidence: "open" };
      safe(result, secrets);
      phase = "diagnostics and logout";
      return result;
    });
    phase = "revoked session";
    const revoked = await api.get(origin + discovery, { headers: signed, maxRedirects: 0 });
    assert.equal(revoked.status(), 401);
    return { ...receipt, revoked: revoked.status() };
  } catch {
    return { failed: phase };
  } finally {
    await api?.dispose();
  }
}

if (import.meta.main) {
  const result = await run(process.argv[2]);
  if (result.failed) {
    console.error("Access check failed during " + result.failed);
    process.exitCode = 1;
  } else console.log(JSON.stringify(result));
}
