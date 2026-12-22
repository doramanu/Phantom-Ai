from unittest.mock import MagicMock

import pytest

from app.routes import documents as module
from app.services.guides.compare import Passage
from app.services.guides.store import VersionTaken
from app.services.llm.factory import get_router
from app.services.rag.embeddings import get_embedder
from app.services.rag.ingest import file_hash

USER = "11111111-1111-1111-1111-111111111111"
DOC = "33333333-3333-3333-3333-333333333333"
URL = f"/api/documents/{DOC}"


def version(number, status="ready", data=b"old"):
    return {"version": number, "status": status, "sha256": file_hash(data)}


@pytest.fixture
def guides(monkeypatch):
    fake = MagicMock()
    fake.VersionTaken = VersionTaken
    fake.get_document.return_value = {
        "id": DOC,
        "status": "ready",
        "current_version": 1,
    }
    fake.list_versions.return_value = [version(1)]
    fake.create_version.side_effect = lambda doc, user, n, *rest: {
        "id": "v",
        "version": n,
        "label": rest[-1],
        "status": "processing",
    }
    monkeypatch.setattr(module, "guides", fake)
    return fake


@pytest.fixture
def jobs(monkeypatch):
    started = []

    async def fake(*args):
        started.append(args)

    monkeypatch.setattr(module, "ingest_new_version", fake)
    monkeypatch.setattr(module, "update_statements", fake)
    return started


@pytest.fixture(autouse=True)
def stubs():
    from app.main import app

    app.dependency_overrides[get_embedder] = lambda: "embedder"
    app.dependency_overrides[get_router] = lambda: "router"
    yield
    app.dependency_overrides.clear()


def upload(client, data=b"new", name="guide.md", label=""):
    return client.post(
        f"{URL}/versions", files={"file": (name, data)}, data={"label": label}
    )


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", URL),
        ("post", f"{URL}/versions"),
        ("get", f"{URL}/changes?version=2"),
        ("post", f"{URL}/statements"),
    ],
)
def test_routes_require_login_and_hide_other_users_documents(
    anon_client, client, guides, jobs, method, path
):
    guides.get_document.return_value = None
    files = {"files": {"file": ("a.md", b"x")}} if path.endswith("versions") else {}
    assert getattr(client, method)(path, **files).status_code == 404
    guides.get_document.assert_called_once_with(DOC, USER)
    assert jobs == []

    from app.main import app

    app.dependency_overrides.clear()
    assert getattr(anon_client, method)(path, **files).status_code in (401, 403)


def test_a_bad_id_is_rejected_before_the_database(client, guides):
    assert client.get("/api/documents/not-an-id").status_code == 422
    guides.get_document.assert_not_called()


def test_new_version_is_numbered_labelled_and_started(client, guides, jobs):
    res = upload(client, label="  v1.5 ")

    assert res.status_code == 202
    assert (res.json()["version"], res.json()["label"]) == (2, "v1.5")
    assert jobs == [(DOC, USER, 2, "guide.md", b"new", "embedder", "router")]


def test_first_new_version_of_a_document_from_before_versions_existed(
    client, guides, jobs
):
    guides.list_versions.return_value = []
    assert upload(client).json()["version"] == 2


@pytest.mark.parametrize(
    ("versions", "data", "message"),
    [
        ([version(1)], b"old", "identical"),
        ([version(2, "processing"), version(1)], b"new", "still being processed"),
        ([version(n) for n in range(10, 0, -1)], b"new", "limit"),
    ],
)
def test_new_version_refused(client, guides, jobs, versions, data, message):
    guides.list_versions.return_value = versions
    res = upload(client, data)
    assert res.status_code == 409 and message in res.json()["detail"]
    assert jobs == []


def test_two_uploads_at_the_same_moment(client, guides, jobs):
    guides.create_version.side_effect = VersionTaken
    assert upload(client).status_code == 409
    assert jobs == []


def test_going_back_to_an_older_text_is_allowed(client, guides, jobs):
    guides.get_document.return_value["current_version"] = 2
    guides.list_versions.return_value = [version(2, data=b"mid"), version(1)]
    assert upload(client, b"old").status_code == 202


def test_new_version_checks_the_file(client, guides, jobs):
    assert upload(client, name="x.exe").status_code == 415
    assert upload(client, b"").status_code == 400
    assert upload(client, label="x" * 61).status_code == 422
    assert jobs == []


def test_document_must_be_ready(client, guides, jobs):
    guides.get_document.return_value["status"] = "processing"
    assert upload(client).status_code == 409
    assert client.post(f"{URL}/statements").status_code == 409


def test_changes_compare_with_the_saved_version_before(client, guides):
    guides.load_passages.return_value = {
        1: [Passage("Intro."), Passage("Retried 3 times.", 2)],
        3: [Passage("Intro."), Passage("Retried 5 times.", 2)],
    }
    body = client.get(f"{URL}/changes?version=3").json()

    assert (body["from_version"], body["to_version"]) == (1, 3)
    assert (body["unchanged"], body["total"]) == (1, 1)
    change = body["changes"][0]
    assert (change["kind"], change["page"]) == ("edited", 2)
    assert {"op": "added", "text": "5 "} in change["words"]


@pytest.mark.parametrize(
    ("saved", "number", "status"),
    [({2: []}, 2, 409), ({1: []}, 2, 404), ({}, 1, 422)],
)
def test_changes_without_something_to_compare(client, guides, saved, number, status):
    guides.load_passages.return_value = saved
    res = client.get(f"{URL}/changes?version={number}")
    assert res.status_code == status


def test_finding_statements_runs_once_at_a_time(client, guides, jobs):
    assert client.post(f"{URL}/statements").status_code == 202
    assert jobs == [(DOC, USER, "router")]

    guides.claim_statements.return_value = False
    assert client.post(f"{URL}/statements").status_code == 409
    assert len(jobs) == 1
