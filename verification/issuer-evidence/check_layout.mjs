import assert from "node:assert/strict";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { chromium } from "@playwright/test";

const directory = resolve(process.argv[2] ?? "artifacts/sap-layout");
const browser = await chromium.launch({ headless: true });
const page = await browser.newPage({ offline: true });
const errors = [];
page.on("pageerror", error => errors.push(error.message));
page.on("request", request => {
  if (!request.url().startsWith("file:")) errors.push("external request");
});

async function compareRows() {
  const rows = page.locator(".matrix tbody tr");
  assert.equal(await rows.count(), 9);
  for (const row of await rows.all()) {
    await row.locator("label").click();
    const panel = page.locator(".pair:visible");
    assert.equal(await panel.count(), 1);
    assert.ok((await panel.locator("article h2").innerText()).includes(await row.locator("label").innerText()));
    const cells = (await row.locator("td").allTextContents()).map(s => Number(s.replaceAll(",", "").replace("−", "-")));
    const marks = await panel.locator("rect").evaluateAll(nodes => nodes.map(n => Number(n.dataset.value)));
    assert.deepEqual(marks, cells.filter((_, i) => i % 3 !== 2));
    for (const i of [0, 3, 6]) assert.equal(cells[i] - cells[i + 1], cells[i + 2]);
  }
}

async function checkWidth(width) {
  await page.setViewportSize({ width, height: 960 });
  await page.goto(pathToFileURL(resolve(directory, "app/review.html")).href);
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width);
  assert.equal(await page.locator(".gap").count(), 8);
  assert.equal(await page.locator("details").count(), 4);
  if (width === 1440) {
    await page.screenshot({ path: resolve(directory, "preview.png"), fullPage: true });
    const cell = await page.locator(".gap").last().boundingBox();
    await page.mouse.click(cell.x + 5, cell.y + 5);
    assert.ok(await page.locator("#line3").isChecked());
    assert.match(await page.locator(".pair:visible aside h2").innerText(), /FY2023/);
  }
  await compareRows();
  await page.keyboard.press("ArrowDown");
  assert.ok(await page.locator("#line0").isChecked());
  await page.locator("summary").first().focus();
  await page.keyboard.press("Enter");
  assert.equal(await page.locator("details[open]").count(), 1);
  console.log(width, "px passed");
}

try {
  for (const width of [1440, 1024, 768, 375]) await checkWidth(width);
  assert.deepEqual(errors, []);
} finally {
  await browser.close();
}
