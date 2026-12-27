import asyncio
from unittest.mock import MagicMock

import pytest

from app.routes import checks as routes
from app.routes import documents
from app.services.guides import check as module
from app.services.guides import read_back
from app.services.guides.check import describe_changes, run_check, statements_to_check
from app.services.guides.check_store import CheckRunning, is_alarm
from app.services.guides.compare import Passage, compare
from app.services.guides.judge import Verdict
from app.services.llm.factory import get_router

USER = "11111111-1111-1111-1111-111111111111"
DOC = "33333333-3333-3333-3333-333333333333"
CHECK = "44444444-4444-4444-4444-444444444444"
URL = f"/api/documents/{DOC}/checks"


def statement(name, first=1, last=2):
    return {
        "id": name,
        "content": f"Statement {name}.",
        "cited": f"Statement {name}.",
        "first_version": first,
        "last_version": last,
    }


# ---------- the background job ----------


@pytest.fixture
def db(monkeypatch):
    """Keeps results in a list, like the real table."""
    fake, saved = MagicMock(), []
    fake.get_check.return_value = {"version": 2, "source": "text", "change_text": "New"}
    fake.list_results.side_effect = lambda *_: list(saved)
    fake.save_results.side_effect = lambda _check, _user, rows: saved.extend(rows)
    fake.saved = saved
    fake.running_since.return_value = "run 1"
    fake.update_run.return_value = "run 1"
    monkeypatch.setattr(module, "check_store", fake)
    monkeypatch.setattr(module, "store", MagicMock())
    module.store.list_statements.return_value = [statement(f"s{n}") for n in range(10)]
    return fake


def judge_with(monkeypatch, fail_on_call=None):
    calls = []

    async def fake(_ask, statements, _parts):
        calls.append(statements)
        if len(calls) == fail_on_call:
            raise RuntimeError("limit")
        verdicts = [Verdict("true") for _ in statements]
        return verdicts, verdicts

    monkeypatch.setattr(module, "judge_and_doubt", fake)
    return calls


def test_every_statement_is_judged_in_small_batches(db, monkeypatch):
    calls = judge_with(monkeypatch)
    asyncio.run(run_check(CHECK, DOC, USER, None))
    assert [len(c) for c in calls] == [8, 2]
    assert [r["statement_id"] for r in db.saved] == [f"s{n}" for n in range(10)]
    db.update_run.assert_called_with(CHECK, "run 1", status="ready", note=None)


def test_a_stopped_check_keeps_its_results_and_continues(db, monkeypatch):
    judge_with(monkeypatch, fail_on_call=2)
    asyncio.run(run_check(CHECK, DOC, USER, None))
    fields = db.update_run.call_args.kwargs
    assert fields["status"] == "failed" and "8 of 10" in fields["note"]

    calls = judge_with(monkeypatch)
    asyncio.run(run_check(CHECK, DOC, USER, None))
    assert calls == [["Statement s8.", "Statement s9."]]
    assert len({r["statement_id"] for r in db.saved}) == len(db.saved) == 10
    assert db.update_run.call_args.kwargs["status"] == "ready"


def test_a_check_that_the_user_stopped_saves_nothing_more(db, monkeypatch):
    calls = judge_with(monkeypatch)
    db.update_run.side_effect = ["run 1", None]  # stopped during the second batch
    asyncio.run(run_check(CHECK, DOC, USER, None))
    assert len(calls) == 2 and len(db.saved) == 8
    assert all("status" not in c.kwargs for c in db.update_run.call_args_list)

    db.running_since.return_value = None  # stopped before the job began
    asyncio.run(run_check(CHECK, DOC, USER, None))
    assert len(calls) == 2


def test_a_deleted_check_does_nothing(db, monkeypatch):
    db.get_check.return_value = None
    calls = judge_with(monkeypatch)
    asyncio.run(run_check(CHECK, DOC, USER, None))
    assert calls == [] and not db.save_results.called


def test_only_statements_of_the_checked_version_are_used():
    rows = [statement("old", 1, 1), statement("both"), statement("new", 2, 2)]
    ids = lambda source: [  # noqa: E731
        s["id"] for s in statements_to_check({"version": 2, "source": source}, rows)
    ]
    assert ids("text") == ["both", "new"]
    assert ids("version") == ["both"]  # "new" is part of the edit itself


