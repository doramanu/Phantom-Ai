import asyncio
import io
import json
import zipfile
from unittest.mock import MagicMock

import httpx
import pytest

from app.routes import checks as routes
from app.services.guides import github_runner as runner
from app.services.guides import releases as module
from app.services.guides.github_runner import RunnerError
from app.services.llm.factory import get_router

USER = "11111111-1111-1111-1111-111111111111"
DOC = "33333333-3333-3333-3333-333333333333"
CHECK = "44444444-4444-4444-4444-444444444444"
URL = f"/api/documents/{DOC}/checks/{CHECK}/release-run"
BODY = {"package": "httpx", "old_release": "0.19.0", "new_release": "0.20.0"}


def result(name, verdict):
    claim = {"content": f"Claim {name}.", "cited": "words", "page": None}
    return {"statement_id": name, "verdict": verdict, "statements": claim}


RESULTS = [result("b", "unsure"), result("c", "true"), result("a", "wrong")]
CHANGED = {
    "outcome": "changed",
    "last_true": "0.19.0",
    "first_wrong": "0.20.0",
    "unclear_between": 0,
}


def test_only_alarms_are_tested_the_worst_first(monkeypatch):
    assert [r["statement_id"] for r in module.alarms(RESULTS)] == ["a", "b"]
    dismissed = RESULTS[2] | {"dismissed_at": "2026-12-26"}
    assert [r["statement_id"] for r in module.alarms([RESULTS[0], dismissed])] == ["b"]
    monkeypatch.setattr(module.settings, "MAX_RELEASE_TESTS_PER_RUN", 1)
    assert [r["statement_id"] for r in module.alarms(RESULTS)] == ["a"]


@pytest.mark.parametrize(
    "answer",
    [
        None,
        "text",
        {},
        {"outcome": "hacked"},
        {"outcome": "changed", "last_true": "1.0"},
        {"outcome": "changed", "last_true": 1, "first_wrong": 2},
    ],
)
def test_a_strange_answer_from_the_runner_confirms_nothing(answer):
    assert module._outcome(answer)["outcome"] == "inconclusive"


# ---------- the background job ----------


@pytest.fixture
def db(monkeypatch):
    fake, tests = MagicMock(), {}
    fake.tests = tests
    fake.get_run.return_value = {"id": "run", **BODY}
    fake.list_tests.side_effect = lambda *_: [
        {"statement_id": i, **t} for i, t in tests.items()
    ]
    fake.save_test.side_effect = lambda _run, _user, i, **f: tests.update({i: f})
    checks = MagicMock()
    checks.get_check.return_value = {"change_text": "New"}
    checks.list_results.return_value = RESULTS
    monkeypatch.setattr(module, "release_store", fake)
    monkeypatch.setattr(module, "check_store", checks)
    return fake


def play(monkeypatch, answer, codes=None):
    """Runs the job with a fake model and a fake GitHub. Returns (written, jobs)."""
    written, jobs = [], []

    async def write(_ask, _package, claim, *_):
        written.append(claim)
        return (codes or {}).get(claim, "code")

    async def github(job, alive):
        jobs.append(job)
        await alive()
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(module, "write_test", write)
    monkeypatch.setattr(module, "run_on_github", github)
    asyncio.run(module.run_release_tests(CHECK, DOC, USER, None))
    return written, jobs


def test_alarms_get_a_test_and_its_outcome(db, monkeypatch):
    answer = {"tests": {"a": CHANGED, "b": {"outcome": "still_true"}}}
    _, jobs = play(monkeypatch, answer)
    assert jobs == [
        {
            "package": "httpx",
            "old": "0.19.0",
            "new": "0.20.0",
            "tests": {"a": "code", "b": "code"},
        }
    ]
    assert db.tests["a"] == {"code": "code", **CHANGED}
    assert db.tests["b"]["outcome"] == "still_true"
    db.update_run.assert_called_once_with("run", status="ready", note=None)


