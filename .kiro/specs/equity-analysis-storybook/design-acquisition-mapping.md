# Acquisition and provider-to-house-line mapping design revision

**Status: Draft for owner review (2026-12-12).** Not yet independently reviewed or approved; no task plan or production code is authorized by this draft.

**Conclusion and next action.** This revision designs build step 8 of [design-annual-fcf.md](design-annual-fcf.md#11-proposed-build-order) (requirement 6.4) under owner decisions 117 to 120: acquiring historical financial statements and listed market prices from QOpenBB's installed FMP data-API routes into frozen `equity_evidence@2` bundles, loading plain TOML anchor and report-disclosure supplement files into the same bundle, mapping raw provider fields to `issuer_annual_fcf@1` house lines at slice resolution, and validating the first real placeholder issuer (**SAP SE**, `SAP.DE`, IFRS, EUR million) against figures typed from SAP SE's own Integrated Reports. It moves **zero** frozen contract families (`equity_evidence@2`, `modeling_v2_inputs@2`, `modeling_v2_results@2`, `equity_revision@1`), leaves [`contracts/modeling/v2/`](../../../contracts/modeling/v2/manifest.json) and all 14 adopted v1 payload documents byte-identical, uses zero SEC or EDGAR sources, and makes zero live FMP requests until a separate task plan with a bounded send cap is approved.

**Next action for the owner:** review this draft (or request an independent fresh-context design review first) and approve it before task generation.

---

## 1. Scope, owner decisions 117 to 120, and frozen boundaries

This design covers requirements 1.1 to 1.5, 4.1 and 6.4 of [requirements.md](requirements.md) for the installed v2 annual FCF, valuation and equity-yield methods. It implements four owner decisions recorded on 2026-12-12:

| Decision | Choice | Design consequence |
| --- | --- | --- |
| **117** | Placeholder issuer: **SAP SE (`SAP.DE`)** | First real-issuer acceptance case uses SAP SE (IFRS, EUR million, XETRA `Europe/Berlin`, three completed fiscal years plus prior opening balance) validated against anchors from SAP SE's own Integrated Reports. All acquisition and mapping code stays issuer-neutral; swapping identifiers must reproduce identical numerical outputs. |
| **118** | Provider granularity gap: **FMP 1:1 mapping + explicit report-disclosure supplements** | Map only unambiguous 1:1 FMP standardized fields into `house_lines`, drop/refuse all provider aggregates and calculated fields (decision 104), and allow explicit footnote-only / provider-unsplit disclosure lines from separate plain TOML supplement files (`statement="note"`, `capture="issuer_report"`). Strict disjointness prevents circular validation. |
| **119** | Mapping execution point: **at slice resolution** | `EvidenceBundle` (`equity_evidence@2`) stores raw `ProviderFact` records and parsed `IssuerReportFact` records. A versioned mapping adapter translates raw `ProviderFact` records to house-line `ObservationV2` rows when resolving `house_lines` for `issuer_annual_fcf@1`. **Zero frozen contracts move.** |
| **120** | Live FMP policy: **offline design first** | Zero live FMP requests during design or offline tests. Live characterization and capture for `SAP.DE` require a separately approved task plan with an explicit bounded send cap (proposed ceiling: 12 sends in Section 5.3). |

### Frozen invariants preserved

- **Zero contract bumps:** `equity_evidence@2` (`bae5b10a6beedbb77fc716b2bc79dc3e4e820726bf56f43f7f971c940ee40825`), `modeling_v2_inputs@2`, `modeling_v2_results@2`, `equity_revision@1` and `contracts/modeling/v2/` remain unchanged.
- **v1 untouched:** Public `/modeling/v1`, all 53 pinned v1 modeling files (`V1_MODULES`, including `service/acquisition.py` and `service/acquisition_http.py`), and all 14 adopted v1 payload documents remain byte-identical to `50020c7`. Only the v1 modeling source pin (`source_revision`) re-adopts after modeling-service commits.
- **No SEC or EDGAR sources (decisions 25 and 34):** No acquisition, mapping, anchor or verification file reads, stores or mentions SEC, EDGAR, SEC form names, accession numbers or `cik`. FMP responses include a `cik` key; the acquisition adapter ignores it completely so [`tests/factors/test_no_sec_sources_in_fcf_work.py`](../../../tests/factors/test_no_sec_sources_in_fcf_work.py) stays zero-hit.

### Out of scope for this revision

- Balance-sheet cash/schedule reconciliation (requirement 2, decision 106).
- Forecast driver models producing `analyst_projection` rows (requirement 3, decision 107).
- Peer benchmarks and enterprise-value bridges (requirement 5).
- Presentation, `equity_revision@2` and Workspace widgets (requirement 6).
- FMP Batch C as-reported endpoints (`.kiro/specs/market-data-integrations/fmp-expansion-c-design.md`, separate spec).
- Interim statement live acquisition (annual real-issuer validation lands first; `interim_derivation.py` stays deferred until an interim real-issuer case is designed).

---

## 2. Allowlisted FMP acquisition into `equity_evidence@2`

New modules: `services/data-api/qopenbb_data/modeling/service/issuer_acquisition.py` and `services/data-api/qopenbb_data/modeling/service/issuer_acquisition_http.py`. Neither modifies the pinned v1 `acquisition.py` or `acquisition_http.py`.

### 2.1 Allowlisted installed data-API routes

The acquisition service calls only the local configured data-API origin (`http://` or `https://`, validated like `acquisition._valid_origin`) using explicit `provider=fmp` queries on five installed routes:

| Dataset | Installed REST route | Required query parameters | Purpose in `EvidenceBundle` (`equity_evidence@2`) |
| --- | --- | --- | --- |
| Company profile | `/api/v1/equity/profile` | `provider=fmp`, `symbol=<sym>` | Listing identity, exchange, `trading_currency`, sector/industry classification (for requirement 1.4 refusal), and fallback check on symbol/listing consistency. |
| Annual income statement | `/api/v1/equity/fundamental/income` | `provider=fmp`, `symbol=<sym>`, `period=annual`, `limit=<n>` (`n >= 4`, default `5`) | Raw `income_statement` `ProviderFact` rows for 3 completed fiscal years plus prior fiscal year end for `period_start` derivation. |
| Annual balance sheet | `/api/v1/equity/fundamental/balance` | `provider=fmp`, `symbol=<sym>`, `period=annual`, `limit=<n>` (`n >= 4`, default `5`) | Raw `balance_sheet` `ProviderFact` stock rows for 3 completed fiscal years plus the opening balance date of year 1 (`FY-3` end). |
| Annual cash flow | `/api/v1/equity/fundamental/cash` | `provider=fmp`, `symbol=<sym>`, `period=annual`, `limit=<n>` (`n >= 4`, default `5`) | Raw `cash_flow` `ProviderFact` rows for 3 completed fiscal years. |
| Daily historical prices | `/api/v1/equity/price/historical` | `provider=fmp`, `symbol=<sym>`, `start_date=<d-7>`, `end_date=<d>` | Closing price (`closing_price.<share_class>`) on `cutoff.observation_date` for each listed share class of the issuer. |
| Historical market cap (optional) | `/api/v1/equity/fundamental/historical_market_cap` | `provider=fmp`, `symbol=<sym>`, `start_date=<d-7>`, `end_date=<d>` | Comparison-only `provider_market_capitalization` on `cutoff.observation_date` (decision 83; never enters `equity_market_value` or `equity_fcf_yield`). |

### 2.2 Transport isolation, exact decoding, and provenance

- **Killable HTTP worker (`issuer_acquisition_http.py`):** Mirrors `acquisition_http.py` with stdlib `urllib`, `ProxyHandler({})`, `_NoRedirect()`, 30-second total deadline per acquisition, 2 MiB max response body per route, zero retries, zero redirects, and safe `AcquisitionError` codes (`invalid_request`, `invalid_response`, `missing_data`, `entitlement`, `throttling`, `timeout`, `cancelled`, `upstream`). No credential, upstream URL secret or remote error body ever enters logs, errors or the bundle.
- **Exact decimal decoding:** Decode JSON numbers directly as `Decimal` (rejecting NaN, Infinity, tokens > 128 chars, duplicate object keys, and nesting > 32) so monetary amounts and prices never pass through binary float.
- **Verbatim provenance on every `ProviderFact`:**
  - `provider = "fmp"`, `endpoint = <installed route>`, `query = <sorted effective query pairs>`, `retrieved_at = <UTC capture time>`, `response_digest = sha256(raw_response_bytes)`.
  - `metric_id = <installed FMP data-model field name>` (for example `net_income_from_continuing_operations`, `accounts_receivables`, `stock_based_compensation`); `original_label = <verbatim FMP wire alias>` (for example `netIncome`, `accountPayables`).
  - `scale = 0`, `unit = "currency"`, `currency = reported_currency` (taken from each statement row's `reported_currency`, never inferred from profile; trading currency from `/profile` applies only to `market` facts).
  - `provider_filing_date` and `provider_accepted_date` stay verbatim strings on `ProviderFact` and **never** populate `published_at`. `published_at` is always `None` on FMP statement facts (decisions 2, 21 and 113).
  - `report_id = f"annual.{period_end.isoformat()}"` and `report_type = "annual"` for annual statement rows; `report_type = None` for `statement = "market"` rows (matching `ProviderFact.validate_fact()`).
  - **Null vs zero preservation:** An explicit numeric `0` in FMP is stored as `Decimal("0")`. A JSON `null` or omitted key produces **no** `ProviderFact` row (null is never turned into zero or into `stated_absent`; see `input-mapping.md`).
  - **Flow `period_start` derivation:** FMP annual statement rows carry `period_ending` (`date`) without `period_start`. From the sorted distinct annual `period_ending` dates across the fetched series, `period_start` of fiscal year `k` is `period_end[k-1] + 1 day`, verified to span 350 to 380 days (decision 56). The earliest row in the series (without a prior year-end in the response) contributes its closing balance sheet as year 1's opening balance and does not emit annual flow facts with a fabricated `period_start`.

### 2.3 Sector eligibility gate (requirement 1.4) and statement readiness (requirement 1.1)

- **Financial-sector refusal:** `issuer_acquisition.py` checks `sector` and `industry` from `/api/v1/equity/profile` against an explicit incompatible-sector table (banks, diversified financial institutions, insurers, REITs and asset managers whose operating working capital and borrowing conventions differ from industrial companies). An incompatible issuer fails closed with a typed refusal naming its observed sector/industry and stating why industrial-company annual FCF is withheld; the refusal does not hard-code any ticker.
- **Listing readiness:** For each `ListingProfile`, `StatementReadiness` for `income_statement`, `balance_sheet` and `cash_flow` is `"ready"` only when at least 3 completed fiscal years (and 4 balance-sheet dates for year 1's opening balance) are present at or before `cutoff.observation_date`; otherwise `"partial"` or `"missing"` with a concrete reason.
- **Multiple listed share classes:** `acquire_bundle(...)` accepts one or more `ListingSpec` entries for an issuer (one per listed share class, each with its own `symbol`, `exchange`, `share_class` and `session_timezone`), fetching closing prices on `cutoff.observation_date` for every listed class so `EvidenceBundle.issuer_market_values(entity_id)` delivers all listed classes to `issuer_equity_fcf_yield@1`.

---

## 3. Anchor and report-disclosure supplement loading (`issuer_anchors.py`)

New module: `services/data-api/qopenbb_data/modeling/service/issuer_anchors.py`.

### 3.1 File layout under `verification/issuer-anchors/<issuer>/`

Both file kinds are plain versioned TOML files under `verification/issuer-anchors/<issuer>/` (already excluded from production size caps as data in `.kiro/complexity/qopenbb.json`):

| File | Statement slot in `EvidenceBundle.report_facts` | Destination slice table | Allowed figures |
| --- | --- | --- | --- |
| `fy<year>.toml` | `statement = "supplementary"` | `anchors` (annual FCF) and `share_counts` (yield, filtered by `shares_outstanding.`) | Report `rounding_unit`, validation anchors for every supplied house line, the five OCF comparison items (`reported_operating_cash_flow`, `finance_cost_added_back`, `dividends_received_investing`, `current_tax_expense`, `income_taxes_paid`), and `shares_outstanding.<class>`. |
| `fy<year>.supplements.toml` (optional) | `statement = "note"` | `house_lines` (merged by `issuer_mapping` only for `provider_unsplit` / `footnote_only` lines) | Footnote-only and provider-unsplit monetary house lines only (for example `da_ppe`, `da_intangibles`, `da_right_of_use`, `capex_ppe`, `capex_intangibles`, `lease_principal`, `net_income_nci`, `noncash_impairment`, `noncash_<named item>`, `owc_movement_*`, `stock_compensation_cash_paid`, `noncash_stock_compensation_cash_settled`). |

### 3.2 Parsing and strict validation rules

- **Single parser:** `issuer_anchors.py` delegates TOML parsing to `models/issuer/anchor_file.py::parse_anchor_file(...)`, then converts the returned `ObservationV2` rows into `IssuerReportFact` instances (setting `statement = "supplementary"` for anchors and `statement = "note"` for supplements). Every file therefore inherits `anchor_file.py`'s closed 7-field schema, decision 69 single publication-date check, and decision 70 defense-in-depth refusal of receipt/hash/review and regulator fields.
- **Supplement restrictions:** A `.supplements.toml` file states top-level `rounding_unit` for `parse_anchor_file` scale and currency checking (not emitted as a `statement = "note"` row), and may not contain `shares_outstanding.*` or any OCF-comparison anchor-only item (`reported_operating_cash_flow`, `finance_cost_added_back`, `dividends_received_investing`, `current_tax_expense`, `income_taxes_paid`). Any forbidden figure in a supplement file fails closed before bundle construction.
- **Disjoint slice selection (zero contract churn):** In `installed_slice_tables()`, `issuer_annual_fcf@1`'s `house_lines` table selects `statements = ("balance_sheet", "income_statement", "cash_flow", "note")` and `captures = ("provider_api", "issuer_report")`, while `anchors` selects `statements = ("supplementary",)` and `captures = ("issuer_report",)`. Because `statements` are disjoint, `SliceTable.overlaps()` returns `False` and `check_plan()` passes with no change to `equity_evidence@2` or `evidence_slice_tables.py`.

---

## 4. Provider-to-house-line mapping at slice resolution (decisions 118 and 119)

New modules:
- `services/data-api/qopenbb_data/modeling/service/issuer_mapping.py` (common mapping engine, anti-circularity guard, FMP combined-total cross-check, opening-balance pairing, dispatcher by `(provider, accounting_standard)`).
- `services/data-api/qopenbb_data/modeling/service/issuer_mapping_ifrs.py` (IFRS 1:1 FMP field map, refused aggregates, unsplit/footnote allowlist).
- `services/data-api/qopenbb_data/modeling/service/issuer_mapping_us_gaap.py` (US GAAP 1:1 FMP field map, refused aggregates, unsplit/footnote allowlist, US GAAP operating-lease non-add-back guard).

### 4.1 Exact FMP standardized field classification

Every field of QOpenBB's installed FMP statement models (`FMPIncomeStatementData`, `FMPBalanceSheetData`, `FMPCashFlowStatementData`) falls into one of four explicit buckets. No unmapped provider field silently enters `house_lines`.

#### Bucket A: Unambiguous 1:1 FMP standardized mappings (`provider_1to1`, `capture = "provider_api"`)

These house lines MUST come from `provider_api` (or `stated_absent` when the issuer's report has no such line). A `statement = "note"` supplement for any Bucket A line is **refused** so a supplement can never hide an altered or missing provider line.

| House line | Kind (`context.basis`) | FMP statement | FMP field (`metric_id`) | Notes and sign rule (decision 42) |
| --- | --- | --- | --- | --- |
| `net_income` | `profit` | `income_statement` | `net_income_from_continuing_operations` (fallback `consolidated_net_income` only when `net_income_from_discontinued_operations` is absent or `0`) | Profit positive, loss negative. If discontinued operations is non-zero and continuing operations is absent, refuse rather than mix discontinued profit into `net_income` (decision 32). |
| `noncash_stock_compensation` | `expense` | `cash_flow` | `stock_based_compensation` | Positive charge; mapped only when not split into cash-settled awards in provider data. |
| `noncash_deferred_tax` | `expense` | `cash_flow` | `deferred_income_tax` | Expense positive, benefit negative. |
| `owc_trade_receivables` | `balance` | `balance_sheet` | `accounts_receivables` (fallback `net_receivables` only when `other_receivables` is absent or `0`, recorded in transformation) | Positive balance; paired with prior-year balance for opening (Section 4.3). |
| `owc_inventories` | `balance` | `balance_sheet` | `inventory` | Positive balance (or `stated_absent` when issuer holds no inventory). |
| `owc_prepaid` | `balance` | `balance_sheet` | `prepaid_expenses` | Positive balance (or `stated_absent` when absent from report). |
| `owc_trade_payables` | `balance` | `balance_sheet` | `accounts_payable` | Positive balance. |
| `owc_accruals` | `balance` | `balance_sheet` | `accrued_expenses` | Positive balance (or `stated_absent` when absent from report). |
| `owc_contract_liabilities` | `balance` | `balance_sheet` | `current_deferred_revenue` | Positive balance (characterization verifies whether issuer prints current-only or current + non-current contract liabilities; if non-current is material on the placeholder issuer, document the exact rule before locking). |
| `acquisitions` | `flow` | `cash_flow` | `acquisitions` | Shown only, never in FCF; cash flow sign (outflow negative). |
| `discontinued_operations` | `profit` | `income_statement` | `net_income_from_discontinued_operations` | Shown only, never in FCF. |

*Live characterization check (Section 8):* Before locking SAP.DE acceptance, the 5-call characterization verifies FMP's exact sign and presence on SAP.DE for every Bucket A field. The mapper never silently flips a contradicting sign (decision 42); any documented provider sign convention difference requires an explicit versioned `Transformation` and owner decision before acceptance.

#### Bucket B: Explicitly refused provider aggregates and calculated fields (decision 104)

These FMP fields **never** map to any house line:

- `cash_flow.operating_cash_flow` (marked `value_origin="provider_calculation"` in `cash_flow_data.py`),
- `cash_flow.free_cash_flow` (marked `value_origin="provider_calculation"`),
- `cash_flow.net_cash_from_operating_activities` (provider reported OCF; validation compares against `reported_operating_cash_flow` in `anchors`, never copied from FMP),
- `cash_flow.change_in_other_non_cash_items` (`otherNonCashItems`, provider aggregate lump),
- `cash_flow.change_in_working_capital`, `change_in_account_receivables`, `change_in_inventory`, `change_in_account_payable`, `change_in_other_working_capital` (working capital comes from balance-sheet stocks less named movements per decision 3),
- `income_statement.ebitda`, `income_statement.ebit`, `balance_sheet.total_debt`, `balance_sheet.net_debt`.

#### Bucket C: Combined provider totals used only for cross-check (`provider_combined_totals`)

FMP supplies combined totals that cannot split by asset class:

| FMP field | Combined meaning | House lines that replace it | Cross-check rule |
| --- | --- | --- | --- |
| `cash_flow.depreciation_and_amortization` (or `income_statement.depreciation_and_amortization`) | Combined D&A across PP&E, intangibles and ROU assets | `da_ppe`, `da_intangibles`, `da_right_of_use` (from `statement="note"` supplements or `stated_absent`) | Never emitted directly into `house_lines` (unless an issuer has a single verified D&A class and states the others absent). When supplements supply the split classes, the mapper attaches a `provider_split_check` transformation recording `provider_total`, `supplement_sum` and `difference`. |
| `cash_flow.capital_expenditure` / `cash_flow.purchase_of_property_plant_and_equipment` | Combined or PP&E capex | `capex_ppe`, `capex_intangibles` | Never double-counted. If the issuer has no intangible capex (`stated_absent.capex_intangibles`), `purchase_of_property_plant_and_equipment` (or `capital_expenditure` when identical) maps directly to `capex_ppe` as `provider_api` (Bucket A for single-class capex). If the issuer capitalizes intangibles (as IFRS issuers like SAP SE often do under IAS 38), split classes come from `statement="note"` supplements and are cross-checked against FMP's `capital_expenditure` total via `provider_split_check`. |

#### Bucket D: Footnote-only and provider-unsplit house lines (`supplement_allowed`, `statement = "note"`, `capture = "issuer_report"`)

House lines FMP standardized statements do not separate:
- `da_ppe`, `da_intangibles`, `da_right_of_use` (IFRS 16 / US GAAP finance leases only),
- `capex_ppe` and `capex_intangibles` (when split across both classes; see Bucket C),
- `lease_principal` (IFRS 16 / US GAAP finance leases only),
- `net_income_nci` (profit attributable to noncontrolling interests),
- `noncash_impairment`, `noncash_stock_compensation_cash_settled`, `stock_compensation_cash_paid`, `noncash_<named item>`,
- `owc_movement_acquired`, `owc_movement_disposed`, `owc_movement_translation`, `owc_movement_reclassified`,
- Shown-only disclosures absent from FMP standardized cash flow: `asset_sale_proceeds`, `business_disposals`, `owc_write_down`.

### 4.2 Anti-circularity invariant (decision 118 and build step 8)

Build step 8 states: *"lines copied from the same report would make that validation circular. Check: the case validates, and an altered provider line never shows 'validated'."* Four rules enforce non-circularity:

1. **Strict Bucket A lock:** If a `statement = "note"` supplement row names any Bucket A (`provider_1to1`) house line, the mapper raises `SliceUnavailable` (fail closed). Bucket A lines can ONLY arrive via `provider_api` (or `stated_absent` when genuinely absent from the issuer's report).
2. **Truthful capture labels preserved:** Bucket A rows enter `house_lines` with `capture = "provider_api"`, `category = "provider"` and `Transformation(transformation_id="provider_to_house_line", version="1", description="provider=fmp; endpoint=...; field=...; original_label=...")`. Bucket D supplement rows stay `capture = "issuer_report"`, `category = "raw"` with `Transformation(transformation_id="issuer_report_citation", version="1", description="report=...; page=...")` and `Transformation(transformation_id="report_disclosure_supplement", version="1", ...)`. A supplement row is never relabelled as `provider_api`.
3. **Independent cross-statement tie on every line:** Even Bucket D footnote disclosures enter derived operating cash flow (`OCF*`) and FCF, so `report_checks.compare_operating_cash_flow` checks `OCF* + named items == reported_operating_cash_flow` within the rounding band, and Bucket C cross-checks D&A and capex supplement sums against FMP's combined totals.
4. **Disclosure of validation split:** Every mapping result (and the acceptance record for SAP SE) explicitly reports how many house lines were independently validated from `provider_api` against `issuer_report` anchors versus supplied as `statement = "note"` footnote disclosures checked via the cross-statement OCF tie and FMP combined totals.

### 4.3 Same-report opening balances and decision 48 (restated years)

- **Opening-balance pairing:** `issuer_annual_fcf@1` requires each operating working capital account (`owc_*`) to carry both an opening balance (`period_start - 1 day`) and a closing balance (`period_end`) under one report identity (`@annual.<period_end>`). Because FMP's `/balance` endpoint returns one snapshot per fiscal year end without tagging which annual report printed a comparative column, the mapper pairs FMP's `period_end` balance row (closing) with FMP's `period_start - 1 day` balance row (opening) under `metric_id = "<owc>@annual.<period_end>"` and attaches `Transformation(transformation_id="fmp_prior_year_opening_balance", version="1", description="paired FMP prior fiscal year-end balance as opening balance; validated against annual report comparative anchor")`.
- **Falsifiable check against restatements:** The FY `Y` anchor file (`fy<Y>.toml`) records opening balances typed from the FY `Y` Annual Report's comparative column (`as_of = <period_start - 1 day>`). If a restatement or IFRS 5 reclassification causes FMP's prior-year balance row to diverge from the FY `Y` Annual Report's comparative column, `report_checks.py` catches the mismatch immediately and leaves FY `Y` `"calculated, not validated"` with the exact opening-balance residual visible.
- **Decision 48 resolution:** A restated prior year taken from a later annual report's comparative columns validates against that later report only when a complete anchor file for that later report supplies both opening and closing balances of the restated year; otherwise it remains `"calculated, not validated"`, consistent with decisions 48 and 54.

### 4.4 Hook into `evidence_resolver.py` and `resolved_orchestrator.py`

To keep `evidence_resolver.py` below its 400-line / 300-unit caps and leave all existing tests untouched:

- Add an optional `table_mappers: Mapping[str, TableMapper] = ()` parameter to `resolve_slice(...)` and `resolve_owned_slice(...)` in `evidence_resolver.py`, where `TableMapper` maps selected `Fact`s for one `SliceTable` into `tuple[ObservationV2, ...]`.
- In `resolved_orchestrator.py`, register `issuer_mapping.map_annual_fcf_house_lines` for the `house_lines` table of `("issuer_annual_fcf", "1")`.
- Dispatch rule inside `map_annual_fcf_house_lines`:
  - If all `provider_api` facts in the slice have `provider == "fmp"`, run the `(provider="fmp", accounting_standard=listing.accounting_standard)` mapper (`issuer_mapping_ifrs.py` or `issuer_mapping_us_gaap.py`) to produce mapped `ObservationV2` rows plus validated Bucket D `statement="note"` rows.
  - If a `provider_api` fact has an unsupported `provider` whose `metric_id` is NOT already `@`-qualified synthetic house-line format, fail closed (`SliceUnavailable`). Already-house-named non-FMP synthetic fixtures used by existing tests remain supported only when `provider != "fmp"`, so zero existing Slice 1 to 4 tests break while FMP data always passes through the strict mapper.

---

## 5. Real placeholder acceptance case: SAP SE (`SAP.DE`)

### 5.1 Scope and issuer identity (decision 117)

- **Issuer:** SAP SE (`entity_id = "issuer:sap-se"`, `listing_id = "listing:sap-de"`, `symbol = "SAP.DE"`, `exchange = "XETRA"`, `share_class = "ordinary"`, `session_timezone = "Europe/Berlin"`, `trading_currency = "EUR"`, `reporting_currency = "EUR"`, `accounting_standard = "ifrs"`, `perimeter = "issuer_consolidated"`).
- **Horizon:** Last three completed fiscal years available at cutoff (FY2023, FY2024, FY2025, each ending December 31; plus FY2022 closing balance sheet for FY2023 opening balances and `period_start = 2023-01-01`).
- **Validation source:** Plain TOML anchor files typed from SAP SE's own IFRS Integrated Reports (with exact report title and page numbers; zero SEC, EDGAR or 20-F citations):
  - `verification/issuer-anchors/sap-se/fy2023.toml` (+ `fy2023.supplements.toml` where IFRS footnote splits are required)
  - `verification/issuer-anchors/sap-se/fy2024.toml` (+ `fy2024.supplements.toml`)
  - `verification/issuer-anchors/sap-se/fy2025.toml` (+ `fy2025.supplements.toml`)
- **End-to-end proof:** Freeze one `EvidenceBundle` (`equity_evidence@2`) containing the captured FMP statements and `SAP.DE` closing price on cutoff plus parsed SAP SE anchor/supplement `IssuerReportFact`s; run `issuer_annual_fcf@1` for FY2023, FY2024 and FY2025 and chain `issuer_equity_fcf_yield@1` for FY2025 in real child workers through `open_resolved_orchestrator()`, then replay from the frozen bundle with zero network access and confirm byte-identical output fingerprints.

### 5.2 Empirical checks deferred to SAP SE characterization (decisions 77 and 78)

Two open items from [design-annual-fcf.md section 10](design-annual-fcf.md#10-owner-decisions-2026-12-06-and-2026-12-07) are tested empirically on SAP SE's real Integrated Reports rather than guessed offline:

1. **Decision 78 (cash interest inside operating activities under IAS 7.31):** If SAP SE presents interest paid or interest received inside operating cash flows in its IFRS cash flow statement, record the exact observed residual in the OCF comparison and bring a focused erratum to the owner before claiming validation (never add a plug line).
2. **Decision 77 (rounding band on real EUR million figures):** Confirm whether SAP SE's annual line checks and OCF comparison pass at code `0` or within rounding at code `1` under `rounding_unit = "EUR million"`.

### 5.3 Proposed live FMP send budget (decision 120; requires separate approval)

No live FMP request runs during this design phase. When the task plan is generated and approved, the proposed hard cap is **12 live FMP sends total**:

| Phase | Max sends | Routes and purpose |
| --- | --- | --- |
| Live characterization & capture (`SAP.DE`) | 6 | 1 `/profile`, 1 `/fundamental/income` (`annual`, `limit=5`), 1 `/fundamental/balance` (`annual`, `limit=5`), 1 `/fundamental/cash` (`annual`, `limit=5`), 1 `/price/historical`, 1 optional `/fundamental/historical_market_cap`. |
| Diagnosed reruns / cutoff refresh | 6 | Reserved for diagnosed query/schema reruns or one fresh cutoff verification. |

Raw licensed FMP responses stay git-ignored under `artifacts/` with non-secret SHA-256 receipts; automated CI tests run exclusively on synthetic fixtures and offline frozen bundles with zero network requests.

---

## 6. Disproof conditions

Any of the following failures stops implementation and returns the design to review:

1. **Altered provider line still validates (circularity check):** Mutating any Bucket A FMP-mapped line (`net_income`, an operating working capital balance, `noncash_stock_compensation` or `noncash_deferred_tax`) in the frozen bundle beyond the rounding band fails to drop `validation_status` from `1` to `0`, or a `statement="note"` supplement silently overrides a Bucket A line.
2. **Provider aggregate or calculated field leaks into house lines (decision 104):** Supplying `operating_cash_flow`, `free_cash_flow`, `change_in_other_non_cash_items`, `change_in_working_capital` or `ebitda` in an FMP response produces any `house_lines` row or alters any house output.
3. **Issuer-specific hard-coding (disproof condition 1):** Replaying the full acquisition -> `EvidenceBundle` -> mapping -> `issuer_annual_fcf@1` -> `issuer_equity_fcf_yield@1` chain with only issuer, symbol and listing identifiers swapped changes any numerical output, status or non-identifier trace field.
4. **Silent restatement / opening-balance mismatch:** Changing FMP's prior-year balance row so it disagrees with the target year's comparative opening anchor fails to mark the year `"calculated, not validated"` with the opening-balance residual.
5. **Financial-sector issuer accepted (requirement 1.4):** A bank or insurer profile passes acquisition into `issuer_annual_fcf@1` without failing closed on incompatible sector definitions.
6. **SEC/EDGAR/`cik` contamination (decision 25):** `tests/factors/test_no_sec_sources_in_fcf_work.py` reports any hit across the new acquisition, mapping, anchor or verification files.
7. **Frozen-contract or v1 drift (decision 119):** Any schema digest changes in `tests/factors/test_frozen_contract_versions.py`, any file in `contracts/modeling/v2/` changes, any of the 53 pinned v1 modules changes, or any of the 14 adopted v1 payload documents differs from `50020c7`.

---

## 7. Planned module ownership and complexity budgets

All new modules match the pre-registered `equity-analysis-storybook` ownership pattern (`services/data-api/qopenbb_data/modeling/service/issuer_*.py`) in [`.kiro/complexity/qopenbb.json`](../../complexity/qopenbb.json) and must stay within the [complexity caps](../../steering/complexity.md) (400 physical lines / 300 logical units / 50 per function):

| File | Responsibility | Expected size | Runtime / map updates |
| --- | --- | --- | --- |
| `service/issuer_acquisition_http.py` (new) | Killable stdlib HTTP worker for allowlisted FMP routes (2 MiB cap, 30s timeout, no redirects, safe errors) | ~130 to 170 lines | Add to `RUNTIME_FILES` (`pipeline/qopenbb_ci/runtime_inputs.py`) and `.kiro/modeling-impact.toml` |
| `service/issuer_acquisition.py` (new) | Acquire FMP profile, annual statements, closing prices and optional historical market cap; check sector eligibility (req 1.4); compute readiness; build `EvidenceBundle` (`equity_evidence@2`) | ~260 to 340 lines | Add to `RUNTIME_FILES` and `.kiro/modeling-impact.toml` |
| `service/issuer_anchors.py` (new) | Load `fy<year>.toml` and optional `fy<year>.supplements.toml` via `anchor_file.parse_anchor_file` into `IssuerReportFact`s (`supplementary` vs `note`) | ~140 to 190 lines | Add to `RUNTIME_FILES` and `.kiro/modeling-impact.toml` |
| `service/issuer_mapping.py` (new) | Common resolution-time mapper: dispatch by `(provider, accounting_standard)`, Bucket A anti-circularity lock, Bucket B refusal, Bucket C combined-total cross-check, opening-balance pairing | ~220 to 290 lines | Add to `RUNTIME_FILES` and `.kiro/modeling-impact.toml` |
| `service/issuer_mapping_ifrs.py` (new) | IFRS FMP-to-house-line field table, Bucket B refused fields, Bucket D supplement allowlist | ~110 to 160 lines | Add to `RUNTIME_FILES` and `.kiro/modeling-impact.toml` |
| `service/issuer_mapping_us_gaap.py` (new) | US GAAP FMP-to-house-line field table, Bucket B refused fields, Bucket D supplement allowlist, US GAAP operating-lease non-add-back rule | ~110 to 160 lines | Add to `RUNTIME_FILES` and `.kiro/modeling-impact.toml` |
| `service/evidence_resolver.py` (modified) | Add optional `table_mappers` hook to `resolve_slice` / `resolve_owned_slice` (currently 319 lines / 140 units / max fn 20; keep well under 400/300/50) | ~335 to 360 lines | Already in `RUNTIME_FILES` and `.kiro/modeling-impact.toml` |
| `service/resolved_orchestrator.py` (modified) | Update `installed_slice_tables()` (`house_lines` statements excluding `supplementary`, `anchors` `supplementary` only) and pass `issuer_mapping` mapper to `resolve_owned_slice` (currently 258 lines / 114 units / max fn 19) | ~270 to 290 lines | Already in `RUNTIME_FILES` and `.kiro/modeling-impact.toml` |

Every commit modifying modeling source re-adopts the v1 source pin (`source_revision` only) while keeping all 14 adopted v1 payload documents byte-identical.

---

## 8. Open items to resolve during characterization (not assumed here)

1. **Exact FMP field signs and nulls on SAP SE:** Confirm on live SAP.DE responses whether `deferred_income_tax`, `stock_based_compensation`, `capital_expenditure`, `acquisitions` and `current_deferred_revenue` arrive with expected statement signs and whether SAP SE reports non-current contract liabilities materially outside `current_deferred_revenue`.
2. **SAP SE Integrated Report anchor files:** Anchor figures and page citations for FY2023, FY2024 and FY2025 must come directly from SAP SE's published Integrated Reports (provided or confirmed by the owner), never back-filled from FMP.
3. **Decision 78 (cash interest in operating activities):** Verify empirically on SAP SE's IFRS cash flow statement whether interest paid/received in operating activities causes an OCF comparison residual requiring a focused design erratum.
