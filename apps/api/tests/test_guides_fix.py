import asyncio
import base64
import json
import re
from unittest.mock import MagicMock

import httpx
import pytest

from app.routes import checks as check_routes
from app.routes import fixes as routes
from app.services.guides import check_store, github_pr
from app.services.guides import fix as module
from app.services.guides.compare import Passage
from app.services.guides.fix import FixError, parse_fix, write_fix
from app.services.guides.github_pr import PullError, replace_once
from app.services.guides.place import AROUND_CHARS, MAX_TEXT_CHARS, Place, find_place
from app.services.guides.second_look import needs_rewrite
from app.services.llm.factory import get_router

USER = "11111111-1111-1111-1111-111111111111"
DOC = "33333333-3333-3333-3333-333333333333"
CHECK = "44444444-4444-4444-4444-444444444444"
FIX = "55555555-5555-5555-5555-555555555555"
STMT = "66666666-6666-6666-6666-666666666666"
URL = f"/api/documents/{DOC}/checks/{CHECK}/fixes"
OLD = "HTTPX follows redirects by default."
NEW = "HTTPX does not follow redirects by default."


FOUND = {"verdict": "wrong", "quote": "Off now.", "reason": None}


def reply(new):
    return json.dumps({"new_text": new})


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "{}",
        '{"new_text": 5}',
        reply("  "),
        reply(OLD),
        reply(None),
        reply("x" * 400),
        reply("Fine.\n\nAlso more."),
        reply("See http://bad.example"),
    ],
)
def test_bad_model_sentences_are_refused(raw):
    with pytest.raises(FixError):
        parse_fix(raw, OLD)


def scripted(*replies):
    left = list(replies)

    async def ask(_messages):
        return left.pop(0)

    return ask


@pytest.mark.parametrize(
    ("second", "warning"),
    [
        ('{"why": "Fits.", "answer": "right"}', None),
        ('{"why": "Not mentioned.", "answer": "unsure"}', module.UNSURE),
        ("It looks fine.", module.UNSURE),
    ],
)
def test_a_new_text_gets_a_second_look(second, warning):
    ask = scripted(reply(NEW), second)
    found = asyncio.run(write_fix(ask, Place(OLD), OLD, "c", FOUND, "Off now."))
    assert found == (NEW, warning)


@pytest.mark.parametrize(
    ("old", "new", "lost"),
    [
        ("a\nb\n~~~~", "A\nb", True),  # the last line is gone, the one above is not
        (">>> x\n[1, [2]]", ">>> y\n[1, [2]", True),
        ("```\na\n```", "```\nb", True),
        ("Reads files.\n(`a`, `b`)", "Files need `Auth()` now.", False),
        ("One. Two.", "One.", False),
        ("a :)\nb", "c :)\nd", False),  # never closed, so nothing was lost
    ],
)
def test_a_lost_end_is_noticed(old, new, lost):
    assert module.lost_end(old, new) is lost


def test_a_lost_end_is_shown_as_a_warning():
    ask = scripted(reply("Call it."), '{"why": "Fits.", "answer": "right"}')
    place = Place("Call it.\nDone.")
    found = asyncio.run(write_fix(ask, place, "Call it.", "c", FOUND, "Off now."))
    assert found == ("Call it.", module.LOST_END)


def test_a_new_text_that_is_still_wrong_is_never_shown():
    ask = scripted(reply(NEW), '{"why": "x", "answer": "wrong"}')
    with pytest.raises(FixError, match="still wrong"):
        asyncio.run(write_fix(ask, Place(OLD), OLD, "c", FOUND, "Off now."))


def test_line_breaks_inside_the_answer_are_fine():
    assert parse_fix('{"new_text": "one\ntwo"}', OLD) == "one\ntwo"


PARAGRAPH = f"{OLD}\n(Up to 20 times.)"
GUIDE = [
    Passage("# Redirects"),
    Passage("a"),
    Passage("b"),
    Passage("c"),
    Passage(PARAGRAPH),
    Passage("- next"),
]


