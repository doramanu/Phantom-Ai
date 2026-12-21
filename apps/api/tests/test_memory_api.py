import pytest

from app.routes import memory as memory_routes
from app.services.memory import store

OTHER = "33333333-3333-3333-3333-333333333333"


@pytest.fixture
def db(monkeypatch):
    state = {
        "enabled": True,
        "rows": [{"id": OTHER, "content": "The user is Sam.", "created_at": "t"}],
        "deleted": [],
        "cleared": [],
    }
    monkeypatch.setattr(store, "is_enabled", lambda uid: state["enabled"])
    monkeypatch.setattr(store, "list_memories", lambda uid: state["rows"])
    monkeypatch.setattr(
        store, "set_enabled", lambda uid, v: state.update(enabled=v, who=uid)
    )
    monkeypatch.setattr(
        store,
        "delete_memory",
        lambda mid, uid: state["deleted"].append((mid, uid)) or mid == OTHER,
    )
    monkeypatch.setattr(store, "delete_all", lambda uid: state["cleared"].append(uid))
    assert memory_routes.store is store
    return state


def test_list_memories(client, db):
    res = client.get("/api/memory")
    assert res.status_code == 200
    assert res.json() == {"enabled": True, "memories": db["rows"]}


def test_toggle_memory(client, db):
    res = client.put("/api/memory/settings", json={"enabled": False})
    assert res.status_code == 200 and res.json() == {"enabled": False}
    assert (
        db["enabled"] is False and db["who"] == "11111111-1111-1111-1111-111111111111"
    )


def test_toggle_rejects_bad_payload(client, db):
    assert (
        client.put("/api/memory/settings", json={"enabled": "maybe"}).status_code == 422
    )
    assert client.put("/api/memory/settings", json={}).status_code == 422


def test_delete_one_memory_scopes_to_the_logged_in_user(client, db):
    assert client.delete(f"/api/memory/{OTHER}").status_code == 204
    assert db["deleted"] == [(OTHER, "11111111-1111-1111-1111-111111111111")]


def test_deleting_a_memory_that_is_not_yours_is_404(client, db):
    missing = "44444444-4444-4444-4444-444444444444"
    assert client.delete(f"/api/memory/{missing}").status_code == 404
    assert client.delete("/api/memory/not-a-uuid").status_code == 422


def test_forget_everything(client, db):
    assert client.delete("/api/memory").status_code == 204
    assert db["cleared"] == ["11111111-1111-1111-1111-111111111111"]


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/api/memory"),
        ("delete", "/api/memory"),
        ("put", "/api/memory/settings"),
    ],
)
def test_memory_routes_require_login(anon_client, method, path):
    kwargs = {"json": {"enabled": True}} if method == "put" else {}
    assert getattr(anon_client, method)(path, **kwargs).status_code in (401, 403)
