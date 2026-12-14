import assert from "node:assert/strict";
import { isDeepStrictEqual } from "node:util";

// Compare the entire posted source dashboard. Only the monitor's version, deliberate
// selection and role navigation may differ from the last verified owner readback.
export function expectedSourceWrite(before, actual, action) {
  const expected = structuredClone(before);
  const state = (w) => w.storage?.monitor;
  const widget = (content, role) =>
    content.data.widgets.find((w) => state(w)?.role === role);
  const shared = state(widget(expected, "macro"));
  const posted = state(widget(actual, "macro"));
  assert.ok(
    Number.isInteger(posted.version) && posted.version >= shared.version,
  );
  shared.version = posted.version;
  const count = actual.data.numberOfChanges;
  assert.ok(
    Number.isInteger(count) && count >= (before.data.numberOfChanges ?? 0),
  );
  const when = actual.data.lastUpdated;
  assert.ok(
    Number.isSafeInteger(when) && when >= (before.data.lastUpdated ?? 0),
  );
  assert.ok(Math.abs(Date.parse(actual.updated_date) - when) < 1000);
  expected.data.numberOfChanges = count;
  expected.data.lastUpdated = when;
  expected.updated_date = actual.updated_date;
  if (action.role) {
    shared.active_role = action.role;
    expected.data.currentTab = widget(expected, action.role).innerTab;
  } else {
    const view = state(widget(expected, "equities")).view;
    view.selected = action.listing;
    view.last_focus = action.listing;
  }
  if (!isDeepStrictEqual(expected, actual)) {
    const paths = [];
    function diff(a, b, path) {
      if (isDeepStrictEqual(a, b)) return;
      if (a && b && typeof a === "object" && typeof b === "object") {
        for (const k of new Set([...Object.keys(a), ...Object.keys(b)]))
          diff(a[k], b[k], path + "." + k);
      } else paths.push(path);
    }
    diff(expected, actual, "dashboard");
    throw Error(
      "Source write differed outside the explicit edit: " +
        paths.slice(0, 8).join(", "),
    );
  }
}
