"""Night work: nothing is lost and nothing is done twice, whatever goes wrong."""

import asyncio
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.config import settings
from app.services.guides import check_store, fix_store, night, night_store
from app.services.guides.new_releases import LookError, Release
from app.services.guides.night import NotNow, combine, in_hours, worth_fixing

WATCH = {
    "document_id": "doc",
    "user_id": "me",
    "package": "httpx",
    "last_release": "0.19.0",
    "looked_at": None,
}


@pytest.fixture
def world(monkeypatch):
    """A small in-memory copy of the database, and jobs that can be made to fail."""
    w = MagicMock()
    w.jobs, w.checks, w.runs, w.fixes, w.log = {}, {}, {}, {}, []
    w.trouble = []  # what the next pieces of model or GitHub work do: raise or stop
    w.now = 0.0

    def claim_job(_document=None):
        for job in w.jobs.values():
            due = job["status"] == "waiting" and job["run_after"] <= w.now
            dead = job["status"] == "working" and job["lease"] < w.now
            if due or dead:
                job |= {"status": "working", "worker": object(), "lease": w.now + 5}
                return dict(job)

    def update_job(job, **fields):
        row = w.jobs[job["id"]]
        if row["status"] != "working" or row["worker"] is not job["worker"]:
            raise night_store.LostJob
        row |= fields
        job |= fields

    def let_go(job, minutes=0, **fields):
        update_job(job, status="waiting", run_after=w.now + minutes, **fields)

    def add_job(watch, new, text, _releases=1, _without=0):
        w.jobs.setdefault(
            (watch["document_id"], new),
            {
                "id": (watch["document_id"], new),
                **{k: watch[k] for k in ("document_id", "user_id", "package")},
                **{"old_release": watch["last_release"], "new_release": new},
                **{"change_text": text, "check_id": f"check-{new}", "note": None},
                **{"stage": "check", "status": "waiting", "attempts": 0},
                **{"run_after": 0, "summary": None},
            },
        )

    monkeypatch.setattr(night_store, "claim_job", claim_job)
    monkeypatch.setattr(night_store, "update_job", update_job)
    monkeypatch.setattr(night_store, "let_go", let_go)
    monkeypatch.setattr(night_store, "add_job", add_job)
    monkeypatch.setattr(
        night_store,
        "finish",
        lambda job, status, **f: update_job(job, status=status, **f),
    )
    monkeypatch.setattr(night_store, "renew", lambda job: update_job(job))
    monkeypatch.setattr(night_store, "due_watches", lambda _d: [])

    def work(name):
        w.log.append(name)
        if w.trouble:
            problem = w.trouble.pop(0)
            if isinstance(problem, BaseException):
                raise problem
            return problem
        return "ready"

    # ---------- the check ----------
    document = {
        "current_version": 1,
        "statements_status": "ready",
        "statements_followed": 1,
        "statements_version": 1,
        "statements_read": None,
        "statements_note": None,
    }
    statement = {"id": "s1", "first_version": 1, "last_version": 1}
    w.store.get_document = lambda *_: dict(w.document) or None
    w.store.list_statements.return_value = [statement]
    w.document = document

    def create_check(_d, _u, _v, _title, _source, _text, check_id):
        assert check_id not in w.checks, "the same check was created twice"
        w.checks[check_id] = {"status": "working", "note": None}

    def claim(rows, key):
        if rows[key]["status"] == "working" and not rows[key].get("dead"):
            return False
        rows[key] = {**rows[key], "status": "working", "dead": False}
        return True

    async def run_check(check_id, *_):
        w.checks[check_id]["status"] = work("check")
        w.checks[check_id]["note"] = "Stopped after 0 of 1 statements. Continue."

    async def read_guide(*_):
        w.log.append("read")
        w.document |= w.reading.pop(0)

    async def releases(*_):
        return w.found

    w.reading, w.found = [], [Release("0.20.0", "")]
    w.project_store.source_of.return_value = None
    w.check_store.CheckRunning = check_store.CheckRunning
    w.check_store.is_alarm = check_store.is_alarm
    w.check_store.create_check = create_check
    w.check_store.get_check = lambda i, *_: w.checks.get(i)
    w.check_store.claim_check = lambda i, _u: claim(w.checks, i)
    w.check_store.list_checks.return_value = []
    w.check_store.list_results.return_value = [
        {"statement_id": "s1", "verdict": "wrong", "statements": {"cited": "old"}}
    ]

    # ---------- the release tests ----------
    def replace_run(check_id, _u, *releases):
        w.runs[check_id] = {"id": check_id, "status": "working", "releases": releases}
        return w.runs[check_id]

    async def run_tests(check_id, *_):
        status = work("tests")
        note = None if status == "ready" else "GitHub took too long."
        w.runs[check_id] |= {"status": status, "note": note}

    w.release_store.get_run = lambda i, _u: w.runs.get(i)
    w.release_store.claim_run = lambda i, _u: claim(w.runs, i)
    w.release_store.replace_run = replace_run
    w.release_store.list_tests.return_value = [
        {"statement_id": "s1", "outcome": "changed"}
    ]
    w.github_runner.available.return_value = True

    # ---------- the fixes ----------
    def replace_fix(_c, statement_id, _u, old):
        fix = w.fixes.get(statement_id)
        assert not fix or fix["note"] == fix_store.STOPPED, (
            "a finished fix was replaced"
        )
        w.fixes[statement_id] = {
            "id": statement_id,
            "statement_id": statement_id,
            "status": "writing",
            "note": None,
        }
        return w.fixes[statement_id]

    async def run_fix(fix_id, *_):
        status = work("fix")
        note = fix_store.STOPPED if status == "failed" else None
        w.fixes[fix_id] |= {"status": status, "note": note}

    w.fix_store.STOPPED = fix_store.STOPPED
    w.fix_store.list_for_check = lambda *_: [dict(f) for f in w.fixes.values()]
    w.fix_store.replace = replace_fix

    for name in ("store", "check_store", "release_store", "fix_store", "github_runner"):
        monkeypatch.setattr(night, name, getattr(w, name))
    monkeypatch.setattr(night, "project_store", w.project_store)
    monkeypatch.setattr(night, "update_statements", read_guide)
    monkeypatch.setattr(night, "releases_since", releases)
    monkeypatch.setattr(night, "run_check", run_check)
    monkeypatch.setattr(night, "sync_due", AsyncMock())
    monkeypatch.setattr(night, "get_embedder", lambda: "embedder")
    monkeypatch.setattr(night, "run_release_tests", run_tests)
    monkeypatch.setattr(night, "run_fix", run_fix)

    night_store.add_job(WATCH, "0.20.0", "Redirects are off.")
    w.job = w.jobs[("doc", "0.20.0")]
    return w