def test_changes_are_written_out_for_the_model():
    old = [Passage("Retried 3 times by default."), Passage("Gone soon and unique.")]
    new = [Passage("Retried 5 times by default."), Passage("Completely fresh words!")]
    text = describe_changes(compare(old, new))
    assert "BEFORE:\nRetried 3 times by default.\nAFTER:\nRetried 5 times" in text
    assert "REMOVED\nBEFORE:\nGone soon" in text and "ADDED\nAFTER:\nCompl" in text


# ---------- the web addresses ----------


@pytest.fixture
def api(monkeypatch):
    """(guide store, check store, started jobs)"""
    from app.main import app

    guides, checks, jobs = MagicMock(), MagicMock(), []
    guides.get_document.return_value = {
        "id": DOC,
        "status": "ready",
        "current_version": 2,
        "statements_status": "ready",
        "statements_followed": 2,
    }
    guides.list_statements.return_value = [statement("s1")]
    checks.CheckRunning = CheckRunning
    checks.list_checks.return_value = []
    checks.create_check.return_value = {"id": CHECK}

    async def job(*args):
        jobs.append(args)

    monkeypatch.setattr(documents, "guides", guides)
    monkeypatch.setattr(routes, "store", guides)
    monkeypatch.setattr(routes, "check_store", checks)
    monkeypatch.setattr(routes, "run_check", job)
    app.dependency_overrides[get_router] = lambda: "router"
    yield guides, checks, jobs
    app.dependency_overrides.clear()


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("POST", URL, {"text": "New"}),
        ("GET", f"{URL}/{CHECK}", None),
        ("POST", f"{URL}/{CHECK}/continue", None),
        ("POST", f"{URL}/{CHECK}/stop", None),
        ("DELETE", f"{URL}/{CHECK}", None),
    ],
)
def test_checks_are_private(anon_client, client, api, method, path, body):
    guides, checks, jobs = api
    guides.get_document.return_value = None
    checks.get_check.return_value = None
    checks.delete_check.return_value = False
    assert client.request(method, path, json=body).status_code == 404
    assert jobs == []

    from app.core.security import get_current_user
    from app.main import app

    del app.dependency_overrides[get_current_user]
    assert anon_client.request(method, path, json=body).status_code in (401, 403)


def test_check_against_a_release_note(client, api):
    _, checks, jobs = api
    res = client.post(URL, json={"title": " v2.0 ", "text": " Retries are gone. "})
    assert res.status_code == 202 and res.json()["id"] == CHECK
    checks.create_check.assert_called_once_with(
        DOC, USER, 2, "v2.0", "text", "Retries are gone."
    )
    assert jobs == [(CHECK, DOC, USER, "router")]


def test_check_against_the_documents_own_new_version(client, api):
    guides, checks, _ = api
    guides.load_passages.return_value = {
        1: [Passage("Retried 3 times by default.")],
        2: [Passage("Retried 5 times by default.")],
    }
    assert client.post(URL, json={}).status_code == 202
    title, source, text = checks.create_check.call_args.args[3:]
    assert (title, source) == ("Changes in version 2", "version")
    assert "Retried 5 times" in text


@pytest.mark.parametrize(
    ("saved", "message"),
    [
        ({2: [Passage("a")]}, "no older version"),
        ({1: [Passage("a")], 2: [Passage("a")]}, "Nothing changed"),
        ({1: [Passage("a")], 2: [Passage("b" * 20_001)]}, "Too much"),
    ],
)
def test_own_version_without_a_usable_change(client, api, saved, message):
    guides, _, jobs = api
    guides.load_passages.return_value = saved
    res = client.post(URL, json={})
    assert res.status_code == 409 and message in res.json()["detail"]
    assert jobs == []


@pytest.mark.parametrize(
    ("document", "message"),
    [
        ({"statements_status": "working"}, "Still reading"),
        ({"statements_followed": 1}, "Find or update"),
        ({"statements_followed": None}, "Find or update"),
    ],
)
def test_statements_must_be_ready_first(client, api, document, message):
    guides, _, jobs = api
    guides.get_document.return_value.update(document)
    res = client.post(URL, json={"text": "New"})
    assert res.status_code == 409 and message in res.json()["detail"]
    assert jobs == []


def test_check_refused_for_bad_input_limits_and_double_clicks(client, api):
    guides, checks, jobs = api
    status = lambda body: client.post(URL, json=body).status_code  # noqa: E731
    assert status({"text": "  "}) == 400
    assert status({"text": "x" * 20_001}) == 422
    assert status({"text": "New", "title": "x" * 61}) == 422

    checks.list_checks.return_value = [{"status": "working"}]
    assert status({"text": "New"}) == 409
    checks.list_checks.return_value = [{"status": "ready"}] * 20
    assert status({"text": "New"}) == 409
    checks.list_checks.return_value = []
    checks.create_check.side_effect = CheckRunning
    assert status({"text": "New"}) == 409
    checks.create_check.side_effect = None
    guides.list_statements.return_value = [statement("gone", 1, 1)]
    assert status({"text": "New"}) == 409
    assert jobs == []


