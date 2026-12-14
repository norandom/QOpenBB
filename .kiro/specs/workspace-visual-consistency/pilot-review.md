# Workspace visual review

The pilot applies one appearance setting to the native sidebar, Annual Review, Market Monitor, grid frames and investigations. Chart palettes and series settings still belong to the saved chart. Review the [v1.1 comparison set](release-baseline.md) at the same issuer, period, viewport and selection.

At the first pilot review, the [development dashboard](http://127.0.0.1:44201/app/69730eed-2171-5266-8da8-e507c39460e0) served the frontend from image `sha256:5b3227c84e1f75e619e95a583c5b3fe885946c484db0ead2a0b514adbfb9d8ef`. Its mounted index SHA-256 was `d02349c5091548932877d2cdbb16aeb9cc2344be4d0b548a73b768cc085de29a`. [Local installation receipt](../../../artifacts/local/visual-pilot/install.json)

## Compare the pilot

| View | Release | Pilot | What to inspect |
| --- | --- | --- | --- |
| Annual Review, light | [Release](../../../artifacts/local/visual-baseline/light-1.png) | [Pilot](../../../artifacts/local/visual-pilot/annual-light.png) | The BAS.DE review, controls and figure now follow light mode. FY2025 free cash flow remains EUR 1,343 million. |
| Annual Review, dark | [Release](../../../artifacts/local/visual-baseline/dark-1.png) | [Pilot](../../../artifacts/local/visual-pilot/annual-dark.png) | Check the current dashboard marker beside amber workflow headings and the issuer table. |
| Market Monitor, MSFT | [Release](../../../artifacts/local/visual-baseline/journey-source.png) | [Pilot](../../../artifacts/local/visual-pilot/journey-source.png) | The test observation closes at 408.00 USD/share on 11 December 2026. Selection and signed change remain visible. |
| Add data, Income | [Release](../../../artifacts/local/visual-baseline/journey-picker.png) | [Pilot](../../../artifacts/local/visual-pilot/journey-picker.png) | Check the distance between Income and its action description, with keyboard focus in search. |
| Narrow navigation | [Release](../../../artifacts/local/visual-baseline/drawer.png) | [Pilot](../../../artifacts/local/visual-pilot/mobile-drawer.png) | Inspect the FRED mobile drawer at 390 × 844. |

[Annual Review side by side](../../../artifacts/local/visual-pilot/annual-comparison.png) · [Market Monitor and Add data side by side](../../../artifacts/local/visual-pilot/monitor-comparison.png)

The dark Market Monitor comparison shows DFII10 at 2.80 percent on 10 December in both versions. The packaged dark Explore captures match the MSFT selection and chart orientation. [Dark Market Monitor](../../../artifacts/local/visual-pilot/dark-comparison-1.png) · [Dark Explore grouped bars](../../../artifacts/local/visual-pilot/dark-comparison-3.png)

## Investigation and evidence

Market Monitor opens the selected MSFT observation in the native chart. Changing from grouped columns to grouped bars exchanges the value and category axes. With 720 px available the chart and source occupy approximately 449 px and 270 px. At 719 px they stack. Opening Income through Add data and resizing the shell from 800 to 700 px preserves the branch. Returning restores the MSFT observation and focus on its Explore button. The journey uses fixed synthetic gateway and Income observations. [Journey measurements](../../../artifacts/local/visual-pilot/journey.json)

The 12 px sidebar disclosure text measures 6.42:1 against its panel in light mode and 9.06:1 in dark mode. The focus indicator measures 11.77:1 and 15.50:1 respectively. The 267 px desktop sidebar recovers its width after collapsing and reopening. Dismissing the mobile drawer with Escape returns focus to Menu. [Navigation measurements](../../../artifacts/local/visual-pilot/navigation.json)

The previously saved six-widget AAPL copy reopened in a fresh browser session. Its Income widget measured 1,223 × 515 px. The chart retained the custom purple fill and blue stroke, and Income retained the USD 478.83 billion revenue observation. [Reopened dashboard](../../../artifacts/local/visual-pilot/personal-reopened.png) · [Saved chart measurements](../../../artifacts/local/visual-pilot/personal-observed.json)

The packaged browser run switched appearance twice with the picker open. The query, keyboard focus, branch and breadcrumbs survived. Gross profit plotted alongside revenue, while earnings per share was unavailable on the same axis. The journey recorded zero implicit dashboard writes, one explicit private save and successful replay in a fresh session. [Packaged run receipt](../../../artifacts/workspace-visual-consistency/packaged/run.json)

In Annual Review the visible 2 px focus ring measured 11.77:1 in light mode and 15.50:1 in dark mode. The chart control boundary measured 4.99:1 and 5.82:1 respectively. The provider disclosure measured 6.35:1 and 10.53:1. [Rendered pixel measurements](../../../artifacts/local/visual-pilot/annual-rendered-contrast.json)

The installed contrast check covered 13 samples in each mode. Signed gains and losses both exceeded 5.99:1. The 2 px focus ring on the originating Explore control measured 4.52:1 in light mode and 7.33:1 in dark mode. The Annual Review heading measured 11.14:1 and 16.35:1 respectively. [Installed contrast samples](../../../artifacts/local/visual-pilot/installed-contrast.json)

## Engineering checks

The reviewed Workspace revision is `7720b1a0167d4efdf5c3e84db3a9285581f5b009`. The native grid fixture rendered a 13 px default and retained an explicit 17 px font. A negative USD million amount kept its sign and right alignment in each mode. [Mounted grid checks](../../../artifacts/workspace-visual-consistency/task5-grid/mounted.log)

The size audit measured all 57 changed Workspace production files and both maintained QOpenBB verification scripts within the 400/300/50 limits. The combined checker measured 447 files and exited 2 because 18 existing Workspace exceptions refer to the prior release. All eight file blobs covered by those exceptions match their reviewed versions. The scoped TypeScript comparison reported the same 365 dependency and project diagnostics on the release and the candidate. [Size measurements](../../../artifacts/workspace-visual-consistency/joined/size-touched-no-exceptions.json) · [Global gate result](../../../artifacts/workspace-visual-consistency/joined/size-global-summary.json) · [TypeScript comparison](../../../artifacts/workspace-visual-consistency/preflight/type-comparison.json)

## Owner review

The owner rejected the visual consistency of the sidebar in pilot `7720b1a`. Both appearances must remain selectable. The first pilot's isolated contrast and interaction checks did not establish consistency between equivalent controls. The original Market Monitor navigation overrode native dashboard tabs with bold 15 px monospace type, custom padding and a different selected surface. The shared sidebar used 13 px rows.

The installed screenshot check switched the shared development profile to light. Dark was restored through Workspace and confirmed in a fresh browser context. Run paired appearance captures with preference writes isolated from the development profile. Exercise persistence on a disposable installation.

Task 8 remains open. Review equivalent rows and tabs in both appearances against the corrected installation before extending the design across the catalog.

## Corrected local pilot

Workspace revision `1a797cc6079e` is installed on port 44201. In each appearance the selected sidebar row and selected Monitor tab now share Inter at 13 px with an 18 px line height, weight 600, 32 px height and 8 px horizontal padding. They share selected and hover fills and a 2 px keyboard focus ring. The sidebar carries its 3 px marker on the leading edge and the tab carries it underneath. The selected sidebar row also matched across Annual Review, FRED and Market Monitor. Annual Review's live listing controls used the same type scale. Browser captures isolated display preference writes. The full catalog still requires review. [Dark screenshot](../../../artifacts/local/visual-pilot/sidebar-correction/after-dark.png) · [Light screenshot](../../../artifacts/local/visual-pilot/sidebar-correction/after-light.png) · [Rendered comparisons](../../../artifacts/local/visual-pilot/sidebar-correction/after.json) · [Three-dashboard measurements](../../../artifacts/local/visual-pilot/sidebar-correction/cross-dashboard.json) · [Installation](../../../artifacts/local/visual-pilot/sidebar-correction/install.json)

## v1.2.0 release scope

The owner requested a minor release of the corrected local pilot. QOpenBB pins the installed Workspace revision `1a797cc6079e1a671d9b6fbfcb1be42a24adedba`. Catalog-wide visual acceptance remains open. The combined size check measured 448 maintained files across the release changes and reported zero errors and zero violations. All eight file blobs covered by the 18 existing Workspace exceptions match v1.1.0. Their metric limits and expiry dates carry forward with the new revision. [Size report](../../../artifacts/local/v1.2.0/size.json)
