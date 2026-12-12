# QOpenBB 1.0.0

This release brings company research, reported earnings, historical charts and annual cash flow review into a common QOpenBB Workspace. Financial engineers can follow an observation from the provider response to a displayed amount, a calculation and its verification.

## Install or upgrade

Use the [installation guide](install.md) with the source archive for this tag. For a reproducible installation, copy the release environment template to a new private `.env` or transfer its two image references to your existing environment. Preserve your credentials and data volumes. The repository's development defaults follow `latest`. The [modeling service](modeling-deployment.md) has its own release cycle.

- Starter, Company Research, FRED, Events and Documents and the [historical gallery](chart-gallery.md) share compact layouts. The upgrade preserves personal copies. Switching dashboards and inner tabs keeps each grid's geometry.
- [Annual cash flow review](issuer-review.md) is an optional Full deployment. Use the review override and an empty evidence directory to start with live FMP search. The source archive includes the adapter and the step-by-step guides. Supply your own provider access. Private captures and credentials stay outside the release.
- The [provider cash flow check](live-cash-flow.md) reconciles signed inputs before rounding. The [house method](annual-cash-flow.md) separately checks listing identity, accounting basis and annual evidence. Analysts choose independent sources, explain differences and supply forecast assumptions. Provider coverage varies by listing.

## Verification scope

The [browser results](../artifacts/reviewed/dashboard-v1/browser.log) cover listing changes, mismatched data rejection, saved state and sidebar navigation. The live checks inspected 99 observations and nine provider reconciliations across NVIDIA, Microsoft and Apple. The separate historical replay covered 69 comparisons across SAP, Meta and Microsoft. All nine historical house annual cash flows and SAP equity yield remained withheld. These checks do not establish issuer forecasts or terminal values.

The [layout verification](../verification/starter-layout.md) records the viewports and reproduction steps. The [dashboard design guide](dashboard-design.md) covers chart selection and evidence presentation.
