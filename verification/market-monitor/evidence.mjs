import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { expect } from "@playwright/test";
import { activate, changeWindow, settled } from "./monitor-page.mjs";
import { period, reconstruct } from "./macro-check.mjs";
import { audit, examples, expectedExport, level, simulated, redistribution } from "./evidence-check.mjs";
import { withSession } from "./session.mjs";

const viewport = { width: 1440, height: 784 };
const guide = readFileSync(new URL("../../docs/market-monitor-methods.md", import.meta.url));
const windowDates = period("DFII10");
const button = (root, name) => root.getByRole("button", { name, exact: true });
const watch = root => root.locator('.monitor-row[aria-current="true"]');
const chart = root => root.locator(".monitor-chart canvas").first();

// Observe the real canvas commands after transforms, including rich-text hover.
// Browser-local state dies with the isolated context.
function observe() {
  const proto = CanvasRenderingContext2D.prototype;
  const records = new WeakMap();
  window.monitorPaint = canvas => records.get(canvas);
  for (const method of ["clearRect", "arc", "fillText"]) {
    const draw = proto[method];
    proto[method] = function (...args) {
      const result = draw.apply(this, args);
      const canvas = this.canvas;
      if (!canvas.closest(".monitor-chart")) return result;
      if (!records.has(canvas) || method === "clearRect") records.set(canvas, { marks: [], ticks: [] });
      const { marks, ticks } = records.get(canvas);
      if (method === "clearRect") return result;
      const [x, y] = method === "arc" ? args : args.slice(1);
      const point = this.getTransform().transformPoint({ x, y });
      const py = point.y * canvas.clientHeight / canvas.height;
      if (method === "arc") marks.push([point.x * canvas.clientWidth / canvas.width, py]);
      else ticks.push([String(args[0]), py]);
      return result;
    };
  }
}

export function checkPaint({ ticks, marks }, values) {
  for (const day of [windowDates.start, windowDates.end]) assert.ok(ticks.some(([label]) => label === day));
  const axis = ticks.filter(([label]) => /^-?[\d,]+(\.\d+)?$/.test(label))
    .map(([label, y]) => [Number(label.replaceAll(",", "")), y]).sort(([a], [b]) => a - b);
  assert.ok(axis.length >= 2);
  const [low, bottom] = axis[0];
  const [high, top] = axis.at(-1);
  assert.ok(high > low && bottom > top);
  const yAt = n => bottom - (n - low) * (bottom - top) / (high - low);
  for (const [value, y] of axis) assert.ok(Math.abs(yAt(value) - y) < 2);
  assert.equal(marks.length, values.length);
  marks.sort(([a], [b]) => a - b);
  const step = (marks.at(-1)[0] - marks[0][0]) / (marks.length - 1);
  assert.ok(step > 0);
  for (const [i, [x, y]] of marks.entries()) {
    assert.ok(Math.abs(x - marks[0][0] - i * step) < 2);
    assert.ok(Math.abs(yAt(values[i]) - y) < 2);
  }
  return marks;
}

