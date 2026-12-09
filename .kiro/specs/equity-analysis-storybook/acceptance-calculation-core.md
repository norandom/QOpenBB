# Acceptance record: the calculation core on supplied tables

**Status: accepted by the owner on 2026-12-09 (design decision 105).** Tasks 4 to 10 of the [task plan](tasks.md) are implemented on issuer-neutral supplied tables, and each has an independent review. The core runs the [example](annual-fcf-net-income-example.md) in one chain through its three methods and their references and reproduces every figure of the example document. Nothing is registered on a route: that is task 11, which is not approved. The commits are on local `main`, and nothing is pushed.

## 1. What is claimed, and what would disprove it

| Claim | Where it is proved | What would disprove it |
| --- | --- | --- |
| Annual FCF for an actual or a projected year is calculated from supplied statement lines, never taken from a provider, and a year is validated only against anchors typed from the issuer's own annual report | `tests/factors/test_annual_fcf_*.py`, `test_anchor_file_parsing.py`, `test_report_checks_independent_recalculation.py`, `test_report_line_checks_and_rounding_band.py`, `test_operating_cash_flow_comparison_with_named_items.py`, `test_interim_report_ties_and_standalone_quarters.py` | A year that shows "validated" without its anchors; a figure that differs from its independent recalculation; a provider field entering an output |
| The valuation discounts five projected years and a terminal value at the cost of equity and withholds on a missing or unusable input | `tests/factors/test_fcf_valuation_five_years_and_terminal_value.py`, `test_fcf_valuation_independent_recalculation.py`, `test_fcf_valuation_withholds_rows_of_another_listing.py` | A figure that differs from the reference's backward roll; a year table of another listing that is valued |
| The yield is parent FCF over the equity market value from the closing price and anchored shares, and it returns every withholding reason | `tests/factors/test_equity_market_value_from_price_and_anchored_shares.py`, `test_equity_fcf_yield_and_every_withholding_reason.py`, `test_equity_fcf_yield_independent_recalculation.py` | A provider capitalization entering the market value, the parent FCF or the yield; a reason the method omits that leaves the run verified |
| The three methods run in one chain through saved runs and the predecessor resolver | `tests/factors/test_the_example_through_the_three_methods.py` | Any figure of section 2; a table that the resolver did not build |
| The four disproof conditions of design section 7 hold | `tests/factors/test_the_disproof_conditions_of_the_calculation_core.py` | The four rows below |

The four disproof conditions, each with a change to a method that makes its test fail. The reviewer of task 10.1 ran each change.

| Disproof condition of design section 7 | Change that makes the test fail |
| --- | --- |
| 1. An output other than its identifiers changes when only the issuer identifier changes. The whole chain is rerun with issuer, symbol, listing and bundle replaced. | A projected year's withheld reason names the issuer |
| 2. A provider aggregate, provider-calculated field or provider market capitalization reaches a house output | The market value taken from the provider capitalization; an unknown house line ignored; the refusal of the reserved name removed |
| 3. A year shows "validated" without its annual anchors | Validation without a stated code; anchors of another issuer read |
| 4. Derived operating cash flow plus the named items misses reported operating cash flow | Finance cost left out of the identity |

The limit of condition 2 is owner decision 104: the provider's lump is refused by its reserved name. A row under another `noncash_<named item>` name that an actual year supplies without an anchor is a named item: the year is calculated, not validated, with FCF shown, and no yield or valuation is built from it. A test states this behavior.

## 2. The example in one chain

| Step | Result | Status |
| --- | --- | --- |
| FY2023, FY2024, FY2025 | FCF 40, 59, 54 | Verified by the reference; validated (status 1) with both tie codes 0 |
| FY2026 to FY2030 | FCF 55, 58, 61, 63, 68 | Verified; status and report checks null. Year one starts from FY2025's verified status and closing working capital, which the resolver builds from the saved FY2025 run |
| Valuation | Equity value 939.92, dated 2025-12-31 | Verified by the reference's backward roll |
| Yield | Market value 760, parent share 0.95, parent FCF 51.3, yield 6.75 percent | Verified by the reference |

Year two without its acquisition note gives a residual of 12, code 2 and FCF 47 (requirement 4.3).

## 3. Evidence

### 3.1 Commits on local `main`

`origin/main` is 50020c7. Nothing is pushed.

| Commit | Content |
| --- | --- |
| 4ad0b80, a954aea, d02db8f | Tasks 4.1 to 4.3: module registration, capture labels, example tables, input mapping |
| 643e984 to 8a78831 | Tasks 5.1 to 5.4: annual FCF, adjustments, independent reference |
| 62ed6cb to c57c57d, b8ac8bd | Tasks 6.1 to 6.6 and decision 87: anchor file, line checks, operating cash flow comparison, validation status, interim ties, checks reference |
| 1ac1423, fda72e9 | Tasks 8.1 and 8.2: valuation and its reference |
| b3168a6, 46dd03a | Tasks 9.1 and 9.2: equity market value, the yield with every withholding reason |
| 4ff84d8 | Owner decisions 94 to 101 |
| 075db55 | Task 7: projected years |
| e29152f | Owner decisions 102 and 103 |
| 676d59c | Task 9.3: the yield's reference and the attribution fixture, with decision 97 |
| 149cbb7 | v1 source pin re-adopted after tasks 7 and 9.3 |
| 57cd4ac | Owner decision 104, the mapping's statements of decisions 72, 94 and 95, plan notes |
| 6f5f808 | Task 10.1: the chain, the disproof conditions, decisions 72 and 95 |
| 668ed3f | v1 source pin re-adopted after task 10.1 |
| 3bc10c2 | Task 10.2: breadth map, quality test, spec.json, documentation, this record |
| 5ce8042 | Task 10.2: the gates' numbers in this record, task 10 checked, the handover |
| 3720c93 | The owner's acceptance and decisions 105 to 110 |
| follow-up of 3720c93 | Tasks 11 and 12 approved; decisions 111 and 112; nullable year tables in the mapping |

### 3.2 Independent reviews

Every task had a fresh implementer and a fresh reviewer. A rejected task got at most two remediation rounds.

| Task | Review rounds | Note |
| --- | --- | --- |
| 4.1, 4.2, 5.4, 6.1, 6.3, 6.4, 6.6, 8.2 | 1 | Approved in the first round |
| 4.3, 6.2, 9.2 | 3 | |
| 5.1, 5.3, 6.5, 8.1, 9.1 | 2 | |
| 5.2 | 3 | |
| 7 | 2 | Rejected once for two reference rules no test reached |
| 9.3 | 2 | Rejected once for a wrong attribution case and five surviving reference mutants |
| 10.1 | 1 | Approved; six test-only suggestions of the reviewer were applied |

