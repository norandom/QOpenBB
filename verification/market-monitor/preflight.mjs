import assert from "node:assert/strict";
import { chromium } from "@playwright/test";
import { diagnostics } from "../diagnostics.ts";

const catalog = "/modeling/v1/models";
const viewport = { width: 1440, height: 784 };

export function targetOrigin(selected, configured) {
  const url = new URL(selected);
  if (selected !== configured || selected !== url.origin || url.protocol !== "http:" ||
      url.hostname !== "127.0.0.1" || !url.port || url.port === "23003") {
    throw new Error("Expected disposable Workspace origin");
  }
  return url.origin;
}

export function checkDiagnostics(probe, authenticated) {
  assert.deepEqual(probe, [
    { kind: "console", failed: true },
    { kind: "network", failed: true, status: 401 },
  ]);
  assert.deepEqual(authenticated, []);
}

export async function isolatedPage(browser, origin, size = viewport, annual = false) {
  const context = await browser.newContext({ viewport: size, serviceWorkers: "block" });
  await context.route("**/*", route => {
    const url = new URL(route.request().url());
    if (url.origin !== origin || (!annual && url.pathname.startsWith("/data/annual/live"))) return route.abort();
    return route.continue();
  });
  await context.routeWebSocket("**/*", socket => {
    if (socket.url().startsWith(origin.replace("http:", "ws:") + "/")) socket.connectToServer();
    else void socket.close();
  });
  const page = await context.newPage();
  const guard = await context.newCDPSession(page);
  await guard.send("Network.enable");
  await guard.send("Network.setBlockedURLs", { urls: ["*:23003/*"] });
  return page;
}

async function anonymousProbe(browser, origin) {
  const page = await isolatedPage(browser, origin);
  await page.goto(origin + "/login");
  assert.equal(new URL(page.url()).origin, origin);
  const probe = await diagnostics(page.context(), page);
  const status = await page.evaluate(async path => {
    console.error("Authorization: Bearer synthetic-preflight-secret");
    return (await fetch(path, { credentials: "omit" })).status;
  }, catalog);
  assert.equal(status, 401);
  await probe.close();
  await page.context().close();
  return probe.events;
}

export async function signIn(page, origin) {
  await page.goto(origin + "/login");
  assert.equal(new URL(page.url()).origin, origin);
  await page.getByLabel("Email", { exact: true }).fill(process.env.OPENBB_ADMIN_EMAIL);
  await page.getByLabel("Password", { exact: true }).fill(process.env.OPENBB_ADMIN_PASSWORD);
  const [login] = await Promise.all([
    page.waitForResponse(response => {
      const url = new URL(response.url());
      return url.origin === origin && url.pathname.endsWith("/pro/login") && !url.search &&
        response.request().method() === "POST";
    }),
    page.getByRole("button", { name: "Login", exact: true }).click(),
  ]);
  assert.equal(login.status(), 200);
  const { access_token } = await login.json();
  assert.ok(access_token);
  const logout = login.url().replace(/login$/, "logout");
  return { logout, headers: { Authorization: "Bearer " + access_token } };
}

async function discover(page, headers) {
  const log = await diagnostics(page.context(), page);
  const count = await page.evaluate(async ({ path, headers }) => {
    const response = await fetch(path, { headers, cache: "no-store", redirect: "error" });
    if (response.status !== 200) return 0;
    const { models } = await response.json();
    return Array.isArray(models) && models.every(model => model.model_id && model.method_version)
      ? models.length : 0;
  }, { path: catalog, headers });
  await log.close();
  assert.ok(count > 0);
  return { count, events: log.events };
}

async function preflight() {
  let phase = "target";
  let browser;
  try {
    const origin = targetOrigin(process.argv[2], process.env.PUBLIC_URL);
    phase = "launch";
    const { HOME, PATH, TMPDIR, LANG } = process.env;
    browser = await chromium.launch({ headless: true, env: { HOME, PATH, TMPDIR, LANG } });
    phase = "anonymous discovery";
    const probe = await anonymousProbe(browser, origin);
    phase = "login";
    const page = await isolatedPage(browser, origin);
    const { logout, headers } = await signIn(page, origin);
    let result;
    try {
      await page.waitForURL(url => url.origin === origin && url.pathname.startsWith("/app"));
      await page.locator("#tabs").waitFor({ state: "visible" });
      phase = "authenticated discovery";
      result = await discover(page, headers);
      phase = "CDP diagnostics";
      checkDiagnostics(probe, result.events);
      phase = "logout";
    } finally {
      const response = await page.request.post(logout, { headers, maxRedirects: 0 });
      assert.equal(response.status(), 200);
    }
    console.log(JSON.stringify({ chromium: browser.version(), viewport, anonymous: 401,
      authenticated: 200, models: result.count, probe, events: result.events,
      logout: 200, providerEvidence: "open" }));
  } catch {
    // Playwright failures can include input values, URLs and page text.
    console.error("Workspace preflight failed during " + phase);
    process.exitCode = 1;
  } finally {
    await browser?.close();
  }
}

if (import.meta.main) await preflight();
