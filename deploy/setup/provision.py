"""Provision packaged Workspace Apps into the bootstrap administrator's account."""

import argparse
import fcntl
import hashlib
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import sys
import tempfile
from urllib.parse import urlsplit
from uuid import UUID

from provision_monitor import eligible_apps
from provision_render import ProvisionError, app_template_id, make_dashboard, seed_id, upgrade_chart_defaults
from provision_remodel import BASELINE, remodel_digest, upgrade_dashboard_layout
from provision_starter import STARTER_NAME, upgrade_starter_layout


SOURCES = "/api/pro/data-connectors/api-source"
DASHBOARDS = "/api/pro/dash/sync"
RETIRED_APP = "Commodities versus Technology"
RETIRED_STORY_STATE = "afb66880c1dfb80bc85c63d08d43ee807f558ea9466088f67f17587dfadd0f7f"


def request(path, *, data=None, token=None, raw=False):
    # A fixed local transport avoids proxy settings and credential-bearing redirects.
    connection = HTTPConnection("127.0.0.1", int(os.environ.get("PORT", "3000")), timeout=30)
    headers = {"Accept": "*/*" if raw else "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        connection.request("POST" if data is not None else "GET", path,
                           json.dumps(data) if data is not None else None, headers)
        response = connection.getresponse()
        if not 200 <= response.status < 300:
            message = f"Workspace route {path} returned HTTP {response.status}"
            if path == "/api/pro/login" and response.status in (400, 401, 403):
                message += ". Supply the current bootstrap administrator login in the deployment environment"
            if path == "/api/pro/login" and response.status == 429:
                message += ". Wait a minute for the login limit to reset and rerun setup"
            raise ProvisionError(message)
        return response.read() if raw else json.load(response)
    except (OSError, HTTPException, UnicodeError, ValueError):
        raise ProvisionError(f"Could not read a response from Workspace route {path}") from None
    finally:
        connection.close()


def bootstrap_values(data_dir):
    return dict(line.split("=", 1) for line in
                  (data_dir / "secrets.env").read_text(encoding="utf-8").splitlines()
                  if "=" in line)


def login(values):
    email = values.get("OPENBB_ADMIN_EMAIL")
    password = values.get("OPENBB_ADMIN_PASSWORD")
    if not email or not password:
        raise ProvisionError("Workspace bootstrap credentials are unavailable")
    result = request("/api/pro/login", data={
        "email": email, "password": password, "source": "pro", "remember": False,
    })
    if not result.get("access_token") or not result.get("uuid"):
        raise ProvisionError("The Workspace bootstrap administrator did not receive a session")
    return str(UUID(result["uuid"])), result["access_token"]


def source_for(token, owner, url):
    sources = request(SOURCES, token=token)
    for source in sources:
        if source["url"].rstrip("/") != url or source.get("vendorApp"):
            continue
        if source.get("endpointHeaders"):
            raise ProvisionError(
                "The existing QOpenBB data connection has custom headers or query parameters. "
                "Use an unmodified connection for the bundled /data endpoint before rerunning setup"
            )
        return source

    source_id = seed_id(owner, "data-source")
    names = {source["name"] for source in sources}
    name = "QOpenBB Data"
    suffix = 2
    while name in names:
        name = f"QOpenBB Data ({suffix})"
        suffix += 1
    if any(source["id"] == source_id for source in sources):
        raise ProvisionError("The QOpenBB data connection has a different URL in Workspace")
    request(f"{SOURCES}/{source_id}", token=token,
            data={"name": name, "url": url, "endpointHeaders": []})
    for source in request(SOURCES, token=token):
        if source["id"] == source_id and source["url"].rstrip("/") == url:
            return source
    raise ProvisionError("Workspace did not persist the QOpenBB data connection")


def upgrade_seed(template, dashboard_id, existing, catalog, source, upgrade_charts, upgrade_layouts):
    name = template["name"]
    if upgrade_layouts and name in BASELINE:
        if upgrade_dashboard_layout(template, dashboard_id, existing, catalog, source):
            return True
        # Older Starter seeds predate the current navigation and have their own guard.
        return name == STARTER_NAME and upgrade_starter_layout(template, dashboard_id, existing)
    if not upgrade_charts:
        return False
    upgrade = upgrade_starter_layout if name == STARTER_NAME else upgrade_chart_defaults
    return upgrade(template, dashboard_id, existing)


