# How do the frozen v2 rows carry the annual FCF inputs?

**Conclusion, 2026-12-07: not all of them. Task 4.2 is blocked and the table builder is not started.** The frozen `modeling_v2_inputs@2` rows carry provider house lines, report identity, dates, the status, the tie codes and the annual FCF results without mislabelling anything. They cannot carry three inputs honestly, because every captured row must say `provider_api` or `reviewed_filing`:

1. the anchor figures of a year, with the named items, the rounding unit and the share counts;
2. the projected lines of years one to five, net borrowing included;
3. an actual house line that someone typed, rather than a provider adapter returned.

The [design](design-annual-fcf.md) already expects the first: section 9 says anchors need a neutral capture label, which moves `modeling_v2_inputs`. The owner's choice is in [Findings for the owner](#findings-for-the-owner). Everything else below is the proposed mapping, ready for acceptance once that choice is made. It is a proposal, not an accepted interface.

## What the frozen contracts fix

These are facts read from the contract source on 2026-12-07. Paths are relative to `services/data-api/qopenbb_data/modeling/contracts/`.

| Fact | Source |
| --- | --- |
| A row that is not `house_verified` must state `capture`, and the only values are `provider_api` ("returned by an allowlisted provider adapter") and `reviewed_filing` ("hand-captured from a filing and independently reviewed"). | `v2/inputs.py` lines 34 to 37 and 49 to 50 |
| `reviewed_filing` is refused with the category `provider`. | `v2/inputs.py` lines 51 to 52 |
| `withheld_reason` is refused on a captured row. | `v2/inputs.py` lines 53 to 54 |
| A `house_verified` row has no capture, cites a 64-digit fingerprint and is null exactly when it carries a reason. | `v2/inputs.py` lines 57 to 66 |
| A row value is a decimal or null. The categories are `raw`, `provider`, `estimate` and `house_verified`. | `inputs.py` line 64, `v2/inputs.py` line 41 |
| A table key is built only from `entity_id`, `metric_id`, `observation_date`, `vintage_at` and `published_at`, and keys are unique per table. | `inputs.py` lines 112 and 126 to 129 |
| `published_at` is a timestamp with a UTC offset, not a date, and may not be later than the decision instant. | `common.py` line 92, `v2/inputs.py` lines 93 to 101 |
| A flow needs `period_start`. `quantity` is `stock`, `flow`, `rate` or `unknown`. `basis`, `frequency`, `fiscal_period` and `accounting_standard` are free identifiers. | `inputs.py` lines 25 to 49 |
| An assumption has an identifier, a scalar value (decimal, integer, boolean, text or date), an origin, a rationale, an author when user supplied, and a unit identifier. It has no currency, scale or period. A set holds at most 256. | `inputs.py` lines 167 to 197 |

## Proposed mapping

All tables use the resolver's key `(entity_id, metric_id, observation_date, published_at)`. "Honest" means the frozen contract carries the input without a false statement about how the value was captured.

### House lines of an actual year (table `house_lines`)

| Input | Field and convention | Honest |
| --- | --- | --- |
| House line name | `metric_id` is `<house line>@<report id>`, for example `net_income@annual.2024-12-31`. The part before `@` is the name of design section 2. | Yes, by a convention on `metric_id` |
| Balance, flow or expense | `context.basis` is `balance`, `flow` or `expense`. A balance has `quantity` `stock` and no `period_start`; a flow or an expense has `quantity` `flow` with `period_start` and `period_end` of the fiscal period. | Yes |
| Printed sign | The sign of `value`, exactly as printed. No builder or resolver changes it; the method converts it once. | Yes |
| Currency and scale | `context.unit` `currency`, `context.currency` (three letters), `context.scale` (power of ten, 6 for millions). | Yes |
| Opening and closing balance | Two rows of one `metric_id`. The opening row is dated at the prior fiscal year end and names the prior fiscal period; the closing row is dated at the year end. Both name the same report, so both come from its columns. | Yes |
| Fiscal year, fiscal period, period end | `context.fiscal_period` (`FY2024`, `H1-2025`, `Q1-2025`), `context.period_end`, and `observation_date` equal to `period_end`. The fiscal year is read from `fiscal_period`. A cumulative interim figure states its interval in `period_start` and `period_end`. | Yes |
| Report type | `context.frequency` is `annual`, `half_year` or `quarterly`: the type of the report that prints the figure. | Yes, by convention |
| Publication date, when supplied | `published_at` at 00:00:00 UTC of that date; null when not supplied. The time of day is a convention and carries no information. A report published after the decision instant is refused by the snapshot. | Yes, with that caveat |
| Capture, provider line | `capture` `provider_api`, `category` `provider`. | Yes, only when a provider adapter returned the line |
| Capture, typed line | No value exists. See finding 3. | **No** |

### Report identity

