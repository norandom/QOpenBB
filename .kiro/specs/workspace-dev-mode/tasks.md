# Workspace development mode

- [x] 1. Implement and verify the development boundary across the Workspace fork, Compose and local launcher (1.1–1.3).
  - Write regression checks for direct entry and live isolation. Keep ownership and complexity checks current at 400 physical lines, 300 syntax units per file and 50 per function.
  - Run the focused tests and check a fresh browser, reload, login route, failed context, direct API access and live mode on the same port. Record independent review and observed results.
  - Test forged forwarding headers, nonlocal configuration, missing or invalid mode, and stale development markers after returning to live mode.

## Local verification on 13 December 2026

Workspace fork `d6110f7` ran with the built frontend and application files mounted over Full image `sha256:f5be91caba64932ba04c49b33b5bd5e92ae65f5b66a7f0ef0ec010f9191c8517`. The launcher selects its own port. The image alone predates this change. Publication and changes to existing installations are outside this slice.

- Chromium on port 39171 reached the application in development and the login form in live mode. Live startup rejected a stale development marker. On the provisioned launcher instance, port 44201, a fresh visit, reload and direct visit to the login route reached the application with no browser login request, password field or cookie. Repeated after service restart. Market Monitor appeared and its capabilities endpoint returned 401 anonymously and 200 through the development identity.
- Two container checks passed per mode. They cover the application context, refresh, absent login cookies, invalid origin, forged forwarding metadata and the development marker. The retry path passed in Vitest.
- The focused delivery and inventory selection passed 179 tests. The frontend selection passed 86. The SQLite suite passed 99 tests and the final targeted rerun passed three with 96 deselected. The combined checker measured 396 files without errors or violations using the tracked root snapshot and explicit fork changes.
- Independent review approved after corrections to forwarding checks and filtering of saved credentials, MCP servers and custom copilots. The local browser can act as the development owner. Keep this mode confined to single-user development data.
