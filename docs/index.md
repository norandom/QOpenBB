# QOpenBB documentation

**Equity analysis storybook, calculation core awaiting the owner's acceptance.** The plan covers a five-year historical balance sheet, three-year linked forecast, FCF yield construction and peer equity factors. Its first slice mounts the read-only v2 modeling API, with evidence bundles and an analysis path that run only in tests. Its second slice calculates the core on issuer-neutral supplied tables: annual FCF for actual and projected years, a five-year valuation with terminal value, and the current equity yield, each verified by an independent reference and run in one chain. The three methods are not registered on any route, and no analyst-facing storybook is available yet. [Specification](../.kiro/specs/equity-analysis-storybook/requirements.md) · [Acceptance record](../.kiro/specs/equity-analysis-storybook/acceptance-calculation-core.md) · [v2 modeling path](modeling-contract.md#read-the-v2-issuer-analysis-path)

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
