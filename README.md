# QOpenBB

[QOpenBB 1.0.0 release notes](docs/release-v1.md) · [Documentation](docs/index.md)

QOpenBB is a self-hosted OpenBB workspace for financial research. Use it to compare a company's reported and estimated earnings, inspect filings and transcripts, or put company financials alongside FRED economic series. Docker Compose runs Workspace, the data API, and the private financial modeling service.

## Start with Docker Compose

Use an x86-64 Linux host with Docker Compose, or Windows with Docker Desktop running **Linux containers**. Have your FMP and FRED API keys ready. Download and extract the [repository ZIP](https://github.com/norandom/QOpenBB/archive/refs/heads/main.zip) or clone the repository. From that directory run the command for your host.

**Linux or WSL with Bash**

```bash
bash setup.sh
```

**Windows PowerShell**

```powershell
powershell -NoProfile -ExecutionPolicy RemoteSigned -File .\setup.ps1
```

The Windows launcher runs `setup.psh`. Setup preserves an existing `.env` and stores generated settings in `.env.setup`. Both installers prompt privately for missing provider keys, pull the images, connect the data backend, and save the bundled dashboards for the initial administrator. At the end, your terminal shows the Workspace URL and initial login. A fresh local installation listens at <http://127.0.0.1:23003>.

For a local hostname or a later move to HTTPS in production, set `PUBLIC_URL` to the address you open in your browser. [Move an installation to a new domain](docs/install.md#apply-a-workspace-domain-change)

## Open your first dashboard

Sign in, complete the profile prompt if shown, and open **My Dashboards**. Open **QOpenBB starter** on the Data tab. Start with three years of Apple income statements, check the company and its peer candidates, then inspect cash flow and the balance sheet for the same listing and reporting period. Open **Events and Documents** for an earnings review that compares reported EPS and revenue with FMP estimates and links the supporting filings and call transcript. Explore the **Historical Chart Gallery** for worked visualization examples. **Saved model output** takes a run ID and output ID from a model you have evaluated.

Run setup again from the same directory to pull updates. Workspace and the data API default to `latest`. You can set `WORKSPACE_IMAGE`, `DATA_API_IMAGE`, and `MODELING_IMAGE` to select specific images. [Installation, storage and troubleshooting](docs/install.md)

The [Market Monitor candidate](docs/market-monitor.md) combines Macro, Equities and Commodities in one dashboard. See the [calculation guide](docs/market-monitor-methods.md) and [packaged verification](docs/market-monitor.md#packaged-verification) before using its results.

## Build your own dashboard

The bundled dashboards are working examples. Start with a saved copy in Workspace, or share an App template that arranges the same data widgets around your team's research question. The data API publishes its widget catalog and OpenAPI schema on your Workspace origin.

For a banker dashboard, use **$qopenbb-financial-modeling** to establish the question, calculate the result and check its source evidence. Then use **$qopenbb-dashboard** to present the same figures in one App. [Financial modeling skill](.agents/skills/qopenbb-financial-modeling/SKILL.md) · [Dashboard skill](.agents/skills/qopenbb-dashboard/SKILL.md)

Choose a chart and an adjacent evidence table using the [dashboard design standard](docs/dashboard-design.md). Follow the [custom dashboard guide](docs/custom-dashboards.md), explore the [data API in Swagger UI](docs/reference/dashboard-data-api.md#browse-the-schema-with-swagger-ui), or open this checkout in Codex and ask `$qopenbb-dashboard` to create a template. [Dashboard-authoring skill](.agents/skills/qopenbb-dashboard/SKILL.md)

[Documentation by concern](docs/index.md) · [Company research](docs/company-research.md) · [Chart gallery](docs/chart-gallery.md)
