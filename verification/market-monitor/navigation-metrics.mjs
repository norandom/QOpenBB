export function widthCheck(m) {
  if (!(m.available > 0 && m.width >= m.available * .9 && m.width <= m.available + 1)) return "width";
  if (m.cells !== 2 || !m.full) return "fallback";
  return null;
}

export function check(m) {
  if (widthCheck(m)) return widthCheck(m);
  if (!m.aligned || !(m.share >= 60 && m.share <= 64)) return "columns";
  if (!(m.minPitch >= 28 && m.maxPitch <= 34 && m.maxPitch >= m.minPitch)) return "pitch";
  if (!(m.strip > 0 && m.strip <= 72)) return "strip";
  if (!(m.supplied > 0 && m.visible >= Math.min(9, m.supplied))) return "rows";
  if (!(m.sources >= 5 && m.linked)) return "sources";
  if (m.headings !== 5 || !m.controls || !m.evidence) return "panels";
  if (!m.readable) return "clipping";
  return null;
}

// Playwright serializes this function into the application page. Only geometry and checks leave it.
export function measure(grid) {
  const box = node => node.getBoundingClientRect();
  const one = selector => grid.querySelector(selector);
  const all = selector => [...grid.querySelectorAll(selector)];
  const fits = node => node.scrollWidth <= node.clientWidth + 1 && node.scrollHeight <= node.clientHeight + 1;
  const inside = (node, parent = grid) => {
    const a = box(node), b = box(parent);
    return node.checkVisibility() && a.width > 0 && a.height > 0 && a.left >= b.left - 1
      && a.right <= b.right + 1 && a.top >= b.top - 1 && a.bottom <= b.bottom + 1;
  };
  const visible = node => inside(node) && fits(node);
  const area = key => one('[data-area="' + key + '"]');
  const panels = ["monitor", "history", "source", "context", "verify"].map(area);
  const [list, history, source, context, verify] = panels.map(box);
  const table = one(".monitor-table");
  const rows = all(".monitor-row");
  const instruments = rows.filter(row => inside(row, table) &&
    box(row).top >= box(one(".monitor-table thead th")).bottom - 1);
  const pitches = instruments.map(row => box(row).height);
  const sources = all('[data-area="source"] .monitor-source-row')
    .filter(row => inside(row, area("source").querySelector(".monitor-body")));
  const selected = one('.monitor-row[aria-current="true"] [data-row]')?.dataset.row;
  const controls = all(".monitor-controls button").filter(node => node.checkVisibility());
  const actions = all(".monitor-actions button");
  const tabs = all('.monitor-navigation div[class~="group/widget"] > button');
  const bounds = box(grid), surface = one(".monitor-surface");
  const content = box(one(".monitor-content"));
  const readable = [surface, ...panels, ...all(".monitor-table thead th, .monitor-selection a")]
    .every(visible) && table.scrollWidth <= table.clientWidth + 1 &&
    all(".monitor-row th, .monitor-row td:nth-child(n+3)").every(fits) &&
    sources.every(row => [...row.cells].every(fits)) &&
    bounds.bottom <= innerHeight + 1 && bounds.right <= innerWidth + 1 && bounds.top >= 0;
  return {
    width: bounds.width, height: bounds.height, available: box(grid.closest("#workarea")).width,
    cells: grid.querySelectorAll("[data-widget-id]").length,
    full: Math.abs(box(surface).width - content.width) < 2 && Math.abs(box(surface).height - content.height) < 2,
    share: 100 * list.width / (list.width + history.width), strip: list.top - bounds.top,
    aligned: list.right <= history.left && list.top === history.top && history.bottom <= source.top &&
      source.bottom <= verify.top && list.bottom <= context.top && context.right <= verify.left,
    supplied: rows.length, visible: instruments.length, sources: sources.length,
    minPitch: Math.min(...pitches), maxPitch: Math.max(...pitches),
    linked: !!selected && sources.length > 0 &&
      sources.every(row => row.querySelector("[data-instrument]")?.dataset.instrument === selected),
    headings: panels.filter((panel, i) => {
      const h = panel.querySelector("h2");
      return h && h.textContent.startsWith("0" + (i + 1) + " ") && visible(h);
    }).length,
    controls: tabs.length === 3 && controls.length >= 8 && [...tabs, ...controls].every(visible),
    evidence: actions.length === 3 && actions.every(b => visible(b) && !b.disabled),
    readable, bounds: panels.map(panel => {
      const { x, y, width, height } = box(panel);
      return [x, y, width, height];
    }),
  };
}