| Input | Field and convention | Honest |
| --- | --- | --- |
| Report identity | `<report type>.<period end of the report>`, for example `annual.2024-12-31`. It needs no receipt and follows the report cycle of decision 35. It is written to `source_record_id`, so all lines of one report share a source, as the resolver already does for a filing. | Yes |
| Two reports' versions of one line and year | The report identity is also the suffix of `metric_id`. Without it, two versions without a publication date share the whole table key and the table is refused as a duplicate. | Yes |

One table per report is not available: a method descriptor declares a fixed list of input tables. `vintage_at` is not used, because it would claim a date nobody supplied.

### An optional line stated absent

| Input | Field and convention | Honest |
| --- | --- | --- |
| "The report has no such line" | A boolean assumption `stated_absent.<house line>` with value true, origin `user_supplied`, its author and a rationale naming the report. | Yes |
| A line simply absent | No row and no assumption. | Yes |

A null row is not used. A provider returns null for a field it does not have, and that must not read as a statement about the report. A reason on the row is refused by the contract.

### Projected lines (table `house_lines` of a `scenario_year` slice)

| Input | Field and convention | Honest |
| --- | --- | --- |
| Projected line, net borrowing included | As an actual line, with `category` `estimate`, the scenario's `fiscal_period` and `observation_date` at the projected period end. Rows are not dated at the cutoff: the opening and closing balance of one account would then share a key. | Category yes; capture **no** (finding 2) |
| Assumption identity | `source_record_id` of every projected row, and the report id part of `metric_id`. `AssumptionSet.version` names the same identity. | Yes |
| Source or analyst owner | A text assumption `projection_owner` whose `author` is the owner. | Yes |
| Net income excludes interest on excess cash | A boolean assumption `projected_net_income_excludes_interest_on_excess_cash`, value true, with author and rationale. Absent or false withholds the forecast. | Yes |
| Validated last actual year, for year one | Predecessor rows in table `last_actual_year`: the status and the closing operating working capital of the last actual year. | Yes |

### Anchors, named items and share counts (table `anchors`)

| Input | Field and convention | Honest |
| --- | --- | --- |
| Figure name and value | `metric_id` `<figure name>@<report id>`; `value` is the printed number as a decimal. Printed separators, brackets and trailing zeros are not kept. | Value yes; capture **no** (finding 1) |
| Unit | `context.currency` and `context.scale` parsed from the unit text (`EUR million` gives `EUR` and 6). | Yes |
| Report and page | Report identity in `source_record_id`. The printed report title and the page in one `transformations` entry, `issuer_report_anchor` version 1, with the description `report=<title>; page=<n>`. | Yes, as text, not as typed fields |
| Publication date | As for house lines. | Yes, with the same caveat |
| Rounding unit | One row `rounding_unit@<report id>` with value 1 in the file's currency and scale. | Capture **no** |
| Shares outstanding per class | `shares_outstanding.<class>@<report id>`, unit `shares`, no currency, scale 0, `quantity` `stock`, dated at the report's balance date. | Capture **no** |
| Named items | Anchor rows named `reported_operating_cash_flow`, `finance_cost_added_back`, `dividends_received_investing`, `current_tax_expense` and `income_taxes_paid`. The design gives these items no house names; these five are proposed. | Capture **no** |

### Validation status and tie codes

| Input | Field and convention | Honest |
| --- | --- | --- |
| Tie code | A dimensionless decimal output: 0 pass, 1 within rounding, 2 fail. Any other value is a failed check. Fixed by the owner on 2026-12-06. | Yes |
| Validation status | Proposed: 1 is "validated", 0 is "calculated, not validated". Any other value, and a null, reads as not validated. | Yes |

The status code is a choice. Zero is the value an accident produces, so it names the state that grants nothing. The alternative, 0 for validated to match the tie codes, makes an accidental zero read as validated.

### Annual FCF results as predecessor rows

A result reaches the valuation, the yield and projected year one as the row `service/predecessor_rows.py` builds, and in no other shape:

| Field | Value |
| --- | --- |
| `entity_id` | The parent slice's listing |
| `metric_id` | `issuer_annual_fcf.<output id>` |
| `observation_date` | The output's `period_end` for an actual year; the child's cutoff date for a forecast year |
| `context` | The parent output's context, unchanged. The fiscal year is read from `context.fiscal_period` and `context.period_end`, never from `observation_date`. |
| `category`, `capture` | `house_verified`, null |
| `source_record_id` | The parent output fingerprint |
| `record_id` | `predecessor.` plus the hash of the reference without its run identifier |
| `published_at` | Null whenever a cited source row has no publication date, which is the normal case here |
| `transformations` | `house_verified_predecessor` version 1, naming method, output, listing, grain and period |
| `value`, `withheld_reason` | The value, or null with the reason in a nullable table |

All outputs of one forecast year fit one table, because their `metric_id` differs. Two forecast years do not: same listing, same line, same cutoff date, no publication date. The valuation therefore has one table per year.