def once():
    return asyncio.run(night.run_once(None))


def test_a_check_that_the_user_stopped_is_not_started_again(world, monkeypatch):
    note = world.check_store.STOPPED_BY_USER = check_store.STOPPED_BY_USER

    async def stopped(check_id, *_):
        world.checks[check_id] = {"status": "failed", "note": note}

    monkeypatch.setattr(night, "run_check", stopped)
    once()
    assert world.job["status"] == "failed" and "You stopped" in world.job["note"]
    assert world.log == []


def test_one_night_does_everything_once(world):
    assert once() == 1
    assert world.log == ["check", "tests", "fix"]
    assert world.job["status"] == world.job["stage"] == "done"
    assert world.job["summary"] == {
        "checked": 1,
        "wrong": 1,
        "unsure": 0,
        "confirmed": 1,
        "fixes": 1,
        "untested": None,
        "cut": False,
    }
    assert world.runs["check-0.20.0"]["releases"] == ("httpx", "0.19.0", "0.20.0")
    assert once() == 0 and len(world.log) == 3


def test_the_report_follows_what_the_user_dismissed(world, monkeypatch):
    once()
    saved = {}
    monkeypatch.setattr(night_store, "finished_job", lambda *_: world.job)
    monkeypatch.setattr(
        night_store, "save_summary", lambda _id, _user, summary: saved.update(summary)
    )
    [alarm] = world.check_store.list_results.return_value
    alarm["dismissed_at"] = "2026-12-26"
    asyncio.run(night.count_again("check-0.20.0", "me"))
    assert saved["checked"] == 1
    assert [saved[k] for k in ("wrong", "unsure", "confirmed", "fixes")] == [0] * 4
    alarm["dismissed_at"] = None
    asyncio.run(night.count_again("check-0.20.0", "me"))
    assert saved == world.job["summary"]


