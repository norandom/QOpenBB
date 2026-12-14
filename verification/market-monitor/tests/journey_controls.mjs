import assert from "node:assert/strict";
import { expect } from "@playwright/test";
import { button } from "../equities-ui.mjs";

export async function press(control) {
  await control.focus();
  await expect(control).toBeFocused();
  await control.press("Enter");
}
export async function tabTo(control) {
  await control.waitFor();
  for (let i = 0; i < 180; i++) {
    if (
      await control.evaluateAll((nodes) =>
        nodes.includes(document.activeElement),
      )
    )
      return;
    await control.page().keyboard.press("Tab");
  }
  throw Error("Control was unreachable by Tab: " + control);
}
export async function keyboardButton(control) {
  await tabTo(control);
  assert.ok(await control.evaluate((el) => el.matches(":focus-visible")));
  await control.page().keyboard.press("Enter");
}
export async function choose(page, query, limit) {
  const panel = page.getByRole("dialog", { name: "Temporary investigation" });
  const search = page.getByRole("searchbox", { name: "Search destinations" });
  if (!(await search.isVisible()))
    await keyboardButton(button(panel, "Add data"));
  await expect(search).toBeFocused();
  await search.fill(query);
  await search.press("ArrowDown");
  await expect(panel.locator("button[data-search-result]:focus")).toHaveCount(
    1,
  );
  await page.keyboard.press("Enter");
  if (query.toLowerCase() === "income")
    await expect(panel.getByRole("combobox", { name: "Period" })).toHaveValue(
      "annual",
    );
  if (limit) {
    const input = page.getByRole("spinbutton", { name: "Limit" });
    await tabTo(input);
    await input.fill(limit);
  }
  const confirm = button(page, "Confirm and open");
  await keyboardButton(confirm);
}

export async function switchPickerTheme(dialog, result) {
  const page = dialog.page();
  const picker = dialog.getByRole("region", { name: "Widget search" });
  const search = picker.getByRole("searchbox", { name: "Search destinations" });
  const crumbs = dialog.getByRole("list", { name: "Breadcrumbs" });
  const branches = dialog.getByRole("combobox", { name: "Branches" });
  const trail = await crumbs.innerText();
  const options = await branches.locator("option").allTextContents();
  const branch = await branches.inputValue();
  const dark = () => page.locator("html").evaluate((el) => el.classList.contains("dark"));
  const initial = await dark();
  await search.fill("gross profit");
  await search.press("ArrowDown");
  await expect(result).toBeFocused();
  for (const mode of [!initial, initial]) {
    await result.press("Control+m");
    await expect.poll(dark).toBe(mode);
    await expect(picker).toHaveCSS(
      "background-color",
      mode ? "rgb(14, 21, 29)" : "rgb(248, 250, 252)",
    );
    await expect(search).toHaveValue("gross profit");
    await expect(result).toBeFocused();
    await expect(crumbs).toHaveText(trail, { useInnerText: true });
    await expect(branches).toHaveValue(branch);
    await expect(branches.locator("option")).toHaveText(options);
    const gap = await result.evaluate((el) => {
      const description = document.getElementById(el.getAttribute("aria-describedby"));
      return description.getBoundingClientRect().left - el.getBoundingClientRect().right;
    });
    assert.ok(gap >= 0 && gap <= 12, "Picker outcome must sit beside its name");
  }
  await result.press("Escape");
  await expect(
    dialog.locator('.ag-row[aria-selected="true"] [col-id="period"]'),
  ).toHaveText("2025-06-30");
  await expect(button(dialog, "Grouped Bar. Selected")).toBeVisible();
  await visiblePlot(dialog);
  await keyboardButton(button(dialog, "Add data"));
}

function paintedPlot(canvas) {
  const { width, height } = canvas;
  if (!width || !height) return { samples: 0 };
  const pixels = canvas.getContext("2d").getImageData(0, 0, width, height).data;
  let samples = 0;
  let left = width,
    top = height,
    right = 0,
    bottom = 0;
  // Skip the legend and axes. The native palette gives plotted marks a chroma
  // distinct from the neutral plot background and grid in both installed themes.
  for (let y = Math.floor(height * 0.18); y < height * 0.9; y += 2) {
    for (let x = Math.floor(width * 0.12); x < width * 0.93; x += 2) {
      const i = (y * width + x) * 4;
      const high = Math.max(pixels[i], pixels[i + 1], pixels[i + 2]);
      const low = Math.min(pixels[i], pixels[i + 1], pixels[i + 2]);
      if (pixels[i + 3] <= 160 || high <= 95 || high - low <= 55) continue;
      samples++;
      left = Math.min(left, x);
      top = Math.min(top, y);
      right = Math.max(right, x);
      bottom = Math.max(bottom, y);
    }
  }
  return {
    samples,
    left: left / width,
    top: top / height,
    right: right / width,
    bottom: bottom / height,
  };
}

async function visibleChart(opening, listing) {
  const sources = opening.getByRole("region", { name: "Series sources" });
  const summary = sources.locator("summary");
  await expect(summary.locator("strong")).toHaveText("MSFT · close");
  await summary.press("Enter");
  await expect(sources.locator("details[open]")).toContainText(listing);
  await summary.press("Enter");
  return visiblePlot(opening);
}

