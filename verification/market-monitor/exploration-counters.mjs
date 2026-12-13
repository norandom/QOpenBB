import { readFile } from "node:fs/promises";
import { isAbsolute } from "node:path";

const providers = ["fmp", "fred"];

function readCounts(value) {
  if (!value || Object.keys(value).length !== providers.length ||
      !providers.every(provider => Object.hasOwn(value, provider) &&
        Number.isSafeInteger(value[provider]) && value[provider] >= 0)) {
    throw new Error("Invalid upstream counter snapshot");
  }
  return { fmp: value.fmp, fred: value.fred };
}

export async function acquireCounters(observe, source = observe?.source ?? "upstream") {
  if (!observe) return () => ({ observed: false });
  if (!["controlled", "upstream"].includes(source)) throw new Error("Invalid upstream counter source");
  const before = readCounts(await observe());
  return async () => {
    const after = readCounts(await observe());
    const counts = { fmp: after.fmp - before.fmp, fred: after.fred - before.fred };
    if (counts.fmp < 0 || counts.fred < 0) throw new Error("Upstream counter reset");
    return { observed: true, source, counts };
  };
}

export function fileObserver(path) {
  if (!path) return undefined;
  return async () => {
    if (!isAbsolute(path)) throw new Error("Expected an absolute counter file path");
    return JSON.parse(await readFile(path, "utf8"));
  };
}

// Install around the reader or forwarding proxy. Count attempts before forwarding,
// including failures. Provider inputs and results never enter the receipt.
export function upstreamCounter(source) {
  if (!["controlled", "upstream"].includes(source)) throw new Error("Invalid upstream counter source");
  const counts = { fmp: 0, fred: 0 };
  const observe = Object.assign(() => ({ ...counts }), { source });
  return {
    observe,
    wrap(provider, read) {
      if (!providers.includes(provider)) throw new Error("Unknown upstream counter provider");
      return function (...args) {
        counts[provider]++;
        return read.apply(this, args);
      };
    },
  };
}

export function watchBrowser(page, origin, paths) {
  const count = Object.fromEntries(paths.map(path => [path, 0]));
  const record = request => {
    const url = new URL(request.url());
    if (url.origin === origin && Object.hasOwn(count, url.pathname)) count[url.pathname]++;
  };
  page.on("request", record);
  return {
    snapshot: () => ({ ...count }),
    close: () => page.off("request", record),
  };
}
