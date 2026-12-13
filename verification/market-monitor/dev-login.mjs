import { closeSync, fstatSync, readFileSync } from "node:fs";
import { once } from "node:events";
import { chromium } from "@playwright/test";
import { isolatedPage, targetOrigin } from "./preflight.mjs";

const catalog = "/modeling/v1/monitor/v1/capabilities";

function requireCheck(ok) {
  if (!ok) throw new Error("Developer browser session failed");
}

export function launchRecord(input) {
  const record = JSON.parse(input);
  targetOrigin(record.origin, record.origin);
  requireCheck(typeof record.headless === "boolean" &&
    typeof record.email === "string" && record.email.length > 0 &&
    typeof record.password === "string" && record.password.length > 0);
  return record;
}

function readLaunch() {
  requireCheck(process.argv.length === 2 && fstatSync(0).isFIFO());
  try {
    return launchRecord(readFileSync(0, "utf8"));
  } finally {
    closeSync(0);
  }
}

// Playwright's browser route continuation follows redirects without re-running the route guard.
export async function guardedRequest(route, origin) {
  if (new URL(route.request().url()).origin !== origin) return route.abort();
  let response;
  try {
    response = await route.fetch({ maxRedirects: 0 });
    const status = response.status();
    if (status >= 300 && status < 400 && status !== 304) return await route.abort();
    await route.fulfill({ response });
  } catch {
    await route.abort().catch(() => {});
  } finally {
    await response?.dispose();
  }
}

// The document may have no root element when Chromium runs the new-document script.
function hideInitialDocument() {
  const hide = () => {
    if (!document.documentElement) return;
    document.documentElement.style.setProperty("opacity", "0", "important");
    observer.disconnect();
  };
  const observer = new MutationObserver(hide);
  observer.observe(document, { childList: true });
  hide();
  window.addEventListener("pagehide", () => document.documentElement.style.removeProperty("opacity"),
    { once: true });
}

export async function openInitialLogin(page, origin) {
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Page.enable");
  const { identifier } = await cdp.send("Page.addScriptToEvaluateOnNewDocument", {
    source: `if (window === window.top && location.href === ${JSON.stringify(origin + "/login")}) {
      (${hideInitialDocument.toString()})();
    }`,
  });
  try {
    await page.goto(origin + "/login");
    requireCheck(page.url() === origin + "/login");
  } finally {
    await cdp.send("Page.removeScriptToEvaluateOnNewDocument", { identifier });
    await cdp.detach();
  }
}

async function submit(page, record) {
  const { origin } = record;
  await openInitialLogin(page, origin);
  try {
    await page.getByLabel("Email", { exact: true }).fill(record.email);
    await page.getByLabel("Password", { exact: true }).fill(record.password);
    const [response] = await Promise.all([
      page.waitForResponse(r => r.url() === origin + "/api/pro/login" && r.request().method() === "POST"),
      page.getByRole("button", { name: "Login", exact: true }).click(),
    ]);
    requireCheck(response.status() === 200);
    const { access_token } = await response.json();
    requireCheck(typeof access_token === "string" && access_token.length > 0);
    await page.waitForURL(url => url.origin === origin &&
      (url.pathname === "/onboarding" || url.pathname.startsWith("/app")));
    await page.evaluate(() => document.documentElement.style.removeProperty("opacity"));
    return { Authorization: "Bearer " + access_token };
  } finally {
    delete record.email;
    delete record.password;
  }
}

async function enterWorkspace(page, record) {
  const lookup = record.origin + "/api/pro/user-has-entity";
  let entity;
  const observe = response => { if (response.url() === lookup) entity = response; };
  page.on("response", observe);
  try {
    const headers = await submit(page, record);
    if (new URL(page.url()).pathname === "/onboarding") {
      const response = entity ?? await page.waitForResponse(lookup);
      await response.finished();
      await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
      await page.getByPlaceholder("Enter your first name").fill("Market");
      await page.getByPlaceholder("Enter your last name").fill("Analyst");
      await page.getByRole("button", { name: "Continue", exact: true }).click();
    }
    await page.locator("#tabs").waitFor({ state: "attached" });
    return headers;
  } finally {
    page.off("response", observe);
  }
}

export async function verifySession(discover, logout) {
  requireCheck(await discover(true) === 200);
  requireCheck(await logout() === 200);
  requireCheck(await discover(true) === 401);
  requireCheck(await discover(false) === 401);
}

export async function runSession(record, checkSession) {
  const { origin, headless } = record;
  const browser = await chromium.launch({ headless });
  try {
    const page = await isolatedPage(browser, origin, undefined, true);
    await page.context().route("**/*", route => guardedRequest(route, origin));
    const headers = await enterWorkspace(page, record);
    if (headless) {
      const discover = async signed => (await page.request.get(origin + catalog, {
        headers: signed ? headers : {}, maxRedirects: 0,
      })).status();
      const logout = async () => (await page.request.post(origin + "/api/pro/logout", {
        headers, maxRedirects: 0,
      })).status();
      await (checkSession ?? verifySession)(discover, logout);
    } else if (!page.isClosed()) {
      await once(page, "close");
    }
  } finally {
    await browser.close();
  }
}

if (import.meta.main) {
  try {
    await runSession(readLaunch());
  } catch {
    process.stderr.write("Developer browser session failed\n");
    process.exitCode = 1;
  }
}