def save_apps(token, owner, bundled, previously_seeded, *, upgrade_charts=False, upgrade_layouts=False):
    owned = request(DASHBOARDS + "/owned", token=token)["owned"]
    contents = {key: item["content"] for key, item in owned.items() if item.get("content")}
    roots = [(key, item) for key, item in contents.items() if item.get("isRoot")]
    root_id, root = roots[0] if roots else (seed_id(owner, "root"), None)
    if root is None:
        root = {"index": root_id, "name": "root", "isRoot": True,
                "isFolder": True, "children": [], "data": {"name": "root"}}
    known = {item.get("data", {}).get("templateId") for item in contents.values()}
    updates = {}
    created = []
    for template, catalog, source in bundled:
        name = template["name"]
        dashboard_id = seed_id(owner, "app/" + name)
        existing = contents.get(dashboard_id)
        if (name in previously_seeded and existing
                and upgrade_seed(template, dashboard_id, existing, catalog, source, upgrade_charts, upgrade_layouts)):
            updates[dashboard_id] = existing
        if name in previously_seeded or existing or app_template_id(source, name) in known:
            continue
        created.append(dashboard_id)
        updates[dashboard_id] = make_dashboard(template, dashboard_id, catalog, source, root_id)
    if not updates:
        return 0
    if created:
        updates[root_id] = {**root, "children": list(dict.fromkeys([*root["children"], *created]))}
    request(DASHBOARDS, token=token, data={"items": updates})
    saved = request(DASHBOARDS + "/owned", token=token)["owned"]
    saved_children = saved.get(root_id, {}).get("content", {}).get("children", [])
    if (any(saved.get(key, {}).get("content") != item for key, item in updates.items())
            or any(key not in saved_children for key in created)):
        raise ProvisionError("Workspace did not persist all seeded dashboards")
    return len(created)


