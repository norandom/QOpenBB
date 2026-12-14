import assert from "node:assert/strict";
import { expect } from "@playwright/test";
import { button } from "../equities-ui.mjs";
import { press, choose, keyboardButton } from "./journey_controls.mjs";
import { nativeResponse } from "./journey_widgets.mjs";

// Suspend delivery after Chromium receives the whole body. This keeps the race observable
// even when superseding a request would otherwise abort the transport.
function holdMicrosoft() {
  const read = Response.prototype.text;
  const waiting = [];
  window.journeyRace = {
    waiting,
    symbols: ["MSFT"],
    release() {
      for (const item of waiting.splice(0)) item.resolve();
    },
    close() {
      this.release();
      Response.prototype.text = read;
    },
  };
  Response.prototype.text = async function (...args) {
    const value = await read.apply(this, args);
    if (
      /\/(price\/historical|news\/company)\?/.test(this.url) &&
      window.journeyRace.symbols.includes(
        new URL(this.url).searchParams.get("symbol"),
      )
    )
      await new Promise((resolve) =>
        waiting.push({
          resolve,
          path: new URL(this.url).pathname,
          symbol: new URL(this.url).searchParams.get("symbol"),
        }),
      );
    return value;
  };
}
export async function follow(
  root,
  listings,
  dialog,
  { selectListing, capture, period },
) {
  const page = root.page();
  await page.evaluate(holdMicrosoft);
  await press(button(dialog, "Monitor companions"));
  const reopen = button(page, "Reopen investigation");
  await expect(reopen).toBeFocused();
  const price = page.getByRole("region", { name: "Historical companion" });
  const news = page.getByRole("region", { name: "Company News companion" });
  await press(button(price, "Link current-data Historical"));
  await press(button(news, "Link current-data Company News"));
  const pending = (count) =>
    expect
      .poll(
        () =>
          page.evaluate(
            () =>
              new Set(window.journeyRace.waiting.map((item) => item.path)).size,
          ),
        { timeout: 20000 },
      )
      .toBe(count);
  await pending(2);
  console.log("MSFT companion receipts held");
  await selectListing(root, listings.AAPL);
  await expect(
    price.getByRole("gridcell", { name: "37", exact: true }),
  ).toBeVisible({ timeout: 20000 });
  const apple = news.getByRole("button", { name: /AAPL synthetic filing/ });
  await expect(apple).toBeVisible();
  console.log("AAPL price and filing verified");
  const close = price.getByRole("gridcell", { name: "37", exact: true });
  await close.scrollIntoViewIfNeeded();
  await capture(close.locator(".."), "apple-price");
  await apple.scrollIntoViewIfNeeded();
  await capture(apple, "apple-news");
  await page.evaluate(() => window.journeyRace.release());
  await expect(price.getByRole("heading")).toContainText("AAPL");
  await expect(
    price.getByRole("gridcell", { name: "17", exact: true }),
  ).toHaveCount(0);
  await expect(
    news.getByRole("button", { name: /MSFT synthetic filing/ }),
  ).toHaveCount(0);
  await selectListing(root, listings.MSFT);
  await pending(2);
  await press(button(news, "Detach Company News"));
  await expect(apple).toBeVisible();
  await expect(news.getByRole("heading")).toContainText("AAPL");
  console.log("AAPL retained after detach");
  await page.evaluate(() => window.journeyRace.symbols.push("AAPL"));
  await selectListing(root, listings.AAPL);
  await expect
    .poll(() =>
      page.evaluate(() =>
        window.journeyRace.waiting.some(
          (r) => r.path.endsWith("/historical") && r.symbol === "AAPL",
        ),
      ),
    )
    .toBe(true);
  await press(reopen);
  await expect(dialog.getByRole("heading", { level: 2 })).toContainText("MSFT");
  await expect(dialog.getByLabel("start", { exact: true })).toHaveValue(
    "2020-01-01",
  );
  await keyboardButton(button(dialog, "Return to source"));
  await page.evaluate(() => window.journeyRace.close());
  await expect(
    page.getByRole("region", { name: "Monitor companions" }),
  ).toHaveCount(0);
  await expect(dialog).toHaveCount(0);
  await expect(
    root.locator('.monitor-row[aria-current="true"] [data-row]'),
  ).toHaveAttribute("data-row", listings.AAPL);
  await expect(button(root, "Edit window")).toContainText(period.start);
}
async function pendingCompanion(root) {
  const page = root.page();
  const trigger = button(
    root.locator('.monitor-row[aria-current="true"]'),
    "Explore",
  );
  await press(trigger);
  await choose(page, "Income", "5");
  const dialog = page.getByRole("dialog", { name: "Temporary investigation" });
  await expect(button(dialog, "Open separate current-data view")).toBeVisible();
  await press(button(dialog, "Monitor companions"));
  await press(button(page, "Link current-data Historical"));
}

export async function originRemoval(root, roleEdit) {
  const page = root.page();
  await page.evaluate(holdMicrosoft);
  await pendingCompanion(root);
  await expect
    .poll(() =>
      page.evaluate(() =>
        window.journeyRace.waiting.some((r) => r.path.endsWith("/historical")),
      ),
    )
    .toBe(true);
  // The fixed dashboard unmounts the originating widget when another role opens.
  await roleEdit(root, "macro");
  await expect(root).toHaveCount(0);
  await page.evaluate(() => window.journeyRace.close());
  await expect(
    page.getByRole("region", { name: "Monitor companions" }),
  ).toHaveCount(0);
  await expect(button(page, "Reopen investigation")).toHaveCount(0);
  await roleEdit(root, "equities");
  console.log("Late receipt after removal of originating widget discarded");
}

export async function logoutPending(root) {
  const page = root.page();
  const watch = /\/api\/v1\/equity\/price\/historical\?/;
  let received = false;
  let release;
  const gate = new Promise((resolve) => {
    release = resolve;
  });
  const delivered = [];
  await page.route(watch, async (route) => {
    const url = new URL(route.request().url());
    if (url.searchParams.get("symbol") !== "MSFT") return route.fallback();
    const body = nativeResponse(url);
    received = true;
    await gate;
    try {
      await route.fulfill({ json: body });
      delivered.push("sent");
    } catch {
      delivered.push("cancelled");
    }
  });
  await pendingCompanion(root);
  await expect.poll(() => received, { timeout: 15000 }).toBe(true);
  await page
    .locator("button")
    .filter({ has: page.locator('use[href$="#menu"]') })
    .first()
    .click();
  const logout = page.waitForResponse(
    (r) => new URL(r.url()).pathname === "/api/pro/logout",
  );
  await page.getByTestId("logout").click();
  assert.ok((await logout).ok());
  await expect(
    page.getByRole("region", { name: "Monitor companions" }),
  ).toHaveCount(0);
  release();
  await expect.poll(() => delivered.length).toBeGreaterThan(0);
  await expect(
    page.getByRole("region", { name: "Monitor companions" }),
  ).toHaveCount(0);
  console.log("Outstanding Historical request disposed across logout");
}
