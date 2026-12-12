# Build a custom dashboard

Build an **Issuer income review** dashboard to compare a company's three most recent annual revenues at a glance. The first widget plots a column per fiscal year end. Its companion table shows the fiscal dates and reported amounts. Profile below the pair identifies the listing. You can build it in your own Workspace or publish the same starting layout as an App for users of the connected backend.

For a compact example with a linked chart, statement table and report pages, open [Annual cash flow review](issuer-review.md) or inspect the original [SAP annual evidence review](../.kiro/specs/equity-analysis-storybook/sap-review.md). This custom React widget requires the QOpenBB Full fork and a private frozen capture.

To generate a different template, open this repository in Codex and try the [QOpenBB dashboard skill](../.agents/skills/qopenbb-dashboard/SKILL.md).

> Use `$qopenbb-dashboard` to create a reusable App showing Microsoft's five most recent annual revenues as columns and quarterly U.S. GDP since 2020 as a separate line. Label each chart's units. Keep each widget's symbol independent and validate the template against my installed catalog.

Choose the chart style and the adjacent evidence columns before placing widgets. The [dashboard design standard](dashboard-design.md) maps research questions to visuals and gives desktop and narrow layouts.

## Build it in Workspace

1. Sign in. Under **Connections**, test and add the QOpenBB data backend using your Workspace origin followed by `/data`. Use the existing connection if it already lists the FMP widgets. Live observations require FMP access for the selected endpoints. [Connection setup](install.md#first-login-and-onboarding)
2. Open the **+** menu in **My Dashboards**, select **New Dashboard**, then choose **Add widgets**. Search for **Profile**, select the FMP widget from your QOpenBB connection, then confirm **Add widgets**. Repeat from the dashboard toolbar for **Income**.
3. Set **Symbol** to `MSFT` in both widgets. Check the listing name and exchange in Profile. In Income set **Period** to `annual` and **Limit** to `3`. Place Income at the top and Profile below it. To change both symbols together, show grouping from the dashboard menu, create a group on Profile's Symbol and join it from Income's Symbol. [Company selection and grouping](company-selection.md)
4. In Income, chart **Period Ending** and **Revenue** as **Grouped Column**. Sort the fiscal dates in ascending order, give the chart a title and compare a column's tooltip with Revenue and Reported Currency in its source row. A limit of three is a maximum. Read an abbreviated amount such as `109.42 B` using the currency of that row. Record the retrieval time if you will compare the figures later. [Data API and provenance](reference/dashboard-data-api.md)
5. Choose **Rename** in the dashboard's sidebar menu, enter **Issuer income review**, then save with **Ctrl+Shift+S**. Reopen the saved item in **My Dashboards** or follow its saved URL. Check the issuer, annual period, limit and widget positions. A reopened widget may retrieve revised provider figures. [Packaged Income save/reopen evidence](../artifacts/reviewed/market-packaged-financial/accepted.md)

## Describe a reusable App

The [Issuer income review template](examples/company-income.apps.json) defines the two widgets and their shared Symbol group. Copy it and choose a unique App name. Each entry under `tabs` has an ID, display name and layout. In each layout item, `i` is the widget ID from the connection's `widgets.json`. The `x`, `y`, `w` and `h` numbers place and size widgets in grid units. Income starts at row zero. Its `state.storage.showSourceTable` setting pairs the chart with its grid. In `columnState.default`, the first three fields are fiscal period end, revenue and reported currency. Its enabled chart view and range model both select `period_ending` and `revenue`. Profile starts below the chart at row 18. For other questions, use a line to show a dated path or horizontal bars to rank issuers. [Chart gallery](chart-gallery.md)

Set initial query inputs in `state.params` using the widget's parameter names and types. The two items refer to the same `Issuer` group, whose `paramName` is `symbol`. [Widget and query contracts](reference/dashboard-data-api.md)

To start from your own layout, open the dashboard's sidebar menu and choose **Export apps.json**. Enter the App name and description, then choose **Download App**. The download contains one template object. Put it inside a JSON array as in the example for the QOpenBB data service. This format stores the layout and query defaults. Keep provider credentials in the service environment. Workspace discovers App templates from connected backends. Dropping a JSON file onto the dashboard uploads it as widget data.

## Serve the template from an existing installation

The following Bash commands run from a full-setup deployment root with the Compose plugin. They add the example to the data API image's bundled Apps for this installation. Users of that connector can open the template. Publishing briefly recreates the data API service. If you run a different Compose project, use its existing project name, environment files and base Compose files in the `base` array.

Prepare the combined catalog from the installed image. Pass a local file containing your additions, such as the example in this checkout. The command also checks for duplicate App names and missing widget references using the image's catalog loader.

```bash
set -euo pipefail
base=(docker compose --env-file .env.setup --env-file .env --env-file deploy/setup/defaults.env
      -f compose.yaml -f deploy/setup/compose.full.yaml)
mkdir -p dashboard-config
"${base[@]}" run --rm --no-deps --pull never -T --entrypoint python data-api -c '
import json, pathlib, shutil, sys, tempfile
from qopenbb_data.gallery import load_gallery

with tempfile.TemporaryDirectory() as work:
    catalog = pathlib.Path(work) / "catalog"
    shutil.copytree("/app/qopenbb_data/catalog", catalog)
    apps = catalog / "apps.json"
    merged = json.loads(apps.read_text()) + json.load(sys.stdin)
    apps.write_text(json.dumps(merged))
    load_gallery(catalog)
    print(json.dumps(merged, indent=2))
' < docs/examples/company-income.apps.json > dashboard-config/apps.next.json
chmod 644 dashboard-config/apps.next.json
mv dashboard-config/apps.next.json dashboard-config/apps.json
```

Create a local Compose override and recreate the data API with the single catalog file mounted read-only. The service composes the gallery Apps separately at startup.

```bash
cat > dashboard-config/compose.apps.yaml <<'YAML'
services:
  data-api:
    volumes:
      - type: bind
        source: ./dashboard-config/apps.json
        target: /app/qopenbb_data/catalog/apps.json
        read_only: true
YAML
custom=("${base[@]}" -f dashboard-config/compose.apps.yaml)
"${custom[@]}" up -d --no-deps --no-build --pull never --force-recreate --wait data-api
```

In the signed-in browser, open `/data/apps.json` on the Workspace origin and find **Issuer income review**. Under **Connections**, use **Refresh connection** for that backend. Open **Apps**, select **Issuer income review**, and check for the two widgets with `MSFT` selected. Change the symbol and save your dashboard. Return to that saved instance from **My Dashboards**. Opening the App card again can create a fresh copy.

Keep the additions file and override alongside the installation. The standard setup scripts use the bundled Compose files. After rerunning setup, reapply the custom override to serve your additions. On upgrades, regenerate the combined catalog from the new image so new bundled Apps and widget IDs are available. To withdraw the local catalog, recreate the service from the original Compose definition and refresh the connection:

```bash
"${base[@]}" up -d --no-deps --no-build --pull never --force-recreate --wait data-api
```

For an App maintained and shipped with QOpenBB, add the template to the generator's App list, regenerate and review the frozen catalog, then package the resulting contracts in the data image. [Catalog generator](../pipeline/qopenbb_ci/catalog.py) · [Catalog generation](data-runtime.md#generate-supported-consumer-proposals) · [Data image build](image-builds.md#build-the-data-runtime)