# ---------- false alarms ----------

ALARM = "66666666-6666-6666-6666-666666666666"
FINE = "77777777-7777-7777-7777-777777777777"
OPINION = f"{URL}/{CHECK}/alarms/{ALARM}"


@pytest.fixture
def judged(api, monkeypatch):
    """(check store, fixes of the check, checks that were counted again)"""
    _, checks, _ = api
    fixes, counted = [], []
    checks.get_check.return_value = {"status": "ready"}
    checks.list_results.return_value = [
        {"statement_id": ALARM, "verdict": "wrong"},
        {"statement_id": FINE, "verdict": "true"},
    ]

    async def count(*args):
        counted.append(args)

    monkeypatch.setattr(routes.fix_store, "list_for_check", lambda *_: fixes)
    monkeypatch.setattr(routes, "count_again", count)
    return checks, fixes, counted


@pytest.mark.parametrize("dismissed", [True, False])
def test_the_user_can_dismiss_an_alarm_and_take_it_back(client, judged, dismissed):
    checks, _, counted = judged
    res = client.put(OPINION, json={"dismissed": dismissed})
    assert res.status_code == 204
    checks.dismiss.assert_called_once_with(CHECK, USER, ALARM, dismissed)
    assert counted == [(CHECK, USER)]


def test_only_alarms_of_an_own_finished_check_can_be_dismissed(client, judged):
    checks, _, _ = judged
    body = {"dismissed": True}
    other = f"{URL}/{CHECK}/alarms/{FINE}"
    assert client.put(other, json=body).status_code == 404
    checks.get_check.return_value = {"status": "working"}
    assert client.put(OPINION, json=body).status_code == 409
    checks.get_check.return_value = None
    assert client.put(OPINION, json=body).status_code == 404
    checks.dismiss.assert_not_called()


def test_an_open_pull_request_is_closed_before_the_alarm_is_dismissed(client, judged):
    checks, fixes, _ = judged
    fix = {"statement_id": ALARM, "status": "opened", "note": None}
    fixes.append(fix)
    assert client.put(OPINION, json={"dismissed": True}).status_code == 409
    assert client.put(OPINION, json={"dismissed": False}).status_code == 204
    fix["note"] = read_back.CLOSED
    assert client.put(OPINION, json={"dismissed": True}).status_code == 204
    assert checks.dismiss.call_count == 2


def test_what_counts_as_an_alarm():
    assert is_alarm({"verdict": "unsure", "dismissed_at": None})
    assert not is_alarm({"verdict": "wrong", "dismissed_at": "2026-12-26"})
    assert not is_alarm({"verdict": "true"})


def test_continue_runs_once_and_delete_works(client, api):
    _, checks, jobs = api
    assert client.post(f"{URL}/{CHECK}/continue").status_code == 202
    checks.claim_check.return_value = False
    assert client.post(f"{URL}/{CHECK}/continue").status_code == 409
    assert jobs == [(CHECK, DOC, USER, "router")]
    assert client.delete(f"{URL}/{CHECK}").status_code == 204
    checks.delete_check.assert_called_once_with(CHECK, DOC, USER)


def test_only_a_running_check_can_be_stopped(client, api):
    _, checks, _ = api
    assert client.post(f"{URL}/{CHECK}/stop").status_code == 204
    checks.stop_check.assert_called_once_with(CHECK, USER)
    checks.stop_check.return_value = False
    assert client.post(f"{URL}/{CHECK}/stop").status_code == 409


def test_a_renamed_name_is_doubted_even_when_the_model_calls_it_fine(db, monkeypatch):
    renamed = statement("s0") | {"cited": "Pass `allow_redirects=False` to stop."}
    module.store.list_statements.return_value = [renamed, statement("s1")]
    note = "- `allow_redirects` \u2192 `follow_redirects`"
    change = {"version": 2, "source": "text", "change_text": note.lstrip("- ")}
    db.get_check.return_value = change
    judge_with(monkeypatch)
    asyncio.run(run_check(CHECK, DOC, USER, None))
    assert [r["verdict"] for r in db.saved] == ["unsure", "true"]
    assert db.saved[0]["quote"] == change["change_text"]
