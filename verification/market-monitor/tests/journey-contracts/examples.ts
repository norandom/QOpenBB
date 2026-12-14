import type {
  ConfirmedPlan, Destination, Evidence, FollowEvent, FollowRequest, JourneyRecipe,
  Listing, ObservationRef, Plan, Result, SavedStep, SavedTree, Selection,
  SelectionView, Series, Snapshot, Stamp, Step, Transfer, Tree,
} from "../../../../vendor/workspace/terminalpro/src/lib/exploration/journey/types";

const microsoft = {
  kind: "listing", provider: "fmp", symbol: "MSFT", venue: "NASDAQ", listingId: "fmp:NASDAQ:MSFT",
} as const satisfies Listing;
const apple = { ...microsoft, symbol: "AAPL", listingId: "fmp:NASDAQ:AAPL" } satisfies Listing;
const series = {
  kind: "series", institution: "Federal Reserve Board", dataset: "FRED", seriesKey: "DFII10",
} as const satisfies Series;

const fiscal = {
  source: "FMP", dataset: "income", instrument: microsoft.listingId, field: "revenue",
  period: "2025-06-30", basis: "annual", unit: "currency", currency: "USD",
  scale: "1", revision: "fiscal-v1", rowId: "msft-2025-revenue",
} as const satisfies ObservationRef;
const rate = {
  ...fiscal, source: "FRED", institution: series.institution, dataset: series.dataset,
  instrument: series.seriesKey, field: "rate", period: "2025-03-03", basis: "daily",
  frequency: "d", unit: "percent", currency: null, revision: "fred-v1", rowId: "dfii10-0303",
} satisfies ObservationRef;
const laterRate = { ...rate, period: "2025-03-04", rowId: "dfii10-0304" };
const window = { start: rate.period, end: laterRate.period };
const stamp = {
  source: rate.source, dataset: rate.dataset, revision: rate.revision, coverage: window,
  cutoff: "2025-03-05", availableAsOf: null, rows: [rate, laterRate],
} satisfies Stamp;
const range = {
  origin: "range", subject: series, field: rate.field, period: window, stamp,
  rows: [rate, laterRate], inputs: { window, frequency: "d", transform: "lin" },
} satisfies Selection;
const income = {
  origin: "table-row", subject: microsoft, field: fiscal.field, period: { start: fiscal.period, end: fiscal.period },
  stamp: { ...stamp, source: fiscal.source, dataset: fiscal.dataset, revision: fiscal.revision,
    coverage: { start: fiscal.period, end: fiscal.period }, rows: [fiscal], cutoff: null },
  rows: [fiscal], inputs: { period: "annual", basis: fiscal.basis, currency: fiscal.currency, limit: 5 },
} satisfies Selection;

const snapshot = {
  chart: null, axes: { x: "period", y: ["revenue"] }, comparison: null, filters: [],
  selectedKeys: [fiscal.rowId], window: income.period, scroll: { top: 80, left: 12 },
  focus: { kind: "row", key: fiscal.rowId },
} satisfies Snapshot;
const step = {
  id: "income", parentId: null, preferredChildId: "chart", destination: "equity_fundamental_income_fmp_obb",
  selection: income, stamp: income.stamp, snapshot,
} satisfies Step;
const chart = { ...step, id: "chart", parentId: step.id, preferredChildId: null, destination: "research-chart" } satisfies Step;
const tree = { rootId: step.id, activeId: chart.id, steps: new Map<string, Step>([[step.id, step], [chart.id, chart]]) } satisfies Tree;
const saved = {
  id: step.id, parentId: null, preferredChildId: chart.id, destination: step.destination,
  selectionOrigin: income.origin, subject: microsoft, field: fiscal.field, inputs: income.inputs, selectionKeys: [fiscal.rowId],
  period: income.period, stamp: { source: fiscal.source, dataset: fiscal.dataset, revision: fiscal.revision,
    coverage: income.period, cutoff: null, availableAsOf: null, digest: "a".repeat(64) }, snapshot,
} satisfies SavedStep;
export const savedTree = {
  version: 2, rootId: step.id, activeId: chart.id,
  origin: { dashboard: "c920734a-09ff-426f-991f-11daf4c60724", tab: "Equity", widget: "income" },
  source: { widget: step.destination, symbol: microsoft.symbol, field: fiscal.field, edition: "live", start: fiscal.period, end: fiscal.period, cutoff: fiscal.period },
  steps: [
    saved, { ...saved, id: chart.id, destination: chart.destination, parentId: step.id, preferredChildId: null },
  ],
} satisfies SavedTree;
const first = { groupId: "monitor", generation: 1, listing: microsoft } satisfies FollowEvent;
const next = { ...first, generation: 2, listing: apple } satisfies FollowEvent;
const pending = { ...first, memberId: "news", accessRevision: "grant-1", inputs: { page: 0 } } satisfies FollowRequest;
const replacement = { ...pending, ...next } satisfies FollowRequest;

export function completions(view: SelectionView): readonly [FollowRequest, Result<SelectionView>][] {
  return [[replacement, { ok: false, reason: "denied" }], [pending, { ok: true, value: view }]];
}

export const mark = { ...income, origin: "mark" } satisfies Selection;
export const watchlist = {
  ...income, origin: "watchlist-row", field: "close", rows: [],
  stamp: { ...income.stamp, dataset: "prices", rows: [], revision: null },
  inputs: { interval: "1d", adjustment: "splits_only" },
} satisfies Selection;

export const proposed = {
  destination: "equity_fundamental_income_fmp_obb", source: watchlist, subject: microsoft,
  field: fiscal.field, inputs: income.inputs, changes: [
    { key: "period", before: null, after: "annual", disposition: "defaulted" },
    { key: "interval", before: "1d", after: null, disposition: "dropped" },
  ], missing: [], acquisition: "request", definitionRevision: "income-v1", accessRevision: "grant-1",
} as const satisfies Plan;

export const accepted = { ...proposed, accepted: true } satisfies ConfirmedPlan;

export function preview(transfer: Transfer) {
  const [choice] = transfer.discover(range, []);
  return choice && transfer.preview(range, choice, { proxy: apple });
}

export async function inspect(destination: Destination, evidence: Evidence, accepted: ConfirmedPlan, signal: AbortSignal) {
  const result = await destination.open(accepted, signal);
  return result.ok && evidence.verify(step.stamp, result.value);
}

export function copies(codec: JourneyRecipe) {
  return [codec.encode(tree, { ...savedTree, digests: new Map(savedTree.steps.map(s => [s.id, s.stamp.digest])) }), codec.decode(savedTree)];
}

export function invalid(destination: Destination, plan: Plan, signal: AbortSignal) {
  // @ts-expect-error Opening a preview would bypass confirmation.
  destination.open(plan, signal);
  // @ts-expect-error A follow group carries a verified listing.
  const macro: FollowEvent = { ...first, listing: series };
  // @ts-expect-error Personal copies cannot hold cached evidence rows.
  const cached: SavedStep = { ...saved, rows: [fiscal] };
  // @ts-expect-error A numeric fiscal count must survive the handoff.
  const limit: Selection["inputs"] = { limit: "five" };
  return [macro, cached, limit];
}
