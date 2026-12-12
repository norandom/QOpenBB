"""Private deployment overlay. Serve published examples and on-demand annual observations."""

from html import escape
import json
import os
import re
from hashlib import sha256
from pathlib import Path
from threading import BoundedSemaphore

from fastapi import FastAPI, HTTPException, Request, Response

LIVE_CAPACITY = BoundedSemaphore(2)
KEY = re.compile(r"[a-f0-9]{64}")
HEADERS = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}


def read(root, name):
    try:
        return (root / name).read_bytes()
    except OSError:
        raise HTTPException(404, "Review unavailable") from None


def verified(root, key):
    if not KEY.fullmatch(key):
        raise HTTPException(404)
    raw = read(root, f"review-{key}.json")
    try:
        return verify_contents(root, key, raw)
    except (ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(503, "Malformed review") from None


def verify_contents(root, key, raw):
    envelope = json.loads(raw)
    if envelope["sha256"] != key or sha256(envelope["payload"].encode()).hexdigest() != key:
        raise HTTPException(503, "Review integrity check failed")
    info = json.loads(envelope["payload"])
    guide = info["guide"]
    if not KEY.fullmatch(guide) or sha256(read(root, f"{guide}.md")).hexdigest() != guide:
        raise HTTPException(503, "Method integrity check failed")
    rendered = read(root, f"{guide}.html")
    if sha256(rendered).hexdigest() != info["renderedGuide"]:
        raise HTTPException(503, "Published guide changed")
    return raw, rendered


def live_guide():
    here = Path(__file__).resolve().parent
    default = here / "live-cash-flow.md" if here == Path("/app") else here.parent.parent / "docs/live-cash-flow.md"
    path = Path(os.environ.get("QOPENBB_LIVE_GUIDE", default))
    return read(path.parent, path.name)


def catalog(root, widgets, apps):
    key = read(root, "active").decode() if (root / "active").exists() else None
    if key is not None:
        verified(root, key)
    widget_id = "issuer_annual_review"
    layout = [dict(i=widget_id, x=0, y=0, w=40, h=32)]
    widget = dict(name="Annual cash flow", type="table", category="Equity",
                  description="IFRS and US GAAP annual evidence, source comparisons and method checks",
                  endpoint=f"review-{key}.json" if key else "annual/start", params=[], gridData=dict(w=40, h=32))
    app = dict(name="Annual cash flow review", allowCustomization=True,
               description="Search FMP listings" + (" or open a reviewed annual comparison" if key else ""),
               tabs={"Review": dict(id="Review", name="Review", layout=layout)})
    if widget_id in widgets or any(other["name"] == app["name"] for other in apps):
        raise ValueError("Review conflicts with a bundled catalog entry")
    combined = {**widgets, widget_id: widget}
    old = list(root.glob("annual-*.json"))
    if len(old) == 1 and "sap_annual_review" not in combined:
        combined["sap_annual_review"] = dict(widget, name="Annual evidence", endpoint=old[0].name,
                                              description="Original SAP review")
    return combined, [app, *apps]


def overlay(root, upstream, widgets, apps):
    catalog(root, widgets, apps)
    api = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @api.get("/widgets.json")
    def widget_catalog():
        return catalog(root, widgets, apps)[0]

    @api.get("/apps.json")
    def app_catalog():
        return catalog(root, widgets, apps)[1]

    @api.get("/annual/start")
    def start():
        return {"mode": "search"}

    @api.get("/method/live-cash-flow")
    def live_method(revision: str):
        raw = live_guide()
        if sha256(raw).hexdigest() != revision:
            raise HTTPException(409, "Method revision changed. Refresh the annual observations.")
        html = ('<!doctype html><meta charset="utf-8"><title>QOpenBB | Annual cash flow check</title>'
                '<style>body{background:#090e14;color:#e4edf5;margin:auto;max-width:900px;padding:24px}'
                'pre{white-space:pre-wrap;font:16px/1.6 system-ui}</style><pre>'
                + escape(raw.decode()) + '</pre>')
        return Response(html, media_type="text/html", headers=HEADERS)

    @api.get("/annual/live")
    def annual(symbol: str):
        from live_issuer import AcquisitionError, live_review

        if not re.fullmatch(r"[A-Z0-9][A-Z0-9.^_/-]{0,49}", symbol):
            raise HTTPException(422, "Use a listed equity symbol")
        if not LIVE_CAPACITY.acquire(blocking=False):
            raise HTTPException(429, "Annual review is busy. Retry shortly.")
        try:
            view = live_review("http://127.0.0.1:6900", symbol)
            if view["symbol"] != symbol or view["mode"] != "live":
                raise ValueError("Unexpected identity")
            headers = {**HEADERS, "X-Method-Sha256": sha256(live_guide()).hexdigest()}
            return Response(json.dumps(view, allow_nan=False), media_type="application/json", headers=headers)
        except AcquisitionError as exc:
            status = {"throttling": 429, "entitlement": 403, "timeout": 504, "missing_data": 404}.get(exc.code, 502)
            raise HTTPException(status, str(exc)) from None
        except Exception:
            raise HTTPException(502, "No consistent annual evidence available for this listing") from None
        finally:
            LIVE_CAPACITY.release()

    @api.get("/review-{key}.json")
    def review(key: str):
        raw, _ = verified(root, key)
        return Response(raw, media_type="application/json", headers=HEADERS)

    @api.get("/method/annual-cash-flow")
    @api.get("/method/{key}.html")
    @api.get("/method/{key}.md")
    def method(request: Request, key: str = ""):
        source = request.url.path.endswith(".md")
        if source:
            if not KEY.fullmatch(key):
                raise HTTPException(404)
            content = read(root, f"{key}.md")
            if sha256(content).hexdigest() != key:
                raise HTTPException(404)
        else:
            _, content = verified(root, key or read(root, "active").decode())
        return Response(content,
                        media_type="text/plain" if source else "text/html",
                        headers={**HEADERS, "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"})

    @api.get("/annual-{key}.json")
    def original(key: str):
        if not KEY.fullmatch(key):
            raise HTTPException(404)
        return Response(read(root, f"annual-{key}.json"), media_type="application/json", headers=HEADERS)

    api.mount("/", upstream)
    return api


def create_app():
    from qopenbb_data.app import CATALOG, create_app as finance
    from qopenbb_data.gallery import load_gallery

    gallery = load_gallery(CATALOG)
    return overlay(Path(os.environ["QOPENBB_REVIEW_DIR"]), finance(), gallery.widgets(), gallery.apps())
