import assert from "node:assert/strict";
import { expect } from "@playwright/test";
import { button } from "../equities-ui.mjs";
import { isolatedPage } from "../preflight.mjs";
import { press, keyboardButton } from "./journey_controls.mjs";
export async function saveCopy(dialog, { mutations, reads }) {
  const count = mutations.length;
  const before = reads.length;
  await keyboardButton(button(dialog, "Save personal investigation"));
  const link = dialog.getByRole("link", { name: "Open personal copy" });
  await expect(link).toBeVisible({ timeout: 20000 });
  const path = await link.getAttribute("href");
  const id = path.split("/").pop();
  assert.deepEqual(mutations.slice(count), [[id]]);
  assert.ok(reads.length >= before + 2);
  const saved = (await reads.at(-1).json()).owned;
  const previous = (await reads[before].json()).owned;
  const record = saved[id];
  assert.ok(record.creator && record.is_shared === false);
  assert.equal(record.content.index, id);
  const recipe = record.content.data.widgets[0].storage.investigation;
  assert.equal(recipe.version, 2);
  assert.deepEqual(
    saved[recipe.origin.dashboard],
    previous[recipe.origin.dashboard],
  );
  assert.equal(recipe.steps.length, 6);
  const active = recipe.steps.find((s) => s.id === recipe.activeId);
  const byId = (id) => recipe.steps.find((step) => step.id === id);
  const ratios = recipe.steps.find(
    (step) => step.destination === "equity_fundamental_ratios_fmp_obb",
  );
  const dated = recipe.steps.find(
    (step) => step.destination === "dated-evidence",
  );
  assert.equal(active.destination, "chart-editor");
  assert.equal(
    byId(active.parentId).destination,
    "equity_fundamental_income_fmp_obb",
  );
  assert.equal(ratios.parentId, active.parentId);
  assert.equal(dated.parentId, active.id);
  assert.equal(active.subject.symbol, "MSFT");
  assert.equal(active.snapshot.chart, "groupedBar");
  assert.deepEqual(
    active.snapshot.axes.y.map((key) => JSON.parse(key)[3]),
    ["revenue", "gross_profit"],
  );
  assert.equal(active.snapshot.window.start, "2020-01-01");
  assert.ok(
    active.snapshot.filters.some(
      (f) => f.column === "period" && f.model.filter === "2025-06-30",
    ),
  );
  assert.doesNotMatch(
    JSON.stringify(recipe),
    /"(?:rows|results|token|password)"\s*:/i,
  );
  return { path, source: saved[recipe.origin.dashboard].content };
}
export async function replay(
  path,
  { browser, origin, observe, monitorFixture, natives },
) {
  console.log("Fresh context replay");
  const fresh = await isolatedPage(browser, origin, {
    width: 1600,
    height: 1000,
  });
  observe(fresh);
  await monitorFixture(fresh);
  await fresh.goto(origin + path);
  const count = natives.length;
  await expect(button(fresh, "Reopen investigation")).toBeVisible({
    timeout: 15000,
  });
  assert.equal(new URL(fresh.url()).pathname, path);
  await press(button(fresh, "Reopen investigation"));
  const panel = fresh.getByRole("dialog", {
    name: "Personal investigation history",
  });
  await expect(panel.getByLabel("start", { exact: true })).toHaveValue(
    "2020-01-01",
    { timeout: 20000 },
  );
  await expect(button(panel, "Grouped Bar. Selected")).toBeVisible();
  await expect(panel.locator('[role="gridcell"][col-id="period"]')).toHaveText([
    "2025-06-30",
    "2025-06-30",
  ]);
  await expect(
    panel.getByRole("region", { name: "Series alignment" }),
  ).toContainText("1 matched");
  assert.ok(
    natives
      .slice(count)
      .some(([dataset, symbol]) => dataset === "income" && symbol === "MSFT"),
  );
  await fresh.context().close();
}