### Input tables of the three methods

| Method | Table | Holds |
| --- | --- | --- |
| `issuer_annual_fcf@1` | `house_lines` | The house lines of one year, from every supplied report that shows it |
| | `anchors` | The anchor rows of the year: lines, named items, rounding unit. Absent for an unanchored or projected year |
| | `last_actual_year` | Projected year one only: status and closing operating working capital of the last actual year |
| `issuer_fcf_valuation@1` | `annual_fcf_year_1` to `annual_fcf_year_5` | Per year: net income, each signed adjustment, closing operating working capital, capex by class, lease principal, FCF and net borrowing |
| `issuer_equity_fcf_yield@1` | `annual_fcf` (nullable) | FCF, net income, profit attributable to noncontrolling interests and the status of the latest actual year |
| | `market` | The closing price per listed class on the cutoff date, and the provider capitalization under its own line. Both are `provider_api` rows from the bundle. |
| | `share_counts` | The anchored shares outstanding per class |

Assumptions of the valuation, each `user_supplied` with its author as owner: `cost_of_equity` and `terminal_growth` (decimal, unit `ratio`), `leverage_policy` (text), `debt_at_valuation_date`, `noncontrolling_interest_value`, `excess_cash` (decimal, with "how it was determined" in the rationale; absent means nothing is added), and `preferred_equity` (decimal) or `preferred_equity_none` (boolean). An assumption has no currency, so `valuation_currency` (text) and `valuation_scale` (integer) state them and the method refuses a mismatch with the predecessor rows. The yield reads a conversion ratio of an unlisted class as the decimal assumption `conversion_ratio.<class>`. The limit of 256 assumptions is not near.

## Findings for the owner

Three inputs have no honest capture label, and two points of the design are open. None of them is a defect in the work so far: decision 1 removed review records after the contract was frozen.

### 1. Anchor figures have no honest capture label

An anchor is typed from the issuer's report into a plain file with no review record (decision 1). `v2/inputs.py` line 50 forces `provider_api` or `reviewed_filing`. The first is false. The second claims an independent review that decision 1 does not record. This covers every anchor row, the named items, the rounding unit and the share counts, so the yield's denominator is affected as well.

### 2. Projected lines have no honest capture label

A projected line is an analyst's or a driver model's figure. The category `estimate` fits, but line 50 still forces one of the two labels, and both are false. The row cannot be `house_verified` either: no verified parent run exists until the requirement 3 driver model is a v2 method, and a pass-through method would turn a caller's number into a service result.

### 3. A typed actual house line has no honest capture label

`provider_api` is true only for a line a provider adapter returned. The design's real case uses provider lines (build step 8), so this blocks nothing there. It does decide what the synthetic tables may say: labelled `provider_api`, they stand for provider lines and nothing else.

### Options

| Option | What it changes | Covers |
| --- | --- | --- |
| A. Add neutral labels to `Capture`, for example `issuer_report` and `analyst_projection` | Moves `modeling_v2_inputs` from 2 to 3 with a new pinned digest. `ModelRunV2` nests the snapshot, so the `modeling_v2_results` digest moves too (by construction, not yet run). `SliceTable.captures` in `service/evidence_slice_tables.py` and the v2 contract bundle follow. Saved v2 runs of version 2 stay readable only if the old version is kept. | Findings 1, 2 and 3 |
| B. Carry anchors and projected lines in the assumption set | No contract moves. Each figure loses its typed currency, scale, period and kind, which then live in identifier and rationale text. A trace cannot cite an assumption as a source row, and tasks 4.2 and 6.1 ("anchor rows which the references read") must be reworded. Mixed currency or scale can no longer be detected per line. | Findings 1 and 2 |
| C. Read `reviewed_filing` as "typed from the report and reviewed with the code" (decision 17) | No contract moves. The owner states in an erratum that code review of the anchor file is the review. It contradicts section 9 of the design, and it offers nothing for projected lines. | Finding 1 only |

Option A is what section 9 of the design names. Options B and C can be combined, at the cost of two carriers for one kind of figure.

### Open design points, independent of the contracts

- **Opening and closing anchors.** The anchor file format of design section 3 has no field that tells the opening balance of an account from its closing balance, and task 6.1 refuses a duplicate figure. Either the figure name takes a suffix (`owc_trade_receivables_opening`) or the format gains a key. The synthetic anchor files cannot be written until this is fixed.
- **Named item names.** The five names above are proposed, not taken from the design.

## What would disprove this finding

The finding is wrong if a captured row can be built with a capture other than the two labels, or without one, and still validate. `ObservationV2.validate_capture` refuses both, and `tests/factors/test_resolved_input_contracts.py` covers that contract. The mapping of the honest inputs is wrong if any row built under it fails `InputSnapshotV2` validation; that proof is the builder's test, which follows the owner's choice.
