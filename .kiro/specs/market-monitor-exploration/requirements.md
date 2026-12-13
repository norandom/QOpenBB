# Market Monitor exploration requirements

The [Workspace development mode spec](../workspace-dev-mode/requirements.md) supersedes the browser sign-in procedure below. Its original checks remain historical evidence.

## Introduction

An analyst can start with one observation, inspect its source, compare exposures and return to the same monitor. The [existing monitor contract](../market-monitor/requirements.md) continues to govern financial meaning, access, saved state and layout. The [component inventory](brief.md) records the available starting points.

## Scope

All three tabs share the chart, research, news and session behavior below. Local development access is independently selectable. Workspace owns personal copies and saved layouts. Provider integrations own feed coverage. This change excludes persistent market data storage, public anonymous access, redistribution rights and automated investment conclusions.

## 1. Open a disposable local instance

**Objective** — A developer can reach the dashboard without entering credentials on every launch.

1.1 When the developer explicitly sets `QOPENBB_DEV_AUTO_LOGIN=1` on an isolated local test launch, QOpenBB shall open the browser in a normal signed session for that instance’s test account without showing a login prompt.

1.2 Unless the launcher establishes development mode, disposable project ownership and loopback-only exposure, QOpenBB shall refuse automatic login. A forwarded request, browser parameter or flag alone shall never grant access.

1.3 When the flag is absent or disabled, or the analyst signs out, Workspace shall require normal login until another explicitly enabled local launch. Shared and release installations shall retain ordinary authentication even with the flag set.

1.4 The launcher shall keep credentials and session tokens out of URLs, logs, command arguments, screenshots and saved dashboard state. The signed session shall retain all provider, export, expiry and revocation checks.

## 2. Change the chart horizon

**Objective** — An analyst can distinguish a short move from a longer trend.

2.1 Each dated history shall offer 1M, 3M, 6M, YTD, 1Y, 3Y, 5Y and custom dates, with an explicit end date and a reset to the shared monitor window. Unsupported ranges shall show the limiting coverage.

2.2 When the analyst chooses a preset, the chart shall count back from the selected end date, clamp missing month days to month end and use January 1 for YTD. It shall retain the as-of cutoff and show actual first and last eligible observations, gaps and excluded periods.

2.3 When the analyst changes the chart range, the chart, linked source rows, comparison, selected calculation and scoped export shall use the same observations. The shared watchlist window shall remain unchanged until the analyst chooses **Apply to all tabs**. Each affected result shall identify its window.

2.4 When chart history extends beyond loaded data, the monitor shall request the necessary evidence and show any partial coverage. It shall never relabel a truncated series as full history or fabricate observations between dates.

## 3. Inspect and control charts

**Objective** — An analyst can identify a value’s origin and inspect it without leaving the dashboard.

3.1 Every monitor chart shall display a visible source label, instrument or series ID, unit, applicable currency and basis, and observation period. Where provider and originating institution differ, the chart shall identify both. Multi-source charts shall label each series.

3.2 When the analyst uses a chart’s controls, Workspace shall support focus, zoom, pan, reset, source table and **Explore** through existing chart controls where applicable. Every action shall have a keyboard path and preserve visible focus.

3.3 When the analyst selects a mark or a source row, the chart, table, inspector and source link shall resolve to the same observation and revision. Derived values shall expose inputs, formula, substitution, check and the corresponding versioned [method](../../../docs/market-monitor-methods.md). A mismatch shall block the affected result.

3.4 When controls or news open and close, the monitor shall preserve its available width, layout and selection, including after sidebar navigation. At the original reference sizes the default view shall retain the five linked panels. Narrow views shall keep source labels and controls reachable.

## 4. Explore a connection

**Objective** — An analyst can test a relationship in existing Workspace widgets and save a personal investigation.

4.1 When the analyst chooses **Explore** from a row, mark or chart, Workspace shall open a temporary analysis view carrying the selected observations, benchmark, dates, cutoff, source revision, units and adjustment basis. Opening this view shall leave the original dashboard intact.

4.2 The view shall offer the existing chart editor, gallery, linked source table and compatible research widgets. It shall explain unavailable choices, preserve original observations and identify any fresh acquisition separately.

4.3 When the analyst adds a second series, the view shall support dated overlays, matched-date scatter plots and instrument-by-date heatmaps where compatible. It shall disclose missing pairs, alignment rules and transformations. Different units shall require labeled separate scales or a verified common basis.

4.4 When the analyst switches chart types or edits a series, the view shall keep each plotted value traceable to its source rows. It shall withhold unsupported calculations and shall never infer causality from co-movement.