def untouched_story(dashboard_id, content):
    data = content.get("data") or {}
    widgets = data.get("widgets") or []
    instance = seed_id(dashboard_id, "Research/0/research_story")
    if (
        content.get("isFolder") is not False or data.get("name") != RETIRED_APP
        or data.get("numberOfChanges") != 0 or data.get("type") != "template"
        or len(widgets) != 1 or data.get("currentTab") != "Research"
        or data.get("storedFileUUIDs") or data.get("groups")
    ):
        return False
    widget = widgets[0]
    if (widget.get("id"), widget.get("type"), widget.get("widgetId")) != (
        instance, "research_story", "research_story"
    ):
        return False
    state = widget.get("storage", {}).get("researchStory")
    # The authored state distinguishes installations from reused grids or saved selections.
    state_digest = hashlib.sha256(json.dumps(state, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    original_grid = {"Research": [
        {"i": instance, "x": 0, "y": 0, "w": 40, "h": 24, "minW": 8, "minH": 4}
    ]}
    return state_digest == RETIRED_STORY_STATE and data.get("gridLayout") == original_grid


def retire_seeded_story(token, owner):
    dashboard_id = seed_id(owner, "app/" + RETIRED_APP)
    owned = request(DASHBOARDS + "/owned", token=token)["owned"]
    seeded = owned.get(dashboard_id)
    if seeded is not None and not untouched_story(dashboard_id, seeded.get("content") or {}):
        return
    updates = {}
    for key, row in owned.items():
        content = row.get("content") or {}
        if key == dashboard_id:
            updates[key] = "DELETE"
        elif content.get("isFolder") and dashboard_id in (content.get("children") or []):
            updates[key] = {**content, "children": [
                child for child in content["children"] if child != dashboard_id
            ]}
    if not updates:
        return
    request(DASHBOARDS, token=token, data={"items": updates})
    saved = request(DASHBOARDS + "/owned", token=token)["owned"]
    if dashboard_id in saved or any(
        dashboard_id in ((row.get("content") or {}).get("children") or []) for row in saved.values()
    ):
        raise ProvisionError("Workspace did not remove the retired seeded dashboard")


def dashboard_origin_updates(owned, source_id, former_base, new_base):
    updates = {}
    for key, item in owned.items():
        content = item.get("content") or {}
        for widget in content.get("data", {}).get("widgets", []):
            endpoint = widget.get("endpoint")
            url = endpoint.get("url") if isinstance(endpoint, dict) else None
            if not isinstance(url, str) or not url.startswith(former_base + "/"):
                continue
            if (widget.get("sourceId") != source_id or widget.get("endpointHeaders")
                    or endpoint.get("headers") or endpoint.get("query")):
                raise ProvisionError("Migrate the customized widget using the previous data origin before rerunning setup")
            endpoint["url"] = new_base + url[len(former_base):]
            updates[key] = content
    return updates


def migrate_origin(token, receipt, previous, origin):
    previous_origin = previous["fingerprint"]["origin"]
    owner = previous["owner"]
    former_base, new_base = previous_origin + "/data", origin + "/data"
    source_id = seed_id(owner, "data-source")
    sources = request(SOURCES, token=token)
    source = next((item for item in sources if item["id"] == source_id), None)
    for item in sources:
        if item["url"].rstrip("/") == former_base and item["id"] != source_id:
            raise ProvisionError("Migrate the existing data connection using the previous origin before rerunning setup")
    owned = request(DASHBOARDS + "/owned", token=token)["owned"]
    updates = dashboard_origin_updates(owned, source_id, former_base, new_base)
    old_source = source and source["url"].rstrip("/") == former_base
    if updates or old_source:
        if (not source or source["url"].rstrip("/") not in (former_base, new_base)
                or source.get("vendorApp") or source.get("isEntityBackend") or source.get("endpointHeaders")):
            raise ProvisionError("Migrate the customized QOpenBB data connection before rerunning setup")
        if "pendingOrigin" not in previous:
            previous["pendingOrigin"] = origin
            write_receipt(receipt, previous)
    if old_source:
        request(f"{SOURCES}/{source_id}", token=token,
                data={"name": source["name"], "url": new_base, "endpointHeaders": []})
        if not any(item["id"] == source_id and item["url"].rstrip("/") == new_base
                   for item in request(SOURCES, token=token)):
            raise ProvisionError("Workspace did not persist the migrated QOpenBB data connection")
    if updates:
        request(DASHBOARDS, token=token, data={"items": updates})
        saved = request(DASHBOARDS + "/owned", token=token)["owned"]
        if any(saved.get(key, {}).get("content") != content for key, content in updates.items()):
            raise ProvisionError("Workspace did not persist the migrated dashboard endpoints")

    previous["fingerprint"]["origin"] = origin
    previous.pop("pendingOrigin", None)
    write_receipt(receipt, previous)


def write_receipt(receipt, state):
    with tempfile.NamedTemporaryFile(mode="w", dir=receipt.parent, delete=False) as pending:
        json.dump(state, pending)
        pending.flush()
        os.fsync(pending.fileno())
    Path(pending.name).replace(receipt)
    directory = os.open(receipt.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def migrate_installed_origin(data_dir, receipt, previous, origin):
    if not receipt.exists():
        print("No seeded Workspace Apps found. No saved origin to migrate.")
        return
    previous_origin = previous["fingerprint"]["origin"]
    if previous_origin == origin:
        print(f"Seeded Workspace Apps already use {origin}.")
        return
    owner, token = login(bootstrap_values(data_dir))
    if owner != previous["owner"]:
        raise ProvisionError("Sign in with the bootstrap administrator who owns the seeded Apps to migrate the origin")
    migrate_origin(token, receipt, previous, origin)
    print(f"Seeded Workspace data origin migrated from {previous_origin} to {origin}.")


def provision(data_dir, *, migrate_only=False):
    origin = os.environ.get("PUBLIC_URL", "").rstrip("/")
    public = urlsplit(origin)
    if (public.scheme not in {"http", "https"} or not public.hostname or public.username
            or public.password or public.path or public.query or public.fragment):
        raise ProvisionError("PUBLIC_URL must be the browser-facing HTTP(S) origin")

    receipt = data_dir / "state" / "qopenbb-apps-seeded-v1.json"
    previous = json.loads(receipt.read_text()) if receipt.exists() else {}
    pending = previous.get("pendingOrigin")
    if pending and pending != origin:
        raise ProvisionError(f"A data origin migration is pending. Set PUBLIC_URL to {pending} "
                             "and rerun the domain change script before choosing another origin")
    if migrate_only:
        migrate_installed_origin(data_dir, receipt, previous, origin)
        return
    seed_apps(data_dir, receipt, previous, origin)


def setup_fingerprint(data_dir, origin, bootstrap, apps, monitor):
    credentials_stat = (data_dir / "secrets.env").stat()
    identities = {
        label: os.environ.get(f"QOPENBB_SETUP_{label}")
        for label in ("DATA_IMAGE", "MODEL_IMAGE", "WORKSPACE_CONTAINER", "MODEL_CONTAINER")
    }
    chart_states = [(app["name"], tab["id"], index, layout["i"], layout["y"], layout["state"])
                    for app in apps for tab in app.get("tabs", {}).values()
                    for index, layout in enumerate(tab["layout"])
                    if layout.get("state", {}).get("storage", {}).get("showSourceTable")
                    or layout["i"] == "events_documents_story"]
    chart_digest = hashlib.sha256(json.dumps(chart_states, sort_keys=True).encode()).hexdigest() if chart_states else None
    return {
        "monitor": monitor,
        "chartDefaults": chart_digest, "dataApps": sorted(app["name"] for app in apps), "origin": origin,
        "layoutDefaults": remodel_digest(apps),
        "identities": identities, "admin": bootstrap.get("OPENBB_ADMIN_EMAIL"),
        "bootstrapMtime": credentials_stat.st_mtime_ns,
        "retiredApps": [RETIRED_APP],
    }


def seed_apps(data_dir, receipt, previous, origin):
    apps = request("/data/apps.json")
    if not isinstance(apps, list) or not apps:
        raise ProvisionError("Workspace did not return the packaged data Apps")
    apps = [app for app in apps if app["name"] != RETIRED_APP]
    bootstrap = bootstrap_values(data_dir)
    apps, monitor, session = eligible_apps(apps, request, login, bootstrap)
    fingerprint = setup_fingerprint(data_dir, origin, bootstrap, apps, monitor)
    prior = previous.get("fingerprint", {})
    previous_origin = prior.get("origin")
    if (all(fingerprint["identities"].values()) and fingerprint == prior
            and (not session or session[0] == previous.get("owner"))):
        print(f'Workspace Apps previously provisioned ({previous["count"]}).')
        return
    owner, token = session or login(bootstrap)
    if previous.get("pendingOrigin") and previous["owner"] != owner:
        raise ProvisionError("Sign in with the bootstrap administrator who owns the pending data origin migration")
    if previous.get("owner") == owner and previous_origin and previous_origin != origin:
        migrate_origin(token, receipt, previous, origin)
    previously_seeded = set(previous.get("apps", [])) if previous.get("owner") == owner else set()
    previously_seeded.discard(RETIRED_APP)
    modeling = request("/modeling/v1/models", token=token)
    if not isinstance(modeling.get("models"), list) or not modeling["models"]:
        raise ProvisionError("Workspace returned no registered modeling descriptors")
    catalog = request("/data/widgets.json")
    model_apps = request("/modeling/v1/apps.json", token=token)
    model_catalog = request("/modeling/v1/widgets.json", token=token)
    if not isinstance(catalog, dict) or not catalog:
        raise ProvisionError("Workspace did not return the packaged data catalog")
    if not isinstance(model_apps, list) or not model_apps or "qopenbb_saved_model_output" not in model_catalog:
        raise ProvisionError("Workspace did not return the packaged modeling catalog")
    all_apps = [*apps, *model_apps]
    if len({app["name"] for app in all_apps}) != len(all_apps):
        raise ProvisionError("The packaged catalog contains duplicate App names")
    retire_seeded_story(token, owner)
    names = {app["name"] for app in all_apps}
    created = 0
    chart_digest, layout_digest = fingerprint["chartDefaults"], fingerprint["layoutDefaults"]
    upgrade_charts = chart_digest and prior.get("chartDefaults") != chart_digest
    upgrade_layouts = layout_digest and prior.get("layoutDefaults") != layout_digest
    if names - previously_seeded or upgrade_charts or upgrade_layouts:
        source = source_for(token, owner, origin + "/data")
        # The modeling renderer authenticates with the active user's Workspace session.
        modeling_source = {"id": "qopenbb-modeling", "name": "QOpenBB Modeling", "url": origin + "/modeling/v1"}
        bundled = [(app, catalog, source) for app in apps]
        bundled += [(app, model_catalog, modeling_source) for app in model_apps]
        created = save_apps(token, owner, bundled, previously_seeded, upgrade_charts=upgrade_charts,
                            upgrade_layouts=upgrade_layouts)
    # Preserve intentional deletions while allowing new catalog entries on upgrades.
    write_receipt(receipt, {"owner": owner, "apps": sorted(previously_seeded | names),
                            "count": len(names), "fingerprint": fingerprint})
    print(f"Workspace Apps ready ({created} added, {len(all_apps) - created} existing). Modeling connection verified.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--migrate-origin-only", action="store_true",
                        help="Update the seeded data origin without installing Apps")
    args = parser.parse_args()
    data_dir = Path(os.environ.get("DATA_DIR", "/data"))
    try:
        lock_path = data_dir / "state" / "qopenbb-setup.lock"
        with os.fdopen(os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600), "r+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            provision(data_dir, migrate_only=args.migrate_origin_only)
    except ProvisionError as error:
        sys.exit(f"Workspace provisioning failed. {error}")
    except OSError:
        sys.exit("Workspace provisioning failed. Bootstrap state is not accessible.")
    except (AttributeError, KeyError, TypeError, ValueError):
        sys.exit("Workspace provisioning failed. The released Workspace response did not match the setup contract.")


if __name__ == "__main__":
    main()
