from unittest.mock import MagicMock

import pytest

from app.routes import documents as documents_module
from app.services.rag.embeddings import get_embedder

USER = "11111111-1111-1111-1111-111111111111"
DOC = "33333333-3333-3333-3333-333333333333"


@pytest.fixture
def store(monkeypatch):
    fake = MagicMock()
    fake.count_documents.return_value = 0
    fake.create_document.return_value = {"id": DOC, "status": "processing"}
    monkeypatch.setattr(documents_module, "store", fake)
    return fake


@pytest.fixture
def ingest(monkeypatch):
    calls = []

    async def fake_ingest(*args):
        calls.append(args)

    monkeypatch.setattr(documents_module, "ingest_document", fake_ingest)
    return calls


@pytest.fixture(autouse=True)
def stub_embedder():
    from app.main import app

    app.dependency_overrides[get_embedder] = lambda: "embedder"
    yield
    app.dependency_overrides.pop(get_embedder, None)


def upload(client, name="policy.txt", data=b"Staff get 20 days.", ctype="text/plain"):
    return client.post("/api/documents", files={"file": (name, data, ctype)})


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/api/documents"),
        ("post", "/api/documents"),
        ("delete", f"/api/documents/{DOC}"),
    ],
)
def test_document_routes_require_auth(anon_client, method, path):
    assert getattr(anon_client, method)(path).status_code in (401, 403)


def test_list_returns_only_the_current_users_documents(client, store):
    store.list_documents.return_value = [{"id": DOC, "filename": "a.pdf"}]

    res = client.get("/api/documents")

    assert res.status_code == 200 and res.json()[0]["id"] == DOC
    store.list_documents.assert_called_once_with(USER)


def test_upload_accepts_file_and_starts_background_ingest(client, store, ingest):
    res = upload(client)

    assert res.status_code == 202
    store.create_document.assert_called_once_with(USER, "policy.txt", "text/plain", 18)
    assert ingest == [
        (DOC, USER, "policy.txt", b"Staff get 20 days.", "embedder", None)
    ]


def test_upload_strips_path_from_filename(client, store, ingest):
    upload(client, name="../../etc/passwd.txt")

    assert store.create_document.call_args.args[1] == "passwd.txt"


def test_upload_rejects_unsupported_type(client, store, ingest):
    assert upload(client, name="virus.exe").status_code == 415
    store.create_document.assert_not_called()
    assert ingest == []


def test_upload_rejects_oversized_file(client, store, ingest, monkeypatch):
    monkeypatch.setattr(documents_module.settings, "MAX_UPLOAD_MB", 0)

    assert upload(client, data=b"x").status_code == 413
    store.create_document.assert_not_called()


def test_upload_rejects_empty_file(client, store, ingest):
    assert upload(client, data=b"").status_code == 400


def test_upload_enforces_per_user_document_limit(client, store, ingest, monkeypatch):
    monkeypatch.setattr(documents_module.settings, "MAX_DOCUMENTS_PER_USER", 2)
    store.count_documents.return_value = 2

    assert upload(client).status_code == 409
    store.create_document.assert_not_called()


def test_delete_own_document(client, store):
    store.delete_document.return_value = True

    assert client.delete(f"/api/documents/{DOC}").status_code == 204
    store.delete_document.assert_called_once_with(DOC, USER)


def test_delete_someone_elses_document_is_404(client, store):
    store.delete_document.return_value = False

    assert client.delete(f"/api/documents/{DOC}").status_code == 404


def test_an_upload_whose_server_died_is_shown_as_failed(monkeypatch):
    from app.services.rag import store as real

    old = {"status": "processing", "created_at": "2026-01-01T00:00:00+00:00"}
    new = old | {"created_at": "2999-01-01T00:00:00+00:00"}
    rows = [
        old | {"project_guides": None},
        new | {"project_guides": None},
        old | {"project_guides": {"document_id": DOC}},  # fetched again by itself
    ]
    client = MagicMock()
    query = client.table.return_value.select.return_value.eq.return_value
    query.order.return_value.execute.return_value.data = rows
    monkeypatch.setattr(real, "supabase_admin", client)
    shown = real.list_documents(USER)
    assert [r["status"] for r in shown] == ["failed", "processing", "processing"]
    assert "upload the file again" in shown[0]["error"]
    assert not any("project_guides" in r for r in shown)