def test_a_dismissed_alarm_gets_no_correction():
    alarm = {"statement_id": "s", "verdict": "wrong", "dismissed_at": "2026-12-26"}
    assert worth_fixing([alarm], {"s": "changed"}) == []


@pytest.mark.parametrize("stage", [0, 1, 2])
def test_a_limit_waits_and_continues_at_the_same_step(world, stage):
    names = ["check", "tests", "fix"]
    world.trouble = ["ready"] * stage + ["failed"]
    once()
    assert world.job["status"] == "waiting" and world.job["attempts"] == 1
    assert world.log == names[: stage + 1]
    assert once() == 0  # not before its time
    world.now = 1000
    once()
    assert world.job["status"] == "done" and world.job["attempts"] == 0
    assert world.job["note"] is None
    assert world.log == [*names[: stage + 1], *names[stage:]]


@pytest.mark.parametrize("stage", [0, 1, 2])
def test_a_killed_worker_loses_nothing(world, stage):
    """The process dies in the middle: nothing is written any more."""

    class Killed(BaseException):
        pass

    world.trouble = ["ready"] * stage + [Killed()]
    job = night_store.claim_job()
    with pytest.raises(Killed):
        asyncio.run(night._steps(job, None))
    assert world.job["status"] == "working"
    assert once() == 0  # the lease of the dead worker still runs

    world.now = 10
    if stage < 2:  # the inner job also has to be seen as dead first
        assert once() == 1 and world.job["attempts"] == 0
        for rows in (world.checks, world.runs):
            for row in rows.values():
                row["dead"] = row["status"] == "working"
        world.now = 20
    else:
        world.fixes["s1"] |= {"status": "failed", "note": fix_store.STOPPED}
    assert once() == 1
    assert world.job["status"] == "done"
    assert world.log.count("check") == (2 if stage == 0 else 1)
    assert world.log.count("tests") == (2 if stage == 1 else 1)


def test_stopping_the_server_gives_the_job_back_at_once(world, monkeypatch):
    async def endless(*_):
        await asyncio.sleep(60)

    monkeypatch.setattr(night, "run_check", endless)

    async def scenario():
        task = asyncio.create_task(night.run_once(None))
        await asyncio.sleep(0.1)
        assert world.job["status"] == "working"
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(scenario())
    assert world.job["status"] == "waiting" and world.job["run_after"] == world.now


def test_a_worker_that_lost_its_job_changes_nothing_more(world, monkeypatch):
    first = night_store.claim_job()
    world.now = 10
    second = night_store.claim_job()
    assert second and first["worker"] is not second["worker"]
    asyncio.run(night.work_on(first, None))
    assert world.job["worker"] is second["worker"] and world.job["stage"] == "check"

    monkeypatch.setattr(night, "RENEW_S", 0.01)

    async def endless(*_):
        await asyncio.sleep(60)

    monkeypatch.setattr(night, "run_check", endless)
    world.checks.clear()
    world.job["worker"] = object()  # taken over while it works
    asyncio.run(asyncio.wait_for(night.work_on(second, None), 5))


def test_it_does_not_try_forever(world):
    world.trouble = ["failed"] * 50
    for _ in range(20):
        once()
        world.now += 10_000
    tries = len(night.WAITS_MIN) + 1
    assert world.job["status"] == "failed" and world.log == ["check"] * tries
    assert f"Tried {tries} times" in world.job["note"]
    assert sum(night.WAITS_MIN) > 24 * 60, "must survive a daily limit"


def test_the_report_comes_without_tests_if_github_fails(world):
    world.trouble = ["ready", "failed", "failed", "failed"]
    for _ in range(3):
        once()
        world.now += 1000
    assert world.job["status"] == "done" and world.log.count("tests") == 3
    assert world.job["summary"]["untested"] == "GitHub took too long."


