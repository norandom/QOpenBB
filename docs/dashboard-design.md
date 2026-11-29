# Design a financial dashboard

The opening view should answer one research question. Give the main finding a chart and put the observations that support it in a table beside it. For example, annual revenue calls for fiscal-year columns next to the fiscal period ends, reported currency and revenues. Put issuer identity and links to filings below that pair. A screen of statement fields makes the reader reconstruct the comparison.

For a modeled finding, start with the verified output, its date and its trace. For an earnings variance, put actual, estimate and signed difference on the same row. For free cash flow yield, show the cash-flow period and the market-value date. The chart and its adjacent table use the same rows. [Financial modeling skill](../.agents/skills/qopenbb-financial-modeling/SKILL.md) · [Dashboard authoring skill](../.agents/skills/qopenbb-dashboard/SKILL.md)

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
2. **Measure the difference.** Compare reported EPS and revenue with the FMP estimates. Read the model’s signed difference beside its source inputs. A missing estimate leaves the difference unavailable.
3. **Investigate the difference.** Inspect the filing and call transcript for a supported explanation. Check the issuer, fiscal period and document date. A nearby headline alone does not establish the cause.
4. **State the finding.** Report which measure exceeded or fell short of the estimate, by how much, and what the evidence leaves open. The exact figures, units and source rows stay available in this view.

In the Microsoft example, reported EPS of 3.65 exceeded the FMP estimate of 3.37 by 0.28 per share. The revenue comparison uses its own axis and carries the original source amounts through the same calculation. [Exact inputs, chart sample and independent checks](../artifacts/reviewed/events-and-documents/earnings-review.md)

To exercise this sequence on a packaged deployment, run `verification/modeling-journey/packaged.py` with `--earnings-review` and the three image identities. The browser checks source values and chart marks, the model run, document selection, save and reopen, and what the analyst sees during a model outage. [Packaged verification](../verification/modeling-journey/README.md)

## Lay out the chart and its evidence

Use the golden ratio as a starting proportion for the usable content width. Give the chart about 62% and the table 38%. On a 40-column desktop grid that is approximately **25 columns for the chart and 15 for the table**. A native widget can use the same proportions internally and share its controls and query. Give both panels a common top edge. Size their height for the labels and the number of observations a reader must compare.

Show the plotted category or date and first numeric value together without horizontal scrolling. Give these columns explicit widths and clear any inherited pin that consumes the space they need. Keep period, unit and currency visible where they can vary. Both panels must respond to the same issuer, date window, provider and filters. For derived results show the plotted result and enough inputs or a clear formula to reproduce it. A missing observation stays missing in both panels.

At narrow widths, place the table immediately below the chart when keeping two columns would clip either panel. Keep the issuer-name and symbol inputs side by side inside their control row. Use full width for a second chart-and-table pair comparing a different unit or period. Put detailed evidence and methodology below the primary comparison.

The Company Research Income widget shows the same three fiscal years in both panes. In the desktop capture, Apple's fiscal 2024 revenue column corresponds to the September 28 row and its USD 391.04 billion revenue. The narrow layout puts those rows directly below the chart. [Narrow-screen capture](../artifacts/reviewed/dashboard-design/company-income-mobile.png)

![Company Research annual income chart beside its dated source values in USD](../artifacts/reviewed/dashboard-design/company-income-desktop.png)

## Accept a dashboard in Workspace

Open the actual saved Research tab at desktop and narrow widths. Check that the chart paints, its title identifies the measure, the table is visible alongside or directly below it, and the controls fit. Compare a tooltip against the matching table row and the API response. Change the listing or period once and verify both views update. Save, reopen, and confirm the style, units and selection survive. A model dashboard must complete an actual evaluation and display the returned observations, including any explicitly withheld series.
