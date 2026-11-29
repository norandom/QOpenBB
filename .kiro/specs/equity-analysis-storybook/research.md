# Design discovery

The [requirements and prior decisions](requirements-lineage.md) establish the equity analysis horizon and financial definitions. The existing modeling service supplies useful execution infrastructure. The missing capability is coordinated issuer analysis across related financial statements, periods and peer companies.

| Inspected implementation | Finding and design implication |
| --- | --- |
| [Evaluation request](../../../services/data-api/qopenbb_data/modeling/service/evaluation.py) and [orchestrator](../../../services/data-api/qopenbb_data/modeling/service/orchestrator.py) | An evaluation accepts a supplied snapshot or an acquisition request. The orchestrator marks client-supplied input as user-supplied. Resolve saved evidence within the service to preserve its original acquisition identity. |
| [Data API acquisition adapter](../../../services/data-api/qopenbb_data/modeling/service/acquisition.py) | Existing service acquisition dispatch covers specific economic series and ETF story inputs. Register explicit issuer acquisition against installed data contracts. Existing getters can also serve direct inspection and other analyses. |
| [Input contracts](../../../services/data-api/qopenbb_data/modeling/contracts/inputs.py) and [method protocol](../../../services/data-api/qopenbb_data/modeling/models/protocol.py) | A snapshot has one provenance header and up to 64 tables and 10,000 total rows. Candidate results allow 256 scalar outputs and 1,024 trace entries. Use receipt-linked evidence and bounded child evaluations, with an aggregate revision for cross-period display. |
| [Model registry bindings](../../../services/data-api/qopenbb_data/modeling/service/bootstrap.py), [result validation](../../../services/data-api/qopenbb_data/modeling/contracts/results.py) and [run store](../../../services/data-api/qopenbb_data/modeling/service/run_store.py) | The signed run already includes input snapshots, assumptions, exact method identity, per-output checks, reference evidence and trace. Keep this persistence and verification path. Add a separate owner-scoped manifest for a complete analysis. |
| [FCF filing selector](../../../services/data-api/qopenbb_data/modeling/models/factors/filings.py) and [retained real case](../../../verification/financial-real-inputs/README.md) | The historical method accepts eligible annual or contiguous standalone quarters. A YTD translation needs both source records, an explicit version and compatible fiscal boundaries. The SAP case verifies one supplied fiscal-year window. Its market receipt alone cannot establish whether newer trailing inputs existed. |
| [Model contract](../../../docs/modeling-contract.md) and [design standard](../../../docs/dashboard-design.md) | Publish sourced facts separately from calculated results. Give charts, tables and findings the same verified result identity. Preserve the original result on refresh. |

## Decisions

Extend the installed Modeling service and private runtime. Use the existing independent-reference mechanism for financial verification. Keep provider adapters usable without a storybook. Persist analyst edits as new scenario or peer-set revisions. A second provider adapter, a new storage engine and a browser formula engine are unnecessary for this design.

The integration gates are securing owner-resolved predecessor references, bounding complete real-issuer payloads, and proving the coordinator can recover from interrupted publication. Benchmark the full five-actual, three-forecast case before fixing operational peer and storage limits. A bench result, provider entitlement or future method is not assumed here.

## Independent design review

The reviewer identified two cases in the initial draft. First, the existing FCF filing selector can fall back to an older complete year. The storybook now checks the selected span against the requested fiscal endpoint before labeling a yield current. Second, an outage of the modeling listener also removes access to its evidence reads. The design now stores last-successful dates with the dashboard and uses the independent data connector for source-only inspection during an outage. Both cases are included in the acceptance matrix.