def test_the_whole_passage_is_corrected_and_its_neighbours_are_shown():
    place = find_place("HTTPX follows redirects\nby default.", GUIDE)
    assert place == Place(PARAGRAPH, "# Redirects\n\na\n\nb\n\nc", "- next")


def test_without_one_clear_place_only_the_quoted_words_are_replaced():
    assert find_place(OLD, []) == Place(OLD)
    assert find_place(OLD, [Passage(OLD), Passage(PARAGRAPH)]) == Place(OLD)
    assert find_place(" ", GUIDE) == Place(" ")


def test_a_very_long_passage_is_not_rewritten():
    long = "x " * MAX_TEXT_CHARS
    place = find_place(OLD, [Passage(f"{long}{OLD} {long}")])
    assert place.text == OLD
    assert place.before.startswith("...") and place.after.endswith("...")
    assert max(len(place.before), len(place.after)) == AROUND_CHARS + 3


def test_the_model_sees_the_place_and_the_checked_words():
    asked = []

    async def model(messages):
        asked.append(messages[1]["content"])
        return reply("New.") if len(asked) == 1 else "ok"

    place = Place(PARAGRAPH, "# Redirects", "- next")
    asyncio.run(write_fix(model, place, OLD, "c", FOUND, "Off now."))
    for part in (PARAGRAPH, "# Redirects", "- next", f"CHECKED:\n{OLD}", "Off now."):
        assert part in asked[0]


def test_removing_the_text_is_left_to_the_user():
    with pytest.raises(FixError, match="decide yourself"):
        parse_fix(reply(""), OLD)


def test_code_with_empty_lines_may_keep_them():
    code = "```\na = 1\n\nb = 2\n```"
    assert parse_fix(reply(code.replace("2", "3")), code).count("\n\n") == 1


def test_only_the_one_sentence_changes_even_over_line_breaks():
    text = "# T\n\nBy the way, HTTPX follows\nredirects by default. More.\n"
    assert replace_once(text, OLD, NEW) == f"# T\n\nBy the way, {NEW} More.\n"
    for bad in ("nothing here", f"{OLD} {OLD}"):
        with pytest.raises(PullError):
            replace_once(bad, OLD, NEW)


# ---------- the background job ----------


@pytest.fixture
def job(monkeypatch):
    fixes, checks, releases = MagicMock(), MagicMock(), MagicMock()
    store = MagicMock()
    store.load_passages.return_value = {3: GUIDE}
    fixes.get.return_value = {
        "id": FIX,
        "check_id": CHECK,
        "statement_id": STMT,
        "user_id": USER,
        "old_text": OLD,
    }
    checks.get_check.return_value = {"change_text": "Off now.", "version": 3}
    claim = {"content": "Follows redirects.", "cited": OLD}
    checks.list_results.return_value = [
        {
            "statement_id": STMT,
            "verdict": "wrong",
            "quote": "Off now.",
            "statements": claim,
        }
    ]
    releases.get_run.return_value = {"id": "r", "package": "httpx"}
    releases.list_tests.return_value = [
        {
            "statement_id": STMT,
            "outcome": "changed",
            "last_true": "1",
            "first_wrong": "2",
        }
    ]
    monkeypatch.setattr(module, "fix_store", fixes)
    monkeypatch.setattr(module, "store", store)
    monkeypatch.setattr(module, "check_store", checks)
    monkeypatch.setattr(module, "release_store", releases)
    monkeypatch.setattr(module, "available", lambda: True)
    monkeypatch.setattr(module, "find_section", lambda *_: None)

    async def write(*_):
        return NEW, None

    async def test_code(*_):
        return "code"

    monkeypatch.setattr(module, "write_fix", write)
    monkeypatch.setattr(module, "write_test", test_code)
    return fixes, releases


