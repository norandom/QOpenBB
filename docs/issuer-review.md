# Review annual cash flow in QOpenBB

Open **Apps → Annual cash flow review** in the private Full deployment. Choose **SAP.DE**, **META** or **MSFT**. Select a row to compare FMP and the issuer's published amount, then choose the fiscal year in **Source check**. The equation gives FMP less the published amount in millions. Open **Withholding reasons** to inspect the separate annual model decision. **Calculation guide** opens the [annual method](annual-cash-flow.md) published with that run. **Source Markdown** gives the exact text used for the page.

| Listing | Basis | Three completed fiscal years | Source used for the comparison |
| --- | --- | --- | --- |
| SAP.DE | IFRS, EUR millions | December 2023–2025 | [Integrated reports and reconciliation](../.kiro/specs/equity-analysis-storybook/sap-review.md) |
| META | US GAAP, USD millions | December 2023–2025 | [Unaudited full-year releases](../verification/issuer-anchors/meta/) |
| MSFT | US GAAP, USD millions | June 2024–2026 | [Original annual web statements](../verification/issuer-anchors/microsoft/) |

The selector changes the whole evidence set, including its fiscal calendar, unit, source references and checks. It makes no provider request. Each capture uses the QOpenBB data API for FMP observations. Publication runs the installed annual model on the captured bundles. The US comparisons are separate from the model's annual report anchors. Microsoft reclassified some prior-year items in its FY2026 presentation. Compare the same report version before investigating a discrepancy.

The December 12, 2026 capture used a retrospective December 11 close. Eight of SAP's 27 comparisons differ. All 42 US comparisons agree. All nine annual FCF results and SAP's latest equity yield are withheld. A matching total cannot supply missing component amounts. The guide covers years t+1 through t+5 and terminal value. This release has no issuer projections. Extending coverage requires a reviewed listing, fiscal calendar, sources, accounting mapping and verification cases.

## Reproduce the private release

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

Refresh the same-origin `/data` connection, check the review endpoint in `/data/widgets.json` against the active digest, and open the App. Confirm the capture time, cutoff and bundle on each listing. Reopen a saved dashboard and verify which release it references before relying on an update. Use the guide linked from the widget for that release. The alias `/data/method/annual-cash-flow` follows the active release.

Run the [browser check](../verification/issuer-evidence/check_issuer_workspace.mjs) only against a disposable loopback account. It saves Microsoft and restores SAP. Supply the private environment file containing `PUBLIC_URL`, `OPENBB_ADMIN_EMAIL` and `OPENBB_ADMIN_PASSWORD`, a private screenshot directory and the saved review URL.

```bash
node --env-file="$REVIEW_ENV" verification/issuer-evidence/check_issuer_workspace.mjs \
  "$SCREENSHOT_DIR" "$REVIEW_URL"
```

The December 12 local verification used Full source `a35bc8f` and a private data API container. The Compose configuration was checked separately. No production image or remote deployment is implied.
