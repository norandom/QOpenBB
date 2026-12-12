import assert from "node:assert/strict";
import { createHash } from "node:crypto";

const hash = text => createHash("sha256").update(text).digest("hex");
const unknown = { reason: "unknown" };
const pin = ({ schema_version, guide_sha256 }) => ({ schema_version, guide_sha256 });

export function safe(value, secrets = []) {
  const content = JSON.stringify(value);
  if (/bearer\s|api[_-]?key|access_token|authorization|password|713\.42|936\.71/i.test(content) ||
    secrets.some(secret => secret && content.includes(secret))) throw new Error("unsafe output");
}

// Match the request contract's UTC precision, including a fractional initial window.
function digest({ generation, ...context }) {
  const { window } = context;
  const cutoff = window.cutoff.replace(/[+-]00:00$/, "Z")
    .replace(/\.(\d+)/, (_, digits) => Number(digits) ? "." + digits.padEnd(6, "0") : "");
  const keys = [...Object.keys(context), ...Object.keys(window)].sort();
  return hash(JSON.stringify({ ...context, window: { ...window, cutoff } }, keys));
}

function synthetic(req, late) {
  const key = req.members[0];
  const identifier = key.split(":")[1];
  const observed = req.window.end;
  const acquired = observed + "T21:00:00Z";
  const provider = "synthetic";
  const receipt = { key: "r", provider, operation: "rate", acquired, content_sha256: hash(key) };
  const candidate = { key, identifier, provider, kind: "series", cadence: "Daily", seasonal_adjustment: unknown };
  const amount = late ? "936.71" : identifier === "DFII10" ? "713.42" : "2.75";
  const observation = {
    ...receipt, key: "o", candidate, institution: "Synthetic", receipts: ["r"], revision: null,
    observed, amount, unit: "Percent", field: "rate", currency: unknown, basis: "native", scale: "1",
    zone: "UTC", cadence: "Daily", session: observed, published: unknown, vintage: unknown, calendar: unknown,
  };
  return { observations: [observation], receipts: [receipt] };
}

export function fixture(req, fault) {
  if (fault === "throttling" || fault === "revoked") {
    return { status: fault === "throttling" ? 429 : 403, json: { code: fault } };
  }
  assert.equal(req.members.length, 1);
  const instrument = req.members[0];
  const denied = fault && fault !== "late";
  const failures = denied ? [{ instruments: req.members, scope: "history", code: fault, retryable: fault === "timeout" }] : [];
  const request_digest = digest(req);
  const capabilities = [
    denied ? { instrument, dimension: "access", status: "unavailable", reason: fault }
      : { instrument, dimension: "access", status: "available", operations: ["evaluate"],
        evidence_revision: req.guide_sha256 },
    { instrument, dimension: "timing", status: "unavailable", reason: "unknown" },
    { instrument, dimension: "redistribution", status: "unavailable", reason: "restricted" },
  ];
  return { status: 200, json: {
    ...pin(req), generation: req.generation, method_version: req.method_version, request_digest,
    revision: hash(request_digest + ":" + req.generation + ":" + fault), evaluation_id: "synthetic",
    capabilities, failures, findings: [], calendars: [], cohorts: [],
    ...(denied ? { observations: [], receipts: [] } : synthetic(req, fault === "late")),
  } };
}

export function exportReply(body) {
  safe(body);
  const { request, scope, scale, expected_revision } = body;
  assert.deepEqual(Object.keys(body).sort(), ["expected_revision", "request", "scale", "scope"]);
  assert.equal(scope, "monitor");
  assert.equal(scale, "native");
  assert.equal(expected_revision, fixture(request).json.revision);
  return { ...pin(request), status: "failed", failure: {
    instruments: [], scope, code: "entitlement", retryable: false,
  } };
}