async function points(root, rows, scale, stage) {
  const expected = rows.map(o => level(o, scale));
  const cells = root.locator(".monitor-source-row");
  await expect(cells).toHaveCount(rows.length);
  for (const [i, row] of rows.entries()) {
    const item = cells.nth(rows.length - 1 - i);
    const { label, tooltip, unit } = expected[i];
    const plotted = scale === "native" ? (label === row.amount ? "" : label) : label + " " + unit;
    await expect(item.locator("th, td")).toHaveText([row.observed, row.amount, "Percent", "DFII10", plotted]);
    await expect(item.locator("button")).toHaveAttribute("aria-label", tooltip);
  }
  const last = expected.at(-1);
  await expect(watch(root).locator("td").nth(1)).toHaveText(last.unit);
  await expect(watch(root).locator("td").nth(2)).toHaveText(last.label);
  await expect(watch(root).getByRole("img")).toHaveAttribute("aria-label", expected.map(p => p.value).join(", "));
  stage(scale + " axes and marks");
  const canvas = chart(root);
  await expect(canvas).toBeVisible();
  const paint = () => canvas.evaluate(c => window.monitorPaint(c));
  await expect.poll(async () => (await paint())?.marks.length).toBe(rows.length);
  const marks = checkPaint(await paint(), expected.map(p => p.value));
  for (const [i, [x, y]] of marks.entries()) {
    stage(scale + " hover " + i);
    const offsets = [[0, 0], [1, 0], [0, 1], [-1, 0], [0, -1]];
    const box = await canvas.boundingBox();
    await expect.poll(async () => {
      const [dx, dy] = offsets.shift() ?? [0, 0];
      await root.page().mouse.move(Math.round(box.x + x) + dx, Math.round(box.y + y) + dy);
      return root.locator(".monitor-chart canvas").evaluateAll((cs, text) =>
        cs.some(c => window.monitorPaint(c)?.ticks.some(([t]) => t === text)), expected[i].tooltip);
    }, { intervals: [100, 150, 200] }).toBe(true);
  }
  const [x, y] = marks[1];
  stage(scale + " point selection");
  await canvas.click({ position: { x, y } });
  await expect(root.locator(".monitor-source-row[aria-current=true] button")).toHaveText(rows[1].observed);
  await expect(root.locator(".monitor-history")).toContainText("Inspected · " + rows[1].observed);
  await expect(root.locator(".monitor-history strong")).toHaveText("DFII10 " + expected[1].label + " " + last.unit);
  await expect(root.locator(".monitor-inspector strong")).toHaveText(expected[1].substitution);
  await expect(button(root, "Edit window")).toContainText("AS OF " + windowDates.cutoff + " UTC");
}

async function dialogs(root, data, info, stage) {
  const f = data.findings.find(f => f.mark.measure === "previous.rate_bp");
  const substitution = f.expression + " ≈ " + info.previous.split(" from ")[0];
  await expect(root.locator(".monitor-inspector strong")).toHaveText(substitution);
  await expect(watch(root).locator("td").nth(3)).toHaveText(info.previous);
  await expect(watch(root).locator("td").nth(4)).toHaveText(info.window);
  for (const [i, name] of ["Source rows", "Method", "Checks"].entries()) {
    stage("verify " + name);
    await button(root, "[" + (i + 1) + "] " + name).click();
    const dialog = root.getByRole("dialog", { name, exact: true });
    await expect(dialog).toContainText("Method v1 · SHA-256 " + data.guide_sha256);
    if (i === 0) {
      const articles = dialog.locator("article");
      await expect(articles).toHaveCount(2);
      for (const [index, o] of info.rows.slice(-2).entries()) {
        const part = articles.nth(index);
        await expect(part).toContainText(o.operation + " · DFII10 · native · Daily");
        await expect(part).toContainText(o.observed + " · " + o.zone + " · " + o.amount + " Percent × 1");
        await expect(part).toContainText("Operand " + o.key + " · conversion factor 100");
        await expect(part).toContainText("Source revision " + (o.revision ?? o.content_sha256));
      }
    } else if (i === 1) {
      await expect(dialog.locator("pre")).toBeVisible();
      assert.equal(await dialog.locator("pre").textContent(), guide.toString());
    } else {
      await expect(dialog).toContainText(substitution);
      await expect(dialog).toContainText("Source validated · arithmetic checked · freshness " + info.timing);
      await expect(dialog).toContainText("rate_bp · result " + f.value + " · Independent " + f.independent);
      await expect(dialog).toContainText("Residual " + f.residual + " · Tolerance 0");
      await expect(dialog).toContainText("Revision " + data.revision);
    }
    await button(dialog, "Close").click();
  }
}

async function capture(root, url, action) {
  const page = root.page();
  const [response] = await Promise.all([
    page.waitForResponse(r => r.url() === url && r.request().postDataJSON().selected === "fred:DFII10",
      { timeout: 90000 }), action(),
  ]);
  assert.equal(response.status(), 200);
  await settled(root);
  return [response.request().postDataJSON(), await response.json()];
}

