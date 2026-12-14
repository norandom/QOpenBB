# Workspace development mode decisions

## Summary

On 14 December 2026, a light integration review compared QOpenBB `5e0cd9e` and Workspace `d6110f7` with the [requirements](requirements.md) and [local verification record](tasks.md). The Kiro spec-design workflow guided the review of startup, identity, data flow and failure handling. The implementation uses the existing runtime and adds no third-party dependency.

## Research Log

| Question | Source | Finding |
| --- | --- | --- |
| Who selects the mode? | [Compose](../../../compose.yaml), [launcher](../../../verification/market-monitor/dev-local.py), `lite/entrypoint.sh` | Compose forwards the flag and bind. The launcher selects development with `--dev` and reads only provider keys from its input file. Startup derives the browser and server settings together. |
| Can the browser select an owner? | `backend-api/backend/routers/development.py`, `lite/nginx.conf.template` | The server resolves the configured owner and checks request provenance. Neither an account selector nor a password appears in the context request. |
| Why keep a server session? | `backend-api/backend/api/monitor_session.py`, `backend-api/backend/routers/modeling.py` | Modeling requires a valid session identifier to scope and recheck requests. The browser only needs an indication that the existing API client should use development mode. |
| Why can an old image still show login? | [Development instructions](../../../docs/development.md#open-a-disposable-linux-workspace), [test evidence](tasks.md) | The launcher mounts the local changes and built UI over a matching Full image. An unmodified copy of the tested base image lacks those changes. |

## Architecture Pattern Evaluation

| Approach | Decision | Consequence |
| --- | --- | --- |
| Have a browser helper fill the login form | Retired for development entry | Other browser profiles would still require login. |
| Remove authentication checks in every service | Rejected | This would duplicate mode checks and disrupt session-bound modeling and provider controls. |
| Select the application root and identity resolver at startup | Adopted | All development browsers can open the same local owner context while the existing downstream checks remain in place. |

## Design Decisions

The implementation reuses the router, state restoration function, user lookup and session store. Calling the state restoration function populates the application after the context request. It sends no login request. A separate development route also lets the frontend report unavailable data and offer Retry without rendering the live form.

The backend registers the filtered user refresh before the ordinary handler so that refreshing the profile cannot undo the initial filtering. Regression checks cover both payloads. The [design](design.md) defines the marker and the data omitted from development responses.

## Risks and Mitigations

- A local client can act as the owner. Use private development data and a loopback-only publication. Do not expose the port through a tunnel.
- Bridge addressing can differ across container engines. Verify the actual peer before qualifying another runtime. A missing gateway leaves only loopback eligible.
- The [recorded checks](tasks.md) establish local behavior. Repeat them with the packaged image and a fresh browser before reporting release acceptance.
