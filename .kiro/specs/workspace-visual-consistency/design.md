# Workspace visual consistency

An analyst moving from Market Monitor into Income should be able to locate the active dashboard, read the selected observation and recognize the next action without relearning the screen. Use one surface hierarchy across the OpenBB shell, bundled dashboards and temporary investigations. Preserve the existing chart editor, widget search and financial meanings.

![Proposed dark and light treatments for navigation, statement rows and Add data results](theme-study.png)

The style study places the same illustrative MSFT selection in both modes. It collects the sidebar, a statement header and picker rows for visual review. The live picker still opens through Add data. The [CSS audit](research.md) records the current installation and its measurements.

## Boundary commitments

Workspace owns the current appearance preference, active route, saved sidebar dimensions, dashboard tree and chart preferences. This change owns their presentation, disclosure semantics and responsive arrangement. Existing widget owners supply observation identity, financial state, series order, signed values and units. Saved widgets keep their explicit colors, geometry, filters, linked instruments and selected columns. External embeds receive the shared frame around their content. The design requires the existing React, CSS, AG Grid and ECharts integration; it introduces no storage migration or service dependency.

```mermaid
flowchart LR
  Preference[Workspace appearance preference] --> Roles[Mode specific appearance roles]
  Roles --> Shell[Shell and sidebar]
  Roles --> Frames[Widget frames and overlays]
  Roles --> Defaults[Grid and chart defaults]
  Saved[Explicit saved appearance] --> Chart[Native chart editor and plot]
  Defaults --> Chart
  Observations[Widget observations and labels] --> Chart
```

## Color and density

| Role | Dark | Light | Use |
| --- | --- | --- | --- |
| Canvas | `#090e14` | `#f0f4f8` | Space between widgets and outside the work area |
| Panel | `#0e151d` | `#f8fafc` | Sidebar, widget body, menu and picker |
| Header or selected fill | `#1b2836` | `#e6edf4` | Headers and highlighted rows |
| Divider | `#2a3846` | `#c4d1de` | Decorative separation |
| Control boundary | `#8193a6` | `#596f82` | Edge needed to recognize an input or button |
| Primary text and current-destination marker | `#e4edf5` | `#25364a` | Labels, amounts and persistent sidebar marker |
| Secondary text | `#a8b8c9` | `#495e72` | Section labels, units and explanations |
| Stage or labeled FMP comparison | `#ffb648` | `#865000` | Short stage rule or identified financial series |
| Evidence or linked observation | `#51d6dc` | `#006d79` | Source links, identified comparison series and linked observation cues |
| Rise / fall | `#53f3a5` / `#ff8190` | `#00582f` / `#a11529` | Signed movements with readable signs or direction labels |

Use the installed Workspace sans-serif for labels and controls. Use 12 px section labels, 13–14 px controls and table content, 16–18 px view headings, 32 px desktop navigation rows and 4/8/12 px spacing. Use tabular numerals and right alignment for comparable amounts. Keep full-width dates, units and negative signs readable. Flat movement gets a neutral label. Stale, missing, denied and withheld values keep their specific explanations.

The proposed sidebar label on its panel calculates to 9.06:1 dark and 6.42:1 light. The control edge against the header calculates to 4.74:1 and 4.42:1. Verify actual composited colors, including focus and hover, on each adjacent surface. A 2 px primary-text focus outline with an offset remains visible when the selected item also has its 3 px leading marker.

## Interaction decisions

- **Navigation.** The current destination gets the marker, selected fill and accessible current state. Hover gets a fill; a folder drop target gets a dashed inset boundary. Keep the tree's keyboard model and announce each item's real dashboard or folder name. Section titles use a native button with expanded state and a controlled region. The add action stays a sibling. Compact icons expose the same name on keyboard focus or hover. Preserve native persistence for width, expansion and tree position.
- **Mobile.** Give the current tab a persistent underline and accessible current state. Keep Search, Apps, available library entries and personal dashboards in their existing destinations. On drawer dismissal, restore focus to Menu. Preserve automatic scrolling of the current tab into view.
- **Annual Review and grids.** Apply appearance roles to form controls, surfaces, axes, gridlines and text in the same mode update. Keep financial series names and palette assignments together. Supply frame defaults through the active AG Grid theme parameters. Inspect the mounted header, hovered row and focused cell. Legacy Alpine selectors require a matching consumer before modification.
- **Explore.** Measure the chart/source group's available content width at its parent. At 720 px and above use the existing 25:15 split. Below 720 px stack chart, native editor and source evidence in reading order with internal scrolling for the gallery and wide matrix. Use CSS reflow on the existing investigation instance. If a shell breakpoint replaces its parent, retain the session in the nearest common mounted owner keyed by its origin. Reopening or resizing must recover the same selected row, branches and focus target. A removed or unauthorized origin follows the existing journey disposal rules.
- **Add data.** Put the result name and its outcome together within each searchable row. Place a disabled reason in the same description slot. Preserve native ranking, arrow navigation, preview and compatible-series checks. Returning to the source restores the originating control. A theme or layout change only reprojects the current view.

