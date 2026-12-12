# Review annual cash flow in QOpenBB

Open **Apps → Annual Review** in QOpenBB Full. Under **Live FMP**, choose **Ticker** or **Company**, enter a search term and select an exchange listing. **Refresh** requests a new set of annual observations. Saving retains the live symbol. Reopening requests current data. Provider coverage and access vary by listing.

Select a line and period to inspect the exact amount, reporting currency and source field. Expand **FMP free cash flow check** to see the signed arithmetic. **House annual cash flow** shows the independent model decision or the reason it could not run. The analyst supplies interpretation, source qualification and forward assumptions. [Live cash flow check](live-cash-flow.md) · [Annual method and valuation](annual-cash-flow.md)

**Display** switches the chart and statement tables between millions and billions of the reporting currency. The reviewed comparison, signed differences and ledgers follow the same scale. The live source observation and provider reconciliation retain original currency units. Detailed report calculations retain the labeled report scale. Changing scale never converts between currencies.

## Run with public code and your own data access

Use the matching QOpenBB Full frontend and data API with an authorized FMP connection. The [review override](../verification/issuer-evidence/compose.review.yaml) mounts the service adapter, reviewed listing definitions, catalog and guide. To run without private examples, set the following directory before applying the override to a private Full stack.

```bash
export QOPENBB_REVIEW_DIR="$PWD/artifacts/live-only"
mkdir -p "$QOPENBB_REVIEW_DIR"
```

The runtime needs read and traversal permissions on this directory. Leave it empty for live-only operation. The widget endpoint is then `annual/start`. No historical capture, provider data or analyst conclusions are distributed with the live component. Keep the data service private. The same-origin connector exposes provider-backed requests to users who can reach those routes.

The reusable components are [listing search](../vendor/workspace/terminalpro/src/components/Widgets/EquityAnalysis/ListingSearch.tsx), [statement display](../vendor/workspace/terminalpro/src/components/Widgets/EquityAnalysis/LiveReview.tsx), [independent checks](../vendor/workspace/terminalpro/src/components/Widgets/EquityAnalysis/live.ts) and [annual acquisition](../verification/issuer-evidence/live_issuer.py). The display accepts verified statement fields and plots the available period ends. A switch cancels the previous view and rejects a response identifying another listing.

To qualify a new listing for the house method, document its report and verify its listing ID, entity ID, exchange, share class, session timezone, accounting standard and reporting currency. Add the reviewed metadata to [the listing registry](../verification/issuer-evidence/reviewed_listings.toml) and restart the review service. The registry contains no output values. The model still checks the profile, period coverage and inputs. Unsupported sectors, missing evidence and unresolved splits can still withhold the result. Unregistered listings can use the live provider check.

## Inspect optional reviewed examples

A published release adds **Reviewed examples**. Choose SAP.DE, META or MSFT. The source check gives FMP less the published amount in millions. Open **Model decisions** to inspect the annual model decisions. **Calculation guide** opens the method published with that run. **Source Markdown** gives the exact text used for the page.

| Listing | Basis | Three completed fiscal years | Source used for the comparison |
| --- | --- | --- | --- |
| SAP.DE | IFRS, EUR millions | December 2023–2025 | [Integrated reports and reconciliation](../.kiro/specs/equity-analysis-storybook/sap-review.md) |
| META | US GAAP, USD millions | December 2023–2025 | [Unaudited full-year releases](../verification/issuer-anchors/meta/) |
| MSFT | US GAAP, USD millions | June 2024–2026 | [Original annual web statements](../verification/issuer-anchors/microsoft/) |

The reviewed example selector changes the whole evidence set, including its fiscal calendar, unit, source references and checks. It makes no provider request. Each capture uses the QOpenBB data API for FMP observations. Publication runs the installed annual model on the captured bundles. The US comparisons are separate from the model's annual report anchors. Microsoft reclassified some prior-year items in its FY2026 presentation. Compare the same report version before investigating a discrepancy.

