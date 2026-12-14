# Workspace v1.1 release comparison

Use the following selections to compare the candidate against the 14 December 2026 installation. The local evidence directory contains full-viewport PNGs, a per-view text and selection receipt, the preserved personal dashboard fixture and the screenshot checksum list. [Local evidence directory](../../../artifacts/local/visual-baseline/) · [Reviewed v1.1 journey receipt](../../../artifacts/reviewed/analyst-exploration-journeys/native-chart-flow/receipt.json)

QOpenBB `beb268523a9df6781d3e9b6266c60b107cbd939d` (`v1.1.0`) used the Workspace UI from image `sha256:e3b415036d94bfa51430ba4f353a214367e85d78b7b0a227337b1fe319dc5fec`. The isolated local development installation on port 44201 mounted that UI over its development container. The mounted index SHA-256 was `005bcd02998124b6dd69f972bb17a03ac0b9fac0dbc77462d586bc8aa67643af`. Image source `cf585f92d26d8cb5c90393f02c79a89c6934e494` and tested Workspace `7b9605a0e4afab9b8967fc8f3e62540765ab5d7f` differ in one test file. The captures used isolated, headless Chromium and the native Ctrl+M theme shortcut.

## Catalog and navigation

Each row has `dark-N.png` and `light-N.png` at 1600 × 1000 with a 267 px sidebar. The local receipt records the selected dashboard name, route, visible text, inputs and theme for each image. These are as-displayed catalog observations. Provider retrieval times can differ on replay. [View receipts](../../../artifacts/local/visual-baseline/catalog.json)

| N | App and selection | Observation to match |
| --- | --- | --- |
| 1 | Annual Review, BAS.DE, millions, FY2023–25 | FMP free cash flow of EUR 1,343 million at 31 December 2025 |
| 2 | QOpenBB starter, Data, AAPL, annual | Three fiscal year ends. Revenue of USD 478.83 billion on 26 September 2026 |
| 3 | FRED, Series chart, RSAFS | 418 monthly observations from January 1992 through October 2026, seasonally adjusted, millions of dollars |
| 4 | Company Research, AAPL, annual | Apple Inc., NASDAQ. Three income observations including the same FY2026 revenue |
| 5 | Events and Documents, MSFT, Earnings Review | 30 July 2025, listing row 1. Estimate comparison withheld because the pre-publication vintage is unverified |
| 6 | Market Monitor, Macro, DFII10 | 15 September through 13 December 2026. Last observation 2.80 percent on 10 December. The screen reports issues |
| 7 | Historical Chart Gallery, Overview, AAPL | `fmp-historical-2025-01-v1`, 20 trading sessions in January 2025, USD per share |

FRED supplies the expanded and 79 px compact comparison at the same desktop viewport. At 390 × 844 the opened drawer measured 254 px. Escape returned keyboard focus to Menu. [Compact sidebar](../../../artifacts/local/visual-baseline/collapsed.png) · [Open drawer](../../../artifacts/local/visual-baseline/drawer.png) · [Returned focus](../../../artifacts/local/visual-baseline/drawer-return.png)

## Monitor investigation

The synthetic gateway and native Income fixture make the source window reproducible. The light-mode run selected MSFT on NASDAQ, USD per share, 1–11 December 2026, cutoff 11 December 23:00 UTC, America/New_York. The selected stock closed at 408.00 on 11 December with +2.00% since the previous observation. Changing Grouped Column to Grouped Bar moved the painted left bound from 23.2% to 17.0% and the bottom bound from 90.0% to 79.3% of the same canvas. Both match the packaged release's measured horizontal-bar case. [Source and plot measurements](../../../artifacts/local/visual-baseline/journey.json) · [Grouped bar](../../../artifacts/local/visual-baseline/journey-bar.png) · [Dark release comparison](../../../artifacts/reviewed/analyst-exploration-journeys/native-chart-flow/source-chart-dark.png)

Add data opened the annual Income current-data branch. The synthetic rows displayed USD revenue of 7 and 3 for fiscal years ending 30 June 2025 and 2024. Return to source restored the original MSFT listing, displayed row and keyboard focus on Explore. [Income branch](../../../artifacts/local/visual-baseline/journey-income.png) · [Return to Monitor](../../../artifacts/local/visual-baseline/journey-return.png)

## Personal dashboard

The disposable installation retains **Visual baseline personal copy**, dashboard `53384ac5-1591-42fc-bbf0-676d132fa967`. A copy of Company Research was seeded before the candidate. Ctrl+Shift+S saved the open dashboard in Workspace, and a fresh isolated session reopened it from the sidebar. The six widget IDs and their order, grid geometry, AAPL listing and annual statement links are retained in the private fixture. Income occupies 38 of the 40 grid columns and 15 grid rows. Its explicit series fill is `#b351e1` with a 3 px `#214d97` stroke over the inherited palette. [Retained personal fixture](../../../artifacts/local/visual-baseline/personal.json)

In both fresh captures the grouped columns showed 30,526 pixels in the custom fill and 5,543 in the custom stroke on a settled 746 × 338 canvas. The Income widget measured 1,223 × 515 px and the source grid displayed USD 478.83 billion for AAPL's fiscal year ending 26 September 2026. [Saved copy](../../../artifacts/local/visual-baseline/personal-saved.png) · [Fresh reopen](../../../artifacts/local/visual-baseline/personal-reopened.png) · [Pixel and layout measurements](../../../artifacts/local/visual-baseline/personal-observed.json)

The 25 PNGs and four JSON receipts have individual SHA-256 digests in the local checksum list. Its SHA-256 is `89a02138e6046c2f09e5708cd4c257432e0c06504c6da9298ea2f78163db85fe`. Replay the catalog at the saved selections and run the fixed synthetic journey for the candidate. Owner visual disposition belongs to the candidate review. [File checksums](../../../artifacts/local/visual-baseline/SHA256SUMS)