@pytest.mark.parametrize(
    ("outcome", "expected"), [("changed", "passed"), ("still_true", "failed")]
)
def test_the_new_sentence_is_run_on_both_releases(job, monkeypatch, outcome, expected):
    fixes, _ = job
    sent = []

    async def github(payload, _alive):
        sent.append(payload)
        return {"tests": {"fix": {"outcome": outcome}}}

    monkeypatch.setattr(module, "run_on_github", github)
    asyncio.run(module.run_fix(FIX, DOC, USER, None))
    assert sent[0]["old"] == "1" and sent[0]["new"] == "2"
    fixes.update.assert_called_with(
        FIX, status="ready", test_outcome=expected, note=None
    )


def test_a_run_that_never_started_says_nothing_about_the_sentence(job, monkeypatch):
    """It was shown as "a release test could not confirm the new sentence"."""
    fixes, _ = job

    async def github(_payload, _alive):
        return {"error": "The package could not be installed"}

    monkeypatch.setattr(module, "run_on_github", github)
    asyncio.run(module.run_fix(FIX, DOC, USER, None))
    assert fixes.update.call_args.kwargs["test_outcome"] == "none"


def correct(monkeypatch, edits, rewrite):
    """The outcome of both ways. A result that is an error is raised."""
    tried = []

    def way(name, result):
        async def write(*_):
            tried.append(name)
            if isinstance(result, Exception):
                raise result
            return result

        return write

    monkeypatch.setattr(module, "write_edits", way("edits", edits))
    monkeypatch.setattr(module, "write_fix", way("rewrite", rewrite))
    asked = (Place(EXAMPLE), OLD, "c", FOUND, "Off now.")
    try:
        return asyncio.run(module.correct(None, "section", *asked)), tried
    except FixError as exc:
        return exc, tried


def test_small_edits_are_the_second_try(monkeypatch):
    edited = (Place(OLD), NEW, None)
    both = ["rewrite", "edits"]
    found = correct(monkeypatch, None, (BETTER, None))
    assert found == ((Place(EXAMPLE), BETTER, None), ["rewrite"])
    assert correct(monkeypatch, edited, FixError("b")) == (edited, both)
    found, tried = correct(monkeypatch, FixError("a"), FixError("b"))
    assert str(found) == "b" and tried == both
    right = module.StillRight()  # then a second try would only invent something
    assert correct(monkeypatch, None, right) == (right, ["rewrite"])


def test_a_refused_example_can_come_from_both_ways(monkeypatch):
    refused = module.Refused(BETTER)
    assert correct(monkeypatch, FixError("a"), refused)[0] is refused
    refused = module.Refused(BETTER, Place(EXAMPLE))
    assert correct(monkeypatch, refused, FixError("b"))[0] is refused


def test_the_old_and_new_passage_are_saved_together(job):
    fixes, releases = job
    releases.get_run.return_value = None
    asyncio.run(module.run_fix(FIX, DOC, USER, None))
    fixes.update.assert_any_call(FIX, old_text=PARAGRAPH, new_text=NEW)


def test_without_a_confirmed_alarm_or_after_a_failed_test_it_is_marked_untested(
    job, monkeypatch
):
    fixes, releases = job

    async def broken(*_):
        raise RuntimeError("busy")

    monkeypatch.setattr(module, "run_on_github", broken)
    asyncio.run(module.run_fix(FIX, DOC, USER, None))
    assert fixes.update.call_args.kwargs["test_outcome"] == "none"
    releases.get_run.return_value = None
    asyncio.run(module.run_fix(FIX, DOC, USER, None))
    assert fixes.update.call_args.kwargs["test_outcome"] == "none"

    async def refused(*_):
        raise FixError("no good")

    monkeypatch.setattr(module, "write_fix", refused)
    asyncio.run(module.run_fix(FIX, DOC, USER, None))
    fixes.update.assert_called_with(FIX, status="failed", note="no good")