def test_nothing_is_sent_when_no_claim_can_be_tested(db, monkeypatch):
    codes = {"Claim a.": None, "Claim b.": None}
    _, jobs = play(monkeypatch, {}, codes)
    assert jobs == []
    assert {t["outcome"] for t in db.tests.values()} == {"untestable"}
    assert db.update_run.call_args.kwargs["status"] == "ready"


def test_a_failed_run_keeps_its_tests_and_continues(db, monkeypatch):
    written, _ = play(monkeypatch, RunnerError("GitHub took too long"))
    assert len(written) == 2
    fields = db.update_run.call_args.kwargs
    assert fields["status"] == "failed" and "took too long" in fields["note"]
    assert db.tests["a"]["outcome"] is None

    answer = {"tests": {"a": CHANGED}}
    written, jobs = play(monkeypatch, answer)
    assert written == ["Claim b."]  # only the second try
    assert [set(j["tests"]) for j in jobs] == [{"a", "b"}, {"b"}]
    assert db.tests["a"]["outcome"] == "changed"
    assert db.tests["b"]["outcome"] == "inconclusive"  # no answer for it

    assert play(monkeypatch, answer) == ([], [])


def test_an_unclear_test_gets_one_second_try(db, monkeypatch):
    answers = [
        {"tests": {"a": CHANGED, "b": {"outcome": "inconclusive", "why": "TypeError"}}},
        {"tests": {"b": {"outcome": "still_true"}}},
    ]
    problems, jobs = [], []

    async def write(*args):
        problems.append(args[-1])
        return f"code {len(problems)}"

    async def github(job, _alive):
        jobs.append(job["tests"])
        if not answers:
            raise RunnerError("busy")
        return answers.pop(0)

    monkeypatch.setattr(module, "write_test", write)
    monkeypatch.setattr(module, "run_on_github", github)
    asyncio.run(module.run_release_tests(CHECK, DOC, USER, None))
    assert problems == [None, None, ("code 2", "TypeError")]
    assert jobs[1] == {"b": "code 3"}
    assert db.tests["b"] == {"code": "code 3", "outcome": "still_true", "why": None}

    # When the second try cannot run, the first answers stay.
    db.tests.clear()
    answers.append({"tests": {"a": CHANGED}})
    asyncio.run(module.run_release_tests(CHECK, DOC, USER, None))
    assert db.tests["b"]["outcome"] == "inconclusive"
    assert db.update_run.call_args.kwargs["status"] == "ready"


def test_the_runners_own_error_is_shown(db, monkeypatch):
    play(monkeypatch, {"error": "Release 9.9 was not found"})
    assert "9.9 was not found" in db.update_run.call_args.kwargs["note"]


# ---------- GitHub ----------


def zipped(text, name="results.json"):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as files:
        files.writestr(name, text)
    return data.getvalue()


@pytest.mark.parametrize(
    "archive",
    [b"no zip", zipped("[]"), zipped("{broken"), zipped("[1]", "other.json")],
)
def test_unreadable_results(archive):
    with pytest.raises(RunnerError, match="could not be read"):
        runner.read_results(archive)


