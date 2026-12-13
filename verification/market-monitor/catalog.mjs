import { isDeepStrictEqual as same } from "node:util";
import templates from "../../contracts/apps.json" with { type: "json" };
import widgets from "../../contracts/widgets.json" with { type: "json" };
import gallery from "../../contracts/gallery/catalog.json" with { type: "json" };

const annual = "issuer_annual_review";
const monitor = "qopenbb_market_monitor";
const special = new Map([
  ["company_research", "companyResearch"], ["events_documents_story", "eventsDocuments"],
  [monitor, "monitor"],
]);
const review = { name: "Annual Review", tabs: { Review: { id: "Review", layout: [{ i: annual }] } } };
const catalog = { ...widgets, ...gallery.widgets, [annual]: { type: "table" } };
const defaults = [...templates, ...gallery.apps, review];

function check(condition, name) {
  if (!condition) throw new Error(`Invalid exploration binding for ${name}`);
}

function validateTable(id, state, saved, definition) {
  const view = state.chartView;
  const store = saved.storage;
  const expected = catalog[id];
  check(definition.endpoint === expected.endpoint, id);
  check(same(store.chartView, view), id);
  const defaults = params => Object.fromEntries(params.map(p => [p.paramName, p.value ?? null]));
  check(Array.isArray(definition.params) && definition.params.length === expected.params.length &&
    same(defaults(definition.params), defaults(expected.params)), id);
  const effective = { ...defaults(expected.params), ...state.params };
  for (const [param, value] of Object.entries(effective)) {
    check(same(store.params?.[param], value), id);
  }
  if (state.storage?.showSourceTable) check(store.showSourceTable, id);
  const model = state.chartModel;
  if (!model) return;
  const actual = store.default?.chartModel;
  check(actual?.chartType === model.chartType && same(actual.cellRange, model.cellRange), id);
  const fields = definition.data?.table?.columnsDefs?.map(column => column.field);
  check(model.cellRange.columns.every(field => fields?.includes(field)), id);
}

function validateSaved(item, saved, definition) {
  const { i: id, state } = item;
  check(definition?.type === catalog[id].type && !definition.disabled &&
    saved.type === definition.type && saved.sourceId && !saved.disabled, id);
  if (id === annual) {
    check(/^(annual\/start|review-[a-f0-9]{64}\.json)$/.test(definition.endpoint), id);
    return;
  }
  const key = special.get(id);
  if (!key) return validateTable(id, state, saved, definition);
  const stored = saved.storage?.[key];
  const baseline = state.storage[key];
  if (id !== monitor) return check(same(stored, baseline), id);
  // Provisioning anchors the current calendar window at creation.
  check(stored?.role === baseline.role && same(stored.view, baseline.view), id);
}

// For a freshly provisioned candidate. Personal dashboards and existing analyst choices are never migrated.
export function checkInstalled(owned, providers) {
  const reports = [];
  for (const app of defaults) {
    const copies = Object.values(owned).filter(({ content }) =>
      content?.data?.type === "template" && content.data.name === app.name);
    check(copies.length === 1, app.name);
    const data = copies[0].content.data;
    const bindings = [];
    for (const tab of Object.values(app.tabs)) {
      for (const item of tab.layout) {
        const id = item.i;
        if (!(special.has(id) || id === annual || item.state?.chartView)) continue;
        const matches = data.widgets.filter(w => w.widgetId === id && w.innerTab === tab.id);
        check(matches.length === 1 && data.gridLayout[tab.id]?.some(cell => cell.i === matches[0].id), id);
        validateSaved(item, matches[0], providers[id]);
        bindings.push({ tab: tab.id, widget: id, family: item.state?.chartView?.chartType ?? null });
      }
    }
    check(bindings.length > 0, app.name);
    reports.push({ app: app.name, bindings });
  }
  return reports;
}

export async function checkEntry(root) {
  const action = root.getByRole("button", { name: "Explore", exact: true }).first();
  await action.waitFor({ state: "visible", timeout: 15000 });
  check(await action.isEnabled(), "Explore");
  return action;
}
