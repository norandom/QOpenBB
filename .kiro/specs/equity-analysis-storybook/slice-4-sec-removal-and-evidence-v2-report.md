# Slice 4 SEC removal and `equity_evidence@2` report

**Conclusion and stop boundary (2026-12-11).** Slice 4 (tasks 12.1 to 12.3 of [tasks.md](tasks.md)) completes all approved tasks (tasks 11 and 12) for the equity analysis storybook. It removes every SEC, EDGAR, SEC form-name, `sec.gov` and accession-number source from maintained FCF and valuation code, tests, contracts and verification files; migrates `equity_evidence` once from version 1 to version 2 under owner decisions 113 (A1) and 114 (B1); retires the legacy v1 bundle-slice binding from the analysis path under decision 115 (C1); proves real-child single-class and two-class `issuer_equity_fcf_yield@1` end-to-end verification directly from `equity_evidence@2`; and adds a portable-gate zero-hit SEC check in [`tests/factors/test_no_sec_sources_in_fcf_work.py`](../../../tests/factors/test_no_sec_sources_in_fcf_work.py).

**Frozen invariants preserved.** All 14 adopted v1 payload documents and all 53 pinned v1 modeling files remain byte-identical to `50020c7`. `modeling_v2_inputs@2`, `modeling_v2_results@2`, `equity_revision@1`, public `/modeling/v1` and [`contracts/modeling/v2/`](../../../contracts/modeling/v2/manifest.json) remain unchanged. All verification in this slice uses synthetic inputs for the three v2 methods and retained FMP captures for legacy v1 records. Nothing is pushed (`origin/main` is `50020c7`). Execution stops here until the owner reviews Slice 4, pushes via [`run_this.sh`](../../../run_this.sh) and approves the next design revision.

---

## 1. Owner decisions 113 to 116 and `equity_evidence@2`