The December 12, 2026 capture used a retrospective December 11 close. Eight of SAP's 27 comparisons differ. All 42 US comparisons agree. All nine annual FCF results and SAP's latest equity yield are withheld. A matching total cannot supply missing component amounts. The guide covers years t+1 through t+5 and terminal value. This release has no issuer projections. Extending coverage requires a reviewed listing, fiscal calendar, sources, accounting mapping and verification cases.

## Reproduce an optional private release

Use the repository's pipeline environment, Node 24, dependencies installed in the pinned Full fork and verification package, and Poppler's `pdftotext`. Keep source receipts, provider responses and screenshots in private storage. The replay below expects the original issuer bundles named by symbol with a `.json` suffix and the six original documents named `meta23.pdf` through `meta25.pdf` and `msft24.html` through `msft26.html`. The comparison files linked above give the document URLs and required SHA-256 values.

```bash
umask 077
export PYTHONPATH="$PWD/services/data-api:$PWD/pipeline:$PWD"
export QOPENBB_REVIEW_DIR="$PWD/artifacts/issuer-deploy"
pipeline/.venv/bin/python verification/issuer-evidence/publish_review.py \
  artifacts/issuer-live "$QOPENBB_REVIEW_DIR" --cutoff 2026-12-11
node verification/issuer-evidence/check_review.mjs \
  "$QOPENBB_REVIEW_DIR/review-$(cat "$QOPENBB_REVIEW_DIR/active").json"
```

For a new provider capture, replace the first directory with a new, unused private path. Add `--capture-from "$FINANCE_ORIGIN" --receipts artifacts/issuer-live` to the Python command. Set `FINANCE_ORIGIN` to the authorized internal data API origin including its port, without a path. Use a completed trading day covered by all three reviewed sets. The publisher checks the model registrations, statement identity, US receipts, guide and browser decoder before replacing the active pointer. Preserve older release files for saved links. Investigate any rejected comparison or changed source before promoting a replacement.

## Operate the review

The [Compose override](../verification/issuer-evidence/compose.review.yaml) extends the Full configuration with the private review catalog. Mount only the published directory read-only and grant the data API user read and directory traversal access. Keep the financial API on a trusted private network. The projected evidence is available to callers with access to the data routes. The review requires the matching QOpenBB Full frontend. Validate the merged configuration from the repository root.

```bash
docker compose --env-file .env.setup --env-file .env --env-file deploy/setup/defaults.env \
  -f compose.yaml -f deploy/setup/compose.full.yaml \
  -f verification/issuer-evidence/compose.review.yaml config --quiet
```

Refresh the same-origin `/data` connection, check the review endpoint in `/data/widgets.json` against the active digest or `annual/start`, and open the App. Confirm the capture time, cutoff and bundle on each listing. Reopen a saved dashboard and verify which release it references before relying on an update. Use the guide linked from the widget for that release. The alias `/data/method/annual-cash-flow` follows the active release.

Run the [browser check](../verification/issuer-evidence/check_issuer_workspace.mjs) only against a disposable loopback account. It saves Microsoft and restores SAP. Supply the private environment file containing `PUBLIC_URL`, `OPENBB_ADMIN_EMAIL` and `OPENBB_ADMIN_PASSWORD`, a private screenshot directory and the saved review URL.

```bash
node --env-file="$REVIEW_ENV" verification/issuer-evidence/check_issuer_workspace.mjs \
  "$SCREENSHOT_DIR" "$REVIEW_URL"
```

For the [live browser check](../verification/issuer-evidence/check_live_workspace.mjs), use the same arguments on a disposable account with the optional examples installed. It exercises live company and ticker search, statement values, the linked guide, persistence, rejection of a mismatched listing and return to reviewed examples.

The December 12 local verification used QOpenBB Full source and an isolated data API and modeling service. The Compose configuration was checked separately. No production image or remote deployment is implied.
