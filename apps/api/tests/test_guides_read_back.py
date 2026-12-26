"""After a pull request was opened, Phantom reads it back. GitHub is played by a small
stand-in that really keeps branches and files, so mistakes can be made on purpose."""

import asyncio
import base64
import hashlib
import json
from unittest.mock import MagicMock

import httpx
import pytest

from app.routes import checks as check_routes
from app.routes import fixes as routes
from app.services.guides import (
    fix_store,
    github_api,
    github_pr,
    problems,
    read_back,
)
from app.services.guides.github_pr import PullError

USER = "11111111-1111-1111-1111-111111111111"
DOC = "33333333-3333-3333-3333-333333333333"
CHECK = "44444444-4444-4444-4444-444444444444"
FIX = "55555555-5555-5555-5555-555555555555"
URL = f"/api/documents/{DOC}/checks/{CHECK}/fixes/{FIX}"
OLD = "HTTPX follows redirects by default."
NEW = "HTTPX does not follow redirects by default."
BRANCH = f"phantom/fix-{FIX}"
PATH = "docs/my guide.md"


class GitHub:
    def __init__(self):
        self.commits = {"c0": {PATH: f"# Guide\n\n{OLD}\nMore.\n", "b.md": f"{OLD}\n"}}
        self.branches = {"main": "c0"}
        self.start, self.pull, self.down, self.requests = "c0", None, "", []

    def commit(self, branch: str, **files) -> None:
        name = f"c{len(self.commits)}"
        self.commits[name] = self.commits[self.branches[branch]] | files
        self.branches[branch] = name

    def change(self, path: str, text: str) -> None:
        """Somebody else changes the pull request."""
        self.commit(BRANCH, **{path: text})

    def reply(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path, method = request.url.path, request.method
        body = json.loads(request.content or "{}")
        path = path.removeprefix("/repos/me/docs")
        if self.down and self.down in path:
            return httpx.Response(500)
        if path == "":
            return httpx.Response(200, json={"default_branch": "main"})
        if path == "/user":
            return httpx.Response(200, json={"id": 7, "login": "me"})
        if path == "/git/ref/heads/main":
            return httpx.Response(200, json={"object": {"sha": self.branches["main"]}})
        if path == "/git/refs":
            if BRANCH in self.branches:
                return httpx.Response(422)
            self.branches[BRANCH] = self.start = body["sha"]
            return httpx.Response(201, json={})
        if path.startswith("/contents/"):
            name = path.removeprefix("/contents/")
            if method == "PUT":
                self.commit(
                    body["branch"], **{name: base64.b64decode(body["content"]).decode()}
                )
                return httpx.Response(200, json={})
            ref = request.url.params["ref"]
            text = self.commits[self.branches.get(ref, ref)][name].encode()
            return httpx.Response(
                200,
                json={
                    "encoding": "base64",
                    "content": base64.encodebytes(text).decode(),
                    "sha": hashlib.sha1(text).hexdigest(),
                },
            )
        if path == "/pulls":
            if method == "GET":
                return httpx.Response(200, json=[self.pull] if self.pull else [])
            url = "https://github.test/me/docs/pull/1"
            self.pull = {"html_url": url, "state": "open", "merged_at": None}
            return httpx.Response(201, json=self.pull)
        if path == "/pulls/1":
            sha = self.branches[BRANCH]
            more = {"head": {"sha": sha}, "base": {"ref": "main"}}
            return httpx.Response(200, json=self.pull | more)
        if path.startswith("/compare/main..."):
            before, after = self.commits[self.start], self.commits[path[16:]]
            files = [{"filename": f} for f in after if after[f] != before.get(f)]
            start = {"merge_base_commit": {"sha": self.start}, "files": files}
            return httpx.Response(200, json=start)
        raise AssertionError(path)


@pytest.fixture
def github(monkeypatch):
    hub, client = GitHub(), httpx.AsyncClient
    monkeypatch.setattr(read_back, "AGAIN_AFTER_S", 0)
    monkeypatch.setattr(github_api, "PAUSES_S", (0, 0, 0))
    monkeypatch.setattr(github_pr.settings, "GITHUB_PR_TOKEN", "secret")
    monkeypatch.setattr(github_pr.settings, "GITHUB_PR_REPOS", "me/docs")
    monkeypatch.setattr(github_pr.settings, "OWNER_EMAIL", "tester@example.com")
    monkeypatch.setattr(
        github_pr.httpx,
        "AsyncClient",
        lambda **kw: client(transport=httpx.MockTransport(hub.reply), **kw),
    )
    return hub


def open_it(path=PATH):
    return asyncio.run(github_pr.open_draft("me/docs", path, FIX, OLD, NEW, "t", "b"))


def look(url="https://github.test/me/docs/pull/1", path=PATH, repo="me/docs"):
    return asyncio.run(read_back.read_back(repo, path, url, OLD, NEW))


def test_an_untouched_pull_request_is_right_and_only_read(github):
    url = open_it()
    github.requests.clear()
    assert look(url) == read_back.ARRIVED
    assert read_back.state(look(url)) == "right"
    assert {r.method for r in github.requests} == {"GET"}


def test_a_short_problem_at_github_is_waited_out(github, monkeypatch):
    real, left = github.reply, [2]

    def shaky(request):
        if request.method == "GET" and left[0]:
            left[0] -= 1
            return httpx.Response(502)
        return real(request)

    monkeypatch.setattr(github, "reply", shaky)
    assert open_it().endswith("/pull/1") and left == [0]


def test_writing_is_never_repeated_when_it_may_have_worked(github, monkeypatch):
    real, posts = github.reply, []

    def lost(request):
        if request.method == "POST" and request.url.path.endswith("/pulls"):
            posts.append(request)
            raise httpx.ReadTimeout("lost")
        return real(request)

    monkeypatch.setattr(github, "reply", lost)
    with pytest.raises(PullError, match="could not be reached"):
        open_it()
    assert len(posts) == 1


def test_who_has_to_do_something():
    def fix(status, note=None):
        return {"status": status, "note": note}

    waits = [fix("opened", n) for n in (None, read_back.ARRIVED, "It is wrong")]
    assert all(read_back.in_review(f) and not read_back.needs_user(f) for f in waits)
    closed, merged = fix("opened", read_back.CLOSED), fix("opened", read_back.MERGED)
    assert read_back.needs_user(closed) and not read_back.in_review(closed)
    assert not read_back.needs_user(merged) and not read_back.in_review(merged)
    assert read_back.needs_user(None) and read_back.needs_user(fix("ready"))


def test_after_a_closed_pull_request_another_correction_can_be_written(monkeypatch):
    table = MagicMock()
    monkeypatch.setattr(fix_store, "_table", lambda _name: table)
    fix_store.replace(CHECK, "s", USER, OLD)
    query = table.delete.return_value.eq.return_value.eq.return_value.eq.return_value
    (condition,) = query.or_.call_args.args
    assert f'and(status.eq.opened,note.eq."{read_back.CLOSED}")' in condition
    assert "opened" not in condition.replace("status.eq.opened,note", "")


def test_later_work_on_the_main_branch_does_not_matter(github):
    open_it()
    github.commit("main", **{PATH: "All new.\n", "c.md": "x"})
    assert look() == read_back.ARRIVED


@pytest.mark.parametrize(
    "path, text, problem",
    [
        (PATH, f"# Guide\n\n{OLD}\nMore.\n", "changes nothing"),
        (PATH, "# Guide\n\nHTTPX never redirects.\nMore.\n", "not the text you"),
        (PATH, f"# Guide\n\n{NEW}\nLess.\n", "something else in the file"),
        (PATH, f"# Guide\n\n{NEW}\nMore.", "something else in the file"),
        ("other.md", "x", "other files than"),
    ],
)
def test_every_difference_is_noticed(github, path, text, problem):
    open_it()
    github.change(path, text)
    note = look()
    assert problem in note
    assert read_back.state(note) == "wrong" and read_back.trouble(note) == note


def test_a_stopped_first_try_in_another_file_is_noticed(github):
    github.branches[BRANCH] = "c0"
    github.change("b.md", f"{NEW}\n")  # the first try wrote here, then it stopped
    open_it()
    assert "b.md" in look()


def test_merged_and_closed_are_told_apart(github):
    open_it()
    github.pull |= {"state": "closed"}
    assert look() == read_back.CLOSED
    github.pull |= {"merged_at": "2026-12-24T00:00:00Z"}
    assert look() == read_back.MERGED
    assert read_back.trouble(read_back.MERGED) is None


def test_an_answer_that_is_late_is_asked_for_again(github):
    open_it()
    real, seen = github.reply, []

    def late(request):
        if "/compare/" in request.url.path and not seen:
            seen.append(1)
            start = {"merge_base_commit": {"sha": "c0"}, "files": []}
            return httpx.Response(200, json=start)
        return real(request)

    github.reply = late
    assert look() == read_back.ARRIVED and seen == [1]


@pytest.mark.parametrize("url", ["https://github.test/pull/x", "https://a.b/1"])
def test_strange_addresses_and_repositories_are_refused(github, url):
    with pytest.raises(PullError):
        look(url)
    with pytest.raises(PullError, match="GITHUB_PR_REPOS"):
        look(repo="evil/x")
    assert github.requests == []


# ---------- the web addresses ----------


@pytest.fixture
def saved(monkeypatch):
    """The fix as the database keeps it."""
    fix = {
        "id": FIX,
        "user_id": USER,
        "check_id": CHECK,
        "status": "ready",
        "old_text": OLD,
        "new_text": NEW,
        "test_outcome": "passed",
        "note": None,
        "pr_url": None,
    }

    def move(_id, _user, allowed, **fields):
        if fix["status"] != allowed:
            return False
        fix.update(fields)
        return True

    checks, fixes = MagicMock(), MagicMock()
    checks.get_check.return_value = {"status": "ready"}
    fixes.get.side_effect = lambda *_: dict(fix)
    fixes.move.side_effect = move
    monkeypatch.setattr(check_routes, "check_store", checks)
    monkeypatch.setattr(routes, "fix_store", fixes)
    return fix


APPROVE = {"repo": "me/docs", "path": PATH, "new_text": NEW}


def test_approving_also_reads_back(client, github, saved):
    answer = client.post(f"{URL}/approve", json=APPROVE).json()
    assert answer == {"pr_url": saved["pr_url"], "arrived": "right"}
    assert saved["status"] == "opened" and saved["note"] == read_back.ARRIVED


def test_the_address_is_kept_when_reading_back_fails(client, github, saved):
    github.down = "/compare/"
    answer = client.post(f"{URL}/approve", json=APPROVE)
    assert answer.status_code == 200 and answer.json()["arrived"] == "unread"
    assert saved["pr_url"] and saved["note"] == read_back.UNREAD
    # Later it works.
    github.down = ""
    assert client.post(f"{URL}/read-back").json()["arrived"] == "right"


def test_a_later_look_warns_and_a_failed_one_changes_nothing(client, github, saved):
    assert client.post(f"{URL}/read-back").status_code == 409  # not opened yet
    client.post(f"{URL}/approve", json=APPROVE)
    github.change(PATH, "Something else.\n")
    assert client.post(f"{URL}/read-back").json()["arrived"] == "wrong"
    kept = saved["note"]
    github.down = "/pulls/1"
    assert client.post(f"{URL}/read-back").status_code == 502
    assert saved["note"] == kept


def test_only_the_owner_may_read_back(client, github, saved, monkeypatch):
    client.post(f"{URL}/approve", json=APPROVE)
    github.requests.clear()
    monkeypatch.setattr(github_pr.settings, "OWNER_EMAIL", "someone@else.com")
    assert client.post(f"{URL}/read-back").status_code == 403
    assert github.requests == []


def test_other_programs_only_see_a_warning_when_there_is_one():
    fix = {
        "status": "opened",
        "new_text": NEW,
        "pr_url": "u",
        "note": read_back.ARRIVED,
    }
    assert problems._fix(fix)["warning"] is None
    assert problems._fix(fix | {"note": "It changes nothing"})["warning"]
