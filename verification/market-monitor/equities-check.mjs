import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";

export const dates = ["2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10"];
export const period = { start: dates[0], end: dates.at(-1), cutoff: "2026-12-11T00:00:00Z", zone: "UTC" };
export const funds = ["SPY", "XLK", "XLE", "XLB"];
export const stocks = ["MSFT", "AAPL"];
export const fundId = symbol => "fmp:NYSE_ARCA:" + symbol + ":USD:fund";
export const hash = value => createHash("sha256").update(value).digest("hex");

// Keep exact source decimals in memory. Compare unrounded fractions before
// applying the two-decimal display convention to signed watchlist changes.
const arithmetic = `
import json, sys
from fractions import Fraction as F
prices, horizon, stock, benchmark = json.load(sys.stdin)
def label(value, signed=True):
    if value is None: return "—"
    cents = int(abs(value) * 100 + F(1,2))
    sign = "-" if value < 0 else "+" if value and signed else ""
    return sign + str(cents//100) + "." + str(cents%100).zfill(2)
def exact(value):
    return [str(value.numerator), str(value.denominator)] if value is not None else None
def change(a,b):
    return 100 * (F(b)/F(a)-1) if a and b else None
def percent(x):
    return label(x)+"%" if x is not None else "—"
rows, returns, lines, indexed, moves = {}, {}, {}, {}, {}
for ticker, values in prices.items():
    previous = change(values[-2],values[-1])
    window = change(values[0],values[-1])
    moves[ticker] = previous if horizon == "previous" else window
    returns[ticker] = [exact(previous),exact(window)]
    rows[ticker] = [label(F(values[-1]), False),percent(previous),percent(window)]
    if ticker in (stock,benchmark):
        path = [100*F(v)/F(values[0]) for v in values]
        lines[ticker] = [label(n, False) for n in path]
        indexed[ticker] = [exact(n) for n in path]
def group(names):
    order = sorted((n for n in names if moves[n] is not None),key=lambda n:(-moves[n],n))
    ranks = [moves[n] for n in order]
    counts = [sum(x>0 for x in ranks),sum(x==0 for x in ranks),sum(x<0 for x in ranks),len(names)-len(order)]
    return dict(order=order,counts=counts,directions=["up" if x>0 else "down" if x<0 else "flat" for x in ranks])
gap = change(prices[stock][0],prices[stock][-1]) - change(prices[benchmark][0],prices[benchmark][-1])
print(json.dumps(dict(rows=rows,returns=returns,lines=lines,indexed=indexed,relative=label(gap),difference=exact(gap),
                      stock=group(["MSFT","AAPL"]),fund=group(["SPY","XLK","XLE","XLB"]))))
`;
export function calculate(prices, horizon, stock, benchmark) {
  return JSON.parse(execFileSync("python3", ["-I", "-c", arithmetic], {
    input: JSON.stringify([prices, horizon, stock, benchmark]), timeout: 5000,
    env: { PATH: process.env.PATH }, stdio: ["pipe", "pipe", "pipe"],
  }));
}

export function verify(data, scope, instrument, measure, rows, [n, d]) {
  const end = rows.at(-1).observed;
  const matches = data.findings.filter(({ mark }) => mark.scope === scope && mark.instrument === instrument &&
    mark.measure === measure && mark.observed === end);
  assert.equal(matches.length, 1);
  const [f] = matches;
  assert.equal(f.mark.revision, data.revision);
  assert.equal(f.method_id, measure.split(".").at(-1));
  assert.deepEqual([f.status, f.residual, f.tolerance], ["checked", "0", "0"]);
  assert.deepEqual(f.operands, rows.map(o => ({ observation_key: o.key, amount: o.amount, factor: "1" })));
  for (const value of [f.value, f.independent]) {
    const { numerator, denominator } = typeof value === "string" ? { numerator: value, denominator: "1" } : value;
    assert.ok(BigInt(denominator) > 0n && BigInt(numerator) * BigInt(d) === BigInt(n) * BigInt(denominator));
  }
}

export function requestHash({ generation, ...body }) {
  return hash(JSON.stringify(body, [...Object.keys(body), ...Object.keys(body.window)].sort()));
}
export function history(data, symbol, candidate) {
  const key = candidate?.key ?? fundId(symbol);
  const rows = data.observations.filter(o => o.candidate.key === key && o.observed >= period.start)
    .sort((a, b) => a.observed.localeCompare(b.observed));
  assert.deepEqual(rows.map(o => o.observed), dates);
  const listing = rows[0].candidate;
  if (candidate) assert.deepEqual(listing, candidate);
  assert.deepEqual([listing.provider, listing.kind, listing.ticker, listing.identifier,
    listing.exchange, listing.instrument_type, listing.currency],
    ["fmp", "listing", symbol, symbol, candidate ? "NASDAQ" : "NYSE_ARCA", candidate ? "stock" : "fund", "USD"]);
  const receipts = data.receipts.filter(r => r.key === rows[0].receipts[0]);
  assert.equal(receipts.length, 1);
  const [r] = receipts;
  assert.deepEqual([r.provider, r.operation], ["fmp", "equity/price/historical"]);
  assert.match(r.content_sha256, /^[a-f0-9]{64}$/);
  for (const o of rows) {
    assert.deepEqual(o.candidate, listing);
    assert.deepEqual([o.provider, o.operation, o.acquired, o.receipts, o.observed],
      ["fmp", r.operation, r.acquired, [r.key], o.session]);
    assert.deepEqual([o.field, o.unit, o.scale, o.currency, o.basis, o.cadence, o.institution],
      ["close", "currency/share", "1", "USD", "splits_only", "Daily", "Financial Modeling Prep"]);
    assert.ok(o.observed <= r.acquired.slice(0, 10));
    assert.match(o.amount, /^\d+(?:\.\d+)?$/);
    const digest = hash([key, o.observed, o.amount, o.basis].join(":"));
    assert.deepEqual([o.key, o.content_sha256], ["close:" + digest, digest]);
  }
  return { rows, listing, key, revision: r.content_sha256 };
}

