# Explore from Market Monitor

An analyst who notices a move should be able to change the horizon, inspect the underlying series, compare another exposure and read related reporting without rebuilding the query or losing their place. An isolated development instance should let the developer reach that experience without repeatedly typing credentials.

Extend the [accepted monitor](../market-monitor/requirements.md) and retain its original verification record. Keep the local convenience independent of shared and deployed access.

## Existing components and limits

The local Full catalog on 13 December 2026 returned 70 widgets and seven Apps. The three entries below bind rows under `results`. Catalog presence establishes availability of the interface. Each proposed journey still needs a signed browser check.

| Catalog entry | Connector path | Preserve |
| --- | --- | --- |
| `economy_fred_series_fred_obb` | `/api/v1/economy/fred_series` | Series, frequency, aggregation, transformation and observation dates |
| `equity_price_historical_fmp_obb` | `/api/v1/equity/price/historical` | Listing, quote currency, interval, adjustment and dates |
| `news_company_fmp_obb` | `/api/v1/news/company` | FMP listing, date bounds, page and limit |

Workspace already renders monitor history through ECharts. The shared chart editor includes axes, series assignments, heatmap and scatter controls. Its gallery needs a compatible row selection before an analyst can apply a view. The installed company news contract covers one listing, up to 31 days and up to 50 results per page. No general macro or commodity news route appeared in the installed OpenAPI document.

[Python identity](../../../services/data-api/qopenbb_data/modeling/service/ports.py) currently identifies a subject. Two logins for that subject need distinct session identities. Keep the [development workflow](../native-development-workflow/requirements.md) isolated and preserve the [financial dashboard standard](../../steering/financial-dashboards.md).
