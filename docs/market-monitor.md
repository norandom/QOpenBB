# Market Monitor

**Full Workspace candidate.** Open one dashboard and switch among **Macro**, **Equities** and **Commodities**. Each tab occupies the whole Workspace content area. A shared date window follows the analyst. Selections, benchmarks and list positions stay local to each tab.

[Acceptance requirements](../.kiro/specs/market-monitor/requirements.md) · [Technical design](../.kiro/specs/market-monitor/design.md) · [Implementation progress](../.kiro/specs/market-monitor/tasks.md) · [Calculations and evidence](market-monitor-methods.md) · [Chart selection](dashboard-design.md#choose-a-visualization-by-question)

## Investigate a move

1. Select an instrument and check its provider, units, observation date and cutoff. Open **Coverage** for acquisition times. A newly retrieved series can contain old observations.
2. In history, choose **1M**, **3M**, **6M**, **YTD**, **1Y**, **3Y**, **5Y** or enter dates. Presets count back from the selected end date. **Reset to shared window** discards the local range. **Apply to all tabs** changes the shared dates. Check the coverage message before comparing observations.
3. Choose **Explore** from history or a watchlist row. Filter **Period** in **Source observations**, then use **Set Up** to select measures. Check the included and excluded counts. Select a mark or a source row to inspect the exact amount, units, scale, date and source revision. Trace the operands in [the calculation guide](market-monitor-methods.md). An unverified schedule can support observed levels while leaving a change unavailable.
4. Use **Research widgets** to inspect compatible evidence. For comparisons, check the matched dates and each side’s unmatched count. Missing observations stay missing. A matched-date scatter plot describes association only. If units, dates or rights prevent a view, inspect the reason and the underlying rows.
5. Choose **Return** to resume the original selection. **Save as personal copy** saves permitted controls and source choices. Reopening reacquires data and may require review of changed coverage. Verify the edition again before citing a result. Export requires separate rights and a matching current source.

### Follow a listing or keep a separate investigation

From an Equities row, **Explore** opens the selected observations in the main work area. Use **Chart**, **Set Up** and **Customize** in the chart editor, or select a row in **Source observations**. Expand the series name to inspect its full instrument ID and revision. Choose **Add data** to search the installed widgets. Choose **Income**, review the fiscal period and count, then **Confirm and open**. If the widget cannot honor the monitor cutoff, **Open separate current-data view** starts a branch with its own edition.

In Income, select a measure and choose **Open chart editor**. **Add data** offers other fields from that statement when their dates, units, currency, scale and reporting basis support comparison. Select a row to open **Dated evidence**. Use the breadcrumb to return to Income and open **Ratios**. **Branches** restores a previous chart with its selection and filters. **Monitor companions** links Historical and Company News to the watchlist while the Income investigation keeps its original listing.

Use **Save personal investigation** to retain the branches and selected settings. Open the personal copy and choose **Reopen investigation** to reacquire the evidence. Review a changed edition before using the replacement values. The packaged example used synthetic financial inputs. [Chart walkthrough and screenshots](../.kiro/specs/analyst-exploration-journeys/native-chart-flow.md)

### Read related news

Check the listing above the FMP headlines. For a macro or commodity topic, select, change or remove a related listing. A labeled proxy supplies company news only. Check publication timing, the effective news window and any uncertain timezone before linking an article to a move. Earlier cutoffs can exclude recent or undated reports. An empty panel establishes no conclusion about market activity. Headlines never enter the calculations.

### Interpret a warm return

An eligible return can still send a browser request while the Python process reuses the same acquisition. Compare **acquisition time** and **source revision**, then check the upstream provider count. Changing the cutoff, leaving a verified interval, incomplete coverage, a different login or a process restart can require another acquisition. A refresh subject to the minimum interval may retain a previously verified observation with its original timestamp.

## Packaged exploration checks

Use the [candidate image identities and rollback record](reference/market-monitor-exploration-candidate.json) to identify the tested Full installation. The [signed results](reference/market-monitor-exploration-release.json) bind the [calculation guide](market-monitor-methods.md) by SHA-256 and record a cutoff of 11 December 2026 at 00:00 UTC. These checks apply to that candidate. A published image has its own registry digest.

![QOpenBB Equities history with MSFT and XLK indexed to 100](../artifacts/reviewed/market-monitor-exploration/equities811.png)

*Full candidate `0bfcb97`, FMP split-adjusted USD per share, 4–10 December 2026.* The chart indexes each series to 100 at its first eligible observation. To reproduce a point, divide the selected close by that series’ starting close and multiply by 100. The signed capture matched all ten source rows to response revision `63c25eb0319237cbb67829e04fde7f8b60146f59f942e3ab2de1443aa56406b3`. The displayed 98.13 is an index level.

The separate range checks traced four SPY and XLK observations on 8–9 December, two DFII10 levels on the same dates and two WTI levels on 2–3 December. Each native series excluded nine lookback rows. The [return trip](reference/market-monitor-exploration-navigation.json) required six initial FRED acquisitions and three on return. Three instruments lacked verified schedules.

The seven journeys cover Market Monitor, Starter, FRED, the historical gallery, Annual Review, Company Research and Events and Documents. Each journey changed the plotted selection, checked its source and returned to the original view. The gallery made no live request.

FMP returned ten MSFT company headlines and ten SPY proxy headlines. None had a verified timezone. Native macro and commodity news remain unverified. Live export was denied under the tested grants. A controlled grant permitted one row. See the [verification log](../.kiro/specs/market-monitor-exploration/tasks.md#implementation-notes) for the failure and recovery checks.

## Configure an isolated Full installation

Use matching Workspace, data API and modeling images. Full setup checks discovery and the calculation guide before adding Market Monitor. If the check fails, correct the image versions and run setup again. Setup preserves personal edits and respects a deleted copy. The base pair can serve ordinary Apps without the private modeling listener.

Keep FMP_API_KEY and FRED_API_KEY on the data API. For a licensed analyst, replace the example UUID below with the Workspace account UUID (the `uuid` field returned at login). Keep session tokens private. Set the following values in the installation’s private `.env` and recreate the affected services.

```dotenv
QOPENBB_MONITOR_PROVIDERS=fred,fmp
QOPENBB_MONITOR_ENTITLEMENTS='{"00000000-0000-4000-8000-000000000001":["fred","fmp"]}'
QOPENBB_MONITOR_REDISTRIBUTION='{}'
```

The modeling service intersects the deployment list with the signed-in user’s grants. An absent grant denies access. Export also requires explicit redistribution rights for each source in the separate UUID map. The example grants no export rights.

Check provider terms before enabling a feed. The modeling process can reuse complete observations for the same signed login for up to 60 seconds. Omit `QOPENBB_MONITOR_REUSE_PROVIDERS` to allow reuse for granted providers, set it to `fred` to allow only FRED, or set it to an empty string to disable reuse. This setting grants no access. Each login has room for 64 acquisitions within a process-wide 64 MiB payload limit. Use a single modeling process or route each session consistently to the same worker. Export checks rights and fetches fresh evidence independently.

Refresh is manual by default. When the feed budget permits scheduled updates, set `QOPENBB_MONITOR_REFRESH_FLOOR_MS` in the shared installation environment and recreate Workspace and modeling. Workspace uses this interval in milliseconds to schedule requests. The modeling service enforces the minimum spacing between refreshes of an instrument across tabs. Review observation dates and source timestamps in Verify before treating a refreshed series as current.

## Visual target

Use the dense watchlist, row-level trends, signed performance columns and stacked detail views in [Bloomberg's workstation illustration, page 19](https://lei.bloomberg.com/assets/resources/Bloomberg_LEI_Webportal_UserGuide.pdf#page=19) as the visual reference. The [Launchpad account](https://bloomberg.com/company/stories/innovating-a-modern-icon-how-bloomberg-keeps-the-terminal-cutting-edge) informs linked selections and page switching. These are QOpenBB proposals. Exact pixel parity with an individual terminal configuration remains unmeasured.

All three drawings show the content area with **synthetic figures**, including the contract identifiers. They specify placement, density, reading order and worked calculations. They establish no market observation or entitlement. The deployed App must load the installation's data and derive all figures, instrument descriptions and statuses from that evidence.

## Macro

![Macro monitor with grouped rates and funding on the left, a ten-year real-yield chart and source rows on the right, and the nominal curve and rate check below.](assets/market-monitor-macro.svg)

Start with the change in the real yield. Select a date to see its source level and the preceding observation. The nominal curve below is a separate comparison. Cyan identifies the selected date and amber the prior date, with text labels on each line required in the working view. Tenors are ordered categories. The two-year nominal example uses [FRED DGS2](https://fred.stlouisfed.org/series/DGS2). A real yield does not fill a missing nominal tenor. Switch the lower panel among Curve, Changes and Releases when covered. Weekly financial conditions occupy their own group below the visible daily rows.

## Equities

![Equities monitor with a stock list and a separate fund group, the selected listing's close, dated observations, a zero-centered ranking and the return calculation.](assets/market-monitor-equities.svg)

Scan the largest moves, then select a stock. The opening state shows a single price series. Pin SPY to switch the history to two indexed paths and inspect both original closes. The fund group remains separate from the six-stock ranking. Turn the context panel to Breadth to see three advancing, one unchanged and two declining stocks in this fixture. A benchmark qualifies as a comparator only on matching dates and price conventions.

## Commodities

![Commodities monitor with physical observations, funds and illustrative dated contracts in separate blocks, a WTI price history, matched dates, a settlement curve and signed return.](assets/market-monitor-commodities.svg)

The top selection inspects WTI Cushing. The lower curve is an independently labeled hypothetical oil contract chain. Selecting its January and February points exposes a deferred-minus-near spread of −0.40 USD per barrel. No WTI benchmark observation enters the curve. Without a verified contract feed the lower panel explains the coverage gap and offers the eligible benchmark or fund comparison. Never populate the contract block with exchange-traded fund rows.

## Visual acceptance

Measure inside the QOpenBB content area after subtracting the sidebar and Workspace chrome. Open each SVG at native size for the 1440 × 784 reference. Use the same grouping and comparable synthetic inputs for geometry review.

| Surface | Observable target |
| --- | --- |
| Common strip | First 72 px contain identity, active tab, search, date window, cutoff, refresh and focus controls. Retain the three tabs while a panel is focused. |
| Main monitor | Approximately 62% of usable width. Keep the ID, instrument, unit, last, previous change, window change, trend and date aligned. Show at least nine instrument rows when supplied. |
| Detail | Remaining 38% holds selected history above five dated source observations. The active point and source row share a date. |
| Lower band | Context and Verify align with the columns above. Keep the formula, status and evidence actions visible without opening another page. |
| Typography | Tabular numbers, 14 px reference body, at least 12 px metadata, 31 px reference row pitch, thin square dividers and 6 px gutters. Apply the [global palette and interaction rules](../.kiro/steering/financial-dashboards.md). |
| Wide and compact | At 1920 × 1080 reveal more rows and history. From 720 to 1199 px allow local table scrolling and stack the lower pair if needed. Below 720 px use monitor, history, source, context, Verify in that order. Never scale the entire desktop canvas down to fit. |

At reference size, use ±2 percentage points for column share and ±3 px for row pitch. Require no clipped signs, values, controls or headings. Green and red accompany explicit direction and sign. They express numeric movement only. Provide non-color series identifiers, visible focus, chart data tables, an accessible name for each control and a light theme with equivalent contrast. Accept the dense desktop view only when the list and evidence remain legible at 100% and usable at 200% zoom.

## Keyboard and focus

| Action | While focus is in the dashboard |
| --- | --- |
| Change view | Left and Right on the tab strip, Enter to activate. Remember last focus per tab. |
| Find and add | Slash opens search. Up and Down move through matches. Enter confirms identity. Plus adds a row. |
| Inspect | Up and Down move between rows. Enter opens evidence. Shift+Enter pins a compatible comparison. |
| Verify | With Verify focused, 1 opens source rows, 2 the method, 3 the independent checks. |
| Control | R refreshes, F toggles focused panel, Escape closes the topmost overlay or restores focus, question mark opens shortcut help. |

Provide pointer and touch equivalents. Preserve the shell's save, navigation and accessibility shortcuts. Avoid global shortcuts while typing. A screen reader should announce the newly selected instrument, date, unit and result once per settled selection.

## Coverage and release boundaries

The [November 18 checkpoint](provider-coverage.md#cross-asset-and-macro-inputs-checkpoint-2026-11-18) and [input register](reference/cross-asset-inputs.json) establish historical API examples only. Revalidate each initial row against the installed provider, requested dates and entitlement. Candidate names in a reference drawing do not expand accepted coverage.

| Tab | Initial evidence to exercise | Further evidence required |
| --- | --- | --- |
| Macro | FRED DFII10, T10Y2Y, T10YIE, DTWEXBGS, STLFSI4 and NFCI. Preserve Friday cadence on the last two. | Nominal tenors, overnight rates, vintage histories and actual publication times. Release-calendar consensus needs pre-release evidence. |
| Equities | FMP historical prices for SPY, XLK, XLE and XLB. Verify MSFT and at least one other individually selected stock on the release build. | Cash indices, point-in-time members, sector weights, intraday quotes, adjustments and exchange-specific calendars require separate qualification. |
| Commodities | FRED DCOILWTICO and DHHNGSP with EIA attribution. FMP DBC and GLD as funds. Only Henry Hub carries an explicit spot classification in the accepted input register. | Dated contracts, settlement feeds, calendars and contract specifications. Preserve the [instrument distinctions](provider-coverage.md#commodity-prices-and-futures-are-different-instruments). |

Use the installed FMP listing search, profile and historical price operations and FRED series retrieval as starting points. The quote operation alone establishes no streaming or delay guarantee. Verify each operation against [the maintained route inventory](../contracts/routes.json). Where coverage is absent, give the missing eligibility condition and retain the useful part of the view. Ship neither licensed rows nor example results as live defaults. The default proposed refresh mode is manual. The sample freshness count means eligible rows divided by requested rows in the displayed groups. In the product the status must name any stale, excluded or failed rows. Scheduled refresh is opt-in within documented feed limits.

## Candidate installation check

On 12 December 2026 the local Full candidate used QOpenBB runtime sources from `cc04efe`, Workspace `f771c27` and data API `5efa7b6`. Dagger 0.21.8 built the Linux images with four concurrent Python downloads and six retries. The table records the local image manifest digests without the `sha256:` prefix.

| Service | Candidate | Rollback |
| --- | --- | --- |
| Workspace | `2b301b6918cbfdf00f7433ae2d09c4bce8fce034811839d20b9b21d6b691ac6e` | `bcc3d6a041fa5d5ce50f890cadd29c4c697307b5e661c61e339ed2925b443575` |
| Data API | `a99339e7eb8a718a097064b4b4c8870d18e7da84a503cb5b9661b74861323027` | `d40c01019b9753353444416b642e9d86efe11f8f044944d496a79e5a1261c73c` |
| Modeling | `ce4fd937f44fd6117952c684c6816750418a63f9b4529343e070ef74987d9928` | `f5c7c7f1e776f217233b16810d5d3ad5913cc3d9d9cfe32c720a40a8949dbdf4` |

[The installation probe](../verification/market-monitor/candidate.py) verified seven seeded Apps, anonymous denial and signed monitor discovery. Setup added no duplicates on rerun. The edited private copy retained its ownership and content digest across rollback. The restored containers matched all three candidate identities.

[The base-pair check](../verification/market-monitor/ordinary.mjs) opened Starter and FRED in Chromium 156.0.8078.4 at 1440 × 784 with modeling stopped. Both source tables rendered and the Starter panels retained their side-by-side layout. [The restored listener check](../verification/market-monitor/preflight.mjs) found eight models, no authenticated diagnostic failures and successful logout. The journeys below qualify monitor behavior separately.

## Macro verification

The [MM3 receipt](reference/market-monitor-mm3.json) identifies the three installed images and the two date windows. With the earlier listener, five of the six Macro groups received capacity refusals. The revised listener admitted all six concurrently. Provider reads remain serialized per source.

[Independent recalculation](../verification/market-monitor/macro-check.mjs) matched DFII10 changes in basis points for 4–10 December 2026 and STLFSI4 and NFCI changes in points for 20 November–4 December. The comparison used the 11 December 00:00 UTC cutoff. The series are retrospective and freshness is unknown. T10Y2Y, T10YIE and DTWEXBGS displayed levels only because their calendars lack review. A synthetic missing session split the chart and exposed the exclusion reason. Release consensus and a verified nominal curve remain open.

## Packaged verification

The following checks used the isolated Full installation with Workspace `14611ce`, data API fork `5efa7b6` and runtime sources from `db838cb`. Each receipt identifies the local images. The Annual Review overlay enabled the cross-dashboard checks. The earlier rollback exercise above used a separate set of images.

| Evidence | What the analyst can verify |
| --- | --- |
| [MM1 · Layout](reference/market-monitor-mm1.json) | Each reference content area used a 62 percent watchlist and a 31 pixel row pitch. With the sidebar open in a 1440 pixel browser, the available width fell just below 1200 pixels. All tabs kept full width and switched to a scrolling layout. The evidence panel moved below the fold, so the single-screen alignment and readability checks did not pass at that width. Across ten sidebar cycles Market Monitor retained full width and Annual Review retained at least 97 percent. The first keyboard pass used live reads. Repeated layout measurements reused 144 identical responses in memory within the same login. |
| [MM2 · Reopening a saved copy](reference/market-monitor-mm2.json) | A 480 pixel save reopened at 1920 pixels with three selections, separate pane sizes, row anchors and the same cutoff. Back, Forward, theme changes and 200 percent CSS zoom preserved the checked display. Browser fixtures supplied an upgraded catalog, an unresolved euro listing and read-only membership. The reader retained a local selection across tabs, sent no dashboard writes and lost the change on reload. A fresh owner login confirmed the saved copy. |
| [MM3 · Macro](reference/market-monitor-mm3.json) | Compare the six series with the calendar restrictions above. The receipt separates observed levels from eligible moves. |
| [MM4 · Equities](reference/market-monitor-mm4.json) | The signed FMP check compared AAPL with SPY and XLK, then MSFT with XLK. Each comparison checked previous-session and window returns for four funds and two stocks. Both issuer destinations returned to MSFT. Splits, ties, missing sessions and mixed currencies used fixtures. |
| [MM5 · Commodities](reference/market-monitor-mm5.json) | Inspect source dates and units for WTI and Henry Hub via FRED and for GLD and DBC via FMP. The dated history fallback used Henry Hub. Negative and missing prices and paired futures settlements used fixtures. |
| [MM6 · Recalculation](reference/market-monitor-mm6.json) | Compare five DFII10 observations with the chart, table and tooltip. The account lacked redistribution rights. Only synthetic records were downloaded at native, million and billion scales. Five corruptions were introduced and reversed. |
| [MM7 · Access](reference/market-monitor-mm7.json) | Anonymous and signed-out discovery returned 401. The signed gateway rejected foreign origins on discovery and every operation. Missing credentials, throttling, provider failure, overlapping requests and revocation during display were simulated. |

Use the [calculation guide](market-monitor-methods.md) to trace an instrument from its observation to the comparison. A successful historical comparison does not establish a current quote, an observation available at the time or a right to redistribute data.

## Acceptance journeys

| Journey | Required evidence before acceptance |
| --- | --- |
| MM1 · Navigation | At 1440 × 784 and 1920 × 1080, open each tab via keyboard and pointer. Capture bounds, headings and focus order. Switch to Annual Review through the sidebar and return ten times. Require the active grid to occupy at least 90% of available width with no fallback cells. |
| MM2 · Saved context | Set three distinct selections and a shared cutoff. Save at 480 px. Sign in again at desktop width. Compare all list identities, ordering, tab, benchmark, period, widths and positions. Exercise Back, Forward, theme switch and 200% zoom. |
| MM3 · Macro | Independently recompute the displayed move for a daily rate and a weekly index. Inject a missing observation and a post-cutoff revision. Require visible gaps and the correct availability classification. Verify the FRED notice and institution attribution. |
| MM4 · Equities | Change the selected listing and benchmark. Delay the old response, remove a session, simulate a split and mix currencies. Verify ranks, counts, source fields and withholding. Open issuer research and return to the same selection. |
| MM5 · Commodities | Contrast a negative WTI observation with a missing one. Verify Henry Hub units and both fund identities. Without a chain require the explained fallback. Qualify chain support separately with two expiries, a mismatched settlement and expiry rollover. |
| MM6 · Evidence | Recalculate all worked examples from the operands independently of the displayed answers. Compare exact source rows, chart points, values, scales, units, tooltips, exported rows and method hashes. A deliberately corrupted result must block acceptance. |
| MM7 · Operations | Test no credentials, revoked access, throttling, late responses, loss of one provider and recovery. Preserve unaffected selections. Verify no provider key, session token or restricted payload enters an export or public evidence. |

Record the packaged image digests, cutoff, parameters, source editions, browser and viewport, redacted request evidence and actual results per journey. Use the [isolated browser rules](../.kiro/steering/testing.md). Track unavailable checks as open. Screenshots alone cannot qualify a result.
