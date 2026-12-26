from unittest.mock import MagicMock

import pytest

from app.routes import checks, documents
from app.routes import night as routes
from app.services.guides.new_releases import LookError
from app.services.llm.factory import get_router

USER = "11111111-1111-1111-1111-111111111111"
DOC = "33333333-3333-3333-3333-333333333333"
JOB = "77777777-7777-7777-7777-777777777777"
URL = f"/api/documents/{DOC}/watch"
BODY = {"package": "httpx", "release": "0.19.0"}


@pytest.fixture
def api(monkeypatch):
    from app.main import app

    state = MagicMock(jobs=[], known=True)
    guides = MagicMock()
    guides.get_document.return_value = {"id": DOC}

    async def exists(*_):
        if isinstance(state.known, Exception):
            raise state.known
        return state.known

    async def run_once(*args, **kwargs):
        state.jobs.append((args[1:], kwargs))

    monkeypatch.setattr(routes.problems, "track_record", lambda user_id: {user_id: 1})
    state.store.list_jobs.return_value = [{"id": JOB}]
    state.store.retry.return_value = DOC
    state.documents = guides
    monkeypatch.setattr(documents, "guides", guides)
    monkeypatch.setattr(routes, "night_store", state.store)
    monkeypatch.setattr(checks.new_releases, "exists", exists)
    monkeypatch.setattr(routes, "run_once", run_once)
    app.dependency_overrides[get_router] = lambda: "router"
    yield state
    app.dependency_overrides.clear()


def test_watch_look_and_stop(client, api):
    assert client.put(URL, json=BODY).status_code == 204
    api.store.save_watch.assert_called_once_with(DOC, USER, "httpx", "0.19.0")
    assert client.post(f"{URL}/look").status_code == 202
    assert api.jobs == [((DOC,), {})]
    assert client.delete(URL).status_code == 204
    api.store.get_watch.return_value = None
    api.store.delete_watch.return_value = False
    assert client.post(f"{URL}/look").status_code == 404
    assert client.delete(URL).status_code == 404


def test_only_real_packages_are_watched(client, api):
    for bad in ({"package": "../x"}, {"release": "a b"}, {"package": ""}):
        assert client.put(URL, json=BODY | bad).status_code == 422
    api.known = False
    assert client.put(URL, json=BODY).status_code == 404
    api.known = LookError("PyPI could not be reached")
    assert client.put(URL, json=BODY).status_code == 502
    api.store.save_watch.assert_not_called()


def test_report_read_and_retry(client, api):
    report = client.get("/api/report").json()
    assert report["jobs"] == [{"id": JOB}] and report["decided"] == {USER: 1}
    api.store.list_jobs.assert_called_once_with(USER)
    assert client.post(f"/api/report/{JOB}/read").status_code == 204
    assert client.post(f"/api/report/{JOB}/retry").status_code == 202
    assert api.jobs == [((DOC,), {"look_first": False})]
    api.store.retry.return_value = None
    api.store.mark_read.return_value = False
    assert client.post(f"/api/report/{JOB}/read").status_code == 404
    assert client.post(f"/api/report/{JOB}/retry").status_code == 404
    assert len(api.jobs) == 1


def test_other_users_documents_and_missing_logins(client, anon_client, api):
    api.documents.get_document.return_value = None
    assert client.get(URL).status_code == 404
    assert client.put(URL, json=BODY).status_code == 404
    from app.core.security import get_current_user
    from app.main import app

    del app.dependency_overrides[get_current_user]
    for method, url in (("get", URL), ("get", "/api/report"), ("delete", URL)):
        assert getattr(anon_client, method)(url).status_code in (401, 403)


@pytest.mark.parametrize("on", [True, False])
def test_night_work_starts_and_stops_with_the_app(monkeypatch, on):
    from fastapi.testclient import TestClient

    from app import main

    seen = []

    async def forever(_router):
        seen.append("start")
        try:
            await main.asyncio.sleep(60)
        finally:
            seen.append("stop")

    monkeypatch.setattr(main, "run_forever", forever)
    monkeypatch.setattr(main, "get_router", lambda: None)
    monkeypatch.setattr(main.settings, "NIGHT_WORK", on)
    with TestClient(main.app) as running:
        assert running.get("/health").status_code == 200
    assert seen == (["start", "stop"] if on else [])
