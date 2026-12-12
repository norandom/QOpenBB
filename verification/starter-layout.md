# Starter dashboard verification

## Sidebar transitions on December 12, 2026

On Full fork `58f0874`, the dashboard route reads the current saved grid and remounts the responsive grid when the dashboard or inner tab changes. Previously the grid retained the previous tab's widget IDs. On a sidebar transition it could assign every new panel the one-cell fallback and save that layout.

Run the [browser check](issuer-evidence/check_live_workspace.mjs) with the local Starter URL and `--sidebar` in place of `--starter` on a disposable account with the catalog Apps saved under their original names. It visits the Apps from the sidebar, measures the occupied width and every panel after the grid update, switches inner tabs and checks the original Starter dimensions after a reload. A separate transition through the legacy SAP dashboard and the annual review measured 1288 by 1110 pixels for each at a 1600 pixel viewport.

## Responsive layout on December 12, 2026

On Full fork `653a8f3`, the Apple profile and peers occupied adjacent panels of 769 and 509 pixels at a 1600 pixel viewport. At 480 pixels both occupied 459 pixels in reading order. After saving at 480 pixels, a fresh desktop login restored both original widths and the same top position. The previous child grid attributes could overwrite desktop geometry on a viewport change.

Use the [authenticated browser check](issuer-evidence/check_live_workspace.mjs) on an isolated disposable Starter copy. Supply the output directory, local Starter App URL and `--starter` after the script name. Use the same private login environment as the [annual review](../docs/issuer-review.md). The check saves the dashboard.

## Synthetic upgrade and persistence

On 2026-11-29, headless Chromium opened Starter after an in-place upgrade of a disposable Compose installation. Provisioning kept all 30 native widget instance IDs and added navigation for the five tabs. A second setup run reused the receipt. The retired Commodities versus Technology App was absent from discovery and its seeded dashboard and folder link were removed. A separately saved dashboard copy retained its original content.

At 1680 × 1000, Profile and Peers shared a 235 px-high row beneath the 515 px-high Income card. The prior Profile occupied 515 px on its own. Cash Flow started 9 px below the shared row. At 480 × 1000, Profile and Peers each used 459 px of width and stacked at the same left edge with a 9 px gap.

Using deterministic synthetic provider payloads, the Data tab requested three annual observations per AAPL statement. Selecting Microsoft from Income and changing the linked statement period to quarter sent MSFT and the three-row limit to Income, Cash Flow, and Balance. The browser scrolled to Balance after the change and observed the new data without resolving a stale issuer. Profile and Peers switched to MSFT, with no statement period sent to either endpoint. The annual and quarterly chart panels appeared alongside the matching table rows below.

| Statement | AAPL annual row, 2024-09-30 | MSFT quarterly row, 2025-06-30 |
| --- | ---: | ---: |
| Income, revenue | 390 billion USD | 390 billion USD |
| Cash Flow, operating cash flow | 124 billion USD | 124 billion USD |
| Balance, current assets | 111 billion USD | 111 billion USD |

Both groups and the quarterly values survived save and reopen. Browser errors, CDP errors, and failed HTTP responses were zero. The catalog, setup, dashboard save, and reopen ran against the packaged images.

## Live FMP statements

A fresh Starter opened from the Apps catalog on the same images. FMP returned three annual observations per AAPL statement and three quarterly observations per MSFT statement. Chromium matched all 18 plotted values to the corresponding API results. The middle date and rounded display value in each source table matched the raw response.

| Statement | AAPL annual, 2025-09-27 | MSFT quarter, 2026-06-30 |
| --- | ---: | ---: |
| Income, revenue | USD 416,161,000,000 → 416.16 B | USD 90,007,000,000 → 90.01 B |
| Cash Flow, operating cash flow | USD 111,482,000,000 → 111.48 B | USD 55,441,000,000 → 55.44 B |
| Balance, current assets | USD 147,957,000,000 → 147.96 B | USD 207,710,000,000 → 207.71 B |

Profile and Peers queried both issuers. The browser issued 23 allowed data requests with zero failed responses or page errors.

## Packaged images

| Service | Loaded image digest | Archive SHA-256 |
| --- | --- | --- |
| Workspace | `sha256:36c63d29f09a14b36f73bb06d991b78b3d940e0b35daa8a3020ce7024a037d3b` | `0b789abe1fe9bba7398a084a7b92ee4cab9be11d321431654961dacc12e6cc06` |
| Data API | `sha256:73e96cd9233c2f450bb15c31ca3987fdb3badb836ba4f800c0fb4c1c7a3a5061` | `2a9f9fecf93d6d4379f5d4e4bec6bc6ff9dbac14e8af78af389bba3254f7ed6e` |
| Modeling | `sha256:6257007c639ad4d9c97eac3aee51c255ffa188b3731aad31ef7986220d42d42e` | `02c24fe38a5cd6bfb7a64aab97deb20b80140799a9800325d86196c8ff3b302d` |

Workspace source revision `61025471ece2e5432e9a7c418b86e01f7fec527c`. Data API source revision `5efa7b6d24aae219a9dd80d4f61e0c6290f3368d`. [Setup regression tests](../tests/delivery/test_setup_dashboards.py)
