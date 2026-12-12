import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { chromium, expect } from "@playwright/test";
import { decode } from "../../vendor/workspace/terminalpro/src/components/Widgets/EquityAnalysis/snapshot.ts";

const directory = resolve(process.argv[2] ?? "artifacts/sap-native/final");
const read = file => JSON.parse(readFileSync(resolve(directory, file), "utf8"));
const { endpoint } = read("widgets.json").sap_annual_review;
const data = await decode(read(endpoint), endpoint);
const url = new URL(process.argv[3]);
assert.equal(url.hostname, "127.0.0.1");
assert.match(url.pathname, /^\/app\/[a-f0-9-]{36}$/);
assert.equal(url.origin, process.env.PUBLIC_URL);
const browser = await chromium.launch({ headless: true });

function amount(value) {
  return Number(value.replaceAll(",", "").replace("−", "-"));
}

async function compare(panel, line) {
  const radio = panel.getByRole("radio", { name: line.label, exact: true });
  await radio.locator("..").click();
  await expect(radio).toBeChecked();
  const cells = await radio.locator("xpath=ancestor::tr").locator("td").allTextContents();
  assert.deepEqual(cells.map(amount), line.points.flatMap(p => [p.provider, p.report, p.delta]));
  const marks = await panel.locator(".pair svg rect").evaluateAll(nodes =>
    nodes.map(node => Number(node.dataset.value)));
  assert.deepEqual(marks, line.points.flatMap(p => [p.provider, p.report]));
  for (const [i, p] of line.points.entries()) {
    await panel.getByLabel("Source fiscal year").selectOption(String(i));
    const numbers = (await panel.locator(".equation").innerText()).match(/[+−]?[\d,.]+/g);
    assert.deepEqual(numbers.map(amount), [p.provider, p.report, p.delta]);
    await expect(panel.locator(".pair .refs a").nth(i)).toHaveAttribute("href",
      `https://www.sap.com/docs/download/investors/${p.year}/sap-${p.year}-integrated-report.pdf#page=${p.page}`);
  }
}

async function inspect(page) {
  await page.goto(url.href);
  const review = page.locator("#workarea .widget-sap_annual_review .sap-review").first();
  await expect(review).toBeVisible({ timeout: 20000 });
  await expect(page.getByRole("tree").first().getByText("Annual Review",{exact:true})).toBeVisible();
  await expect(review.locator(".legend")).toContainText("EUR million");
  for (const line of data.lines) await compare(review, line);
  await review.getByLabel("Display scale").selectOption("bn");
  await expect(review.locator(".legend")).toContainText("EUR billion");
  await expect(review.locator(".ledgers th").first()).toHaveText("EUR billion");
  for (const line of data.lines) {
    await compare(review, {...line,points:line.points.map(p=>({...p,
      provider:p.provider/1000, report:p.report/1000, delta:p.delta/1000}))});
  }
  await review.getByLabel("Display scale").selectOption("m");
  for (const [i, c] of data.checks.entries()) {
    const record = review.locator(".record > details").nth(i);
    await record.locator("summary").first().click();
    const steps = record.locator("details").first();
    await steps.locator("summary").first().click();
    await steps.locator("details summary").click();
    const values = await steps.locator("td").allTextContents();
    assert.equal(values.length, 16);
    assert.equal(values.map(amount).reduce((a,b) => a+b, 0), c.operating + c.sum_difference);
    await expect(record).toContainText(data.runs[i].fingerprint);
  }
}

try {
  const page = await browser.newPage({ viewport: {width: 1600, height: 1000}, serviceWorkers:"block" });
  await page.route("**/*", route => new URL(route.request().url()).origin === url.origin
    ? route.continue() : route.abort());
  await page.goto(url.origin + "/login");
  await expect(page.getByRole("img", {name:"QOpenBB", exact:true})).toBeVisible();
  await page.getByLabel("Email", {exact:true}).fill(process.env.OPENBB_ADMIN_EMAIL);
  await page.getByLabel("Password", {exact:true}).fill(process.env.OPENBB_ADMIN_PASSWORD);
  await page.getByRole("button", {name:"Login", exact:true}).click();
  await page.waitForURL(u => u.pathname.startsWith("/app"));
  await expect(page.locator("#tabs")).toBeVisible();
  await inspect(page);
  console.log("Verified 81 matrix cells, 54 bars, 27 equations and links, and 48 operating components.");
} finally {
  await browser.close();
}
