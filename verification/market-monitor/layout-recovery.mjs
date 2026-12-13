import assert from "node:assert/strict";
import { isDeepStrictEqual } from "node:util";
import { expect } from "@playwright/test";
import { activate } from "./monitor-page.mjs";

const sync = "/api/pro/dash/sync";
const button = (root, name) => root.getByRole("button", { name, exact: true });
const areas = ["monitor", "history", "source", "context", "verify"];

export function checkStack(panels, width) {
  assert.deepEqual(panels.map(p => p.area), areas);
  for (const [i, panel] of panels.entries()) {
    assert.ok(panel.width >= width * .9 && panel.width <= width + 1);
    assert.ok(Math.abs(panel.left - panels[0].left) <= 1 && panel.bottom > panel.top);
    if (i) assert.ok(panel.top >= panels[i - 1].bottom);
  }
}

export function checkAttribution(caption, inspected, observation, series) {
  const values = [series, observation.provider, observation.institution, observation.unit,
    observation.basis];
  if (typeof observation.currency === "string") values.push(observation.currency);
  for (const value of values) assert.ok(typeof value === "string" && value && caption.includes(value),
    "caption missing a signed source field");
  assert.ok(observation.observed && inspected.includes(observation.observed), "observation date missing");
}

async function narrow(root) {
  const panels = await root.locator(":scope > [data-area]").evaluateAll(nodes =>
    nodes.map(node => {
      const { left, width, top, bottom } = node.getBoundingClientRect();
      return { area: node.dataset.area, left, width, top, bottom };
    }).sort((a, b) => a.top - b.top));
  const width = await root.evaluate(el => el.clientWidth);
  checkStack(panels, width);
  return { width, panels: panels.map(p => p.area) };
}

async function attribution(root, bodies) {
  const history = root.locator(".monitor-history");
  const selected = root.locator('.monitor-source-row[aria-current="true"] button');
  const id = await selected.getAttribute("data-instrument");
  const date = await selected.getAttribute("data-observed");
  const observations = (await Promise.all(bodies)).flatMap(body => body?.observations ?? []);
  const row = observations.find(o => o.candidate.key === id && o.observed === date);
  assert.ok(row, "signed source observation missing");
  const label = id.split(":")[1];
  const caption = history.locator(":scope > div > span").filter({ hasText: label }).first();
  await caption.scrollIntoViewIfNeeded();
  await expect(caption).toBeInViewport({ ratio: .95 });
  checkAttribution(await caption.innerText(), await history.locator("[aria-live]").innerText(), row, label);
}

async function keyboardOverflow(page, dialog) {
  const controls = dialog.getByRole("group", { name: "Chart controls" });
  const summary = controls.locator("summary");
  await summary.focus();
  await page.keyboard.press("Enter");
  for (const command of ["Zoom in", "Zoom out", "Pan left", "Pan right", "Reset zoom"]) {
    await page.keyboard.press("Tab");
    await expect(button(controls, command)).toBeFocused();
    await expect(button(controls, command)).toBeEnabled();
    await page.keyboard.press("Enter");
  }
  await page.keyboard.press("Tab");
  await expect(button(controls, "Source table")).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(dialog.locator('.explore-evidence [role="gridcell"]:focus')).toBeInViewport();
}

async function denied(page, dialog, get, url) {
  const before = (await get(sync + "/owned")).owned;
  let attempts = 0;
  const deny = async route => {
    if (route.request().method() !== "POST") return route.fallback();
    attempts++;
    await route.fulfill({ status: 403, json: { detail: "Forbidden" } });
  };
  await page.route(url + sync, deny);
  try {
    await button(dialog, "Save as personal copy").click();
    await expect(dialog.getByRole("alert").filter({ hasText: /could not save|unable to save/i })).toBeVisible();
    assert.equal(attempts, 1);
    await expect(dialog.getByText("Open personal copy", { exact: true })).toHaveCount(0);
    const after = (await get(sync + "/owned")).owned;
    const contents = owned => Object.fromEntries(Object.entries(owned).map(([k, v]) => [k, v.content]));
    assert.ok(isDeepStrictEqual(contents(after), contents(before)), "owned dashboards changed on denial");
  } finally {
    await page.unroute(url + sync, deny);
  }
}

