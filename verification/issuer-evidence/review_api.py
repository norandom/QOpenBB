"""Private deployment overlay. Only published financial projections are browser-facing."""

import json
import os
import re
from hashlib import sha256
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response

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


def catalog(root, widgets, apps):
    key = read(root, "active").decode()
    verified(root, key)
    widget_id = "issuer_annual_review"
    layout = [dict(i=widget_id, x=0, y=0, w=40, h=32)]
    widget = dict(name="Annual cash flow", type="table", category="Equity",
                  description="IFRS and US GAAP annual evidence, source comparisons and method checks",
                  endpoint=f"review-{key}.json", params=[], gridData=dict(w=40, h=32))
    app = dict(name="Annual cash flow review", allowCustomization=True,
               description="SAP · Meta · Microsoft | Annual statements and verification",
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
