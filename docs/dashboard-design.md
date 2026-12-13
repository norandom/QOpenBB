# Design a financial dashboard

Follow the [global financial dashboard standard](../.kiro/steering/financial-dashboards.md) for ingestion, calculation, layout and verification. Use this guide to choose the chart and its denominator. [Annual cash flow review](issuer-review.md) · [Dashboard authoring skill](../.agents/skills/qopenbb-dashboard/SKILL.md)

## Bundled layouts

| App | Opening comparison | Evidence |
| --- | --- | --- |
| QOpenBB starter | Income above a shared company and peer row | Linked annual statements and period controls |
| Company Research | Income and company profile, then balance, cash flow and prices | Independent peer choices |
| FRED | Selected series with its chronological observations | The second tab has its own income and spending series |
| Events and Documents | Earnings measures beside their reported and estimated values | Signed variance and supporting documents |
| Historical Chart Gallery | Two charts per overview row and one per family row | Historical source tables with fixed observation windows |
| Annual cash flow review | Selected FMP listing or optional frozen comparison | Exact statement cells, signed checks and method links |

Setup can update prior bundled dashboard layouts when their saved identities and geometry match the shipped defaults. Personal copies and user-rearranged dashboards retain their layouts. Source checks remain independent of the selected visual style.

## Follow the SAP review layout

1. **Orient.** Name the dashboard's research question and identify the effective issuer, period, unit and cutoff. Put common filters together and keep the active selection visible. For a frozen view, show the capture date and preserve its identity on reopen.
2. **Compare.** Pair a compact table of exact observations with a chart driven by the selected row or comparison. In SAP, state the FMP amount, report amount and signed difference in each fiscal year. Let the analyst select a line and year using named keyboard-accessible controls. Use the same organization for another comparison, with domain-appropriate labels such as reported, estimated and signed difference.
3. **Open the evidence next to the finding.** Carry the current selection to the chart, table, substitution and source references. Show the sign convention and units once where they apply to all displayed values. Link the original report at the cited page, statement observation or equivalent locator. Let the reader expand the full signed bridge and independent check in place. Keep lengthy notes and individual rule records in disclosures until opened.
4. **Read the outcome.** Give the verified finding or a specific withholding reason. Keep independently available observations visible when a dependent result is withheld. Link the exact versioned method, and identify its output, assumptions, checks and input or run fingerprint where available. For FCF, use the annual cash-flow method page and keep fiscal-year and market-value dates explicit. [Annual cash flow, equity yield and valuation](annual-cash-flow.md)

Use one native React widget in the controlled Full Workspace fork when linked panels need shared selection, validation state and responsive layout. Native catalog widgets can serve a comparison that already supports those interactions. Either implementation should give the reader the same path from finding to evidence. Keep one coherent research view, stable semantic colors, right-aligned signed numbers and consistent formatting by unit. Use text labels for pass, failure and withholding states.

## Choose a visualization by question

| Research question | Default visual | What the adjacent table must show |
| --- | --- | --- |
| How did a price, yield or macro series move over time? | Line, with dates in chronological order and gaps for missing observations | Date, series, value, units and any adjustment basis |
| How do quarterly or annual results compare? | Grouped columns for discrete periods and comparable series | Fiscal period end, metric, reported amount and currency |
| Which issuers or strategies ranked highest? | Horizontal bars sorted by the metric, with a zero baseline | Rank, issuer, value and comparison window |
| How is a holding nested within a portfolio? | Sunburst for a meaningful path such as portfolio → sector → holding. Each ring adds one level | Full path, leaf exposure, parent total and share of parent |
| Where is portfolio exposure concentrated at one date? | Treemap sized by nonnegative exposure or weight. Color may encode a separately labeled return or valuation ratio | Holding, group, exposure, portfolio weight, as-of date and color metric |
| Where did money or an allocation go? | Sankey when each link has a source, destination and amount in a common unit. Label calculated allocations explicitly | Source, destination, amount, period and any residual needed to reconcile a node |
| How did composition or mix change? | Stacked columns for additive amounts, or 100% stacked columns for shares | Component amounts, totals and the denominator used for shares |
| What explains the change between two totals? | Waterfall when opening value plus signed contributions equals closing value | Opening value, each signed contribution and closing value |
| How dispersed are outcomes? | Histogram for one distribution, box plot for comparisons, range bars for explicit low/high pairs | Bin bounds and counts, quantiles and sample size, or the actual low/high values |
| Is there a relationship between two measurements? | Scatter; use bubbles only for a meaningful third nonnegative measure | Observation ID, both coordinates, units and optional size measure |
| Where are unusually large or small values concentrated? | Heatmap for a rectangular matrix with a common color scale | Row key, column key and numeric cell value |
| How does a model's conclusion follow from its inputs? | Lines for indexed paths or daily returns; bars for a common-window difference | Run or selection, observation dates, inputs and matching output values |
| Which filings or events explain a change? | Dated event markers or an ordered event list alongside the financial series | Event date, description, issuer and document link |

