# A consistent terminal theme for QOpenBB Workspace

An analyst who opens Annual Review, jumps to Market Monitor and follows a row into Explore should recognize the same navigation, controls and financial color meanings throughout. The proposed Bloomberg-inspired direction uses a charcoal canvas, compact panels, restrained amber hierarchy and cyan evidence links. QOpenBB supplies the visual identity. OpenBB supplies the navigation, widgets and chart controls.

The [current CSS and UX audit](research.md) identifies the first adaptations and records the running product measurements.

## Scope and baseline

The local catalog on 14 December 2026 listed Annual Review, QOpenBB starter, FRED, Company Research, Events and Documents, Market Monitor and the historical chart gallery. Coverage includes these seven Apps, the Workspace shell, widget library, saved dashboard frames and temporary chart investigations. For embedded third-party content the boundary is the surrounding Workspace frame. The existing analyst-workspace spec owns chart capabilities and saved research behavior. This spec owns how those capabilities appear together. [Analyst Workspace](../analyst-workspace/requirements.md) · [Chart exploration](../analyst-exploration-journeys/native-chart-flow.md)

Three existing surfaces illustrate the gap. The shell uses the OpenBB surface and active-action colors. The financial dashboard defines its own work-area surfaces and grid selection colors. Explore maps back to shell colors inside that work area. The existing finance palette and the v1.1 screenshots give reviewers concrete starting points. [Shell colors](../../../vendor/workspace/terminalpro/src/styles/tokens.css) · [Dashboard surfaces](../../../vendor/workspace/terminalpro/src/components/Widgets/EquityAnalysis/workspace.css) · [Explore styles](../../../vendor/workspace/terminalpro/src/components/General/Table/Chart/journey.css) · [Dark baseline](../../../artifacts/reviewed/analyst-exploration-journeys/native-chart-flow/source-opening-dark.png) · [Light baseline](../../../artifacts/reviewed/analyst-exploration-journeys/native-chart-flow/source-opening-light.png)

The sidebar also has separate active-row treatments for navigation links and dashboard tree items. Events and Documents defines a local palette, while Market Monitor inherits work-area colors and adds its own rise and fall colors. These are comparison points for the proposed redesign. [Sidebar navigation](../../../vendor/workspace/terminalpro/src/components/General/SidebarNavButton.tsx) · [Dashboard tree](../../../vendor/workspace/terminalpro/src/components/LayoutAuth/TabItem.tsx) · [Events and Documents](../../../vendor/workspace/terminalpro/src/components/Widgets/EventsDocuments/review.css) · [Market Monitor](../../../vendor/workspace/terminalpro/src/components/Widgets/Monitor/surface.css)

## 1. Carry one theme across the work area

1.1 When the analyst navigates between bundled Apps, Workspace shall use the same canvas, panel, header, divider and text treatments for equivalent surfaces, including widget frames, grids and open dialogs.

1.2 In dark mode, Workspace shall use the financial dashboard's near-black canvas, raised charcoal panels and thin rules. In light mode, Workspace shall express the same hierarchy on light surfaces. The design review shall identify the exact color pairs for both modes. [Financial dashboard palette](../../steering/financial-dashboards.md)

1.3 When the analyst changes the existing appearance setting, Workspace shall update the sidebar, dashboard, open menus and active investigation together. When the analyst reopens Workspace, it shall honor the saved appearance preference.

1.4 Where an analyst has explicitly configured a chart palette or series color, Workspace shall preserve it through theme changes, navigation and reopening a saved copy.

## 2. Make the native sidebar legible at every width

2.1 While a dashboard is open, the Workspace sidebar shall identify its active destination by name and a persistent selection indicator distinguishable from hover and keyboard focus. Dashboard tabs and Explore breadcrumbs shall identify the current view within that destination.

2.2 When the sidebar collapses or reopens, Workspace shall retain the active dashboard, saved sidebar width and expansion state. Section disclosures shall respond to Enter and Space and expose their expanded state. Icon-only actions shall expose accessible names and labels on focus or hover.

2.3 When an analyst uses the narrow-screen navigation, Workspace shall keep Search, Apps, the widget library and personal dashboards reachable with their existing access rules. Dismissing a navigation overlay shall return focus to its trigger.

2.4 When the analyst opens a chart investigation, Workspace shall keep the existing global navigation and show investigation actions in the chart work area. Returning to the source shall restore focus to the originating control.

## 3. Keep financial meaning separate from navigation

3.1 Where a panel presents workflow stages, evidence links or an issuer comparison, Workspace shall apply stable amber and cyan roles with accompanying headings, link cues or series labels. Sidebar selection shall remain identifiable beside an amber stage or a cyan series.

3.2 Where a view shows gains, losses and flat changes, Workspace shall distinguish the three with signed values or text as well as color. Status messages shall identify stale, missing, withheld and failed data explicitly. A negative amount alone shall retain its accounting meaning.

3.3 When the same series appears in a chart, legend and inspector, Workspace shall preserve its identity, units and period across all three. Where a chart uses financial or analyst-defined colors, navigation highlights shall remain visually distinct from its plotted marks.

3.4 In both modes, Workspace shall provide at least 4.5:1 contrast for normal-size text and 3:1 for large text, focus indicators and essential control boundaries against adjacent surfaces.

## 4. Use the same controls and density across dashboards

4.1 Where controls serve the same purpose, Workspace shall use the same type scale, spacing, icon treatment and interaction states for buttons, filters, search results, tabs and menus. Financial tables shall right-align comparable amounts and use tabular figures while retaining signs, scale and units.

4.2 When an analyst opens Explore, changes chart type or uses Add data, Workspace shall expose the existing native chart editor, source observations and widget search using the selected theme. The plotted result, selected rows and branch history shall survive a theme change.

4.3 When a chart and source panel have less than 720 px of available width, Workspace shall stack them in reading order. Wide matrices shall scroll within their panel, and keyboard focus shall remain visible on controls and selected rows.

4.4 When the overhaul is applied to an existing personal dashboard, Workspace shall retain widget order, geometry, linked parameters, instrument selection and explicit chart settings after reopening it.

## 5. Review the installed product

5.1 Before visual acceptance, the review shall compare the current release and the candidate using the same observations, theme, viewport and selection. It shall cover all seven bundled Apps in dark and light mode and show representative expanded, collapsed and narrow navigation.

5.2 When reviewing the candidate, the reviewer shall follow Market Monitor to Explore, switch chart orientation, open Income through Add data and return to the selected source row. The reviewer shall also reopen an existing customized dashboard and compare its layout and series choices.

5.3 Where a screenshot shows a selected control or financial claim, the acceptance record shall pair it with the observed result, such as a horizontal bar, a restored row, or an unchanged amount and unit. Owner visual sign-off shall identify the reviewed revision and views. [Workspace review policy](../../steering/workspace-experience.md) · [Verification policy](../../steering/testing.md)
