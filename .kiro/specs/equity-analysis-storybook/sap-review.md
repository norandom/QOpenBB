# SAP annual evidence review, 2026-12-12

**Eight of 27 comparisons differ. Annual free cash flow for 2023 to 2025 and the 2025 equity yield remain withheld.** The [earlier replay](slice-5-acquisition-report.md) compared total share-based expense with total expense. The new comparison uses the equity-settled expense required by the method. The earlier bundles remain unchanged.

## Read the native dashboard

Open **SAP annual review** from **My Dashboards** in the review Workspace. The Full fork at `6c635f4` renders the `sap_annual_review` widget directly in React. The widget owns the linked panels so a Workspace grid resize cannot separate the chart from its evidence. QOpenBB branding follows the Full runtime settings for login, sidebar and browser title. Explicit branding settings take precedence.

Select a line in **Statement comparison**. Change the fiscal year in **Source check** to inspect the signed calculation and follow the linked report pages. In **Withholding reasons**, expand a year, its recalculation, then the 16 operating lines. Compare the original subtotal with the signed sum and the revised comparative. The annual rule disclosure names its inputs, expected outcome and observations. Its residuals use the report less the house amount in EUR. The dashboard uses FMP less the report in EUR millions. The FY2025 yield depends on the withheld annual numerator.

This is an isolated review of a frozen SAP capture. The standard installation does not include the private connector or its licensed data. An older Workspace image lacks this renderer. The original HTML was retained for visual regression checks.

## Reproduce the native connector

Use the repository Python environment and pinned Node from the checkout root. Install the fork dependencies before running the snapshot checker. With the reviewed bundle present these commands need no network access.

```sh
export PYTHONPATH="$PWD/services/data-api:$PWD/pipeline:$PWD"
export PYTHONDONTWRITEBYTECODE=1
umask 077
pipeline/.venv/bin/python verification/issuer-evidence/sap_workspace.py \
  artifacts/sap-layout/observations.json artifacts/sap-native/final
node verification/issuer-evidence/check_snapshot.mjs artifacts/sap-native/final
```

Serve the three JSON files together from a private Workspace connector. Add it under **Connections**, open **Apps**, select **SAP annual review** and save. Use a new directory for another capture. The endpoint filename contains the SHA-256 of the entire projection. The widget checks it against the envelope and payload before it displays any panel. This guards against accidental substitution. It does not authenticate the publisher. Use only a trusted connector.

The annual runs and yield execute twice before publication. The React reader verifies the reporting periods, prior closing balances, signed differences, awards, interest reclassification, printed line sum, required rule identities and withheld statuses. The check script accepts the reviewed case and rejects 17 inconsistent inputs. A failure leaves the analysis unavailable until a valid response arrives.

## Native verification on December 12

The pinned fork compiled with Vite and ran against the packaged Full backend with a separate volume. The browser verified login branding, the sidebar, title, direct dashboard access, save, reopen, keyboard row selection and narrow keyboard scrolling. A deliberately damaged response hid the analysis and a valid reload restored it. The local browser record is `artifacts/sap-native-workspace/native-evidence.json`. This was a source build of the frontend. No release image was published.

With a disposable loopback account, use the saved dashboard URL and the private environment file for that instance. The environment file supplies PUBLIC_URL, OPENBB_ADMIN_EMAIL and OPENBB_ADMIN_PASSWORD. The browser checks the native DOM against the verified connector. All 81 numeric cells, 54 chart marks, 27 source equations and report destinations, and 48 signed operating components matched.

```sh
node --env-file=artifacts/sap-native-workspace/private.env \
  verification/issuer-evidence/check_workspace.mjs artifacts/sap-native/final "$SAVED_DASHBOARD_URL"
```

The focused Python suite passed 594 cases with one skip. The combined checker measured 1,044 files with no errors or violations. Strict TypeScript checks passed for the snapshot, chart, formatting, review and disclosure modules. The fork-wide typecheck remains open. The installed compiler rejects the configured deprecation version and reports an unbuilt runtime schema declaration. A separate dependency check also reports unrelated application diagnostics.

## Original visual reference

Open `artifacts/sap-layout/app/review.html` locally for comparison. The first screen orders rows by the largest absolute difference across years. Select a row or use the arrow keys to see both sources, the latest difference and the report pages. When all three observations match, the calculation uses FY2025. On a narrow display, scroll horizontally within the comparison. Expand a withholding reason for the calculation's input fingerprint.

The same folder contains the Workspace App and widget definitions. Serve only that folder through a private, authorized connector. The HTML embeds provider values. Keep the generated files, screenshots and frozen observations out of version control. The installed data service and bundled Apps are unchanged.

## Interpret the differences