EXAMPLE = "```pycon\n>>> get(url, allow=False)\n301\n```"
BETTER = "```pycon\n>>> get(url)\n301\n```"
OLD_FAILS = {
    "outcome": "inconclusive",
    "why": "in 1: old_behaviour NameError: x; new_behaviour True | in 2: old_behaviour "
    "False; new_behaviour True",
}


@pytest.mark.parametrize(
    ("old", "new", "result", "shown"),
    [
        (EXAMPLE, BETTER, {"outcome": "changed"}, True),
        (EXAMPLE, BETTER, {"outcome": "still_true"}, False),
        (EXAMPLE, BETTER, OLD_FAILS, False),
        (EXAMPLE, BETTER, None, False),  # the test could not run
        (EXAMPLE, "It no longer works.", {"outcome": "changed"}, False),
        (EXAMPLE, "```pycon\n>>> get(url)\n```", {"outcome": "changed"}, False),
        (EXAMPLE, BETTER.removesuffix("\n```"), {"outcome": "changed"}, False),
        (OLD, NEW, {"outcome": "changed"}, False),
    ],
)
def test_a_refused_example_is_shown_only_if_a_test_got_its_results(
    job, monkeypatch, old, new, result, shown
):
    fixes, _ = job
    monkeypatch.setattr(module, "find_place", lambda *_: Place(old))
    asked = []

    async def write(*_):
        raise module.Refused(new)

    async def ask(_router, messages, *_):
        asked.append(messages)
        return "```python\nfrom web import get\n```"

    async def github(*_):
        assert not fixes.update.call_args  # nothing is shown before it is proven
        if not result:
            raise RuntimeError("busy")
        return {"tests": {"fix": result}}

    monkeypatch.setattr(module, "write_fix", write)
    monkeypatch.setattr(module, "ask", ask)
    monkeypatch.setattr(module, "run_on_github", github)
    asyncio.run(module.run_fix(FIX, DOC, USER, None))
    last = fixes.update.call_args.kwargs
    if shown:
        fixes.update.assert_any_call(FIX, old_text=old, new_text=new)
        assert last == {
            "status": "ready",
            "test_outcome": "passed",
            "note": module.DOUBTED,
        }
    else:
        fixes.update.assert_called_once()
        assert last["status"] == "failed" and "second look" in last["note"]
    # Whoever prepares the test must not know the new text.
    assert not any("get(url)" in str(m) for m in asked)
    assert len(asked) == (
        2
        if result == OLD_FAILS
        else 1
        if "get(url)\n301" in new and new.endswith("```")
        else 0
    )


@pytest.mark.parametrize(
    ("status", "tested", "note", "expected"),
    [
        ("ready", "passed", None, False),
        ("ready", "none", None, False),
        ("ready", "passed", module.DOUBTED, False),
        ("ready", "failed", None, True),
        ("ready", "none", f"GitHub refused. {module.UNSURE}", True),
        ("failed", None, "The model did not change the sentence", True),
        ("failed", None, "Stopped early. Try again", False),
        ("failed", None, str(module.StillRight()), False),
        ("opened", "failed", None, False),
        ("writing", None, None, False),
    ],
)
def test_what_a_person_should_write_is_said_clearly(status, tested, note, expected):
    fix = {"status": status, "test_outcome": tested, "note": note}
    assert needs_rewrite(fix) is expected


