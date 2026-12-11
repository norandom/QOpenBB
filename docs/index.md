# QOpenBB documentation

**Equity analysis storybook, Slice 4 complete (tasks 11 and 12 complete on synthetic inputs): v2 registration, `equity_evidence@2`, legacy v1 bundle-slice retirement and zero-hit SEC removal check.** The plan covers a three-year historical record, five-year linked forecast, annual FCF, terminal valuation, current equity yield and peer equity factors. Slice 1 mounts the read-only v2 modeling API with evidence bundles and predecessor rows; Slice 2 implements and verifies the three calculation-core methods on supplied tables (accepted 2026-12-09); Slice 3 (tasks 11.1 to 11.3) registers `issuer_annual_fcf@1`, `issuer_fcf_valuation@1` and `issuer_equity_fcf_yield@1` in signed v2 discovery with decision-111 nullable predecessor tables, proves real-child valuation and yield chaining plus deterministic replay on synthetic inputs, and delivers the committed-bundle feasibility report. Slice 4 (tasks 12.1 to 12.3, 2026-12-11) removes all SEC/EDGAR/form/accession sources from maintained FCF and valuation work, migrates `equity_evidence` to version 2 (decisions 113 and 114), retires the legacy v1 bundle-slice binding (decision 115), proves real-child single-class and two-class `issuer_equity_fcf_yield@1` verification directly from `equity_evidence@2`, and adds a portable-gate zero-hit SEC check while keeping all 14 adopted v1 payload documents byte-identical to `50020c7`. No analyst-facing storybook or real-issuer acquisition is available yet. [Specification](../.kiro/specs/equity-analysis-storybook/requirements.md) · [Acceptance record](../.kiro/specs/equity-analysis-storybook/acceptance-calculation-core.md) · [Slice 3 registration and evidence report](../.kiro/specs/equity-analysis-storybook/slice-3-registration-and-evidence-report.md) · [Slice 4 SEC removal and equity_evidence@2 report](../.kiro/specs/equity-analysis-storybook/slice-4-sec-removal-and-evidence-v2-report.md) · [v2 modeling path](modeling-contract.md#read-the-v2-issuer-analysis-path)

## Install and operate

| What you need to do | Where to start |
| --- | --- |
| Install Workspace, the data API and modeling with Docker Compose | [Quick start](../README.md#start-with-docker-compose) · [Installation settings](install.md#configure) |
| Sign in, connect a backend or diagnose an empty dashboard | [First login](install.md#first-login-and-onboarding) · [Startup checks](install.md#check-startup-problems) |
| Update the images and keep account connections and saved dashboards | [Persistence and updates](install.md#persistence-and-updates) |
| Set up remote access or change administrator credentials | [Remote access](tips-and-tricks.md) · [Password update](install.md#update-the-bootstrap-administrator-password) |
| Operate the modeling service independently | [Modeling deployment](modeling-deployment.md) |

## Research companies and markets

| Analyst question | Guide |
| --- | --- |
| How do I select the same listing across widgets and inspect its financial statements? | [Company selection](company-selection.md) · [Company Research](company-research.md) · [Starter statement charts checked against FMP](../verification/starter-layout.md) |
| Where did reported earnings differ from FMP estimates, and which documents explain the release? | [Earnings Review](dashboard-design.md#earnings-review) · [Earnings input evidence](../verification/earnings-calendar/README.md) · [Provider coverage](provider-coverage.md) |
| What do the reporting period and source fields mean? | [Statement-period provenance](reference/statement-period-provenance.md) |
| Which chart suits my data, and what does it show? | [36 historical financial chart examples](chart-gallery.md) |

## Evaluate scope and evidence

- Assess what the workspace is designed to do and which capabilities have been exercised. [Goals](goals.md) · [Capability and test coverage](../.kiro/breadth.toml)
- Check which images were published and what passed on those images. [Release history](prototype-delivery.md) · [Published earnings and Range checks](../verification/earnings-calendar/README.md#published-alpha)
- Trace an individual result to its test or supporting data. [Evidence conventions](evidence.md) · [Reviewed artifacts](../artifacts/reviewed/README.md)

## Build your own dashboards

| What you want to do | Where to start |
| --- | --- |
| Build one banker review from a verified calculation and present its source rows | [Modeling skill](../.agents/skills/qopenbb-financial-modeling/SKILL.md) · [Visualization skill](../.agents/skills/qopenbb-dashboard/SKILL.md) |
| Choose a chart and pair it with an evidence table | [Dashboard design standard](dashboard-design.md) · [Chart gallery](chart-gallery.md) |
| Create a personal dashboard or share a reusable App template | [Dashboard authoring guide](custom-dashboards.md) · [Authoring skill](../.agents/skills/qopenbb-dashboard/SKILL.md) |
| Look up widget IDs, financial parameters and response shapes | [Data API interfaces and Swagger UI](reference/dashboard-data-api.md) |

## Develop and extend

- Find planned work, dependencies and the specification that owns a change. [Roadmap](roadmap.md) · [Milestone checklists and workstreams](delivery-history.md) · [Specification ownership](../.kiro/spec-ownership.toml)
- Set up a development environment, contribute a change or run verification. [Development](development.md) · [Contributing](contributing.md) · [Verification](verification.md)
- Extend data sources, models or visualizations. [Data runtime](data-runtime.md) · [Modeling contract](modeling-contract.md) · [Renderer capabilities](renderer-capability-matrix.md)
- Look up build contracts, chart behavior, compatibility decisions and historical tests. [Implementation reference index](implementation-references.md)
