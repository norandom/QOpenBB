import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { observeApplication } from "../../vendor/workspace/terminalpro/tests/e2e/live-chart/diagnostics";
import type { Page } from "../node_modules/@playwright/test/index.js";
import { expect, test } from "../../vendor/workspace/terminalpro/tests/e2e/live-chart/toolchain";
import { renameAndSave } from "../../tests/e2e/fmp-batch-b-helpers.mts";
import { observeChartCanvas, renderedGeometry } from "../../tests/e2e/events-documents-marks.mts";
import { connectDataSource, signIn } from "./workspace.mts";

const checkpoint = process.env.JOURNEY_CHECKPOINT!;
const phase = process.env.JOURNEY_PHASE!;
const widget = (page: Page) => page.locator("#workarea .widget-events_documents_story");
const fields = { eps_actual: "Actual EPS", eps_consensus: "Estimated EPS",
  revenue_actual: "Actual revenue", revenue_consensus: "Estimated revenue" };

function observeRelease(page: Page) {
  const submitted: import("../node_modules/@playwright/test/index.js").Request[] = [];
  page.on("request", request => {
    if (request.method() === "POST" && new URL(request.url()).pathname === "/modeling/v1/evaluations")
      submitted.push(request);
  });
  const calendar = page.waitForResponse(r => new URL(r.url()).pathname === "/data/api/v1/equity/calendar/earnings" &&
    new URL(r.url()).searchParams.get("symbol") === "MSFT");
  return { calendar, submitted };
}

async function corroborate(page: Page) {
  const support = widget(page).getByRole("region", { name: "Corroborate the release" });
  for (const title of ["SEC filings · FMP", "Earnings-call transcript · FMP"]) {
    const section = support.getByRole("region", { name: title });
    const invoker = section.getByRole("list", { name: "Company documents" }).getByRole("button").first();
    await invoker.click();
    const detail = section.getByRole("region", { name: "Document detail" });
    await expect(detail).toContainText("MSFT");
    if (title.startsWith("SEC")) await expect(detail.getByRole("link", { name: "Filing index" })).toBeVisible();
    else await expect(detail.getByTestId("document-text")).toBeVisible();
    await detail.press("Escape");
  }
}

function verifyDiagnostics(diagnostics: Awaited<ReturnType<typeof observeApplication>>, outage = false) {
  const expected = (path?: string) => outage && path === "/modeling/v1/evaluations";
  expect(diagnostics.errors).toEqual([]);
  expect(diagnostics.failures.filter(({path, status}) => !(expected(path) && status === 503))).toEqual([]);
  expect(diagnostics.consoleErrors.filter(({path, message}) => !(expected(path) && /503/.test(message)))).toEqual([]);
  expect(diagnostics.requestFailures.filter(({path, reason}) =>
    !(reason === "net::ERR_ABORTED" && (path.startsWith("/data/api/v1/") || path === "/modeling/v1/evaluations")))).toEqual([]);
}