The reviewers worked by mutation: every rule a reference states was removed alone, and every method mutant the reviews named fails a test or leaves a wrong output unverified.

### 3.3 Test runs by the controller

All with Node 24.22.1 on PATH and pytest capped at two workers.

| Run | Result |
| --- | --- |
| The storybook test files with the task 10.1 files, on the tree and in a clean worktree at 6f5f808 | 3069 passed, 2 skipped; the example doctest and the quality gate clean |
| All of `tests/factors` at 149cbb7 (tasks 4 to 9.3) | 4097 passed in 4 minutes 28 seconds |
| The 12 consumer compatibility cases at each pin | 12 passed |
| The adopted v1 payload documents | Byte-identical to their state at 50020c7 (`test_v2_path_disproof_conditions.py`); none of the 53 pinned v1 files changed |
| The portable gate `bash pipeline/ci.sh check` at 3bc10c2 | Exit 0: 5201 passed, 13 skipped, 1 deselected in 10 minutes 42 seconds, serially. The 13 skips are delivery checks: 11 for Windows-only behavior, one that needs a loaded Modeling image and two POSIX removal checks. The deselected test is the live check. None is in the storybook's tests |
| The official modeling impact gate from 50020c7 at 3bc10c2, in a clean checkout with the vendored forks | Passed: 46 changed identities, 156 selectors, 302 test nodes passed, no unmapped path, consumer compatibility compatible with no findings |
| The same gate at the final commit 5ce8042, which differs from 3bc10c2 by documentation only | Passed again |

### 3.4 Size audit of the shared modules

The quality gate measures the three caps (400 physical lines, 300 logical units, 50 units per function) for every maintained file at each commit above and passed each time. The files nearest to a cap:

| Module | Physical lines | Logical units | Largest function |
| --- | --- | --- | --- |
| `models/issuer/equity_fcf_yield_inputs.py` | 378 | 226 | 31 |
| `verification/issuer/annual_fcf_reference.py` | 345 | 176 | 40 |
| `models/issuer/annual_fcf_lines.py` | 348 | | |
| `models/issuer/annual_fcf_reports.py` | 344 | | |
| `models/issuer/equity_fcf_yield_outputs.py` | 333 | | |
| `models/issuer/annual_fcf_status.py` | 338 | | |
| `verification/issuer/equity_fcf_yield_market_reference.py` | 324 | 152 | 32 |

`equity_fcf_yield_inputs.py` has 22 physical lines left: the next rule of about 20 lines needs an extraction first.

### 3.5 Models

From the remediation of task 7 on, the implementers and the reviewers were GLM-5.4 subagents in OpenCode, each in a fresh context, by the owner's menu choice of 2026-12-08. Before that they were Fable subagents, and the two first reviews of tasks 7 and 9.3 ran on Opus 5.5 after the Fable quota ran out. The controller ran in Claude Code until the handover of 2026-12-08 and in OpenCode after it.

## 4. Validation report

Tasks 4 to 10.1, validated together at the slice close (the `kiro-validate-impl` protocol of this repository).