@pytest.mark.parametrize(
    ("cited", "ran", "expected", "runs"),
    [
        (OLD, ["changed", "changed"], "passed", 2),  # the example, then the sentence
        (OLD, ["changed", "still_true"], "failed", 2),
        (OLD, ["still_true"], "failed", 1),  # a wrong example is enough
        (">>> get(url, allow=False) 301", ["changed"], "passed", 1),
    ],
)
def test_every_example_that_a_correction_changes_is_run(
    monkeypatch, cited, ran, expected, runs
):
    place = Place(
        f"{OLD}\n\n{EXAMPLE}", parts=((Place(OLD), NEW), (Place(EXAMPLE), BETTER))
    )
    sent = []

    async def ask(*_):
        return "```python\nfrom web import get\n```"

    async def write(*_):
        return "code"

    async def github(payload, _alive):
        sent.append(payload["tests"]["fix"])
        return {"tests": {"fix": {"outcome": ran[len(sent) - 1]}}}

    monkeypatch.setattr(module, "ask", ask)
    monkeypatch.setattr(module, "write_test", write)
    monkeypatch.setattr(module, "run_on_github", github)
    fix = {"id": FIX, "user_id": USER, "new_text": f"{NEW}\n\n{BETTER}"}
    monkeypatch.setattr(module, "fix_store", MagicMock())
    claim = {"content": "c", "cited": cited}
    found = module.test_fix(fix, place, claim, "x", "httpx", ("1", "2"), None)
    assert asyncio.run(found) == expected
    assert len(sent) == runs and "get(url)" in sent[0]


def test_a_javascript_example_is_not_run_as_python():
    assert module.can_run("httpx", EXAMPLE, BETTER)
    assert not module.can_run("npm:express", EXAMPLE, BETTER)


# ---------- opening the pull request ----------


@pytest.fixture
def github(monkeypatch):
    state = {"requests": [], "pulls": [], "text": f"Intro. {OLD}\n", "sha": "a"}

    def reply_to(request):
        state["requests"].append(request)
        path, method = request.url.path, request.method
        if path.endswith("/pulls") and method == "GET":
            return httpx.Response(200, json=state["pulls"])
        if path == "/repos/me/docs":
            return httpx.Response(200, json={"default_branch": "main"})
        if path == "/user":
            return httpx.Response(200, json={"id": 7, "login": "me"})
        if "/contents/" in path and method == "GET":
            data = base64.b64encode(state["text"].encode()).decode()
            return httpx.Response(
                200, json={"encoding": "base64", "content": data, "sha": state["sha"]}
            )
        if path.endswith("/git/ref/heads/main"):
            return httpx.Response(200, json={"object": {"sha": "base"}})
        if path.endswith("/pulls"):
            return httpx.Response(201, json={"html_url": "https://github.test/pr/1"})
        return httpx.Response(201, json={})

    client = httpx.AsyncClient
    monkeypatch.setattr(github_pr.settings, "GITHUB_PR_TOKEN", "secret")
    monkeypatch.setattr(github_pr.settings, "GITHUB_PR_REPOS", "me/docs")
    monkeypatch.setattr(
        github_pr.httpx,
        "AsyncClient",
        lambda **kw: client(transport=httpx.MockTransport(reply_to), **kw),
    )
    return state


def open_it():
    return asyncio.run(
        github_pr.open_draft("me/docs", "a/guide.md", FIX, OLD, NEW, "t", "b")
    )


def test_one_draft_pull_request_on_its_own_branch(github):
    assert open_it() == "https://github.test/pr/1"
    requests = github["requests"]
    put = next(r for r in requests if r.method == "PUT")
    body = json.loads(put.content)
    assert body["branch"] == f"phantom/fix-{FIX}" != "main"
    assert base64.b64decode(body["content"]).decode() == f"Intro. {NEW}\n"
    private = {"name": "me", "email": "7+me@users.noreply.github.com"}
    assert body["author"] == body["committer"] == private
    assert json.loads(requests[-1].content)["draft"] is True
    assert not any("merge" in r.url.path for r in requests)


def test_repeating_it_reuses_the_existing_pull_request(github):
    github["pulls"] = [{"html_url": "https://github.test/pr/9"}]
    assert open_it() == "https://github.test/pr/9"
    assert [r.method for r in github["requests"]] == ["GET"]


