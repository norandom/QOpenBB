import assert from "node:assert/strict";
import { expect } from "@playwright/test";
import { settled } from "./monitor-page.mjs";

const symbols = ["DFII10", "T10YIE", "T10Y2Y", "DTWEXBGS", "STLFSI4", "NFCI"];
const button = (root, name) => root.getByRole("button", { name, exact: true });
const select = (root, id) => root.locator('[data-row="fred:' + id + '"]');
const cells = (root, id) => root.locator(".monitor-row").filter({ has: select(root.page(), id) }).locator("td");
const summary = root => root.locator(".monitor-controls button").filter({ hasText: "eligible" });
const fault = (page, value) => page.evaluate(code => { window.monitorProbe.fault = code; }, value);
const counts = page => page.evaluate(() => window.monitorProbe.counts);
const title = root => root.locator(".monitor-history strong");
const selected = "DFII10 713.42 Percent";

async function coverage(root) {
  await summary(root).click();
  const dialog = root.getByRole("dialog", { name: "Coverage" });
  await expect(dialog).toBeVisible();
  return dialog;
}

function report(dialog, id) {
  return dialog.locator("section").filter({ has: button(dialog.page(), "Retry " + id) });
}

async function withheld(root, id, reason, timeout = 5000) {
  await expect(select(root, id)).toHaveText(id);
  await expect(cells(root, id)).toHaveText([reason, "—", "—", "—", "—", "—", "—"], { timeout });
}

async function partial(page, root, faults, stage) {
  const other = cells(root, "T10YIE");
  await expect(other.nth(2)).toHaveText("2.75");
  const baseline = await other.allTextContents();
  const dialog = await coverage(root);
  const successful = report(dialog, "T10YIE").locator("p").first();
  const stamp = await successful.innerText();
  assert.match(stamp, /^Last success · \d{4}-.*Z$/);
  await expect(dialog).toContainText("DFII10 · unknown");
  const before = await counts(page);
  for (const code of faults) {
    stage("scoped " + code);
    await fault(page, code);
    await button(dialog, "Retry DFII10").click();
    const reason = code.replaceAll("_", " ");
    await expect(report(dialog, "DFII10")).toContainText(reason);
    await withheld(root, "DFII10", reason);
    await expect(root.locator(".monitor-source-row, .monitor-chart, .monitor-history strong")).toHaveCount(0);
    await expect(root).not.toContainText("713.42");
    await expect(other).toHaveText(baseline);
    await expect(successful).toHaveText(stamp);
    await expect(summary(root)).toHaveText("5/6 eligible · Issues");
    stage("retry " + code);
    await button(dialog, "Retry DFII10").click();
    await expect(title(root)).toHaveText(selected);
    await expect(summary(root)).toHaveText("6/6 eligible · Manual");
  }
  before["fred:DFII10"] += 2 * faults.length;
  assert.deepEqual(await counts(page), before);
  await button(dialog, "Close").click();
}

async function release(page, aborted) {
  await page.evaluate(() => {
    window.monitorProbe.release();
    delete window.monitorProbe.release;
  });
  await expect.poll(() => page.evaluate(() => window.monitorProbe.aborted)).toBe(aborted);
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));
}

async function delayed(page, root) {
  const dialog = await coverage(root);
  await fault(page, "late");
  await button(dialog, "Retry DFII10").click();
  await withheld(root, "DFII10", "Updating", 1000);
  await expect(root).not.toContainText("713.42");
  await page.waitForFunction(() => !!window.monitorProbe.release);
  await button(dialog, "Close").click();
  await select(root, "T10YIE").click();
  await settled(root);
  await expect(title(root)).toHaveText("T10YIE 2.75 Percent");
  await release(page, true);
  await expect(title(root)).toHaveText("T10YIE 2.75 Percent");
  await expect(root).not.toContainText("936.71");
  await expect(cells(root, "DFII10").nth(2)).toHaveText("713.42");
  await select(root, "DFII10").click();
  await settled(root);
  await expect(title(root)).toHaveText(selected);
}

async function schedule(page, root, stage) {
  const dialog = await coverage(root);
  const interval = dialog.getByLabel("Refresh interval");
  const stamp = report(dialog, "DFII10").locator("p").first();
  const prior = await stamp.innerText();
  await interval.selectOption("90000");
  await expect(summary(root)).toHaveText("6/6 eligible · 90s");
  const before = await counts(page);
  await button(dialog, "Retry DFII10").click();
  assert.deepEqual(await counts(page), before);
  stage("scheduled refresh");
  await fault(page, "hold");
  await page.clock.fastForward(91000);
  await page.waitForFunction(() => !!window.monitorProbe.release);
  await expect(summary(root)).toContainText("Updating");
  await withheld(root, "DFII10", "Updating");
  await expect(stamp).toHaveText(prior);
  stage("overlap");
  await page.clock.fastForward(91000);
  await button(dialog, "Retry DFII10").click();
  await release(page, false);
  await expect(summary(root)).toHaveText("6/6 eligible · 90s");
  await expect(stamp).not.toHaveText(prior);
  const advanced = await counts(page);
  assert.equal(advanced["fred:DFII10"], before["fred:DFII10"] + 1);
  assert.equal(advanced["fred:T10YIE"], before["fred:T10YIE"] + 2);
  stage("pause");
  await button(dialog, "Pause").click();
  await expect(summary(root)).toHaveText("6/6 eligible · Paused");
  await page.clock.fastForward(181000);
  assert.deepEqual(await counts(page), advanced);
  stage("resume");
  await button(dialog, "Resume").click();
  await expect(summary(root)).toHaveText("6/6 eligible · 90s");
  const resumed = await counts(page);
  for (const id of Object.keys(advanced)) assert.equal(resumed[id], advanced[id] + 1);
  await interval.selectOption("0");
  await button(dialog, "Close").click();
}

async function revoke(page, root) {
  const dialog = await coverage(root);
  await fault(page, "revoked");
  await button(dialog, "Retry DFII10").click();
  await expect(summary(root)).toHaveText("0/6 eligible · Sign in");
  await expect(dialog.getByRole("button", { name: /^Retry / })).toHaveCount(0);
  await button(dialog, "Close").click();
  for (const id of symbols) await withheld(root, id, "access denied");
  await expect(root.locator(".monitor-chart, .monitor-source-row, .monitor-history strong")).toHaveCount(0);
  await expect(button(root, "Export selection")).toHaveCount(0);
  await expect(root).not.toContainText(/713\.42|936\.71|2\.75/);
}

export async function exercise(page, root, stage) {
  stage("restricted export");
  await button(root, "Export selection").click();
  await expect(root).toContainText("Blocked · check access and refresh");
  assert.equal(await page.evaluate(() => window.monitorProbe.exports), 1);
  const faults = ["missing_credentials", "authentication", "throttling", "timeout", "entitlement"];
  await partial(page, root, faults, stage);
  stage("late response");
  await delayed(page, root);
  stage("refresh floor");
  await schedule(page, root, stage);
  stage("revoked display");
  await revoke(page, root);
  return { faults, recovered: faults.length, unaffectedTimestamp: true, lateDiscarded: true,
    floorMs: 90000, overlapPrevented: true, pauseAndResume: true, restrictedExport: "blocked",
    retainedIdentities: symbols.length, revokedValues: 0 };
}