The December 11 retrospective close was frozen at 11:04:50 UTC on December 12. The capture contains 545 statement observations and one market observation. The input file SHA-256 is `2eca61f855bd63f99889566bedf0d64f344f1738b9d0aa9d64ccb456c4a86180`. Replaying twice reproduced 108 output fingerprints. Amounts below are EUR millions.

| Provider less report | FY2023 | FY2024 | FY2025 | Interpretation |
| --- | ---: | ---: | ---: | --- |
| Deferred tax | +1,952 | +1,934 | +2,998 | The provider field matches total tax expense. Each difference equals current tax expense. |
| Equity-settled awards | +806 | +794 | +364 | Each difference equals the cash-settled expense in Note B.3. Adding it to the provider total again would double count it. |
| Closing trade receivables | 0 | 0 | +885 | The provider balance matches trade and other receivables on FY2025 page 213. Page 227 isolates net trade receivables. |
| Acquisitions | −91 | 0 | 0 | The difference matches a derivative outflow on sales of businesses on FY2023 page 157. Provider aggregation remains unconfirmed. |

The equity-settled charges of 1,414, 1,591 and 1,331 come from [FY2023 page 172](https://www.sap.com/docs/download/investors/2023/sap-2023-integrated-report.pdf#page=172), [FY2024 page 254](https://www.sap.com/docs/download/investors/2024/sap-2024-integrated-report.pdf#page=254) and [FY2025 page 232](https://www.sap.com/docs/download/investors/2025/sap-2025-integrated-report.pdf#page=232). Expense does not establish cash paid by settlement class.

## Reconcile the operating subtotal

SAP reclassified interest received to investing and interest paid to financing in [FY2025, page 219](https://www.sap.com/docs/download/investors/2025/sap-2025-integrated-report.pdf#page=219). Remove each signed operating line to recover the [revised comparatives on page 215](https://www.sap.com/docs/download/investors/2025/sap-2025-integrated-report.pdf#page=215).

| Original report | Continuing operating cash flow | Less receipts | Less signed payments | FY2025 basis |
| --- | ---: | ---: | ---: | ---: |
| [FY2023 page 157](https://www.sap.com/docs/download/investors/2023/sap-2023-integrated-report.pdf#page=157) | 6,210 | 469 | −393 | 6,134 |
| [FY2024 page 238](https://www.sap.com/docs/download/investors/2024/sap-2024-integrated-report.pdf#page=238) | 5,220 | 563 | −550 | 5,207 |
| FY2025 page 215 | 9,156 | 0 | 0 | 9,156 |

The zeros indicate no interest reclassification needed in FY2025. The rounded operating components sum to +1, −2 and +1 relative to printed subtotals. This presentation check leaves the method's own reconciliation open. SAP combines tangible and intangible purchases. Separate cash outflows, owned-asset depreciation and award cash flows still require support. Asset additions cannot establish cash spending.

## Reproduce the visual reference

Use the repository Python environment and pinned Node with the verification dependencies installed. With the local capture present, both commands run offline.

```sh
export PYTHONPATH="$PWD/services/data-api:$PWD/pipeline:$PWD"
export PYTHONDONTWRITEBYTECODE=1
umask 077
pipeline/.venv/bin/python verification/issuer-evidence/sap_view.py \
  artifacts/sap-layout/observations.json artifacts/sap-layout/app
node verification/issuer-evidence/check_layout.mjs artifacts/sap-layout
```

For a fresh capture use the [acquisition command](slice-5-acquisition-report.md#reproduce-the-result) with a new destination. The renderer checks all frozen report observations against the reviewed annual records. A changed source requires a new review. The view never replaces a missing method input with a comparison figure.

## Verification on December 12

The independent financial review checked the source pages, signed amounts, report joins and replay. Changing or removing a reviewed fact, including a page change alone, rejects the bundle. Focused issuer, impact-map, frozen-contract, source-boundary and quality checks passed 483 cases with one skip. The combined checker reported zero errors and zero violations.

Headless Chromium compared all nine chart series with their table cells at 1440, 1024, 768 and 375 pixels. An isolated packaged Workspace imported the connector, saved the App and reopened it in a fresh authenticated context. The served HTML matched SHA-256 `2c8935a2feac235b4c8dfc2975c5c3ab7f5d92240211ad0e69d8d041f0a50b2a`. Keyboard checks covered row selection, disclosure and horizontal scrolling. The filing link opened a popup with the correct page fragment. The isolated browser blocked external PDF traffic. The local verification record is `artifacts/sap-workspace/frozen-evidence.json`.

A separate, overlapping run of adoption, impact, inventory and SAP tests passed 195 cases. The full portable gate in the earlier report applies to the prior revision.
