import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { chromium, expect } from "@playwright/test";
import { sha } from "../../vendor/workspace/terminalpro/src/components/Widgets/EquityAnalysis/snapshot.ts";

const directory = resolve(process.argv[2]);
const url = new URL(process.argv[3]);
assert.equal(url.hostname, "127.0.0.1");
assert.match(url.pathname, /^\/app\/[a-f0-9-]{36}$/);
assert.equal(url.origin, process.env.PUBLIC_URL);
const browser = await chromium.launch({ headless: true });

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

async function select(page, symbol, query = symbol) {
  const box = page.getByLabel("Find a listing");
  await page.getByLabel("Search by", {exact:true}).selectOption(query===symbol ? "symbol" : "name");
  await box.fill(query);
  const loaded = page.waitForResponse(item => {
    const path = new URL(item.url());
    return path.pathname === "/data/annual/live" && path.searchParams.get("symbol") === symbol;
  }, {timeout:50000});
  await page.locator(".annual-results button").filter({has:page.getByText(symbol,{exact:true})})
    .first().click({timeout:15000});
  const response = await loaded;
  assert.equal(response.status(),200);
  const view = await response.json();
  assert.equal(view.symbol,symbol);
  await checkAmounts(page,view,symbol);
}

async function checkAmounts(page,view,symbol) {
  const panel = page.locator("#workarea .live-annual").first();
  await expect(panel.locator("header strong")).toHaveText(symbol,{timeout:15000});
  await expect(panel.locator(".matrix tbody tr")).toHaveCount(view.lines.length);
  for (const line of view.lines) {
    const radio=panel.getByRole("radio",{name:line.label,exact:true});
    await radio.locator("..").click();
    const values=await panel.locator("svg rect").evaluateAll(nodes=>nodes.map(el=>Number(el.dataset.value)));
    assert.deepEqual(values,line.points.filter(pt=>pt.provider!==null).map(pt=>Number(pt.exact)/1e6));
    for (const [i,point] of line.points.entries()){
      await panel.getByLabel("Statement period end").selectOption(String(i));
      await expect(panel.locator(".equation")).toHaveAttribute("data-exact",point.exact??"");
      if (point.exact !== null) assert.ok((await panel.locator(".equation").innerText())
        .replaceAll(",", "").replace("−","-").startsWith(point.exact));
      await expect(panel.locator(".refs a")).toHaveAttribute("href",url.origin+"/data"+point.source);
    }
  }
  const original=await panel.locator(".equation").innerText();
  await panel.getByLabel("Display scale").selectOption("bn");
  await expect(panel.locator(".equation")).toHaveText(original);
  for (const line of view.lines) {
    const radio=panel.getByRole("radio",{name:line.label,exact:true});
    await radio.locator("..").click();
    const points=line.points.filter(p=>p.exact!==null);
    if (!points.length || !points[0].currency || new Set(points.map(p=>p.currency)).size!==1) continue;
    await expect(panel.locator(".pair article h2")).toContainText(points[0].currency+" billion");
    const bars=await panel.locator("svg rect").evaluateAll(nodes=>nodes.map(el=>Number(el.dataset.value)));
    assert.deepEqual(bars,points.map(p=>Number(p.exact)/1e9));
    const cells=await radio.locator("xpath=ancestor::tr").locator("td").allTextContents();
    for(const [i,p] of line.points.entries()) {
      if(p.exact !== null) assert.ok(cells[i].endsWith(" "+p.currency+" bn"));
    }
  }
  await panel.getByLabel("Display scale").selectOption("m");
  for(const check of view.providerChecks){
    const row=panel.locator(".record details").filter({hasText:check.periodEnd}).first();
    await row.locator("summary").click();
    await expect(row.locator("code")).toContainText(check.reported);
    assert.equal(BigInt(check.reported)-BigInt(check.operatingCashFlow)-BigInt(check.capitalExpenditure),BigInt(check.delta));
  }
  const link=await panel.getByText(/Calculation guide/).getAttribute("href");
  const source=readFileSync(new URL("../../docs/live-cash-flow.md",import.meta.url),"utf8");
  assert.equal(new URL(link).searchParams.get("revision"),await sha(source));
  assert.equal((await page.request.get(link)).status(),200);
  await page.screenshot({path:resolve(directory,symbol+"-live.png")});
  console.log(symbol,view.lines.length,"lines",view.providerChecks.length,"checks",view.runs.length,"model runs");
}