def test_wrong_repository_or_text_publishes_nothing(github):
    with pytest.raises(PullError, match="GITHUB_PR_REPOS"):
        asyncio.run(github_pr.open_draft("evil/x", "g.md", FIX, OLD, NEW, "t", "b"))
    assert github["requests"] == []
    github["text"] = "Something else."
    with pytest.raises(PullError, match="not found"):
        open_it()
    assert all(r.method == "GET" for r in github["requests"])


# ---------- the web addresses ----------


@pytest.fixture
def api(monkeypatch):
    from app.main import app

    checks, fixes, opened, jobs = MagicMock(), MagicMock(), [], []
    checks.get_check.return_value = {"status": "ready"}
    checks.list_results.return_value = [
        {"statement_id": STMT, "verdict": "wrong", "statements": {"cited": OLD}}
    ]
    checks.is_alarm = check_store.is_alarm
    fixes.replace.return_value = {"id": FIX}
    fixes.get.return_value = {
        "check_id": CHECK,
        "status": "ready",
        "old_text": OLD,
        "new_text": NEW,
        "test_outcome": "passed",
        "note": None,
    }

    async def run(*args):
        jobs.append(args)

    async def draft(*args):
        opened.append(args)
        return "https://github.test/pr/1"

    monkeypatch.setattr(check_routes, "check_store", checks)
    monkeypatch.setattr(routes, "check_store", checks)
    monkeypatch.setattr(routes, "fix_store", fixes)
    monkeypatch.setattr(routes, "run_fix", run)
    monkeypatch.setattr(github_pr, "open_draft", draft)
    monkeypatch.setattr(github_pr.settings, "OWNER_EMAIL", "tester@example.com")
    monkeypatch.setattr(github_pr.settings, "GITHUB_PR_TOKEN", "secret")
    monkeypatch.setattr(github_pr.settings, "GITHUB_PR_REPOS", "me/docs")
    app.dependency_overrides[get_router] = lambda: "router"
    yield checks, fixes, opened, jobs
    app.dependency_overrides.clear()


APPROVE = {"repo": "me/docs", "path": "g.md", "new_text": NEW}


def test_suggest_only_for_an_alarm(client, api):
    checks, fixes, _, jobs = api
    assert client.post(URL, json={"statement_id": STMT}).status_code == 202
    fixes.replace.assert_called_once_with(CHECK, STMT, USER, OLD)
    assert len(jobs) == 1
    assert client.post(URL, json={"statement_id": DOC}).status_code == 404
    [alarm] = checks.list_results.return_value
    alarm["dismissed_at"] = "2026-12-26"
    assert client.post(URL, json={"statement_id": STMT}).status_code == 404
    alarm["dismissed_at"] = None
    fixes.replace.return_value = None
    assert client.post(URL, json={"statement_id": STMT}).status_code == 409


def test_approval_publishes_once_and_only_what_was_shown(client, api):
    _, fixes, opened, _ = api
    url = f"{URL}/{FIX}/approve"
    assert client.post(url, json=APPROVE).json()["pr_url"].endswith("/pr/1")
    assert len(opened) == 1 and "can miss mistakes" in opened[0][-1]
    assert "Only a draft" not in opened[0][-1]
    fixes.move.return_value = False
    assert client.post(url, json=APPROVE).status_code == 409
    assert client.post(url, json=APPROVE | {"new_text": "other"}).status_code == 409
    assert client.post(url, json=APPROVE | {"repo": "evil/x"}).status_code == 403
    fixes.get.return_value = {"check_id": CHECK, "status": "opened", "pr_url": "u"}
    assert client.post(url, json=APPROVE).json() == {"pr_url": "u"}
    assert len(opened) == 1


@pytest.mark.parametrize("owner", ["", "someone@else.com"])
def test_only_the_owner_can_use_the_owners_token(client, api, monkeypatch, owner):
    _, fixes, opened, _ = api
    assert check_routes._pull_repos({"email": "tester@example.com"}) == ["me/docs"]
    monkeypatch.setattr(github_pr.settings, "OWNER_EMAIL", owner)
    res = client.post(f"{URL}/{FIX}/approve", json=APPROVE)
    assert res.status_code == 403 and opened == []
    fixes.move.assert_not_called()
    assert check_routes._pull_repos({"email": "tester@example.com"}) == []


