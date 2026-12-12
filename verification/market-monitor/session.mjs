import { chromium } from "@playwright/test";
import { diagnostics } from "../diagnostics.ts";
import { isolatedPage, signIn, targetOrigin } from "./preflight.mjs";

// A browser exception can include a login request or an entire private dashboard.
export function redactedFailure(phase, _error, events) {
  return { phase, diagnostics: events.map(({ kind, status }) =>
    Number.isInteger(status) ? { kind, status } : { kind }) };
}

export async function withSession(selected, viewport, callback) {
  const origin = targetOrigin(selected, process.env.PUBLIC_URL);
  const { HOME, PATH, TMPDIR, LANG } = process.env;
  const browser = await chromium.launch({ headless: true, env: { HOME, PATH, TMPDIR, LANG } });
  let phase = "login";
  let log;
  try {
    const page = await isolatedPage(browser, origin, viewport, true);
    let entity;
    page.on("response", response => {
      if (new URL(response.url()).pathname === "/api/pro/user-has-entity") entity = response;
    });
    const { logout, headers } = await signIn(page, origin);
    try {
      phase = "workspace";
      await page.waitForURL(url => url.origin === origin &&
        (url.pathname === "/onboarding" || url.pathname.startsWith("/app")));
      if (new URL(page.url()).pathname === "/onboarding") {
        // An entity lookup can reset the initial form while it is being filled.
        const lookup = entity ?? await page.waitForResponse(origin + "/api/pro/user-has-entity");
        await lookup.finished();
        await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
        await page.getByPlaceholder("Enter your first name").fill("Market");
        await page.getByPlaceholder("Enter your last name").fill("Analyst");
        await page.getByRole("button", { name: "Continue", exact: true }).click();
      }
      await page.locator("#tabs").waitFor({ state: "attached" });
      log = await diagnostics(page.context(), page);
      phase = "journey";
      const result = await callback(page, browser.version(), headers);
      phase = "diagnostics";
      await log.close();
      if (log.events.length) throw new Error();
      phase = "logout";
      return result;
    } finally {
      const response = await page.request.post(logout, { headers, maxRedirects: 0 });
      if (response.status() !== 200) throw new Error();
    }
  } catch (error) {
    throw new Error(JSON.stringify(redactedFailure(phase, error, log?.events ?? [])));
  } finally {
    await browser.close();
  }
}
