# How the v2 rows carry the annual FCF inputs

**Accepted mapping. The controller accepted it on 2026-12-07 after three independent reviews, under owner decisions 39 to 45: every input of the [design](design-annual-fcf.md) has a truthful carrier in `modeling_v2_inputs@2` as amended by task 4.2, and the shared table builder produces the [example](annual-fcf-net-income-example.md) under this mapping.** It is the interface for tasks 5 to 11: the methods read rows in the shapes below and the lanes read the builder without editing it.

- **Accepted:** the [conventions](#conventions-the-controller-accepts-with-this-mapping). Each is a choice. Everything else on this page is forced by a contract or decided by the owner.
- **Hand on:** five [open points](#open-points). None blocks the builder or task 5.
- **Read first if you write a method:** [kind, sign and presence of each line](#kind-sign-and-presence-of-each-line), [the operating cash flow comparison](#the-operating-cash-flow-comparison) and [the sign of each output](#annual-fcf-results-as-predecessor-rows). Rows keep the sign of the issuer's statements, so a payment is negative. The example document prints magnitudes.
- **Evidence:** `tests/factors/test_issuer_example_tables.py` builds every row described here through the contracts. The builder is `tests/factors/fixtures/issuer_example_tables.py`, with its rows in `issuer_example_rows.py` and its figures in `issuer_example_data.py`.

## Decisions applied

The owner's decisions are in [design section 10](design-annual-fcf.md#10-owner-decisions-2026-12-06-and-2026-12-07). Decisions 39 to 41 answered the first version of this page, 42 to 45 its first review. The controller's rulings of the second review are marked as such where they apply and are listed with the conventions.

| Decision | Applied here as |
| --- | --- |
| 39 | An anchor and a typed actual house line are `issuer_report` rows with category `raw`. A projected line is an `analyst_projection` row with category `estimate`. |
| 40 | A balance figure in the anchor file carries `as_of`. The opening and the closing balance of an account are two figures of one name with different dates. |
| 41 | The named items are `reported_operating_cash_flow`, `finance_cost_added_back`, `dividends_received_investing`, `current_tax_expense` and `income_taxes_paid`. The status code is 1 for "validated" and 0 for "calculated, not validated". |
| 42 | A row keeps the statement sign and declares one of five kinds in `context.basis`. The synthetic capex, lease principal and income taxes paid are negative flows. Outputs keep the same signs. |
| 43 | The valuation tables hold `stock_compensation_cash_paid`, which year six includes, and the terminal net borrowing uses the debt at the end of year five. |
| 44 | Every line that can enter FCF or the yield has a row or a stated absence in every synthetic year. |
| 45 | Synthetic actual house lines are `provider_api`, anchors `issuer_report`. A publication date is the claimed instant 00:00:00 UTC. |

## What the contracts fix

Read from the contract source and confirmed by building objects. Paths are relative to `services/data-api/qopenbb_data/modeling/`.

| Fact | Source |
| --- | --- |
| A row that is not `house_verified` states one of four captures. `issuer_report` requires category `raw`; `analyst_projection` requires `estimate`. A captured row carries no withholding reason. | `contracts/v2/inputs.py`, `ObservationV2.validate_capture` |
| A row value is a decimal or null. A table refuses a null unless it is declared nullable. | `contracts/inputs.py`, `Observation`, `ObservationTable` |
| A table key is built from `entity_id`, `metric_id`, `observation_date`, `vintage_at` and `published_at` only, and keys are unique per table. | `contracts/inputs.py`, `ObservationTable` |
| A flow needs `period_start`. `basis`, `frequency` and `fiscal_period` are free identifiers. | `contracts/inputs.py`, `FinancialContext` |
| `published_at` is a timestamp with a UTC offset, and a snapshot refuses a row stamped after its decision instant. It does not test `observation_date`. | `contracts/common.py`, `contracts/v2/inputs.py`, `InputSnapshotV2` |
| An assumption has an identifier, a typed scalar value, an origin, a rationale and, when user supplied, an author. It has no currency, scale or period. | `contracts/inputs.py`, `Assumption` |
| A predecessor row has the parent listing as entity, `<model>.<output>` as line, the parent output's context, the output fingerprint as source and no capture. A forecast parent is dated at the child's cutoff. | `service/predecessor_rows.py`, `_build` |
| A predecessor row is stamped with the latest publication or vintage time among the rows the parent output cites. It is undated when any cited row is undated or none is cited, and the parent is refused when a cited row is stamped after the child's decision instant. | `service/predecessor_rows.py`, `_availability` |
| A parent run is admitted only when its snapshot names the child's bundle, records the parent slice with `slice_restriction()` and has the slice's cutoff. | `service/predecessor_rows.py`, `_checked_output` |
| A method's outputs are a fixed list in its descriptor. | `contracts/descriptors.py`, `ModelDescriptor` |
| A table fed from a bundle selects only `provider_api` and `reviewed_filing`, and a bundle's market facts are those of the listing's own share class. | `service/evidence_slice_tables.py`, `SliceTable.captures`; `contracts/equity_evidence.py`, `EvidenceBundle.market_values` |

## The mapping

All tables use the resolver's key `(entity_id, metric_id, observation_date, published_at)`. Every snapshot holds all tables of its method, in table name order with rows in record ID order, as the resolver emits them. A table with nothing to hold is empty.

### House lines of an actual year (table `house_lines`)

| Input | Field and value |
| --- | --- |
| Issuer | `entity_id` is the issuer's entity ID. |
| House line name and report | `metric_id` is `<house line>@<report id>`, for example `net_income@annual.2025-12-31`. The name before `@` is the name of design section 2. |
| Kind | `context.basis` is `balance`, `profit`, `expense`, `flow` or `movement`, fixed per house line by the table below. A balance has `quantity` `stock` and no `period_start`. Every other kind has `quantity` `flow` with the fiscal year in `period_start` and `period_end`. |
| Sign | The sign of `value` is the sign the issuer's statements print. Nothing between the supplier and the method changes it, and the builder never flips one. |
| Currency and scale | `context.unit` `currency`, `context.currency`, `context.scale` (6 for millions). |
| Opening and closing balance | Two rows of one `metric_id`. The opening row is dated the day before the year's `period_start`, the closing row at its `period_end`. Both name the same report, so both come from its columns. |
| Fiscal year, period end | `context.fiscal_period` (`FY2025`) and `context.period_end`. `observation_date` equals `context.period_end`. |
| Report type | `context.frequency`: `annual`, `half_year` or `quarterly`. A cumulative interim figure states its interval in `period_start` and `period_end`. |
| Publication date, when supplied | `published_at` at 00:00:00 UTC of that date; null otherwise. |
| Capture | `provider_api` with category `provider` for a provider line. `issuer_report` with category `raw` for a line typed from the report. |
| Source locator (1.3) | `source_record_id` is the report identity. An `issuer_report` line also carries the `issuer_report_citation` entry of an anchor, with report title and page. For a `provider_api` line the report identity is the report the line is assigned to; the provider's own record locator is defined by the later acquisition revision. |
| Record ID | `line.<metric_id>.<observation_date>`. |

**Which label the synthetic house lines carry (decision 45).** The builder emits an actual house line as `provider_api` by default and as `issuer_report` on request, with identical figures. Provider lines are then validated against anchors typed from the report, as in the design's real case. Lines typed from the same report would agree with their anchors by construction. The builder refuses every other label for an actual line.

### Kind, sign and presence of each line

The kind says how a sign is read (decision 42). `balance`: positive, for assets and liabilities alike. `profit`: positive for a profit, negative for a loss. `expense`: a positive charge, so a non-cash expense is added back and a gain or credit, printed negative, is deducted. `flow`: cash flow statement sign, inflow positive. `movement`: positive when it increases net operating working capital, which is operating assets less operating liabilities.

The effect of a wrong sign depends on whether the figure enters FCF:

- A one-direction house line that enters FCF, with the other sign, withholds FCF with the line named.
- A shown-only line never withholds FCF, whatever its sign. With the wrong sign it is shown as supplied, and an actual year is then "calculated, not validated" with the line named.
- A wrong-signed anchor or named item never withholds FCF. The year is "calculated, not validated" with the figure named.
- A row whose `context.basis` is not the kind of its line is treated as a wrong sign of that line: FCF withheld for a line that enters FCF, not validated for a shown-only line or an anchor.

A two-direction line is legitimate in either sign. Presence follows decision 44.

| House line | Kind | Legitimate sign | Presence in a year |
| --- | --- | --- | --- |
| `net_income` | profit | either | A value, always |
| `net_income_nci` | profit | either | Actual year: row or stated absence. Projected year: not needed |
| `da_ppe`, `da_intangibles`, `da_right_of_use` | expense | zero or positive | Row or stated absence, each. Required group |
| `noncash_stock_compensation` | expense | zero or positive | Row or stated absence |
| `noncash_stock_compensation_cash_settled` | expense | either (remeasurement credits) | Row or stated absence |
| `noncash_deferred_tax`, `noncash_impairment` | expense | either (deferred tax income, reversals) | Row or stated absence, each |
| `noncash_<named item>` | expense | either | One row per named item with its own name and source, or the statement `stated_absent.noncash_other_named_items` once |
| `owc_trade_receivables`, `owc_inventories`, `owc_prepaid`, `owc_trade_payables`, `owc_accruals`, `owc_contract_liabilities` | balance | zero or positive | Opening and closing row, or one stated absence per account. Required group |
| `owc_movement_acquired`, `owc_movement_disposed`, `owc_movement_translation`, `owc_movement_reclassified` | movement | either | Row or stated absence, each |
| `stock_compensation_cash_paid` | flow | zero or negative | Row or stated absence |
| `capex_ppe`, `capex_intangibles` | flow | zero or negative | Row or stated absence, each. Required group |
| `lease_principal` | flow | zero or negative | Row or stated absence |
| `net_borrowing` | flow | either: proceeds positive, repayments negative | Projected year: a row, zero included. Actual year: not supplied |
| `asset_sale_proceeds` | flow | zero or positive | Shown only: may be absent |
| `acquisitions`, `business_disposals` | flow | either: a payment is negative, and disposals net of cash disposed can print negative | Shown only: may be absent |
| `discontinued_operations` | profit | either | Shown only: may be absent |
| `owc_write_down` | expense | zero or positive (a charge) | Shown only: may be absent |

**Unknown names and net borrowing.** A `house_lines` row whose name is not in the kind table and does not start with `noncash_` withholds FCF with the line named; a `net_borrowing` row in an actual year is ignored and shown. A projected year without a `net_borrowing` row keeps its FCF and has no `net_borrowing` output; the valuation is then withheld with the year named.

**Required groups (controller ruling).** D&A, the operating balances and capex are required groups. Each needs at least one member with a value, and a value of zero counts as a value. For the operating balances a member with a value is an account with its opening and its closing row. A year that states every member of a required group absent has FCF withheld with the group named. The per-line rule of decision 44 holds beside it.

**The provider lump.** `noncash_other_named_items` is the ID of an aggregate output and the name inside one statement, `stated_absent.noncash_other_named_items`, which says the report has no other named item. That statement is an assumption and not a row. An input row of this name is the provider lump "other non-cash items" and is refused: FCF is withheld with the line named. A row under any other `noncash_<named item>` name is a named item; an actual year that supplies it without an anchor is calculated, not validated, with FCF shown (decision 104, [open point 5](#open-points)). A legitimate other item is a row `noncash_<named item>` with its own name and its own `source_record_id`, and its anchor in an actual year. No row of the builder carries the aggregate name, and a test checks that.

**Reserved names (decision 60).** The input names `noncash_operating_lease_cost`, `noncash_lease_cost`, `noncash_interest_expense`, `noncash_interest_paid`, `noncash_finance_cost`, `noncash_current_tax_expense` and `noncash_income_taxes_paid` are refused like the provider lump and withhold FCF with the line named: operating lease cost stays in net income, and interest and current tax are cash costs of the period. A genuine non-cash item, such as `noncash_interest_accretion`, keeps its own name.

**Working-capital write-down (controller ruling).** Design section 2 keeps a write-down of inventory or receivables inside that account's balance change. `owc_write_down` shows it as a named part of the change. It never enters FCF and is never added back, and its output repeats it. When a year supplies it, it is anchored like every supplied line. The line exists in this mapping and in the builder's vocabulary only. The example mentions a year-three inventory write-down of 1, but its anchor list has no such figure, so a row would be a supplied line without an anchor in a year the example calls validated. The synthetic data therefore has no `owc_write_down` row.

**Known limitation.** `noncash_stock_compensation` is never negative, so a year whose report prints a net forfeiture credit on that line is refused.

The same kinds and signs hold for the anchor of a line. A supplied line needs its anchor, a line stated absent needs none. The figures that exist only as anchors:

| Anchor figure | Kind | Legitimate sign | Presence |
| --- | --- | --- | --- |
| `rounding_unit` | none (`basis` null) | positive | Required |
| `reported_operating_cash_flow` | flow | either | Required |
| `finance_cost_added_back` | expense | Positive for a charge; either sign is legitimate |Row or stated absence |
| `current_tax_expense` | expense | Positive for a charge; either sign is legitimate |Row or stated absence |
| `income_taxes_paid` | flow | either: negative for a payment, positive for a net refund | Row or stated absence |
| `dividends_received_investing` | flow | zero or positive | May be absent: no figure, and zero in the comparison |
| `shares_outstanding.<class>` | balance | zero or positive | Supplied from the latest report only, for the yield. Not part of a year's status |

`shares_outstanding.<class>` is not part of a year's status: the annual FCF method does not compare these rows. A row of the anchors table that is not labelled `issuer_report`, or is another issuer's, keeps the year from validating whatever it states, a share count or an interim figure included (decisions 73 and 79). A class with a `listed.<class>` statement or a price but no share-count row, or an empty `share_counts` table, withholds the yield with "market value missing" and the class named.

A missing required anchor leaves the year "calculated, not validated" with the anchor named, and FCF stays visible. A stated absence is admissible for three named items (decision 46): `stated_absent.finance_cost_added_back`, `stated_absent.current_tax_expense` and `stated_absent.income_taxes_paid`, in the actual year's assumption set and bound to its report like every statement. The item then counts as zero in the comparison. An item with both an anchor row and a statement leaves the year "calculated, not validated". `reported_operating_cash_flow` and `rounding_unit` admit none.

With these signs FCF is a plain sum: net income, plus the D&A and non-cash expense rows, less the increase in net operating working capital net of the movements, plus the negative flows for awards, capex and lease principal. A test recomputes the example's eight years this way from the rows of the builder's snapshots.

### The operating cash flow comparison

In statement sign the comparison is one identity:

`operating_cash_flow_residual = reported_operating_cash_flow - derived_operating_cash_flow - finance_cost_added_back - current_tax_expense - income_taxes_paid + dividends_received_investing`

| Term | Kind | Sign | Why it has this place |
| --- | --- | --- | --- |
| `reported_operating_cash_flow` | flow | inflow positive | The issuer's figure |
| `derived_operating_cash_flow` | flow | inflow positive | OCF* of design section 2, after interest and current tax expense |
| `finance_cost_added_back` | expense | charge positive | The issuer adds it back, so its figure is higher by it |
| `current_tax_expense` | expense | charge positive | The issuer adds the tax expense back and deducts the tax it paid |
| `income_taxes_paid` | flow | payment negative | Subtracting the negative flow puts the payment back |
| `dividends_received_investing` | flow | inflow positive | In net income but not in reported operating cash flow, so it is taken out of the derived figure. Zero when absent |

The design's phrase "the named items are added" means that they are taken into account in this comparison with these signs. They are anchors only, never house lines, and never change FCF.

Checked against the example, from the rows of the builder's snapshots:

| Year | Reported | Derived | Finance cost | Current tax | Taxes paid | Residual | Reported less derived, without the named items |
| --- | --- | --- | --- | --- | --- | --- | --- |
| FY2023 | 80 | 77 | 3 | 18 | -18 | 0 | 3 |
| FY2024 | 102 | 99 | 3 | 20 | -20 | 0 | 3 |
| FY2025 | 99 | 97 | 4 | 22 | -24 | 0 | 2 |

The example document writes the same identity with the tax payment as a magnitude that is added.

### Report identity

| Input | Field and value |
| --- | --- |
| Report identity | `<report type>.<period end of the report>`, for example `annual.2025-12-31`. It needs no receipt and follows the report cycle of decision 35. It is the `source_record_id` of every row from that report. |
| Two reports' versions of one line and year | The report identity is also the suffix of `metric_id`. Without it, two versions without a publication date share the whole table key and the table is refused. A later report usually shows the year in its comparative column without that year's opening balance. |

`vintage_at` is not used, because it would claim a date nobody supplied. One table per report is not available, because a method declares a fixed list of tables.

### A line stated absent

| Input | Field and value |
| --- | --- |
| "The report has no such line" | A boolean assumption `stated_absent.<house line>` with value true, origin `user_supplied`, its author, and a rationale naming the report. An operating account is stated absent once for both balances. "No other named non-cash item" is `stated_absent.noncash_other_named_items`. |
| Which report the statement is about | For an actual year, `AssumptionSet.version` is the report identity and `effective_date` the period end. Every `stated_absent.*` statement of the set applies to that one report only. It says nothing about another report's version of the year in the same table. For a projected year the version is the assumption identity. |
| A line simply absent | No row and no assumption. For a line of the "row or stated absence" class this withholds FCF with the line named. |
| A row and a stated absence together | A line with both a row and a `stated_absent` statement withholds FCF with the line named. |
| What cannot be stated absent | `net_income`, every member of a required group at once, and the required anchor figures. |

A null row is not used: a provider returns null for a field it does not have, and that must not read as a statement about the report.

### Projected lines (table `house_lines` of a `scenario_year` slice)

| Input | Field and value |
| --- | --- |
| Projected line, `net_borrowing` included | As an actual line, same kinds and signs, with capture `analyst_projection` and category `estimate`. The builder offers no other label for a projected line. |
| Assumption identity | The suffix of `metric_id` in place of a report identity (`net_income@base.v1`), the `source_record_id` of every row, and `AssumptionSet.version`. |
| Last actual fiscal year end | `AssumptionSet.effective_date` of the projected set, the same for all five years. It is also the valuation date, and the chain test of task 10.1 asserts that the two are equal (decision 94). |
| Source or analyst owner | A text assumption `projection_owner` whose `author` is the owner. |
| Projected net income excludes interest on excess cash | A boolean assumption `projected_net_income_excludes_interest_on_excess_cash` with value true, author and rationale. The row itself cannot say it. |
| Dates | `observation_date` and the context dates are those of the projected year, which lie after the cutoff. The snapshot contract allows that. Rows dated at the cutoff would give the opening and the closing balance of an account one key. |
| Opening balances | Every projected year's table holds its own opening rows. The method reads opening balances from these rows only. |
| Validated last actual year, for year one | Predecessor rows in table `last_actual_year`: `validation_status` and `closing_operating_working_capital` of the last actual year. Empty for years two to five. |

**How the method recognises projected year one.** Year one is the projected year whose opening balance date equals the `effective_date` of the projected assumption set, which is the last actual fiscal year end. In the example that date is 2025-12-31 and only FY2026 opens on it. A test checks this for the five years.

**What year one requires.** Both `last_actual_year` rows, the status and the closing net operating working capital. The forecast is withheld with the reason named in each of three cases: the `last_actual_year` table is empty or lacks one of the two rows; the status is not 1; or the total of year one's opening rows differs from the closing figure. Years two to five have an empty `last_actual_year` table and need none. A changed account set is detected by the third case only: the predecessor carries no balance per account, and only the total enters FCF. Years two to five are not compared with the year before; continuity is the supplier's.

**The listing of the predecessor rows (decision 95).** Both `last_actual_year` rows carry the snapshot's own listing as `entity_id`. That listing is the `listing_id` of the snapshot's provenance query; the query's `entity_id` names the issuer, which the house lines, the anchors and the market rows carry. A row of another listing withholds year one with the row named, in the method and in the reference, and the reference gives no figure there. A snapshot whose provenance records no listing withholds year one too.

**Single source of the opening balances.** Projected year one reads its opening balances from its own table, like every other year. The predecessor supplies the two facts above and no balance per account.

### Anchors, named items and share counts (table `anchors`)

An anchor row is what one figure of the anchor file states. The file names no issuer, fiscal period or period dates: they come from its place (`<issuer>/fy<year>.toml`) and from the year being checked, so the parser of task 6.1 takes them as arguments. The file is the annual report's, so every row carries the report identity `annual.<period end>` and `frequency` `annual`. The parsed figures enter the snapshot as these rows. The method and its reference read the rows and never the file.

| File content | Field and value |
| --- | --- |
| `name`, `value` | `metric_id` `<name>@<report id>`; `value` is the printed number as a decimal, in statement sign. |
| Kind | `context.basis` is the kind of the figure, which its name fixes by the two tables above. The file needs no key for it. |
| `unit` | A monetary unit is `<currency> <scale word>`, a share count `shares` or `<scale word> shares`. The scale words are `units` (scale 0), `thousand` (3), `million` (6) and `billion` (9). `XTS million` gives `unit` `currency`, currency `XTS` and scale 6; `million shares` gives `unit` `shares`, no currency and scale 6. |
| `as_of` | Required on a `balance` figure and refused on any other. The figure is a `stock` on that date: `observation_date` and `context.period_end`. A figure without it is a `flow` over the fiscal year, observed at the year end. |
| `report`, `page` | One `transformations` entry `issuer_report_citation`, version `1`, with the description `report=<title>; page=<n>`. The report identity is in `source_record_id`. |
| `published` | `published_at` at 00:00:00 UTC, as for house lines. |
| `rounding_unit` | One row `rounding_unit@<report id>` with value 1 in the file's currency and scale, dated at the year end, without a kind or a citation. |
| Shares outstanding per class | A figure `shares_outstanding.<class>` with `as_of`. The class name equals `ListingProfile.share_class` of the class's listing. |
| Named items | Figures under the five names of decision 41. Four are required. Only `dividends_received_investing` may be absent: a report that does not classify dividends received in investing has no such figure, and the comparison then counts zero. |
| Capture, record ID | `issuer_report` with category `raw`. `anchor.<metric_id>.<observation_date>`. |

The synthetic files are `tests/factors/fixtures/issuer-anchors/synthetic-issuer-a/fy2023.toml` to `fy2025.toml`. A test derives the rows from each file by the rule above and compares them with the builder's rows, field for field.

**Interim anchors (task 6.5).** An interim anchor row carries the interim report's identity (`half_year.<period end>` or `quarterly.<period end>`), that `frequency` and its cumulative interval; the parser takes them as arguments. Interim ties add no method output.

### Validation status and tie codes

| Input | Value |
| --- | --- |
| Validation status | Output `validation_status`: 1 is "validated", 0 is "calculated, not validated". Any other value, and a null, reads as not validated. |
| Tie code | 0 pass, 1 within rounding, 2 fail. Any other value, and a null, is a failed check. A code is null when a figure it covers could not be compared. |

Both are outputs of `issuer_annual_fcf@1` with unit `code`, no currency and scale 0. They reach a child as predecessor rows.

The status is frozen as accepted with task 6.4:

- **Validated** means the row exists and its value equals 1. A value of 0, a null, any other value and a missing row all read as "calculated, not validated".
- **A null status** occurs for a projected year, for a year the reading withholds, and when the checks rest on more rows than a trace cites.
- **Never infer the status from the codes.** Both codes can be 0 while the status is 0, for example with an anchor of another issuer or label, or a year read from another report than its own annual report.
- **The reason** for a status of 0 is not in the row. It is the `observed` text of the outcome of rule `year_ties_to_annual_report_anchors` in the parent run.
- **Report type and publication date** travel on the rows the figure's trace cites, not in the output context.

### Annual FCF results as predecessor rows

A result reaches the valuation, the yield and projected year one as the row `service/predecessor_rows.py` builds. A test evaluates a stand-in parent on a builder snapshot with the installed lifecycle, saves the run, resolves it through `PredecessorResolver` and gets the builder's rows.

| Field | Value |
| --- | --- |
| `entity_id` | The parent slice's listing |
| `metric_id` | `issuer_annual_fcf.<output id>` |
| `observation_date` | The output's `period_end` for an actual year; the child's cutoff date for a projected year |
| `context` | The parent output's context, unchanged. A reader takes the fiscal year from `context.fiscal_period` and `context.period_end`, never from `observation_date`. |
| `category`, `capture` | `house_verified`, null |
| `source_record_id` | The parent output fingerprint |
| `record_id` | `predecessor.` plus the SHA-256 of the reference without its run ID |
| `published_at` | The service writes the latest publication time among the rows the parent output cites, once every cited row is dated; otherwise null. It is part of the table key. The builder's rows are null, because the example's lines carry no publication date; `annual_fcf_rows` takes a `published_at` for a parent built on dated reports. |
| `transformations` | `house_verified_predecessor`, version `1`, naming method, output, listing, grain, period and scenario |
| `value`, `withheld_reason` | The value; or null with the reason, which only a nullable table takes |

All outputs of one projected year fit one table. Two projected years do not: same listing, same line, same cutoff date, same publication time. The valuation therefore reads one table per year.

**A withheld parent output (decision 111).** Where a table takes null rows, a withheld output of the parent reaches the child as a null row with the parent's reason, and the child withholds naming that cause: the valuation says that a line of a projected year is withheld, and year one that the status or the closing figure has no value, each with the reason. Where a table refuses null rows, the resolver refuses the parent (`parent_withheld`) before any child starts. Task 11.1 declares the nullable tables in the table plans; until then the chain test's helper names only the outputs a saved run states.

**Proposed output IDs of `issuer_annual_fcf@1` and the sign of each.** Task 5.3 freezes the list, task 6.4 the checks and the status. An output that repeats a supplied line keeps that line's statement sign. In the example's year one, `capex_ppe` is -30 and `lease_principal` is -2.

| Output ID | Meaning | Sign | Context |
| --- | --- | --- | --- |
| `net_income`, `net_income_nci` | NI and the profit attributable to noncontrolling interests | Profit positive | currency, flow |
| `da_ppe`, `da_intangibles`, `da_right_of_use` | D&A per asset class | Charge positive; added | currency, flow |
| `noncash_stock_compensation`, `noncash_stock_compensation_cash_settled`, `noncash_deferred_tax`, `noncash_impairment` | Each standard non-cash item | Charge positive; added | currency, flow |
| `noncash_other_named_items` | The sum of every other `noncash_<named item>` line; each stays its own line in the trace | Charge positive; added | currency, flow |
| `owc_movement_acquired`, `owc_movement_disposed`, `owc_movement_translation`, `owc_movement_reclassified` | Each named movement | Positive when it increases net operating working capital | currency, flow |
| `owc_change` | dOWC: closing less opening net operating working capital, less the four movements | Positive for an increase; deducted | currency, flow |
| `stock_compensation_cash_paid` | SBCPAID | Payment negative; added | currency, flow |
| `derived_operating_cash_flow` | OCF* | Inflow positive | currency, flow |
| `capex_ppe`, `capex_intangibles`, `lease_principal` | CAPEX per class and LEASE | Payment negative; added | currency, flow |
| `fcf`, `fcf_after_stock_compensation_cost` | FCF and FCF after stock-compensation cost | Inflow positive | currency, flow, `basis` `after_interest` |
| `net_borrowing` | As supplied; projected years only | Proceeds positive, repayments negative | currency, flow |
| `closing_operating_working_capital` | Operating assets less operating liabilities at the year end | Net asset positive | currency, stock |
| `asset_sale_proceeds`, `acquisitions`, `business_disposals`, `discontinued_operations` | Shown items, never in FCF | As supplied | currency, flow |
| `line_check_residual`, `line_check_code` | The largest absolute residual of the line checks, and the worst code | Residual zero or positive | currency and code, flow |
| `owc_write_down` | Shown: the write-down inside the balance change, never added back | As supplied; a charge is positive | currency, flow |
| `operating_cash_flow_residual`, `operating_cash_flow_code` | The residual of [the comparison](#the-operating-cash-flow-comparison) and its code | Signed: positive when the issuer reports more than the comparison explains | currency and code, flow |
| `validation_status` | The status code | 1 or 0 | code, flow |

So `fcf` = `net_income` + the D&A outputs + the non-cash outputs - `owc_change` + `stock_compensation_cash_paid` + `capex_ppe` + `capex_intangibles` + `lease_principal`, and the equity cash flow of a projected year is `fcf` + `net_borrowing`.

A line stated absent gives its output the value zero. A line the year neither supplies nor states absent gives no row. A projected year has no `validation_status`, `line_check_*` or `operating_cash_flow_*` value. Every context carries the fiscal period, the period dates, the currency and the scale. In an output context `basis` is not a kind: it is null, except for the basis tag `after_interest` on the two FCF outputs.

**Where the detail of the checks travels (proposal for task 6.4).** The two line-check outputs summarise an open set of lines. The trace entry of `line_check_residual` holds one `intermediate_values` entry per checked figure, named by the house line, and for a balance by the line and its balance date, with the residual as value, and cites the record IDs of the line and its anchor. A missing anchor has no residual. It is named in the `observed` text of a check outcome of the run, under a rule of warning severity so that FCF stays visible. A wrong-signed anchor, named item or shown-only line is named in the same way. A reader therefore finds each failing line with its residual in the trace, and each missing or wrong-signed figure in the checks.

### Input tables and assumptions of the three methods

| Method, schema, slice | Table | Holds |
| --- | --- | --- |
| `issuer_annual_fcf@1`, `issuer_annual_fcf.inputs`, `fiscal_year` or `scenario_year` | `house_lines` | The house lines of one year, from every supplied report that shows it |
| | `anchors` | The anchor rows of the year. Empty for an unanchored or projected year |
| | `last_actual_year` | Projected year one only: status and closing net operating working capital of the last actual year, or a null row with the parent's reason (decision 111) |
| `issuer_fcf_valuation@1`, `issuer_fcf_valuation.inputs`, `scenario_year` at the last actual fiscal year | `annual_fcf_year_1` to `annual_fcf_year_5` (nullable, decision 111) | Per year: `net_income`, the three D&A outputs, the five non-cash outputs, `stock_compensation_cash_paid`, `closing_operating_working_capital`, `capex_ppe`, `capex_intangibles`, `lease_principal`, `fcf` and `net_borrowing` |
| `issuer_equity_fcf_yield@1`, `issuer_equity_fcf_yield.inputs`, `cutoff_date` | `annual_fcf` (nullable) | `fcf`, `net_income`, `net_income_nci` and `validation_status` of the latest actual year, or a null row with the parent's reason |
| | `market` | Per listed class the closing price on the cutoff date as `closing_price.<class>`, and `provider_market_capitalization`. Both are `provider_api` rows in the shape the resolver gives a bundle's market fact: the issuer as entity, no fiscal period. |
| | `share_counts` | The `shares_outstanding.<class>` anchor rows of the latest report, unchanged |

**Valuation (decision 43).** In the statement signs of the rows, the year-six cash flow is

`FCFE_6 = (net_income_5 + D&A_5 + non-cash_5 + stock_compensation_cash_paid_5 + capex_5 + lease_principal_5) x (1 + g) - g x closing_operating_working_capital_5 + terminal net borrowing`.

The design writes the same formula with magnitudes and minus signs. `leverage_policy` has two values. Under `debt_grows_with_terminal_growth` the terminal net borrowing is g times the debt at the end of year five, and that debt is `debt_at_valuation_date` plus the `net_borrowing` of the five projected years. Under `debt_held_flat` the terminal net borrowing is zero. `debt_at_valuation_date` is needed only under `debt_grows_with_terminal_growth`; under `debt_held_flat` it may be absent. Any other policy value withholds the valuation, as a missing policy does. In the example it is 0.02 x (100 + 0 + 10 + 0 - 10 + 0) = 2, and the year-six cash flow is 74.68. A test recomputes it from the builder's rows.

The valuation's assumptions are `user_supplied` with their author as owner: `cost_of_equity` and `terminal_growth` (decimal, unit `ratio`), `leverage_policy` (text; the example's value is `debt_grows_with_terminal_growth`), `debt_at_valuation_date`, `noncontrolling_interest_value`, `excess_cash` (decimal; the rationale is how it was determined; absent means nothing is added), and `preferred_equity` (decimal) or `preferred_equity_none` (boolean). The monetary amounts are positive. An assumption has no currency, so `valuation_currency` (text) and `valuation_scale` (integer) state them. The valuation date is the set's `effective_date`, the last actual fiscal year end. The set's `version` is the assumption identity of the projection it values, `base.v1` in the builder. Every row of the five year tables carries the snapshot's own listing as `entity_id` (the `listing_id` of the provenance query); a row of another listing withholds every valuation output with the listing named, and the reference gives no figure there (decision 72). A snapshot whose provenance records no listing withholds every valuation output too.

**Yield.** The closing price has unit `currency_per_share`, scale 0 and `quantity` `rate`. In the example 7.60 per share times 100 at scale 6 is a market value of 760 million. Whether a class is listed is stated, never inferred from a missing price: a boolean assumption `listed.<class>` for every class that has a share count. A listed class without a price row gives "market value missing". An unlisted class (`listed.<class>` false) needs the decimal assumption `conversion_ratio.<class>.<listed class>`, and without it the yield is withheld with that class's own reason. A class with a share count and no `listed.<class>` statement cannot be valued: the yield is withheld with the reason "market value missing" and the class named. The yield's assumption set has the version `share-classes.<report id of the latest report>`, `share-classes.annual.2025-12-31` in the builder, and that report's period end as `effective_date`.

**Share class names (decision 97).** A class name holds no dot, wherever it is named: in a `shares_outstanding.<class>` row, in a `closing_price.<class>` row, in a `listed.<class>` statement and in each of the two class names of a `conversion_ratio.<class>.<listed class>` assumption. The yield refuses a class named with a dot. The market value, the note on the share counts, the provider difference and the yield are withheld with a reason that names the class, or the assumption when only a ratio name shows the dot. Rationale: the method finds a ratio by the prefix `conversion_ratio.<class>.`, so a class name with a dot reads two ways. The currency of a refused price row is not compared with the currency of FCF (decision 102). A class with a usable ratio beside a dotted ratio name is refused the dotted name by its name and is also said to have more than one conversion ratio (decision 103).

**Which rows name a class (decision 100).** A class is named by a `listed.<class>` statement and by a `closing_price.<class>` row of any day in table `market`. A named class without a share count in the latest report leaves the market value missing and withholds the yield with that reason and the class named.

**The note on the share counts (decision 99).** Output `share_count_note` is one text of at most 4096 characters. It holds one part for each class that is valued, in class name order, and then the part `later buybacks or issuance are not reflected`. A part reads `<class>: <count> shares at scale <scale> as of <balance date>, from report <report id>`, and the parts are joined by a semicolon and a space. `<count>` is the count as its row states it, in plain notation and not brought to another scale; `<scale>` is the row's `context.scale`; `<balance date>` is the row's `observation_date`; `<report id>` is the identity of the latest share-count report. In the example the note is `ordinary: 100 shares at scale 6 as of 2025-12-31, from report annual.2025-12-31; later buybacks or issuance are not reflected`. Its context has unit `note`, quantity `stock`, and the latest balance date among the counts as `period_end`. The method and the reference each build the text from the rows. A text longer than 4096 characters withholds the note alone with its reason.

**Period incomplete (controller ruling).** The period is incomplete when `context.period_end` of the `annual_fcf` rows is later than `cutoff.observation_date`, or when their `context.fiscal_period` does not begin with `FY`. No day count is used. The builder's rows carry `FY2025` and the period end 2025-12-31, before the cutoff date 2026-03-31.

### Outputs of the valuation

Task 8.1 fixed the outputs of `issuer_fcf_valuation@1`; the mapping had named none. Ten are amounts in the valuation currency and scale: `equity_cash_flow_year_1` to `equity_cash_flow_year_5` (flows over their year, statement sign), `year_six_equity_cash_flow` (a flow over the year after year five), `terminal_value` (a stock at the end of year five), `present_value_explicit_years`, `present_value_terminal_value` and `equity_value` (stocks at the valuation date). Two are texts with unit `note`: `excess_cash_note` and `preferred_equity_note`. The quotients are stated at 38 significant digits, and the equity value is the sum of the shown figures stated the same way (decision 63). The rates, the noncontrolling interest value and the debt at the end of year five are inputs or trace terms and no outputs. An excess-cash rationale too long for a text output withholds the note alone with its reason; the equity value is still shown, and its trace cites the `excess_cash` assumption that holds the basis (controller ruling).

## Conventions the controller accepts with this mapping

Each item is a choice that neither a contract nor an owner decision forces. The builder and its test implement all of them.

1. **Line and report in the line name.** `metric_id` is `<house line>@<report id>`. House line names contain no `@`.
2. **Report identity.** `<report type>.<period end>` with the types `annual`, `half_year` and `quarterly`, also written to `source_record_id`. Projected lines put their assumption identity in both places.
3. **Kind carrier and assignment.** The five kinds of decision 42 travel in `context.basis`, and the kind of a line is fixed by its name as the two tables state. Lines the decision does not list are assigned here: `shares_outstanding.<class>` is a `balance`, `rounding_unit` has no kind, and `finance_cost_added_back`, `current_tax_expense`, `acquisitions` and `business_disposals` take either sign. `noncash_stock_compensation` is never negative, a known limitation.
4. **Fiscal year of a balance.** A row names the fiscal year whose table it is in, so an opening balance names the year it opens. Opening and closing are told apart by the balance date alone.
5. **Report type in `context.frequency`.**
6. **Publication date at 00:00:00 UTC (decision 45).** The stamp is a claimed instant, not a display value: it is part of the table key, a snapshot refuses a row stamped after its decision instant, and predecessor availability reads it. A report published on the decision date in a zone ahead of UTC can therefore be refused.
7. **Record IDs.** `line.`, `anchor.` or `market.`, then the `metric_id` and the `observation_date`. They hold no issuer identifier.
8. **Stated absence.** `stated_absent.<house line>`, one statement per operating account, and `stated_absent.noncash_other_named_items` for "no other named item", which is a statement and never a row. For an actual year the set's version is the report identity and its effective date the period end, and the statements apply to that report only. Among the anchor-only figures, a statement is admissible for `finance_cost_added_back`, `current_tax_expense` and `income_taxes_paid` only (decision 46).
9. **Projected tables.** Rows dated in the projected year; opening balances in every year's table as the single source; `projection_owner`; `projected_net_income_excludes_interest_on_excess_cash`. The projected set's `effective_date` is the last actual fiscal year end, and year one is the year whose opening balance date equals it. Year one requires both `last_actual_year` rows.
10. **Anchor rows.** The kind from the figure's name; the fiscal period and dates of the year being checked; the unit texts and scale words above; the rounding unit as a row; report title and page in the `issuer_report_citation` entry, which a typed house line carries too; `as_of` on share counts as well as balances; the presence class of each anchor-only figure.
11. **Source of a provider line.** `source_record_id` is the report identity the line is assigned to.
12. **Tables.** Every table of a method is always present. Three kinds take null rows (decision 111): the yield's `annual_fcf`, the valuation's five year tables and the annual FCF method's `last_actual_year`. Every other table refuses a null row.
13. **Schema IDs.** `issuer_annual_fcf.inputs`, `issuer_fcf_valuation.inputs`, `issuer_equity_fcf_yield.inputs`.
14. **Slices.** `fiscal_year` for an actual year, `scenario_year` for a projected year, `scenario_year` at the last actual fiscal year for the valuation, `cutoff_date` for the yield. The valuation date is `AssumptionSet.effective_date`.
15. **Annual FCF outputs.** The output IDs and signs above; `owc_change` positive for an increase; `noncash_other_named_items` as one output, because a descriptor's outputs are fixed and named items are not; unit `code` for the status and the tie codes; `basis` `after_interest` on the two FCF outputs as the basis tag of design section 5.
16. **What each child reads.** The table contents of the three methods above.
17. **Assumption names and set versions.** The valuation's assumptions, `leverage_policy` as text with the values `debt_grows_with_terminal_growth` and `debt_held_flat`, any other value withholding the valuation, `valuation_currency` and `valuation_scale`, `listed.<class>` and `conversion_ratio.<class>.<listed class>`. The valuation set's version is the assumption identity, the yield set's `share-classes.<report id>`. A class without a `listed.<class>` statement returns "market value missing".
18. **Market rows and class names.** `closing_price.<class>` and `provider_market_capitalization`; the class name is `ListingProfile.share_class`.
19. **Wrong signs outside FCF.** A wrong-signed shown-only line, anchor or named item never withholds FCF and leaves an actual year "calculated, not validated" with the figure named. The owner confirmed this for shown-only lines (decision 47).
20. **Operating cash flow comparison.** The identity above in statement sign, with `dividends_received_investing` zero when absent. The owner confirmed the direction of each term (decision 49), so task 6.3 does not re-derive it.
21. **Controller rulings recorded here.** The owner accepted the line `owc_write_down` with kind `expense` and its shown output (decision 50), and the "period incomplete" rule (decision 51). The controller's choices are the required groups, with zero counting as a value, and the reservation of `noncash_other_named_items` for the output and the statement.
22. **Provenance of a built snapshot.** Source `evidence_bundle` with the slice entries of `slice_restriction()`, the bundle's cutoff and freeze time, plus one entry `supplied_tables` saying the rows are synthetic tables and not bundle facts.

**Invented synthetic data, not conventions.** The example states none of the following: the currency `XTS` (the ISO 4217 test code); the calendar (fiscal years 2023 to 2025, projected 2026 to 2030, cutoff 2026-03-31); the issuer, listing and bundle identifiers; the report titles and pages; and the split of each projected year's D&A, capex and closing working capital into house lines. Only the sums of the splits are the example's. No publication date is supplied, as in the example. Every synthetic year states absent the three operating accounts the example does not use, the movements it does not have and both cash-settled lines. The example gives no cash amount for the year-two acquisition, so no `acquisitions` row exists. The year-three anchor file also anchors `asset_sale_proceeds`, which the example's anchor list omits, because the design asks for an anchor of every supplied line. The example's year-three inventory write-down of 1 has no row and no anchor, as explained with `owc_write_down` above.

## Open points

1. **Share counts in a chained child.** `share_counts` holds `issuer_report` rows, and a bundle-fed table cannot select that capture. The carrier works in supplied tables and cannot reach a chained child today. Tasks 11.2 and 11.3 handle it.
2. **A second listed class's price in a chained child.** `EvidenceBundle.market_values` returns only the market facts of the listing's own class, so a chained yield child receives one `closing_price.<class>` row. Two listed classes work in supplied tables only. Tasks 11.2 and 11.3 handle it.
3. **Detail of the line checks.** The proposal above puts each line's residual in the trace and each missing anchor in a check outcome. Task 6.4 freezes it, with the rule's name.
4. **Validating a restated year.** Anchor rows carry `annual.<period end of the year checked>`, so a year taken from a later report's comparative columns cannot be anchored to that later report. Outside the example; the owner decides it when the real placeholder case is wired (decision 48), and until then such a year stays "calculated, not validated".
5. **Which provider fields become house lines.** The refusal of a provider's lump is by its reserved name (decision 60). A row under any other `noncash_<named item>` name is a named item, and an actual year that supplies it without an anchor is calculated, not validated, with FCF shown (decision 104). The acquisition design therefore maps the provider's aggregate field and every provider-calculated field to the reserved name `noncash_other_named_items`, which is refused, or to no house line.

## What would disprove this mapping

- A row built under it fails `InputSnapshotV2` validation, or a frozen contract digest moves.
- A built row has a kind other than its line's, or a one-direction line has the wrong sign.
- A line of decision 44 has neither a row nor a stated absence in a synthetic year.
- An anchor row needs a field that neither the anchor file nor the year's identity supplies.
- A parent run on a builder snapshot is refused by predecessor admission, or resolves to a row that differs from the builder's.
- The builder emits a projected line under a label other than `analyst_projection`, or the contract admits an `issuer_report` row as an estimate.
- FCF or the year-six cash flow, summed from the rows in statement sign, differs from the example.
- The comparison identity, summed from the anchor and house-line rows, gives residuals other than 0, 0 and 0, or 3, 3 and 2 without the named items.
- A projected year other than year one opens on the projected set's `effective_date`, or year one does not.
- An input row is named `noncash_other_named_items`.

`tests/factors/test_issuer_example_tables.py` tests each of these, and `tests/factors/test_frozen_contract_versions.py` the digests.
