# Workspace development mode

## Overview

Set `QOPENBB_DEV_MODE=1` on a private loopback instance to open Workspace directly in any regular browser. The disposable launcher selects this mode with `--dev`. A fresh visit, a reload and a visit to `/login` all open the application without a sign-in request. Live deployments default to normal authentication.

**Everyone who can access the local development service acts as the same Workspace owner.** Use a single-user development database and keep tunnels and external reverse proxies disconnected. The [operating instructions](../../../docs/development.md#open-workspace-without-login-in-development) cover both launch paths.

## Boundary Commitments

### This Spec Owns

Workspace selects the mode at startup, checks local requests, loads the development owner's context and restores the application state. The browser never needs the owner's password or the internal Workspace session key. This replaces the [earlier browser helper](../market-monitor-exploration/requirements.md#1-open-a-disposable-local-instance).

### Out of Boundary

Live login, account provisioning, provider grants, export rules and modeling signatures retain their existing owners. This feature offers no per-person isolation on a shared workstation. It does not publish an image or upgrade an existing installation.

### Allowed Dependencies

Compose supplies the bind and origin. The bundled nginx proxy supplies connection metadata. FastAPI uses the existing user and session tables. React reuses the Workspace stores. The modeling bridge continues to check the session and sign requests for its private listener.

### Revalidation Triggers

Repeat the two-mode checks after changes to port publication, proxy headers, container networking, route registration order, browser state persistence or the session model. Review the credential filter whenever a new field enters the owner context or user refresh response.

## Architecture

### Startup decision

| Effective configuration | Browser entry | Server behavior |
| --- | --- | --- |
| Flag exactly `1`, bind `127.0.0.1`, HTTP origin on `localhost` or `127.0.0.1` | Load development context before rendering routes | Install the development endpoint, filtered refresh and identity resolver |
| Valid configuration with a missing, zero or invalid flag, another bind, or a nonlocal or HTTPS origin | Use the ordinary router and discard stale development identity | Keep normal authentication and omit the development endpoint |
| Malformed public origin rejected by the origin parser | Workspace unavailable | Stop startup before selecting either mode |
| Development context or marker request fails local checks | Show Retry if context loading fails | The development handler or resolver returns HTTP 403 |

The published port can change without changing the mode. Compose uses the same bind value for port publication and the container environment. Changing the environment requires recreating Workspace. The entrypoint derives both the browser setting and the backend setting from one decision.

### System flow

```mermaid
flowchart TD
    Start[Workspace starts] --> Gate{Dev flag and local settings valid?}
    Gate -->|No| Live[Normal Workspace login]
    Gate -->|Yes| Load[Browser requests owner context]
    Load --> Proxy[nginx supplies peer and host]
    Proxy --> Check{Local request and owner available?}
    Check -->|No| Retry[Show Retry]
    Retry -->|Retry| Load
    Check -->|Yes| Owner[Backend resolves owner and keeps session key]
    Owner --> State[Browser restores filtered Workspace state]
    State --> App[Open application]
    App --> Calls[API requests carry public development marker]
    Calls --> Guard{Local request allowed?}
    Guard -->|No| Deny[Reject request]
    Guard -->|Yes| Policy[Apply existing owner and provider permissions]
```

## File Structure Plan

The implementation spans the QOpenBB repository and its owned Workspace fork. Paths in the second group are relative to `vendor/workspace/`.

| QOpenBB file | Responsibility |
| --- | --- |
| [compose.yaml](../../../compose.yaml) and [.env.sample](../../../.env.sample) | Expose the opt-in flag only to Workspace and default to live login |
| [dev-local.py](../../../verification/market-monitor/dev-local.py) | Build the local frontend, mount the fork changes, verify the disposable project and print its URL |

| Workspace fork file | Responsibility |
| --- | --- |
| `lite/configure-origin.sh` and `lite/origin_config.py` | Validate the public origin before mode selection |
| `lite/entrypoint.sh` | Select mode and render the public runtime setting |
| `lite/nginx.conf.template` and `lite/qopenbb-routes.conf.template` | Overwrite connection metadata for API and modeling requests |
| `backend-api/backend/main.py` and `backend-api/backend/routers/development.py` | Register development handlers before ordinary routes, resolve identity and filter returned fields |
| `terminalpro/src/router.tsx` and `terminalpro/src/routes/DevelopmentRoot.tsx` | Choose the root, load state, handle retry and redirect the development login route |
| `terminalpro/src/routes/login.tsx` and `terminalpro/src/lib/state/auth.ts` | Supply existing state restoration and persistence |
| `backend-api/backend/routers/modeling.py` and `backend-api/backend/api/monitor_session.py` | Check the internal session and preserve signed modeling access |

## Components and Interfaces

### Browser and API

| Interface | Contract |
| --- | --- |
| `POST /api/pro/development` | Same-origin request with credentials omitted, redirects rejected and a 20-second timeout. Success returns owner context with `Cache-Control: no-store`, no login cookie and no session key. |
| `Authorization: Bearer development` | Public compatibility marker for subsequent requests. The server checks local access before resolving it. Other bearer values follow ordinary authentication. |
| `GET /api/pro/user` | Refreshes the profile. The development handler applies the same credential filter used at startup when the marker is present. |
| `/login` | Development redirects to `/app`. Live mode keeps the login page. Returning to live mode clears the persisted development user and onboarding state. |

The browser shares one pending context request across concurrent mounts. It passes the result to the existing state restoration function, skips the profile questionnaire and renders the normal root. No browser helper, password submission or request to `/api/pro/login` participates in this flow.

### Local request checks

nginx replaces the client-supplied Workspace peer, host and site headers. Recognized forwarding headers clear the trusted peer value. The backend accepts only IPv4 loopback or the container's default bridge gateway, a local Host with optional port, and `Sec-Fetch-Site: same-origin`. Origin must equal the HTTP origin of that Host. GET may omit Origin. If the gateway cannot be determined, only loopback remains eligible.

Keep the backend listener private. The checks depend on the bundled proxy and the actual bind matching the Compose configuration. A proxy that hides its origin can resemble a local client. The public marker alone provides no proof of identity.

## Data Models

The configured bootstrap email identifies an existing confirmed owner with assigned permissions. Each backend process caches an internal session for up to 12 hours. A lock serializes creation. Context loading checks for an existing row before reuse. When a replacement is needed the resolver removes expired development rows and creates a session with source `local-development`. No schema migration is required.

The browser receives dashboard state, apps, widget configuration, display settings and entitlements. The development response removes saved OpenAI and Perplexity keys and omits sources with endpoint headers, URL credentials or query parameters. It returns empty MCP server and custom copilot lists. The development marker cannot access Workspace MCP or MCP server configuration routes. These restrictions apply to development entry and the indicated interfaces. Use development data only.

## Error Handling

A missing, unconfirmed or unassigned owner returns HTTP 503. A failed development origin check returns HTTP 403. Ordinary anonymous requests still use the existing authentication policy and can receive HTTP 401. A timeout, refused redirect, failed response or state restoration error leaves the browser on a status message with a keyboard-accessible Retry button. Retry starts a new context request. The browser never falls back to a login form in development.

For diagnosis, record the effective mode, request path, status and image or fork revision. Keep owner data, credentials and response bodies out of logs. If a valid local configuration still displays login, check which frontend and backend files the running container actually uses.

## Requirements Traceability and Testing Strategy

| [Requirement](requirements.md) | Component and acceptance check | Regression coverage |
| --- | --- | --- |
| 1.1 | Launcher and development root. From a clean browser visit the root, reload and open the login route. Expect the application without a password field, login call or cookie. | [Launcher tests](../../../tests/delivery/test_exploration_local.py), `terminalpro/tests/unit/developmentRoot.test.tsx` |
| 1.2 | Startup, proxy and API. Switch to live mode on the same port. Verify normal login, rejection of stale markers, invalid settings and forwarded requests. | [Compose tests](../../../tests/delivery/test_prototype_compose.py), [startup tests](../../../tests/delivery/test_exploration_local.py), `lite/test_development.py` |
| 1.3 | Owner context and modeling. Verify saved dashboards, filtered initial and refreshed data, anonymous denial, authorized capabilities and Retry after a failed load. | `backend-api/backend/tests_sqlite/test_development.py`, `lite/test_development.py`, frontend tests and [browser evidence](tasks.md#local-verification-on-13-december-2026) |

The [verification record](tasks.md) covers a local build with mounted fork files. The base image predates the feature. Repeat the two-mode browser and API checks against a packaged image before claiming release coverage. See [research and design decisions](research.md) for the implementation revisions and limitations.

Three acceptance checks still need direct evidence. Save a dashboard and verify it reopens after reload. Exercise both an allowed and a denied feed under the owner's grants. Force a context failure, restore service and select Retry to verify recovery. Existing checks establish that dashboard data is present, Market Monitor capabilities respond and the Retry button appears.
