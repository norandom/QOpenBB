import { execFileSync } from "node:child_process";
import { nativeResponse } from "./journey_widgets.mjs";
export async function monitorFixture(page, prefix, natives, cache) {
  await page.route(
    /\/api\/v1\/(equity\/(fundamental\/(income|ratios)|price\/historical)|news\/company)(?:\?|$)/,
    (route) => {
      const url = new URL(route.request().url());
      natives.push([
        url.pathname.split("/").pop(),
        url.searchParams.get("symbol"),
      ]);
      return route.fulfill({ json: nativeResponse(url) });
    },
  );
  await page.route(prefix + "{evaluate,resolve}", async (route) => {
    const operation = route.request().url().split("/").pop();
    const body = route.request().postDataJSON();
    if (body.role !== "equities") return route.fallback();
    const key = JSON.stringify([operation, body]);
    const answer =
      cache.get(key) ??
      execFileSync(
        "pipeline/.venv/bin/python",
        ["verification/market-monitor/tests/journey_monitor.py"],
        {
          input: JSON.stringify([operation, body]),
          env: { ...process.env, PYTHONPATH: "services/data-api:." },
        },
      );
    if (operation === "resolve") cache.set(key, answer);
    await route.fulfill({ contentType: "application/json", body: answer });
  });
}
