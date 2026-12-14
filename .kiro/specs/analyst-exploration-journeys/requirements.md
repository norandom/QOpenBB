# Analyst exploration journeys

An analyst can follow a selection across linked views or open an independent investigation that keeps its own instrument, evidence and chart settings. The [brief](brief.md) describes the first end-to-end example and the Bloomberg references.

## Boundary context

This extension connects existing widgets through Explore. It preserves [current chart and source controls](../market-monitor-exploration/requirements.md#4-explore-a-connection), the [Workspace interaction conventions](../../steering/workspace-experience.md) and [financial evidence rules](../../steering/financial-dashboards.md). New feeds, new chart families, financial models, changes to login and collaborative editing are outside scope. The first acceptance journey covers Market Monitor, Historical, Company News, Income, Ratios, FRED, the existing chart editor and Dated evidence. Additional destinations require demonstrated compatibility.

## 1. Discover the next analysis

**Objective** An analyst can select a subject once and see which questions the installed widgets can answer.

1.1 When the analyst opens Explore from a supported watchlist row, chart mark, selected range or table row, Workspace shall identify the selected subject, field, period and source.

1.2 When the analyst requests related analyses, Workspace shall offer searchable destinations from the installed widget library that match the selection and current access, including eligible choices beyond Research chart and Dated evidence.

1.3 When the analyst selects a destination, Workspace shall preview the values it can carry forward, the inputs still required, and whether it will reuse observations or request different data.

1.4 If a visible destination cannot accept the selection, Workspace shall explain the incompatibility and preserve the current view without issuing a substitute query.

1.5 When the analyst opens a destination from Explore, Workspace shall present the existing widget and its applicable controls in a temporary investigation without adding a widget to the source dashboard.

## 2. Follow a selection or branch independently

**Objective** An analyst can scan a watchlist without losing a separate line of investigation.

2.1 When the analyst links views to a monitor selection, Workspace shall identify the participating views and the inputs they follow.

2.2 When the analyst changes the linked listing from MSFT to AAPL, Workspace shall update the linked price and company news views to AAPL without relabeling MSFT results or accepting a late MSFT response as current.

2.3 When the analyst opens an independent branch, Workspace shall retain its opening selection and settings through later changes in the source dashboard or another branch.

2.4 When the analyst detaches a linked view, Workspace shall retain its last confirmed selection and stop following changes from the group.

## 3. Preserve financial meaning across widgets

**Objective** An analyst can distinguish a new presentation of the same observations from a change of dataset, instrument or measurement basis.

3.1 When a destination uses the same subject, Workspace shall retain the verified listing or series identity and each compatible field, date range, cutoff, benchmark, frequency, basis, unit, currency and scale.

3.2 If the destination cannot preserve a material input, Workspace shall show the proposed change and require confirmation before applying it, including a switch from a trading window to fiscal periods or a shorter news window.

3.3 If the destination needs a different or ambiguous subject, Workspace shall require an explicit choice before changing subjects, including the choice of an equity proxy for a macro series such as DFII10.

3.4 When an analyst adds a comparison or changes chart type, Workspace shall keep each plotted value traceable to the contributing rows and disclose unmatched dates, transformations and incompatible units.

3.5 If a destination cannot honor the investigation's historical cutoff, Workspace shall withhold its results from that historical view and offer an explicitly separate current-data view where available.

3.6 If data is missing, denied or temporarily unavailable, Workspace shall distinguish the cause, preserve the return path and offer retry only where permitted.

## 4. Navigate and return

**Objective** An analyst can pursue several questions from the same observation and retrace each step.

4.1 When the analyst follows a compatible destination from another investigation, Workspace shall allow further exploration, including a path from Equities through Income and an annual revenue chart to Dated evidence.

4.2 When the analyst uses Back, Forward or a breadcrumb, Workspace shall restore the chosen step's subject, chart type, filters, selected observations, window, scroll position and keyboard focus while the evidence remains authorized and unchanged.

4.3 When the analyst returns to Income and opens Ratios, Workspace shall keep the earlier revenue chart branch available with its own settings.

4.4 When the analyst returns to the dashboard, Workspace shall restore the originating tab, row, focus and time window without writing any exploration edits to the dashboard. Explicit subsequent changes made on the dashboard shall take precedence.

4.5 The application shall provide keyboard access and visible focus for discovery, preview, branching, navigation, return and personal save.

4.6 If the evidence changes or becomes unavailable during navigation, Workspace shall mark the affected step and require review before replacing its selected observations.

## 5. Save and reopen an investigation

**Objective** An analyst can resume a personal investigation after the original session ends.

5.1 When the analyst explicitly saves an investigation, Workspace shall preserve the permitted branch relationships, widget choices, inputs, selected fields, active step and chart settings in a personal copy.

5.2 The personal copy shall exclude credentials, session identifiers and cached provider responses.

5.3 When the analyst reopens a saved investigation, Workspace shall recheck access and reacquire eligible evidence before displaying results, identifying changed coverage, revisions or source identity.

5.4 If an expected widget is missing or access is revoked, Workspace shall identify the affected step without exposing restricted data and keep authorized branches usable.

5.5 When the analyst exports from a branch, Workspace shall enforce current redistribution rights and limit the export to the selected observations and verified revision.