@pytest.mark.parametrize(
    "bad", [{"repo": "me"}, {"path": "../x"}, {"path": "/x"}, {"path": "a?b"}]
)
def test_strange_repository_and_path_are_refused(client, api, bad):
    res = client.post(f"{URL}/{FIX}/approve", json=APPROVE | bad)
    assert res.status_code == 422 and api[2] == []


def test_a_github_problem_keeps_the_fix_approvable(client, api, monkeypatch):
    _, fixes, _, _ = api

    async def fail(*_):
        raise PullError("refused")

    monkeypatch.setattr(github_pr, "open_draft", fail)
    res = client.post(f"{URL}/{FIX}/approve", json=APPROVE)
    assert res.status_code == 502 and res.json()["detail"] == "refused"
    fixes.move.assert_called_with(FIX, USER, "opening", status="ready", note="refused")
    fixes.get.return_value |= {"note": module.UNSURE}
    client.post(f"{URL}/{FIX}/approve", json=APPROVE)
    assert module.UNSURE in fixes.move.call_args.kwargs["note"]


def test_other_users_and_missing_logins_get_nothing(anon_client, client, api):
    checks, _, opened, jobs = api
    checks.get_check.return_value = None
    for path, body in (
        (URL, {"statement_id": STMT}),
        (f"{URL}/{FIX}/approve", APPROVE),
        (f"{URL}/{FIX}/reject", None),
    ):
        assert client.post(path, json=body).status_code == 404
    from app.core.security import get_current_user
    from app.main import app

    del app.dependency_overrides[get_current_user]
    assert anon_client.post(URL, json={}).status_code in (401, 403)
    assert opened == [] and jobs == []


def test_reject(client, api):
    _, fixes, _, _ = api
    assert client.post(f"{URL}/{FIX}/reject").status_code == 204
    fixes.move.return_value = False
    assert client.post(f"{URL}/{FIX}/reject").status_code == 409


def test_a_fix_whose_job_died_is_shown_as_failed(monkeypatch):
    from app.services.guides import fix_store

    rows = [
        {"id": "dead", "status": "writing", "started_at": "2026-01-01T00:00:00+00:00"},
        {"id": "alive", "status": "writing", "started_at": "2999-01-01T00:00:00+00:00"},
        {"id": "done", "status": "ready", "started_at": "2026-01-01T00:00:00+00:00"},
    ]
    table = MagicMock()
    table.select.return_value.eq.return_value.eq.return_value.execute.return_value = (
        MagicMock(data=rows)
    )
    monkeypatch.setattr(fix_store, "_table", lambda _name: table)
    shown = {r["id"]: r["status"] for r in fix_store.list_for_check("c", USER)}
    assert shown == {"dead": "failed", "alive": "writing", "done": "ready"}


def test_the_proof_is_read_even_at_the_end_of_a_long_change():
    from app.services.guides.judge import around

    long = "x " * 9000 + "Redirects are\noff now." + " y" * 200
    part = around(long, "redirects are off now.")
    assert "off now." in part and len(part) == 6000
    assert around(long, None) == around(long, "not there") == long[:6000]
    assert around("short", "x") == "short"


def test_guide_text_cannot_notify_people_from_the_pull_request(client, api):
    _, fixes, opened, _ = api
    text = "Ask @someone ``` and #12."
    fixes.get.return_value |= {"new_text": text}
    res = client.post(f"{URL}/{FIX}/approve", json=APPROVE | {"new_text": text})
    assert res.status_code == 200
    assert f"````text\n{text}\n````" in opened[0][-1]


