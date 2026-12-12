# Install the OpenBB add-in in desktop Excel

The add-in puts an OpenBB tab and worksheet functions in Microsoft Excel on Windows or Mac. Excel reads a small XML manifest to find the task pane and function code on your HTTPS server. Users with a hosted build need only the manifest and access to the server. Node.js is a build dependency on the maintainer's machine.

**Current QOpenBB status (2026-12-09).** Workspace pins the standalone add-in repository as its `excel-add-in` Git submodule. QOpenBB's Compose file sets `EXCEL_ENABLED` to `false` and defines no Excel service. A standard installation therefore has no manifest to give an Excel user. Changing the Workspace URL in Compose alone cannot point an installed copy at your server. The assessment below is based on the source. A build, sign-in and workbook refresh on the owner's deployment still need verification. [Compose](../compose.yaml) · [Add-in source at the QOpenBB lock](https://github.com/norandom/openbb-excel-add-in/tree/4173aabb928e0e506a3b5c1fcd66c56d6da175b9) · [Excel delivery scope and Anthropic prerequisite](../.kiro/specs/openbb-excel/requirements.md)

## Install a hosted build in Excel

Obtain the **generated** `dist/manifest.xml` for your deployment. Its `SourceLocation` should open your add-in over HTTPS from the computer running Excel. The XML in the source checkout still contains placeholders.

| Excel client | Install for one user to test |
| --- | --- |
| Windows desktop | Copy the manifest to a shared folder. In Excel, open **File > Options > Trust Center > Trust Center Settings > Trusted Add-in Catalogs**. Add the folder's UNC path as a catalog, select **Show in Menu**, and restart Excel. Under **Home > Add-ins > Advanced > Shared Folder**, select the OpenBB add-in and choose **Add**. [Microsoft's Windows instructions](https://learn.microsoft.com/en-us/office/dev/add-ins/testing/create-a-network-shared-folder-catalog-for-task-pane-and-content-add-ins) |
| Mac desktop | In Finder, open `~/Library/Containers/com.microsoft.Excel/Data/Documents/wef` (create the `wef` folder if needed) and copy the manifest there. Reopen Excel and select the add-in from the add-ins menu. [Microsoft's Mac instructions](https://learn.microsoft.com/en-us/office/dev/add-ins/testing/sideload-an-office-add-in-on-mac) |
| Excel on the web | Open a workbook. Under **Home > Add-ins > More Settings**, choose **Upload My Add-in** and select the manifest. [Microsoft's web instructions](https://learn.microsoft.com/en-us/office/dev/add-ins/testing/sideload-office-add-ins-for-testing) |

For a managed rollout, the Microsoft 365 administrator can upload the same generated XML under **Integrated apps** and assign it to users. Every assigned client still needs access to the hosted files. [Fork deployment guide](https://github.com/norandom/openbb-excel-add-in/blob/4173aabb928e0e506a3b5c1fcd66c56d6da175b9/DEPLOYMENT.md)

## Choosing the Workspace host

The planned **Settings > Workspace host** field will let you enter an instance URL before signing in and change it later. Excel will remember the selected host. Switching instances will require a fresh sign-in. The same manifest will continue to load the add-in from its original address. The current fork still uses the build settings below. [Host selection requirements](../.kiro/specs/openbb-excel/requirements.md#select-a-workspace-instance-from-excel)

## Point the current build at your Workspace

Use the public HTTPS origin your users visit. For example, with `https://workspace.example.com`, the intended build settings in the add-in's own `.env.local` are as follows. The proposed `/excel` path needs the hosting changes described below.

| Build setting | Example value | Used for |
| --- | --- | --- |
| `VITE_BACKEND_URL` | `https://workspace.example.com/api` | Workspace sign-in. The client appends `/pro/login`, `/pro/validate`, `/pro/user` and `/pro/logout`. Replace the upstream payments-host default before entering credentials. |
| `VITE_PLATFORM_URL` | `https://workspace.example.com/data` | Worksheet data. The generated functions append paths such as `/api/v1/equity/profile`. |
| `ADDIN_BASE_URL` and `VITE_ADDIN_BASE_URL` | `https://workspace.example.com/excel` | Set both to the same externally reachable add-in address. The manifest builder and runtime use separate variables. |
| `ADDIN_UUID` | A new UUID for this deployment | Generate it once (PowerShell: `[guid]::NewGuid()`) and retain it across updates. |
| `VITE_ENV` | `ONPREM` | Disables upstream analytics. Keep provider keys on the data server. |

Clone `https://github.com/norandom/openbb-excel-add-in.git` and work from its root. From a current Workspace checkout, you can instead run `git submodule update --init -- excel-add-in` and enter `excel-add-in/` to build the pinned version. The upstream build recipe is `npm ci` followed by `npm run build`, which also validates the generated manifest. Host the whole resulting `dist/` directory and distribute its XML. Rebuild when a base URL changes. These are the upstream packaging steps. The following QOpenBB integration points still need work or testing before distributing that build. [Build configuration and scripts](https://github.com/norandom/openbb-excel-add-in/tree/4173aabb928e0e506a3b5c1fcd66c56d6da175b9)

- **Static hosting.** QOpenBB reserves `/excel/` for an `excel:80` service. The fork uses root-based task-pane routes and lacks a Vite base for that subpath. Configure asset paths and client routing before using it. In Excel, check that `/excel/auth/login` loads the task pane, `/excel/commands.html` loads the commands page, and `/excel/assets/functions.json` returns JSON. An HTML sign-in challenge in place of that JSON prevents function registration. [Workspace routing](workspace-build.md) · [Task-pane router](https://github.com/norandom/openbb-excel-add-in/blob/4173aabb928e0e506a3b5c1fcd66c56d6da175b9/src/utils/router.tsx)
- **Workspace sign-in.** The server implements the four requested auth routes. After a successful login response, the add-in saves the session only if `feature_entitlements.tier` is exactly `pro`. If Excel displays “Pro tier access required”, check the self-hosted account's entitlement response. Password reset and signup links also point to upstream sites. [Login implementation](https://github.com/norandom/openbb-excel-add-in/blob/4173aabb928e0e506a3b5c1fcd66c56d6da175b9/src/taskpane/pages/auth/login.tsx)
- **Formula requests.** The add-in forwards the Workspace bearer token to its configured platform URL. QOpenBB protects the data API at the deployment boundary and the API does not validate Workspace sessions. Check the real Office client through your access proxy. Keep the platform URL on your trusted origin and provider credentials on the server. [Data API authentication](reference/dashboard-data-api.md#authentication-and-service-boundaries)
- **Formula coverage.** The shipped functions come from an earlier API and widget catalog. Compare them with your deployed `/data/openapi.json` and `/data/widgets.json` before promising workbook compatibility. Preserve function names and argument order when regenerating. [Adaptation design](../.kiro/specs/openbb-self-service/design.md) · [Installed data interfaces](reference/dashboard-data-api.md)

## Check one workbook

Open the **OpenBB** ribbon tab, sign in with a Workspace account, then enter `=OBB.EQUITY.PROFILE("AAPL")` in an empty sheet with room for the result to spill. The shipped formula requests the FMP company profile. Compare the issuer with the result from `/data/api/v1/equity/profile?symbol=AAPL&provider=fmp` on your origin using the same account access. Save, close, reopen and refresh the workbook. Repeat on each desktop client you intend to support.

If Excel shows `#NAME?`, check the function metadata and the namespace in the generated XML. Localhost builds use `OBB.LOCAL` and builds whose add-in URL contains `.dev` use `OBB.DEV`. If the ribbon loads but the formula fails, check sign-in, the proxy response and the account's FMP access separately. [Generated functions and build configuration](https://github.com/norandom/openbb-excel-add-in/tree/4173aabb928e0e506a3b5c1fcd66c56d6da175b9)
