# Chart exploration in Workspace

Approved interaction change for Market Monitor investigations.

An analyst selects MSFT in Market Monitor and opens Explore. The selected data opens in a temporary chart and source table in the main work area. The header shows the instrument, field and period. The existing chart editor dock owns chart setup and customization. The analyst can start working with the data immediately.

## Add data

- Give the chart one **Add data** action alongside its chart controls. Open the Workspace widget search interface with the current selection and compatible installed widgets. Use the existing journey checks to resolve the choices and their inputs.
- Show the outcome on each choice. A chart supports up to two measures from the same authorized widget response. For example, annual revenue and gross profit can share an axis when their fiscal dates, frequency, basis, units, scale and currency match. Earnings per share has different units and stays unavailable for that axis. A different analysis opens its own temporary widget. For example, choosing Income for MSFT opens the fiscal-period controls, while choosing Company News opens a document view. Request a decision when the transfer needs a proxy, a different period basis or current data beyond a historical cutoff.
- Keep the dashboard's ordinary Add Widget action available for deliberate dashboard edits. Selecting a result while exploring operates on the temporary investigation.

## Return to an observation

Show a compact path above the widget, for example **Market Monitor › MSFT › Income › Revenue**. Back restores the chart, selected rows, filters and focus. From Income, opening Ratios creates a sibling. Both appear in the branch selector. Keep edition and source detail available from the selected observation. Keep private save in the investigation actions.

## Acceptance walkthrough

From the MSFT watchlist row, open Explore, change the chart type using the existing editor, open Income through Add data, inspect annual revenue and then open Ratios. Recover the previous revenue chart using the path. Exercise the same controls with the keyboard, check the installed light and dark themes, and verify zero implicit dashboard writes. Include a separate compatible-series case and an incompatible-unit case before enabling in-chart additions.

## Verified in Chromium

Workspace `cf585f92d26d` opened the MSFT observation in the chart editor on entry. The plot and axes fit the desktop work area in both themes. The chart gallery scrolled independently. Choosing Grouped Bar changed the category axis from horizontal to vertical and drew a horizontal bar. Keyboard selection added annual gross profit beside revenue and reported the incompatible per-share measure. Switching to Ratios and returning recovered the chart. A fresh browser context reopened the saved investigation with both measures.

The packaged run used synthetic provider observations, the installed widget catalog and private Workspace storage. It recorded one explicit private save and zero implicit dashboard writes. A separate smoke check on the running development dashboard opened the chart, searched for Income and returned focus to the originating row without a browser login.

[Browser receipt](../../../artifacts/reviewed/analyst-exploration-journeys/native-chart-flow/receipt.json) · [Light theme](../../../artifacts/reviewed/analyst-exploration-journeys/native-chart-flow/source-opening-light.png) · [Dark theme](../../../artifacts/reviewed/analyst-exploration-journeys/native-chart-flow/source-opening-dark.png) · [Fiscal comparison](../../../artifacts/reviewed/analyst-exploration-journeys/native-chart-flow/two-fiscal-series.png)