async function corruption(root, url, stage) {
  const page = root.page();
  let mutate;
  await page.route(url, route => {
    const req = route.request().postDataJSON();
    if (req.selected !== "fred:DFII10") return route.fallback();
    const data = simulated(req);
    mutate?.(data);
    return route.fulfill({ json: data });
  });
  await root.locator(".monitor-controls button").filter({ hasText: "eligible" }).click();
  const dialog = root.getByRole("dialog", { name: "Coverage" });
  const refresh = () => capture(root, url, () => button(dialog, "Retry DFII10").click());
  let recovered;
  const cases = {
    calculation: d => d.findings[0].value = "999",
    substitution: d => d.findings[0].expression = "incorrect",
    factor: d => d.findings[0].operands[0].factor = "1",
    source: d => d.observations[3].amount = "0",
    method: d => d.capabilities.find(c => c.dimension === "method").evidence_revision = "0".repeat(64),
  };
  for (const [name, change] of Object.entries(cases)) {
    stage("suppression " + name);
    mutate = change;
    const [req, data] = await refresh();
    assert.throws(() => audit(req, data, guide, "native"));
    await expect(watch(root).locator("td").nth(3)).toHaveText("—");
    await expect(root.locator('[data-area="context"]')).toContainText("previous change unavailable · consistency defect");
    await expect(root.locator(".monitor-inspector")).not.toContainText("previous.rate_bp");
    await expect(root.locator(".monitor-source-row")).toHaveCount(5);
    mutate = undefined;
    stage("recovery " + name);
    recovered = await refresh();
    const [request, clean] = recovered;
    audit(request, clean, guide, "native");
    await expect(watch(root).locator("td").nth(3)).toHaveText("+7000000000.00 bp from 2026-12-09");
  }
  await button(dialog, "Close").click();
  return recovered;
}

async function exportsAndScales(root, url, req, data, stage) {
  const page = root.page();
  let output;
  let request;
  await page.route(url, route => {
    request = route.request().postDataJSON();
    return route.fulfill({ json: output });
  });
  const downloads = [];
  page.on("download", item => downloads.push(item));
  const send = button(root, "Export selection");
  for (const scale of ["native", "million", "billion"]) {
    stage(scale + " table");
    if (scale !== "native") {
      await button(root, "Filter").click();
      const filter = root.getByRole("dialog", { name: "Filter" });
      await filter.getByLabel("Scale").selectOption(scale);
      await button(filter, "Close").click();
    }
    await points(root, data.observations, scale, stage);
    stage(scale + " export");
    output = expectedExport(data, scale);
    output.rows[0].amount = "999";
    await send.click();
    await expect(root.locator(".monitor-inspector [role=status]")).toHaveText("Blocked · check access and refresh");
    assert.deepEqual(request, { request: req, expected_revision: data.revision, scale, scope: "monitor" });
    output = expectedExport(data, scale);
    const [file] = await Promise.all([page.waitForEvent("download"), send.click()]);
    assert.equal(file.suggestedFilename(), "monitor-monitor-" + scale + ".json");
    try {
      audit(req, data, guide, scale, JSON.parse(readFileSync(await file.path(), "utf8")));
    } finally {
      await file.delete();
    }
  }
  assert.equal(downloads.length, 3);
}

export async function run(origin, session = withSession) {
  let phase = "session";
  const stage = value => { phase = value; };
  try {
    return await session(origin, viewport, async (page, chromium) => {
      stage("guide");
      const worked = examples(guide);
      await page.evaluate(observe);
      stage("sidebar");
      const dialog = page.getByRole("dialog").filter({ hasText: "Changelog" });
      await page.addLocatorHandler(dialog, () => button(dialog, "Close").click());
      await page.getByRole("tree").first().getByText("Market Monitor", { exact: true }).click({ timeout: 15000 });
      const root = await activate(page, "macro", false);
      const api = origin + "/modeling/v1/monitor/v1/";
      stage("live evaluation");
      const [req, data] = await capture(root, api + "evaluate", () => changeWindow(page, windowDates));
      stage("live reconstruction");
      const live = audit(req, data, guide, "native");
      const liveExport = redistribution(data);
      const info = reconstruct("DFII10", data);
      await dialogs(root, data, info, stage);
      stage("live source table");
      await points(root, info.rows, "native", stage);
      const [request, clean] = await corruption(root, api + "evaluate", stage);
      await exportsAndScales(root, api + "export", request, clean, stage);
      stage("diagnostics and logout");
      return { chromium, viewport, period: windowDates, live, worked, liveExport,
        synthetic: { scales: ["native", "million", "billion"], downloads: 3, corruptionsRecovered: 5 } };
    });
  } catch {
    return { failed: phase };
  }
}

if (import.meta.main) {
  const result = await run(process.argv[2]);
  if (result.failed) {
    console.error("Evidence check failed during " + result.failed);
    process.exitCode = 1;
  } else console.log(JSON.stringify(result));
}
