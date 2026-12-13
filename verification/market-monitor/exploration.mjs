import { checkInstalled } from "./catalog.mjs";
import contract from "../../contracts/consumers/monitor-v1.json" with { type: "json" };
import { acquireCounters, fileObserver, watchBrowser } from "./exploration-counters.mjs";
import { isolatedPage, targetOrigin } from "./preflight.mjs";
import { withSession } from "./session.mjs";

const ownedPath = "/api/pro/dash/sync/owned";
const monitor = "/modeling/v1/monitor/v1/";
const discovery = monitor + "capabilities";
const resolve = monitor + "resolve";
const { schema_version, guide_sha256, schemas_sha256 } = contract;
const pins = { schema_version, guide_sha256 };
const appNames = [
  "Annual Review", "Company Research", "Events and Documents", "FRED", "Market Monitor",
  "QOpenBB Historical Chart Gallery - January 2025", "QOpenBB starter",
];
const routeBindings = [
  ["equity_price_historical_fmp_obb", "fmp", "/api/v1/equity/price/historical", "QOpenBB starter"],
  ["economy_fred_series_fred_obb", "fred", "/api/v1/economy/fred_series", "FRED"],
  ["news_company_fmp_obb", "fmp", "/api/v1/news/company", "QOpenBB starter"],
];
const viewport = { width: 1440, height: 784 };

function requireCheck(ok) {
  if (!ok) throw new Error("Exploration precondition failed");
}

function routeBinding([id, provider, endpoint, appName], apps, widgets) {
  const widget = widgets[id];
  requireCheck(widget?.endpoint === endpoint && Array.isArray(widget.source) &&
    widget.source.includes(provider.toUpperCase()) &&
    widget.params?.some(param => param.paramName === "provider" && param.value === provider));
  const app = apps.find(app => app.name === appName);
  requireCheck(app && Object.values(app.tabs).some(tab => tab.layout.some(
    item => item.i === id && (item.state?.params?.provider ?? provider) === provider,
  )));
  return { widget: id, provider, endpoint, app: appName };
}

export function inventory(owned, apps, widgets) {
  const dashboards = Object.entries(owned).filter(([, { content }]) =>
    content?.isFolder === false && content.data?.type === "template" &&
    content.data.name !== "Saved model output");
  requireCheck(dashboards.length === appNames.length);
  for (const name of appNames) {
    const matches = dashboards.filter(([, row]) => row.content.data.name === name);
    requireCheck(matches.length === 1);
    const [key, row] = matches[0];
    requireCheck(row.creator === true && row.is_shared === false && row.content.index === key);
  }
  return { apps: [...appNames], routes: routeBindings.map(binding => routeBinding(binding, apps, widgets)) };
}

async function browserRequest(page, path, headers, payload) {
  return page.evaluate(async ({ path, headers, payload }) => {
    const response = await fetch(path, {
      method: payload ? "POST" : "GET",
      headers: payload ? { ...headers, "Content-Type": "application/json" } : headers,
      body: payload ? JSON.stringify(payload) : undefined,
      cache: "no-store",
      credentials: "omit",
      redirect: "error",
    });
    return { status: response.status, body: headers && response.ok ? await response.json() : null };
  }, { path, headers, payload });
}

function pinned(response) {
  return response?.schema_version === schema_version && response.guide_sha256 === guide_sha256;
}

export async function resolveEvidence(page, origin, headers, observe) {
  requireCheck(typeof observe === "function");
  const finish = await acquireCounters(observe);
  const browser = watchBrowser(page, origin, [resolve]);
  try {
    const { status, body } = await browserRequest(page, resolve, headers, {
      ...pins, text: "MSFT", role: "equities", limit: 1,
    });
    requireCheck(status === 200 && pinned(body) && body.candidates?.length === 1);
    const [listing] = body.candidates;
    requireCheck(listing.kind === "listing" && listing.provider === "fmp" && listing.ticker === "MSFT");
    const calls = await finish();
    const browserResolveRequests = browser.snapshot()[resolve];
    requireCheck(browserResolveRequests === 1 && calls.counts.fmp === 2 && calls.counts.fred === 0);
    return { ticker: "MSFT", browserResolveRequests,
      acquisitions: { boundary: "monitor-analytics-to-data-api", ...calls } };
  } finally {
    browser.close();
  }
}

async function anonymous(page, origin) {
  const anonymousPage = await isolatedPage(page.context().browser(), origin, viewport);
  try {
    await anonymousPage.goto(origin + "/login");
    for (const path of [ownedPath, discovery]) {
      requireCheck((await browserRequest(anonymousPage, path)).status === 401);
    }
    return { owned: 401, monitor: 401 };
  } finally {
    await anonymousPage.context().close();
  }
}

async function readInventory(page, headers) {
  const responses = await Promise.all(
    [ownedPath, "/data/apps.json", "/data/widgets.json", discovery].map(path => browserRequest(page, path, headers)),
  );
  requireCheck(responses.every(response => response.status === 200));
  const [owned, apps, widgets, capabilities] = responses.map(response => response.body);
  requireCheck(pinned(capabilities) && capabilities.schemas_sha256 === schemas_sha256 &&
    ["evaluate", "export", "resolve"].every(operation => capabilities.operations.includes(operation)));
  checkInstalled(owned.owned, widgets);
  return inventory(owned.owned, apps, widgets);
}

export async function run(selected, {
  configured = process.env.PUBLIC_URL, observeUpstream, inventoryOnly = false, session = withSession,
} = {}) {
  let phase = "target";
  try {
    const origin = targetOrigin(selected, configured);
    phase = "trace configuration";
    requireCheck(!process.env.DEBUG && !process.env.PWDEBUG && !process.env.NODE_DEBUG);
    phase = "counter configuration";
    requireCheck(inventoryOnly ? !observeUpstream : typeof observeUpstream === "function");
    phase = "signed session";
    const receipt = await session(origin, viewport, async (page, chromium, headers) => {
      phase = "anonymous denial";
      const anonymousDenial = await anonymous(page, origin);
      phase = "installed App and route inventory";
      const installed = await readInventory(page, headers);
      phase = "observed MSFT resolve";
      const resolve = inventoryOnly ? { acquisitions: { observed: false } }
        : await resolveEvidence(page, origin, headers, observeUpstream);
      phase = "signed diagnostics and logout";
      return { chromium, viewport, anonymous: anonymousDenial, ...installed,
        scope: inventoryOnly ? "inventory-only" : "inventory-and-observed-resolve", resolve };
    });
    return { ...receipt, login: 200, logout: 200 };
  } catch {
    // Errors may hold URLs, private response bodies or Playwright input values.
    return { failed: phase };
  }
}

if (import.meta.main) {
  const result = await run(process.argv[2], {
    inventoryOnly: process.argv[3] === "--inventory-only",
    observeUpstream: fileObserver(process.env.QOPENBB_EXPLORATION_UPSTREAM_COUNTERS),
  });
  if (result.failed) {
    console.error("Exploration preflight failed during " + result.failed);
    process.exitCode = 1;
  } else console.log(JSON.stringify(result));
}
