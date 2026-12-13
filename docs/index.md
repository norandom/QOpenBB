# QOpenBB documentation

[QOpenBB 1.0.0 release notes](release-v1.md)

The [Annual cash flow review](issuer-review.md) searches FMP listings and reconciles provider observations using the [live cash flow check](live-cash-flow.md). Optional reviewed examples cover SAP, Meta and Microsoft. All nine annual FCF results and SAP’s latest equity yield are withheld on the December 12 capture. The annual FCF, current yield and five-year valuation methods have calculation-core acceptance on supplied synthetic cases. The full storybook with linked projections and peer factors remains open. [SAP review](../.kiro/specs/equity-analysis-storybook/sap-review.md) · [Annual cash-flow method](annual-cash-flow.md) · [Acceptance record](../.kiro/specs/equity-analysis-storybook/acceptance-calculation-core.md) · [Specification](../.kiro/specs/equity-analysis-storybook/requirements.md) · [v2 modeling path](modeling-contract.md#read-the-v2-issuer-analysis-path)

## Install and operate

| What you need to do | Where to start |
| --- | --- |
| Install Workspace, the data API and modeling with Docker Compose | [Quick start](../README.md#start-with-docker-compose) · [Installation settings](install.md#configure) |
| Sign in, connect a backend or diagnose an empty dashboard | [First login](install.md#first-login-and-onboarding) · [Startup checks](install.md#check-startup-problems) |
| Update the images and keep account connections and saved dashboards | [Persistence and updates](install.md#persistence-and-updates) |
| Set up remote access or change administrator credentials | [Remote access](tips-and-tricks.md) · [Password update](install.md#update-the-bootstrap-administrator-password) |
| Operate the modeling service independently | [Modeling deployment](modeling-deployment.md) |
| Connect desktop Excel to a self-hosted Workspace | [Excel add-in installation and current requirements](excel-add-in.md) |

## Research companies and markets

| Analyst question | Guide |
| --- | --- |
| How do I configure and inspect Macro, Equities and Commodities? | [Market Monitor](market-monitor.md) · [Packaged exploration checks](market-monitor.md#packaged-exploration-checks) · [Calculations and evidence](market-monitor-methods.md) |
| How do I select the same listing across widgets and inspect its financial statements? | [Company selection](company-selection.md) · [Company Research](company-research.md) · [Starter statement charts checked against FMP](../verification/starter-layout.md) |
| Where did reported earnings differ from FMP estimates, and which documents explain the release? | [Earnings Review](dashboard-design.md#earnings-review) · [Earnings input evidence](../verification/earnings-calendar/README.md) · [Provider coverage](provider-coverage.md) |
| How are annual FCF, equity yield and equity valuation calculated and checked? | [Annual cash-flow method](annual-cash-flow.md) · [SAP evidence and withholding](annual-cash-flow.md#sap-evidence-and-withholding) |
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
