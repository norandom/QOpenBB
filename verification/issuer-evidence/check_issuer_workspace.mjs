import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { chromium, expect } from "@playwright/test";
import { decodeRelease, sha } from "../../vendor/workspace/terminalpro/src/components/Widgets/EquityAnalysis/snapshot.ts";

const directory = resolve(process.argv[2]);
const url = new URL(process.argv[3]);
assert.equal(url.hostname, "127.0.0.1");
assert.match(url.pathname, /^\/app\/[a-f0-9-]{36}$/);
assert.equal(url.origin, process.env.PUBLIC_URL);
const browser = await chromium.launch({ headless: true });

function amount(value) {
  if (value === "—") return null;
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
  assert.deepEqual(marks, line.points.flatMap(p => [p.provider, p.report]).filter(value => value !== null));
  for (const [i, p] of line.points.entries()) {
    await panel.getByLabel("Source fiscal year").selectOption(String(i));
    const equation = panel.locator(".equation");
    if (p.delta === null) {
      await expect(equation).toHaveText(p.provider === null ? "FMP value missing" : "Report value missing");
    } else {
      const numbers = (await equation.innerText()).match(/[+−]?[\d,.]+/g);
      assert.deepEqual(numbers.map(amount), [p.provider, p.report, p.delta]);
    }
    const ref = panel.locator(".pair .refs > *").nth(i);
    if (p.url === null) {
      await expect(ref).toHaveText("FY" + p.year + " unavailable");
      continue;
    }
    await expect(ref).toHaveAttribute("href",
      p.url ?? `https://www.sap.com/docs/download/investors/${p.year}/sap-${p.year}-integrated-report.pdf#page=${p.page}`);
  }
}

async function guide(page, panel, release, endpoint) {
  const link = panel.getByRole("link", {name:/Calculation guide/});
  const address = url.origin + "/data/method/" + endpoint.slice(7, -5) + ".html";
  await expect(link).toHaveAttribute("href", address);
  const popup = page.waitForEvent("popup");
  await link.click();
  const doc = await popup;
  await expect(doc.locator("main h1")).toBeVisible();
  assert.equal(doc.url(), address);
  assert.equal(await sha(await (await page.request.get(address)).text()), release.renderedGuide);
  const source = doc.getByText("Source Markdown");
  await expect(source).toHaveAttribute("href", release.guide + ".md");
  const response = await page.request.get(new URL(release.guide + ".md", address).href);
  assert.equal(await response.text(), readFileSync(new URL("../../docs/annual-cash-flow.md",import.meta.url),"utf8"));
  await doc.close();
}

async function save(page, selector, symbol) {
  await selector.selectOption(symbol);
  await expect(selector).toHaveValue(symbol);
  await page.keyboard.press("Control+Shift+S");
  await page.waitForTimeout(1500);
  await page.reload();
  await expect(selector).toHaveValue(symbol, {timeout:20000});
}

async function checkRecovery(page, endpoint) {
  const selector = page.locator("#workarea .widget-issuer_annual_review").first();
  const address = url.origin+"/data/"+endpoint;
  await page.route(address, route => route.fulfill({ json:{payload:"{}",sha256:"corrupt"} }));
  await page.reload();
  await expect(selector.getByRole("alert")).toContainText("inconsistent", {timeout:20000});
  await expect(selector.locator(".matrix")).toHaveCount(0);
  await page.unroute(address);
  await page.reload();
  await expect(selector.getByLabel("Issuer",{exact:true})).toHaveValue("SAP.DE",{timeout:20000});
  await page.setViewportSize({width:980,height:850});
  const first = selector.getByRole("radio").first();
  await first.focus();
  await first.press("ArrowDown");
  await expect(selector.getByRole("radio").nth(1)).toBeChecked();
  const table = selector.getByRole("region",{name:"Statement observations"});
  await table.focus();
  await table.press("ArrowRight");
  assert.ok(await table.evaluate(el=>el.clientWidth >= el.scrollWidth || el.scrollLeft > 0));
}

async function inspect(page) {
  const widgets = await (await page.request.get(url.origin+"/data/widgets.json")).json();
  const {endpoint} = widgets.issuer_annual_review;
  const response = await page.request.get(url.origin+"/data/"+endpoint);
  const release = await decodeRelease(await response.json(), endpoint);
  await page.goto(url.href);
  const panel = page.locator("#workarea .widget-issuer_annual_review .sap-review").first();
  const selector = panel.getByLabel("Issuer", {exact:true});
  await expect(selector).toBeVisible({timeout:20000});
  await guide(page,panel,release,endpoint);
  for (const data of release.reviews) {
    await selector.selectOption(data.symbol);
    await expect(panel.locator("header")).toContainText(data.standard);
    await expect(panel.locator("header")).toContainText(data.unit);
    await expect(panel.locator(".headline")).toContainText("withheld");
    await page.screenshot({path:resolve(directory,data.symbol+".png")});
    for (const line of data.lines) await compare(panel,line);
    const unit=data.unit.slice(0,3)+" billion";
    await panel.getByLabel("Display scale").selectOption("bn");
    await expect(panel.locator(".legend")).toContainText(unit);
    if (data.runs.some(run=>run.rules.length)) {
      await expect(panel.locator(".record")).toContainText("opposite sign in "+unit);
    }
    await expect(panel.locator(".matrix th").first()).toHaveText(unit);
    await expect(panel.locator(".pair aside h2")).toContainText(unit);
    const scale=n=>n===null ? null : n/1000;
    for (const line of data.lines) await compare(panel,{...line,points:line.points.map(p=>({
      ...p,provider:scale(p.provider),report:scale(p.report),delta:scale(p.delta)
    }))});
    await panel.getByLabel("Display scale").selectOption("m");
    for (const [i, run] of data.runs.entries()) {
      const row = panel.locator(".record > details").nth(i);
      await row.locator("summary").first().click();
      await row.getByText("Inputs and method decision",{exact:true}).click();
      await expect(row).toContainText(run.fingerprint);
      await expect(row).toContainText(run.inputs);
      await expect(row.locator("summary").first()).toContainText(String(run.year));
    }
    console.log(data.symbol, data.lines.length * 3, "comparisons");
  }
  await save(page,selector,"MSFT");
  await page.context().close();
  const fresh = await login();
  await fresh.goto(url.href);
  const reopened = fresh.locator("#workarea .widget-issuer_annual_review").first().getByLabel("Issuer",{exact:true});
  await expect(reopened).toHaveValue("MSFT", {timeout:20000});
  await save(fresh,reopened,"SAP.DE");
  await checkRecovery(fresh,endpoint);
}
async function login() {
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
  const dialog = page.getByRole("dialog").filter({hasText:"Changelog"});
  await page.addLocatorHandler(dialog,()=>dialog.getByRole("button",{name:"Close",exact:true}).click());
  return page;
}

try {
  await inspect(await login());
  console.log("Verified issuer switching, saved state, comparisons and the deployed method.");
} finally {
  await browser.close();
}
