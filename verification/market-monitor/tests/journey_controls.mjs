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
  const search = page.getByRole("searchbox", { name: "Search destinations" });
  await expect(search).toBeFocused();
  await search.fill(query);
  await search.press("Enter");
  if (limit) {
    const input = page.getByRole("spinbutton", { name: "Limit" });
    await tabTo(input);
    await input.fill(limit);
  }
  const confirm = button(page, "Confirm and open");
  await keyboardButton(confirm);
}
