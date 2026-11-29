# Connect a dashboard to the QOpenBB data API

Use your Workspace origin followed by `/data` as the connector base. On the default local installation this is `http://127.0.0.1:23003/data`. Append the endpoint published by the widget or dataset, including its leading slash. For example, a widget with `endpoint: /api/v1/equity/profile` reads `/data/api/v1/equity/profile`. The base itself has no landing page. To add the connector in Workspace, follow [Connect the data backend](../install.md#connect-the-bundled-data-backend).

## Discover the interface

| GET path on the Workspace origin | What a dashboard author can use |
| --- | --- |
| `/data/apps.json` | An array of dashboard templates. Inspect each app's `name` and `tabs` to find its layout and widget references. |
| `/data/widgets.json` | An object keyed by widget ID. For a data-backed widget, read `endpoint`, `params` and `data.dataKey`. Include hidden parameter values, such as the provider. Some Workspace widget types manage their own data. |
| `/data/datasets.json` | Annotated financial datasets. Each entry gives its command path and method, provider choices, query and row schemas, field meanings, procedural limits and coverage evidence. Resolve its schema references in the same document. |
| `/data/openapi.json` | The installed OpenAPI 3.1 schema for native commands, including commands without financial annotations. Inspect each operation's parameters and responses. Workspace catalogs and gallery routes are served separately. |
| `/data/gallery/data/{dataset_id}` | Packaged historical observations used by gallery widgets. Take the dataset ID from the widget endpoint. |
| `/data/healthz`, `/data/readyz` | Process health and configuration readiness. Readiness checks credentials are configured and routes are installed. Provider account entitlements require separate evidence. |

On November 29, 2026, the local runtime reported 69 OpenAPI paths, 30 annotated datasets, 69 widgets and six apps. Its dataset catalog identified source revision `5efa7b6d24aae219a9dd80d4f61e0c6290f3368d`. Query your own installation for its inventory. The API image combines the [financial widget catalog](../../contracts/widgets.json) with the [historical gallery](../chart-gallery.md).

From a shell on the local host, inspect a widget and fetch a gallery sample without calling an external provider.

```sh
DATA=http://127.0.0.1:23003/data
curl -fsS "$DATA/widgets.json" |
  jq '.equity_price_historical_fmp_obb | {endpoint, params, dataKey: .data.dataKey}'
curl -fsS "$DATA/gallery/data/monthly-returns" | jq '.results[0]'
curl -fsS "$DATA/datasets.json" |
  jq '.datasets[] | select(.dataset == "EquityHistorical") |
      {command, providers, provider_policy, bounds: .variants.fmp.procedural_bounds}'
```

## Browse the schema with Swagger UI

From the repository root, run the following command and open `http://127.0.0.1:8088`. Expand an operation to inspect its inputs and response schemas. This read-only viewer displays the checkout's [versioned OpenAPI document](../../contracts/openapi.json) and disables live request submission.

```sh
docker compose -f docs/swagger.compose.yaml up -d
```

Stop the viewer when finished.

```sh
docker compose -f docs/swagger.compose.yaml down
```

For the schema actually served by your installed image, open `/data/openapi.json` on your Workspace origin. On the local runtime checked above, the generated Swagger UI at `/data/docs` and ReDoc at `/data/redoc` both requested `/openapi.json`. That URL returned Workspace HTML, so those pages could not load the API definition. Use the Compose viewer for browsing and the connector base for live calls.

## Query a financial dataset

Get the accepted parameter names, defaults and enums for the selected operation from the live schema. On an annotated dataset, `provider_policy: explicit` requires exactly one supported `provider` value. For example, leaving it out of a quote request returned HTTP 422 with `code: invalid_parameters`. Profile, income and FRED series expose a baseline provider default. Supplying it explicitly also records your source choice in the request.

The following requests use server-side provider credentials and contact the selected providers. The first asks FMP for daily split-adjusted prices. The second asks FRED for GDP observations with their published frequency and units.

```sh
curl -fsSG "$DATA/api/v1/equity/price/historical" \
  --data-urlencode provider=fmp --data-urlencode symbol=AAPL \
  --data-urlencode start_date=2025-01-02 --data-urlencode end_date=2025-01-10 \
  --data-urlencode interval=1d --data-urlencode adjustment=splits_only |
  jq '{results, extra}'

curl -fsSG "$DATA/api/v1/economy/fred_series" \
  --data-urlencode provider=fred --data-urlencode symbol=GDP \
  --data-urlencode start_date=2024-01-01 --data-urlencode end_date=2024-12-31 |
  jq '{results, metadata: .extra.results_metadata.GDP}'
```

Bind financial table rows to `results`. Preserve null observations and read field units, currency, period basis and provenance before doing arithmetic. For GDP, the date labels the observation period start. Quarterly frequency and seasonally adjusted annual-rate units describe different properties. For statements, consult the [period and provenance contract](statement-period-provenance.md). Annotated responses can carry financial metadata at `extra.results_metadata.__qopenbb_financial__`.

Handle HTTP 204 before decoding JSON. For an annotated financial error, inspect the HTTP status and the envelope's `code`, `detail` and `retryable`. Keep provider failures visible in the dashboard. The [provider coverage inventory](../provider-coverage.md) distinguishes installed commands, widget availability and observed provider access.

## Authentication and service boundaries

The data service uses server-side `FMP_API_KEY` and `FRED_API_KEY`. Keep them out of widgets, URLs and browser code. The data API trusts the private service network and does not validate Workspace login sessions. Protect the entire externally reachable origin, including `/data/*`, using the deployment's access controls. The local curl examples assume direct access to the loopback origin. [Data runtime](../data-runtime.md) and [installation](../install.md)

Workspace owns saved dashboard state. Saved model runs and their outputs use a separate, authenticated same-origin interface under `/modeling/v1`. [Modeling contract](../modeling-contract.md)
