---
inclusion: always
---

# Financial dashboards in QOpenBB

Apply this standard to new and existing dashboards, ingestion adapters, financial methods and changes to their display contracts. Treat a disagreement between the source interpretation, model, API, method page or rendered result as a **major bug**. Block the affected finding and release until a regression check demonstrates the correction. A genuine difference between two reported sources is an observation to explain. Preserve both amounts and the signed residual.

Build reusable open-source components. Bind factual descriptions to returned observations, method decisions and source metadata. Never hardcode issuer findings, success or failure language, dates, results or forecast assumptions in a generic renderer. Keep historical examples explicitly identified and separate from live analysis. The analyst supplies interpretation and assumptions.

## Trace each displayed figure

1. **Identify the observation.** Record the effective provider request, dataset and field, issuer and listing or series ID, observation window and frequency, publication and acquisition times, cutoff, source revision and report locator. Protect credentials and licensed evidence. Distinguish a live request, retrospective capture, historical example, forecast and analyst assumption.
2. **Verify ingestion.** Match response identity to request, validate types and coverage, detect duplicates, gaps, stale responses and unexpected revisions. Preserve raw value, source sign, currency, scale, unit and adjustment basis. Record each conversion once. Distinguish a missing field, unsupported split, sourced zero and explicit absence. A missing value leaves a gap. Never use a default ticker, zero or a prior response to fill it.
3. **Map to the calculation.** Join on the applicable identity and dates. Distinguish fiscal years from calendar years, period flows from balances, original from restated columns, IFRS from US GAAP and trading from reporting currency. Check standalone versus cumulative periods and the consolidation perimeter. Keep provider metrics distinct from house calculations even when their names coincide.
4. **Reconcile independently.** Use original observations to recompute the signed formula, scale, denominator and date alignment independently of the production output. Compare before display rounding. State the tolerance and its units, tie to the report or other independent reference where required, and retain the residual and check outcome. Preserve the method ID and version, assumption set, inputs, outputs and run identity. Separate arithmetic success from source validation.
5. **Publish one version.** Carry the same effective selection and evidence identity through the finance API, chart, matrix, substitution, source link and checks. Link each modeled finding to its maintained step-by-step method in `docs/`. Bind the exact document revision to the method and result. Verify the served page against its source. For annual FCF, yield and projected value use the [annual method](../../docs/annual-cash-flow.md).
6. **Change context together.** Clear dependent findings while loading or when a check fails. Handle late responses, errors and stale cache entries explicitly. Retain independently valid evidence with its own status. Explain withholding at the affected result. Do not silently substitute another period, source, accounting basis or method.

## Organize the view in calculation order

Use the [Annual Review](../../docs/issuer-review.md) as the reference. Lead with the question, selected entity or series, dates, source, unit and status. Keep common controls together. Pair the comparison with its source observations or selected equation, then show the exact matrix and expandable checks. Link marks, rows, substitutions and source destinations by observation identity. A raw observation needs its source and unit. A derived result also needs its formula, inputs, method and verification.

Use the [chart selection guide](../../docs/dashboard-design.md#choose-a-visualization-by-question), [denominator rules](../../docs/dashboard-design.md#choose-the-denominator-before-choosing-the-shape) and [worked gallery](../../docs/chart-gallery.md) before choosing a chart. Keep chart selection guidance there. Use the existing Workspace controls, linked parameters and saved-state contracts. Preserve personal copies when changing bundled templates.

Reuse the shared [Workspace styles](../../vendor/workspace/terminalpro/src/components/Widgets/EquityAnalysis/workspace.css). Use compact square panels, thin dividers, numbered headings, right-aligned tabular figures and explicit signed deltas. Dark surfaces use #090e14, #0e151d and #1b2836 with #2a3846 rules. Amber #ffb648 identifies stages and FMP in issuer comparisons. Cyan #51d6dc identifies evidence and the issuer series in those comparisons. Label series and statuses in text. Preserve meaningful chart palettes and use accessible light-theme equivalents.

Start a desktop chart and source pair at 25 and 15 of 40 columns with aligned tops. Below 720 px of available panel width stack the pair in reading order. Give a wide matrix its own keyboard-scrollable viewport. Keep units, controls and evidence accessible. Respect [Workspace behavior](workspace-experience.md) and [verification policy](testing.md).

## Make the observations available for exploration

Use the existing Workspace chart editor, gallery, linked tables and compatible research widgets across dashboards. Apply the dashboard palette and density through shared theme settings and scoped styles. Preserve the controls, keyboard behavior and selection events. Where a compact mark cannot host the controls, expose the same actions from its row. Avoid building a second chart editor or drawing a static substitute for a supported chart.

Let the analyst select observations, filter a range, change fields, add a comparison and follow the selection into a compatible widget. Show which rows are included and which are missing. Preserve source, units, basis, dates, cutoff and revision across handoffs. Explain any required change of basis before applying it. Make return and reset explicit. Keep exploration temporary until the analyst chooses to save a personal copy.

Verify the full interaction in Workspace. Change a selection, check the exact plotted rows and linked calculations, inspect the source and restore the original view. A chart that renders correctly can still fail this journey.

## Prove the join in the running product

- Test the generated catalog against installed widget IDs, parameters, groups, defaults, endpoints, source columns and chart field order. Confirm that plotted values and the adjacent table use the same filtered response and date order.
- In an isolated authenticated browser, trace representative raw responses through normalized rows and independent calculations to actual cells, marks, labels, units, links and disclosures. Check exact signs and dates. A screenshot or successful request alone cannot establish numerical correctness.
- Change the issuer, series or period, test a missing or damaged response and recovery, exercise keyboard and narrow layouts, then save and reopen in a fresh session. Verify that old data cannot appear under the new selection.
- Record the release, cutoff, tested coverage, failures and unsupported cases. Limit acceptance to the verified issuers, methods and data sources. Keep synthetic tests and live evidence distinguishable.
