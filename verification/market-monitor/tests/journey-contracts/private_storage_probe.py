"""Exercise the installed Workspace router inside the disposable SQLite harness."""

import json
import sys
from pathlib import Path
from uuid import uuid4

import httpx
from conftest import SANDBOX, file_engine, no_private_reads, sqlite_store  # noqa: F401
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker

from api.auth_helpers import create_jwt
from routers.pro.dash import router
from tests_sqlite.test_modeling_bridge_support import (
    bearer,
    bind_session_store,
    create_session_table,
    create_users,
    issue_session,
    revoke_session,
)


def item(recipe, parent):
    identity = str(uuid4())
    widget_id = str(uuid4())
    widget = {
        "id": widget_id,
        "type": "table",
        "name": "Personal investigation",
        "innerTab": "",
        "params": [],
        "disableRetrievalForCopilot": True,
        "widgetId": "qopenbb_personal_investigation",
        "storage": {"investigation": recipe},
    }
    return identity, {
        "index": identity,
        "parentId": parent,
        "isFolder": False,
        "data": {
            "type": "custom",
            "name": "Personal investigation",
            "currentTab": "",
            "groups": [],
            "widgets": [widget],
            "gridLayout": {"": [{"i": widget_id, "x": 0, "y": 0, "w": 8, "h": 5}]},
        },
    }


def client():
    app = FastAPI()
    app.include_router(router)
    service = create_jwt({"sub": "pro"})
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://workspace.invalid",
        headers={"X-OpenBB-Authorization": f"Bearer {service}"},
    )


async def test_private_journey_transport(sqlite_store, monkeypatch):  # noqa: F811
    directory = Path(sys.stdin.readline().strip())
    recipes = json.loads((directory / "input.json").read_text())
    path, engine, sessions = sqlite_store
    assert path.resolve().is_relative_to(SANDBOX.resolve())
    await create_session_table(engine)
    bind_session_store(monkeypatch, sessions)
    owner, other = await create_users(sessions)
    token = await issue_session(sessions, owner)
    root = str(uuid4())
    records = dict(item(recipe, root) for recipe in recipes)
    async with client() as api:
        sent = await api.post(
            "/pro/dash/sync", headers=bearer(token), json={"items": records}
        )
        assert sent.status_code == 200 and sent.json() == {"success": True}
    await revoke_session(sessions, token)
    await engine.dispose()
    reopened = file_engine(path)
    try:
        sessions = async_sessionmaker(reopened, expire_on_commit=False)
        bind_session_store(monkeypatch, sessions)
        async with client() as api:
            foreign = await api.get(
                "/pro/dash/sync/owned",
                headers=bearer(await issue_session(sessions, other)),
            )
            assert foreign.status_code == 200 and foreign.json()["owned"] == {}
            receipt = await api.get(
                "/pro/dash/sync/owned",
                headers=bearer(await issue_session(sessions, owner)),
            )
            assert receipt.status_code == 200
            owned = receipt.json()["owned"]
            assert owned.keys() == records.keys()
            payloads = []
            for identity, original in records.items():
                record = owned[identity]
                assert record["creator"] is True and record["is_shared"] is False
                assert record["content"] == original
                payloads.append(
                    record["content"]["data"]["widgets"][0]["storage"]["investigation"]
                )
        (directory / "receipt.json").write_text(json.dumps(payloads))
    finally:
        await reopened.dispose()