async function exercise(){
  const page=await login();
  await page.goto(url.href);
  await expect(page.getByLabel("Find a listing")).toBeVisible({timeout:20000});
  await select(page,"NVDA","NVIDIA");
  await select(page,"MSFT");
  await select(page,"AAPL");
  await page.keyboard.press("Control+Shift+S");
  await page.waitForTimeout(1700);
  await page.context().close();
  const fresh=await login();
  await fresh.goto(url.href);
  const panel=fresh.locator("#workarea .live-annual");
  await expect(panel.locator("header strong")).toHaveText("AAPL",{timeout:30000});
  await fresh.route("**/annual/live?*",async route=>{
    const response=await route.fetch();
    const data=await response.json();
    data.symbol="WRONG";
    await route.fulfill({response,json:data});
  });
  await fresh.getByRole("button",{name:"Refresh AAPL"}).click();
  await expect(fresh.locator(".annual-workbench [role=alert]")).toBeVisible({timeout:30000});
  await expect(panel).toHaveCount(0);
  await fresh.getByRole("button",{name:"Reviewed examples"}).click();
  await expect(fresh.getByLabel("Issuer",{exact:true})).toBeVisible({timeout:20000});
  await fresh.keyboard.press("Control+Shift+S");
  await fresh.waitForTimeout(1400);
  console.log("Fresh login, cross-listing rejection and recovery passed.");
}
async function starterGeometry(page, narrow) {
  const boxes = [];
  for (const id of ["equity_profile", "equity_compare_peers"]) {
    const pane = page.locator("#workarea .widget-" + id + "_fmp_obb").first();
    await pane.waitFor({timeout:18000});
    boxes.push(pane);
  }
  await expect.poll(async () => {
    const [a,b] = await Promise.all(boxes.map(pane => pane.boundingBox()));
    if (!a || !b) return false;
    return narrow ? Math.abs(a.x-b.x)<2 && a.y+a.height<=b.y
      : Math.abs(a.y-b.y)<2 && a.x+a.width<=b.x;
  }, {timeout:10000}).toBe(true);
}

async function checkStarter() {
  const page = await login();
  await page.goto(url.href);
  await starterGeometry(page, false);
  await page.setViewportSize({width:480,height:950});
  await starterGeometry(page, true);
  // Let the debounced grid change settle before exercising the real save.
  await page.waitForTimeout(1200);
  await page.keyboard.press("Control+Shift+S");
  await page.waitForTimeout(1800);
  await page.context().close();
  const fresh = await login();
  await fresh.goto(url.href);
  await starterGeometry(fresh, false);
  console.log("Starter retained its desktop layout after a narrow save and fresh login.");
}

async function checkCanvas(page) {
  const cells = page.locator("#workarea [data-widget-id]");
  await cells.first().waitFor();
  // Wait beyond the grid's trailing update. A one-cell fallback can persist
  // even when the work area itself still measures the full viewport.
  await page.waitForTimeout(1100);
  const canvas = await page.locator("#workarea").boundingBox();
  const bounds = await cells.evaluateAll(items => items.map(item => {
    const {x, y, width, height} = item.getBoundingClientRect();
    return {x, y, width, height};
  }));
  assert.ok(canvas.width > 1000 && bounds.length > 0);
  const span = Math.max(...bounds.map(b => b.x+b.width)) - Math.min(...bounds.map(b => b.x));
  assert.ok(span > canvas.width*0.9, "Dashboard no longer fills the work area");
  assert.ok(bounds.every(b => b.width > 100 && b.height > 40), "Unexpected grid fallback");
  return bounds.map(({width,height}) => [width,height]);
}

async function checkSidebar() {
  const page = await login();
  await page.goto(url.href);
  await starterGeometry(page, false);
  const initial = await checkCanvas(page);
  const tree = page.getByRole("tree").first();
  const apps = await (await page.request.get(url.origin+"/data/apps.json")).json();
  for (const app of [...apps.filter(a=>a.name !== "QOpenBB starter"), {name:"QOpenBB starter"}]) {
    const previous = new URL(page.url()).pathname;
    await tree.getByText(app.name,{exact:true}).click();
    await page.waitForURL(u=>u.pathname !== previous);
    await checkCanvas(page);
    console.log("Sidebar verified",app.name);
  }
  for (const label of ["Estimates and segments","Data"]) {
    await page.locator("#workarea").getByText(label,{exact:true}).first().click({timeout:8000});
    await page.waitForURL(u=>u.searchParams.get("tab") === label,{timeout:8000});
    await checkCanvas(page);
  }
  assert.deepEqual(await checkCanvas(page),initial);
  await page.reload();
  await starterGeometry(page,false);
  assert.deepEqual(await checkCanvas(page),initial);
  console.log("Inner tabs and reload retained Starter geometry.");
}

try {
  if (process.argv[4] === "--starter") await checkStarter();
  else if (process.argv[4] === "--sidebar") await checkSidebar();
  else if (process.argv[4] === "--saved") {
    const page=await login();
    const load=page.waitForResponse(r=>new URL(r.url()).pathname==="/data/annual/live",{timeout:50000});
    await page.goto(url.href);
    const response=await load;
    const symbol=new URL(response.url()).searchParams.get("symbol");
    await expect(page.getByRole("tree").first().getByText("Annual Review",{exact:true})).toBeVisible();
    await checkAmounts(page,await response.json(),symbol);
  } else await exercise();
} finally { await browser.close(); }
