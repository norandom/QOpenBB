# Market Monitor candidate, 2026-12-12

Open **Market Monitor** in the isolated Full Workspace. The [seven browser receipts](../docs/market-monitor.md#packaged-verification) identify the candidate from Workspace `14611ce`, data API fork `5efa7b6` and runtime source `db838cb`. The [method guide](../docs/market-monitor-methods.md) and [coverage boundaries](../docs/market-monitor.md#coverage-and-release-boundaries) explain the supported comparisons. Preserve the owner installation.

The browser checks used signed sessions with FMP and FRED. The membership change and template upgrade were browser fixtures. The isolated account had no redistribution rights. Keep live futures chains, release consensus, nominal curves and sector membership open until independently qualified. A different image set needs its own evidence.

Run the portable checks with the pinned Workspace and data API checkouts and the verification dependencies installed. See the [implementation record](specs/market-monitor/tasks.md) for the individual checks and the [roadmap](../docs/roadmap.md) for remaining coverage.

# Handover for the private annual review, 2026-12-12

Open **Annual Review** in the isolated Full Workspace. The release candidate uses Workspace `baa86b6`. The owner installation is unchanged.

**Live FMP** searches by ticker or name and fetches annual statements through the private QOpenBB data API. [Read the calculation steps](../docs/live-cash-flow.md) and [operate the deployment](../docs/issuer-review.md). Analysts supply assumptions, independent sources and interpretation. Reviewed listing metadata qualifies an accounting basis. A provider reconciliation alone cannot qualify a house forecast.

[Tasks 17 and 18](specs/equity-analysis-storybook/tasks.md#17-apply-the-annual-review-pattern-across-dashboards) apply the [global standard](steering/financial-dashboards.md) to Starter, Company Research, FRED, Events and Documents, the historical gallery and annual review. The [existing chart guide](../docs/dashboard-design.md#choose-a-visualization-by-question) governs chart choice.

The optional historical release digest is `bdba61a790f5cea2b869028173800ec6bf30b169434fbc0acccb56f5ac598d3e`. The isolated runtime reads `artifacts/issuer-ui/catalog`. Private replay inputs are in `artifacts/issuer-live`. Monthly or daily refresh is not scheduled. Keep the financial acceptance gate closed for all nine annual results and SAP yield. Resolve missing splits and independent annual evidence before projecting future issuer cash flows.

## Previous SAP-only capture

Start with the [SAP dashboard and source review](specs/equity-analysis-storybook/sap-review.md). Tasks 14.1 and 14.2 correct the equity-settled comparison and reconcile the change in interest presentation. Tasks 15.1 and 15.2 move the review into a React widget in the QOpenBB fork. Use **Annual Review** in the isolated Full Workspace. The HTML reference is for regression testing only. The private JSON connector is in `artifacts/sap-native/final/`. The owner installation remains unchanged. Workspace source `6c635f4` is local. The later three-issuer fork includes this revision.

Eight of 27 comparisons differ in this new capture. Positive financial acceptance still requires evidence for spending, owned-asset depreciation and award cash flows, plus resolution of the provider differences. Preserve the earlier bundles and keep all licensed files private.

---

# Handover: Annual FMP acquisition and mapping verified, 2026-12-12

**Start with the [SAP replay report](specs/equity-analysis-storybook/slice-5-acquisition-report.md).** Tasks 13.1 to 13.4 implemented and tested the installed annual acquisition, report loading, slice mapping, child execution and reproducible withholding. The owner authorized FMP use as needed. Keep CI offline and licensed bundles local. The producer revision is `adf037f`. Impact and portable gates passed at `023cf1e`. No push was made.

**Positive financial acceptance remains open.** SAP reports cash purchases of tangible and intangible assets together. FMP deferred income tax differs from the report in all three years. Resolve the differences and the missing report disclosures before treating any year as validated. Review the interest classification change and the evidence required for combined spending with the owner. Never fill gaps from comparison anchors or invented zeros. The retrospective December 11 close and Saturday missing-price case are separate. No rerun requires a live fetch while the local bundles are present.

Earlier handovers below describe historical approval and evidence states.

---

# Handover: Slice 4 closed; acquisition and mapping design drafted (decisions 117 to 120), 2026-12-12

**Where it stands.** Slice 4 (task 12: SEC removal from FCF work, `equity_evidence@2`, legacy v1 bundle-slice retirement, and the portable-gate zero-hit SEC check) passed all closing gates at `49e75f1` and is closed in commit `3038e7f` (tasks `12.3` and `12` checked in [tasks.md](specs/equity-analysis-storybook/tasks.md)). All tasks approved in `tasks.md` (tasks 4 to 12) are complete on synthetic inputs. Following Slice 4 close, the owner chose **Acquisition and provider-to-house-line mapping** (design build step 8, requirement 6.4) as the next design workstream and settled decisions **117 to 120** by menu. Commit `5016a5e` records those decisions and delivers the offline draft [design-acquisition-mapping.md](specs/equity-analysis-storybook/design-acquisition-mapping.md) (`approved: false` in [spec.json](specs/equity-analysis-storybook/spec.json)). Zero production code, zero frozen contracts, and zero live FMP calls have been made for this new design. Nothing is pushed: `origin/main` is `50020c7`; local `main` is 123 commits ahead (including this handover commit), the v1 modeling source pin stays at `a8ba151`, and `run_this.sh` at the repository root is updated and ready for the owner (`bash run_this.sh`).

**Session state.** Nothing is in progress, no subagent and no background process (`pytest` or `qopenbb_ci`) is running, and the working tree is completely clean (untracked files included). Session memory is saved in mmhmem under project `QOpenBB`, harness `opencode`, task `equity-analysis-storybook-impl`: call `session_resume_or_handoff` without `updated_working_state_md` using that exact identity before reading on.

Read first: this handover section, [design-acquisition-mapping.md](specs/equity-analysis-storybook/design-acquisition-mapping.md), [spec.json](specs/equity-analysis-storybook/spec.json), section 10 of [design-annual-fcf.md](specs/equity-analysis-storybook/design-annual-fcf.md) (decisions 113 to 120), and the [Slice 4 report](specs/equity-analysis-storybook/slice-4-sec-removal-and-evidence-v2-report.md).

## Commits since the Slice 4 pre-gate handover (`49e75f1`)

| Commit | Content |
| --- | --- |
| `3038e7f` | Record Slice 4 closing gate results (run at `49e75f1`) and task 12.3 review (`16/16` mutants killed) in `slice-4-sec-removal-and-evidence-v2-report.md`, `spec.json` and `.kiro/handover.md`; check tasks `12.3` and `12` in `tasks.md` |
| `5016a5e` | Record owner decisions 117 to 120 in `design-annual-fcf.md` and `spec.json` and draft offline `.kiro/specs/equity-analysis-storybook/design-acquisition-mapping.md` (`approved: false`) |
| handover commit on `5016a5e` | Add this handover section to `.kiro/handover.md` for session continuation |

## Verified evidence

- **Slice 4 closing gates at `49e75f1` (2026-12-12, Node 24.22.1 first on `PATH`, `PYTHONDONTWRITEBYTECODE=1`, empty `git status --porcelain --untracked-files=normal` before and after):**
  - **Official modeling impact gate** (`bash pipeline/ci.sh modeling-impact 50020c7 artifacts/equity-analysis-storybook/run-2026-12/scratch-evidence/impact-50020c7-at-49e75f1.json`): `decision: passed`, `49` changed identities, `56` affected mappings, `31` criteria, `0` gaps, `168/168` selectors passed, `314/314` test nodes passed, consumer compatibility `compatible` with `0` findings.
  - **Full portable gate** (`bash pipeline/ci.sh check`): exit `0`, `5246 passed, 13 skipped, 1 deselected` in `793.70s` (`13m 13s`), empty status after.
  - **Explicit `tests/quality/` + example doctest:** `217 passed, 1 skipped` in `18.68s`; doctest (`annual-fcf-net-income-example.md`) exit `0`.
- **Checks after `3038e7f` and `5016a5e`:**
  - `tests/quality/` + `tests/factors/test_no_sec_sources_in_fcf_work.py` (`-n 2`): `249 passed, 1 skipped`.
  - `qopenbb_ci.quality_cli`: exit `0` (`0` errors, `0` violations).
  - Valid JSON, `0` COBESY typography hits (no em/en dashes or curly quotes), `0` broken relative links.
- **Untouched frozen invariants:** `equity_evidence@2` (`bae5b10a6beedbb77fc716b2bc79dc3e4e820726bf56f43f7f971c940ee40825`), `modeling_v2_inputs@2`, `modeling_v2_results@2`, `equity_revision@1`, `contracts/modeling/v2/`, all 14 adopted v1 payload documents, and all 53 pinned v1 modeling files remain byte-identical.

## Owner decisions 117 to 120 and draft design summary

- **Decision 117:** Real placeholder issuer is **SAP SE (`SAP.DE`)** (IFRS, EUR million, XETRA, FY2023 to FY2025 plus FY2022 opening balance), validated against anchors typed from SAP SE's own IFRS Integrated Reports while keeping acquisition and mapping code issuer-neutral.
- **Decision 118:** Handle FMP standardized granularity gaps with **1:1 FMP mapping + explicit report-disclosure supplements**:
  - **Bucket A (`provider_1to1`):** `net_income`, `noncash_stock_compensation`, `noncash_deferred_tax`, operating working capital balances, `acquisitions`, `discontinued_operations` come exclusively from `provider_api` (or `stated_absent`); any `statement="note"` supplement for a Bucket A line fails closed so a supplement can never mask an altered provider line.
  - **Bucket B (refused, decision 104):** `operating_cash_flow`, `free_cash_flow`, `net_cash_from_operating_activities`, `change_in_other_non_cash_items`, `change_in_working_capital`, `ebitda`, `total_debt`, `net_debt` never enter `house_lines`.
  - **Bucket C (combined totals):** FMP `depreciation_and_amortization` and `capital_expenditure` cross-check supplement splits via `provider_split_check` rather than entering `house_lines` as lumps.
  - **Bucket D (`supplement_allowed`):** Footnote-only/unsplit lines (`da_*`, split `capex_*`, `lease_principal`, `net_income_nci`, `noncash_impairment`, cash-settled SBC, named `noncash_*`, `owc_movement_*`) load from optional `fy<year>.supplements.toml` with `statement="note"` and `capture="issuer_report"` and remain subject to the cross-statement OCF reconciliation tie.
- **Decision 119:** Execute provider-to-house-line mapping **at slice resolution** (`table_mappers` hook in `evidence_resolver.py` / `resolved_orchestrator.py`), keeping raw `ProviderFact` and parsed `IssuerReportFact` in `equity_evidence@2` with **zero frozen contract bumps**.
- **Decision 120:** **Offline design first** (zero live FMP calls); proposed **12-send** live FMP allowance in Section 5.3 requires separate owner approval before any live capture.
- **Planned modules (all matched by `.kiro/complexity/qopenbb.json` `issuer_*.py` ownership, under 400/300/50 caps):** `service/issuer_acquisition_http.py`, `service/issuer_acquisition.py`, `service/issuer_anchors.py`, `service/issuer_mapping.py`, `service/issuer_mapping_ifrs.py`, `service/issuer_mapping_us_gaap.py`, plus minimal hooks in `service/evidence_resolver.py` and `service/resolved_orchestrator.py`.

## Next steps for the new session

1. **Resume.** Call mmhmem `session_resume_or_handoff` (project `QOpenBB`, harness `opencode`, without `updated_working_state_md`). Confirm `git status --porcelain --untracked-files=normal` is empty.
2. **Confirm review and approval path for `design-acquisition-mapping.md` with the owner (by menu if needed):**
   - **Recommended:** Run an independent fresh-context design review of `.kiro/specs/equity-analysis-storybook/design-acquisition-mapping.md` first (checking `tools.opencode.models` before dispatch; on 2026-12-12 `vibe-oidc/mistral-large-4` remained unavailable and `zai-coding-plan/glm-5.4#max` was the active top model, so confirm the reviewer model with the owner if `vibe-oidc` is still absent), apply any findings, and obtain owner design approval.
   - **Alternative:** If the owner approves `design-acquisition-mapping.md` directly, record approval in `spec.json` and generate the implementation task plan (including explicit owner approval of the proposed 12-send live FMP allowance before any live fetch).
3. **Owner push:** `bash run_this.sh` remains ready whenever the owner chooses to push local `main` to `origin/main`. Do not push automatically.

## Working rules carried forward

- **Models:** Check `tools.opencode.models` before dispatching any review or implementation subagent; on 2026-12-12 only `zai-coding-plan` (`glm-5.4`, `glm-5.3-flash`) and `opencode` free models were listed (`vibe-oidc/mistral-large-4` remained unavailable).
- **Node first:** `export PATH=/home/mc/.nvm/versions/node/v24.22.1/bin:$PATH` in every shell running tests or gates (Node 24.22.1 required by `tests/quality`).
- **Pytest and gates:** Cap xdist at 2 workers (`-n 2`), set `PYTHONDONTWRITEBYTECODE=1`, add `-p no:cacheprovider`, `PYTHONPATH="$PWD/services/data-api:$PWD/pipeline:$PWD"`. Quality gate: `PYTHONPATH="$PWD/pipeline:$PWD" pipeline/.venv/bin/python -m qopenbb_ci.quality_cli --output <file>`. Official impact gate runs in the main checkout with empty `git status --porcelain --untracked-files=normal` and timeout `>= 600000` ms; `bash pipeline/ci.sh check` needs timeout `>= 1200000` ms. `tests/quality` is outside `ci.sh check`.
- **Sequential dependent steps & explicit staging:** Never run dependent commands in parallel; never use `git add -A`; stage explicit paths only.
- **Standing constraints:** Zero SEC, EDGAR, SEC form-name, accession-number or `cik` references in maintained FCF/valuation code, tests or verification files (enforced inside `bash pipeline/ci.sh check` by `tests/factors/test_no_sec_sources_in_fcf_work.py`); zero live FMP requests without explicit task-plan approval; COBESY documentation (zero em/en dashes, straight quotes); size caps 400 physical lines / 300 logical units / 50 per function; keep all 14 adopted v1 payload documents byte-identical; re-adopt the v1 modeling source pin (`source_revision` only) after commits touching modeling source.

---

# Handover: Slice 4 (task 12) closed and all closing gates passed, 2026-12-12

**Superseded on 2026-12-12 by the handover above. Kept unchanged below as the record of Slice 4 close:** the owner has since selected Acquisition and mapping as the next design workstream, recorded decisions 117 to 120, and `.kiro/specs/equity-analysis-storybook/design-acquisition-mapping.md` has been drafted offline (`5016a5e`).

**Where it stands.** Tasks 12.1, 12.2 and 12.3 (Slice 4: SEC removal from FCF work, incorporating owner decisions 113 to 116) of [tasks.md](specs/equity-analysis-storybook/tasks.md) are all implemented, independently reviewed (`APPROVED` round 1 on every sub-task), verified through the Slice 4 closing gates at `49e75f1`, checked in `tasks.md` (`12.1`, `12.2`, `12.3` and `12`), and committed on local `main`. All tasks approved in `tasks.md` (tasks 4 to 12) are now complete on synthetic inputs. Nothing is pushed: `origin/main` is `50020c7`; local `main` is 121 commits ahead (including the Slice 4 closing-gates commit), and `run_this.sh` at the repository root is updated for the owner push (`bash run_this.sh`). The v1 modeling source pin remains at `a8ba151` because no modeling source changed after task 12.2.

**Session state.** Nothing is in progress, no subagent and no background process (`pytest` or `qopenbb_ci`) is running, and the working tree is completely clean (untracked files included). Session memory is saved in mmhmem under project `QOpenBB`, harness `opencode`, task `equity-analysis-storybook-impl`: call `session_resume_or_handoff` without `updated_working_state_md` using that exact identity before reading on.

Read first: this handover section, the [Slice 4 SEC removal and `equity_evidence@2` report](specs/equity-analysis-storybook/slice-4-sec-removal-and-evidence-v2-report.md), [tasks.md](specs/equity-analysis-storybook/tasks.md) (task 12 and "Implementation notes"), and section 10 of [design-annual-fcf.md](specs/equity-analysis-storybook/design-annual-fcf.md) (owner decisions 113 to 116).

## Commits since the Slice 3 handover (`74a40f8`)

| Commit | Content |
| --- | --- |
| `6d7f8d9` | Record owner decisions 113 to 116 (`A1`, `B1`, `C1`, and task 12 fresh-context `zai-coding-plan/glm-5.4#max` reviewer fallback) in `design-annual-fcf.md`, `spec.json` and `tasks.md` |
| `a12bfa8` | Task 12.1: date legacy v1 real-input records under `verification/financial-real-inputs/` by FMP provider retrieval time (SAP stays verified at `3.7855431005897290522658664811512252004%` with unchanged trace; `apple-quote-event` becomes withheld; `aapl-historical-strict` stays withheld) and update `tests/factors/test_real_fmp_fcf_acceptance.py` with zero SEC/EDGAR/form/accession/CIK references |
| `5d0ce6b` | Check task 12.1 in `tasks.md` after clean-worktree verification at `a12bfa8` |
| `a1249d8` | Task 12.2: migrate `equity_evidence` once from v1 to v2 (`bae5b10a6beedbb77fc716b2bc79dc3e4e820726bf56f43f7f971c940ee40825`, `FACT_IDENTITY_VERSION = "2"`) removing `regulator`, `PublicationReceipt`, `CaptureReview`, `FilingFact` and `reviewed_evidence_digest` (decision 113 / A1); add `IssuerReportFact`, `report_facts`, `issuer_market_values` (closing input-mapping open point 2), `SliceTable.include_interim` and `metric_prefixes`, and `anchors`/`share_counts` plans in `installed_slice_tables()` (decision 114 / B1); retire `ANALYSIS_V1_METHODS`, `evidence_v1_snapshot.py`, `_YIELD` and `_resolve_v1` (dropping `9bc7f31`) and rebuild disproof condition 2 on v2 `issuer_equity_fcf_yield@1` (decision 115 / C1); add real-child single-class (`6.75%`) and two-class (`5.34375%`) bundle share-count yield tests; delete `test_bundle_slice_as_v1_snapshot.py` and `test_installed_yield_from_bundle_slice.py`; update `.kiro/modeling-impact.toml` |
| `a8ba151` | Re-adopt v1 modeling source pin (`contracts/modeling/v1/manifest.json`, `contracts/consumers/financial-modeling/provider.lock.json`) after task 12.2 (`test_financial_compat_cases.py`: 12 passed; `test_modeling_v2_adoption.py`: 15 passed; `test_modeling_adoption.py`: 4 passed; 14 adopted v1 payload documents byte-identical; `contracts/modeling/v2/` unchanged) |
| `82f6c0c` | Check task 12.2 in `tasks.md` after clean-worktree verification at `a8ba151` |
| `5cd7af2` | Task 12.3: add fail-closed portable-gate zero-hit SEC check `tests/factors/test_no_sec_sources_in_fcf_work.py` (with AST confinement of decision 70's refusal list in `anchor_file.py` and explicit out-of-scope events/company-filings listing) and close Slice 4 (`slice-4-sec-removal-and-evidence-v2-report.md`, `.kiro/modeling-impact.toml`, `.kiro/breadth.toml`, `tests/quality/test_storybook_inventory.py`, `spec.json`, `docs/index.md`, `docs/roadmap.md`, `.kiro/steering/roadmap.md`) |
| `49e75f1` | Add Slice 4 handover section to `.kiro/handover.md` before running Slice 4 closing gates |
| closing commit on `49e75f1` | Record Slice 4 closing gate results and task 12.3 review in `slice-4-sec-removal-and-evidence-v2-report.md` and `spec.json`, check tasks `12.3` and `12` in `tasks.md`, and update this handover section |

## Verified evidence for Slice 4

- **Slice 4 closing gates at `49e75f1` (2026-12-12, Node 24.22.1 first on `PATH`, `PYTHONDONTWRITEBYTECODE=1`, empty `git status --porcelain --untracked-files=normal` before and after):**
  - **Official modeling impact gate** (`bash pipeline/ci.sh modeling-impact 50020c7 artifacts/equity-analysis-storybook/run-2026-12/scratch-evidence/impact-50020c7-at-49e75f1.json`): `decision: passed`, `49` changed identities, `56` affected mappings, `31` criteria, `0` gaps, `168/168` selectors passed, `314/314` test nodes passed, consumer compatibility `compatible` with `0` findings.
  - **Full portable gate** (`bash pipeline/ci.sh check`): exit `0`, `5246 passed, 13 skipped, 1 deselected` in `793.70s` (`13m 13s`), empty status after.
  - **Explicit `tests/quality/` + example doctest:** `217 passed, 1 skipped` in `18.68s`; doctest (`annual-fcf-net-income-example.md`) exit `0`.
- **Independent reviews (decision 116: fresh-context `zai-coding-plan/glm-5.4#max`, because `vibe-oidc/mistral-large-4` remained unavailable in OpenCode):**
  - **Task 12.1:** `APPROVED` round 1 (`12/12` scratch mutants killed; 85 focused/compat/disproof tests passed; 0 SEC/EDGAR/form/accession/CIK hits). Report: `artifacts/equity-analysis-storybook/run-2026-12/reports/2026-12-11T1714-review-12.1-oc-d99e5777.md`.
  - **Task 12.2:** `APPROVED` round 1 (`15/19` scratch mutants killed, including `14/14` primary invariants; all 4 non-blocking edge-case suggestions applied verbatim by the controller before commit, passing `95/95` on the updated test files; `1126 passed, 2 skipped` + `326 passed` across regression suites; independent 24-row anchor-bridge check verified all 3 actual years at `validation_status == 1`). Report: `artifacts/equity-analysis-storybook/run-2026-12/reports/2026-12-11T1809-review-12.2-oc-d99bd773.md`.
  - **Task 12.3:** `APPROVED` round 1 (`16/16` scratch mutants killed; `339 passed, 1 skipped` on required suite; `32 passed` under exact `ci.sh` invocation; `0` factual drift across commits, digests, complexity counts, JSON/TOML, links and COBESY typography). Report: `artifacts/equity-analysis-storybook/run-2026-12/reports/2026-12-11T1847-review-12.3-oc-d99965e4.md`.
- **Clean-worktree proofs:**
  - `a12bfa8` (task 12.1): `301 passed, 1 skipped`, example doctest exit 0, quality gate exit 0 (`0` errors, `0` violations).
  - `a8ba151` (task 12.2 + v1 pin): `1129 passed, 2 skipped` (plus `test_modeling_adoption.py` 4/4 in main checkout with `vendor/`), example doctest exit 0, quality gate exit 0 (`0` errors, `0` violations). Production caps: `equity_capture.py` 284/176/16, `equity_evidence.py` 189/107/16, `equity_contract_versions.py` 39/12/0, `evidence_resolver.py` 319/140/20, `evidence_slice_tables.py` 142/71/15, `evidence_store.py` 201/112/20, `issuer_bootstrap.py` 150/59/10, `resolved_orchestrator.py` 258/114/19, `runtime_inputs.py` 153/27/12.
  - `5cd7af2` (task 12.3): clean-worktree quality gate exit 0 (`0` errors, `0` violations).
- **Untouched frozen invariants:** `modeling_v2_inputs@2`, `modeling_v2_results@2`, `equity_revision@1`, `contracts/modeling/v2/`, all 14 adopted v1 payload documents (`ADOPTED_V1_PAYLOADS`), and all 53 pinned v1 modeling files (`V1_MODULES`) remain byte-identical to their pinned baselines.

## What awaits the owner after Slice 4 close

All approved tasks (tasks 4 to 12) are implemented on synthetic inputs, independently reviewed and verified through all Slice 4 closing gates. Execution stops here until the owner pushes and selects the next design revision:

1. **Owner push:** run `bash run_this.sh` to push local `main` (121 commits ahead of `origin/main` `50020c7`, v1 source pin at `a8ba151`).
2. **Choose the next design workstream** (nothing after task 12 is approved yet):
   - Real placeholder issuer acquisition and provider-to-house-line mapping adapter (design build step 8, requirement 6.4),
   - Balance-sheet reconciliation (requirement 2, decision 106),
   - Forecast drivers (requirement 3, decision 107),
   - Peer factors (requirement 5), or
   - Presentation and `equity_revision` v2 (requirement 6: add `issuer_report` and `analyst_projection` to `RowOrigin`, drop `publication_receipt` from `EvidenceReference.kind`, and build Workspace views).

## Working rules carried forward

- **Models:** Check `tools.opencode.models` before any future review dispatch; `vibe-oidc/mistral-large-4` remained unavailable on 2026-12-11 (decision 116 used fresh-context `zai-coding-plan/glm-5.4#max`).
- **Node first:** `export PATH=/home/mc/.nvm/versions/node/v24.22.1/bin:$PATH` in every shell running tests or gates (Node 24.22.1 required by `tests/quality`).
- **Pytest and gates:** Cap xdist at 2 workers (`-n 2`), set `PYTHONDONTWRITEBYTECODE=1`, add `-p no:cacheprovider`, `PYTHONPATH="$PWD/services/data-api:$PWD/pipeline"`. Quality gate: `PYTHONPATH="$PWD/pipeline:$PWD" pipeline/.venv/bin/python -m qopenbb_ci.quality_cli --output <file>`. Official impact gate runs directly in the main checkout when `git status --porcelain --untracked-files=normal` is empty. `tests/quality` is outside `ci.sh check`.
- **Sequential dependent steps & explicit staging:** Never run dependent commands in parallel; never use `git add -A`; stage explicit paths only.
- **Standing constraints:** No SEC or EDGAR source in FCF or valuation work (now enforced in `bash pipeline/ci.sh check` by `tests/factors/test_no_sec_sources_in_fcf_work.py`); synthetic inputs only; COBESY documentation (zero em/en dashes, straight quotes); size caps 400 physical lines / 300 logical units / 50 per function; keep the 14 adopted v1 payload documents byte-identical.

---

# Handover: Slice 3 (task 11) closed and evidence-bundle report ready, awaiting decisions 11 and 112, 2026-12-11

**Superseded on 2026-12-11 by the Slice 4 handover above. Kept unchanged below as the record of Slice 3 close:** owner decisions 113 to 116 (`A1`, `B1`, `C1`, and GLM-5.4#max reviewers) have since been decided, and tasks 12.1 to 12.3 have been implemented, independently reviewed and committed through `5cd7af2`.

**Where it stands.** Task 11 (Slice 3: tasks 11.1, 11.2 and 11.3) of [tasks.md](specs/equity-analysis-storybook/tasks.md) is done: implemented, independently reviewed, verified by the controller on the tree and in detached clean worktrees, passed through the official modeling impact gate from `50020c7` and the full portable gate `bash pipeline/ci.sh check`, and committed on local `main`. Execution stopped at the Slice 3 close (task 11.3), as approved on 2026-12-09: task 12 (SEC removal from FCF work) is approved and **not started** until the owner decides the committed evidence machinery (decisions 11 and 112) from the [Slice 3 registration record and evidence-bundle report](specs/equity-analysis-storybook/slice-3-registration-and-evidence-report.md). Nothing is pushed: `origin/main` is `50020c7`; local `main` is 112 commits ahead and `run_this.sh` at the repository root holds the prepared push for the owner.

**Session state.** Nothing is in progress, no subagent or background command is running, and the working tree is completely clean (untracked files included). Session memory is saved in mmhmem under project `QOpenBB`, harness `opencode`, task `equity-analysis-storybook-impl`: call `session_resume_or_handoff` without `updated_working_state_md` using that exact identity before reading on.

Read first: the [Slice 3 registration record and evidence-bundle report](specs/equity-analysis-storybook/slice-3-registration-and-evidence-report.md) (especially the conclusion, Section 1 input-by-input comparison and Section 2.2 Decisions A, B and C), then [tasks.md](specs/equity-analysis-storybook/tasks.md) (task 12 and "Implementation notes"), section 9 and section 10 of [design-annual-fcf.md](specs/equity-analysis-storybook/design-annual-fcf.md) (owner decisions 1 to 112), and [input-mapping.md](specs/equity-analysis-storybook/input-mapping.md).

## Commits since the handover of 2026-12-09

| Commit | Content |
| --- | --- |
| `f8ee91f` | Task 11.1: bind `issuer_annual_fcf@1`, `issuer_fcf_valuation@1` and `issuer_equity_fcf_yield@1` in `service/issuer_bootstrap.py` with `_WorkerReference`, limits and `STATUS_RULE`; declare decision-111 nullable slice table plans and `_resolve_v2` / `_complete_declared_tables` in `service/resolved_orchestrator.py`; add `tests/factors/test_the_issuer_methods_are_registered_on_the_v2_path.py` and update pre-task-11 registry/discovery/status tests and `.kiro/modeling-impact.toml` |
| `982e36f` | Regenerate `contracts/modeling/v2/` (`descriptors.json`, `manifest.json`, `consumer-mapping.json`) after task 11.1 (`test_modeling_v2_adoption.py`: 15 passed) |
| `32032d1` | Re-adopt the v1 modeling source pin (`contracts/modeling/v1/manifest.json`, `contracts/consumers/financial-modeling/provider.lock.json`) after task 11.1 (`test_financial_compat_cases.py`: 12 passed; 14 adopted v1 payload documents byte-identical) |
| `9e01e13` | Check task 11.1 in `tasks.md` after clean-worktree verification at `32032d1` |
| `795a425` | Task 11.2: add `tests/factors/test_chained_valuation_and_yield_with_replay.py` (real-child valuation and yield chaining through `open_resolved_orchestrator()`, deterministic replay and parent-run-ID independence, decision-111 null-row propagation, all 7 pre-child refusal codes, HTTP reopen) and align builder/chain tests with decision 111 while preserving `ACTUAL_RUNS_BEFORE` from `6d3bc17` verbatim (zero production edits) |
| `0490e3d` | Check task 11.2 in `tasks.md` after clean-worktree verification at `795a425` |
| `7413dda` | Task 11.3: deliver `slice-3-registration-and-evidence-report.md` (approved after two remediation rounds) and close Slice 3 (`.kiro/breadth.toml`, `.kiro/modeling-impact.toml`, `tests/quality/test_storybook_inventory.py`, `spec.json`, `docs/index.md`, `docs/roadmap.md`, `.kiro/steering/roadmap.md`) |
| closing commit on `7413dda` | Record the Slice 3 closing gate results in `slice-3-registration-and-evidence-report.md` and `spec.json`, check tasks 11.3 and 11 in `tasks.md`, and add this handover section |

## Evidence at the Slice 3 close

- **Official modeling impact gate** (`bash pipeline/ci.sh modeling-impact 50020c7`) at `7413dda`, run directly in the main checkout with empty `git status --porcelain --untracked-files=normal` before and after: `decision: passed`, 46 changed identities, 56 affected mappings, 31 criteria, 0 gaps (no unmapped path), 165/165 selectors passed, 311/311 test nodes passed, consumer compatibility `compatible` with 0 findings. Report: `artifacts/equity-analysis-storybook/run-2026-12/scratch-evidence/impact-50020c7-at-7413dda.json`.
- **Full portable gate** (`bash pipeline/ci.sh check`) at `7413dda`: exit 0, `5222 passed, 13 skipped, 1 deselected` (live check) in 12 minutes 09 seconds, empty status after. The 13 skips are delivery checks (Windows-only behavior, loaded Modeling image check, two POSIX removal checks), none in storybook tests.
- **Clean-worktree proofs:**
  - `32032d1` (task 11.1 + v2 bundle + v1 pin): `1083 passed, 2 skipped`, example doctest exit 0, quality gate exit 0 (`0` errors, `0` violations). Production caps: `issuer_bootstrap.py` 169 physical lines / 64 logical units / max function 10; `resolved_orchestrator.py` 328 physical lines / 137 logical units / max function 22.
  - `795a425` (task 11.2): `1196 passed, 2 skipped`, example doctest exit 0, quality gate exit 0 (`0` errors, `0` violations); zero production files edited.
  - `7413dda` (task 11.3): clean-worktree quality gate exit 0 (`0` errors, `0` violations).
- **Independent reviews:** `11.1` approved round 1 (9/9 scratch mutants killed); `11.2` approved round 1 (9/9 scratch mutants killed, including real child subprocess check); `11.3` rejected rounds 1 and 2 for frozen-family nesting/version-bump precision and a 326-vs-328 line count, then approved round 3 (4/4 inventory-test mutants killed, 251/251 links valid). Reports under `artifacts/equity-analysis-storybook/run-2026-12/reports/` (see `INDEX.md`).

## What awaits the owner before task 12 starts (decisions 11 and 112)

The [evidence-bundle report](specs/equity-analysis-storybook/slice-3-registration-and-evidence-report.md) finds that a committed `EvidenceBundle` (`equity_evidence@1`) carries closing prices and provider capitalization for the listing's own share class and pairs with `PredecessorResolver` for verified parent runs, but cannot carry six required inputs of the three methods without contract or resolver changes (house kind/basis and report-qualified naming, report identity without receipt/review, interim row delivery and interim anchors, projected lines, `issuer_report` anchors and share counts, and bundle-side stated absences), plus a second listed class's price is filtered out by `EvidenceBundle.market_values(listing_id)`. Note also: moving `equity_evidence` or `equity_revision` bumps `test_frozen_contract_versions.py` but does **not** move `contracts/modeling/v2/manifest.json` (`modeling_documents_v2_schemas.py::contract_families()` pins `modeling_v2_inputs` and `modeling_v2_results` only).

Three concrete owner decisions settle decisions 11 and 112 (Section 2.2 of the report):

- **Decision A (Receipts and review records):**
  - **A1 (Recommended):** Simplify `equity_evidence` to v2 **alongside task 12.2** (replace mandatory `PublicationReceipt` and two-person `CaptureReview` on statement facts with optional report identity and optional `published_at`, keeping retrieval timestamp and response digest on provider/market facts, so `equity_evidence` bumps once instead of twice).
  - **A2:** Keep `PublicationReceipt` and `CaptureReview` intact and drop only the `regulator` channel in task 12.2 (still bumping `equity_evidence` to v2).
- **Decision B (How anchors, share counts, house-line mapping, interim rows, multi-class prices and projected lines reach a child):**
  - **B1 (Recommended):** Freeze historical inputs (provider statements, all listed class prices and parsed `issuer_report` anchors/share counts) in `equity_evidence@2`, map house lines in the resolver/mapping adapter, keep stated absences on `assumptions`, and keep projected lines outside the bundle so scenario edits reuse the frozen historical bundle (requirement 6.3) without touching `modeling_v2_inputs`, `modeling_v2_results` or `contracts/modeling/v2/`.
  - **B2:** Keep `EvidenceBundle` for provider/market facts only and resolve versioned TOML anchor files beside the bundle, pinning their digest on `ResolvedSource` (and optionally `ResolvedProvenance`; note post-push `modeling_v2_inputs` version bump cascades to `InputSnapshotV2` / `modeling_v2_results` / `contracts/modeling/v2/` unless `EvaluationRequestV2` is decoupled).
  - **B3:** Store every input (projected lines and stated absences included) inside `EvidenceBundle` v2 (violates requirement 6.3 bundle reuse on scenario edits).
- **Decision C (Legacy v1 `issuer_fcf_yield@1` bundle-slice binding, `ANALYSIS_V1_METHODS`):**
  - **C1 (Recommended):** Retire `ANALYSIS_V1_METHODS`, `evidence_v1_snapshot.py` and `_resolve_v1` (dropping `9bc7f31`) and rebuild task 3.5 disproof condition 2 on a v2 method. Public `/modeling/v1` and all 14 adopted v1 payload documents stay byte-identical.
  - **C2:** Keep the v1 bundle-slice binding as-is.

Also still open for the owner: pushing local `main` via `bash run_this.sh`; removing the volatile backup `/tmp/opencode/storybook/private-backup/fmp_batch_c-statements-deleted-2026-12-09.tar.gz` (if still present before reboot); and the real placeholder issuer (follows the later acquisition revision).

## Working rules carried forward

- **Models (2026-12-11 update):** On 2026-12-09 the owner chose GLM-5.4 implementers and Mistral Large 4 (`vibe-oidc/mistral-large-4`) reviewers for tasks 11 and 12. On 2026-12-11 `vibe-oidc` was not available in OpenCode (only `zai-coding-plan` and `opencode` free models were listed), so by the owner's menu choice task 11 used `zai-coding-plan/glm-5.4#max` in fresh contexts for both implementers and reviewers (reported transparently in every report, `spec.json` and the slice record). At the start of the next session, check `tools.opencode.models` before dispatching reviews for task 12: use `vibe-oidc/mistral-large-4` (stating the variant) if available, otherwise confirm the reviewer fallback with the owner.
- **Node first:** `export PATH=/home/mc/.nvm/versions/node/v24.22.1/bin:$PATH` in every shell running tests or gates (Node 24.22.1 required by `tests/quality`).
- **Pytest and gates:** Cap xdist at 2 workers (`-n 2`), set `PYTHONDONTWRITEBYTECODE=1`, add `-p no:cacheprovider`, `PYTHONPATH="$PWD/services/data-api:$PWD/pipeline"`. Quality gate: `PYTHONPATH="$PWD/pipeline:$PWD" pipeline/.venv/bin/python -m qopenbb_ci.quality_cli --output <file>`. Doctest: `python3 -m doctest .kiro/specs/equity-analysis-storybook/annual-fcf-net-income-example.md`. Full portable gate: `bash pipeline/ci.sh check`. `tests/quality` is not inside `ci.sh check`; run it explicitly.
- **Proving commits and pins:** Clean-worktree scripts `artifacts/equity-analysis-storybook/controller/verify_commit2.sh` and `gate_commit.sh`. Official impact gate runs directly in the main checkout when `git status --porcelain --untracked-files=normal` is empty (`bash pipeline/ci.sh modeling-impact 50020c7 <output>`). After every commit changing modeling source, re-adopt the v1 source pin (`python3 artifacts/equity-analysis-storybook/controller/readopt.py HEAD` -> `tests/factors/test_financial_compat_cases.py` 12 passed -> commit manifest and lock). After any commit changing v2 discovery or schemas, regenerate `contracts/modeling/v2/` (`python -m qopenbb_ci.modeling_documents_v2 write --output contracts/modeling/v2`).
- **Sequential dependent steps:** Never run dependent file writes/copies in parallel. Never use `git add -A`; stage explicit paths only.
- **Standing constraints:** No SEC or EDGAR source in FCF or valuation work; synthetic inputs only; COBESY documentation (zero em/en dashes, straight quotes); size caps 400 physical lines, 300 logical units, 50 per function; keep the 14 adopted v1 payload documents byte-identical.

## Next steps for the new session

1. **Resume.** Call mmhmem `session_resume_or_handoff` (project `QOpenBB`, harness `opencode`, without `updated_working_state_md`). Read this section and [slice-3-registration-and-evidence-report.md](specs/equity-analysis-storybook/slice-3-registration-and-evidence-report.md). Confirm nothing is in progress.
2. **Owner decisions for decisions 11 and 112.** Put Decisions A, B and C from Section 2.2 of the report to the owner by menu (`question`), plus check `tools.opencode.models` for `vibe-oidc/mistral-large-4` (confirm reviewer model if still unavailable). Record the owner's answers as numbered decisions 113 onward in `design-annual-fcf.md` section 10 and `spec.json` and commit.
3. **Task 12 (approved; start after decisions 113+).**
   - **12.1:** Date the legacy v1 real-input records (`verification/financial-real-inputs/`) by provider retrieval time per `design-annual-fcf.md` section 9: SAP stays verified with the same value and trace; `apple-quote-event` becomes withheld; `aapl-historical-strict` stays withheld; 14 adopted v1 payload documents stay byte-identical.
   - **12.2:** Remove the EDGAR example and `regulator` channel from `contracts/equity_capture.py` (incorporating Decision A if A1 was chosen to avoid bumping `equity_evidence` twice!) and remove SEC fixture identifiers/locators from evidence tests (`test_equity_evidence_contracts.py`, `test_evidence_slice_resolution.py`, `test_predecessor_rows.py`). Controller moves the frozen `equity_evidence` family version and its pinned digest in `test_frozen_contract_versions.py`, re-adopts the v1 source pin, and checks whether `contracts/modeling/v2/` changes (per Section 1.3, `equity_evidence` alone does not change `contracts/modeling/v2/manifest.json`).
   - **12.3:** Add a portable-gate check proving zero SEC/EDGAR/form/accession references remain in maintained FCF and valuation code, tests and verification files (allowing events/company-filings features outside scope AND allowing decision 70's own refusal spelling list in `anchor_file.py` and its refusal tests). Close Slice 4 (breadth map, inventory, impact map, slice record).
4. **Before any push:** Re-run the official modeling impact gate from `50020c7` with an empty status, `bash pipeline/ci.sh check`, `tests/quality`, and confirm the v1 source pin is at the final modeling commit. Update `run_this.sh` comment if needed and hand `bash run_this.sh` to the owner.

---

# Handover: calculation core accepted, tasks 11 and 12 approved, 2026-12-09

**Superseded on 2026-12-11 by the handover above. Kept unchanged below as the record of that day:** its statements that tasks 11.1 to 11.3 are not started, that `issuer_bootstrap.py` has no registration yet, and that HEAD is `76818a3` no longer hold.

**Where it stands.** Tasks 4 to 10 of [tasks.md](specs/equity-analysis-storybook/tasks.md) are done: implemented, independently reviewed, verified by the controller on the tree and in a clean worktree at each commit, and committed on local `main`. The owner accepted the calculation core on 2026-12-09 (design decision 105) and decided the open items of the [acceptance record](specs/equity-analysis-storybook/acceptance-calculation-core.md) (decisions 106 to 110). At the handover the owner approved tasks 11 and 12 for one run through task 12 that stops at each slice close or at any blocker or design question, and gave decisions 111 and 112. Tasks 11 and 12 are approved and not started. Nothing is pushed: `origin/main` is 50020c7; the push is prepared in `run_this.sh` for the owner.

**Session state.** Nothing is in progress, and no subagent or background command is running. The session state is also saved in the mmhmem memory under project `QOpenBB`, harness `opencode`, task `equity-analysis-storybook-impl`: call `session_resume_or_handoff` with that identity before reading on.

Read first: the [acceptance record](specs/equity-analysis-storybook/acceptance-calculation-core.md) (the claims and what would disprove them, the evidence, the validation report, the items that wait for the owner), then [tasks.md](specs/equity-analysis-storybook/tasks.md) with its "Implementation notes", section 10 of [design-annual-fcf.md](specs/equity-analysis-storybook/design-annual-fcf.md) (owner decisions 1 to 112) and [input-mapping.md](specs/equity-analysis-storybook/input-mapping.md).

## Commits since the handover of 2026-12-08

| Commit | Content |
| --- | --- |
| 4ff84d8 | Owner decisions 94 to 101 on the reviews of tasks 7 and 9.3 |
| 075db55 | Task 7, projected years, after one remediation round |
| e29152f | Owner decisions 102 and 103 |
| 676d59c | Task 9.3, the yield's reference and the attribution fixture, with decision 97, after one remediation round |
| 149cbb7 | v1 source pin re-adopted after tasks 7 and 9.3 |
| 57cd4ac | Owner decision 104; the mapping states decisions 72, 94 and 95; plan notes |
| 6f5f808 | Task 10.1: the chain, the disproof conditions, decisions 72 and 95 |
| 668ed3f | v1 source pin re-adopted after task 10.1 |
| 3bc10c2 | Task 10.2: breadth map, quality test, spec.json, docs, the acceptance record |
| 5ce8042 | Task 10.2: the gates' numbers in the acceptance record, task 10 checked, this handover |
| 3720c93 | The owner's acceptance and decisions 105 to 110 |
| follow-up of 3720c93 | Tasks 11 and 12 approved; decisions 111 and 112; nullable year tables in the mapping; this handover for the session clear |

## Evidence at the slice close

- **Official modeling impact gate** from 50020c7 at 3bc10c2, in a clean checkout with the vendored forks: passed. 46 changed identities, 156 selectors, 302 test nodes passed, no unmapped path, consumer compatibility compatible with no findings. Report: `artifacts/equity-analysis-storybook/run-2026-12/scratch-evidence/impact-50020c7-at-3bc10c2.json`. It passed again at the final commit 5ce8042, which differs from 3bc10c2 by documentation only.
- **Full portable gate** `bash pipeline/ci.sh check` at 3bc10c2: exit 0, 5201 passed, 13 skipped, 1 deselected (the live check), in 10 minutes 42 seconds. The 13 skips are delivery checks: 11 for Windows-only behavior, one that needs a loaded Modeling image and two POSIX removal checks.
- **Storybook test files** with the task 10.1 files: 3069 passed, 2 skipped, on the tree and in a clean worktree at 6f5f808.
- **Consumer compatibility cases**: 12 passed at each pin.

## What the owner decided on 2026-12-09, and what is still open

The calculation core is accepted (decision 105). The second sentence of requirement 2.2 and the driver clauses of 3.2 await their designs (decisions 106 and 107). The three `_Requirements:` lines are corrected (108), design section 8 names the yield's six outputs (109), and the controller rulings stand (110).

At the handover, by a second menu, the owner approved tasks 11 and 12; chose nullable year tables for the chain of task 11.2 (111); deferred the committed evidence machinery to after task 11.3's report (112); chose Mistral Large 4 reviewers for tasks 11 and 12; asked for the push to be prepared in `run_this.sh`; and, told what the directory is, confirmed the deletion of `tests/providers/fixtures/fmp_batch_c/statements/` (done; see the impact gate rule below).

Still open for the owner: the push, prepared in `run_this.sh`; the committed evidence machinery after task 11.3's report (decisions 11 and 112); and the real placeholder issuer, which follows the later acquisition revision. Items 6 to 11 of section 7 of the acceptance record are notes for those tasks.

## Working rules of this run

- **Roles.** As before: the controller sequences the tasks, edits the three shared registration files, the mapping and the plan, runs the checks, marks tasks done and commits with explicit paths, never `git add -A`. Each task has a fresh implementer subagent and then a fresh reviewer subagent (`.agents/skills/kiro-review/SKILL.md`); a rejected task gets at most two remediation rounds. A reviewer's own verified suggestions may be applied verbatim by the implementer without a second review; the controller's run then covers the final state.
- **Models.** Since 2026-12-08 the controller runs in OpenCode. Fable and Opus 5.5 are not available there. For tasks 4 to 10 every implementer and reviewer was a GLM-5.4 subagent at max effort (`zai-coding-plan/glm-5.4#max`) in a fresh context, by the owner's menu choice; independence rested on that fresh context, so say so whenever those reviews are reported. For tasks 11 and 12 the owner chose on 2026-12-09: implementers on GLM-5.4 as before, reviewers on Mistral Large 4 (`vibe-oidc/mistral-large-4`, another model family, paid per token; it has the variants low, high and max, so state the variant used). If a requested model is unavailable, report the fallback rather than claiming it was used.
- **Node first.** Run `export PATH=/home/mc/.nvm/versions/node/v24.22.1/bin:$PATH` in every shell that runs a test or a gate. The shell's default is v26.13.1, and without the pinned one 21 tests in `tests/quality` fail with "TypeScript parser requires pinned Node 24.22.1 on PATH".
- **Commands.** Tests: `PYTHONPATH="$PWD/services/data-api" pipeline/.venv/bin/python -m pytest -c pipeline/pyproject.toml <files> -n 2 -q`. The configuration caps xdist at two workers, so `-n 4` is two. Set `PYTHONDONTWRITEBYTECODE=1` and add `-p no:cacheprovider` when more than one agent shares the checkout. Quality gate: `PYTHONPATH="$PWD/pipeline:$PWD" pipeline/.venv/bin/python -m qopenbb_ci.quality_cli --output <file>`. Example: `python3 -m doctest .kiro/specs/equity-analysis-storybook/annual-fcf-net-income-example.md`. Full portable gate: `bash pipeline/ci.sh check`. `tests/quality` is not part of `ci.sh check`; run it with the task's list.
- **Proving a commit.** A detached worktree of the commit, the task's test list run there with the main checkout's virtualenv and `PYTHONPATH="$PWD/services/data-api:$PWD/pipeline:$PWD"`, then the quality gate with links to the main checkout's `vendor/` and `verification/node_modules` (the ignore rules match directories, not symlinks; a link for `verification/node_modules` shows as untracked, which only the impact gate minds). Scripts: `artifacts/equity-analysis-storybook/controller/verify_commit2.sh` and `gate_commit.sh`.
- **The official impact gate.** `pipeline/ci.sh modeling-impact 50020c7 <output>` needs three things. (1) `git status --porcelain --untracked-files=normal` empty. The main checkout has been clean since the owner had `tests/providers/fixtures/fmp_batch_c/statements/` deleted on 2026-12-09, so `bash pipeline/ci.sh modeling-impact 50020c7 <output>` can run there directly: check the status first, and use a detached worktree for a dirty tree. Verified on 2026-12-09: run in the main checkout at 6b6b237, it passed (no unmapped path, 302 of 302 selected test nodes, compatibility compatible) and left the status empty; the report is `run-2026-12/scratch-evidence/impact-50020c7-at-6b6b237.json`. (2) The two forks under `vendor/` as real checkouts at their pinned revisions with their locked origin URLs: a symlink is refused with "source root must be the checkout root". Clone them locally from the existing forks with `git clone --shared --no-checkout`, restore the origin URL and check out the pinned revision, and link the workspace fork's `backend-api/backend/.venv` and `terminalpro/node_modules`, which one selected test needs. (3) `qopenbb_ci` imported from the worktree, because the tool derives the repository root from its own module path. Script: `artifacts/equity-analysis-storybook/controller/impact_official.sh`.
- **The v1 source pin.** After every commit that changes modeling source: `python3 artifacts/equity-analysis-storybook/controller/readopt.py HEAD`, then `tests/factors/test_financial_compat_cases.py` must give 12 passed, then commit `contracts/modeling/v1/manifest.json` and `contracts/consumers/financial-modeling/provider.lock.json` with explicit paths. With uncommitted modeling changes in the tree the re-adoption cannot be validated.
- **Push.** `run_this.sh` at the repository root (kept out of git by `.git/info/exclude`) holds the prepared push of local main: it fetches, refuses if `origin/main` has commits that local main lacks, and pushes main and nothing else. The owner runs `bash run_this.sh`. The deployment script that stood there before, of 2026-11-27, is kept byte for byte as `artifacts/local/run_this.previous-2026-11-27-deploy-alpha-46047645104-1.sh` (SHA-256 `6109d453de87b4891d19c464c0839e21bea621a3fd458a9604c6fd86de2f1138`). It was overwritten for a moment, because a copy and a write were issued in one parallel step, and recovered from the evidence copy `run-2026-12/scratch-evidence/rev65/tree/run_this.sh`. Run steps that depend on each other in one sequential command.
- **Reports.** One file per subagent under `artifacts/equity-analysis-storybook/run-2026-12/reports/` (start at `INDEX.md`); evidence copies under `run-2026-12/scratch-evidence/` (`t7r1`, `rev7r1`, `t93r1`, `rev93r1`, `validate1`, `t101`, `rev101`, the impact report). Both are git-ignored.
- **Standing constraints.** Unchanged: no SEC or EDGAR source in FCF or valuation work; synthetic inputs only; COBESY documentation; size caps of 400 physical lines, 300 logical units and 50 per function; registration in `service/issuer_bootstrap.py` is task 11.1, now approved and not started.

## Next steps for the new session

1. Resume. Call mmhmem `session_resume_or_handoff` with project `QOpenBB` and harness `opencode` before reading on. Then read this section and the acceptance record. Nothing is in progress and no subagent is running.
2. Task 11.1. Bind the three methods with their execution limits, rules and independent references in the v2 registry, declare the slice table plans and list the identities in v2 discovery. The valuation's five year tables and the annual FCF method's `last_actual_year` are declared nullable (decision 111): the mapping's convention 12 and its paragraph "A withheld parent output" say what that means. The controller regenerates the v2 contract bundle after the task commit and re-adopts the v1 source pin after any commit that changes modeling source.
3. Task 11.2. Chain the valuation and the yield through predecessor rows and replay a run. A withheld parent output now arrives as a null row with the parent's reason, so the chain test's assertion that the resolver refuses a year without `net_borrowing` (`parent_withheld`) changes with it. The review of task 10.1 (`run-2026-12/reports/2026-12-08T2048-review-10.1-oc-da8be367.md`, section c) holds eleven notes on the resolver. Task 11 also binds the status rule at registration and supplies the latest year to the yield, which has no staleness check.
4. Task 11.3. The report on whether committed evidence bundles can feed the methods, then the slice close: breadth map, inventory, impact map, and a slice record beside the acceptance record. Stop there. The owner then decides the committed evidence machinery (decisions 11 and 112).
5. Task 12. Task 12.1 dates the legacy v1 real-input records by provider retrieval time. Task 12.2 removes the regulator channel and the SEC fixtures from the evidence contracts; the controller moves the frozen family. Task 12.3 proves that no SEC source remains, and its zero-hit search must allow the spelling list that decision 70's own heuristic keeps in `anchor_file.py` and its refusal tests. Slice close.
6. Every task: a fresh GLM-5.4 implementer, then a fresh Mistral Large 4 reviewer; at most two remediation rounds; the controller's own evidence on the tree and in a clean worktree at the commit before the task is marked done.
7. Before any push: the official impact gate with an empty status, the full portable gate, and the v1 source pin at the final commit. Then update `run_this.sh`, which pushes whatever local main is, and hand it to the owner.

---

# Handover: equity-analysis-storybook implementation, 2026-12-08

**Superseded on 2026-12-09 by the handover above. Kept unchanged below as the record of that day:** its statements about tasks 7 and 9.3 being uncommitted and rejected, the v1 pin at 6d3bc17 and decisions 1 to 93 no longer hold.

**Where it stands.** The owner approved tasks 4 to 10 of [tasks.md](specs/equity-analysis-storybook/tasks.md) on 2026-12-07, to run in one go and stop at core acceptance (task 10.2) or at any blocker or design question. Tasks 4.1 to 6.6, 8.1, 8.2, 9.1 and 9.2 are done, independently reviewed and committed on local `main`. Tasks 7 and 9.3 are implemented, not committed, and both were REJECTED in their first independent review on 2026-12-08; each needs one remediation round. Tasks 10.1 and 10.2 have not started. Tasks 11 and 12 are not approved. Nothing is pushed: `origin/main` is 50020c7 and HEAD carries the handover commits on top of 3fa95b8.

Read first: [tasks.md](specs/equity-analysis-storybook/tasks.md) with its "Implementation notes", section 10 of [design-annual-fcf.md](specs/equity-analysis-storybook/design-annual-fcf.md) (owner decisions 1 to 93) and [input-mapping.md](specs/equity-analysis-storybook/input-mapping.md), the accepted interface with the frozen validation status.

## Working rules of this run

- **Roles.** The controller (parent session) sequences tasks, edits the three shared registration files, re-runs the checks, marks tasks done and commits with explicit paths, never `git add -A`. Each task has a fresh implementer subagent, then a fresh reviewer subagent following `.agents/skills/kiro-review/SKILL.md`. A rejected task gets at most two remediation rounds; a third rejection goes to a debug subagent.
- **Models.** The owner chose Fable subagents for implementation and review. The Fable quota ran out on 2026-12-08 and resets on 2026-12-14 at 18:00 Europe/Berlin. The session then switched to Opus 5.5 and the two running reviews were restarted on Opus. Per `.kiro/steering/delegation.md` this fallback is reported, not hidden: the reviews of tasks 7 and 9.3 are Opus reviews.
- **Owner questions** go to the owner as a menu (AskUserQuestion), each standing on its own, with a recommended option. Answers are written into section 10 of the design as numbered decisions and committed.
- **Commits** stay local; the owner pushes. After every commit that changes modeling source, re-adopt the v1 source pin: `python3 artifacts/equity-analysis-storybook/controller/readopt.py HEAD`, then `tests/factors/test_financial_compat_cases.py` must give 12 passed, then commit `contracts/modeling/v1/manifest.json` and `contracts/consumers/financial-modeling/provider.lock.json`. Last re-adopted at 6d3bc17.
- **Registration.** Every new module or test file is added by the controller to `pipeline/qopenbb_ci/runtime_inputs.py`, `.kiro/modeling-impact.toml` and `tests/quality/test_storybook_inventory.py`. Until then the delivery image tests fail with "Extra items" naming the file.
- **Worker brief.** `artifacts/equity-analysis-storybook/controller/worker-common-2026-12.md` holds the binding rules, commands and frozen interface given to every worker. Every subagent's brief and final reports are collected in `artifacts/equity-analysis-storybook/run-2026-12/reports/` (start at `INDEX.md`); the reviewers' oracles, probes and mutation logs are copied to `run-2026-12/scratch-evidence/`. Both are git-ignored; the full transcripts stay under `~/.claude/projects/`.
- **Commands.** Tests: `PYTHONPATH="$PWD/services/data-api" pipeline/.venv/bin/python -m pytest -c pipeline/pyproject.toml <files> -n 4 -q`. Size and quality gate, from the repository root: `pipeline/.venv/bin/python -m qopenbb_ci.quality_cli --output <file>`. Example: `python3 -m doctest .kiro/specs/equity-analysis-storybook/annual-fcf-net-income-example.md`. Node for the full gate: `export PATH=/home/mc/.nvm/versions/node/v24.22.1/bin:$PATH`.
- **Standing constraints.** No SEC or EDGAR source anywhere in FCF or valuation work. FCF is calculated, never taken from a provider. SAP and Apple are placeholders. COBESY documentation style. Size caps of 400 physical lines, 300 logical units per file and 50 per function. Leave the untracked `tests/providers/fixtures/fmp_batch_c/statements/` alone. Do not register methods in `service/issuer_bootstrap.py` (task 11). The official impact gate must run in a clean checkout with vendored forks before any push.

## What is built

| Task | Content | Commit |
|---|---|---|
| 4.1 to 4.3 | Module registration, capture labels, example tables and input mapping | 4ad0b80, a954aea, d02db8f |
| 5.1 to 5.4 | Annual FCF from house lines, one report per year, adjustments, independent reference | 643e984 to 8a78831 |
| 6.1 to 6.6 | Anchor file, line checks, operating cash flow comparison, validation status, interim ties, reference of the checks | 62ed6cb to c57c57d |
| Decision 87 | A year is validated only with both tie codes stated and tied | b8ac8bd |
| 8.1, 8.2 | Valuation of five projected years and terminal value, its reference | 1ac1423, fda72e9 |
| 9.1, 9.2 | Equity market value; the yield with every withholding reason | b3168a6, 46dd03a |

The example reproduces: FCF 40, 59 and 54 with status 1 in each actual year; year two without the acquisition note gives residual 12, code 2 and FCF 47; valuation 939.92; market value 760; parent share 0.95, parent FCF 51.3 and yield 6.75 percent.

## Uncommitted work in the tree

**Task 7, projected years.** New `models/issuer/annual_fcf_projection.py`, wiring in `annual_fcf.py`. In the reference, the report order moved to new `verification/issuer/annual_fcf_report_reference.py`, and the projection rules are restated in new `annual_fcf_projection_reference.py`. Two new test files `tests/factors/test_annual_fcf_projected_years_*.py`. Owner decisions 90 to 93 are built in. Implementer result: projected FCF 55, 58, 61, 63, 68 verifies; 2,054 tests passed; size gate clean. Registered. Review verdict below.

**Task 9.3, yield reference.** `verification/issuer/equity_fcf_yield_reference.py` (was a placeholder), new `equity_fcf_yield_market_reference.py`, new `tests/factors/test_equity_fcf_yield_independent_recalculation.py` with the two-date attribution fixture. Implementer result: 321 tests; 5,400 perturbed snapshots with no disagreement. Registered. Review verdict below.

**Follow-up to 9.2, found by the 9.3 reference.** `models/issuer/equity_fcf_yield_numerator.py` brought figures to single units at 28 digits, so a parent share of -1E-29 was stated with a yield and no "outside 0 to 1" reason. Fixed with an exact shift, plus seven tests in `test_equity_fcf_yield_and_every_withholding_reason.py`. The 9.3 review confirmed the fix and its seven tests.

**Shared files** `pipeline/qopenbb_ci/runtime_inputs.py`, `.kiro/modeling-impact.toml` and `tests/quality/test_storybook_inventory.py` carry the registration lines of both tasks. Commit each line with the task it registers.

## Review verdicts of 2026-12-08 (Opus 5.5 reviewers)

Both reports, with exact test bodies, are in `artifacts/equity-analysis-storybook/run-2026-12/reports/2026-12-08T1610-review-7-adceb9cfe3c219875.md` and `artifacts/equity-analysis-storybook/run-2026-12/reports/2026-12-08T1610-review-9.3-a536d26b7c714dd14.md`; their evidence is in `run-2026-12/scratch-evidence/rev7o/` and `rev93o/`. The Fable reviews before them stopped at the quota limit without a verdict.

**Task 7: REJECTED, figures right, two untested reference rules.**
- Confirmed: every intermediate figure of the five projected years matches the example; each year verifies; status and report checks of a projected year are null with the mapping's reason; actual years identical to HEAD over 1,506 runs; the move of the report order is pure; 6,000 perturbed snapshots with no unverified shown output and no exception; about 70 rule probes as specified; the controller rulings contradict neither design nor mapping.
- Remediation: add the reviewer's two tests to `test_annual_fcf_projected_years_independent_recalculation.py`: a house-default owner or statement that names an author withholds the year; with every line supplied, a set under another identity has no reference figure. Each fails on its mutant and passes on the tree.
- Owner questions: (1) a supplier who moves the effective date before the last year end and drops the last-actual-year rows bypasses the start check; recommended: the chain (10.1 or 11.2) checks that the five years share one set effective on the valuation date. (2) Last-actual-year rows of another listing start year one today; recommended: extend decision 53 to them in 10.1. (3) The account set is compared by total only; recommended: accept as the documented limitation.

**Task 9.3: REJECTED, reference sound, attribution wrong in one case, five reference gaps.**
- Confirmed: the reference imports nothing from the method; method, reference and a third recalculation agree on 26,750 variants (figures, shown or withheld, phrase sets), no exception; none of 72 method mutants leaves a wrong output verified; the numerator fix is correct and its seven tests truthful; the three attribution fixtures are right by hand.
- Remediation: (1) `attribute()` in the test file calls a change "numerator" when the earlier parent FCF is zero although the price also moved, and it attributes an unverified yield; apply the reviewer's edit and its two tests. (2) Add the five kill tests for surviving reference mutants (price row of another day, a report stating two publication dates, two counts of an unnamed class, more than 38 decimal places, provider unit check). (3) Small fixes: the "thousand-trillionths" comment, `D("1E-37")` in the 38-digit test.
- Owner questions: (1) dotted share-class names collide in `conversion_ratio.a.b.c`; recommended: forbid a dot in a class name. (2) the attribution stays in tests for the first delivery; recommended: keep it there. (3) record the exact share-count note format in `input-mapping.md`; recommended: record it. (4) a price row of another day for a class without a count gives "market value missing"; recommended: keep. (5) two periods ending on the latest date say only "year not validated"; recommended: leave it.

**For task 10.1, from both reviews:** run the three actual years, the five projected years, the valuation and the yield in order through `evaluate_run` and saved runs. Year one's `last_actual_year` table gets FY2025's verified `validation_status` and `closing_operating_working_capital` through `PredecessorResolver`, years two to five an empty table. Assert that the projected set's effective date equals FY2025's period end and the valuation date. Check the listing of `last_actual_year` rows and of the valuation's tables (decision 72). Give the yield's `annual_fcf` table only FY2025's `fcf`, `net_income`, `net_income_nci` and `validation_status` as `house_verified` predecessor rows of the listing, from an anchored year with both codes stated (decision 87); share counts from the parser's rows labelled `issuer_report` with set version `share-classes.annual.<end>`; the price labelled `provider_api` on the cutoff date. Bind `equity_fcf_yield_reference()` and the status rule. Assert that rows of another listing or issuer leave no reference figure and that swapping only identifiers changes nothing across all three methods. Year one's trace does not cite its predecessor rows, so its `published_at` does not reflect the last actual year: add one assertion.

## Next steps, in order

1. Put the eight owner questions above to the owner by menu and record the answers as decisions 94 onward. Send tasks 7 and 9.3 to remediation round 1 with the reviewers' exact tests and edits (the implementer briefs and reports are in the reports folder; a fresh implementer needs the task's brief plus the review). Then a fresh targeted review each; at most two remediation rounds. On approval: re-run the task's tests, the gate and the doctest, mark the task `[x]`, commit with explicit paths, 9.3 together with the numerator follow-up and each task with its registration lines. Re-adopt the v1 source pin once after both commits. The owner chose Fable for subagents; the Fable quota is back on 2026-12-14 at 18:00 Europe/Berlin, so confirm with the owner which model to use before that.
2. Task 10.1: run the example through all three methods in order and test the disproof conditions. Carry forward: the valuation must withhold rows of another listing (decision 72); bind the status rule as `Rule(STATUS_RULE.rule_id, RULE_INPUTS, RULE_OUTPUTS, status_outcome)` in the lifecycle tests; check the listing of predecessor rows; the provider test varies the issuer's own provider row; use the reviewers' 10.1 handoff notes.
3. Task 10.2: name every 6.x, 7, 8.x and 9.x test in `.kiro/breadth.toml` (none is named yet), update the inventory, run `bash pipeline/ci.sh check`.
4. Stop for the owner's acceptance of the calculation core. Present the controller rulings and the deferred items below.

## Controller rulings to put to the owner at the stop

- Decision 79 (anchors labelled `issuer_report`) covers every anchors row.
- A figure without a comparison leaves the line code null.
- Report type travels on cited rows.
- The status is null when its trace would cite more rows than the limit.
- A rounding unit with a value above 1 at the anchors' scale is accepted.
- An excess-cash note that is too long withholds the note only.
- A cumulative interim chain may name its own latest report as the total.
- A provider row's label is not restricted.
- The yield outputs are named `parent_share`, `parent_fcf`, `equity_fcf_yield`; reasons, period and denominator date travel in the yield's reason and the outputs' contexts, so design section 8 should say so.
- The status validates only as value 1 with unit `code` at scale 0.
- Reading faults without a design phrase are passed through verbatim.
- Other periods in the yield's table are passed over without notice.
- The price of a class without a statement or share count is compared under decision 88.
- A band too wide to state beside a statable unit still states a code.
- A line code can be stated, and the year validated, while the line residual cannot be stated.
- Task 7: a missing net borrowing keeps FCF and the valuation withholds; a faulty projected year withholds only itself; a sixth year is calculated; the account-set check compares totals only.
- Task 6.6: the closing of 20 reference mutants rests on the reviewer's own check of each added case.

**Deferred to the real placeholder case:** decision 48 (a year read from a later report's comparative columns), decision 78 (cash interest inside operating activities), and the names of named items.

**Notes for task 11 (not approved):** bind the status rule at registration and test that every declared rule is bound. Task 11 must supply the latest year to the yield, which has no staleness check.

---

# Earlier handover: storybook run stopped 2026-12-06, kept unchanged

**December 6 correction after the stop.** Start issuer valuation work at [annual FCF requirements](specs/equity-analysis-storybook/requirements.md#4-model-annual-fcf-and-interpret-yield). The owner specified three completed fiscal years, five forecast years and terminal value. The [runnable example](specs/equity-analysis-storybook/annual-fcf-example.md) illustrates one existing house formula for review. The earlier options and approvals below record the stopped run.

## State after the owner's correction (read 2026-12-06)

The owner rewrote the requirements. None of the corrections is committed yet.

**What the corrected spec says**

- **Horizon.** The last three completed fiscal years, five annual forecast years, then terminal value at the end of forecast year five. This replaces five historical and three forecast years.
- **Requirement 4, annual FCF.** For each historical year the storybook shows the starting earnings line, the signed adjustments and the calculated annual FCF. Forecast FCF comes from projected statements and named assumptions. The same statement inputs under another issuer identifier must give the same FCF. An independent calculation from the source lines verifies the adjustments and the total. A missing market value still leaves the verified period FCF visible.
- **Yield.** An equity yield needs cash flow attributable to equity and the issuer's equity market value; a firm yield needs enterprise value. If only firm cash flow is available, the equity yield is withheld.
- **Terminal value (4.6).** Firm cash flows are discounted at WACC, equity cash flows at the cost of equity. The calculation is validated first on supplied statement lines and explicit assumptions.
- **Evidence.** The acquisition layer names the source of each supplied statement line. For a DAX issuer the reporting-period evidence is the issuer's own report. No SEC filing dates a figure.
- **Issuers.** SAP and Apple are placeholders and examples. The retained SAP and Apple journeys document the behavior of the installed v1 factor only. The method must run on supplied inputs for any supported issuer.
- **Provider figures.** A provider-supplied cash flow or model figure is checked against the annual and quarterly report figures. It is never the result.
- **Installed v1 factor.** `issuer_fcf_yield@1` (operating cash flow less capex) is now the legacy factor with its own method identity and acceptance history. [Factor requirement 3](specs/factor-signals/requirements.md#3-company-free-cash-flow-yield) is reopened with the same pending item.

**What is open**

- `specs/equity-analysis-storybook/spec.json` and `specs/factor-signals/spec.json` are at phase `requirements-generated`, with no approval and `ready_for_implementation: false`. Both carry `fcf_method_review` with the method confirmed (see step 1 below) and the design and task plan still to be regenerated.
- The [worked example](specs/equity-analysis-storybook/annual-fcf-example.md) is marked "under review". It uses FCFF = EBIT × (1 − tax rate) + D&A − increase in operating working capital − capex, with example values for the forecast drivers, year-end discounting and a zero-growth terminal value. Its doctest passes (`python3 -m doctest .kiro/specs/equity-analysis-storybook/annual-fcf-example.md`, exit 0, 2026-12-06).
- `design.md` and `tasks.md` of the storybook are marked "Reopened December 6" and record the earlier plan. There is no corrected design and no corrected task list yet. Tasks 4.1 to 10.6 of the old list rest on the receipt and reported-cash-flow method and must not be implemented.

**Next steps, in order**

1. Done 2026-12-06: the owner confirmed the method as **net income, indirect** (net income, plus depreciation, amortization and other non-cash items, less the increase in operating working capital, less capital spending). It is recorded in both requirement notes and both `spec.json` files. Still open as design decisions: the operating working capital definition, the capex source, net borrowing, and the bridge to firm cash flow for the WACC valuation.
2. Regenerate the design for requirement 4 and its dependants, have it reviewed, and get the owner's approval. In progress: a draft is being written to `specs/equity-analysis-storybook/design-annual-fcf.md` with a runnable example in `annual-fcf-net-income-example.md`. It is a draft for owner review and replaces nothing until approved.
3. Regenerate the task plan from that design and get the owner's approval. Only then implement.
4. Decide what happens to the committed slice 3 (evidence bundles, receipts, predecessor rows, the v1 yield from a bundle slice) and to the uncommitted leftovers of tasks 4.1 and 4.2 listed below.

**Owner decisions on the design, 2026-12-06 (by menu, in conversation)**

1. Validation: a year is "validated" only when anchor figures from the issuer's own annual, half-year and quarterly reports are supplied, each with report and page, and the calculation ties to them. Otherwise it is "calculated, not validated". No receipts, hashes or review records.
2. Dates: fiscal period and report type. Provider date fields are display only. Historical point-in-time yields stay withheld unless the publication date of the issuer's own report is supplied.
3. Working capital: the balance-sheet change of the operating accounts, with non-cash movements named in the report entering FCF as adjustments.
4. Capex: PP&E and intangible assets including capitalized development. Business acquisitions are shown, not deducted.
5. Leases: the lease principal paid is deducted for IFRS 16 issuers.
6. Add-backs: depreciation and amortization, stock compensation, deferred taxes, impairments, and other non-cash items only when named in the report. A provider lump figure never enters.
7. Noncontrolling interests: calculate on consolidated figures; deduct their share for the yield and their value in the valuation.
8. The yield uses FCF before net borrowing. The valuation uses FCF plus net borrowing at the cost of equity, with perpetual growth and the leverage policy as explicit inputs.
9. A year that does not tie keeps its FCF and residual visible; its yield is withheld.
10. Forecast years run through the same calculation on supplied projected lines and start only from a validated year. The driver model comes with the requirement 3 design.
11. The uncommitted leftovers of stopped tasks 4.1 and 4.2 were deleted on 2026-12-06. The committed evidence and receipt code is decided after the calculation core is accepted.
12. Five leftovers of the old method were corrected in `requirements.md` and `spec.json` for the owner's review (three actual years in 3.1; the net-income example linked in 4.6; acceptance issuers marked superseded; "report and its publication date" in 1.3; "supplied" in First-delivery item 4).

Further owner decisions the same day (13 to 24) are recorded in section 10 of the design draft: current tax expense stays in FCF; a year is validated by annual anchors only; finance-lease principal is deducted under US GAAP too; a loss year withholds the yield; anchors are one file per issuer and fiscal year in the repository, stating the rounding unit; FCF after stock-compensation cost is shown beside FCF; the valuation is dated at the last fiscal year end with no roll-forward; acceptance is first on supplied tables, then on one real placeholder issuer.

25. **No SEC source anywhere in FCF work, for any issuer.** Owner: "you don't need sec filings for fcf, you have income statements." This covers US issuers too. The legacy v1 records of both SAP and Apple under `verification/financial-real-inputs/` lose their SEC dating and references: rows are dated by the time the provider response was retrieved. Where that changes a legacy v1 outcome, the expected record and its tests change with it. The 14 adopted v1 payload documents do not mention these cases and stay byte-identical. This is a planned task, not yet done. The same applies to the SEC fixtures in `contracts/equity_capture.py` and `tests/factors/test_equity_evidence_contracts.py`.

Decisions 26 to 33 (after the final review) are in section 10 of the design: yield and valuation use FCF before stock-compensation cost; market value is closing price times shares outstanding with the share count anchored from the issuer's report; capex is gross; required and optional lines; excess cash and preferred equity as explicit valuation inputs; FCF starts from profit from continuing operations; a noncontrolling proportion outside 0 to 100% withholds the yield.

Decided at the end of the session and written into the design on 2026-12-07:

34. The no-SEC rule covers FCF and valuation work only. The events and company-filings document features stay as they are.
35. When several reports show a fiscal year and no publication dates are supplied, the report with the later period end is the latest; an annual report ranks after an interim report with the same period end. The other version stays visible as the prior version.
36. The valuation treats each forecast year's equity cash flow as paid out in full.

Decided by menu on 2026-12-07 and written into the design the same day:

37. Cash-settled stock compensation: the expense is added back and the cash paid to settle awards is deducted in the year paid, both only when the report names them.
38. Share classes: each listed class at its own closing price; an unlisted class needs a supplied conversion ratio to a listed class, and without it the yield is withheld with that reason.

**State on 2026-12-07**

- The design draft carries decisions 1 to 38 and has no open design item. The example doctest passes (`python3 -m doctest .kiro/specs/equity-analysis-storybook/annual-fcf-net-income-example.md`, exit 0, 2026-12-07).
- Two points of decision 37 are this design's reading and need the owner's eye: the settlement cash is deducted before derived operating cash flow, and FCF after stock-compensation cost deducts the equity-settled expense only. The example has no cash-settled case yet.
- The changes of 2026-12-07 were not independently reviewed.
- **The owner approved the requirements and the design in conversation on 2026-12-07** and asked for the task plan. The storybook `spec.json` records both approvals at phase `design-generated`.
- **The task plan is regenerated and awaits the owner's approval.** [tasks.md](specs/equity-analysis-storybook/tasks.md) keeps the completed tasks 1 to 3 and adds tasks 4 to 12: foundation and input mapping (4), annual FCF (5), report checks (6), projected years (7), valuation (8), yield (9), acceptance of the calculation core (10), registration on the v2 path (11) and SEC removal (12). The plan of 2026-11-30 is archived as `tasks-2026-11-30.md` and must not be implemented.
- Three independent task-graph reviews each returned "needs fixes"; none asked for a return to design. All findings are applied, and the third round of fixes was not re-reviewed. The owner chose to review the plan in this state.
- Two lines of the design were corrected with the plan: the annual FCF outputs in section 8, and the discovery wording of build step 6.
- Expected from task 4.2: the frozen v2 rows have no honest capture label for projected lines or anchors and no carrier for an optional line stated absent. If the mapping cannot be made without changing a frozen contract family, the task stops for a design erratum.
- Next: the owner approves the task plan and names the implementer model. The earlier authorization of Claude Opus subagents belonged to the stopped run. No code before that.

**Where the session of 2026-12-06 ended (superseded by the state above where they differ)**

- The design draft `specs/equity-analysis-storybook/design-annual-fcf.md` (220 lines) states decisions 1 to 33 and the corrections of two independent reviews. Its example `annual-fcf-net-income-example.md` passes `python3 -m doctest` (64 examples). The last corrections were not re-reviewed.
- **The owner has not approved the design.** Asked for approval, the owner ended the session. Do not generate the task plan or write code until the owner approves it.
- Still open in the design: cash-settled stock compensation; share-class pricing when an issuer has more than one class.
- The requirements wording was aligned with the decisions in `requirements.md`, `factor-signals/requirements.md` and both `spec.json` files, for the owner's review. Both specs remain at `requirements-generated` with no approvals.
- Nothing of this session after ace8a1e is committed: the owner's spec corrections, the wording alignment, the design draft, the example and this handover are all in the working tree.

Next session: add decisions 34 to 36 to the design, ask the owner for approval of the requirements and the design, then generate and review the task plan. The build order in section 11 of the design starts with the annual FCF calculation on supplied tables. It then needs the owner's approval, after which the task plan is generated and approved before any code.

The sections below record the stopped run. Where they conflict with this section, this section holds.

The owner stopped this run. Do not resume implementation from the task list. Read the section "Why the run stopped" first.

## Why the run stopped

The owner's method: free cash flow is calculated from the income statement. It is not a provider figure, and no SEC filing is used for a DAX issuer such as SAP.DE.

The repository does something else:

- `services/data-api/qopenbb_data/modeling/models/factors/fcf_yield.py` (added 2026-11-25, commit 2ca437d) takes two input tables, `cash_flows` and `market_value`, and computes `100 × (operating cash flow − capex spending) / equity market value`. Operating cash flow and capex are read as given lines from the provider's cash-flow statement.
- No modeling model or service code reads an income statement line.
- The retained SAP.DE case (`verification/financial-real-inputs/README.md`, commit ea3f324, 2026-11-26) dates SAP's FY2025 figures by the acceptance time of an SEC Form 20-F on EDGAR.
- Requirement 4.1 of `.kiro/specs/equity-analysis-storybook/requirements.md` says "derive operating cash flow and capex from eligible cash-flow lines". Requirement 4.4 fixes the SAP case at reported CFO EUR 9,156m, capex EUR 739m and 3.7855431%. The design's Evidence section says only a publication receipt dates a figure.

This run implemented that spec text for two days without checking it against the owner's method. The owner regards the result as wrong at the root and as spaghetti. The owner has not yet written down the method in detail. Do not reconstruct it by guesswork: an earlier attempt in this session (capex from the fixed-asset movement) was a guess and was rejected.

## What must happen before any further code

1. Obtain the owner's FCF method in the owner's words: the starting income-statement line and each adjustment.
2. Compare it with requirement 4, the design sections "Evidence" and "Installed v1 methods inside an analysis", and `fcf_yield.py`.
3. Agree with the owner what to keep. Three options were put to the owner and none was chosen:
   - drop the run and return to 50020c7;
   - keep tasks 1 and 2 (the v2 execution path beside v1) and remove or redo slice 3 and the evidence contracts;
   - keep everything and amend the spec.
4. Remove SEC and EDGAR sources for DAX issuers wherever they appear (list below).

## State of the repository

- Branch `main`. Nothing from this run is pushed. `origin/main` is 50020c7.
- HEAD is ace8a1e, "Prove the three disproof conditions of the v2 path and close slice 1". Tasks 1.1 to 3.5 of the storybook spec are committed locally, each reviewed. `pipeline/ci.sh check` passed at that tree (2774 passed, 13 skipped).
- The v1 source pin in `contracts/modeling/v1/manifest.json` is ad75be1. The 14 v1 payload documents are unchanged since 50020c7.

Uncommitted files, left by two tasks stopped mid-way (4.1 and 4.2). Deleted on 2026-12-06 by owner decision 11; the list is kept as a record:

- `services/data-api/qopenbb_data/modeling/service/reviewed_evidence.py` (evidence loader, incomplete)
- `tests/factors/test_reviewed_evidence_loading.py`
- `tests/factors/test_provider_recording_harness.py`
- `tests/factors/fixtures/recording_stub.py`
- `verification/issuer-evidence/recording_policy.py`
- `verification/issuer-evidence/record_provider_responses.py`
- `verification/issuer-evidence/recording-harness-acceptance.md` (draft; reviewer section empty)
- one appended row in `.kiro/modeling-impact.toml`
- `artifacts/equity-analysis-storybook/controller/fetch-edgar.sh` (git-ignored, unused; delete)

`tests/providers/fixtures/fmp_batch_c/statements/` is untracked, predates this run and belongs to another spec. Leave it.

## Where SEC filings are used for SAP.DE

- `verification/financial-real-inputs/README.md` and `sap-de-live-request.json` (origin, 2026-11-26)
- `services/data-api/qopenbb_data/modeling/contracts/equity_capture.py` (commit aa129e8, this run: the 20-F as an example form)
- `tests/factors/test_equity_evidence_contracts.py` and `tests/factors/test_evidence_slice_resolution.py` (this run: a 20-F receipt as SAP fixture data)
- Requirement 4.4 and the design's Evidence section, by reference to the retained case

No evidence record was created on disk. No provider API call was made in this run. Two requests went to sec.gov on 2026-12-06 for filing index pages; both returned HTTP 403 and the responses were deleted.

## Decisions the owner made during the run

They are recorded in the spec and may fall away with the re-specification:

- Size waiver renewed to 2026-12-29. Commit locally, never push. Move the v1 source pin after each task.
- Tie results as a decimal code (0 pass, 1 within rounding, 2 fail).
- The yield reads the reviewed filing line first, the provider figure as fallback.
- `.kiro/modeling-impact.toml` is acceptance metadata outside the size caps.

## Tools and records of the run

- `artifacts/equity-analysis-storybook/controller/worker-context.md`: brief given to every worker.
- `artifacts/equity-analysis-storybook/controller/readopt2.sh`: moves the v1 source pin after a task commit.
- `artifacts/equity-analysis-storybook/task-*/`: logs and review evidence per task.
- `.kiro/specs/equity-analysis-storybook/tasks-2026-11-30.md`, section "Implementation Notes": handoffs between tasks. They assume the reported-cash-flow method.
- Docker: the Dagger engine container `qopenbb-dagger-engine-events-mtu` was started for one image build and stopped again. The CLI removed a `dagger-engine-v0.21.12` container and its cache during a failed first attempt.

---

# Earlier handover, kept unchanged (updated 2026-11-26)

The text below is the previous content of this file. It covers the other specifications and predates the run above.


Updated 2026-11-26. Research Stories completed all 17 tasks. The local Ubuntu candidate at Workspace revision `eeb11a2` passed the catalog, dated financial evidence, outage recovery, fresh login and export journeys. The previous public modeling release remains the rollback image set. [Candidate and rollback identities](../artifacts/reviewed/research-stories/packaged-acceptance.md) · [Accepted tasks](specs/research-stories/tasks.md)

The November 13 DBC/XLK price-return spread was +11.28225 percentage points. Both DFII10 endpoints were withheld at the historical cutoff. The original runs and chart settings survived a controlled source revision. [Selection evidence](../artifacts/reviewed/research-stories/story-selection.json) · [Reopen and export evidence](../artifacts/reviewed/research-stories/story-persistence.json)

The later DCF drill-down depends on Batch C design, task approval and verified provider DCF, custom DCF and as-reported statement inputs. [FMP expansion plan](specs/market-data-integrations/fmp-expansion-plan.md)

Work in `~/Source/QOpenBB` on Ubuntu with Bash and native Docker. Pull and push directly on `main` and tag releases. [Maintainer workflow](steering/delivery-workflow.md#maintainer-git-workflow)

## Published modeling baseline

The public prerelease **modeling-v0.1.0** points to product revision `5407b3f`. Verification used harness revision `3baf1aa`, and `b392422` records task closure. QOpenBB packages its existing analytics code as a private modeling service alongside Workspace and the data API. Use the three immutable image references in the release manifest to reproduce the deployment. [Release and manifest](https://github.com/norandom/QOpenBB/releases/tag/modeling-v0.1.0) · [Deployment instructions](../docs/modeling-deployment.md)

On the published images, SAP.DE displayed **3.78554%** for the verified observation. The historical AAPL case withheld the yield. Workspace reopened the saved run after container recreation without recalculating it, and the Apple provider profile remained available with modeling stopped. The published-image journey passed on a disposable Ubuntu host. **Owner-server deployment and acceptance remain open.** [Reviewed release evidence](../artifacts/reviewed/factor-signals/workspace-modeling-release.md) · [Financial-modeling tasks](specs/financial-modeling/tasks.md) · [Factor tasks](specs/factor-signals/tasks.md)

## Earlier work and checkout history

- **Ubuntu Company Research live acceptance, 2026-11-25.** The canonical Playwright journey passed both phases on the digest-pinned Batch B release at root `91a2ee5`. All required captures matched (45 initial, 9 after container recreation). Coverage includes displayed financial observations, selection changes, peer failure and recovery, export/import and retained state. The owner waived the FMP ceiling; upstream send totals were not measured. The disposable Compose resources were stopped. [Roadmap](steering/roadmap.md)
- **Historical Windows checkout:** `D:/BuildArtifacts/QOpenBB/fmp-expansion-b/root`, branch `work/fmp-expansion-b`, pushed as `HEAD:main`. The checkout at `D:/Source/QOpenBB` is behind `main` and holds unrelated uncommitted work; do not overwrite it.
- **Product direction from discovery (owner, 2026-11-18):**
  - regime-based macro and cross-asset stories, shipped as dashboards with changeable inputs
  - finance shown step by step, so it makes sense to quants and portfolio managers
  - simple, transparent factors only: FCF yield, momentum, volatility, sector rotation, FRED macro factors, carry and credit stress
  - the proprietary factor-timing work in `../facdrone` stays out of this repository: do not read, copy or summarise it
- **Parked work, saved before the system switch of 2026-11-25 (not merged, not reviewed):**
  - `backup/source-checkout-2026-11-25` holds the uncommitted state of the old `D:/Source/QOpenBB` checkout, on base `d8a2d28`. Its only work missing from `main` is the unfinished renderer binding of October: `pipeline/qopenbb_ci/catalog_renderers.py`, `tests/contracts/test_renderers.py` and the `--bind-renderers` option in `catalog_cli.py`. It binds three widgets only and predates Company Research and FMP Batches A and B. Owner decision: leave it parked. Reviving it belongs to the `openbb-self-service` spec.
  - `backup/company-research-worktree-2026-11-25` holds older document and spec versions from the Company Research worktree, on base `3b47ead`. `main` supersedes them.
  - Do not merge either branch as is: most files are older copies of files that `main` has since advanced.
- **Not in Git:** the private harness and raw provider evidence under `D:/BuildArtifacts/QOpenBB/cross-asset-inputs`, and the provider keys in `.env`. Copy them by hand to keep them.
- **Recorded provider usage at the historical checkpoint:** 60 FMP and 16 FRED requests, with no guard denial.

## Earlier cross-asset and macro input verification

- All seven tasks of [the plan](specs/market-data-integrations/cross-asset-input-tasks.md) are accepted on 2026-11-18. No image was built or published.
- Result: [record](../docs/reference/cross-asset-inputs.json) for six ETFs and eight FRED series; [checkpoint](../docs/provider-coverage.md#cross-asset-and-macro-inputs-checkpoint-2026-11-18).
- Owner decisions: FRED data are public; every story chart names its source in the headline; QOpenBB is an academic MIT-licensed project that ships no provider data.
- Private harness and raw evidence: `D:/BuildArtifacts/QOpenBB/cross-asset-inputs`. A rerun needs a new reviewed acceptance.
- Limits the modeling slice must handle:
  - **Fund prices exclude dividends.** Returns built on them are price returns, so a comparison with SPY understates the dividend payers.
  - **Fund history was requested for two windows only:** 2007 to 2011 and August to November 2026. The start of each fund's history and the years between are not probed.
  - **Energy series have missing days:** Henry Hub about 1,400 across the 2000s, WTI 122 in 2003.
  - **STLFSI4 and NFCI are weekly;** the other six series are daily.
  - **Credit stress rests on those two indexes.** The requirements still exclude the ICE BofA and Moody's spread series, and FRED serves only three years of the ICE series.
- Open contract gaps: the test does not require a rights label or tie the display status to it; WTI has role `oil-spot` but type `unknown`; the mirrored summary shows 74 rows per fund beside a 2007 earliest date, because it counts the recent window only.

## FMP Batch B publication

- Release: [alpha-44340458084-1](https://github.com/norandom/QOpenBB/releases/tag/alpha-44340458084-1); [CI run 44340458084](https://github.com/norandom/QOpenBB/actions/runs/44340458084), attempt 1. Both jobs passed.
- Released source: root `9dfd5853f42c3b63c2da561cf3ac737c7f26b9ea`; API `5583c958d35282cb59037aae8218cec31d540697`; Workspace `ba03ec72299e1f75d9365bcb8e17925ca1149d58`. Both forks are on GitHub as `qopenbb/fmp-expansion-b`. The later 5.4/5.5 acceptance metadata commits are not the build source.
- Images: Workspace config `sha256:f7346021e3f4883361ae4b170c526d2341c3e5e3cc2035619403c4396e7e889f`, data API config `sha256:3db18506631972b3a3a176f45069cdac6574af7c35543e261ce7153b58ed25e4`. `latest` matches both.
- Verification:
  - three anonymous assets and six anonymous pulls
  - CI provenance equal to the released Git bytes
  - a network-none API check passing 20 synthetic Batch B cases with zero sends
  - an isolated internal-network pair passing health, config, login, wrong-password, state and log checks
- Not verified: Windows host loopback and CI-image browser acceptance. No owner-server deployment is claimed.
- Local acceptance: eight API operations and five representative widgets, at cumulative 42 FMP requests, zero other providers and zero denials. Split history and the dividend and split calendars have API acceptance only.
- A production repair of the document query controls (Workspace `ba03ec7`) shipped with this release.
- [Publication review](../artifacts/reviewed/fmp-expansion-b/5.5-review.md), [release checks](../artifacts/reviewed/fmp-expansion-b/5.4-review.md) and [provider coverage](../docs/provider-coverage.md#batch-b-events-and-documents-checkpoint-2026-11-18).
- Owner direction recorded at publication, since refined by discovery (see "Where to resume"); still not specified or approved:
  - ship curated dashboards as product Apps, starting with an Events & Documents App
  - then Batch C (provider DCF, custom DCF, as-reported statements) with a DCF drill-down App that uses a gated, step-by-step validation flow, aligned with the financial-modeling spec
  - bring the analyst Apps to a professional-terminal standard, reusing the existing widgets and chart library to support hypotheses beyond tables
  - start with `kiro-discovery`.

## FMP expansion status

Batches A and B are complete and published. Batch C implementation is underway.

- **Batch A.** 26/26 tasks accepted. Published in alpha-44132016951-1 from root `32d1140590eac95cd3f4af890249b7ab6d19f832` (see the previous publication below).
- **Batch B.** 25/25 tasks accepted. Published in alpha-44340458084-1 from root `9dfd5853f42c3b63c2da561cf3ac737c7f26b9ea` (see the Batch B publication above).
- **Batch C.** The [Batch C design](specs/market-data-integrations/fmp-expansion-c-design.md) covers two provider valuation inputs and three as-reported statements. The owner approved the design. The [23-task plan](specs/market-data-integrations/fmp-expansion-c-tasks.md) passed independent review. The owner approved execution and a ceiling of 30 FMP sends.

The [reviewed plan](specs/market-data-integrations/fmp-expansion-plan.md) names the 24 candidate operations: A11 financial/valuation, B8 events/content, C5 DCF/as-reported. The [inventory](specs/market-data-integrations/fmp-expansion-inventory.md) separates retained-adapter candidates, new-contract candidates and the unchanged ten-model baseline.

Batch B work was done in `D:/BuildArtifacts/QOpenBB/fmp-expansion-b/root` with sibling `data-api` and `workspace` checkouts, all on `work/fmp-expansion-b`. Raw and private evidence is under `D:/BuildArtifacts/QOpenBB/fmp-expansion-b/evidence` and must not be published. The Batch A tree at `D:/BuildArtifacts/QOpenBB/fmp-expansion-a` is historical. Any new batch needs its own approved design, task plan, request allowance and fresh ledger; do not reuse an earlier ledger.

The separate modeling foundation retains its approved 18-task plan. Repository coordinates and selected-method input/definition gates remain open. The proposed repository name, `qopenbb-financial-modeling`, is not an owner decision, and no new repository was created. Full FMP completion, DCF and FRED/WACC are not prerequisites for a narrowly selected historical cash-conversion method.

## Previous publication: FMP Batch A

- Release: [alpha-44132016951-1](https://github.com/norandom/QOpenBB/releases/tag/alpha-44132016951-1); [CI run 44132016951](https://github.com/norandom/QOpenBB/actions/runs/44132016951), attempt 1.
- Released source: root `32d1140590eac95cd3f4af890249b7ab6d19f832`; API `a7c6ae2139b4dcc16571d0c23ade483a114a0068`; Workspace `bf180ef506286886da224df9ff184cd1ace2397e`. Acceptance metadata `8f469a67785fe58abb964e500be966ae1715e164` is later and is not the release build source.
- Three anonymous asset downloads and six public image pulls passed. The network-isolated API check passed three synthetic cases with zero real-provider calls. The published pair passed identity, readiness, full configuration, login, wrong-password rejection and bind-state checks through its isolated internal network; no financial route was called.
- Windows host-loopback transport for this published pair remains unverified after the failed host checks. No CI-image financial browser run or new owner-server deployment is claimed. Local financial acceptance covers eleven API models and four representative widgets under the unchanged 43/48 FMP ledger; seven widgets and future AI remain unknown.
- [Publication review](../artifacts/reviewed/fmp-expansion-a/publication-review.md) owns the final acceptance and immutable image identities. [Provider coverage](../docs/provider-coverage.md) owns the input/UI boundaries. At that time B8/C5, house modeling and AI/Excel were separate work; B8 has since been delivered as Batch B.

## Previously published: Company Research

- Release: [alpha-43604526965-1](https://github.com/norandom/QOpenBB/releases/tag/alpha-43604526965-1).
- CI run: [43604526965, attempt 1](https://github.com/norandom/QOpenBB/actions/runs/43604526965). Both candidate and publish-alpha passed after one dispatch.
- Release source: root `fbd81eaf11d82b47043592f60736009304f198c8`; Workspace `bf180ef506286886da224df9ff184cd1ace2397e`; API `a965f70c164fe477ce9c99654b9be48e2f1bc9fd`. The later documentation-only closure does not change this build identity.
- Workspace source is available on `qopenbb/company-research`. The unchanged API source remains remotely reachable on `qopenbb/statement-period-provenance`.
- Three public assets and six anonymous digest/tag/latest image pulls passed. The public environment asset is `default.env.sample`; installation instructions save it locally as `.env.sample`.

See [Company Research](../docs/company-research.md), [publication review](../artifacts/reviewed/company-research/publication-review.md) and [final integration review](../artifacts/reviewed/company-research/final-integration-review.md). Publication review SHA-256 is `0d6e2258ac66cb03bae66c5190bd31d55103f1b0479136e29ccc36b57782ccd4`.

## Company Research verification and limits

The local packaged financial journey, export/import, explicit foreign-source recovery, fresh authentication and retained-directory recreation passed at root `4736c31` and browser hash prefix `c9a267`. Its local image pair differs from the CI rebuild. Publication checks establish the public images' identities and accessibility, not a second financial browser run against those bytes.

All 54 required captures matched. Cumulative usage was 291 FMP requests under the reviewed 320 ceiling, zero FRED and zero denials. Twelve additional requested-only entries were not consumed by the required capture assertions. Failed attempts and their cumulative ledgers remain preserved externally.

The checkpoint's ACL/content review is closed. Historical broader access, absence of a pre-correction payload hash and absence of an independent initial Workspace inventory snapshot remain disclosed. Future checkpoint creation now uses the checked private writer; this separate post-run harness change passed 39 tests with one existing platform skip and six independent checks.

Source verification passed 509 joined Workspace tests and 135 supported root checks, with one skip and three deselections; the separate peer-adapter suite passed ten tests. Final complexity covered 741 files with zero violations. Release CI passed 461 tests, with 12 skips and one deselection. Existing unrelated compiler/chart/schema baseline failures are not declared green. Full IA-B, house modeling, validated rankings, live macro coverage, backup/restore and owner-server deployment are outside this milestone.

## Company Research checkout continuity

The clean published implementation checkout is `D:/BuildArtifacts/QOpenBB/company-research/root`; the corresponding Workspace and API checkouts are sibling directories. Release evidence and private failed-run records remain under `D:/BuildArtifacts/QOpenBB/company-research`.

The original `D:/Source/QOpenBB` checkout remains on its prior source commit with pre-existing dirty inventories/catalog work and `.openidea/` preserved. Only reviewed feature metadata, documentation, sanitized evidence and this handover are synchronized there. Do not reset, blanket-checkout, stash or overwrite unrelated work to make it resemble the published checkout. Use the isolated checkout or the tagged release for the accepted implementation.

Company Research requires no further implementation. A follow-on workstream needs its own explicit scope; do not infer authorization to implement house modeling, AI/Excel or server deployment from this completed milestone.
