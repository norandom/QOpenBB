const digest = 'a'.repeat(64);
export const legacy = {
  version: 1,
  origin: { dashboard: 'c920734a-09ff-426f-991f-11daf4c60724', tab: 'Macro', widget: 'fred' },
  source: { widget: 'economy_fred_series_fred_obb', symbol: 'DFII10',
    start: '2025-03-03', end: '2025-03-04', cutoff: '2025-03-05' },
  coverage: { digest, count: 2, start: '2025-03-03', end: '2025-03-04' },
  chart: { family: 'line', columns: ['period', digest], filters: [] },
};

const byteLimit = 16 * 1024;
export function boundedPayload(tree) {
  const serialized = JSON.stringify(tree);
  if (Buffer.byteLength(serialized, 'utf8') > byteLimit) throw new RangeError(`Maximum ${byteLimit} bytes`);
  return serialized;
}

export function boundaryTree(example) {
  const tree = structuredClone(example);
  const chart = tree.steps[1];
  chart.snapshot.chart = 'line';
  // Use siblings and short synthetic observation keys so the limit measures permitted metadata.
  for (let i = 1; ; i++) {
    const sibling = { ...structuredClone(chart), id: `chart-${i}` };
    if (Buffer.byteLength(JSON.stringify({ ...tree, steps: [...tree.steps, sibling] })) > byteLimit - 128) break;
    tree.steps.push(sibling);
  }
  const keys = tree.steps.at(-1).selectionKeys;
  let remaining = byteLimit - Buffer.byteLength(JSON.stringify(tree));
  while (remaining > 128) {
    const key = `row-${keys.length}-`.padEnd(120, 'k');
    keys.push(key);
    remaining -= key.length + 3;
  }
  keys.push('r'.repeat(remaining - 3));
  return tree;
}