- DECISION: GO for the calculation core on supplied tables. Runtime liveness is MANUAL_REQUIRED until task 11.
- MECHANICAL_RESULTS:
  - Tests: PASS. The full portable gate `bash pipeline/ci.sh check` at 3bc10c2 exited 0 with 5201 passed, 13 skipped and 1 deselected. The official modeling impact gate from 50020c7 passed in a clean checkout with the vendored forks: no unmapped path, 302 of 302 selected test nodes passed. `tests/quality`, which the portable gate does not include, gave 245 passed and 1 skipped together with the impact map and adoption tests. The skips are delivery checks for Windows-only behavior, a loaded Modeling image and two POSIX removal checks; none is in the storybook's tests.
  - TBD/TODO grep: CLEAN (0 matches for TBD, TODO, FIXME and HACK in the storybook's files; the 58 matches of XXX are the ISO 4217 test currency code and one local variable)
  - Secrets grep: CLEAN (0 matches)
  - Smoke boot: MANUAL_REQUIRED. This slice has no runtime surface by design: the three methods are not registered on any route (task 11, not approved), so no listener can call them. The nearest check, the staged-module import test of the portable gate, passes.
- INTEGRATION:
  - Cross-task contracts: PASS. The chain passes annual FCF results between the methods only as predecessor rows that `PredecessorResolver` builds from saved runs, in the shape of the input mapping; each method withholds rows of another listing or issuer (decisions 53, 67, 72 and 95).
  - Shared state consistency: PASS. The five projected years share one assumption identity and one effective date, equal to the last actual year's end and the valuation date (decision 94); the valuation's rows share one listing, currency and scale.
  - Boundary audit: PASS. No module under `verification/issuer/` imports from `models/`; there is no cycle among the storybook modules; nothing is registered in `service/issuer_bootstrap.py`. Of 152 paths changed since 50020c7 at 149cbb7, nine lie outside the storybook's own scope, and each is explained: the reopened factor requirement, two horizon amendments, the root AGENTS.md section on issuer valuation, a skill file, the roadmap text, one test added to `pipeline/ci.sh check`, the `tomllib` allowance of decision 68 and three delivery tests on import packaging.
- COVERAGE:
  - Requirements mapped: 4.1 to 4.6, 6.4 and 6.5 by tasks 4 to 10.1; 1.2, 1.3, 1.5, 2.2, 2.5, 3.2, 3.4, 3.6, 6.1, 6.3 and 6.6 by tasks 1 to 9.3 at the level appendix A states.
  - Coverage gaps: the second sentence of 2.2 and the driver clauses of 3.2 (section 7, items 1 and 2). Deferred by the first-delivery scope: the yield history of 4.2, the replay of 4.5 (task 11.2) and the peer comparison of 5.3.
- DESIGN:
  - Architecture drift: none in structure. Design section 8 listed the yield's outputs other than the method states them; decision 109 corrected it.
  - Dependency direction: no violation. The methods import contracts, the shared framework and their own support modules; the references import contracts and sibling references only.
  - File Structure Plan vs actual: match. Design section 8 fixes seven modules and decision 52 allows support modules: thirteen support modules of the methods and four support references exist, and the inventory test declares each.
- OWNERSHIP: LOCAL
- UPSTREAM_SPEC: N/A
- BLOCKED_TASKS: none
- REMEDIATION: none for the calculation core. The items in section 7 are the owner's decisions.

## 5. Owner decisions

Decisions 1 to 103 were taken by menu on 2026-12-06 to 2026-12-08 and decision 104 on 2026-12-09. Section 10 of the [design](design-annual-fcf.md) holds each with its rationale. The decisions taken after the reviews of tasks 7 and 9.3:

| Decision | Rule |
| --- | --- |
| 94 | A forecast is bound to the valuation date by the chain |
| 95 | Predecessor rows of another listing do not start a forecast |
| 96 | The account-set check compares totals only (a documented limitation) |
| 97 | A share class name holds no dot |
| 98 | The attribution of a yield change stays in the tests |
| 99 | The note on the share counts has a stated format |
| 100 | A price row of any day names a class |
| 101 | Two periods ending on the latest date say only that the year is not validated |
| 102 | The currency of a refused price row is not compared |
| 103 | A ratio beside a refused dotted one counts |
| 104 | A named non-cash row without an anchor is not a provider aggregate reaching a house output |

## 6. Limits of this slice

- Synthetic inputs only. The acceptance on one real placeholder issuer, chosen by the owner, is still ahead (decision 22).
- No runtime surface: the methods are not registered, and no listener calls them.
- The installed v1 factor `issuer_fcf_yield@1` keeps its own method identity and acceptance history; its SEC dating is removed in task 12.
- The account-set check compares one total, so a balance moved between accounts inside that total is not detected (decision 96).
- A forecast calculated under an effective date earlier than the valuation's is not told apart by a single year; the chain asserts the binding (decision 94), and the runtime binding belongs to task 11.2.
- The attribution of a yield change is a test helper on a fixture (decision 98).

## 7. Items for the owner's decision, and the answers

The controller did not settle these; the owner did, on 2026-12-09. Items 1 to 5 are decided, as decisions 106 to 110 in section 10 of the design. Items 6 to 11 stand as notes for the next tasks.

1. **Requirement 2.2, second sentence (decision 106: it awaits its own design).** It asks for a reconciliation from opening cash through investing, financing and exchange effects to closing cash, and for restricted cash. Tasks 5.3 and 6.3 cite 2.2, but their tests cover only the first sentence (income to operating cash flow). No task covered the second sentence, and 2.2 was not on the plan's "Not in this plan" list.
2. **Requirement 3.2, driver clauses (decision 107: they await the requirement 3 design).** Sales growth to revenue, cost to margin and collections to balances have no task. Task 7 covers the start from reconciled balances and the owner only; the driver model belongs to the requirement 3 design, and 3.2 was not on that list either.
3. **Three `_Requirements:` lines with nominal evidence (decision 108: corrected).** Task 3.4 named 4.1 and 4.5 but tests the legacy v1 yield; task 2.4 named 6.6 but tests the capacity gate only; task 6.2 named 4.4 without a matching test.
4. **Design section 8's yield outputs (decision 109: corrected).** The design listed "market value, parent FCF, yield, reasons, period, denominator date". The method states six outputs: `equity_market_value`, `share_count_note`, `provider_market_capitalization_difference`, `parent_share`, `parent_fcf` and `equity_fcf_yield`. The reasons, the period and the denominator date travel in the yield's reason and in the outputs' contexts.
5. **Controller rulings (decision 110: all confirmed).** Each is built and tested; none contradicts a decision or the mapping.
   - Decision 79 (anchors labelled `issuer_report`) covers every anchors row.
   - A figure without a comparison leaves the line code null.
   - The report type travels on cited rows.
   - The status is null when its trace would cite more rows than the limit.
   - A rounding unit with a value above 1 at the anchors' scale is accepted.
   - An excess-cash note that is too long withholds the note only.
   - A cumulative interim chain may name its own latest report as the total.
   - A provider row's label is not restricted; only closing-price labels are (decision 86).
   - The status validates only as value 1 with unit `code` at scale 0.
   - Reading faults without a design phrase are passed through verbatim.
   - Other periods in the yield's table are passed over without notice.
   - The price of a class without a statement or a share count is compared under decision 88.
   - A band too wide to state beside a statable unit still states a code.
   - A line code can be stated, and the year validated, while the line residual cannot be stated.
   - A missing net borrowing keeps FCF, and the valuation withholds.
   - A faulty projected year withholds only itself; a sixth year is calculated.
   - Task 6.6: the closing of 20 reference mutants rests on the reviewer's own check of each added case.
   - The listing of predecessor tables is read from `listing_id` of the provenance query; a snapshot that records no listing is withheld.
6. **Deferred by earlier decisions.** Decision 48 (a year read from a later report's comparative columns), decision 78 (cash interest inside operating activities) and the names of named items wait for the real placeholder case.
7. **The no-SEC rule stays open in FCF work until task 12.** SEC or EDGAR references remain in `contracts/equity_capture.py`, in three test files and in the legacy records under `verification/financial-real-inputs/`. Task 12.3's zero-hit search must allow the spelling list that decision 70's own heuristic keeps in `anchor_file.py` and its refusal tests.
8. **Task 11.2 has a chain design point.** `PredecessorResolver` stops with `parent_withheld` when a plan names a withheld output for a non-nullable table. The chain test's helper names only the outputs a saved run states. Task 11.2 decides between such a planner and nullable year tables, which is a mapping change. Eleven notes on the chain's use of the resolver are in the review of task 10.1.
9. **Two capacity notes.** `equity_fcf_yield_inputs.py` has 22 physical lines left under the cap. The yield recalculation file takes about 81 seconds in the serial portable gate.

## 8. Notes for the next slices

- Task 11 binds the status rule at registration and tests that every declared rule is bound.
- Task 11 must supply the latest year to the yield, which has no staleness check.
- The acquisition design maps the provider's aggregate field and every provider-calculated field to the reserved name or to no house line (decision 104).
- Open points of the input mapping that a chain on real bundles meets: share counts are `issuer_report` rows, which a bundle-fed table cannot select, and a bundle carries the market facts of the listing's own class only.

## Appendix A: requirements coverage at 149cbb7

The matrix was built by a read-only validation auditor on the committed state of 2026-12-08 (tasks 1 to 9.3). Appendix C states what task 10.1 changed.

**Legend for test files** (all under `tests/factors/`): EX = `test_issuer_example_tables.py`, HLR = `test_annual_fcf_house_line_reading.py`, ONE = `test_annual_fcf_one_report_per_year.py`, CALC = `test_annual_fcf_calculation_and_shown_items.py`, AFR = `test_annual_fcf_independent_recalculation.py`, ANCH = `test_anchor_file_parsing.py`, LINE = `test_report_line_checks_and_rounding_band.py`, OCF = `test_operating_cash_flow_comparison_with_named_items.py`, STAT = `test_annual_fcf_validation_status_and_visible_failures.py`, INT = `test_interim_report_ties_and_standalone_quarters.py`, CR = `test_report_checks_independent_recalculation.py`, PJ = `test_annual_fcf_projected_years_start_from_a_validated_year.py`, PJR = `test_annual_fcf_projected_years_independent_recalculation.py`, VAL = `test_fcf_valuation_five_years_and_terminal_value.py`, VALR = `test_fcf_valuation_independent_recalculation.py`, MV = `test_equity_market_value_from_price_and_anchored_shares.py`, Y = `test_equity_fcf_yield_and_every_withholding_reason.py`, YR = `test_equity_fcf_yield_independent_recalculation.py`.

### 1a. First-delivery scope (requirements.md lines 71 to 80)

It defers two clauses and narrows two:
- **Deferred:** the historical yield series in 4.2; the projected peer comparison in 5.3.
- **Narrowed:** the attribution in 4.3, fixture only; the trailing twelve-month period in 4.5, meaning the latest completed fiscal year.

The design (design-annual-fcf.md section 1) also puts the forecast yield `issuer_forecast_fcf_yield@1` out of boundary.

### 1b. Matrix

| Section | Claiming tasks (`_Requirements:`) | Proving tests | Status |
|---|---|---|---|
| 1.2 | 5.2 | ONE `test_a_year_no_report_shows_with_its_opening_balances_is_withheld_for_the_missing_same_basis_opening_balance`, ONE `test_a_year_without_a_same_basis_opening_balance_withholds_every_output_with_that_reason`; three and five years in CALC `test_an_actual_year_of_the_example_gives_its_operating_cash_flow_fcf_and_fcf_after_stock_compensation_cost` and `test_a_projected_year_of_the_example_gives_its_fcf_and_carries_net_borrowing_unchanged` | **Partly.** Opening-balance clause and the 3+5 horizon are covered. Display, labelling, visible gaps and the partial-year label are presentation. No task names them. |
| 1.3 | 1.2, 1.4, 3.1, 3.2, 4.2, 4.3, 5.2, 6.1, 6.4 | STAT `test_every_figure_carries_its_fiscal_year_and_report_and_the_publication_date_only_when_supplied`, EX `test_actual_house_lines_carry_name_kind_sign_period_and_report`, ANCH `test_a_value_keeps_the_sign_the_report_prints`, LINE `test_a_line_that_differs_from_its_anchor_fails_the_line_check_and_the_year_keeps_its_fcf`, `test_resolved_input_contracts.py::test_v2_snapshot_requires_cutoff_and_rejects_rows_published_after_it`, `test_predecessor_rows.py::test_a_v2_parent_citing_information_after_the_decision_instant_is_refused` | **Covered** at calculation-core level. The provider-field mapping is the later acquisition revision. |
| 1.5 | 5.2, 6.5 | INT `test_the_first_quarter_and_half_year_pair_ties_and_the_standalone_second_quarter_is_15`, `test_the_basis_is_the_one_the_reports_state_and_is_never_read_off_the_amounts`, `test_a_gap_between_two_reports_is_rejected_with_both_named`; ONE `test_a_restated_prior_year_row_from_a_later_report_is_kept_apart_as_a_prior_version`, `test_with_publication_dates_the_report_published_later_is_the_latest` | **Covered.** The last sentence (restatement by publication date) is deferred with the 4.2 series. |
| 2.2 | 5.3, 6.3 | CALC `test_an_actual_year_of_the_example_gives_its_operating_cash_flow_fcf_and_fcf_after_stock_compensation_cost`, `test_each_named_movement_is_taken_out_of_the_balance_change`; OCF `test_the_example_ties_at_code_zero_with_the_named_items_and_misses_by_three_three_and_two_without` | **Partly.** Only the first sentence (income to operating cash flow). No test of opening cash to closing cash with investing, financing and FX, or of restricted cash. |
| 2.5 | 6.2, 6.3, 6.4 | STAT `test_a_residual_beyond_the_band_by_the_smallest_amount_is_not_validated`, `test_year_two_without_its_acquisition_note_fails_the_comparison_by_twelve_and_keeps_fcf_of_47`, `test_a_year_without_anchors_is_calculated_not_validated_and_keeps_every_calculated_figure`; OCF `test_nothing_absorbs_a_residual_and_the_terms_reproduce_it`; HLR `test_a_provider_lump_of_other_non_cash_items_is_refused` | **Covered** |
| 3.2 | 7 | PJ `test_year_one_from_a_last_actual_year_that_is_not_validated_is_withheld_with_that_reason`, `test_a_projection_without_its_owner_withholds_the_year`, `test_year_one_with_another_opening_balance_than_the_history_closed_with_is_withheld` | **Partly.** Start-from-reconciled-balances and ownership are covered. The driver clauses (sales growth to revenue, cost to margin, collection to balances) are the requirement 3 design. |
| 3.4 | 3.3 | `test_predecessor_rows.py::test_a_forecast_parent_is_dated_at_the_childs_cutoff_with_the_forecast_period_in_its_context`, `test_parent_period_and_scenario_distinguish_predecessors`; `test_analysis_revision_contracts.py::test_a_revision_holds_at_most_base_upside_and_downside` | **Partly.** Foundations only: carriers for scenarios. No test carries a driver change through years, statements, yields and finding; no cash-minimum or financing-need logic. |
| 3.6 | 5.3 | CALC `test_cash_settled_awards_are_added_back_as_expense_and_deducted_when_paid`, `test_fcf_after_stock_compensation_cost_equals_fcf_when_the_report_has_no_stock_compensation`; HLR `test_a_line_that_is_simply_absent_withholds_and_is_not_read_as_zero` | **Partly.** Stock-compensation add-back and the after-cost figure are covered. The share-count, issuance and buyback clauses are out of boundary (design section 1). |
| 4.1 | 3.4, 4.2, 4.3, 5.1, 5.3, 6.1, 6.4, 7 | CALC `test_every_calculated_output_equals_the_builders_expected_figure`, `test_fcf_is_the_plain_sum_of_its_outputs_in_statement_sign`; PJ `test_a_projected_year_of_the_example_gives_every_figure_of_the_example_document_and_verifies`; ANCH `test_a_field_or_source_that_names_a_regulator_filing_is_refused` | **Covered for the three new methods.** "No SEC or EDGAR source" is open for the legacy v1 records and `contracts/equity_capture.py` (task 12, not approved). |
| 4.2 | 9.2 | Y `test_the_yield_is_dated_at_the_observation_date_of_its_denominator`, `test_of_two_completed_years_the_later_is_read`, `test_fcf_in_another_currency_than_the_market_value_withholds_the_yield_alone`, `test_fcf_that_is_not_after_interest_is_never_paired_with_the_equity_market_value` | **Partly.** Only the current-screen clause. The historical series, retrospective label and forecast yield are deferred. |
| 4.3 | 5.1, 5.3, 6.4, 9.2, 9.3 | CALC `test_negative_fcf_is_a_result`, `test_a_genuine_zero_fcf_is_a_result`; Y `test_a_nonpositive_market_value_withholds_the_yield_alone`; YR `test_a_change_of_price_alone_is_attributed_to_the_equity_market_value`, `test_a_new_fiscal_year_at_an_unchanged_price_is_attributed_to_the_numerator` | **Covered.** Attribution is the fixture helper only (decision 98); "unsupported historical availability" is deferred with the series. |
| 4.4 | 5.4, 6.2, 6.6, 9.2, 9.3 | AFR `test_a_rerun_with_only_the_issuer_listing_and_bundle_replaced_is_identical_apart_from_identifiers`, `test_fcf_altered_by_one_unit_in_a_test_double_leaves_the_year_unverified`; Y `test_a_missing_market_value_still_shows_parent_fcf` | **Covered** per method. The cross-method identifier swap is task 10.1. |
| 4.5 | 3.2, 3.4, 6.5, 9.1, 9.2 | Y `test_the_example_year_three_yield_is_parent_fcf_over_the_equity_market_value`, `test_a_loss_year_leaves_the_noncontrolling_share_undefined`, `test_a_year_that_ends_after_the_observation_date_is_incomplete`; INT `test_the_first_quarter_and_half_year_pair_ties_and_the_standalone_second_quarter_is_15` | **Partly.** The current equity yield is covered. The replay clause waits for task 11.2; the forecast identity and historical series are deferred. |
| 4.6 | 8.1, 8.2 | VAL `test_the_example_gives_the_terminal_value_the_present_values_and_the_equity_value`, `test_a_fault_in_the_projected_years_withholds_the_whole_valuation_with_its_reason` [a cash flow whose basis does not pair with the cost of equity; a cash flow without a basis tag]; VALR `test_the_reference_gives_the_examples_figures_by_rolling_back_one_year_at_a_time` | **Covered.** WACC is out of boundary. |
| 6.1 | 1.3, 2.5, 3.3 | `test_resolved_result_contracts.py::test_v2_run_round_trips_with_the_context_of_each_output`; `test_predecessor_chain.py::test_a_two_child_chain_yields_a_verified_child_whose_trace_cites_the_predecessor_row`; CALC `test_every_calculated_output_has_one_trace_entry_that_cites_rows_of_the_house_line_table` | **Partly.** Foundations only; navigation is presentation. |
| 6.3 | 1.5, 2.3, 3.1 | `test_analysis_revision_contracts.py::test_standing_distinguishes_current_superseded_failed_and_stale`, `test_failed_refresh_keeps_partial_children_and_no_finding`; `test_v2_run_store_separation.py::test_v2_run_saves_and_reopens_under_its_owner_with_every_context` | **Partly.** Foundations only; recompute of views is presentation. |
| 6.4 | 1.1, 4.1 (10.1, 10.2 pending) | Per method: AFR `test_the_three_actual_years_verify_with_the_examples_operating_cash_flow_and_fcf`, VALR `test_every_output_of_the_example_valuation_is_verified_by_the_independent_recalculation`, YR `test_every_output_of_the_example_yield_is_verified_by_the_independent_recalculation` | **Partly.** Issuer-neutral tables are verified per method. The integrated run is task 10.1; the real issuer and peers are "Not in this plan". |
| 6.5 | 1.2, 1.3, 2.1, 2.2, 2.3, 2.5, 2.6, 3.2, 3.3, 3.5, 5.4, 6.6, 8.2, 9.3 | `test_chapter_row_contracts.py::test_policy_exception_never_resolves_an_arithmetic_mismatch`; `test_v2_run_output_context.py::test_perturbed_reference_withholds_the_value_and_keeps_the_stated_context`; AFR `test_each_output_altered_by_one_unit_is_refused_and_the_others_stay_verified`; YR `test_a_reason_the_method_omits_leaves_the_run_unverified` | **Covered** |
| 5.1, 5.5, 5.6 | 1.5, 3.3 (outside the requested set) | `test_analysis_revision_contracts.py::test_peer_entry_keeps_inclusion_apart_from_eligibility`, `test_finding_links_the_separating_factor_benchmark_and_spread` | Foundations only, as tasks.md declares. |
| 5.7 | 9.1 (outside the set) | MV `test_two_listed_classes_are_each_valued_at_their_own_closing_price`, `test_an_unlisted_class_is_valued_at_its_ratio_times_the_listed_class_price` | **Partly.** Share-count side only; no equity-to-enterprise bridge. |
| 6.6 | 2.4 (outside the set) | `test_shared_capacity_gate.py::test_a_running_child_on_one_executor_refuses_the_other_until_it_finishes` | **Nominal.** Stale observations and restore after recreation are untested. |

### 1c. Gaps

- **Sections no task claims, within the requested set:** 1.1, 1.4, 2.1, 2.3, 2.4, 3.1, 3.3, 3.5, 6.2. All are listed under "Not in this plan" as awaiting their own design revision. None is an undisclosed gap.
- **Task lines that name a section the tests do not touch:** 2.4 names 6.6 (its tests cover only the capacity gate); 3.4 names 4.1 and 4.5 (its tests run the legacy `issuer_fcf_yield@1`, not the confirmed method; the breadth map labels this evidence "legacy factor"); 6.2 names 4.4 (its file has no identifier-swap or recalculation test).
- **Claimed but only partly covered and not declared as awaiting design:** 2.2 (second sentence) and 3.2.

## Appendix B: owner decisions against tests at 149cbb7

| D | Rule | Pinning test, or status |
|---|---|---|
| 1 | validated only against the issuer's report figures | STAT `test_a_year_without_anchors_is_calculated_not_validated_and_keeps_every_calculated_figure`; ANCH `test_a_receipt_hash_review_or_approval_field_is_refused_in_a_figure_and_at_the_top` |
| 2 | latest report supplied; date optional | STAT `test_every_figure_carries_its_fiscal_year_and_report_and_the_publication_date_only_when_supplied`; MV `test_of_two_reports_the_latest_supplies_the_share_count_and_its_date_is_shown`. Historical point-in-time half has no method (deferred). |
| 3 | working capital as balance change; movements enter FCF | CALC `test_each_named_movement_is_taken_out_of_the_balance_change`; AFR `test_each_named_movement_is_a_cash_effect_of_its_own_and_verifies` |
| 4 | capex; acquisitions shown | CALC `test_acquisitions_disposals_and_discontinued_operations_are_shown_and_never_enter_fcf` |
| 5 | lease principal deducted | CALC `test_finance_lease_principal_is_deducted` |
| 6 | named add-backs only; write-down stays in change | HLR `test_a_provider_lump_of_other_non_cash_items_is_refused`; CALC `test_a_working_capital_write_down_is_shown_and_never_added_back` |
| 7 | noncontrolling interests | Y `test_the_example_year_three_yield_is_parent_fcf_over_the_equity_market_value`; VAL `test_the_value_of_noncontrolling_interests_is_deducted` |
| 8 | net borrowing in valuation only; no defaults | HLR `test_net_borrowing_in_an_actual_year_is_read_and_never_enters_the_cash_effects`; VAL `test_a_missing_or_unusable_stated_input_withholds_the_whole_valuation_and_names_it` |
| 9 | failed check keeps FCF and residual; yield withheld | STAT `test_year_two_without_its_acquisition_note_fails_the_comparison_by_twelve_and_keeps_fcf_of_47`; Y `test_a_status_other_than_one_withholds_the_yield_and_leaves_parent_fcf_shown` |
| 10 | year one from a validated year | PJ `test_year_one_from_a_last_actual_year_that_is_not_validated_is_withheld_with_that_reason` |
| 11, 12 | process | not applicable |
| 13 | taxes | OCF `test_the_named_items_never_change_fcf`; HLR `test_a_two_direction_line_is_read_in_either_sign` |
| 14 | annual anchors only | INT `test_a_year_without_annual_anchors_is_not_validated_by_interim_anchors_that_tie`; INT `test_no_module_of_the_annual_method_imports_the_interim_ties` |
| 15 | US GAAP finance leases | CALC `test_finance_lease_principal_is_deducted`; HLR `test_a_cash_cost_or_a_cost_that_stays_in_net_income_is_refused_under_a_non_cash_name` |
| 16 | loss year | Y `test_a_loss_year_leaves_the_noncontrolling_share_undefined` |
| 17 | anchor file | ANCH `test_each_example_file_parses_to_exactly_the_builder_anchor_rows` |
| 18 | stock compensation | CALC `test_an_actual_year_of_the_example_gives_its_operating_cash_flow_fcf_and_fcf_after_stock_compensation_cost` |
| 19 | equity yield definition | Y `test_parent_fcf_states_its_fiscal_year_currency_scale_and_basis` |
| 20 | legacy SAP SEC dating removed | not built (task 12.1, not approved) |
| 21 | publication date when supplied; prior version | ONE `test_a_restated_prior_year_row_from_a_later_report_is_kept_apart_as_a_prior_version` |
| 22 | issuer-neutral acceptance first | per method (AFR `test_the_three_actual_years_verify_with_the_examples_operating_cash_flow_and_fcf`, VALR `test_every_output_of_the_example_valuation_is_verified_by_the_independent_recalculation`, YR `test_every_output_of_the_example_yield_is_verified_by_the_independent_recalculation`); the chain is task 10.1; the real issuer is not in this plan |
| 23 | rounding unit | LINE `test_each_band_ends_exactly_at_its_bound_in_the_rounding_unit` |
| 24 | valuation date | VAL `test_each_output_states_currency_scale_period_and_the_valuation_date` |
| 25 | no SEC source | ANCH `test_a_field_or_source_that_names_a_regulator_filing_is_refused` for the new methods; legacy records and the `regulator` channel wait for task 12 |
| 26 | FCF before stock-compensation cost | VAL `test_the_method_reads_exactly_the_lines_the_builder_puts_into_the_valuation_tables`; Y `test_the_example_year_three_yield_is_parent_fcf_over_the_equity_market_value` |
| 27 | market value; provider capitalization compared | MV `test_a_provider_capitalization_that_differs_leaves_the_market_value_unchanged` |
| 28 | gross capex | CALC `test_asset_sale_proceeds_are_shown_and_capex_stays_gross` |
| 29 | required and optional lines | HLR `test_a_line_that_is_simply_absent_withholds_and_is_not_read_as_zero`; HLR `test_a_line_stated_absent_is_read_as_zero_and_cites_no_row` |
| 30 | excess cash | VAL `test_without_an_excess_cash_input_nothing_is_added_and_the_result_says_so` |
| 31 | preferred equity | VAL `test_preferred_equity_is_deducted_when_the_issuer_has_any`; VAL `test_the_example_states_how_excess_cash_was_determined_and_that_there_is_no_preferred_equity` |
| 32 | discontinued operations | CALC `test_acquisitions_disposals_and_discontinued_operations_are_shown_and_never_enter_fcf` |
| 33 | share outside 0 to 1 | Y `test_a_noncontrolling_profit_below_zero_or_above_net_income_is_outside_the_range` |
| 34 | scope | not applicable |
| 35 | latest report without dates | ONE `test_an_annual_report_ranks_after_an_interim_report_of_the_same_period_end` |
| 36 | payout in full | VAL `test_the_example_gives_the_equity_cash_flows_and_the_year_six_cash_flow_exactly`; VALR `test_a_changed_discount_step_in_a_test_double_leaves_the_run_unverified` |
| 37 | cash-settled awards | CALC `test_cash_settled_awards_are_added_back_as_expense_and_deducted_when_paid` |
| 38 | share classes | MV `test_an_unlisted_class_without_its_ratio_withholds_the_market_value_and_names_the_class` |
| 39 | capture labels | `test_resolved_input_contracts.py::test_mislabelled_report_and_projection_rows_are_refused` |
| 40 | `as_of` on balances | ANCH `test_a_file_that_cannot_be_read_truthfully_is_refused_with_its_reason` [balance without a date; balance date on a flow; share count without a date] |
| 41 | named items; status code | OCF `test_the_example_ties_at_code_zero_with_the_named_items_and_misses_by_three_three_and_two_without`; STAT `test_only_the_values_one_and_zero_are_ever_stated_as_a_status` |
| 42 | statement sign | HLR `test_a_one_direction_line_with_the_other_sign_withholds_and_is_not_flipped`; HLR `test_a_row_whose_declared_kind_is_not_the_kind_of_its_line_withholds_with_the_line_named` |
| 43 | terminal year | VAL `test_cash_paid_for_cash_settled_awards_in_year_five_is_deducted_in_year_six`; VAL `test_repayments_lower_the_debt_the_terminal_year_borrows_against` |
| 44 | absent lines per line | EX `test_every_line_that_can_enter_fcf_or_the_yield_has_a_row_or_a_stated_absence` |
| 45 | synthetic labels; midnight UTC | EX `test_actual_house_lines_default_to_provider_rows_and_anchors_are_issuer_report_rows`; EX `test_a_supplied_publication_date_is_carried_at_midnight_utc_and_a_later_report_is_refused` |
| 46 | named item not printed | OCF `test_an_item_the_report_is_stated_not_to_print_counts_as_zero`; OCF `test_reported_operating_cash_flow_stated_absent_is_still_missing` |
| 47 | wrong sign on shown-only line | HLR `test_a_shown_only_line_never_withholds_whatever_its_sign_or_declared_kind` |
| 48 | restated year stays not validated | LINE `test_a_year_read_from_a_later_annual_report_does_not_tie_to_anchors_under_that_report_s_identity`; STAT `test_a_year_read_from_another_report_than_its_own_annual_report_is_never_validated` |
| 49 | direction of named items | OCF `test_each_term_with_its_sign_turned_moves_the_residual_as_the_identity_says` |
| 50 | write-down shown only | LINE `test_a_negative_write_down_never_ties_and_a_charge_ties` |
| 51 | period incomplete | Y `test_a_period_that_is_not_a_full_fiscal_year_by_its_label_is_incomplete`; Y `test_a_year_that_ends_after_the_observation_date_is_incomplete` |
| 52 | support modules | structure; `test_storybook_inventory.py::test_annual_fcf_modules_exist_as_measured_packaged_production_files` |
| 53 | issuer of supplied rows | HLR `test_a_row_of_another_issuer_withholds_with_the_line_named`; AFR `test_rows_of_another_issuer_or_fiscal_period_have_no_reference_figure` |
| 54 | latest complete report | ONE `test_a_later_partial_report_leaves_the_year_read_from_the_complete_original`; ONE `test_two_incomplete_reports_give_the_missing_lines_of_the_latest_one` |
| 55 | publication date before cycle | ONE `test_with_publication_dates_the_report_published_later_is_the_latest`; ONE `test_a_publication_date_on_one_report_only_leaves_the_order_to_the_report_cycle` |
| 56 | 350 to 380 days | ONE `test_flows_that_do_not_cover_one_fiscal_year_withhold_with_the_period_named`; ONE `test_a_leap_year_a_53_week_year_and_the_bounds_are_read` |
| 57 | later full report not passed over | ONE `test_a_later_full_report_whose_absent_lines_are_not_stated_withholds_with_that_report_named` |
| 58 | dates among complete reports | ONE `test_a_full_report_published_before_the_report_the_statements_name_is_no_later_report` |
| 59 | one projection per table | ONE `test_two_assumption_identities_in_a_projected_year_withhold_with_both_named` |
| 60 | reserved names | HLR `test_the_reserved_names_are_the_seven_of_the_owner_decision`; HLR `test_a_cash_cost_or_a_cost_that_stays_in_net_income_is_refused_under_a_non_cash_name` |
| 61 | figure the result cannot state | CALC `test_an_exact_sum_of_more_than_38_significant_digits_is_withheld_and_never_rounded` |
| 62 | any reading fault withholds the year | CALC `test_a_fault_of_the_reading_withholds_every_output_with_the_reason_naming_its_cause` |
| 63 | 38 significant digits | VAL `test_a_quotient_is_stated_to_the_38_significant_digits_the_result_can_carry`; VAL `test_the_equity_value_is_shown_when_the_present_values_differ_in_magnitude` |
| 64 | tolerance with the binding | VALR `test_sums_are_compared_exactly_and_quotients_within_the_declared_tolerance`; CR `test_the_reference_binds_the_five_check_outputs_without_a_tolerance` |
| 65 | rate bounds | VAL `test_a_missing_or_unusable_stated_input_withholds_the_whole_valuation_and_names_it` [a cost of equity of zero; growth below minus 100 percent]; VAL `test_growth_at_or_above_the_cost_of_equity_withholds_the_terminal_value_and_what_rests_on_it` |
| 66 | negative debt; zero borrows nothing | VAL `test_a_negative_debt_at_the_end_of_year_five_withholds_the_year_six_cash_flow_under_growth_with_g` (zero-debt case at lines 601 to 605) |
| 67 | evidence for a withheld year | AFR `test_rows_of_another_issuer_or_fiscal_period_have_no_reference_figure`; VALR `test_a_fault_only_the_method_judges_leaves_the_references_figure_in_the_evidence_as_a_mismatch` |
| 68 | TOML reader; opens no file | holds in code (`tomllib.loads(text)`, no `open(` at `anchor_file.py:140`); no literal test at this commit |
| 69 | one publication date per file | ANCH `test_two_publication_dates_in_one_file_are_refused_with_the_field_and_the_dates` |
| 70 | regulator text heuristic | ANCH `test_a_field_or_source_that_names_a_regulator_filing_is_refused`; ANCH `test_letters_and_digits_around_a_form_type_do_not_name_a_filing` |
| 71 | valuation reference tolerance | VALR `test_a_quotient_altered_by_just_more_than_the_tolerance_is_refused_and_by_just_less_is_accepted` |
| 72 | valuation withholds rows of another listing | mixed case pinned: VAL `test_a_fault_in_the_projected_years_withholds_the_whole_valuation_with_its_reason` [rows of another listing]; all-foreign tables unpinned on the method side at this commit (task 10.1); reference side pinned by VALR `test_rows_of_another_listing_than_the_snapshots_own_have_no_reference_figure` |
| 73 | anchors of another issuer | LINE `test_a_year_whose_anchors_are_all_another_issuer_s_has_no_anchor_and_one_fault` |
| 74 | stated absent and anchored | LINE `test_an_anchor_for_a_line_stated_absent_contradicts_the_statement`; LINE `test_a_named_non_cash_item_anchored_while_the_other_items_are_stated_absent_is_a_fault` |
| 75 | stated absence not admitted | LINE `test_a_stated_absence_of_a_figure_that_admits_none_beside_its_anchor_is_a_fault`; LINE `test_a_stated_absence_for_a_line_shown_beside_fcf_is_ignored` |
| 76 | scale mirror | LINE `test_anchors_at_another_scale_than_the_rounding_unit_are_a_fault_of_the_year`; LINE `test_a_rounding_unit_whose_value_is_not_one_is_no_fault_at_the_anchors_scale` |
| 77 | band of the comparison | OCF `test_the_band_counts_every_rounded_figure_of_the_identity` |
| 78 | cash interest in operating | deferred to the first real case; no test by design |
| 79 | anchors labelled `issuer_report` | LINE `test_a_year_whose_anchors_are_all_provider_rows_has_no_anchor_and_one_fault` |
| 80 | interim basis | INT `test_the_basis_is_the_one_the_reports_state_and_is_never_read_off_the_amounts` |
| 81 | mixed chain rejected | INT `test_a_cumulative_pair_followed_by_a_standalone_quarter_is_rejected_as_different_bases` |
| 82 | interim rounding units | INT `test_a_residual_that_reports_of_different_rounding_units_judge_differently_is_not_judged`; INT `test_a_cumulative_chain_may_name_its_own_latest_report_as_the_total` |
| 83 | provider capitalization as its own output | MV `test_the_provider_capitalization_is_compared_and_its_difference_shown`; Y `test_no_provider_capitalization_reaches_parent_fcf_the_yield_or_their_traces` |
| 84 | share count after observation date | MV `test_a_share_count_dated_after_the_observation_date_withholds_every_market_output` |
| 85 | classes follow latest report | MV `test_a_class_only_an_earlier_report_counts_withholds_the_market_value_and_is_named`; MV `test_statements_bound_to_another_report_than_the_latest_withhold_the_market_value` |
| 86 | price label; zero price | MV `test_a_closing_price_under_another_label_than_a_market_source_is_not_read`; MV `test_a_closing_price_of_zero_is_a_fault_that_names_its_class` |
| 87 | both codes stated and tied | STAT `test_a_comparison_code_withheld_alone_keeps_the_year_from_validating_while_the_line_code_is_stated`; CR `test_a_year_is_validated_only_with_both_codes_stated_and_tied` |
| 88 | currencies differ whenever it applies | Y `test_fcf_in_another_currency_than_the_price_is_returned_beside_a_class_that_cannot_be_valued`; YR `test_currencies_differ_is_decided_from_the_fcf_row_and_every_price_that_can_value_a_class` |
| 89 | every design reason survives | Y `test_a_long_parent_reason_crowds_out_no_reason_of_the_share_the_period_or_the_market_value`; Y `test_one_long_reason_without_a_design_phrase_is_shortened_and_not_left_out` |
| 90 | excess-cash statement | PJ `test_a_projection_that_does_not_state_how_it_treats_interest_on_excess_cash_withholds_the_year` |
| 91 | no forecast skips the start check | PJ `test_a_projected_year_that_opens_before_the_effective_date_is_withheld`; PJR `test_the_reference_has_no_figure_for_a_forecast_that_would_skip_the_start_check` |
| 92 | account set in single units | PJ `test_the_closing_figure_is_compared_in_single_units_whatever_scale_it_is_stated_at` |
| 93 | owner and author exist | PJ `test_a_projection_without_its_owner_withholds_the_year`; PJ `test_an_owner_that_is_no_authored_text_withholds_the_year` |
| 94 | one assumption set on the valuation date | unpinned at this commit; task 10.1 |
| 95 | `last_actual_year` rows of another listing | unpinned at this commit; task 10.1 |
| 96 | totals only | PJ `test_an_account_set_that_changes_within_an_unchanged_total_is_not_detected` |
| 97 | no dot in a class name | MV `test_a_share_class_named_with_a_dot_is_refused_and_named_wherever_it_is_named`; YR `test_a_share_class_named_with_a_dot_is_refused_with_it_named_and_leaves_the_reference_no_figure` |
| 98 | attribution in tests | YR `test_a_change_of_price_alone_is_attributed_to_the_equity_market_value`; YR `test_a_new_fiscal_year_and_a_new_price_are_attributed_to_both_with_their_joint_effect` |
| 99 | share-count note format | MV `test_the_share_count_carries_the_balance_date_and_the_report_it_was_typed_from`; YR `test_a_share_count_note_with_another_wording_is_refused` |
| 100 | price row of any day names a class | MV `test_a_class_with_a_price_and_no_share_count_withholds_with_market_value_missing`; YR `test_a_price_row_of_another_day_still_names_a_class_without_a_share_count` |
| 101 | two periods on the latest date | partly: Y `test_two_periods_that_end_on_one_date_are_not_ordered_by_the_method` asserts no figure and the three names; it does not assert that "FCF withheld" is absent |
| 102 | refused price row currency not compared | partly: YR `test_a_share_class_named_with_a_dot_is_refused_with_it_named_and_leaves_the_reference_no_figure` [price-row-in-another-currency-with-a-dot] asserts naming and agreement only; nothing asserts that "currencies differ" is absent. The rule is implemented at `equity_fcf_yield_inputs.py` lines 269 to 277 |
| 103 | ratio beside a refused dotted one | MV `test_a_ratio_name_with_a_dot_is_refused_beside_a_second_ratio_of_the_class` |

Unpinned by the plan and not counted as gaps: 20 (task 12.1), 72, 94, 95 (task 10.1), 78 (first real case).

## Appendix C: changes since the audit at 149cbb7

| Item | State after task 10.1 |
| --- | --- |
| Decision 72 | Built in the valuation; pinned by `test_fcf_valuation_withholds_rows_of_another_listing.py` and by the chain |
| Decision 94 | Asserted on the chain: one version and effective date for the five projected sets, equal to FY2025's period end and the valuation date |
| Decision 95 | Built in the projection and its reference; pinned by `test_forecast_year_one_refuses_a_predecessor_row_of_another_listing.py` and by the chain |
| Decision 104 | New; the limit of the test of condition 2 is stated by a test in `test_the_disproof_conditions_of_the_calculation_core.py` |
| Decisions 101 and 102 | Now pinned literally (`test_equity_fcf_yield_independent_recalculation.py`) |
| Decision 68 | Now pinned literally (`test_anchor_file_parsing.py`: the parser opens no file) |
| Requirement 6.4 | Covered on supplied tables by the chain; the real issuer is not in this plan |
| Requirement 4.4 | The identifier swap now runs across all three methods (disproof condition 1) |
| Group headers 4, 5, 6, 8, 10 of the task plan | Checked |
| The breadth map | Names 27 executed test files for requirements 4.1 to 4.6; status partial |
