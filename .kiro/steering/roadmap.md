# Roadmap

Updated 2026-12-11. Issuer valuation starts with three completed annual periods, five projected years and terminal value. The calculation core (annual FCF, the valuation and the equity yield, each with an independent reference) was accepted on supplied tables on 2026-12-09. Slice 3 (tasks 11.1 to 11.3, 2026-12-11) registered the three methods on the v2 path with decision-111 nullable predecessor tables, proved real-child chaining and deterministic replay on synthetic inputs, and delivered the committed-bundle feasibility report. Slice 4 (tasks 12.1 to 12.3, 2026-12-11) completed all approved tasks (tasks 11 and 12) on synthetic inputs: it removed SEC/EDGAR/form/accession sources from maintained FCF and valuation work, migrated `equity_evidence` to version 2 (decisions 113 and 114), retired the legacy v1 bundle-slice binding (decision 115), proved real-child single-class and two-class yield verification directly from `equity_evidence@2`, and added a portable-gate zero-hit SEC check while keeping all 14 adopted v1 payload documents byte-identical to `50020c7`. Approval of the earlier factor applied to the installed v1 yield. [Current FCF requirements](../specs/equity-analysis-storybook/requirements.md#4-model-annual-fcf-and-interpret-yield) · [Acceptance record](../specs/equity-analysis-storybook/acceptance-calculation-core.md) · [Slice 3 registration and evidence report](../specs/equity-analysis-storybook/slice-3-registration-and-evidence-report.md) · [Slice 4 SEC removal and equity_evidence@2 report](../specs/equity-analysis-storybook/slice-4-sec-removal-and-evidence-v2-report.md)

The Ubuntu financial dashboard journey passed. The modeling foundation has an approved task plan. The research story requirements, design and tasks are approved. Source qualification and the contract fixtures are accepted. The retrieved-price method passed the live ETF check.

## Delivery sequence

1. **Ubuntu dashboard baseline completed, 2026-11-25.** The canonical Company Research Playwright test passed its initial and retained-recreation phases on packaged release `alpha-44340458084-1` with native Docker Compose. All 54 required captures matched. The owner waived the FMP request ceiling for this run. [Handover](../handover.md)
2. **November 2026 factor release.** The installed v1 company yield uses trailing twelve-month operating cash flow less capital expenditures, equity market value on the observation date and filings available by that date. Both price factors use 64 consecutive closes over 63 trading sessions. The [factor requirements](../specs/factor-signals/requirements.md) record the reopened FCF criterion. The agreed regime compares DFII10 with its value 63 trading sessions earlier; a positive, negative or zero change means rising, falling or flat. A missing DFII10 endpoint yields insufficient data. [Factor brief](../specs/factor-signals/brief.md)
3. **Extend the existing data API.** The owner identified `qopenbb-data-api` as the analytics runtime. The versioned registry and dated examples for six methods passed review. The trading-session resolver supplies the 64 scheduled dates and eligible close versions. The first three methods calculate ETF momentum, realized volatility and the DFII10 regime from supplied observations. Company FCF yield uses dated issuer cash flows and equity market value. The ordered comparison reports momentum and volatility spreads on matched windows. The timing study uses prior-session decisions, benchmark-relative outcomes and a chronological exposed wealth path. [Factor tasks](../specs/factor-signals/tasks.md)
4. **Connect verified calculations to saved runs.** Independent references now recalculate all six factor methods from dated inputs. Bounded execution and owner-scoped persistence passed review. The evaluation service now maps acquired inputs, verifies calculations and saves owner-scoped runs. The internal HTTP routes now authenticate evaluation and saved-run reads (8.1). Saved-output widget and app discovery now preserve exact values, checks and freshness (8.2). The provider bundle and its initial saved-output consumer now have immutable counterpart pins (9.1). Candidate contracts and exercised financial results now pass a saved-output compatibility gate (9.2). Changed contract IDs now select their required checks (9.3). All six methods now run through authenticated evaluation and saved-output reads (factor task 15). The authenticated Workspace bridge now carries the validated session identity to the private modeling service (10). Native Workspace widgets now bind issuer FCF evaluations to saved results (11). The source-stage analyst journey passed with real FMP inputs, retained-state recreation and provider access during a modeling outage (12.1). The digest-pinned Docker candidate passed the three-phase Playwright journey (12.2). The published [modeling-v0.1.0 prerelease](https://github.com/norandom/QOpenBB/releases/tag/modeling-v0.1.0) passed all three phases against the GHCR digests, closing task group 12. [Foundation plan](../specs/financial-modeling/tasks.md) The verified fund inputs cover two disjoint windows; derive each lookback only from adequate history within its window. [Input checkpoint](../../docs/provider-coverage.md#cross-asset-and-macro-inputs-checkpoint-2026-11-18)
5. **Build and accept the commodities-versus-technology App.** The comparison and saved-run contracts passed review. The catalog includes the story. The packaged preflight verified three ETF spreads, reopened all four saved runs and confirmed the dated DFII10 withholding. Workspace now verifies each saved output and filters dashboard saves and template imports and exports. The selection controller submits the models in sequence and can retry a missing result at the saved cutoff. The native widget presents the price, risk and real-yield findings with dated drill-downs and keyboard controls. The packaged App opens the catalog story and recovers the verified spread after a modeling outage. Keyboard selection, the dated price and risk evidence, and recovery from insufficient history passed on Ubuntu. Fresh login restored the original runs after a controlled revision. The packaged Ubuntu acceptance and rollback identities are recorded in the [final report](../../artifacts/reviewed/research-stories/packaged-acceptance.md). [Story tasks](../specs/research-stories/tasks.md) · [Source qualification](../specs/research-stories/source-qualification.md)
6. **Follow with Events and Documents, then DCF.** The owner approved the [earnings evidence requirements](../specs/events-and-documents/requirements.md). The installed App passed controlled and live financial verification. Actual and estimated earnings, missing estimates, document drill-down, save and reopen were verified across the bounded journeys. [Implementation and verification](../specs/events-and-documents/tasks.md) Before building the DCF drill-down, review Batch C design and tasks, then verify provider DCF, custom DCF and as-reported statement inputs. Use the accepted inputs for a step-by-step valuation story. [Expansion plan](../specs/market-data-integrations/fmp-expansion-plan.md)

## Overview

QOpenBB should demonstrate step-by-step finance that makes sense to quants and portfolio managers. The owner invests from a macro, regime-based perspective and compares asset groups, for example commodities against technology. The goal is a set of shipped research stories: each opens with one question, walks through evidence in ordered steps with charts and source rows, and ends in a stated conclusion (supported, not supported or insufficient data). The subject of a story can be changed, and the whole story re-runs.

The chosen approach is narrow first. Verify the cross-asset and macro inputs with live requests, then build one thin end-to-end slice: a minimal calculation service with three simple factors and one regime rule, each with validation checks, feeding one story App. Wider scope follows in later slices.

## Approach Decision

- **Chosen**: verify inputs, then a thin modeling slice. The first story asks whether the selected commodity proxy outperformed the selected technology proxy. The modeling service verifies the return spread on retrieved historical closes and supplies realized volatility and point-in-time real-yield context. The App binds all steps to the selected pair and date.
- **Why**:
  - The accepted checkpoint covers six ETFs and eight FRED series. Missing observations, weekly series and disjoint fund windows constrain which comparisons the first story can support.
  - The existing data API hosts the modeling package. Widgets display the values and calculation evidence returned by that service.
  - Timing signals look good in-sample easily. Validation diagnostics in the first slice keep the demo credible to a quant.
- **Rejected alternatives**:
  - *Verified snapshot story*: pre-computed from captured data with saved charts, as the chart gallery does. Fast, but fixed baskets and date; a quant may read it as canned.
  - *Live widgets without calculations*: changeable, but shows no factors and is not convincing.
  - *All seven factors and every App at once*: several specs of work before any demo.

## Scope

- **In**:
  - live verification of cross-asset and macro inputs, with licence status recorded beside provenance
  - a minimal financial-modeling service and simple, transparent factors: momentum, volatility, FCF yield and a FRED-based regime rule first; then sector rotation, carry and credit stress
  - diagnostics per signal: hit rate, slugging ratio (average winner over average loser across a universe), drawdown, and look-ahead, survivorship and coverage limits
  - an expected-returns decomposition in the style of Ilmanen's *Expected Returns*, as a later model
  - story Apps shipped in the catalog, with a changeable subject, charts from the existing library and drill-down to source rows
  - later stories: Events and Documents (Batch B inputs), a DCF drill-down with gated validation steps (Batch C inputs), and an upgraded Company Research App
  - a private interface through which an external owner model can supply regime and factor-timing signals
- **Out**:
  - re-implementing or publishing the owner's proprietary factor-timing system; its content never enters repositories, contracts, fixtures, releases or evidence mirrors
  - shipping provider data: the tool ships none, and each installation fetches with its own keys
  - portfolio or trade inputs, order execution, and investment advice
  - a visual redesign of the Workspace; stories stay inside the existing shell and controls
  - constituent-level sector baskets in the first slice; ETF or index proxies stand in until constituents data is accepted

## Constraints

- Formulas live in the modeling service, never in widgets (`analyst-workspace/house-modeling-reflection.md`). Every metric shows definition, source, units, period, as-of date and basis.
- Prices are split-adjusted only, one symbol per request, in five-year windows. Returns built on them are not total returns and must say so.
- Credit-spread series from ICE BofA and Moody's on FRED are copyrighted, restricted to internal use, and ICE history is cut to three years. Credit stress needs inputs that may be shown, such as Federal Reserve stress indexes or Treasury-based measures, to be verified.
- FRED-based views carry the required FRED notice and per-series copyright text.
- Showing fetched provider data to other people is governed by each installation's own provider terms. FMP history depth and asset-class access depend on the plan tier; verification records the earliest date returned per symbol class.
- Polars 2.x does not preserve row order by default: sort by date explicitly, pin the major version and test it.
- Existing gates apply: requirements, design and tasks approval per spec; independent review per task; real-data browser acceptance per story; 400/300/50 complexity caps; one delivery slice active at a time.
- Curated Apps currently drop saved chart state on live widgets. Story Apps need that restriction lifted in a reviewed way.

## Boundary Strategy

- **Why this split**: inputs, calculations and presentation change for different reasons and are reviewed by different checks. Provider adapters prove what the data is. Factor models prove what a number means and when it is valid. Stories prove that an analyst can follow the reasoning. Keeping the private model behind its own interface lets public work proceed without touching proprietary content.
- **Shared seams to watch**:
  - the result contract between the modeling service and Workspace widgets (values, check states, provenance)
  - licence status and provenance carried from provider inputs through to story steps
  - the shared subject and date context that drives every step of a story
  - the point where a private signal replaces a transparent regime rule, without leaking into public artifacts

## Existing Spec Updates

- [x] market-data-integrations -- Accepted the bounded six-ETF and eight-series FRED input checkpoint on 2026-11-18. Rights-label enforcement, WTI typing and the recent-window row-count label remain open. [Handover](../handover.md)
- [ ] financial-modeling -- Extend the existing data API with the foundation subset needed to run and validate one model and project its results to widgets. Confirm the existing module boundaries and method inputs before execution.
- [ ] openbb-self-service -- Shared date-range context across widgets, and saved chart state on live widgets in curated Apps. Dependencies: none
- [ ] market-data-integrations -- Batch C: provider DCF, custom DCF and as-reported statements. Dependencies: none
- [ ] market-data-integrations -- Sector classification, sector performance and constituents for sector rotation beyond ETF proxies. Dependencies: cross-asset and macro input verification
- [ ] analyst-workspace -- Bring the Company Research App to the story standard and link it to the shared subject context. Dependencies: research-stories

## Direct Implementation Candidates

- [ ] fred-attribution-notice -- Add the required FRED notice and per-series copyright text to FRED-based views; a small display change with no new boundary.

## Specs (dependency order)

- [ ] factor-signals -- Simple, transparent factors with regime conditioning, timing signals and validation diagnostics, computed in the modeling service. Execution depends on the modeling foundation and accepted inputs for each factor.
- [ ] research-stories -- Step-by-step story Apps with a stated question, ordered evidence steps, a changeable subject and a stated conclusion. Dependencies: factor-signals
- [ ] private-signal-seam -- A private interface for externally computed regime and factor-timing signals, kept out of all public artifacts. Dependencies: factor-signals
