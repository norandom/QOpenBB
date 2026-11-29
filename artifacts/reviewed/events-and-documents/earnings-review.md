# Microsoft earnings review, July 30, 2025

Microsoft reported EPS of 3.65 against an FMP estimate of 3.37, a difference of 0.28 per share. Revenue was 76,441,000,000 against an estimate of 73,926,767,276, a difference of 2,514,232,724 source monetary units. Both measures were above the retrieved estimate. FMP supplied neither a currency code nor a scale for these amounts. The release date is the calendar report date. The accounting basis and estimate vintage remain unknown.

![Microsoft reported EPS and revenue against FMP estimates, with separate chart axes, exact source amounts and independently checked differences](earnings-review-msft.png)

## Packaged browser verification

On November 29, 2026, headless Chromium 156.0.8078.4 passed three phases in isolated signed-in sessions. The evaluate phase matched the four source tokens to their table and drill-down values and compared each painted bar with its labeled axis and category. The signed method `issuer_earnings_variance@1` returned a passing input check and an independent match for each output. A separate Python Decimal calculation reconciled each estimate plus variance to its actual on both live acquisitions.

The analyst opened an SEC filing and the FY2025 Q4 earnings-call transcript for MSFT. Filing and news queries covered July 28 through August 4, 2025. Transcript selection identifies its own fiscal period. Changing issuer cleared the Microsoft finding. The analyst restored Microsoft and saved the dashboard.

After replacing the Workspace and modeling containers, a fresh login reacquired the four inputs, displayed the checked comparisons and read the original signed run. With modeling stopped, the earnings calendar and its source details remained usable. The App withheld the finding and the evaluation request returned HTTP 503.

The observed browser data GET counts were 12 during evaluation, 4 after recreation and 4 during the outage check. These counts cover the monitored browser phases. Upstream FMP sends were not metered in this three-image run. The accepted phases recorded no unexpected JavaScript, console or HTTP errors. [Headless journey](../../../verification/modeling-journey/earnings-review.spec.mts)

## Candidate images

| Service | Local content ID |
| --- | --- |
| workspace | `sha256:c8f749451aac9f5f54db25ca07622a8490ff7b04a5178239a916bb5be71a5e6e` |
| data-api | `sha256:f3729889d6a2b3652e5211dda51bee3dbaa4ee855fc817692aa02266306e3943` |
| modeling | `sha256:6257007c639ad4d9c97eac3aee51c255ffa188b3731aad31ef7986220d42d42e` |

Workspace source was `23d18aa9653603be062de2977723500ed149a7d0`. The Data API fork was `5efa7b6d24aae219a9dd80d4f61e0c6290f3368d`. Modeling 0.3.0 was built from QOpenBB `35341c0a3698408ab31c383804baf3e32f860339`. The screenshot contains the earnings comparison only. Provider documents, credentials and account identifiers stay outside the reviewed evidence. [Runner and reproduction](../../../verification/modeling-journey/README.md)