@pytest.fixture
def github(monkeypatch):
    """A fake GitHub. Returns the requests it got; `state` changes its behaviour."""
    state = {"requests": [], "conclusion": "success", "dispatch": 204, "polls": 0}

    def reply(request):
        state["requests"].append(request)
        path = request.url.path
        if path.endswith(state.get("lost", "-")) and state["losses"]:
            state["losses"] -= 1
            raise state.get("error", httpx.RemoteProtocolError("Server disconnected"))
        if path.endswith("/dispatches"):
            state["name"] = json.loads(request.content)["inputs"]["id"]
            return httpx.Response(state["dispatch"])
        if path.endswith("release-tests.yml/runs"):
            state["polls"] += 1
            title = f"Release tests {state['name']}"
            mine = {"id": 7, "display_title": title, "status": "queued"}
            other = {"id": 8, "display_title": "Release tests x", "status": "completed"}
            runs = [other, mine] if state["polls"] > 1 else [other]
            return httpx.Response(200, json={"workflow_runs": runs})
        if path.endswith("/runs/7"):
            done = {"status": "completed", "conclusion": state["conclusion"]}
            return httpx.Response(200, json={"id": 7, **done})
        if path.endswith("/runs/7/artifacts"):
            files = [{"id": 5, "name": "results"}]
            return httpx.Response(200, json={"artifacts": files})
        if path.endswith("/artifacts/5/zip"):
            return httpx.Response(302, headers={"Location": "https://files.test/x"})
        assert request.url.host == "files.test"
        return httpx.Response(200, content=zipped('[{"tests": {}}]'))

    async def no_wait(_):
        pass

    client = httpx.AsyncClient
    monkeypatch.setattr(runner.settings, "GITHUB_RUNNER_TOKEN", "secret")
    monkeypatch.setattr(runner.settings, "GITHUB_RUNNER_REPO", "me/repo")
    monkeypatch.setattr(runner.asyncio, "sleep", no_wait)
    monkeypatch.setattr(
        runner.httpx,
        "AsyncClient",
        lambda **kw: client(transport=httpx.MockTransport(reply), **kw),
    )
    return state


async def alive():
    pass


def test_job_is_started_followed_and_its_result_fetched(github):
    job = {"package": "httpx", "tests": {"a": "code"}}
    assert asyncio.run(runner.run_on_github(job, alive)) == {"tests": {}}

    first, *_, last = github["requests"]
    assert first.url.path == (
        "/repos/me/repo/actions/workflows/release-tests.yml/dispatches"
    )
    body = json.loads(first.content)
    assert body["ref"] == "main"
    assert json.loads(body["inputs"]["jobs"])[0]["tests"] == {"a": "code"}
    assert first.headers["Authorization"] == "Bearer secret"
    assert "Authorization" not in last.headers  # the token stays with GitHub


def test_a_lost_connection_is_tried_again_but_a_run_is_started_once(github):
    github |= {"lost": "/runs/7", "losses": 2}
    assert asyncio.run(runner.run_on_github({}, alive)) == {"tests": {}}
    github["losses"] = 4
    with pytest.raises(RunnerError, match="could not be reached"):
        asyncio.run(runner.run_on_github({}, alive))

    github |= {"lost": "/dispatches", "losses": 1, "requests": []}
    with pytest.raises(RunnerError, match="could not be reached"):
        asyncio.run(runner.run_on_github({}, alive))
    assert len(github["requests"]) == 1


def test_a_run_that_was_never_sent_is_sent_again(github):
    github |= {"lost": "/dispatches", "losses": 2}
    github["error"] = httpx.ConnectTimeout("no connection")
    assert asyncio.run(runner.run_on_github({}, alive)) == {"tests": {}}


def test_a_lost_database_does_not_stop_the_waiting(github):
    async def lost():
        raise httpx.ReadTimeout("lost")

    assert asyncio.run(runner.run_on_github({}, lost)) == {"tests": {}}


def test_github_problems_are_explained(github):
    with pytest.raises(RunnerError, match="Too many tests"):
        asyncio.run(runner.run_on_github({"tests": "x" * 70_000}, alive))
    github["conclusion"] = "failure"
    with pytest.raises(RunnerError, match="ended with: failure"):
        asyncio.run(runner.run_on_github({}, alive))
    github["dispatch"] = 404
    with pytest.raises(RunnerError, match="check the runner token") as error:
        asyncio.run(runner.run_on_github({}, alive))
    assert "secret" not in str(error.value)


# ---------- the web addresses ----------


