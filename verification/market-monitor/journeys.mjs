import { diagnostics } from "../diagnostics.ts";
import { access, mkdir, readFile, realpath } from "node:fs/promises";
import { resolve, basename } from "node:path";
import { monitorFixture as installRoutes } from "./tests/journey_routes.mjs";
import {
  follow,
  originRemoval,
  logoutPending,
} from "./tests/journey_companions.mjs";
import { expectedSourceWrite } from "./tests/journey_writes.mjs";
import {
  press,
  choose,
  checkDashboardWidgetMenu,
  checkOpening,
  switchPickerTheme,
  visiblePlot,
  tabTo,
  keyboardButton,
} from "./tests/journey_controls.mjs";
import { saveCopy, replay } from "./tests/journey_personal.mjs";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { chromium, expect } from "@playwright/test";
import { add, button, row } from "./equities-ui.mjs";
import { activate, changeWindow, settled } from "./monitor-page.mjs";
import { isolatedPage, targetOrigin } from "./preflight.mjs";

const origin = targetOrigin(process.argv[2], process.env.PUBLIC_URL);
const prefix = origin + "/modeling/v1/monitor/v1/";
const period = {
  start: "2026-12-01",
  end: "2026-12-11",
  cutoff: "2026-12-11T23:00:00Z",
  zone: "America/New_York",
};
const candidate = await realpath(process.argv[3]);
assert.match(candidate, /^\/tmp\/qopenbb-explore-[a-zA-Z0-9_]+$/);
const owner = JSON.parse(
  await readFile(resolve(candidate, "owner.json"), "utf8"),
);
assert.equal(owner.project, basename(candidate));
assert.equal(owner.port, Number(new URL(origin).port));
const container = owner.project + "-workspace-1";
const info = JSON.parse(
  execFileSync("docker", ["inspect", container], { encoding: "utf8" }),
)[0];
assert.ok(info.State.Running && info.Image === owner.images[0]);
await assert.rejects(access(resolve(candidate, "development.json")), {
  code: "ENOENT",
});
const data = resolve(candidate, "data/workspace");
const setup = resolve(candidate, "deploy/setup");
assert.equal(await realpath(data), data);
assert.equal(await realpath(setup), setup);
assert.deepEqual(
  info.Mounts.map((m) => [m.Destination, m.Source, m.Type, m.RW]).sort(),
  [
    ["/data", data, "bind", true],
    ["/opt/qopenbb-setup", setup, "bind", false],
  ],
);
assert.equal(
  info.Config.Labels["com.docker.compose.project.working_dir"],
  candidate,
);
assert.deepEqual(info.NetworkSettings.Ports["3000/tcp"], [
  { HostIp: "127.0.0.1", HostPort: String(owner.port) },
]);
const output = process.env.JOURNEY_EVIDENCE_DIR;
if (output) await mkdir(output, { recursive: true });
async function capture(locator, name) {
  if (output)
    await locator.screenshot({
      path: resolve(output, name + ".png"),
      animations: "disabled",
    });
}
const browser = await chromium.launch();
const page = await isolatedPage(browser, origin, { width: 1600, height: 1000 });
page.setDefaultTimeout(12000);
const cache = new Map();
const natives = [];
const monitorFixture = (page) => installRoutes(page, prefix, natives, cache);
const exceptions = [];
const mutations = [];
const reads = [];
const sourceEdits = [];
let sourceId;
let deliberate;
let expectedSource;
let writeFailure;
async function roleEdit(root, role) {
  deliberate = { role };
  try {
    await activate(page, role);
    await flushMonitor();
  } finally {
    deliberate = undefined;
  }
}
async function flushMonitor() {
  const reading = page
    .waitForResponse(
      (r) =>
        new URL(r.url()).pathname === "/api/pro/dash/sync/shared" && r.ok(),
      { timeout: 1500 },
    )
    .catch(() => undefined);
  await page.evaluate(() => window.dispatchEvent(new Event("beforeunload")));
  await reading;
}
async function selectListing(root, id) {
  deliberate = { listing: id };
  try {
    await press(row(root, id));
    await settled(root);
    await flushMonitor();
  } finally {
    deliberate = undefined;
  }
}
function observe(page) {
  page.on("pageerror", () => exceptions.push("pageerror"));
  page.on("request", (r) => {
    if (
      new URL(r.url()).pathname === "/api/pro/dash/sync" &&
      r.method() === "POST"
    ) {
      const ids = Object.keys(r.postDataJSON().items);
      mutations.push(ids);
      if (deliberate) {
        try {
          assert.deepEqual(ids, [sourceId]);
          const actual = r.postDataJSON().items[sourceId];
          expectedSourceWrite(expectedSource, actual, deliberate);
          expectedSource = actual;
          sourceEdits.push(ids);
        } catch (error) {
          writeFailure = error.message.startsWith("Source write differed")
            ? error.message
            : "Dashboard write exceeded the explicit monitor edit";
        }
      }
    }
  });
  page.on("response", (r) => {
    if (new URL(r.url()).pathname === "/api/pro/dash/sync/owned" && r.ok())
      reads.push(r);
  });
}
async function enterShell(target) {
  await target.goto(origin + "/app");
  const dashboard = target.getByText("Market Monitor", { exact: true }).first();
  const first = target.getByPlaceholder("Enter your first name");
  await dashboard.or(first).first().waitFor({ timeout: 30000 });
  if (await first.isVisible()) {
    await first.fill("Journey");
    await target.getByPlaceholder("Enter your last name").fill("Analyst");
    await button(target, "Continue").click();
  }
  const changelog = target.getByRole("dialog").filter({ hasText: "Changelog" });
  await target.addLocatorHandler(changelog, () =>
    button(changelog, "Close").click(),
  );
  await dashboard.waitFor();
}
async function addFiscalSeries(dialog, page, capture) {
  await keyboardButton(button(dialog, "Add data"));
  const incompatible = dialog.getByRole("button", {
    name: /^basic_earnings_per_share ·/,
  });
  await expect(incompatible).toBeDisabled();
  await expect(incompatible).toHaveAccessibleDescription(
    /units, currency, scale or reporting basis differ/,
  );
  const gross = dialog.getByRole("button", { name: /^gross_profit ·/ });
  await expect(gross).toHaveAccessibleDescription("Add series to chart");
  await switchPickerTheme(dialog, gross);
  await keyboardButton(gross);
  const alignment = dialog.getByRole("region", { name: "Series alignment" });
  await expect(alignment).toContainText("2 matched");
  const plotted = dialog.getByRole("region", { name: "Series sources" });
  await expect(plotted.locator("summary strong")).toHaveText([
    "MSFT · revenue",
    "MSFT · gross_profit",
  ]);
  const fiscalRows = dialog
    .locator(".ag-row")
    .filter({ has: dialog.page().locator("[role=gridcell][col-id=period]") });
  for (const [day, revenue, profit] of [
    ["2025-06-30", "7", "4"],
    ["2024-06-30", "3", "2"],
  ]) {
    const sameDate = fiscalRows.filter({
      has: page.getByRole("gridcell", { name: day, exact: true }),
    });
    await expect(
      sameDate
        .locator('[col-id*="gross_profit"]')
        .filter({ hasText: new RegExp("^" + profit + "$") }),
    ).toHaveCount(1);
    await expect(
      sameDate
        .locator('[col-id*="revenue"]')
        .filter({ hasText: new RegExp("^" + revenue + "$") }),
    ).toHaveCount(1);
  }
  await visiblePlot(dialog);
  await capture(dialog, "two-fiscal-series");
  return alignment;
}