4.5 When the analyst closes the view, Workspace shall restore the prior tab, focus, row, scroll position and window. **Save as personal copy** shall preserve permitted settings and links across sessions without copying session data or overwriting bundled templates.

4.6 Across the seven bundled Apps, each analytical chart or compatible data table shall expose the same selection, source, **Explore** and return behavior through the existing Workspace chart and exploration widgets. A dashboard may style the shared controls. A different renderer or a display-only replacement shall not stand in for an available interactive widget.

4.7 When an analyst selects a range or filters rows, the linked chart and table shall update together and identify the included and excluded observations. The analyst shall be able to change fields, add or remove a comparison, inspect individual points and reset the exploration without changing the saved source dashboard.

4.8 When the analyst follows a selection to another compatible widget, Workspace shall preserve the meaningful entity, time and evidence context, identify changes in coverage or basis before applying them and provide a reversible path back to the original selection.

## 5. Reuse verified data during a session

**Objective** — Returning to a tab avoids repeated provider calls while preserving access and freshness.

5.1 While a signed session remains valid, the Python analytics layer shall reuse eligible observations in bounded process memory. It shall write no cache entries to PostgreSQL, disk, browser storage or a separate cache service.

5.2 When an analyst returns to an unchanged tab within the freshness interval, the monitor shall add zero provider calls for eligible cached observations. Concurrent equivalent requests shall share one acquisition. A chart-only change within available coverage shall reuse the same evidence.

5.3 Before reuse, the service shall verify current permissions, trusted session identity, provider, instrument, field, basis, dates, cutoff, frequency, transformation and applicable method and source versions. A missing session identity shall disable reuse. Two logins for the same account shall never share entries.

5.4 When cached values appear, the monitor shall retain acquisition time, observation time, revision and freshness status. A cache hit shall never advance the acquisition clock. Manual refresh and due scheduled refresh shall acquire fresh observations and reject late results from earlier requests.

5.5 When data expires, access changes, a session ends or the service restarts, invalid entries shall become unavailable. Failures shall remain visible with retry. Prior data shall carry its original label and timestamp only while still authorized. Export shall independently recheck rights and revision.

## 6. Read related reporting

**Objective** — An analyst can read relevant headlines without losing the selected instrument or confusing news with evidence of a cause.

6.1 Each tab shall offer a compact **Related news** panel beside the analysis, with a keyboard-accessible expanded view. Rows shall show publication time and zone, publisher, headline, relevance label and original article link, newest first with duplicates removed.

6.2 When a listing is selected, the panel shall reuse the installed FMP company-news widget and its date and paging limits. When a macro series or commodity is selected, the panel shall use qualified topic coverage or an explicitly identified related listing. The analyst shall see and be able to change or remove a proxy.

6.3 If no relevant feed or proxy is available, the panel shall say so and offer a choice of eligible listings. It shall distinguish missing coverage, no stories, denied access and temporary failure. It shall never silently substitute a default issuer or unrelated headlines.

6.4 When the analyst selects an earlier date or cutoff, the panel shall disclose its effective news window, exclude later publications and withhold undated items from historical claims. A long chart horizon shall never imply equal news coverage.

6.5 When the active topic changes, the panel shall clear unrelated stories and ignore late responses. A news failure shall leave verified charts usable. News text shall never enter financial calculations.

## 7. Demonstrate the complete journey

**Objective** — A reviewer can reproduce the behavior and distinguish live coverage from simulated checks.

7.1 Before acceptance, verification shall exercise enabled and disabled local launches, rejected nonlocal access, logout, expiry and ordinary signed deployment access. It shall confirm that no credential appears in retained evidence.

7.2 In isolated authenticated Workspace, verification shall trace one live example per tab from provider rows through chart, editor, source table and calculation. It shall cover a date change, incompatible comparison, damaged result, recovery, keyboard navigation, narrow layout and reopening a personal copy.

7.3 For a Macro → Equities → Commodities → Macro round trip, verification shall record redacted provider call counts, session isolation, cache age, explicit refresh, simultaneous requests and revocation. A fresh session shall acquire its own evidence.

7.4 Verification shall distinguish live company news, labeled proxy results, native topic coverage and controlled failures. The release record shall identify tested feeds, dates, source revisions, image identities and remaining gaps. Synthetic examples alone shall never qualify a live feed.

7.5 Before adoption, verification shall demonstrate an interactive journey for every bundled App, including a selection that changes the plotted data, inspection of its exact source rows and return to the original view. The historical gallery shall remain explicitly historical.