export async function visiblePlot(opening, minPaintedSamples = 15) {
  const viewport = opening.getByRole("region", { name: "Chart viewport" });
  const canvas = viewport.locator("canvas").first();
  await expect(canvas).toBeInViewport({ ratio: 0.99 });
  const bounds = await opening.page().locator("#workarea").boundingBox();
  for (const element of [viewport, canvas]) {
    const rect = await element.boundingBox();
    assert.ok(rect && bounds && rect.width > 100 && rect.height > 100);
    assert.ok(rect.x >= bounds.x - 1 && rect.y >= bounds.y - 1);
    assert.ok(rect.x + rect.width <= bounds.x + bounds.width + 1);
    assert.ok(rect.y + rect.height <= bounds.y + bounds.height + 1);
  }
  await expect
    .poll(async () => (await canvas.evaluate(paintedPlot)).samples)
    .toBeGreaterThan(minPaintedSamples);
  // ECharts animates through JavaScript. Wait for the painted canvas to settle
  // so review screenshots show the completed marks.
  await expect
    .poll(() =>
      canvas.evaluate(async (el) => {
        const frame = el.toDataURL();
        await new Promise((resolve) => setTimeout(resolve, 150));
        return frame === el.toDataURL();
      }),
    )
    .toBe(true);
  const gallery = opening.getByRole("region", { name: "Chart types" });
  await expect
    .poll(() => gallery.evaluate((el) => el.scrollHeight > el.clientHeight))
    .toBe(true);
  return {
    canvas: await canvas.boundingBox(),
    paint: await canvas.evaluate(paintedPlot),
    gallery: await gallery.evaluate((el) => ({
      visible: el.clientHeight,
      total: el.scrollHeight,
    })),
  };
}

async function captureTheme(opening, theme, capture, listing) {
  const page = opening.page();
  const current = opening
    .getByRole("region", { name: "Chart types" })
    .locator('button[aria-pressed="true"]');
  await expect(current).toHaveCount(1);
  const family = await current.getAttribute("aria-label");
  assert.equal(family, "Grouped Column. Selected");
  const initial = await visiblePlot(opening, 2);
  await capture(page, "source-opening-" + theme);
  await keyboardButton(button(opening, "Grouped Bar"));
  await expect(button(opening, "Grouped Bar. Selected")).toBeVisible();
  await opening
    .getByRole("heading", { level: 2, name: /^MSFT ·/ })
    .scrollIntoViewIfNeeded();
  const canvas = opening
    .getByRole("region", { name: "Chart viewport" })
    .locator("canvas")
    .first();
  // On this single positive observation the column starts at the bottom axis.
  // The horizontal bar starts at the left axis and clears the old baseline.
  const rotated = (paint) =>
    paint.left < initial.paint.left - 0.02 &&
    paint.bottom < initial.paint.bottom - 0.04;
  await expect
    .poll(async () => rotated(await canvas.evaluate(paintedPlot)))
    .toBe(true);
  const groupedBar = await visibleChart(opening, listing);
  assert.ok(
    rotated(groupedBar.paint),
    "The completed bar must retain its horizontal orientation",
  );
  await capture(page, "source-chart-" + theme);
  return { family, initial, groupedBar };
}

export async function checkOpening(
  page,
  trigger,
  capture,
  scroll,
  sourceScroll,
  listing,
) {
  const opening = page.getByRole("dialog", { name: "Temporary investigation" });
  const menu = opening.getByRole("searchbox", { name: "Search destinations" });
  const heading = opening.getByRole("heading", { level: 2, name: /^MSFT ·/ });
  await expect(heading).toContainText("MSFT");
  await expect(
    opening.getByRole("region", { name: "Chart viewport" }),
  ).toBeVisible();
  await expect(
    opening.getByRole("region", { name: "Source observations" }),
  ).toBeVisible();
  const theme = () =>
    page
      .locator("html")
      .evaluate((el) => (el.classList.contains("dark") ? "dark" : "light"));
  const initialTheme = await theme();
  const geometry = {
    [initialTheme]: await captureTheme(opening, initialTheme, capture, listing),
  };
  await keyboardButton(button(opening, "Add data"));
  await expect(menu).toBeFocused();
  await menu.press("Escape");
  await expect(button(opening, "Add data")).toBeFocused();
  const color = await heading.evaluate((el) => getComputedStyle(el).color);
  await keyboardButton(button(opening, "Return to source"));
  await expect(trigger).toBeFocused();
  assert.deepEqual(await scroll(), sourceScroll);
  await page.keyboard.press("Control+m");
  await keyboardButton(trigger);
  await expect(heading).not.toHaveCSS("color", color);
  const alternate = initialTheme === "light" ? "dark" : "light";
  assert.equal(await theme(), alternate);
  geometry[alternate] = await captureTheme(
    opening,
    alternate,
    capture,
    listing,
  );
  await keyboardButton(button(opening, "Add data"));
  await expect(menu).toBeFocused();
  await capture(opening, "add-data-" + alternate);
  await menu.press("Escape");
  await keyboardButton(button(opening, "Return to source"));
  await expect(trigger).toBeFocused();
  assert.deepEqual(await scroll(), sourceScroll);
  await page.keyboard.press("Control+m");
  await keyboardButton(trigger);
  await expect(heading).toHaveCSS("color", color);
  return geometry;
}

export async function checkDashboardWidgetMenu(page) {
  await page.getByTestId("dashboard-toolbar-add-widget-button").click();
  const library = page.getByRole("dialog").filter({
    has: page.getByRole("button", { name: "Add widgets", exact: true }),
  });
  await expect(library.getByPlaceholder("Search for widgets")).toBeVisible();
  await expect(button(library, "Add widgets")).toBeDisabled();
  await button(library, "Cancel").click();
  await expect(library).toHaveCount(0);
}