## File structure and ownership

Paths below are relative to the Workspace fork's `terminalpro/src/`.

| Files | Planned responsibility |
| --- | --- |
| `lib/state/theme.ts`, `lib/state/sidebar.ts` | Consume existing appearance and panel-state contracts. The document mode class also reaches portaled menus. |
| New `styles/workspace-surfaces.css`, existing `styles/tokens.css` and the stylesheet entry point | Define the paired role values once. Bind the relevant existing shell semantic tokens and financial CSS variables to those roles. Scope changes to Workspace consumers and test overlays outside the work area. |
| `components/General/Sidebar.tsx`, `components/LayoutAuth/SidebarSection.tsx`, `TabItem.tsx` in the same directory, and `Mobile/DashboardTabStrip.tsx` | Apply section disclosure and shared destination states. Test compact routing, tree names, mobile focus and conditional actions. |
| `components/Widgets/EquityAnalysis/{workspace.css,review.css,Chart.tsx}`, `components/Widgets/EventsDocuments/review.css`, `components/Widgets/Monitor/{surface.css,tables.css}` | Move feature color aliases to the shared roles. Pass resolved mode colors into Annual Review's chart options on initial render and mode change. Preserve numeric values, chart series and provider labels. |
| `components/General/Table/hooks/constants.tsx`, `components/General/Table/Chart/caller/themeInputs.ts` | Apply grid and chart appearance at the existing defaults layer. Explicit series and palette settings continue through the existing option composition. |
| `components/General/Table/Chart/{ExplorePanels.tsx,explore.css,journey.css,JourneyMenu.tsx}` | Own pane reflow, native editor sizing and adjacent picker descriptions. Exercise dark/light switching while both the picker and an investigation are open. |

Register maintained paths with the existing complexity inventory before implementation. The current global stylesheet, token file and dashboard tree item exceed the 400-line physical cap. Prefer scoped styles and cohesive extraction of navigation rendering. Measure each changed production file against 400 physical lines, 300 logical units and 50 logical units per function, including any extraction. A remaining exception requires an explicit path-specific review. [Complexity policy](../../steering/complexity.md)

## Requirement traceability and acceptance

| Criteria | Installed-product check |
| --- | --- |
| 1.1, 1.2, 1.3, 3.4 | Capture all seven bundled Apps in both modes at matched data and viewport. Measure text and essential control edges against their actual backgrounds. Switch theme with the picker open and reopen Workspace to verify the preference. |
| 2.1, 2.2, 2.3, 2.4 | On expanded, compact and mobile navigation, identify the active route by sight and accessible name. Toggle Library and My Dashboards with Enter and Space. Check width, tree position, overlay dismissal and return focus. |
| 3.1, 3.2, 3.3, 4.1 | Compare a selected issuer and period across Annual Review, Monitor and native grids. Check provider and evidence labels, signed movements, flat and withheld cases, units and tabular alignment. Verify plot, legend and inspector identify the same series. |
| 4.2, 4.3, 5.2 | Use Market Monitor → Explore → Add data → Income → Return. Verify actual bar orientation and selected observation. Exercise 719 and 720 px of available width, a fixed viewport with sidebar resizing, and the 800-to-700 px shell transition with an open branch. |
| 1.4, 4.4 | Open a pre-existing personal copy with custom chart colors, layout, parameters and groups. Switch theme, reopen in a fresh session and compare saved settings and displayed values. |
| 5.1, 5.3 | Record the candidate revision, theme, viewport, sidebar width and observation identity beside each baseline/candidate pair. Pair screenshots with keyboard, focus and financial assertions. Owner review identifies the accepted views. |

Review the sidebar, Annual Review and Monitor-to-Explore path first. Extend the accepted treatments to the remaining Apps and verify the full matrix before release. Changes to theme resolution, renderer defaults, tree semantics or responsive session ownership reopen the corresponding checks above.