@pytest.fixture
def api(monkeypatch):
    """(check store, release store, started jobs)"""
    from app.main import app

    checks, releases, jobs = MagicMock(), MagicMock(), []
    checks.get_check.return_value = {"id": CHECK, "status": "ready"}
    checks.list_results.return_value = RESULTS
    releases.get_run.return_value = {"id": "run"}
    releases.list_tests.return_value = []

    async def job(*args):
        jobs.append(args)

    monkeypatch.setattr(routes, "check_store", checks)
    monkeypatch.setattr(routes, "release_store", releases)
    fixes = MagicMock()
    fixes.list_for_check.return_value = []
    monkeypatch.setattr(routes, "fix_store", fixes)
    monkeypatch.setattr(routes, "run_release_tests", job)
    source = {"repo": "me/repo", "path": "docs/a.md"}
    monkeypatch.setattr(routes.project_store, "source_of", lambda *_: source)
    monkeypatch.setattr(routes.github_runner, "available", lambda: True)
    app.dependency_overrides[get_router] = lambda: "router"
    yield checks, releases, jobs
    app.dependency_overrides.clear()


def test_start_and_continue(client, api):
    _, releases, jobs = api
    assert client.post(URL, json=BODY).status_code == 202
    releases.replace_run.assert_called_once_with(CHECK, USER, *BODY.values())
    assert client.post(f"{URL}/continue").status_code == 202
    assert jobs == [(CHECK, DOC, USER, "router")] * 2

    releases.replace_run.return_value = None
    releases.claim_run.return_value = False
    assert client.post(URL, json=BODY).status_code == 409
    assert client.post(f"{URL}/continue").status_code == 409
    assert len(jobs) == 2


def test_other_users_and_missing_logins_are_refused(anon_client, client, api):
    checks, _, jobs = api
    checks.get_check.return_value = None
    assert client.post(URL, json=BODY).status_code == 404
    assert client.post(f"{URL}/continue").status_code == 404
    checks.get_check.assert_called_with(CHECK, DOC, USER)

    from app.core.security import get_current_user
    from app.main import app

    del app.dependency_overrides[get_current_user]
    assert anon_client.post(URL, json=BODY).status_code in (401, 403)
    assert anon_client.post(f"{URL}/continue").status_code in (401, 403)
    assert jobs == []


def test_start_needs_a_setup_a_finished_check_and_an_alarm(client, api, monkeypatch):
    checks, releases, jobs = api
    checks.list_results.return_value = [result("c", "true")]
    assert client.post(URL, json=BODY).status_code == 409
    checks.get_check.return_value["status"] = "working"
    assert client.post(URL, json=BODY).status_code == 409
    monkeypatch.setattr(routes.github_runner, "available", lambda: False)
    assert client.post(URL, json=BODY).status_code == 503
    assert client.post(f"{URL}/continue").status_code == 503
    releases.get_run.return_value = None
    assert client.post(f"{URL}/continue").status_code == 404
    assert jobs == []


@pytest.mark.parametrize(
    "bad",
    [
        {"package": "../etc"},
        {"package": "--index-url"},
        {"package": "a b"},
        {"old_release": "-1"},
        {"new_release": "1.0; rm"},
        {"new_release": ""},
    ],
)
def test_names_that_are_not_a_package_or_release(client, api, bad):
    assert client.post(URL, json=BODY | bad).status_code == 422


def test_reading_a_check_includes_its_release_tests(client, api):
    _, releases, _ = api
    releases.list_tests.return_value = [{"statement_id": "a", **CHANGED}]
    body = client.get(URL.removesuffix("/release-run")).json()
    assert body["release_tests"][0]["first_wrong"] == "0.20.0"
    assert body["alarms_to_test"] == 2
    assert body["source"] == {"repo": "me/repo", "path": "docs/a.md"}
    assert body["can_run_tests"] is True and "secret" not in str(body)

    releases.get_run.return_value = None
    body = client.get(URL.removesuffix("/release-run")).json()
    assert body["release_run"] is None and body["release_tests"] == []