On 2026-12-11, after reviewing the [Slice 3 evidence-bundle report](slice-3-registration-and-evidence-report.md), the owner recorded four decisions in [design-annual-fcf.md section 10](design-annual-fcf.md#10-owner-decisions-2026-12-06-and-2026-12-07) and [spec.json](spec.json) (commit `6d7f8d9`). Task 12.2 implemented decisions 113 to 115 in one coordinated bump so `equity_evidence` moved once instead of twice and retired v1 bundle-slice glue was deleted rather than migrated.

| Decision | Choice implemented | Exact code and contract changes |
| --- | --- | --- |
| **113 (A1)** | Simplify `equity_evidence` to version 2 alongside task 12.2 | Removed `regulator`, `PublicationReceipt`, `CaptureReview`, `FilingFact` and `reviewed_evidence_digest` from [`equity_capture.py`](../../../services/data-api/qopenbb_data/modeling/contracts/equity_capture.py) and [`equity_evidence.py`](../../../services/data-api/qopenbb_data/modeling/contracts/equity_evidence.py). `ProviderFact` carries optional `report_id`, `report_type` and `published_at` alongside `retrieved_at` and `response_digest`, keeping verbatim provider dates separate from `published_at`. `FACT_IDENTITY_VERSION` moved from `"1"` to `"2"`. `equity_revision@1` and `contracts/modeling/v2/` stayed unchanged. |
| **114 (B1)** | Freeze historical inputs in `equity_evidence@2`; keep projections and stated absences outside the bundle | Added `IssuerReportFact` (`capture="issuer_report"`) for parsed anchors, rounding units and anchored share counts, stored in `EvidenceBundle.report_facts`. Added `EvidenceBundle.issuer_market_values(entity_id)` so a slice receives closing prices across all listed share classes of the issuer, closing open point 2 of [input-mapping.md](input-mapping.md). Extended [`SliceTable`](../../../services/data-api/qopenbb_data/modeling/service/evidence_slice_tables.py) with `include_interim` and `metric_prefixes`, updated [`evidence_resolver.py`](../../../services/data-api/qopenbb_data/modeling/service/evidence_resolver.py) for interim statement/report rows, multi-class prices and `issuer_report` rows, and updated `installed_slice_tables()` in [`resolved_orchestrator.py`](../../../services/data-api/qopenbb_data/modeling/service/resolved_orchestrator.py). Mapping raw provider fields to house lines remains in the later acquisition adapter; stated absences stay on `EvaluationRequestV2.assumptions` and projected lines (`analyst_projection`) stay outside the bundle so scenario edits reuse frozen history (requirement 6.3). |
| **115 (C1)** | Retire the legacy v1 bundle-slice binding from the analysis path | Removed `ANALYSIS_V1_METHODS` from [`issuer_bootstrap.py`](../../../services/data-api/qopenbb_data/modeling/service/issuer_bootstrap.py), deleted `evidence_v1_snapshot.py` (and removed it from [`runtime_inputs.py`](../../../pipeline/qopenbb_ci/runtime_inputs.py)), removed `_YIELD` and `_resolve_v1` from [`resolved_orchestrator.py`](../../../services/data-api/qopenbb_data/modeling/service/resolved_orchestrator.py) (dropping commit `9bc7f31`), deleted the v1-bundle-slice-only tests `test_bundle_slice_as_v1_snapshot.py` and `test_installed_yield_from_bundle_slice.py`, and rebuilt disproof condition 2 of [`test_v2_path_disproof_conditions.py`](../../../tests/factors/test_v2_path_disproof_conditions.py) on v2 `issuer_equity_fcf_yield@1` (verifying `6.75%`). Public `/modeling/v1`, `bootstrap.installed_methods()` and all 14 adopted v1 payload documents stayed untouched and byte-identical. |
| **116** | Fresh-context `zai-coding-plan/glm-5.4#max` reviewers for task 12 | Because `vibe-oidc/mistral-large-4` remained unavailable in OpenCode on 2026-12-11, both implementers and fresh-context independent reviewers for task 12 ran on `zai-coding-plan/glm-5.4#max`, disclosed in every review report, [spec.json](spec.json) and Section 3.4 below. |

### Frozen contract state after task 12.2

[`equity_contract_versions.py`](../../../services/data-api/qopenbb_data/modeling/contracts/equity_contract_versions.py) and [`test_frozen_contract_versions.py`](../../../tests/factors/test_frozen_contract_versions.py) pin all four families:

| Frozen family | Version | Root contracts | Pinned SHA-256 digest | Status in Slice 4 |
| --- | --- | --- | --- | --- |
| `equity_evidence` | `"2"` | `EvidenceBundle`, `IssuerReportFact`, `ProviderFact` | `bae5b10a6beedbb77fc716b2bc79dc3e4e820726bf56f43f7f971c940ee40825` | Bumped once from `"1"` to `"2"` (task 12.2) |
| `modeling_v2_inputs` | `"2"` | `EvaluationRequestV2`, `InputSnapshotV2` | `624e2f07fe6d10131658cd4ae993cbec6fddf97aa0978eae3a0e2bc475f8c5f3` | Unchanged |
| `modeling_v2_results` | `"2"` | `ModelRunV2`, `CandidateResultV2` | `6187f3169d6c3b3f3ba4999f1b45f72c520b32e9f2bafbade2af023c6518bbb0` | Unchanged |
| `equity_revision` | `"1"` | `AnalysisRevision`, `ChapterRow`, `SuccessorRecord` | `99f2b0c6fa69325a5374a0fc1ad2d4804f5545ba6fe0352b7513030eafe4ac51` | Unchanged |

---

## 2. SEC removal inventory across tasks 12.1, 12.2 and 12.3

### 2.1 Task 12.1: Legacy v1 real-input records dated by provider retrieval time

Six files were updated in commit `a12bfa8`:

- [`verification/financial-real-inputs/README.md`](../../../verification/financial-real-inputs/README.md)
- [`verification/financial-real-inputs/sap-de-live-request.json`](../../../verification/financial-real-inputs/sap-de-live-request.json)
- [`verification/financial-real-inputs/aapl-quote-request.json`](../../../verification/financial-real-inputs/aapl-quote-request.json)
- [`verification/financial-real-inputs/aapl-strict-request.json`](../../../verification/financial-real-inputs/aapl-strict-request.json)
- [`verification/financial-real-inputs/aapl-expected.json`](../../../verification/financial-real-inputs/aapl-expected.json)
- [`tests/factors/test_real_fmp_fcf_acceptance.py`](../../../tests/factors/test_real_fmp_fcf_acceptance.py)

All SEC filing links, form references and real accession numbers were removed from the retained SAP and Apple v1 records, and cash-flow rows were dated by their FMP response retrieval timestamps (`fmp.SAP.DE.cash_flow.2025-12-31` and `fmp.AAPL.cash_flow.2026-09-26`), giving the three outcomes specified in [design-annual-fcf.md section 9](design-annual-fcf.md#9-what-happens-to-what-was-built):

| Legacy v1 case | Outcome after task 12.1 | Verified detail |
| --- | --- | --- |
| `sap-de-live` | **Verified** | Yield `3.7855431005897290522658664811512252004%` with unchanged calculation trace; cash-flow receipt (`2026-11-26T09:28:49.223710+00:00`) equals the decision cutoff. |
| `apple-quote-event` | **Withheld** | Cash-flow receipt (`2026-11-26T09:22:55.413650+00:00`) falls after the decision instant (`2026-11-25T21:00:02+00:00`); check fails with `available after cutoff` and empty trace. |
| `aapl-historical-strict` | **Withheld** | Cash-flow receipt falls after the `2026-11-25T23:59:59-05:00` cutoff and historical capitalization carries no publication timestamp; check fails with `available after cutoff` and empty trace. |

### 2.2 Task 12.2: Evidence contracts, resolver, orchestrator and tests

Commit `a1249d8` modified 20 files and deleted 3 retired files, followed by v1 source pin re-adoption in `a8ba151`:

- **Production modules updated (8):** `contracts/equity_capture.py`, `contracts/equity_contract_versions.py`, `contracts/equity_evidence.py`, `service/evidence_resolver.py`, `service/evidence_slice_tables.py`, `service/evidence_store.py`, `service/issuer_bootstrap.py`, `service/resolved_orchestrator.py`.
- **Pipeline manifest updated (1):** `pipeline/qopenbb_ci/runtime_inputs.py` (removed retired `evidence_v1_snapshot.py`).
- **Retired files deleted (3):** `services/data-api/qopenbb_data/modeling/service/evidence_v1_snapshot.py`, `tests/factors/test_bundle_slice_as_v1_snapshot.py`, `tests/factors/test_installed_yield_from_bundle_slice.py`.
- **Tests and impact metadata updated (11):** `.kiro/modeling-impact.toml`, `tests/factors/test_chained_valuation_and_yield_with_replay.py`, `tests/factors/test_equity_evidence_contracts.py`, `tests/factors/test_evidence_slice_resolution.py`, `tests/factors/test_evidence_store.py`, `tests/factors/test_frozen_contract_versions.py`, `tests/factors/test_issuer_method_registry.py`, `tests/factors/test_predecessor_rows.py`, `tests/factors/test_resolved_orchestration.py`, `tests/factors/test_the_issuer_methods_are_registered_on_the_v2_path.py`, `tests/factors/test_v2_path_disproof_conditions.py`.
- **v1 source pin re-adopted (2 files in `a8ba151`):** `contracts/modeling/v1/manifest.json` and `contracts/consumers/financial-modeling/provider.lock.json` (`source_revision` only; all 14 adopted v1 payload documents stayed byte-identical to `50020c7`).
- **End-to-end real-child yield proofs added in [`test_chained_valuation_and_yield_with_replay.py`](../../../tests/factors/test_chained_valuation_and_yield_with_replay.py):**
  - Single-class yield (`test_chained_yield_runs_in_real_child_with_bundle_share_counts_and_verifies_end_to_end`): resolves `IssuerReportFact` share counts (`100` million ordinary) and market closing price (`7.60`) from one `equity_evidence@2` bundle, verifying `equity_market_value = 760`, `parent_share = 0.95`, `parent_fcf = 51.3`, `equity_fcf_yield = 6.75%` and `provider_market_capitalization_difference = 5`, with deterministic replay and signed HTTP reopening.
  - Two-class yield (`test_chained_yield_values_two_listed_share_classes_from_one_bundle_end_to_end`): resolves ordinary (`100` million at `7.60`) and preference (`25` million at `8.00`) prices and share counts from one bundle via `issuer_market_values`, verifying `equity_market_value = 960`, `parent_share = 0.95`, `parent_fcf = 51.3`, `equity_fcf_yield = 5.34375%` and `provider_market_capitalization_difference = 5`, keeping `provider_market_capitalization` out of `equity_market_value` and `equity_fcf_yield` traces.

### 2.3 Task 12.3: Portable-gate zero-hit SEC check and scope boundaries

[`tests/factors/test_no_sec_sources_in_fcf_work.py`](../../../tests/factors/test_no_sec_sources_in_fcf_work.py) runs automatically inside `bash pipeline/ci.sh check` (which executes `tests/factors`) and is mapped in [`.kiro/modeling-impact.toml`](../../modeling-impact.toml) and [`.kiro/breadth.toml`](../../breadth.toml):

- **Scanned in-scope directories (fail-closed, each asserted to exist and scan > 0 files):** `services/data-api/qopenbb_data/modeling`, `services/modeling`, `contracts/modeling`, `tests/factors`, `verification/financial-real-inputs`, `verification/modeling-journey`, plus `verification/issuer-anchors` whenever present.
- **Explicitly out-of-scope features (decision 34: events and company-filings document features stay as they are):** `verification/earnings-calendar`, `tests/contracts/fixtures/events_documents`, `verification/modeling-journey/earnings-review.spec.mts` (explicitly named in [design-annual-fcf.md section 9](design-annual-fcf.md#9-what-happens-to-what-was-built) and [tasks.md](tasks.md) task 12.3), and provider filing-catalog endpoints outside `services/data-api/qopenbb_data/modeling/`.
- **Decision 70 refusal-list handling (audited, not blanket-excluded):**
  - [`anchor_file.py`](../../../services/data-api/qopenbb_data/modeling/models/issuer/anchor_file.py) is parsed by AST so every SEC/EDGAR/form match must stay strictly inside the module docstring, `_REGULATOR_FIELD`, `_REGULATOR_TEXT` and their immediate leading comments, with zero `sec.gov` URLs and zero accession numbers anywhere in the file.
  - [`test_anchor_file_parsing.py`](../../../tests/factors/test_anchor_file_parsing.py) is excluded only as decision 70's refusal test suite and is asserted to contain zero `sec.gov` URLs, zero real SAP/Apple accession numbers (`0001104659-26-020058`, `0000320193-26-000026`), and no accession number other than the synthetic all-zero dummy `0000000000-00-000000`.
  - `tests/factors/test_no_sec_sources_in_fcf_work.py` is excluded for its own pattern definitions and positive-control unit tests.
- **Direct structural checks:** asserts `equity_capture.py` defines none of `PublicationReceipt`, `CaptureReview`, `FilingFact` or `"regulator"`, and asserts `evidence_v1_snapshot.py` does not exist on disk and is absent from `RUNTIME_FILES`.

---

## 3. Claims, disproof conditions, commits, complexity, review and verification

### 3.1 Claims and disproof conditions

| Claim | Where it is proved | What would disprove it |
| --- | --- | --- |
| Zero SEC, EDGAR, SEC form-name (`10-K`/`10K`/`10 K`/`10-KT`/`10-KSB`/`10-Q`/`10Q`/`10-QSB`/`20-F`/`20F`/`40-F`/`40F`/`8-K`/`8K`/`6-K`/`6K`), `sec.gov` or accession-number references remain in maintained FCF/valuation code, tests, contracts and verification files outside the documented decision-70 refusal list and explicit out-of-scope events/documents file | [`test_no_sec_sources_in_fcf_work.py`](../../../tests/factors/test_no_sec_sources_in_fcf_work.py) | Any non-excluded match in the six required directories (or `verification/issuer-anchors`), any match outside `_REGULATOR_FIELD`/`_REGULATOR_TEXT`/docstring in `anchor_file.py`, any `sec.gov` URL or real accession in `anchor_file.py` or `test_anchor_file_parsing.py`, or a missing/empty scanned directory |
| Legacy v1 real-input records date cash flows by FMP retrieval time with SAP verified (`3.7855431005897290522658664811512252004%`, unchanged trace), `apple-quote-event` withheld and `aapl-historical-strict` withheld | [`test_real_fmp_fcf_acceptance.py`](../../../tests/factors/test_real_fmp_fcf_acceptance.py) | Any SEC identifier or timestamp in `verification/financial-real-inputs/`, SAP losing verified status or changing trace, or either Apple case verifying |
| `equity_evidence@2` drops `regulator`, `PublicationReceipt`, `CaptureReview`, `FilingFact` and `reviewed_evidence_digest`, freezes `ProviderFact` and `IssuerReportFact` under digest `bae5b10a6beedbb77fc716b2bc79dc3e4e820726bf56f43f7f971c940ee40825`, exposes all listed share classes via `issuer_market_values`, and verifies single-class (`6.75%`) and two-class (`5.34375%`) `issuer_equity_fcf_yield@1` in real child workers | [`test_frozen_contract_versions.py`](../../../tests/factors/test_frozen_contract_versions.py), [`test_equity_evidence_contracts.py`](../../../tests/factors/test_equity_evidence_contracts.py), [`test_evidence_slice_resolution.py`](../../../tests/factors/test_evidence_slice_resolution.py), [`test_chained_valuation_and_yield_with_replay.py`](../../../tests/factors/test_chained_valuation_and_yield_with_replay.py) | Shape drift on any frozen family, `PublicationReceipt`/`CaptureReview`/`FilingFact`/`"regulator"` reappearing in `equity_capture.py`, single-class or two-class yield withholding or citing `provider_market_capitalization` in `equity_market_value`/`equity_fcf_yield` |
| Legacy v1 bundle-slice binding (`ANALYSIS_V1_METHODS`, `evidence_v1_snapshot.py`, `_YIELD`, `_resolve_v1`) is retired while public `/modeling/v1`, all 14 adopted v1 payload documents, all 53 pinned v1 modules, `modeling_v2_inputs@2`, `modeling_v2_results@2`, `equity_revision@1` and `contracts/modeling/v2/` remain unchanged and byte-identical | [`test_v2_path_disproof_conditions.py`](../../../tests/factors/test_v2_path_disproof_conditions.py), [`test_modeling_adoption.py`](../../../tests/contracts/test_modeling_adoption.py), [`test_modeling_v2_adoption.py`](../../../tests/contracts/test_modeling_v2_adoption.py), [`test_storybook_inventory.py`](../../../tests/quality/test_storybook_inventory.py), [`test_no_sec_sources_in_fcf_work.py`](../../../tests/factors/test_no_sec_sources_in_fcf_work.py) | `evidence_v1_snapshot.py` present on disk or in `RUNTIME_FILES`, any byte difference in the 14 adopted v1 payloads or 53 pinned v1 modules, or any drift in `contracts/modeling/v2/` |

### 3.2 Commits on local `main`

`origin/main` is `50020c7`. Nothing is pushed. Slice 4 commits follow Slice 3 closing gates (`74a40f8`):

| Commit | Content |
| --- | --- |
| `6d7f8d9` | Record owner decisions 113 to 116 (A1, B1, C1, task 12 reviewer fallback) in `design-annual-fcf.md`, `spec.json` and `tasks.md` |
| `a12bfa8` | Task 12.1: date legacy v1 SAP and Apple real-input records by FMP retrieval time and update `aapl-expected.json` and `test_real_fmp_fcf_acceptance.py` |
| `5d0ce6b` | Check task 12.1 in `tasks.md` after clean-worktree verification at `a12bfa8` |
| `a1249d8` | Task 12.2: migrate to `equity_evidence@2`, remove SEC/regulator/receipt/review machinery, add `IssuerReportFact` and multi-class/interim resolution, retire legacy v1 bundle-slice binding (`evidence_v1_snapshot.py`, `ANALYSIS_V1_METHODS`, `_YIELD`, `_resolve_v1`) and rebuild disproof condition 2 on v2 yield |
| `a8ba151` | Re-adopt v1 modeling source pin (`contracts/modeling/v1/manifest.json`, `contracts/consumers/financial-modeling/provider.lock.json`) after task 12.2; 14 adopted v1 payload documents byte-identical |
| `82f6c0c` | Check task 12.2 in `tasks.md` after clean-worktree verification at `a8ba151` |
| `5cd7af2` | Task 12.3: add portable-gate zero-hit SEC check (`tests/factors/test_no_sec_sources_in_fcf_work.py`), deliver this Slice 4 report and update `.kiro/modeling-impact.toml`, `.kiro/breadth.toml`, `tests/quality/test_storybook_inventory.py`, `spec.json`, `docs/index.md`, `docs/roadmap.md` and `.kiro/steering/roadmap.md` |
| `49e75f1` | Add Slice 4 handover section to `.kiro/handover.md` before running Slice 4 closing gates |
| Closing commit on `49e75f1` | Record Slice 4 closing gate results and task 12.3 review in this report and `spec.json`, check tasks `12.3` and `12` in `tasks.md`, and update `.kiro/handover.md` |

### 3.3 Complexity measurements (task 12.2 production files)

Every maintained production file modified in Slice 4 stays well below the [complexity caps](../../steering/complexity.md) (400 physical lines / 300 logical units / 50 logical units per function). Tasks 12.1 and 12.3 touch no production files.

| File | Physical lines (cap 400) | Logical units (cap 300) | Max function units (cap 50) |
| --- | --- | --- | --- |
| `services/data-api/qopenbb_data/modeling/contracts/equity_capture.py` | 284 | 176 | 16 |
| `services/data-api/qopenbb_data/modeling/contracts/equity_evidence.py` | 189 | 107 | 16 |
| `services/data-api/qopenbb_data/modeling/contracts/equity_contract_versions.py` | 39 | 12 | 0 |
| `services/data-api/qopenbb_data/modeling/service/evidence_resolver.py` | 319 | 140 | 20 |
| `services/data-api/qopenbb_data/modeling/service/evidence_slice_tables.py` | 142 | 71 | 15 |
| `services/data-api/qopenbb_data/modeling/service/evidence_store.py` | 201 | 112 | 20 |
| `services/data-api/qopenbb_data/modeling/service/issuer_bootstrap.py` | 150 | 59 | 10 |
| `services/data-api/qopenbb_data/modeling/service/resolved_orchestrator.py` | 258 | 114 | 19 |
| `pipeline/qopenbb_ci/runtime_inputs.py` | 153 | 27 | 12 |

### 3.4 Independent review and model disclosure

Under owner decision 116 ([spec.json](spec.json)), `vibe-oidc/mistral-large-4` remained unavailable in OpenCode on 2026-12-11, so both implementers and fresh-context independent reviewers for task 12 ran on `zai-coding-plan/glm-5.4#max`. Independence rests on fresh context rather than a second model family.

| Task | Review rounds | Mutation result | Report |
| --- | --- | --- | --- |
| 12.1 | 1 (approved) | 12/12 scratch mutants killed | [`2026-12-11T1714-review-12.1-oc-d99e5777.md`](../../../artifacts/equity-analysis-storybook/run-2026-12/reports/2026-12-11T1714-review-12.1-oc-d99e5777.md) |
| 12.2 | 1 (approved) | 15/19 scratch mutants killed (14/14 primary invariants killed); all 4 non-blocking edge-case suggestions applied verbatim before commit | [`2026-12-11T1809-review-12.2-oc-d99bd773.md`](../../../artifacts/equity-analysis-storybook/run-2026-12/reports/2026-12-11T1809-review-12.2-oc-d99bd773.md) |
| 12.3 | 1 (approved) | 16/16 scratch mutants killed (`M1` to `M11`, including sub-mutants); `339 passed, 1 skipped` on required suite; `32 passed` under exact `ci.sh check` invocation; `0` factual drift | [`2026-12-11T1847-review-12.3-oc-d99965e4.md`](../../../artifacts/equity-analysis-storybook/run-2026-12/reports/2026-12-11T1847-review-12.3-oc-d99965e4.md) |

### 3.5 Clean-worktree verification and Slice 4 closing gates

All recorded runs executed with pinned Node 24.22.1 first on `PATH` and pytest capped at two workers:

| Revision | Scope verified | Result |
| --- | --- | --- |
| `a12bfa8` (task 12.1) | Clean-worktree focused, compatibility, disproof and quality suites plus quality gate | `301 passed, 1 skipped`; quality gate exit `0` (`0` errors, `0` violations). |
| `a8ba151` (task 12.2 + v1 source pin) | Clean-worktree factor, contract, adoption, impact, delivery and quality suites, example doctest, quality gate, plus main-checkout v1 adoption check | `1129 passed, 2 skipped`; doctest exit `0`; quality gate exit `0` (`0` errors, `0` violations); `test_modeling_adoption.py` `4/4` passed in main checkout. |
| `5cd7af2` (task 12.3) | Clean-worktree quality gate | Quality gate exit `0` (`0` errors, `0` violations). |
| `49e75f1` (Slice 4 closing gates, 2026-12-12) | Official modeling impact gate (`bash pipeline/ci.sh modeling-impact 50020c7 artifacts/equity-analysis-storybook/run-2026-12/scratch-evidence/impact-50020c7-at-49e75f1.json`) in main checkout with empty status before and after; full portable gate (`bash pipeline/ci.sh check`); explicit `tests/quality/` (`-n 2`); example doctest (`annual-fcf-net-income-example.md`) | Modeling impact `decision: passed` (`49` changed identities, `56` affected mappings, `31` criteria, `0` gaps, `168/168` selectors passed, `314/314` test nodes passed, consumer compatibility `compatible` with `0` findings); `ci.sh check` exit `0` (`5246 passed, 13 skipped, 1 deselected` in `793.70s` / `13m 13s`, empty status after); `tests/quality/` `217 passed, 1 skipped` in `18.68s`; doctest exit `0`. |

---

## 4. What remains open after Slice 4

All tasks approved in [tasks.md](tasks.md) (tasks 4 to 12) are implemented on synthetic inputs. The following items remain open for later approved design revisions and owner action:

1. **Real placeholder issuer acquisition and house-line mapping adapter** (design build step 8, requirement 6.4): select one real placeholder issuer, type its anchor files from the issuer's own reports, and map raw provider fields to house statement lines (with provider aggregates routed to `noncash_other_named_items` or dropped per decision 104).
2. **Balance-sheet reconciliation** (requirement 2, decision 106): opening-to-closing cash reconciliation through investing, financing and exchange effects, plus restricted cash.
3. **Forecast drivers** (requirement 3, decision 107): sales growth to revenue, cost to margin and collections to balances, feeding `analyst_projection` rows outside the frozen `equity_evidence@2` bundle.
4. **Peer factors** (requirement 5): peer median, lease qualifiers, enterprise-value claims bridge and excluded-peer handling.
5. **Presentation and `equity_revision` v2** (requirement 6): add `issuer_report` and `analyst_projection` to `RowOrigin`, drop `publication_receipt` from `EvidenceReference.kind`, and build analyst-facing Workspace views.
6. **Owner push:** local `main` remains unpushed (`origin/main` is `50020c7`); Slice 4 closing gates passed at `49e75f1` and push is prepared in [`run_this.sh`](../../../run_this.sh) (`bash run_this.sh`).