def test_the_pull_request_says_when_the_text_is_only_a_draft(client, api):
    _, fixes, opened, _ = api
    fixes.get.return_value |= {"test_outcome": "failed"}
    assert client.post(f"{URL}/{FIX}/approve", json=APPROVE).status_code == 200
    assert "Only a draft" in opened[0][-1]


def test_only_an_unproven_alarm_may_be_called_still_right():
    asked = []

    async def ask(messages):
        asked.append(messages[0]["content"])
        return reply(None)

    for verdict in ("wrong", "unsure"):
        with pytest.raises(FixError, match="still right"):
            asyncio.run(
                write_fix(ask, Place(OLD), OLD, "c", FOUND | {"verdict": verdict}, "x")
            )
    assert "null" not in asked[0] and "null" in asked[1]


@pytest.mark.parametrize(
    "text", ["defaults to 100", "defaults to 10.5", "adefaults to 10"]
)
def test_a_part_of_a_number_or_word_is_not_replaced(text):
    with pytest.raises(PullError, match="not found"):
        github_pr.replace_once(f"It {text}.", "defaults to 10", "defaults to 30")
    whole = github_pr.replace_once(
        f"It {text}. It defaults\nto 10.", "defaults to 10", "defaults to 30"
    )
    assert whole == f"It {text}. It defaults\nto 30."


def test_what_the_correction_did_not_change_keeps_its_lines():
    text = "Use\n  `a` for\nthis.\n- one\n- two\n\n\n- three\n"
    old = "Use `a` for this.\n\n- one\n- two\n- three"
    new = "Use `b` for this.\n\n- one\n- three"
    changed = github_pr.replace_once(text, old, new)
    assert changed == "Use `b` for\nthis.\n- one\n- three\n"
    code = "x = get()\ny = 1\n"  # new spaces count when they are the change
    assert github_pr.replace_once(code, code, "with x:\n    y = 1\n") == (
        "with x:\n    y = 1\n"
    )


def test_new_lines_end_like_the_others_in_the_file():
    text = "# Guide\r\n\r\nOne\r\ntwo.\r\nEnd\r\n"
    changed = github_pr.replace_once(text, "One\ntwo.", "Three\nfour.")
    assert changed == "# Guide\r\n\r\nThree\r\nfour.\r\nEnd\r\n"


def test_signs_around_a_sentence_do_not_matter():
    assert github_pr.replace_once("a **x** b", "**x**", "**y**") == "a **y** b"
    assert github_pr.replace_once("(`x=1`), 2", "x=1", "x=2") == "(`x=2`), 2"


def test_file_names_with_spaces_and_signs_are_reached(github):
    path = "docs/Déjà vu (1) + C# 50%.md"
    assert re.fullmatch(routes.PATH, path)
    asyncio.run(github_pr.open_draft("me/docs", path, FIX, OLD, NEW, "t", "b"))
    asked = [r.url for r in github["requests"] if "/contents/" in r.url.path]
    assert len(asked) == 3
    assert {u.path for u in asked} == {f"/repos/me/docs/contents/{path}"}


def test_checks_and_tests_whose_server_died_can_be_continued(monkeypatch):
    from app.services.guides import check_store, release_store, store

    def one(module, get, **row):
        table = MagicMock()
        query = table.select.return_value
        query.eq.return_value = query
        query.execute.return_value.data = [row]
        monkeypatch.setattr(module, "_table", lambda _name: table)
        return get()

    dead, alive = "2026-01-01T00:00:00+00:00", "2999-01-01T00:00:00+00:00"
    for started, status in ((dead, "failed"), (alive, "working")):
        row = {"status": "working", "note": None, "started_at": started}
        check = one(check_store, lambda: check_store.get_check("c", DOC, USER), **row)
        run = one(release_store, lambda: release_store.get_run("c", USER), **row)
        assert check["status"] == run["status"] == status
        assert "started_at" not in check
        row = {f"statements_{k}": v for k, v in row.items()}
        guide = one(store, lambda: store.get_document(DOC, USER), **row)
        assert guide["statements_status"] == status