Use area for a magnitude whose baseline matters. For a single market quote use a labeled value and timestamp; a trend needs multiple observations. Different units generally deserve separate aligned charts. Label both axes explicitly if a combination chart genuinely needs a second scale. The [chart gallery](chart-gallery.md) shows native styles, sample data and interpretations.

## Choose the denominator before choosing the shape

A sunburst works when the reader needs to follow a path through levels. A treemap works when the reader needs to spot the largest allocations across many holdings. Give each leaf one parent and size it once. In a $100m long-only portfolio, a $12m holding occupies 12% of the treemap. If its sector totals $30m, that same holding is 40% of its sector. Label the denominator in the table and tooltip. A P/E multiple or profit margin can drive a labeled color scale. Use a sorted bar or dot plot when comparing those ratios is the main question. For a long/short book, label gross absolute exposure explicitly or split the long and short sides.

A Sankey needs measured transfers or a reproducible allocation rule. For example, revenue can branch into cost of revenue and gross profit for the same issuer and fiscal period. Label this as a derived revenue allocation. Verify incoming and outgoing amounts at every intermediate node and identify rounding or unallocated amounts. Keep direction explicit and link widths nonnegative. The gallery includes working [Sankey](chart-gallery.md#sankey), [sunburst](chart-gallery.md#sunburst) and [treemap](chart-gallery.md#treemap) examples.

Stack bars when the components are mutually exclusive, measured in the same units and add to a meaningful total. Keep series order and colors stable across periods. Use ordinary stacks when the size of the total matters and 100% stacks when the question is about mix. Show the absolute total beside every normalized stack and leave a zero-denominator share undefined. Use separate lines for prices, yields or returns over time. For component-by-component comparisons across periods, grouped bars give each series a common baseline.

## Organize the analysis in calculation order

Before laying out an App, walk one issuer through the proposed model. For each step, write down what the analyst has learned and which decision that enables next. A step earns space on the opening tab when a later decision uses its output. Put reference material on a named secondary tab.

| Step | What supplies the answer | What the analyst sees |
| --- | --- | --- |
| Fix the comparison | Listing, announcement or fiscal period, source and units | A common selection and an explicit comparison question |
| Establish what happened | The reported and comparison observations that the calculation consumes | A chart suited to the comparison, beside the exact source values |
| Measure and investigate | A verified model output and evidence for the same issuer and period | Signed difference, formula and check status, followed by the relevant filing or transcript |
| State the finding | The verified result and what the cited evidence supports | A bounded conclusion. If a required input or check is missing, show the specific open item |

Repeat the walk after changing the issuer. Every dependent chart, table, document lookup and finding must carry the new selection or show why evidence is unavailable. For an independent control such as a transcript quarter, keep its effective period visible.

## Earnings Review

Open **My Dashboards → Events and Documents** and follow the release through four decisions.

1. **Select the release.** Confirm the issuer and report date. The historical Microsoft example opens on July 30, 2025. The transcript’s fiscal quarter is a separate selection.
2. **Measure the difference.** Check the publication timestamp and the vintage of the FMP estimate. Only a verified estimate recorded before the release can enter a comparison. Check the unit, currency and scale before using the difference.
3. **Investigate the difference.** Inspect the filing and call transcript for a supported explanation. Check the issuer, fiscal period and document date. A nearby headline alone does not establish the cause.
4. **State the finding.** Report which measure exceeded or fell short of the estimate, by how much, and what the evidence leaves open. The exact figures, units and source rows stay available in this view.

The December 13, 2026 development check of Microsoft’s July 30, 2025 release returned actual EPS of 3.65. FMP supplied no qualifying estimate vintage or publication timestamp. The chart and conclusion withheld the comparison. The [earlier calculation example](../artifacts/reviewed/events-and-documents/earnings-review.md) records the arithmetic under the earlier review rules. It cannot establish the timing of the estimate.

## Reuse the exploration editor

Start with the existing Workspace chart editor and its linked table. Preserve source identifiers, original decimal amounts, listing, date, revision, financial basis, scale and currency through each action. Use [Market Monitor’s investigation sequence](market-monitor.md#investigate-a-move) for return, personal copies and research access.

| Starting view | Check before interpreting the plot |
| --- | --- |
| Annual Review | Compare issuer and provider series over the same fiscal dates. Inspect the signed residual and original report page. |
| Company Research | Check each listing and metric period. Remove a peer and inspect a remaining source row. |
| Starter | Select a numeric field in the source grid. A requested annual period does not prove annual flow coverage. Keep the raw amounts and disclose missing coverage. |
| FRED | Inspect the series, originating institution, transformations and observation dates. |
| Events and Documents | Keep actuals and eligible estimates tied to one release. Inspect publication and vintage separately. |
| Historical gallery | Filter a supported frozen price or return series. **Start live investigation** opens a separate installed price view for the same symbol. Check its dates and adjustment settings. Other gallery families can lack compatible source identities. |

Reject a missing field, unsupported family or stale source mapping visibly. Verify the installed template and the saved view, including provider defaults. A daily split-adjusted price chart must keep the close field, daily interval and adjustment setting together. In an isolated signed session, change the plotted subset and follow a mark to its exact row. Check that returning restores focus and leaves the parent dashboard unchanged through autosave.

## Lay out the chart and its evidence

Give the comparison panels a common top edge. Allocate enough width to the exact comparison matrix to show meaningful fiscal-year groups, as in the SAP review. For a chart-led comparison such as annual revenue, use about 62% chart and 38% table as a starting point. On a 40-column desktop grid that is approximately **25 columns for the chart and 15 for the table**. Size the shared panel for the labels and number of observations the reader compares.

Show the plotted category or date and first numeric value together without horizontal scrolling. Give these columns explicit widths and clear any inherited pin that consumes the space they need. Keep period, unit and currency visible where they can vary. Both panels must respond to the same issuer, date window, provider and filters. For derived results show the plotted result and enough inputs or a clear formula to reproduce it. A missing observation stays missing in both panels.

At narrow widths, stack the panels in the same logical reading order. Keep the selection and its evidence adjacent. Give a genuinely wide fiscal matrix a labeled, keyboard-scrollable region and keep the rest of the view within the viewport. Keep the issuer-name and symbol inputs side by side inside their control row. Use full width for a second chart-and-table pair comparing a different unit or period. Put detailed evidence and methodology below the primary comparison.

The Company Research Income widget shows the same three fiscal years in both panes. In the desktop capture, Apple's fiscal 2024 revenue column corresponds to the September 28 row and its USD 391.04 billion revenue. The narrow layout puts those rows directly below the chart. [Narrow-screen capture](../artifacts/reviewed/dashboard-design/company-income-mobile.png)

![Company Research annual income chart beside its dated source values in USD](../artifacts/reviewed/dashboard-design/company-income-desktop.png)

## Accept a dashboard in Workspace

1. **Verify the numbers first.** Recalculate joined identities and every displayed material result from the source values or a retained fixture at source precision. Verify listing, period, currency, scale, signs, source identity and required method versions. Check independent results, tolerances and authorized source destinations. For a frozen review, check the exact snapshot and method document identities before relying on them.
2. **Compare the visible panels.** Open the actual saved Workspace tab at desktop and narrow widths, then use both pointer and keyboard to select and inspect evidence. Assert that chart values, table cells, substitutions, report page links, check results and output statuses match the verified payload. Check that labels and values remain readable, the intended interactions work, and wide data scrolls inside its own panel.
3. **Exercise change, rejection and recovery.** Change the listing, period, row or scenario the dashboard supports. Observe the same effective context across its dependent views. Test a valid response followed by missing, stale or inconsistent evidence. Identity or arithmetic inconsistency in the data the panels share should make the affected analysis unavailable, clear the previous finding and provide a specific recovery action. A supported response with a withheld model result still shows the source observations and the model's reason. Verify that a subsequent valid response restores the correct view.
4. **Save and reopen.** Use a fresh authenticated background browser to verify the saved dashboard, supported selections, units, method and evidence references. Record the runtime revision, checks and remaining evidence gaps. A successful response or visible chart establishes rendering only. Report financial reconciliation and source verification from the checks that exercise those contracts. [Verification policy](../.kiro/steering/testing.md)
