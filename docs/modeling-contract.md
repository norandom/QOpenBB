# Versioned modeling contract

The internal analytics listener serves the v1 modeling API under `/modeling/v1`. QOpenBB records the provider and Workspace consumer contracts in this repository. The provider bundle describes the saved-output widget and the installed factor method versions at its pinned source revision. [Provider bundle](../contracts/modeling/v1/manifest.json) · [Consumer mapping](../contracts/consumers/financial-modeling/saved-output.v1.json) · [Adopted provider](../contracts/consumers/financial-modeling/provider.lock.json)

The same listener also serves a read-only v2 API under `/modeling/v2` for the equity analysis storybook. The v1 API, its adopted documents and every saved v1 run are unchanged. [Read the v2 issuer-analysis path](#read-the-v2-issuer-analysis-path)

For a banker-facing App, use the [financial modeling skill](../.agents/skills/qopenbb-financial-modeling/SKILL.md) to produce the source-linked calculation and its independent check. The [dashboard author](../.agents/skills/qopenbb-dashboard/SKILL.md) binds that result to the chart, table and explanation. The copied [house methods](../.agents/skills/qopenbb-financial-modeling/references/house-methods.md) cover EBITDA, working capital, ratios, statement linkages and valuation.

## Evaluate a registered factor

Use signed discovery at `GET /modeling/v1/models` to obtain each method's model ID, versions, inputs, assumptions and output definitions. Submit a dated snapshot and its assumptions to `POST /modeling/v1/evaluations`. The owner can reopen the immutable response at `GET /modeling/v1/runs/{run_id}` and select a saved output through `GET /modeling/v1/widget-results` using its run and output IDs.

The installed methods cover earnings variance, company FCF yield, ETF momentum, annualized realized volatility, the DFII10 real-yield regime, ordered proxy comparison and regime-conditioned timing diagnostics. Earnings Review evaluates `issuer_earnings_variance@1` for a single announcement. It passes the original EPS and revenue operands and shows the signed differences only when the model’s independent calculations agree. [Release review sequence](dashboard-design.md#earnings-review)

For the installed legacy factor `issuer_fcf_yield@1` the numerator is trailing operating cash flow less capital expenditure. A negative numerator and positive market value produce a negative percentage. Missing eligible inputs withhold the result. An amended filing supplies a new input snapshot and evaluation, while the original run keeps the figures and filing evidence available at its cutoff.

The timing study evaluates one-session open-to-open returns across the supplied study calendar. The execution worker caps the whole snapshot at 10,000 observation rows across all tables. Each saved output retains its applicable checks and independent verification status. A mismatch keeps the displayed value withheld.

## Verify the adopted contract

Run from the repository root with the locked pipeline environment. The adoption check regenerates the provider documents from both the pinned Git commit and the current checkout, compares their bytes, verifies the consumer binding and checks the digest of the adopted provider manifest. The pinned commit must be present locally. Validation uses the locked pipeline environment and local schemas.

```bash
PYTHONPATH=services/data-api pipeline/.venv/bin/python -m pytest -q tests/contracts/test_modeling_adoption.py
```

## Generate a candidate

Commit the provider and consumer source changes before generating a candidate. Use the full SHA of the checkout that supplies the modeling implementation, export tooling and consumer manifest. Generate into a fresh directory, then review the documents before adopting a new digest. Keep the provider bundle and consumer adoption pin together when updating the baseline.

```bash
revision=$(git rev-parse HEAD)
candidate=$(mktemp -d)
PYTHONPATH=services/data-api pipeline/.venv/bin/python -m qopenbb_ci.modeling_bundle write \
  --revision "$revision" --output "$candidate/v1" \
  --consumer contracts/consumers/financial-modeling/saved-output.v1.json
PYTHONPATH=services/data-api pipeline/.venv/bin/python -m qopenbb_ci.modeling_bundle check \
  --revision "$revision" --output "$candidate/v1" \
  --consumer contracts/consumers/financial-modeling/saved-output.v1.json
```

The saved-output consumer reads exact display text, the declared unit, verification state, selection freshness and output-specific checks. A withheld result has a null display value. A stale selection retains the original run's verification status.

## Check a candidate against the saved-output dashboard

From the checkout containing the candidate provider, run the seven authenticated HTTP cases and save their responses. The gate needs local Git history for both the adopted contract and the selected provider revision.

```bash
export PYTHONPATH=services/data-api
consumer=contracts/consumers/financial-modeling/saved-output.v1.json
QOPENBB_MODEL_COMPAT_BUNDLE="$candidate/v1" \
QOPENBB_MODEL_COMPAT_CONSUMER="$consumer" \
QOPENBB_MODEL_COMPAT_EVIDENCE="$candidate/evidence.json" \
  pipeline/.venv/bin/python -m pytest -q \
  tests/factors/test_financial_compat_cases.py::test_financial_compat_cli_writes_exercised_evidence
pipeline/.venv/bin/python -m qopenbb_ci.financial_compat \
  --candidate-bundle "$candidate/v1" --candidate-consumer "$consumer" \
  --evidence "$candidate/evidence.json"
```

A compatible result requires both structural compatibility and agreement with the financial expectations pinned for the saved-output dashboard. The synthetic cases exercise the difference between a negative amount, zero and a withheld value. They also cover partial results, stale verification, invalid input and an inaccessible saved run. A blocked result identifies the affected consumer and findings. Retain the adopted interface or review and adopt a versioned migration before promoting the change.

## Verify the impact of a committed change

Run the source-level integration check from a clean candidate checkout. Supply the revision immediately before the change range. The prototype workflow uses the push's previous tip or the pull request's base revision. A manual or release run without either uses the initial adoption revision.

```bash
bash pipeline/ci.sh modeling-impact "$base" artifacts/modeling-impact/report.json
```

The report identifies changed financial contracts, owning requirements, pytest selectors and the outcome of each selected check. An unresolved change triggers broader checks and keeps the decision blocked until its mapping is repaired. Missing and skipped tests keep the affected capability unverified. An unaffected range is reported separately.

For an affected range, the gate exports the candidate from its checked-out source and exercises the saved-output endpoint. The report retains the candidate and adopted contract identities, the response evidence digest, the source lock digest and the Workspace and data API fork revisions. The adjacent evidence file contains synthetic financial responses. These checks run against source packages. Image and browser acceptance have their own verification steps.

## Connect a Workspace session

Send the Workspace bearer session to the same-origin `/modeling/v1` routes. Workspace validates the session for every request using its normal expiry and renewal policy. It signs the validated user UUID into a short-lived assertion and sends that assertion to the private modeling listener. The listener enforces ownership when it saves or reopens a run. The provider-data proxy continues to serve provider requests independently.

When provisioning the private listener, configure the same dedicated `QFM_IDENTITY_CURRENT_KID` and `QFM_IDENTITY_CURRENT_SECRET` in Workspace and the listener. Generate at least 32 random bytes for the secret and supply their encoded text to both processes. Only the listener needs the optional `QFM_IDENTITY_PREVIOUS_KID` and `QFM_IDENTITY_PREVIOUS_SECRET`. To rotate, first configure the listener to accept the new current and outgoing previous key, then switch the Workspace signer. Retire the previous key after all signers have switched and their outstanding 60-second assertions have expired.

The bridge forwards to `http://modeling:6901/modeling/v1` on the private network. The current two-service Compose file supplies the Workspace signing configuration. Enable the independent listener with the [pull-only Modeling candidate procedure](modeling-deployment.md).

## Evaluate and reopen an issuer FCF yield

In a Workspace dashboard, open **Add widgets** and select **Issuer FCF yield**. Paste the input snapshot object into **Input snapshot JSON**, enter the assumption version and effective date, and select the CapEx sign convention used by the filing. **Evaluate FCF yield** creates an owner-scoped run. The result shows the exact percentage, saved run ID, assumptions, checks, independent verification and calculation trace. Editing an input marks the previous result stale. An ineligible observation produces a withheld result with an explanation.

Add **Saved model output** to the dashboard for a read-only view. Enter the saved run ID and the output ID `fcf_yield`, then save the dashboard. Refreshing or reopening reads that run. The [acceptance inputs](../verification/financial-real-inputs/README.md) include a same-session SAP example and an Apple example with insufficient publication evidence. The [Linux journey](../verification/modeling-journey/README.md) exercises both through the real session bridge.

## Read the v2 issuer-analysis path

The v2 API lists v2 methods and returns saved v2 runs to their owner. It accepts no evaluation request. Only the analysis service will build a v2 request, resolving the inputs from a frozen evidence bundle stored under the owner. A number a caller types in therefore never reaches an analysis labelled as a service result. The first storybook slice delivers this path with a test-only method.

The listener does not yet mount the analysis service. No route saves a bundle or runs an analysis, so a deployed listener returns not found for every v2 run ID. The resolved path, from bundle to verified v2 run, runs only in tests until the analysis-runner task wires it into the listener. No issuer analysis, chapter or Workspace App is available yet. [Design](../.kiro/specs/equity-analysis-storybook/design.md#the-v2-path) · [Tasks](../.kiro/specs/equity-analysis-storybook/tasks.md)

### Routes

| Route | What it returns |
| --- | --- |
| `GET /modeling/v2/models` | Signed discovery of the v2 methods. Installed v1 methods do not appear here, and v1 discovery names no v2 method. |
| `GET /modeling/v2/runs/{run_id}` | The saved v2 run, to its owner only. A foreign, missing, malformed or v1 run ID returns the same not-found response. |

Both routes use the same signed identity assertion as v1. Until the Workspace App adds bridge routing, `/modeling/v2` is reachable only on the internal listener. When an analysis runs the installed FCF yield, the result is an ordinary v1 run under `issuer_fcf_yield@1`. Its owner reads it at `GET /modeling/v1/runs/{run_id}` and through the saved-output widget.

### What a v2 run states

A v2 run reads a snapshot resolved from one slice of a bundle: one issuer and listing, one target period and the cutoff of the decision. Its provenance is `service_resolved` with the bundle ID. Each statement row keeps its capture, `provider_api` or `reviewed_filing`, and cites its fact and filing. The row contract has two further capture labels, which no bundle slice produces: `issuer_report` for a figure typed from the issuer's own report, which claims neither a provider response nor a review record, and `analyst_projection` for a projected line, which is always an estimate.

Every v2 output states its financial context: currency (null for a percent or count), power-of-ten scale, period end, period start for a flow, and whether the value is a stock, a flow or a rate. A later child reads a verified output as an input row, so the context must travel with the number. The output fingerprint covers the context. A saved EUR million figure relabelled as USD thousand, or an FY2025 flow presented as FY2024, fails verification instead of entering a chain with a new meaning. A withheld output may carry a null context when its method could not state one.

A verified parent output enters a child as one `house_verified` row. It carries the parent's value and context and cites the parent output fingerprint, so evaluating the parent twice leaves the child's input fingerprint unchanged. A historical parent is dated at its period end. A forecast parent is dated at the cutoff date with the forecast year in its context. A v1 parent contributes only dimensionless outputs such as `fcf_yield`, and only when the service acquired its inputs on the bundle's acquisition. A verified v1 run computed on caller inputs through `POST /modeling/v1/evaluations` is refused as a parent with `parent_source`.

`test-only-context-sum@1` appears in v2 discovery. It sums same-context currency amounts to prove the path end to end and is not a financial result. Do not present it as an issuer figure.

Two constraints matter when you add a v2 issuer method. The installed FCF yield reference returns no value for a v2 snapshot, so a v1 reference reused on v2 rows leaves the output unverified rather than verified. Register an independent v2 reference with each v2 method. A resolved v2 slice does not state the sign convention on the capex row. The v1 emission of the installed yield derives it from the captured layout, so a v2 method reusing the installed filing selector must obtain the same basis from the slice.

### Verify the v2 bundle

`contracts/modeling/v2/` holds the OpenAPI document, the v2 method listing, the schemas of the snapshot, run, output, output context, descriptor, listing and safe error, a manifest of their SHA-256 digests and frozen contract families, and the consumer mapping of `workspace.equity-analysis`. The mapping pins the manifest digest and binds the two read operations. `pipeline/qopenbb_ci/modeling_documents_v2.py` generates the bundle from the v2 registry and the mounted application.

```bash
PYTHONPATH=pipeline:services/data-api pipeline/.venv/bin/python -m qopenbb_ci.modeling_documents_v2 \
  check --output contracts/modeling/v2
PYTHONPATH=services/data-api pipeline/.venv/bin/python -m pytest -c pipeline/pyproject.toml -q \
  tests/contracts/test_modeling_v2_adoption.py
```

To adopt a changed bundle, run `write` with the same arguments from a clean clone of the commit to adopt, so uncommitted work cannot enter the documents. `check` fails on any missing, differing or unexpected file.

The v2 manifest has no source revision pin. The v1 pin lets another repository replay the v1 export from a named commit, and saved dashboards bind to that export. Nothing replays v2 yet, and its documents change whenever a task adds a method or a route. Regenerating from the same tree proves the bundle instead. The v1 source pin still moves with each accepted change to the modeling source, while the 14 v1 payload documents stay byte for byte as adopted.

### Check that v1 is unchanged

`tests/factors/test_v2_path_disproof_conditions.py` tests the three disproof conditions of the design. It compares the 14 v1 payload documents with their SHA-256 at commit 50020c7, before storybook implementation began. It refuses a caller-supplied yield as a parent through the real application and checks that the public route and the public acquisition path cannot forge a service result. It runs the installed rules, cutoff test and tolerance comparison on a resolved v2 snapshot in a real child. The test also pins every v1 module to its 50020c7 digest, except the ten files the design allows v2 to change. A failure means the change edited v1 and must return to design. `bash pipeline/ci.sh check` runs it with the rest of `tests/factors`.

### Storage and start-up

All state lives under `QOPENBB_MODEL_RUN_DIR`, the `./data/modeling` bind in Compose.

| Path | Content |
| --- | --- |
| `<run dir>/<run_id>.json` | v1 runs, unchanged |
| `<run dir>/v2/<run_id>.v2.json` | v2 runs, written only once the analysis service is mounted. The service creates `v2` with mode 0700 at the first v2 save. |
| `<run dir>/evidence/<digest>.evidence.json` | Frozen evidence bundles, written only once the analysis service is mounted. At most 64 MiB each. The name is a digest of owner and bundle ID, so each owner has a separate ID space. A bundle is never replaced. |

A missing run directory still lets the listener start, as before. A run directory that is a file or cannot be entered (no search permission) now stops the listener at start, as does an existing `v2` directory that another user owns or that group or others can access. The resolved orchestrator, once mounted, refuses a run directory that is missing, owned by another user or writable by group or others before it writes anything; today only tests exercise that check. [Deployment](modeling-deployment.md)
