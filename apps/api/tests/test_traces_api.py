import asyncio

import pytest

from app.routes import traces as trace_routes
from app.services import trace_store

MINE = "44444444-4444-4444-4444-444444444444"
OTHERS = "55555555-5555-5555-5555-555555555555"


@pytest.fixture
def db(monkeypatch):
    state = {"calls": []}
    full = {"id": MINE, "kind": "chat", "status": "ok", "spans": [{"name": "llm.chat"}]}

    def fake_list(user_id, limit):
        state["calls"].append(("list", user_id, limit))
        return [{k: v for k, v in full.items() if k != "spans"}]

    def fake_get(user_id, trace_id):
        state["calls"].append(("get", user_id, trace_id))
        return full if trace_id == MINE else None

    monkeypatch.setattr(trace_store, "list_traces", fake_list)
    monkeypatch.setattr(trace_store, "get_trace", fake_get)
    assert trace_routes.trace_store is trace_store
    return state


def test_list_traces_uses_the_callers_id(client, db):
    res = client.get("/api/traces?limit=5")
    assert res.status_code == 200
    assert res.json()["traces"][0]["id"] == MINE
    assert "spans" not in res.json()["traces"][0]
    assert db["calls"] == [("list", "11111111-1111-1111-1111-111111111111", 5)]


def test_limit_is_bounded(client, db):
    assert client.get("/api/traces?limit=0").status_code == 422
    assert client.get("/api/traces?limit=101").status_code == 422


def test_get_trace_returns_spans(client, db):
    res = client.get(f"/api/traces/{MINE}")
    assert res.status_code == 200 and res.json()["spans"] == [{"name": "llm.chat"}]


def test_someone_elses_trace_is_a_404(client, db):
    assert client.get(f"/api/traces/{OTHERS}").status_code == 404


def test_invalid_id_is_rejected(client, db):
    assert client.get("/api/traces/not-a-uuid").status_code == 422


def test_requires_login(db):
    from fastapi.testclient import TestClient

    from app.main import app

    app.dependency_overrides.clear()
    try:
        assert TestClient(app).get("/api/traces").status_code in (401, 403)
    finally:
        pass


# ---- store: saving is best-effort and prunes


def test_save_swallows_database_errors(monkeypatch):
    def boom(row):
        raise RuntimeError("table missing")

    monkeypatch.setattr(trace_store, "insert_trace", boom)
    asyncio.run(trace_store._save({"user_id": "u"}))  # must not raise


def test_save_inserts_then_prunes(monkeypatch):
    calls = []
    monkeypatch.setattr(trace_store, "insert_trace", lambda row: calls.append("insert"))
    monkeypatch.setattr(
        trace_store, "prune", lambda uid, keep: calls.append(("prune", uid, keep))
    )
    asyncio.run(trace_store._save({"user_id": "u"}))
    assert calls[0] == "insert" and calls[1][:2] == ("prune", "u")
