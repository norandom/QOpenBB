# Workspace development mode

This slice replaces [the isolated browser shortcut](../market-monitor-exploration/requirements.md#1-open-a-disposable-local-instance).

1.1 When the developer selects development mode with `QOPENBB_DEV_MODE=1` or the local launcher's equivalent `--dev`, Workspace shall open the application on any local port. A fresh visit, reload or visit to the login route shall require no credentials, login form, browser helper or browser sign-in request.

1.2 In live mode, including missing or invalid settings, Workspace shall require normal login. An external bind, nonlocal public URL, forwarded request or browser input alone shall never grant development access.

1.3 Development shall retain the local owner's dashboards, provider grants and modeling controls. The browser shall receive no reusable authentication credential from the development path. A startup failure shall offer retry without displaying a login form.
