# Roadmap

- [x] Review the [Market Monitor requirements](../.kiro/specs/market-monitor/requirements.md) and [three full-screen tabs](market-monitor.md) proposed after 1.0.0.
- [x] Review the [Market Monitor technical design](../.kiro/specs/market-monitor/design.md) and [integration findings](../.kiro/specs/market-monitor/research.md).
- [x] Review the [Market Monitor implementation plan](../.kiro/specs/market-monitor/tasks.md). Core and extended data coverage have separate acceptance criteria.
- [x] Verify the [core Market Monitor journeys](market-monitor.md#packaged-verification) with the signed Workspace candidate.
- [x] Review [Market Monitor exploration](../.kiro/specs/market-monitor-exploration/requirements.md) for local access, chart controls, linked research, session caching and related news.
- [x] Review the [shared exploration design](../.kiro/specs/market-monitor-exploration/design.md) for all seven bundled Apps.
- [ ] Review the [exploration implementation plan](../.kiro/specs/market-monitor-exploration/tasks.md) and its seven App verification journeys.
- [ ] Qualify the [additional feeds](market-monitor.md#coverage-and-release-boundaries) before enabling further financial claims. Confirm sharing with separate server accounts and verify any licensed redistribution separately.

**Equity analysis storybook, Slice 4 complete (tasks 11 and 12 complete on synthetic inputs): v2 registration, `equity_evidence@2`, legacy v1 bundle-slice retirement and zero-hit SEC removal check.** The owner approved the requirements and design on 2026-11-30 and the calculation-core revision on 2026-12-07. Slice 1 mounts the read-only v2 modeling API and adds frozen evidence bundles, verified predecessor rows and a test-only bundle-slice path. Slice 2 (tasks 4 to 10, accepted 2026-12-09) calculates annual FCF for actual and projected years, a five-year valuation with terminal value and the current equity yield on issuer-neutral supplied tables, each verified by an independent reference. Slice 3 (tasks 11.1 to 11.3, 2026-12-11) registers the three methods in signed v2 discovery with decision-111 nullable predecessor tables, regenerates `contracts/modeling/v2/`, proves real-child valuation and yield chaining plus deterministic replay on synthetic inputs, and reports the committed-bundle input gaps. Slice 4 (tasks 12.1 to 12.3, 2026-12-11) dates the retained legacy v1 real-input records by provider retrieval time, migrates `equity_evidence` once to version 2 under owner decisions 113 (A1) and 114 (B1), retires the legacy v1 bundle-slice binding under decision 115 (C1), proves real-child single-class and two-class yield verification directly from `equity_evidence@2`, and adds a portable-gate zero-hit SEC check while keeping the 14 adopted v1 payload documents byte-identical to `50020c7`. All approved tasks (tasks 11 and 12) are complete on synthetic inputs; real-issuer acquisition, balance-sheet reconciliation, forecast drivers, peer review and presentation remain open. [Requirements](../.kiro/specs/equity-analysis-storybook/requirements.md) · [Design](../.kiro/specs/equity-analysis-storybook/design-annual-fcf.md) · [Tasks](../.kiro/specs/equity-analysis-storybook/tasks.md) · [Acceptance record](../.kiro/specs/equity-analysis-storybook/acceptance-calculation-core.md) · [Slice 3 registration and evidence report](../.kiro/specs/equity-analysis-storybook/slice-3-registration-and-evidence-report.md) · [Slice 4 SEC removal and equity_evidence@2 report](../.kiro/specs/equity-analysis-storybook/slice-4-sec-removal-and-evidence-v2-report.md) · [v2 modeling path](modeling-contract.md#read-the-v2-issuer-analysis-path)

The current banker dashboard follows one earnings release through selection, checked variances, document review and a conclusion. [Microsoft example and packaged evidence](../artifacts/reviewed/events-and-documents/earnings-review.md) · [Dashboard design](dashboard-design.md#earnings-review)

[alpha-46047645104-1](https://github.com/norandom/QOpenBB/releases/tag/alpha-46047645104-1) publishes the Events and Documents earnings view and preserves the captured observations when switching between Range Bar and Range Area. [Published image and browser verification](../verification/earnings-calendar/README.md#published-alpha)

The local Events and Documents candidate passed 18 controlled scenarios and three live FMP journeys. Analysts can inspect actual and estimated earnings alongside SEC filings, transcripts and news. The Carvana check returned all four inputs. The Microsoft check found its July 30, 2025 report at row 1,334 of 1,440 after filtering by listing before applying the 250-row cap. The live App displayed all four earnings figures on edit and authenticated reopen. [Microsoft verification](../verification/earnings-calendar/README.md) · [Earlier live journeys](../artifacts/reviewed/events-and-documents/supplemental.md)

Commodities versus Technology is retired from the catalog. Rerunning setup removes an untouched seeded copy and preserves user-authored copies. [Historical packaged acceptance](../artifacts/reviewed/research-stories/packaged-acceptance.md)

The prototype is deployed. The 25-task FMP Batch B increment is complete in [alpha-44340458084-1](https://github.com/norandom/QOpenBB/releases/tag/alpha-44340458084-1), following Batch A in alpha-44132016951-1. Batch B has accepted evidence for eight event and document API operations and five representative local widget journeys. [Publication verification](../artifacts/reviewed/fmp-expansion-b/5.5-review.md) covers the public artifacts, a network-isolated API check and isolated internal-network readiness and login. Windows host-loopback transport remains unverified. Within the [24-operation expansion plan](../.kiro/specs/market-data-integrations/fmp-expansion-plan.md), Batches A and B are complete ([Batch B tasks](../.kiro/specs/market-data-integrations/fmp-expansion-b-tasks.md)). The [Batch C design](../.kiro/specs/market-data-integrations/fmp-expansion-c-design.md) covers the next five DCF and as-reported operations. The [23-task implementation plan](../.kiro/specs/market-data-integrations/fmp-expansion-c-tasks.md) is approved for implementation with a ceiling of 30 FMP sends. The [modeling foundation](../.kiro/specs/financial-modeling/tasks.md) lives in the packaged data API. Its first three tasks established the package, dependency boundaries and wire contracts. This release does not approve those implementations or new owner-server deployment.

## Delivered: prototype foundation

Scope: existing Full Workspace and installed data API. Further provider coverage, renderer families, theme changes, commands, AI, Excel and custom sources are not prerequisites. Preserve working functionality and disclose supported capabilities and gaps.

| Slice | Deliverable | Acceptance |
| --- | --- | --- |
| P1: freeze candidate | Reconcile pending fixes, fork pins and supported-capability manifest | No unrelated edits included; source identities and known gaps recorded |
| P2: CI/CD | Portable checks/publication, thin GitHub runner and Dagger image builds | Checks fail closed; PR jobs exclude publication/provider secrets; immutable image identities |
| P3: assembled prototype | Real service images in executable Compose | Existing isolated E2E proves login, supported data/widget use and diagnostics against candidate images |
| P4: install | Pull-only instructions and release manifest | Installation rehearsal; owner-run server outcome recorded separately |

Owner clarification: saved research-context persistence acceptance moves to `analyst-workspace`. Infrastructure backup/restore and rollback verification remain deferred delivery work. Neither blocks the prototype; the bind mount and existing tests remain intact.

Target: HTTP on `0.0.0.0:23003`, `qopenbb.example.com` through owner-managed cloudflared, relative bind-mounted data. The owner deploys locally with Compose; no SSH, tunnel service or Jupyter dependency.

Latest accepted chart milestone: [alpha-40652638534-1](https://github.com/norandom/QOpenBB/releases/tag/alpha-40652638534-1) includes the 36-chart historical FMP gallery in Apps. Local acceptance covers the changed combination assignment, native save, fresh authenticated reopening and retained-bind Compose recreation. [Publication evidence](../artifacts/reviewed/chart-gallery/publication-review.md) verifies the public image pair separately; browser acceptance has not been repeated on the CI image bytes. This historical chart record is separate from the current owner-confirmed prototype deployment. See the [current chart checklist](echarts-status.md) for individual chart milestones.

The completed prototype batch repairs four observed integration gaps: an absent first-login questionnaire returns HTTP 200/null, the data image packages and serves its existing widget/app catalog, optional external app previews use Workspace's existing fallback, and the data-only backend advertises an empty agent list. [alpha-40467871625-1](https://github.com/norandom/QOpenBB/releases/tag/alpha-40467871625-1) passes CI, release-asset checks, six anonymous pulls and the fresh-account assembled Compose journey. P3 and the local P4 installation rehearsal are accepted for onboarding, later login, live annual AAPL income values, refresh and clean diagnostics. The generic-widget required-symbol guard, broader provider acceptance, analyst persistence and backup/restore remain open. Current owner-reported startup is recorded below. AI remains a separate spec. See the [application review](../artifacts/reviewed/prototype-onboarding/application-review.md), [application result](../artifacts/reviewed/prototype-onboarding/application.json) and [delivery status](prototype-delivery.md#earlier-prototype-repair).

Company Research publication: [alpha-43604526965-1](https://github.com/norandom/QOpenBB/releases/tag/alpha-43604526965-1) adds the bounded Company Research App. Both CI jobs, three public assets and six anonymous image pulls are verified in the [publication receipt](../artifacts/reviewed/company-research/publication-review.md). All 13 bounded tasks are accepted. Local financial/runtime acceptance remains separate from the released CI image bytes; full IA-B, house modeling, CI-image browser and owner-server deployment are not inferred.

The preceding [alpha-42188370167-1](https://github.com/norandom/QOpenBB/releases/tag/alpha-42188370167-1) adds accepted company-name/Symbol selection to the published initial financial-input batch. On 2026-11-06 the owner confirmed that release's Linux pull/update, healthy data API, retained dashboards and working autocomplete. This owner report is separate from [local runtime and publication evidence](prototype-delivery.md); no independent server inspection or recovery check is claimed.

## Next: investment analysis and valuation

The [11-endpoint expansion design](../.kiro/specs/market-data-integrations/fmp-expansion-a-design.md) and [26-task plan](../.kiro/specs/market-data-integrations/fmp-expansion-a-tasks.md) are complete. All eleven API models and four representative widgets have actual local evidence under the unchanged 43/48 FMP request ledger; seven widgets and future AI remain unknown. Published source is root `32d1140`, API `a7c6ae2`, Workspace `bf180ef`; later acceptance metadata is separate. The internal-network CI pair checks do not repeat the local financial browser journey. The [24-operation plan](../.kiro/specs/market-data-integrations/fmp-expansion-plan.md) retains B8/C5 as follow-ons.

The bounded local increment is the [Company Research dashboard](../.kiro/specs/analyst-workspace/company-research-requirements.md): linked company selection, statements, price context, editable candidate peers and saved research configuration. [Readiness reconciliation](../.kiro/specs/analyst-workspace/research-readiness-reconciliation.md) distinguishes closed acquisition defects from unresolved financial comparability. Requirements are owner-approved. The [bounded design](../.kiro/specs/analyst-workspace/company-research-design.md) is owner-approved. The [13-task plan](../.kiro/specs/analyst-workspace/company-research-tasks.md) passed independent review, including the [owner-amendment re-review](../.kiro/specs/analyst-workspace/company-research-tasks-amendment-rereview.md) after one repair pass; task/implementation is approved, and [foundation/shared contracts](../artifacts/reviewed/company-research/verification.md) are accepted. It reuses existing Apps, groups and persistence, adds inspectable evidence and independently editable peers, and leaves house calculations in the modeling workstream.

- [x] Reconcile the completed periodic-query and statement-period work with the dated IA-A assessment.
- [x] Independently review bounded Company Research requirements, including App-template export/import.
- [x] Approve requirements and independently review the bounded design.
- [x] Approve design and independently review the 13-task implementation plan.
- [x] Approve tasks and accept the isolated foundation and shared contracts.
- [x] Accept the bounded local Company Research journey, template portability and retained-data recreation. [Runtime evidence](../artifacts/reviewed/company-research/runtime-acceptance.md).
- [x] Publish the accepted sources as [alpha-43604526965-1](https://github.com/norandom/QOpenBB/releases/tag/alpha-43604526965-1); verify image/asset identities and anonymous pullability ([receipt](../artifacts/reviewed/company-research/publication-review.md)).


The [market-data requirements](../.kiro/specs/market-data-integrations/requirements.md) are owner-approved. The [design](../.kiro/specs/market-data-integrations/design.md) is also owner-approved. The independently reviewed [first task batch](../.kiro/specs/market-data-integrations/tasks.md) is owner-approved and implementation has started: 26 bounded tasks covering shared contracts, FMP financial inputs, FRED provenance, consumer integration and milestone delivery. Later DCF, narrative and wider provider families remain explicit follow-on work. [Research](../.kiro/specs/market-data-integrations/research.md) confirms reuse of the owned OpenBB framework and retained legacy provider code. Broad exploratory provider coverage supplies the analyst dashboards; it is not limited to one example company.

The [investment-analysis contract](../.kiro/specs/analyst-workspace/investment-analysis-contract.md) defines the next analyst workflow: quarterly performance and cash conversion, defensible peer valuation, FMP DCF with a cost-of-capital/macro bridge, then linked expectations, news, transcripts and thesis context. Reuse OpenBB widgets and linking; no embedded browser is required. CFA-level analytical discipline is a quality target, not a certification claim.

- [ ] Verify actual FMP/FRED data coverage and existing implementation reuse for the first financial workflow.
- [ ] Deliver quarterly financial analysis and peer valuation, with consistent periods, metric definitions and saved research context.
- [ ] Deliver house DCF/WACC and verified sensitivities through the separate modeling layer; retain FMP DCF as an optional comparison.
- [ ] Complete linked expectations, inline news/transcripts and thesis tracking.

These are planned financial capabilities, not completed chart-rendering features. Detailed scope and acceptance are IA1-IA10 in the contract.

[First-spec closure](../.kiro/specs/openbb-self-service/prototype-closure.md) records nine completed delivery milestones and transferred/deferred obligations.

## Current bounded proposal: Company Research input readiness

The initial provider batch and company selector are complete. The completed IA-A assessment, guided by the [input requirements](../.kiro/specs/analyst-workspace/research-input-requirements.md), covered a representative nonfinancial company and at least two candidate peers, quarterly statement compatibility, dated price/share/EV inputs, FMP DCF feasibility and FRED Treasury context. [Source findings](../.kiro/specs/analyst-workspace/research-input-research.md) identify the remaining gaps without repeating completed checks. House calculations stay in the separate modeling workstream.

- [x] Reconcile completed initial-provider and company-selector milestones, including the owner-reported Linux update.
- [x] Independently review the bounded IA-A requirements: six requirements, 24 criteria, one repair pass.
- [x] Obtain owner requirements approval (2026-11-06).
- [x] Approve the bounded verification design (2026-11-06).
- [x] Approve the [six-task plan](../.kiro/specs/analyst-workspace/research-input-tasks.md) and begin implementation.
- [x] Collect the bounded real-provider evidence: 46 native FMP requests and three direct DCF probes; five live journeys passed.
- [x] Independently accept the [input assessment](../.kiro/specs/analyst-workspace/research-input-assessment.md) and IA-B readiness decision.
- [ ] Deliver quarterly analysis and peer valuation through the separately approved dashboard/model contracts. A raw-data App alone does not complete IA-B.

No deployed application change or image rebuild is part of the IA-A verification batch. IA-A is complete as a reviewed gap assessment. IA-B input and workflow readiness remain open; the [periodic-query provenance design](../.kiro/specs/market-data-integrations/periodic-query-provenance-design.md) is owner-approved. Its approved [four-task plan](../.kiro/specs/market-data-integrations/periodic-query-provenance-tasks.md) has accepted source/native integration and four real FMP cases. The separately published repair passes image, catalog and offline packaged checks; independent delivery review passed on 2026-11-10. It repairs one existing metadata omission; broader financial compatibility remains open.


- [x] Independently review the bounded [statement-period provenance contract](../.kiro/specs/market-data-integrations/statement-period-provenance-requirements.md).
- [x] Obtain statement-period requirements approval and independently review the [bounded design](../.kiro/specs/market-data-integrations/statement-period-provenance-design.md).
- [x] Obtain design approval and independently review the [seven-task plan](../.kiro/specs/market-data-integrations/statement-period-provenance-tasks.md), with provider and consumer lanes after the shared contract.
- [x] Approve the seven-task implementation plan.
- [x] Prepare isolated sources and the native provider baseline ([evidence](../artifacts/reviewed/statement-period-provenance/baseline.md)).
- [x] Accept the typed statement core contract ([evidence](../artifacts/reviewed/statement-period-provenance/core.md)).
- [x] Accept the statement consumer contract ([evidence](../artifacts/reviewed/statement-period-provenance/consumer.md)).
- [x] Accept FMP statement provenance source integration ([evidence](../artifacts/reviewed/statement-period-provenance/provider.md)).
- [x] Accept the installed statement/source join and 18-case real FMP matrix ([evidence](../artifacts/reviewed/statement-period-provenance/join.md)).
- [x] Repair optional native statement limits ([evidence](../artifacts/reviewed/statement-period-provenance/native-defaults.md)).
- [x] Accept the packaged Income/Balance/Cash browser journey ([evidence](../artifacts/reviewed/statement-period-provenance/packaged.md)).
- [x] Deliver Income, Balance and Cash period provenance ([publication](../artifacts/reviewed/statement-period-provenance/publication.md)); broader financial compatibility remains open.

## Subsequent workstreams

| Spec | Responsibility | Sequence |
| --- | --- | --- |
| [openbb-self-service](../.kiro/specs/openbb-self-service/spec.json) | Foundation and prototype delivery | Prototype delivered; [closure and remaining work](../.kiro/specs/openbb-self-service/prototype-closure.md) |
| [market-data-integrations](../.kiro/specs/market-data-integrations/requirements.md) | Broad primary FMP coverage, yfinance price gaps, FRED economic series and future providers; consistent UX with labeled provenance | After prototype; installed adapters stay in baseline |
| [financial-modeling](../.kiro/specs/financial-modeling/brief.md) | House methods, financial assertions and reproducible calculations in the existing data API | The registry and six dated factor examples are complete. The shared resolver selects the 64-session window and eligible price versions. ETF momentum, realized volatility and the DFII10 regime calculate from supplied observations. Company FCF yield calculates from eligible trailing filings and dated issuer equity market value. The ordered ETF comparison uses matched trading windows. The timing study reports regime-specific hit rates, slugging and full-path drawdown. The shared rule runner checks individual outputs against independent calculations on the supplied inputs. All six methods now have independent references for supplied inputs. The execution worker enforces resource limits, and the run store preserves immutable evaluations for their owners. The evaluation service now saves traced runs from supplied snapshots or the configured FRED series route. Each refresh retains separate acquisition and run IDs. The internal HTTP listener now verifies Workspace assertions for discovery, evaluation and owner-scoped reads. Signed widget and app discovery now expose a saved result by run and output ID. The provider and saved-output consumer contracts now have reproducible exports and exact revision and digest pins. The compatibility gate now compares candidate bindings and exercised responses against the adopted saved-output contract (9.2). Changed contract IDs now select their required checks and expose coverage gaps (9.3). All six factor methods now produce owner-scoped saved evaluations (factor task 15). Workspace now forwards authenticated sessions to the private modeling API (10). Native widgets now evaluate issuer FCF yield and reopen saved runs (11). The source-stage analyst journey passed with real FMP inputs, retained-state recreation and provider access during a modeling outage (12.1). The digest-pinned Docker candidate passed the three-phase Playwright journey (12.2). The published [modeling-v0.1.0 prerelease](https://github.com/norandom/QOpenBB/releases/tag/modeling-v0.1.0) passed all three phases against the GHCR digests, closing task group 12. The current banker workflow follows a single issuer from release selection to checked earnings variances and supporting evidence. [Contract verification](modeling-contract.md) See the [factor task sequence](../.kiro/specs/factor-signals/tasks.md) |
| [analyst-workspace](../.kiro/specs/analyst-workspace/requirements.md) | Saved research context, widgets, commands, linked instrument/time views, Bloomberg-inspired theme and remaining renderer/table functionality | After prototype; build on existing work |
| [workspace-ai](../.kiro/specs/workspace-ai/requirements.md) | Anthropic, grounding, streaming and recovery | Independent of prototype |
| [openbb-excel](../.kiro/specs/openbb-excel/requirements.md) | Add-in, generated functions, authentication and Office acceptance | Retained dependency: Anthropic accepted first |
| [custom-data-source](../.kiro/specs/custom-data-source/requirements.md) | Own datasets and later PostgreSQL | Deferred |

Build the analyst experience on existing widget, theme and ECharts work. FMP, yfinance and FRED should use interchangeable interaction patterns where their data contracts permit, with provider provenance visible. Shared controls must preserve instrument identity, time ranges, currency, units and frequency rather than imply that different datasets are equivalent.

The [capability reuse inventory](capability-reuse.md) anchors the next analyst slice in existing OpenBB source and installed catalog evidence. After the current delivery, uv/Python packaging and Valkey work, specify a Company Research App with one shared name/symbol selection across price, profile, statements, news, earnings calls and analyst views. Reuse the existing App JSON, widget controls, linked groups, tables and chart renderers; extend missing installed catalog/provider paths in small increments. Each increment needs source, installed configuration, real-provider and save/reopen acceptance before broader provider expansion. Existing mechanisms are not proof that the proposed App already works; the successor requirements remain scope stubs until their bounded contract is approved.

Renderer responsibilities belong to analyst-workspace:

| Renderer | Existing scope and remaining work |
| --- | --- |
| ECharts | Integrated table charts for selected families; remaining controls, families and saved-state behavior need their own acceptance |
| Perspective 5.6 | Packages, runtime host and isolated tests exist; production dashboard binding and analytical workflow acceptance remain open |
| Plotly | Retain useful supported widgets and their financial semantics |
| Highcharts | Dependencies/imports removed; legacy `ChartHighcharts` still maps to `UnsupportedRenderer`. Full former-caller parity remains open |

These renderer obligations do not block the prototype. Full original visual parity is not a prototype release gate. The Bloomberg-inspired theme should extend the existing work and keep widget controls, commands and linked views consistent.

Quant plugins remain later work. Successor specs are initialized scope descriptions, not approved detailed requirements or tasks. Do not generate all their implementation plans before shipping the prototype.

## Breadth and end-to-end checks

[Spec ownership](../.kiro/spec-ownership.toml) records transferred obligations. The existing [breadth map](../.kiro/breadth.toml) retains historical criteria, actual tests and evidence. New capability records need one owning spec/criterion, implementation state, actual test paths, evidence identity and release relevance. Planned checks never count as passing tests.

The [provider map](provider-coverage.md) describes horizontal scope. Track provider availability separately from adapter, widget, consistency and E2E acceptance. Shared semantics cover readable identities, units, time, provenance and linking; provider origin should not change the analyst's interaction pattern.

Keep isolated Playwright/CDP, bounded xdist, financial semantics and existing persistence and failure/recovery regressions. Run affected checks per change and the integrated prototype journey at the release gate. Saved research-context acceptance belongs to analyst-workspace; infrastructure backup/restore and rollback verification remain deferred. Publish concise reviewed evidence; do not turn each check into another planning project.

The [agile delivery amendment](../.kiro/steering/delivery-workflow.md) supersedes older sequencing and whole-spec gates. Retain independent review, complexity caps and per-task commits. Transfer unfinished work without marking it complete.

## Active chart delivery queue

The owner authorized starting the next family while the accepted predecessor finishes publication on 2026-10-24. Each release remains pinned to its accepted source; the installed Compose environment is unchanged by development.

| Order | Work | State | Dependency |
| --- | --- | --- | --- |
| 1 | Nightingale | Accepted and published | Tagged assets and public image pulls verified |
| 2 | [Radial Column and Radial Bar](../.kiro/specs/analyst-workspace/radial-milestone.md) | Accepted and published; owner approved both appearances | RC5 assets and anonymous pulls verified |
| 3 | [Treemap and Sunburst](../.kiro/specs/analyst-workspace/hierarchy-milestone.md) | Accepted and published for onboarded users; both appearances approved | H5 assets and anonymous pulls verified |
| 4 | [Heatmap](../.kiro/specs/analyst-workspace/heatmap-milestone.md) | Accepted and published for onboarded users | HM5 assets and anonymous pulls verified |
| 5 | [Funnel, Cone Funnel and Pyramid](../.kiro/specs/analyst-workspace/funnel-milestone.md) | Accepted and published for onboarded users | F5 tagged assets and public image pulls verified |
| 6 | [Stacked Line and 100% Stacked Line](../.kiro/specs/analyst-workspace/stacked-line-milestone.md) | Accepted and published | Continue with the next bounded roadmap item |
| 7 | [Sankey](../.kiro/specs/analyst-workspace/sankey-milestone.md) (additional chart type) | Accepted and published; light/dark appearances approved | Tagged assets and public image pulls verified |
| 8 | [Theme Settings preview](../.kiro/specs/analyst-workspace/theme-preview-milestone.md) | Accepted and published; Padding works and both appearances approved | TP4 tagged assets and public image pulls verified |
| Later | Remaining caller/table obligations | Open | Follow the capability matrix and actual original reachability |

Renderer and control lanes may run concurrently after their shared contract is accepted. Shared application integration, local heavy checks and publication gates remain serialized. This queue does not mark planned tests or unsupported original paths complete.

- [x] Close the [first-login onboarding, catalog, preview and agent-discovery batch](../.kiro/specs/openbb-self-service/first-login-diagnostics.md) with the independently accepted published-image Compose journey and local installation rehearsal.
- [x] Record owner-confirmed Linux update, retained dashboards and working company autocomplete (2026-11-06).
- [ ] Complete the generic-widget empty-required-symbol guard; broader provider and analyst workflows retain separate acceptance.
- [ ] Complete [shared advanced image, gradient and pattern palettes](../.kiro/specs/analyst-workspace/advanced-palettes.md) with renderer, persistence and export acceptance. Owner decision on 2026-10-26: track this separately while Funnel proceeds with stock/plain CSS colors.

## Historical analyst gallery

The current [gallery milestone](../.kiro/specs/analyst-workspace/historical-gallery-milestone.md) packages fixed FMP observations around January 2025 into reusable dashboards. It adds no chart renderer. The [analyst guide](chart-gallery.md) explains the questions, dimensions and transformations for all 36 chart types.

- [x] Verify native saved states and deterministic historical projections.
- [x] Implement packaged snapshot lookup and discovery without replacing the existing catalogs.
- [x] Verify all rendered examples and retained-state recreation in the assembled application.
- [x] Capture and review the README overview and all 36 per-chart screenshots.
- [x] Publish the gallery in the prebuilt images.

First data batch progress ([tasks](../.kiro/specs/market-data-integrations/tasks.md)):

[Company name autocomplete with adjacent Symbol](company-selection.md) is accepted: 10/10 tasks passed on 2026-11-06, including real FMP data, compatible groups, independent comparison/FRED and retained-state reopening. [Task plan](../.kiro/specs/analyst-workspace/company-selector-tasks.md) and [acceptance](../artifacts/reviewed/company-selector/20261106-acceptance-review.md). The larger analyst-dashboard sequence remains separate.

- [x] Accept packaged company selection and retained-state reopening.
- [x] Publish and verify the company-selector milestone alpha: [alpha-42188370167-1](https://github.com/norandom/QOpenBB/releases/tag/alpha-42188370167-1).

- [x] Restore and characterize the existing provider verification baseline.
- [x] Implement typed financial metadata through the native result envelope.
- [x] Implement safe financial failures and separate query/result validation.
- [x] Harden FMP transport while preserving baseline consumers.
- [x] Preserve FRED acquisition times through versioned disk, memory and coalesced requests.
- [x] Add financial metadata to existing FMP profile and income without baseline contract changes.
- [x] Preserve generic FRED series semantics and observation provenance.
- [x] Restore the initial FMP datasets, wire shared service contracts and verify the bounded real-provider queries; [26/26 first-batch tasks](../artifacts/reviewed/financial-input-milestone/accepted.md) are accepted. Wider families remain open.

## FMP statement adapter checkpoint

- [x] Restore bounded balance-sheet and cash-flow adapters with signed/null values, period/date semantics and acquisition provenance. Ten of26initial data tasks are accepted. [Reviewed evidence](../artifacts/reviewed/market-data-statements/accepted.md).
- [x] Register the initial restored datasets and verify installed contracts and scoped live access in tasks 5.1-6.3, recorded below. Historical source-only checkpoints retain their original scope.

At that historical checkpoint these adapters were source-only; the initial batch is now published through task 6.3 below. The separate modeling workstream remains queued after verified provider inputs.

## FMP discovery and daily-price checkpoint

- [x] Source adapters for named/symbol discovery, provider peer candidates and bounded daily prices accepted. Twelve of 26 initial data tasks are accepted. [Evidence](../artifacts/reviewed/market-data-discovery-prices/accepted.md).
- [x] Complete initial periodic metrics, ratios and enterprise-value inputs, then register consumers and verify the scoped real-provider queries through tasks 5.1-6.3.

No image was published at that adapter-only checkpoint; task 6.3 below records subsequent publication.

## FMP metrics and ratios checkpoint

- [x] Source adapters for periodic key metrics and ratios, with explicit units, provider-calculation labels and unsupported TTM modes. Fourteen of 26 initial data tasks accepted. [Evidence](../artifacts/reviewed/market-data-metrics-ratios/accepted.md).
- [x] Add initial enterprise-value inputs and complete schema/runtime integration, scoped live-provider verification and the packaged Income journey through tasks 5.1-6.3. Full analyst workflows remain open.

No image was published at that source-only checkpoint; task 6.3 below records subsequent publication.

## Enterprise inputs and schema prerequisite, 2026-10-29

- [x] Typed enterprise-value input dataset and isolated native command accepted. Fifteen of 26 initial tasks are source-accepted. [Evidence](../artifacts/reviewed/market-data-enterprise-schema/accepted.md).
- [x] Task 4.1: authoritative financial schema projection. All eleven [repair tasks](../.kiro/specs/market-data-integrations/financial-annotations-tasks.md) are accepted, with real native registry/route agreement, 389 affected tests and final source/size review. [Acceptance evidence](../artifacts/reviewed/annotations-native-join/accepted.md). Initial batch: 26/26 accepted and published. Broader market-data families remain open follow-on work.
- [x] Task 4.2: descriptor-driven explicit provider guard; baseline defaults preserved, omitted selections rejected before execution. [Acceptance](../artifacts/reviewed/market-provider-policy/accepted.md). Installed service activation is accepted in task 5.2.
- [x] Task 4.3: scoped safe API failure component, native mounted-route/canary checks and legacy status compatibility. [Acceptance](../artifacts/reviewed/market-http-errors/accepted.md). Installed service activation is accepted in task 5.2.
- [x] Task 4.4: preserve and validate financial catalog descriptors and detect consumer drift. [Acceptance](../artifacts/reviewed/market-financial-catalog/accepted.md).
- [x] Task 4.5: schema-driven discovery and a versioned coverage index for all thirteen FMP families, with separate source, access and consumer evidence. [Acceptance](../artifacts/reviewed/market-financial-discovery/accepted.md).
- [x] Task 5.1: register/mount the accepted first-batch models in an exact-source installed candidate. [Acceptance](../artifacts/reviewed/market-provider-registration/accepted.md).
- [x] Task 5.2: activate discovery, provider policy and safe errors in the exact-source installed service. [Acceptance](../artifacts/reviewed/market-runtime-integration/accepted.md).
- [x] Task 5.3: eleven reusable native widgets and coordinated source/catalog pin promotion. [Acceptance](../artifacts/reviewed/market-financial-consumers/accepted.md).
- [x] Task 6.1: real FMP financial inputs and FRED Treasury context, source/API equality and scoped access evidence. [Acceptance](../artifacts/reviewed/market-live-financial-inputs/accepted.md).
- [x] Task 6.2: packaged native Income exploration across companies/periods, visible real values, error recovery and save/reopen. [Acceptance](../artifacts/reviewed/market-packaged-financial/accepted.md). Eleven definitions are discovered; this is one complete UI journey.
- [x] Task 6.3: publish and verify both images, the tagged prerelease, three installation assets, six anonymous pulls and installed native catalog. [Acceptance](../artifacts/reviewed/financial-input-milestone/accepted.md). Initial batch complete; the wider specification remains open.

The repair keeps static financial declarations in one owner, with dynamic FRED/result semantics resolved at runtime. Existing adapter values and installed baseline behavior remain intact.

## Native development workflow

- [x] Approve the [native Windows workflow requirements](../.kiro/specs/native-development-workflow/requirements.md): Podman/Compose runtime, native Dagger and Playwright migration.
- [x] Approve the independently reviewed [migration design](../.kiro/specs/native-development-workflow/design.md).
- [x] Approve the reviewed [15-task implementation plan](../.kiro/specs/native-development-workflow/tasks.md).
- [x] Qualify the native toolchain and command/environment entry: [task 2 evidence](../artifacts/reviewed/native-development-workflow/entry.md).
- [x] Verify Windows private-file permissions and checked-handle access: [task 3.1 evidence](../artifacts/reviewed/native-development-workflow/windows-private.md).
- [x] Accept private-file lifecycle and Windows interruption recovery: [task 3.2 evidence](../artifacts/reviewed/native-development-workflow/session-lifecycle.md). Actual POSIX execution remains in the Linux acceptance task.
- [x] Freeze validated runtime descriptors and pipe-only private IPC: [task 4 evidence](../artifacts/reviewed/native-development-workflow/runtime-descriptor.md). Compose, browser and build lanes can now proceed independently within the worker cap.
- [x] Accept native synthetic browser infrastructure: [task 7 evidence](../artifacts/reviewed/native-development-workflow/native-browser.md). Financial consumers and journeys remain separate.
- [x] Verify actual native Compose startup, bind mapping and login: [task 5 evidence](../artifacts/reviewed/native-development-workflow/compose-startup.md). Recreation and cleanup are accepted in task 6.
- [x] Accept native build-command adapters: [task 9 evidence](../artifacts/reviewed/native-development-workflow/native-build-adapters.md). Actual foundation export/load is accepted in task 10.
- [x] Accept the checked browser-consumer bridge: [task 8 evidence](../artifacts/reviewed/native-development-workflow/browser-consumer.md). Fork pin promotion and application journeys remain in the integration step.
- [x] Verify state-preserving recreation and owned cleanup: [task 6 evidence](../artifacts/reviewed/native-development-workflow/compose-lifecycle.md). POSIX explicit directory deletion fails closed; final Linux acceptance is recorded below.
- [x] Qualify pinned native Dagger foundation export/load: [task 10 evidence](../artifacts/reviewed/native-development-workflow/native-build-qualification.md). Group 5-10 is complete; application-image builds and financial journeys follow the command/source join.
- [x] Join native commands and reviewed source pins; synthetic verification remains distinct from financial acceptance.
- [x] Qualify both native-built application images, generated-file permissions and retained-state recreation: [task 11.2 evidence](../artifacts/reviewed/native-development-workflow/native-application-image.md). Financial browser acceptance and final Linux checks are accepted below.
- [x] Correct container DNS selection and verify packaged widget discovery on Podman. [Acceptance](../artifacts/reviewed/native-development-workflow/podman-dns-acceptance.md). The AAP guard correction and all selected financial journeys are accepted. [Financial evidence](../artifacts/reviewed/native-development-workflow/financial-browser-acceptance.md).
- [x] Complete private session storage, Compose, Dagger and Playwright migration, including Linux compatibility acceptance. [Closeout](../artifacts/reviewed/native-development-workflow/native-migration-closeout.md). [Task graph](../.kiro/specs/native-development-workflow/tasks.md). Sol workers own separate implementation lanes; Astra reviews difficult integration and the controller joins evidence. Linux CI and server deployment stay supported.