@pytest.mark.parametrize(
    ("change", "words"),
    [
        (lambda w: w.job.update(change_text="", attempts=6), "No release note"),
        (
            lambda w: w.document.update(statements_followed=0, statements_status=None),
            "Find the statements",
        ),
        (lambda w: w.document.clear(), "deleted"),
        (
            lambda w: setattr(w.store.list_statements, "return_value", []),
            "no statements",
        ),
        (
            lambda w: setattr(w.check_store.list_checks, "return_value", [0] * 20),
            "too many checks",
        ),
    ],
)
def test_what_only_the_user_can_solve_is_said_at_once(world, change, words):
    change(world)
    once()
    assert world.job["status"] == "failed" and words in world.job["note"]
    assert world.log == []


def test_another_running_check_is_waited_for_without_counting(world, monkeypatch):
    def running(*_):
        raise check_store.CheckRunning

    monkeypatch.setattr(world.check_store, "create_check", running)
    once()
    assert world.job["status"] == "waiting" and world.job["attempts"] == 0


def test_finished_or_rejected_fixes_are_left_alone(world):
    world.fixes["s1"] = {"statement_id": "s1", "status": "rejected", "note": None}
    once()
    assert world.job["status"] == "done" and "fix" not in world.log


def test_only_alarms_worth_it_are_fixed(monkeypatch):
    rows = [
        {"statement_id": i, "verdict": v}
        for i, v in (("a", "wrong"), ("b", "wrong"), ("c", "unsure"), ("d", "unsure"))
    ]
    outcomes = {"a": "still_true", "c": "changed", "d": "inconclusive"}
    assert [r["statement_id"] for r in worth_fixing(rows, outcomes)] == ["c", "b"]
    monkeypatch.setattr(settings, "NIGHT_MAX_FIXES", 1)
    assert [r["statement_id"] for r in worth_fixing(rows, outcomes)] == ["c"]


# ---------- looking for releases ----------


def test_notes_that_do_not_fit_are_left_for_the_next_job():
    small, big = Release("1.1", "a"), Release("1.2", "b" * 19_999)
    assert combine([small, big]) == ("1.1", "## 1.1\n\na", 1, 0)
    newest, text, covered, _ = combine([big, small])
    assert (newest, covered, len(text)) == ("1.2", 1, 20_000)
    assert combine([Release("1.1", ""), Release("1.2", "")]) == ("1.2", "", 2, 2)
    assert combine([Release("1.1", ""), Release("1.2", "a")])[2:] == (2, 1)


def test_the_newest_release_waits_for_its_note():
    found = [Release("1.1", "a"), Release("1.2", ""), Release("1.3", "")]
    assert combine(found) == ("1.1", "## 1.1\n\na", 1, 0)


@pytest.fixture
def looked(monkeypatch):
    calls = []
    monkeypatch.setattr(
        night_store, "add_job", lambda _w, *args: calls.append(("job", *args))
    )
    monkeypatch.setattr(
        night_store, "update_watch", lambda _d, **f: calls.append(("watch", f))
    )

    def look(answer):
        async def releases(*_):
            if isinstance(answer, Exception):
                raise answer
            return answer

        calls.clear()
        monkeypatch.setattr(night, "releases_since", releases)
        asyncio.run(night.look(WATCH))
        return calls

    return look


def test_the_job_is_saved_before_the_watch_moves_on(looked):
    job, watch = looked([Release("0.20.0", "n1"), Release("0.21.0", "n2")])
    assert job[:2] == ("job", "0.21.0") and "n1" in job[2] and "n2" in job[2]
    assert job[3:] == (2, 0)
    assert watch[1]["last_release"] == "0.21.0" and watch[1]["note"] is None


def test_nothing_new_or_a_problem_adds_no_job(looked):
    assert [c[0] for c in looked([])] == ["watch"]
    for problem in (LookError("PyPI could not be reached"), RuntimeError("x")):
        ((kind, fields),) = looked(problem)
        assert kind == "watch" and fields["note"] and "last_release" not in fields


def test_hours():
    assert in_hours(12, "") and in_hours(3, "1-7") and not in_hours(7, "1-7")
    assert in_hours(23, "22-6") and in_hours(2, "22-6") and not in_hours(12, "22-6")


def test_a_new_job_is_due_by_the_clock_that_claims_it(monkeypatch):
    table = MagicMock()
    monkeypatch.setattr(night_store, "_table", lambda _name: table)
    night_store.add_job(WATCH, "0.20.0", "Redirects are off.", 1, 0)
    row = table.upsert.call_args.args[0]
    assert datetime.fromisoformat(row["run_after"]) <= datetime.now(UTC)


