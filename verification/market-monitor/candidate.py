"""Smoke-test disposable Full images with base, candidate and rollback phases.

Run each phase with PUBLIC_URL, OPENBB_ADMIN_EMAIL and OPENBB_ADMIN_PASSWORD set.
Supply the phase, matching loopback origin and the same private checkpoint path.
The candidate creates a new edited copy. Run setup for the candidate and keep browsers idle
during each probe because Workspace logout revokes other sessions for this user.
"""

from hashlib import sha256
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import re
import sys
from uuid import UUID, uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "deploy/setup"))
from provision_monitor import compatible, is_monitor
from provision_render import make_dashboard, seed_id

SYNC = "/api/pro/dash/sync"
DISCOVERY = "/modeling/v1/monitor/v1/capabilities"
MONITOR = "Market Monitor"
WIDGET = "qopenbb_market_monitor"
ORDINARY = ("QOpenBB starter", "FRED")


class Failure(Exception):
    """Only fixed check names are safe to print."""


def require(condition, check):
    if not condition:
        raise Failure(check)


def target(origin):
    match = re.fullmatch(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})", origin)
    require(match and origin == os.getenv("PUBLIC_URL"), "target")
    port = int(match[1])
    require(1024 <= port <= 65535 and port != 23003, "port")
    return port


class Workspace:
    def __init__(self, port):
        self.port = port

    def request(self, path, *, token=None, data=None, raw=False, denied=False):
        connection = HTTPConnection("127.0.0.1", self.port, timeout=20)
        headers = {"Accept": "*/*" if raw else "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        if data is not None:
            headers["Content-Type"] = "application/json"
        try:
            body = json.dumps(data) if data is not None else None
            connection.request("POST" if body else "GET", path, body, headers)
            response = connection.getresponse()
            if denied:
                require(response.status in (401, 403), "anonymous access")
                return response.status
            require(response.status == 200, path)
            return response.read() if raw else json.load(response)
        finally:
            connection.close()

    def login(self):
        email, password = os.getenv("OPENBB_ADMIN_EMAIL"), os.getenv("OPENBB_ADMIN_PASSWORD")
        require(email and password, "disposable credentials")
        session = self.request("/api/pro/login", data={
            "email": email, "password": password, "source": "pro", "remember": False,
        })
        require(session["access_token"], "login")
        return str(UUID(session["uuid"])), session["access_token"]


def fingerprint(owner, content):
    body = json.dumps([owner, content], sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(body.encode()).hexdigest()


def personal(owned, key):
    row = owned[key]
    item = row["content"]
    require(row["creator"] is True and row["is_shared"] is False, "personal access")
    require(item["index"] == key and not item["isFolder"], "dashboard identity")
    parent = owned[item["parentId"]]["content"]
    require(parent["children"].count(key) == 1 and parent["isRoot"], "sidebar")
    return item


def ordinary(apps, widgets, owner, owned, phase, port):
    seeded = phase != "base" or any(seed_id(owner, "app/" + name) in owned for name in ORDINARY)
    for name in ORDINARY:
        app, = [app for app in apps if app["name"] == name]
        ids = {cell["i"] for tab in app["tabs"].values() for cell in tab["layout"]}
        require(ids and ids <= widgets.keys(), "ordinary catalog")
        key = seed_id(owner, "app/" + name)
        if seeded:
            data = personal(owned, key)["data"]
        else:
            # Base omits modeling, so Full setup cannot seed this installation.
            source = {"id": seed_id(owner, "data-source"), "name": "QOpenBB Data",
                      "url": f"http://127.0.0.1:{port}/data"}
            data = make_dashboard(app, key, widgets, source, seed_id(owner, "root"))["data"]
        require(data["name"] == name and data["gridLayout"], "ordinary dashboard")
        require(ids <= {w.get("widgetId") for w in data["widgets"]}, "ordinary widgets")
    return "saved" if seeded else "catalog"


def save_copy(client, token, owner, owned, app, widgets):
    seeded = personal(owned, seed_id(owner, "app/" + MONITOR))
    require(seeded["data"]["template"] == "market-monitor", "seeded template")
    widget = seeded["data"]["widgets"][0]
    source = {"id": widget["sourceId"], "name": widget["sourceName"]}
    root = seeded["parentId"]
    key = str(uuid4())
    item = make_dashboard(app, key, widgets, source, root)
    data = item["data"]
    data["name"] = "Rollback probe"
    monitors = [w["storage"]["monitor"] for w in data["widgets"] if w.get("widgetId") == WIDGET]
    require([m["role"] for m in monitors] == ["macro", "equities", "commodities"], "roles")
    view = monitors[0]["view"]
    view["selected"] = next(value for value in view["active"] if value != view["selected"])
    folder = owned[root]["content"]
    updates = {key: item, root: {**folder, "children": [*folder["children"], key]}}
    client.request(SYNC, token=token, data={"items": updates})
    saved = client.request(SYNC + "/owned", token=token)["owned"]
    require(personal(saved, key) == item, "persisted edit")
    return fingerprint(owner, item)


def inspect(client, phase, checkpoint, owner, token):
    apps = client.request("/data/apps.json")
    widgets = client.request("/data/widgets.json")
    owned = client.request(SYNC + "/owned", token=token)["owned"]
    report = {"phase": phase, "ordinaryApps": len(ORDINARY), "providerEvidence": "open"}
    report["ordinaryCheck"] = ordinary(apps, widgets, owner, owned, phase, client.port)
    monitors = [app for app in apps if is_monitor(app)]
    if phase == "base":
        require(seed_id(owner, "app/" + MONITOR) not in owned, "base seeding")
    elif phase == "candidate":
        app, = monitors
        require(app["name"] == MONITOR and app["template"] == "market-monitor", "catalog")
        report["anonymousDiscovery"] = client.request(DISCOVERY, denied=True)
        require(compatible(client.request, token), "monitor compatibility")
        require(not checkpoint.exists(), "new checkpoint")
        digest = save_copy(client, token, owner, owned, app, widgets)
        with checkpoint.open("x", encoding="utf-8") as output:
            json.dump({"copy": digest}, output)
        report.update(discovery=200, copy=digest)
    else:
        require(not monitors and WIDGET not in widgets, "prior catalog")
        digest = json.loads(checkpoint.read_bytes())["copy"]
        keys = [k for k, row in owned.items() if fingerprint(owner, row["content"]) == digest]
        require(len(keys) == 1, "saved content")
        personal(owned, keys[0])
        report.update(copy=digest)
    return report


def main(args):
    try:
        phase, origin, checkpoint = args
        require(phase in ("base", "candidate", "rollback"), "phase")
        client = Workspace(target(origin))
        anonymous = client.request(SYNC + "/owned", denied=True)
        owner, token = client.login()
        try:
            report = inspect(client, phase, Path(checkpoint), owner, token)
        finally:
            require(client.request("/api/pro/logout", token=token, data={})["success"], "logout")
        print(json.dumps({**report, "anonymousOwned": anonymous, "logout": 200}))
        return 0
    except Failure as error:
        print("Workspace probe failed at", error, file=sys.stderr)
    except Exception:
        # Network and parsing errors can contain private headers or response data.
        print("Workspace probe failed on transport or response shape", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