async function revisitRevenue(dialog, alignment) {
  const path = dialog.getByRole("list", { name: "Breadcrumbs" });
  await expect(path).toContainText("Market Monitor");
  await expect(path).toContainText("MSFT");
  await expect(path).toContainText("revenue");
  await keyboardButton(
    path.getByRole("button", { name: /^Income · Current data$/ }),
  );
  await choose(page, "ratios");
  await expect(dialog.getByRole("grid")).toBeVisible();
  const branches = dialog.getByRole("combobox", { name: "Branches" });
  await expect(branches).toContainText(/revenue/);
  await expect(branches).toContainText(/Ratios/);
  await tabTo(branches);
  await branches.press("ArrowDown");
  await expect(alignment).toContainText("1 matched");
}

async function revenueBranch() {
  await choose(page, "Income", "5");
  await keyboardButton(button(page, "Open separate current-data view"));
  const dialog = page.getByRole("dialog", { name: "Temporary investigation" });
  await expect(dialog.getByRole("grid")).toBeVisible();
  await choose(page, "chart-editor");
  await keyboardButton(button(dialog, "Grouped Bar"));
  await expect(button(dialog, "Grouped Bar. Selected")).toBeVisible();
  const start = dialog.getByLabel("start", { exact: true });
  await tabTo(start);
  await start.fill("2020-01-01");
  const periods = dialog.locator('[role="gridcell"][col-id="period"]');
  await keyboardButton(button(dialog, "Source table"));
  await expect(periods.first()).toBeFocused();
  await page.keyboard.press("Enter");
  const exploreRows = button(dialog, "Add data");
  await tabTo(exploreRows);
  const chartScroll = await dialog.evaluate((el) => el.scrollTop);
  await exploreRows.press("Enter");
  await choose(page, "dated-evidence");
  const evidence = dialog.getByRole("table", {
    name: "Selected source observations",
  });
  await expect(evidence).toContainText("revenue");
  await expect(evidence).toContainText("2025-06-30");
  await expect(evidence).not.toContainText("2024-06-30");
  await evidence
    .getByRole("cell", { name: "7", exact: true })
    .evaluate((el) => el.scrollIntoView({ block: "center", inline: "center" }));
  await capture(
    dialog.getByRole("region", { name: "Selected source observations" }),
    "selected-revenue",
  );
  await keyboardButton(button(dialog, "Back"));
  await expect(start).toHaveValue("2020-01-01");
  await expect(button(dialog, "Add data")).toBeFocused();
  assert.equal(await dialog.evaluate((el) => el.scrollTop), chartScroll);
  await expect(
    dialog.locator('.ag-row[aria-selected="true"] [col-id="period"]'),
  ).toHaveText("2025-06-30");
  const alignment = await addFiscalSeries(dialog, page, capture);
  // Check the installed filter popup separately after completing the keyboard-only
  // watchlist → income → revenue → selected evidence → back traversal.
  await button(dialog, "Filter Period").click();
  await page
    .getByLabel("Filter Value", { exact: true })
    .first()
    .fill("2025-06-30");
  await expect(periods).toHaveText(["2025-06-30", "2025-06-30"]);
  await periods.first().click();
  await revisitRevenue(dialog, alignment);
  await expect(start).toHaveValue("2020-01-01");
  await expect(button(dialog, "Grouped Bar. Selected")).toBeVisible();
  return dialog;
}
try {
  observe(page);
  await monitorFixture(page);
  await enterShell(page);
  await page.getByText("Market Monitor", { exact: true }).first().click();
  console.log("Dashboard opened");
  const root = await activate(page, "equities");
  console.log("Equities mounted");
  await changeWindow(page, period);
  console.log("Source window applied");
  const listings = {};
  for (const ticker of ["MSFT", "AAPL"]) {
    const existing = root
      .locator(".monitor-row [data-row]")
      .filter({ hasText: ticker });
    listings[ticker] = (await existing.count())
      ? await existing.getAttribute("data-row")
      : (await add(root, prefix + "resolve", ticker)).key;
  }
  await press(row(root, listings.MSFT));
  await settled(root);
  const trigger = button(
    root.locator('.monitor-row[aria-current="true"]'),
    "Explore",
  );
  // Flush deliberate watchlist/window setup through the application's normal unload handler.
  // This separates a subsequent periodic sync of those edits from investigation traffic.
  sourceId = new URL(page.url()).pathname.split("/").pop();
  await flushMonitor();
  const log = await diagnostics(page.context(), page);
  const baseline = mutations.length;
  const scroll = () =>
    root
      .locator(".monitor-table,.monitor-body")
      .evaluateAll((nodes) => nodes.map((el) => [el.scrollTop, el.scrollLeft]));
  const sourceScroll = await scroll();
  await checkDashboardWidgetMenu(page);
  await keyboardButton(trigger);
  const themeGeometry = await checkOpening(
    page,
    trigger,
    capture,
    scroll,
    sourceScroll,
    listings.MSFT,
  );
  const dialog = await revenueBranch();
  console.log("Revenue, evidence and Ratios sibling verified");
  assert.equal(mutations.length, baseline);
  const { path, source } = await saveCopy(dialog, { mutations, reads });
  expectedSource = source;
  console.log("Explicit save and private owner readback verified");
  await follow(root, listings, dialog, { selectListing, capture, period });
  await log.close();
  assert.deepEqual(log.events, []);
  assert.equal(writeFailure, undefined);
  assert.equal(mutations.length - baseline - sourceEdits.length, 1);
  assert.deepEqual(exceptions, []);
  console.log("Journey CDP events", JSON.stringify(log.events));
  await selectListing(root, listings.MSFT);
  await originRemoval(root, roleEdit);
  await logoutPending(root);
  await page.context().close();
  assert.equal(writeFailure, undefined);
  assert.equal(mutations.length - baseline - sourceEdits.length, 1);
  const replayWrites = mutations.length;
  await replay(path, { browser, origin, observe, monitorFixture, natives });
  assert.equal(mutations.length, replayWrites);
  assert.deepEqual(exceptions, []);
  const nativeReads = {};
  for (const [dataset, symbol] of natives) {
    if (!["MSFT", "AAPL"].includes(symbol)) continue;
    const key = dataset + "/" + symbol;
    nativeReads[key] = (nativeReads[key] ?? 0) + 1;
  }
  console.log(
    JSON.stringify({
      chromium: browser.version(),
      workers: 1,
      fixture: "synthetic gateway and native provider envelopes",
      implicitDashboardWrites: 0,
      explicitPrivateSaves: 1,
      freshReplay: true,
      nativeEditorThemes: 2,
      themeGeometry,
      compatibleSeries: ["revenue", "gross_profit"],
      blockedSeries: "basic_earnings_per_share",
      returnedDuringPendingResponses: true,
      unmountedOriginDuringPendingResponses: true,
      logoutDuringPendingResponses: true,
      explicitSourceSyncs: sourceEdits.length,
      nativeReads,
      image: info.Image,
    }),
  );
} catch (error) {
  console.error(error.message.split("Call log:")[0].slice(0, 500));
  process.exitCode = 1;
} finally {
  await browser.close();
}
