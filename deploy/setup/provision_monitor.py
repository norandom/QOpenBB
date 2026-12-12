"""Check the installed Workspace and modeling service against the monitor consumer."""

from hashlib import sha256

from provision_render import ProvisionError

# Setup mounts only deploy/setup. Match the released monitor-v1 consumer and Workspace client.
PINS = {
    "schema_version": "monitor-v1",
    "schemas_sha256": "eca26c8a32911e00961a2dcb41389bd66c6984f0a782fdb84b7334d01974133b",
    "guide_sha256": "6f97f8128606b7e8d2eb82da5992c9766a1e6eefe9039ae63c8423dac539c108",
}


def is_monitor(app):
    return app.get("template") == "market-monitor" or app["name"] == "Market Monitor"


def compatible(request, token):
    try:
        result = request("/modeling/v1/monitor/v1/capabilities", token=token)
        if not isinstance(result, dict):
            return False
        operations = result.get("operations")
        if not isinstance(operations, list) or len(operations) != 3:
            return False
        if result != {**PINS, "operations": operations}:
            return False
        if not all(name in operations for name in ("resolve", "evaluate", "export")):
            return False
        guide = request("/docs/market-monitor-methods.md", raw=True)
        return sha256(guide).hexdigest() == PINS["guide_sha256"]
    except ProvisionError:
        return False


def eligible_apps(apps, request, login, bootstrap):
    if not any(is_monitor(app) for app in apps):
        return apps, None, None
    session = login(bootstrap)
    available = compatible(request, session[1])
    if not available:
        print("Skipping Market Monitor. Check the modeling service and installed guide, then rerun setup.")
        apps = [app for app in apps if not is_monitor(app)]
    return apps, {**PINS, "compatible": available}, session
