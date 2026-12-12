# SAP annual evidence and replay, 2026-12-12

**The annual method withheld FY2023, FY2024 and FY2025 free cash flow and FY2025 equity yield.** Acquisition, fiscal selection and offline replay worked for both cutoffs. The unresolved inputs and comparison differences below prevent positive financial acceptance. A closing price alone cannot supply the numerator.

## Reproduce the result

Run the [replay](../../../verification/issuer-evidence/sap_replay.py) from the repository root with the pinned Python environment. The first command uses only a local bundle. The second captures a new retrospective case through an already running local data API. It requires an unused output path. Raw responses and bundles are licensed local artifacts.

```sh
export PYTHONPATH="$PWD/services/data-api:$PWD/pipeline:$PWD"
export PYTHONDONTWRITEBYTECODE=1
umask 077
mkdir -p artifacts/sap-characterization
pipeline/.venv/bin/python verification/issuer-evidence/sap_replay.py artifacts/sap-characterization/friday-final.json
pipeline/.venv/bin/python verification/issuer-evidence/sap_replay.py artifacts/sap-characterization/new.json \
  --capture-from "$DATA_API_ORIGIN" --retrospective 2026-12-11
```

The runner uses SAP.DE on XETRA, EUR, IFRS, consolidated annual statements, one ordinary listing and Europe/Berlin local dates. It requests the installed FMP profile, income, balance, cash and historical price routes. The statements use annual frequency and limit five. The quote window starts seven days before the requested date. The installed historical close uses split adjustment. Publication time remains unknown. Neither capture establishes historical availability.

| Decision in UTC | Freeze in UTC on December 12 | Local bundle SHA-256 | Market evidence |
| --- | --- | --- | --- |
| December 11 at 22:59, retrospective | 10:17:43 | `dc28a61223d0819282659edf9b3dc8dacc2cf5c64a3f1cfd6a1d73e694bcc540` | One December 11 close |
| December 12 at 10:13:10 | 10:13:15 | `e7d6ca79a9cf11273c5e9a314b767f61214a3758c977644c3faee0842316665a` | No Saturday close |

Each retained bundle holds 124 income, 265 balance and 156 cash flow observations. Each year resolves to 17 mapped provider rows and four report disclosures. Nine provider observations per year have an independent report comparison. Two isolated stores per bundle reproduced the resolved input fingerprints and all 108 output fingerprints across three annual children and one yield child. Both runs exercised the installed orchestrator. Identical withholding proves replay stability only.

## Investigate the mismatches before using the figures

Amounts below are EUR million. For each of the 27 independently comparable rows, the replay converts both observations to EUR using their recorded scale and subtracts the printed report value from the mapped provider amount. Five differences remain. Source pages are in the [2023](https://www.sap.com/docs/download/investors/2023/sap-2023-integrated-report.pdf), [2024](https://www.sap.com/docs/download/investors/2024/sap-2024-integrated-report.pdf) and [2025](https://www.sap.com/docs/download/investors/2025/sap-2025-integrated-report.pdf) SAP Integrated Reports. The [anchor files](../../../verification/issuer-anchors/sap-se/) preserve the original values and signs.

| Fiscal year and item | Provider less report | Printed page |
| --- | ---: | ---: |
| 2023 deferred tax | 1,741 - (-211) = 1,952 | 188 |
| 2024 deferred tax | 1,614 - (-320) = 1,934 | 270 |
| 2025 deferred tax | 2,944 - (-54) = 2,998 | 247 |
| 2023 acquisition cash flow | -1,259 - (-1,168) = -91 | 157 |
| 2025 current trade receivables | 6,675 - 5,790 = 885 | 227 |

In these observations the provider's deferred tax field equals total income tax expense. Each difference equals current tax expense. The 2025 receivables figure matches the broader line including other receivables on page 213. These are case-specific observations. The mapping retains the source discrepancy. It never substitutes the comparison figure as a provider input.

The report notes supply minority profit, intangible amortization, depreciation of right-of-use assets and lease principal. Repeating the same disclosure in an anchor file does not independently validate it. SAP prints combined cash purchases of tangible and intangible assets on pages 157, 238 and 215 respectively. The note schedules report additions, which do not establish cash paid by class. Independent owned-asset depreciation, cash-settled award details, working capital adjustments and explicit absence evidence also remain incomplete. No residual or assumed zero fills these gaps. The reports disclose issued and treasury shares separately. Their difference would require a transparent two-source calculation before using it as a dated share input.

The same cash flow pages put interest received and paid in operating cash flow in 2023 and 2024. The net amounts were 469 - 393 = 76 and 563 - 550 = 13. The 2025 report moves interest received to investing and interest paid to financing and revises comparative periods (pages 215, 216 and 219). These amounts isolate the classification change. A full operating cash flow residual and the rounding-band result remain unavailable until the missing inputs are established. Review the classification rule and the admissible evidence for combined spending before accepting this issuer.

## Engineering verification

The installed serializer emitted duplicate fiscal years and filing dates when current and legacy aliases coincided. The response adapter now coalesces only matching pairs on the three statement routes. Conflicts produce a typed failure. The acquisition decoder rejects duplicate properties. The frozen v2 contracts and fourteen v1 payload documents are unchanged.

The independent implementation review reproduced a false validation when disclosure splits lacked a provider comparator. Complete disclosed spending and depreciation splits now require an independent total. A single-class purchase needs explicit evidence about the other class. Tests also cover issuer replacement, signed opening balance mutations, exact scaling and the absence of an observation on the requested date. The synthetic calculation verifies FCF of 54 million and equity yield of 6.75 percent.

## Gate receipts

The local producer revision is `adf037f`. The gates ran at `023cf1e` with the updated v1 producer pin, Node 24.22.1 and Python 3.13.15. GPT-6.2 Sol implemented the acquisition and mapping lanes. GPT-6.2 Astra independently reviewed the design, implementation and retained evidence.

| Check | Result |
| --- | --- |
| Installed API provider policy and query policy | 88 passed |
| Acquisition, mapping, report files, installed children and source boundary | 103 passed |
| Modeling impact against `50020c7` | 172 selectors and 318 test cases passed, 31 criteria, zero gaps and zero compatibility findings |
| Portable `bash pipeline/ci.sh check` | 5,341 passed, 13 skipped, one deselected in 690.05 seconds |
| Combined complexity | No errors or violations |
| Annual FCF example doctest | Passed |
| Separate quality suite after the record update | 217 passed, one skipped |
