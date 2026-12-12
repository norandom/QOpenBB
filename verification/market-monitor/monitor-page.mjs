import { expect } from "@playwright/test";

const button = (root, name) => root.getByRole("button", { name, exact: true });

export async function settled(root) {
  const status = root.locator(".monitor-controls button").filter({ hasText: "eligible" });
  await expect(status).toHaveText(/eligible · (Issues|Manual|Paused|\d+s)$/, { timeout: 90000 });
}

export async function activate(page, role, click = true) {
  if (click) {
    const name = role[0].toUpperCase() + role.slice(1);
    await button(page.locator(".monitor-navigation"), name).click();
  }
  const root = page.locator('.monitor-surface[data-role="' + role + '"]');
  await root.waitFor();
  await settled(root);
  return root;
}

export async function changeWindow(page, values) {
  const root = page.locator(".monitor-surface");
  await button(root, "Edit window").click();
  for (const [key, value] of Object.entries(values)) {
    await root.locator('dialog input[name="' + key + '"]').fill(value);
  }
  await button(root, "Apply").click();
  await settled(root);
}