test("takes a reported earnings release through the signed independent check and filing review", async ({page}, info) => {
  await observeChartCanvas(page.context());
  await signIn(page);
  if (phase === "evaluate") {
    await connectDataSource(page, "Earnings data");
    await page.getByRole("link", {name:"Apps", exact:true}).click();
  }
  // Navigate away from any auto-restored dashboard before observing the fresh acquisition.
  if (phase !== "evaluate") await page.goto("/app/connections");
  const diagnostics = await observeApplication(page);
  const dataRequests: {path: string; parameters: Record<string, string>}[] = [];
  page.on("request", (request) => {
    const url = new URL(request.url());
    if (!url.pathname.startsWith("/data/api/v1/")) return;
    const allowed = ["provider", "symbol", "start_date", "end_date", "year", "quarter", "limit", "page"];
    dataRequests.push({path: url.pathname, parameters: Object.fromEntries([...url.searchParams].filter(([key]) => allowed.includes(key)))});
  });
  const { calendar, submitted } = observeRelease(page);
  if (phase === "evaluate") {
    await page.getByRole("button").filter({has: page.getByText("Events and Documents", {exact:true})}).click();
  } else {
    const {dashboard} = JSON.parse(readFileSync(checkpoint, "utf8"));
    await page.goto(dashboard);
  }
  const source = await calendar;
  expect(source.status()).toBe(200);
  // Preserve the exact wire tokens, including amounts above the safe integer limit.
  const payload = JSON.parse(await source.text(), (_key, value, context) =>
    typeof value === "number" ? context.source : value);
  const release = payload.results.find((r: any) => r.symbol === "MSFT" && r.report_date === "2025-07-30");
  expect(release).toBeTruthy();
  const retrieved = payload.extra?.results_metadata?.__qopenbb_financial__?.retrieved_at;
  const dated = [release.estimate_vintage, release.published_at, retrieved].every(time =>
    typeof time === "string" && /T.*(Z|[+-]\d{2}:\d{2})$/.test(time));
  const eligible = dated && Date.parse(release.estimate_vintage) < Date.parse(release.published_at) &&
    Date.parse(release.published_at) <= Date.parse(retrieved);
  const review = widget(page);
  const row = review.getByRole("article", {name: /2025-07-30/});
  const finding = review.getByRole("region", {name:"Conclusion", exact:true});
  await expect(review.getByRole("heading", {name:"Earnings Review", exact:true})).toBeVisible();
  for (const [field, name] of Object.entries(fields)) {
    const amount = row.getByRole("button", {name: new RegExp("^" + name + " .*inspect source$")});
    if (!eligible && field.endsWith("_consensus")) {
      await expect(amount).toHaveCount(0);
      continue;
    }
    await expect(amount).toHaveText(release[field]);
    await amount.click();
    const detail = row.getByRole("region", {name:new RegExp("^" + name + " source")});
    await expect(detail).toContainText("FMP · earnings-calendar");
    await expect(detail).toContainText(release[field]);
    await detail.press("Escape");
  }
  if (!eligible) {
    await expect(row).toContainText("Estimate withheld");
    await expect(finding).toContainText("A verified pre-publication estimate vintage is required");
    await expect(finding).not.toContainText("Model run");
    await expect(row.getByRole("button", {name:"Explore", exact:true})).toHaveCount(2);
    if (phase === "evaluate") {
      await corroborate(page);
      const dashboard = new URL(page.url()).pathname;
      const saved = await renameAndSave(page, dashboard.split("/").at(-1)!, "Reviewed Microsoft earnings");
      expect(saved.data.widgets.find((w:any) => w.widgetId === "events_documents_story").storage.eventsDocuments.symbol).toBe("MSFT");
      writeFileSync(checkpoint, JSON.stringify({dashboard, finding:"withheld"}), {mode:0o600});
    }
    expect(submitted).toHaveLength(0);
    verifyDiagnostics(diagnostics);
    await info.attach("earnings-review", {body:JSON.stringify({phase, reportDate:release.report_date,
      sourceSymbol:release.symbol, finding:"withheld", reason:"unqualified-timing", evaluations:0}),
      contentType:"application/json"});
    return;
  }
  await expect.poll(() => submitted.length).toBe(1);
  const model = await submitted[0].response();
  if (!model) throw Error("No response to the submitted earnings evaluation");
  if (phase === "unavailable") {
    expect(model.ok()).toBe(false);
    await expect(finding).toContainText("Finding withheld");
    await expect(row.getByText(/^(Above estimate|Below estimate|In line) · /)).toHaveCount(0);
    verifyDiagnostics(diagnostics, true);
    await info.attach("earnings-review", {body: JSON.stringify({phase, dataRequests, modelHttpStatus: model.status(),
      finding: "withheld", sourceSymbol: release.symbol, reportDate: release.report_date}), contentType:"application/json"});
    return;
  }
  expect(model.status()).toBe(200);
  const run = await model.json();
  expect(run.descriptor.model_id).toBe("issuer_earnings_variance");
  await expect(finding).toContainText(run.run_id);
  for (const measure of ["eps", "revenue"]) {
    const output = run.outputs.find((o: any) => o.output_id === measure + "_variance");
    expect(output.status).toBe("verified");
    expect(run.verification.find((v: any) => v.output_id === output.output_id).status).toBe("match");
    await expect(row).toContainText("Actual " + release[measure + "_actual"] + " − FMP estimate " +
      release[measure + "_consensus"] + " = " + output.value);
    expect((await finding.innerText()).replaceAll(",", "")).toContain(output.value);
    const evidence = row.locator("details").filter({hasText:"Model calculation and independent check"}).nth(measure === "eps" ? 0 : 1);
    await evidence.locator("summary").click();
    const trace = run.trace.find((entry: any) => entry.output_id === output.output_id);
    const reference = run.verification.find((entry: any) => entry.output_id === output.output_id);
    await expect(evidence.getByText(trace.expression, {exact:true})).toBeVisible();
    await expect(evidence.getByText(reference.explanation, {exact:true})).toBeVisible();
    await evidence.locator("summary").click();
    const figure = row.getByRole("figure", {name: new RegExp(measure === "eps" ? "^EPS per share" : "^Revenue")});
    const canvas = figure.locator("canvas");
    await canvas.scrollIntoViewIfNeeded();
    const geometry = await renderedGeometry(canvas);
    expect(geometry.marks.map((mark) => mark.category).sort()).toEqual(["actual", "estimate"]);
    const ticks = geometry.ticks.sort((a, b) => Number(a.value) - Number(b.value));
    expect(ticks.length).toBeGreaterThan(1);
    const first = ticks[0], last = ticks[ticks.length - 1];
    for (const mark of geometry.marks) {
      const field = measure + (mark.category === "actual" ? "_actual" : "_consensus");
      const value = Number(release[field]);
      const height = first.y + (value - Number(first.value)) * (last.y - first.y) / (Number(last.value) - Number(first.value));
      expect(Math.abs((mark.left + mark.right + 1) / 2 - geometry.categories[mark.category]!)).toBeLessThanOrEqual(3);
      expect(Math.abs((value > 0 ? mark.top : mark.bottom + 1) - height)).toBeLessThanOrEqual(4);
    }
  }
  if (phase === "evaluate") {
    await row.screenshot({path:join(process.env.WORKSPACE_EVIDENCE_ROOT!, "earnings-comparison.png")});
  }
  await corroborate(page);
  if (phase === "reopen") {
    const saved = JSON.parse(readFileSync(checkpoint, "utf8"));
    const authorization = await model.request().headerValue("authorization");
    if (!authorization) throw Error("The Workspace evaluation did not carry a session identity");
    const prior = await page.request.get("/modeling/v1/runs/" + saved.runId, {headers:{Authorization:authorization}});
    expect(prior.status()).toBe(200);
    const historic = await prior.json();
    expect(historic.run_id).toBe(saved.runId);
    expect(historic.verification.every((v:any) => v.status === "match")).toBe(true);
  }
  if (phase === "evaluate") {
    const dashboard = new URL(page.url()).pathname;
    await review.getByText("Select issuer and report window", {exact:true}).click();
    await review.getByRole("button", {name:"Apple (AAPL)"}).click();
    await expect(finding).not.toContainText(run.run_id);
    await expect(row).toHaveCount(0);
    // Restore the saved selection for the authenticated reopen after container recreation.
    await review.getByRole("button", {name:/Review Microsoft’s July 30/}).click();
    await expect(finding).toContainText("Model run");
    const saved = await renameAndSave(page, dashboard.split("/").at(-1)!, "Reviewed Microsoft earnings");
    expect(saved.data.widgets.find((w:any) => w.widgetId === "events_documents_story").storage.eventsDocuments.symbol).toBe("MSFT");
    writeFileSync(checkpoint, JSON.stringify({dashboard, runId:run.run_id}), {mode:0o600});
  }
  verifyDiagnostics(diagnostics);
  await info.attach("earnings-review", {body:JSON.stringify({phase, source:"FMP earnings-calendar",
    reportDate:release.report_date, reportSymbol:release.symbol, dataRequests,
    retrieval:run.inputs.provenance.retrieved_at, checks:run.verification.map((v:any) => ({output:v.output_id, status:v.status})),
    outputs:run.outputs.map((o:any) => ({output:o.output_id, value:o.value, unit:o.unit})),
    sourceValues:Object.fromEntries(Object.keys(fields).map((key) => [key, release[key]]))}),
    contentType:"application/json"});
});
