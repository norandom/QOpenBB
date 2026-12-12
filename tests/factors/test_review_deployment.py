"""The method page and the annual evidence are served as one verifiable release."""

import asyncio
import json
from types import SimpleNamespace
from hashlib import sha256
from pathlib import Path

import pytest
from fastapi import FastAPI


class Client:
    def __init__(self, app):
        self.app = app

    def get(self, path):
        path, _, query = path.partition("?")
        events = []

        async def receive():
            return {"type": "http.request", "body": b""}

        async def send(event):
            events.append(event)

        asyncio.run(self.app({"type": "http", "method": "GET", "path": path, "root_path": "",
                              "query_string": query.encode(), "headers": [], "scheme": "http",
                              "server": ("localhost", 80), "http_version": "1.1"}, receive, send))
        body = b"".join(event.get("body", b"") for event in events)
        return SimpleNamespace(status_code=events[0]["status"], text=body.decode(), json=lambda: json.loads(body))



@pytest.fixture
def deployment(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "verification/issuer-evidence"))
    import review_api
    return review_api


def stage(root, label):
    source = f"# {label}".encode()
    html = f"<h1>{label}</h1>".encode()
    guide = sha256(source).hexdigest()
    payload = json.dumps(dict(guide=guide, renderedGuide=sha256(html).hexdigest()))
    key = sha256(payload.encode()).hexdigest()
    (root / f"{guide}.md").write_bytes(source)
    (root / f"{guide}.html").write_bytes(html)
    (root / f"review-{key}.json").write_text(json.dumps(dict(payload=payload, sha256=key)))
    (root / "active").write_text(key)
    return key, guide


def test_refresh_preserves_old_evidence_links_and_the_installed_catalog(tmp_path, deployment):
    key, guide = stage(tmp_path, "one")
    original = FastAPI()

    @original.get("/readyz")
    def ready():
        return {"ready": True}

    app = deployment.overlay(tmp_path, original, {"old": {}}, [{"name": "Starter"}])
    client = Client(app)
    assert client.get("/readyz").json()["ready"]
    assert client.get("/apps.json").json()[1]["name"] == "Starter"
    widgets = client.get("/widgets.json").json()
    assert "old" in widgets
    card, = client.get("/apps.json").json()[0]["tabs"]["Review"]["layout"]
    assert widgets[card["i"]]["endpoint"] == f"review-{key}.json"
    next_key, _ = stage(tmp_path, "two")
    assert client.get("/widgets.json").json()[card["i"]]["endpoint"] == f"review-{next_key}.json"
    assert client.get("/method/annual-cash-flow").text == "<h1>two</h1>"
    assert client.get(f"/method/{key}.html").text == "<h1>one</h1>"
    assert client.get(f"/method/{guide}.md").text == "# one"
    assert client.get(f"/review-{key}.json").status_code == 200
    assert client.get("/MSFT.json").status_code == 404


@pytest.mark.parametrize("damage", ["md", "html", "json", "truncated"])
def test_method_or_payload_change_blocks_the_review(tmp_path, deployment, damage):
    key, guide = stage(tmp_path, "one")
    client = Client(deployment.overlay(tmp_path, FastAPI(), {}, []))
    if damage == "truncated":
        (tmp_path / f"review-{key}.json").write_text("{")
    elif damage == "json":
        (tmp_path / f"review-{key}.json").write_text(json.dumps(dict(sha256=key, payload="{}")))
    else:
        (tmp_path / f"{guide}.{damage}").write_text("different")
    for route in ["/apps.json", "/widgets.json", f"/review-{key}.json", f"/method/{key}.html"]:
        assert client.get(route).status_code == 503


def test_method_table_tracks_the_installed_valuation_registry(deployment):
    from publish_review import GUIDE, METHODS
    from qopenbb_data.modeling.service.issuer_bootstrap import installed_issuer_methods

    _, bindings = installed_issuer_methods()
    assert all(tuple(method.split("@")) in bindings for method in METHODS)
    content = GUIDE.read_text()
    assert all(f"`{method}`" in content for method in METHODS)
    assert all(term in content for term in ("US GAAP", "IFRS", "FY2026", "−54", "2,998"))


def test_live_only_install_has_no_private_evidence_dependency(tmp_path, deployment, monkeypatch):
    import live_issuer

    client = Client(deployment.overlay(tmp_path, FastAPI(), {}, []))
    card = client.get("/widgets.json").json()["issuer_annual_review"]
    assert card["endpoint"] == "annual/start"
    assert client.get("/annual/start").json() == {"mode": "search"}
    text = deployment.live_guide()
    method = client.get("/method/live-cash-flow?revision=" + sha256(text).hexdigest())
    assert method.status_code == 200 and "Reconstructed FCF" in method.text
    assert client.get("/method/live-cash-flow?revision=changed").status_code == 409
    monkeypatch.setattr(live_issuer, "live_review", lambda origin, symbol: {"symbol": symbol, "mode": "live"})
    assert client.get("/annual/live?symbol=NVDA").json() == {"mode": "live", "symbol": "NVDA"}
    assert client.get("/annual/live?symbol=BAD%20INPUT").status_code == 422
    monkeypatch.setattr(live_issuer, "live_review", lambda *args: {"symbol": "MSFT", "mode": "live"})
    assert client.get("/annual/live?symbol=NVDA").status_code == 502


@pytest.mark.parametrize("reason,code", [("missing_data", 404), ("entitlement", 403), ("throttling", 429)])
def test_live_failure_reaches_the_widget_without_substituting_a_listing(tmp_path, deployment, monkeypatch, reason, code):
    import live_issuer

    def unavailable(*args):
        raise live_issuer.AcquisitionError(reason)

    monkeypatch.setattr(live_issuer, "live_review", unavailable)
    client = Client(deployment.overlay(tmp_path, FastAPI(), {}, []))
    response = client.get("/annual/live?symbol=NVDA")
    assert response.status_code == code
    assert response.json()["detail"] == str(live_issuer.AcquisitionError(reason))