def test_not_now_keeps_its_reason():
    assert str(NotNow("busy", busy=True)) == "busy"


# ---------- guides that are not read to the end ----------

UNREAD = {"statements_version": 1, "statements_read": 10}
READ = {"statements_version": 1, "statements_read": None}


def test_a_half_read_guide_is_read_to_the_end_first(world):
    world.document |= UNREAD
    world.reading = [{"statements_read": 20}, READ]
    once()
    assert world.log == ["read"] and world.checks == {}
    # It got further, so this was not a failed try.
    assert world.job["status"] == "waiting" and world.job["attempts"] == 0
    assert "reading" in world.job["note"]
    world.now = 1000
    once()
    assert world.log == ["read", "read", "check", "tests", "fix"]
    assert world.job["status"] == "done" and world.job["note"] is None


def test_reading_that_gets_nowhere_does_not_go_on_forever(world):
    world.document |= UNREAD
    world.reading = [{"statements_status": "failed"} for _ in range(20)]
    for _ in range(20):
        once()
        world.now += 10_000
    assert world.job["status"] == "failed"
    assert world.log == ["read"] * (len(night.WAITS_MIN) + 1)


def test_a_guide_of_a_project_is_read_without_asking(world):
    never = {"statements_status": None, "statements_version": None}
    world.document |= never | {"statements_followed": None}
    world.project_store.source_of.return_value = {"repo": "me/docs", "path": "a.md"}
    world.reading = [READ | {"statements_status": "ready", "statements_followed": 1}]
    once()
    assert world.log[:2] == ["read", "check"] and world.job["status"] == "done"


def test_a_guide_at_its_limit_of_statements_is_checked(world, monkeypatch):
    monkeypatch.setattr(settings, "MAX_STATEMENTS_PER_DOCUMENT", 1)
    world.document |= UNREAD
    once()
    assert "read" not in world.log and world.job["status"] == "done"


# ---------- notes that come later or do not fit ----------


def test_a_note_that_comes_later_is_found(world):
    world.job["change_text"] = ""
    once()
    assert world.job["status"] == "waiting" and "no release note" in world.job["note"]
    world.found = [Release("0.20.0", "Redirects are off."), Release("0.21.0", "Later")]
    world.now = 1000
    once()
    assert world.job["status"] == "done"
    assert world.job["change_text"] == "## 0.20.0\n\nRedirects are off."


def test_a_note_that_was_cut_is_said(world):
    world.job["change_text"] = "x" * night.MAX_CHANGE_CHARS
    once()
    assert world.job["summary"]["cut"] is True


# ---------- a release that was already worked on ----------


@pytest.fixture
def old_job(monkeypatch):
    """add_job() when the release is already in the list."""

    def add(old, **watch):
        table = MagicMock()
        table.upsert.return_value.execute.return_value.data = []
        found = table.select.return_value.eq.return_value.eq.return_value.execute
        found.return_value.data = [
            {"id": "j", "package": "httpx", "old_release": "0.19.0"} | old
        ]
        monkeypatch.setattr(night_store, "_table", lambda _name: table)
        night_store.add_job(WATCH | watch, "0.20.0", "note", 1, 0)
        return table.update.call_args and table.update.call_args.args[0]

    return add


def test_adding_a_release_twice_changes_nothing(old_job):
    looked = {"looked_at": "2026-12-01T00:00:00+00:00"}
    for status in ("waiting", "working", "done", "failed"):
        assert old_job({"status": status}, **looked) is None
    # The crash between saving the job and the watch, right after the user's start.
    assert old_job({"status": "waiting"}) is None


@pytest.mark.parametrize(
    "old",
    [
        {"status": "done"},  # the user watches again from the same release
        {"status": "done", "old_release": "0.18.0"},
        {"status": "failed", "package": "starlette"},
    ],
)
def test_starting_over_does_the_work_again(old_job, old):
    row = old_job(old)
    assert (row["status"], row["stage"], row["package"]) == (
        "waiting",
        "check",
        "httpx",
    )
    assert row["check_id"] and row["summary"] is None and row["read_at"] is None
