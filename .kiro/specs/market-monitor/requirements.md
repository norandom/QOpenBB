# Market Monitor requirements

## Introduction

A financial analyst needs to scan the macro backdrop, compare equities and inspect physical and financial commodity exposures without rebuilding a time window across dashboards. Deliver one reusable **Market Monitor** App in QOpenBB Full. It opens three dedicated, full-screen inner tabs in this order.

| Tab | Opening question | Selected detail | Cross-section |
| --- | --- | --- | --- |
| [Macro](#2-macro) | Which rates and conditions changed? | One economic series and its dated releases | Yield curve or same-unit changes |
| [Equities](#3-equities) | Which listings moved most against their benchmark? | Price history and matched benchmark | Ranked movers and breadth |
| [Commodities](#4-commodities) | Which benchmark or contract moved and how did the curve change? | One benchmark, fund or dated expiry | Settlements by expiry or comparable changes |

The [three screen references](../../../docs/market-monitor.md) define the proposed visual hierarchy. The [calculation guide](../../../docs/market-monitor-methods.md) defines the examples, signs, date rules and independent checks. All figures in these exhibits are synthetic. Treat any disagreement between evidence, math, documentation and display as a major bug.

## Boundary context

- **Included** — One saved App, its three tabs, editable lists, common controls, linked detail, verification, saved context and recovery. Each tab uses the entire available Workspace content area.
- **Adjacent** — [Workspace](../analyst-workspace/requirements.md) owns the shell, theme and persistence. [Market data integrations](../market-data-integrations/requirements.md) owns instruments, provider coverage and entitlement evidence. [Factor signals](../factor-signals/requirements.md) owns registered analytics. [Annual Review](../../../docs/issuer-review.md) owns statement reconciliation.
- **Conditional coverage** — The [input register](../../../docs/market-monitor.md#coverage-and-release-boundaries) distinguishes the first deliverable from extended parity. Complete the three core screens independently of unavailable feeds. Keep extended acceptance open until each additional feed passes its own evidence gates.
- **Excluded** — Trade entry, execution, Bloomberg connectivity or branding, redistribution of provider data, synthetic continuous futures, investment recommendations and built-in market narratives. The analyst decides which movements matter.

## Requirements

### 1. One dashboard with three full-screen tabs

**Objective** — Move between markets while retaining one coherent research window.

1.1 When the analyst opens Market Monitor for the first time, QOpenBB shall present Macro as the active tab and Equities and Commodities as the other two persistent tabs.

1.2 When the analyst changes tabs, the selected view shall occupy the full available dashboard area in the same saved dashboard, with the other views removed from the reading and keyboard order.

1.3 The monitor shall keep the tab strip, instrument search, start and end dates, as-of time with zone, refresh control and freshness summary available on every tab.

1.4 When the analyst changes the shared date window or cutoff, all three tabs shall adopt that request while preserving their own selections, list order, filters, benchmark and scroll position.

1.5 When the analyst follows a saved tab link, QOpenBB shall restore that tab within the same dashboard and honor existing access permissions.

1.6 When the analyst focuses or restores a panel, the monitor shall preserve its selection, the current time window and the previous arrangement.

### 2. Macro

**Objective** — Distinguish rates, spreads, dollar strength and financial conditions at their native observation frequencies.

2.1 The Macro tab shall group real yields, breakevens, curve spreads, the broad dollar and financial stress by measure and cadence, with the series identifier, institution, unit, latest observation date, level, prior change and window change available per row.

2.2 When the analyst selects a series, the detail shall show a chronological line, aligned source rows, frequency, seasonal adjustment, publication information where supplied and the selected change calculation.

2.3 While weekly and daily series are visible together, the monitor shall keep weekly observations on their actual dates and identify each row's prior interval.

2.4 Where matched nominal yields are available, the curve shall display labeled maturities in order for one observation date and an optional separately dated comparison, with missing tenors left open.

2.5 If a common curve date or maturity basis is unavailable, the context panel shall expose the reason and offer like-unit rate changes with the actual comparison dates.

2.6 Where economic release data is verified, the analyst shall be able to switch the context panel to an ordered release calendar with event time and zone, reference period, actual, prior, revision and consensus status.

2.7 If the consensus was unavailable before publication or its definition differs from the release, the calendar shall withhold surprise and explain the missing comparison.

### 3. Equities

**Objective** — Find movers within an explicit universe and establish whether a listing outperformed on the same dates.

3.1 When the analyst searches by name or ticker, the Equities tab shall distinguish listings by issuer, exchange, currency, instrument type and share class where supplied before adding a selection.

3.2 The watchlist shall separate stocks, funds and verified cash indices and show the price basis, latest eligible close, observation date, quote currency, previous-session return, window return and trend for each eligible row.

3.3 When the analyst pins a benchmark, the monitor shall show the benchmark identity and common start and end dates for the comparison, with both price paths rebased to 100 and their return difference in percentage points.

3.4 When the analyst ranks a group, the monitor shall use the selected horizon and eligible comparison cohort, show a zero-centered signed ranking and give advancing, unchanged, declining and excluded counts with the denominator.

3.5 If a selected universe lacks verified point-in-time membership, the monitor shall label the result as watchlist breadth and withhold historical index breadth.

3.6 Where verified sector classifications and nonnegative weights exist, the analyst shall be able to switch to a sector map that identifies the size measure, color horizon, classification date and excluded weight.

3.7 When the analyst opens Company Research or Annual Review from a stock row, the destination shall preserve the selected listing and disclose any unsupported time context before showing results.

3.8 If a destination cannot resolve the requested listing, the destination shall withhold another company's data and offer a return to the originating selection.

### 4. Commodities

**Objective** — Compare exposures without confusing a physical observation, a fund price and a futures settlement.

4.1 The Commodities tab shall separate physical benchmarks, listed funds, provider-selected references and dated contracts into labeled groups, preserving the original identifier, currency, quantity unit and price convention.

4.2 When the analyst selects a benchmark, the monitor shall expose the source institution, location, grade where known, native unit, observation date and any unresolved classification.

4.3 When the analyst selects a fund, the monitor shall show its listed share price and identify the documented exposure, including futures or bullion where applicable.

4.4 Where a verified contract chain exists, the monitor shall order dated contracts by expiry and expose exchange, product, month, expiry date, settlement date and quote convention for every point.

4.5 When the analyst selects two compatible expiries, the monitor shall show both settlements and the signed deferred-minus-near spread with the two contract identifiers and original unit.

4.6 If dates, currency, contract specifications or settlement basis disagree, the curve shall leave the affected points unconnected and withhold the spread with the exact failing condition.

4.7 If the installation has no eligible chain, the context panel shall show the coverage reason and offer a dated benchmark history or fund comparison without manufacturing expiries.

4.8 When a contract expires, the monitor shall retain its identity and mark its final observation instead of silently rolling the selection.

### 5. Terminal-style reading and interaction

**Objective** — Scan many rows quickly and inspect a movement without losing the list.

5.1 When the content area measures 1440 × 784 CSS pixels, each tab shall show the grouped monitor, selected history, source observations, context and verification panel together within one viewport, as illustrated in the [screen references](../../../docs/market-monitor.md#visual-acceptance).

5.2 While the analyst scrolls a list, the view shall retain column headings, instrument identity and selected-row indication with tabular right-aligned figures, explicit signs and text equivalents for color.

5.3 When the analyst chooses a row, mark or dated observation, the associated highlights, source rows and calculation shall resolve to the same instrument, date, measure and revision.

5.4 When the analyst selects a chart point, the monitor shall retain the headline cutoff and identify the inspected observation date separately.

5.5 While focus is in the monitor, the analyst shall be able to search, move, select, compare, refresh, focus and restore using the keyboard paths in the [interaction reference](../../../docs/market-monitor.md#keyboard-and-focus).

5.6 While an editable control, input method or Workspace shortcut owns an event, the monitor shall leave that event to its owner.

5.7 When the available width falls below 720 CSS pixels, the tab shall stack content in reading order with a horizontally scrollable table and persistent access to its column labels, selection and evidence.

5.8 When a user changes theme or zoom, the monitor shall preserve signed values, visible keyboard focus, readable units and an equivalent text representation of every chart.

### 6. Ingestion, freshness and recovery

**Objective** — Know which observations were eligible and what changed on refresh.

6.1 When a source responds, the monitor shall validate its requested identity, dates, units, frequency, adjustment basis, duplicates and revision against the [observation contract](../../../docs/market-monitor-methods.md#1-identify-the-observation) before accepting the row.

6.2 When an observation is shown, the monitor shall distinguish its observation time, publication time if known and acquisition time, with an explicit zone for timestamps and date-only precision preserved.

6.3 If evidence cannot establish availability by a historical cutoff, the monitor shall identify the result as retrospective and exclude it from any point-in-time claim.

6.4 When the analyst requests a different context, the monitor shall clear dependent values before displaying the new identity and discard late results from earlier selections.

6.5 When a refresh starts, the monitor shall mark the affected rows as updating within one second and retain any prior figures only under their original identity with their original timestamp and a prior-data label.

6.6 If a provider denies access, rate-limits, times out or returns incomplete, stale or conflicting data, the monitor shall preserve unaffected groups and expose a specific status and retry action for the affected scope.

6.7 When the analyst pauses or resumes scheduled refresh, the monitor shall show the effective cadence and last successful refresh, respect provider limits and prevent overlapping requests from advancing the same panel twice.

6.8 If a quote has no proven delay or market-session status, the monitor shall label the timing as unknown and withhold a real-time claim.

6.9 Where FRED data appears, the monitor shall display the required notice from the [coverage record](../../../docs/reference/cross-asset-inputs.json) and name the originating institution in the chart heading.

### 7. Arithmetic and evidence

**Objective** — Reproduce every number from named observations and distinguish missing evidence from a valid zero.

7.1 The monitor shall calculate rate moves, price changes, indexed comparisons, breadth and contract spreads according to the [versioned method proposal](../../../docs/market-monitor-methods.md) using source precision before display rounding.

7.2 When the analyst opens Verify, the monitor shall show the source identifiers and fields, exact dates and operands, conversion factors, formula with substitutions, result, independent check, signed residual, tolerance, status and matching method-document revision.

7.3 If a denominator, observation, date match or conversion basis fails its method, the monitor shall withhold only the dependent result, preserve the available inputs and state the reason.

7.4 When the analyst changes a display scale, the monitor shall update the chart, axes, hover text, table, substitution and export consistently while keeping original source amounts and the comparison currency identifiable.

7.5 If chart, table, source, documented method or recomputation disagree, the monitor shall block the affected finding.

7.6 When a consistency defect is detected, the release review shall block acceptance as a major defect until a regression demonstrates agreement.

7.7 When the analyst changes a list, selection or period, every descriptive result shall be recomputed from eligible data or withdrawn, with analyst-authored annotations kept separate.

7.8 When the analyst exports a selection, the export shall identify scope, units, source basis, dates, revision and exclusions, respect redistribution permissions and omit credentials.

### 8. Persistence and acceptance

**Objective** — Reopen the same research context and prove that the rendered view agrees with the evidence.

8.1 When a signed-in analyst saves and reopens Market Monitor in a fresh session, the dashboard shall restore the active tab, shared controls and each tab's lists, order, filters, selections, comparisons and layout.

8.2 When the analyst saves at narrow width and returns on desktop, the dashboard shall restore its prior desktop geometry without cross-tab positions or fallback cells.

8.3 When the analyst switches through the sidebar, inner tabs and browser history, each destination shall retain its own arrangement and prevent stale data appearing under another instrument.

8.4 When a saved list is opened without the original entitlement, the monitor shall preserve its identities while withholding restricted values and offering recovery.

8.5 When the bundled template changes, existing personal copies shall retain their edits and access boundaries.

8.6 When a tab is submitted for acceptance, the release review shall record the independent [acceptance journeys](../../../docs/market-monitor.md#acceptance-journeys) against a packaged authenticated Workspace with source revisions and permitted evidence.

8.7 If any extended capability lacks provider evidence, its status shall remain open regardless of successful synthetic layout checks.