function cohort(data, group, type, sources, horizon, returns) {
  const i = horizon === "window" ? 0 : 2;
  const ids = group.order.map(s => sources[s].key);
  const selected = data.cohorts.filter(g => g.members.includes(ids[0]));
  assert.equal(selected.length, 1);
  const [g] = selected;
  assert.deepEqual([g.horizon, g.start, g.end, g.basis, g.included, g.exclusions],
    [horizon, dates[i], period.end, "splits_only", ids, []]);
  assert.deepEqual(g.members.toSorted(), ids.toSorted());
  assert.ok(g.membership.reason);
  const operands = group.order.flatMap(symbol => {
    const { rows, key } = sources[symbol];
    const pair = [rows[i], rows.at(-1)];
    verify(data, "cohort", key, "return_pct", pair, returns[symbol][i ? 0 : 1]);
    return pair;
  });
  const measures = ["advancing", "unchanged", "declining", "excluded"];
  const instrument = "watchlist:" + type;
  measures.forEach((name, j) => verify(data, "cohort", instrument, name, operands, [group.counts[j], 1]));
  verify(data, "cohort", instrument, "advancing_fraction", operands, [group.counts[0], ids.length]);
}

export function reconstruct(req, data, listings, stage = () => {}) {
  assert.deepEqual(req.window, period);
  assert.deepEqual([req.role, req.scope, req.currency_mode], ["equities", "monitor", "same_currency"]);
  assert.deepEqual([data.generation, data.guide_sha256, data.method_version, data.request_digest],
    [req.generation, req.guide_sha256, "v1", requestHash(req)]);
  assert.match(data.revision, /^[a-f0-9]{64}$/);
  const symbols = [...funds, ...stocks];
  const sources = {};
  for (const symbol of symbols) {
    const key = listings[symbol]?.key ?? fundId(symbol);
    const code = data.failures.find(f => f.scope === "history" && f.instruments.includes(key))?.code;
    const known = ["missing_data", "ambiguous_listing", "invalid_response", "unresolved_identity", "stale",
      "entitlement", "listing_changed", "timeout", "throttling", "upstream", "consistency_defect"];
    stage(symbol + " " + (known.includes(code) ? code : "source"));
    sources[symbol] = history(data, symbol, listings[symbol]);
  }
  stage("membership");
  const keys = symbols.map(s => sources[s].key);
  assert.deepEqual(req.members, keys);
  assert.deepEqual(req.active, keys);
  const prices = Object.fromEntries(symbols.map(s => [s, sources[s].rows.map(o => o.amount)]));
  const selected = req.selected.split(":")[2];
  const benchmark = req.comparison.split(":")[2];
  const view = calculate(prices, req.horizon, selected, benchmark);
  for (const symbol of symbols) {
    stage(symbol + " dated returns");
    const { key, rows } = sources[symbol];
    verify(data, "history", key, "previous.return_pct", rows.slice(-2), view.returns[symbol][0]);
    verify(data, "history", key, "window.return_pct", [rows[0], rows.at(-1)], view.returns[symbol][1]);
  }
  stage("rebasing and relative points");
  const ends = [selected, benchmark].flatMap(symbol => {
    const { key, rows } = sources[symbol];
    rows.forEach((row, i) => verify(data, "comparison", key, "indexed",
      i ? [rows[0], row] : [row], view.indexed[symbol][i]));
    return [rows[0], rows.at(-1)];
  });
  verify(data, "comparison", req.selected, "relative_pp", ends, view.difference);
  stage("cohorts and breadth");
  assert.equal(data.cohorts.length, 2);
  for (const type of ["fund", "stock"]) cohort(data, view[type], type, sources, req.horizon, view.returns);
  return { sources, view, receipt: { revision: data.revision, guide: data.guide_sha256,
    history: symbols.map(symbol => ({ symbol, revision: sources[symbol].revision,
      acquired: sources[symbol].rows[0].acquired, operation: sources[symbol].rows[0].operation })),
    horizon: req.horizon, selected, benchmark, datedReturns: symbols.length * 2 } };
}
