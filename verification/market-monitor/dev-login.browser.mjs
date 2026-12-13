import assert from "node:assert/strict";
import test from "node:test";
import { chromium } from "@playwright/test";
import { openInitialLogin } from "./dev-login.mjs";

const origin = "http://127.0.0.1:39101";

test("the first login frame is hidden and the next ordinary login is visible", async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage();
    await page.route(origin + "/**", route => route.fulfill({ contentType: "text/html",
      body: `<!doctype html><body>Login<script>
        window.firstFrame = new Promise(resolve => requestAnimationFrame(() =>
          resolve(getComputedStyle(document.documentElement).opacity)));
      </script></body>` }));
    await openInitialLogin(page, origin);
    assert.equal(await page.evaluate(() => window.firstFrame), "0");
    await page.goto(origin + "/app");
    await page.goto(origin + "/login");
    assert.equal(await page.evaluate(() => window.firstFrame), "1");
  } finally {
    await browser.close();
  }
});
