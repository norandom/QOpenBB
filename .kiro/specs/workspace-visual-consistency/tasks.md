# Workspace visual consistency implementation tasks

Each numbered task is a 1–3 hour work unit. The controller owns shared contracts and joins. Run at most two disjoint implementation tasks together, independently review each change and serialize installed-product verification. Use the existing [complexity checker](../../../docs/complexity.md). The production limits below are 400 physical lines per file, 300 logical units per file and 50 logical units per function.

- [x] 1. Capture the release comparison set
  - Use the installed baseline with reproducible observations. Record revision, issuer, period, selection, viewport, sidebar width and mode. Capture the seven catalog Apps in both modes and representative expanded, collapsed and 390 px drawer states. Capture Monitor → Explore → grouped horizontal bars → Income → Return with matched selections. Record actual bar orientation, source row and focus at return. Retain a pre-existing personal copy with explicit series colors, widget geometry, linked parameters and selected instrument for the candidate run.
  - [Release comparison, screenshot checksums and retained copy](release-baseline.md) passed independent review.
  - Screenshot and fixture evidence only. Production complexity limits do not apply.
  - _Requirements: 1.4, 4.4, 5.1, 5.2, 5.3_

- [x] 2. Establish the measured styling scope and shared theme roles
  - First register maintained fork paths in the existing inventory and run the checker. Identify oversized legacy files before edits. Use scoped styles or cohesive extraction and obtain path-specific review for any outstanding exception.
  - Define the approved dark/light pairs in workspace-surfaces.css, bind shell and work-area aliases and verify the existing appearance setting reaches a frame and a portaled menu together. Reopen to check persistence. Freeze the role names before consumer work.
  - Workspace `71663ec` passed source review and the combined scope check. On port 44201, Ctrl+M changed the open menu and widget frame together in both modes. Reload restored the choice after Workspace saved it. [Installed appearance check](../../../artifacts/local/visual-pilot/appearance.json)
  - _Depends: 1_
  - _Requirements: 1.1, 1.2, 1.3, 3.4_

- [x] 3. (P) Align desktop and mobile navigation
  - Distinguish current destination, hover, keyboard focus and drop target. Verify accessible current state, real dashboard and folder names, compact labels on focus and hover, dashboard tabs, Enter/Space disclosures with announced expanded state and saved width, expansion and tree position after collapsing and reopening.
  - At 390 px verify access to Search, Apps, available library entries and personal dashboards. Dismiss the drawer and verify focus returns to Menu.
  - Check changed sidebar, tree and mobile navigation components against the production limits.
  - _Boundary: native sidebar, dashboard tree and mobile navigation_
  - _Depends: 2_
  - _Requirements: 2.1, 2.2, 2.3, 3.1, 4.1_

- [x] 4. (P) Apply financial roles to Annual Review and Market Monitor
  - Bind feature surfaces, controls and Annual Review chart options to the shared roles. With the same issuer and period, verify stage, provider and evidence cues, signed and flat movements, and specific stale, missing, withheld and failed messages. Preserve accounting signs and compare units, period and series across plot, legend and inspector.
  - Check both widgets' maintained styles and chart options against the production limits.
  - _Boundary: EquityAnalysis and Monitor widget directories_
  - _Depends: 2_
  - _Requirements: 1.1, 1.2, 1.3, 3.1, 3.2, 3.3, 4.1_

- [x] 5. Align native grid and chart defaults
  - Apply roles through the active AG Grid theme and native chart default composition. Inspect mounted headers, hovered rows and focused cells. Verify comparable figures align and retain signs, units and scale. Confirm explicit palettes and series colors survive a theme switch.
  - Check shared table and chart-default modules against the production limits.
  - _Depends: 2_
  - _Requirements: 1.1, 1.4, 3.3, 3.4, 4.1_

- [x] 6. Preserve the investigation during chart-panel reflow
  - Keep the existing chart editor, source and branch mounted or restore the same origin-keyed session across shell layout changes. Verify the 25:15 split at 720 px of available panel width and reading-order stacking at 719 px. Resize the sidebar at a fixed viewport and cross the 800-to-700 px shell transition with an open branch. Verify internal matrix scrolling, visible focus, breadcrumb, selected row and return to origin.
  - Check investigation layout and any common session owner against the production limits.
  - _Depends: 3, 5_
  - _Requirements: 2.1, 2.4, 4.2, 4.3_

- [x] 7. Align Add data results with native chart controls
  - Place the outcome or disabled reason beside each result. Exercise native ranking, keyboard navigation, preview and compatible-series checks. Change appearance with the picker open and verify the selected rows, plotted result and branch history survive.
  - Check picker and investigation styles against the production limits.
  - _Depends: 6_
  - _Requirements: 1.3, 2.4, 4.1, 4.2_

- [ ] 8. Review the installed sidebar, Annual Review and Monitor investigation
  - [Installed pilot and comparison captures](pilot-review.md)
  - Compare both modes against task 1. Measure composited normal text at 4.5:1 and large text, focus and essential boundaries at 3:1 or above on their adjacent surfaces. Follow Monitor → Explore, switch native grouped columns to horizontal bars, inspect plotted orientation, open Income through Add data and return to the same observation and originating control. Record the owner’s visual review before extending treatments.
  - Evidence only. Production complexity limits do not apply.
  - _Depends: 3, 4, 5, 6, 7_
  - _Requirements: 2.4, 3.3, 3.4, 4.2, 5.1, 5.2, 5.3_

- [ ] 9. Apply reviewed treatments across the remaining catalog
  - Check QOpenBB starter, FRED, Company Research, Events and Documents, and the historical chart gallery in both modes. Update Events and Documents aliases and resolve observed differences in equivalent frames, controls, dialogs and search results. For embedded content inspect the Workspace frame.
  - Check changed catalog widget and shared presentation files against the production limits.
  - _Depends: 8_
  - _Requirements: 1.1, 1.2, 3.1, 3.2, 3.4, 4.1_

- [ ] 10. Verify the installed candidate and record visual acceptance
  - Repeat the seven-App, two-mode matrix and navigation states against the matched release captures. Reopen the customized copy in a fresh session and compare widget order, geometry, parameter groups, instrument, palette and series settings. Pair selected controls and financial values with observed outcomes, units and focus evidence.
  - Link actual checks and artifacts in the breadth inventory. Record candidate and fork revisions, reviewed views, measured contrast and owner disposition. Recheck affected journeys after fixes and rerun the shared complexity inventory on the reviewed revision.
  - Evidence and inventory records only. Apply production limits to any verification code added.
  - _Depends: 9_
  - _Requirements: 1.3, 1.4, 2.1, 2.2, 2.3, 3.4, 4.3, 4.4, 5.1, 5.2, 5.3_