async function origin(root) {
  return {
    offsets: await root.locator(".monitor-body,.monitor-table").evaluateAll(nodes =>
      nodes.map(n => [n.scrollLeft, n.scrollTop])),
    ancestors: await root.evaluate(n => {
      const offsets = [];
      for (; n; n = n.parentElement) offsets.push([n.scrollLeft, n.scrollTop]);
      return offsets;
    }),
    instrument: await root.locator('.monitor-row[aria-current="true"] [data-row]').getAttribute("data-row"),
    window: await button(root, "Edit window").innerText(),
  };
}

async function investigation(page, root, get, url) {
  const trigger = button(root.locator('[data-area="history"]'), "Explore");
  await trigger.scrollIntoViewIfNeeded();
  await trigger.focus();
  await root.locator('.monitor-table,.monitor-body').evaluateAll(nodes => {
    const scrollable = nodes.find(n => n.scrollHeight > n.clientHeight + 8);
    if (scrollable) scrollable.scrollTop = Math.min(37, scrollable.scrollHeight - scrollable.clientHeight);
  });
  const before = await origin(root);
  assert.ok([...before.ancestors, ...before.offsets].some(([, y]) => y > 0), "need a scrolled origin");
  const tab = page.url();
  await page.keyboard.press("Enter");
  const dialog = page.locator("dialog.qopenbb-explore[open]");
  await dialog.waitFor();
  await keyboardOverflow(page, dialog);
  await denied(page, dialog, get, url);
  await button(dialog, "Return").click();
  await expect(dialog).toHaveCount(0);
  await expect(trigger).toBeFocused();
  assert.ok(page.url() === tab && isDeepStrictEqual(await origin(root), before), "return state changed");
}

async function failedRenderer(page) {
  // Inject a single DOM mount failure in the monitor plot. The signed rows stay intact.
  await page.evaluate(() => sessionStorage.setItem("qopenbb-layout-fault", "armed"));
  await page.addInitScript(() => {
    if (sessionStorage.getItem("qopenbb-layout-fault") !== "armed") return;
    const append = Node.prototype.appendChild;
    Node.prototype.appendChild = function (child) {
      if (this instanceof Element && this.matches(".monitor-chart")) {
        Node.prototype.appendChild = append;
        sessionStorage.removeItem("qopenbb-layout-fault");
        throw Error("Controlled chart mount failure");
      }
      return append.call(this, child);
    };
  });
  await page.reload();
  const root = await activate(page, "macro", false);
  await expect(root.getByRole("alert").filter({ hasText: "Chart unavailable" })).toBeVisible();
  assert.equal(await page.evaluate(() => sessionStorage.getItem("qopenbb-layout-fault")), null);
  const target = root.locator('.monitor-source-row[aria-current="false"] button').first();
  const date = await target.getAttribute("data-observed");
  await target.focus();
  await page.keyboard.press("Enter");
  const selected = root.locator('.monitor-source-row[aria-current="true"] button');
  await expect(selected).toHaveAttribute("data-observed", date);
  await expect(selected).toHaveAttribute("aria-pressed", "true");
  await expect(root.locator(".monitor-history [aria-live]")).toContainText(date);
}

export default async function trial(page, get, { PUBLIC_URL }) {
  page.setDefaultTimeout(15000);
  page.setDefaultNavigationTimeout(45000);
  const { owned } = await get(sync + "/owned");
  const monitor = Object.values(owned).find(item => item.content?.data?.name === "Market Monitor");
  assert.ok(monitor?.creator && monitor.is_shared === false);
  const widget = monitor.content.data.widgets.find(w => w.widgetId === "qopenbb_market_monitor" &&
    w.storage?.monitor?.role === "macro");
  assert.ok(widget);
  const bodies = [];
  const capture = response => {
    if (response.ok() && response.url() === PUBLIC_URL + "/modeling/v1/monitor/v1/evaluate") {
      bodies.push(response.json().catch(() => null));
    }
  };
  page.on("response", capture);
  try {
    await page.setViewportSize({ width: 390, height: 900 });
    await page.goto(PUBLIC_URL + "/app/" + monitor.content.index + "?tab=" + encodeURIComponent(widget.innerTab));
    const root = await activate(page, "macro", false);
    if (await page.getByText("Changelog", { exact: true }).filter({ visible: true }).count())
      await page.keyboard.press("Escape");
    const layout = await narrow(root);
    await attribution(root, bodies);
    await investigation(page, root, get, PUBLIC_URL);
    await failedRenderer(page);
    return { viewport: [390, 900], layout, attribution: "signed observation", keyboardOverflow: true,
      restoredFocusAndScroll: true, deniedSave: "controlled HTTP 403", sourceTableFallback: "controlled plot mount failure" };
  } finally {
    page.off("response", capture);
  }
}
