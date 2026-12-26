from unittest.mock import MagicMock

import pytest

from app.services.guides import spoken
from app.services.guides.read_back import MERGED

USER = "11111111-1111-1111-1111-111111111111"
JOB = "77777777-7777-7777-7777-777777777777"
ONE, TWO, THREE = (f"{n}{'0' * 7}-0000-0000-0000-000000000000" for n in "123")
QUOTE = "Redirects are off by default."


def job(**more) -> dict:
    return {
        "id": JOB,
        "document_id": "d",
        "check_id": "c",
        "package": "httpx",
        "old_release": "0.19.0",
        "new_release": "0.20.0",
        "status": "done",
        "note": None,
        "read_at": None,
        "releases": 1,
        "without_note": 0,
        "documents": {"filename": "guide.md"},
        "summary": {
            "checked": 9,
            "wrong": 2,
            "unsure": 1,
            "confirmed": 1,
            "fixes": 1,
            "untested": None,
        },
    } | more


def clean(**more) -> dict:
    return job(summary={"checked": 4, "wrong": 0, "unsure": 0}, **more)


def result(statement: str, verdict: str, content: str) -> dict:
    return {
        "statement_id": statement,
        "verdict": verdict,
        "quote": QUOTE,
        "reason": "r",
        "statements": {"content": content, "cited": content, "page": None},
    }


@pytest.fixture
def report(monkeypatch):
    state = MagicMock()
    state.jobs = [job()]
    state.fix = {
        "statement_id": THREE,
        "status": "ready",
        "old_text": "It follows `redirects`.",
        "new_text": "It does not follow `redirects`.",
        "test_outcome": "passed",
        "note": None,
        "pr_url": None,
    }
    state.results = [
        result(ONE, "unsure", "Maybe."),
        result(TWO, "wrong", "Untested."),
        result(THREE, "wrong", "It follows `redirects`."),
        result("t", "true", "Still true."),
    ]
    state.test = {
        "statement_id": THREE,
        "outcome": "changed",
        "last_true": "0.19.0",
        "first_wrong": "0.20.0",
        "unclear_between": 0,
    }
    monkeypatch.setattr(spoken.night_store, "list_jobs", lambda user: state.jobs)
    monkeypatch.setattr(spoken.check_store, "list_results", lambda *_: state.results)
    monkeypatch.setattr(spoken.release_store, "get_run", lambda *_: {"id": "r"})
    monkeypatch.setattr(spoken.release_store, "list_tests", lambda *_: [state.test])
    monkeypatch.setattr(spoken.fix_store, "list_for_check", lambda *_: [state.fix])
    state.by_hand = []
    monkeypatch.setattr(spoken, "open_problems", lambda user: state.by_hand)
    return state


def ask(question: str, item: dict | None = None) -> dict:
    return spoken.answer(question, item, USER)


@pytest.mark.parametrize(
    ("question", "intent", "which"),
    [
        ("What changed?", "summary", None),
        ("what's new", "summary", None),
        ("Hey Phantom, is anything out of date", "summary", None),
        ("how many fixes are ready", "summary", None),
        ("read the first problem", "problem", 0),
        ("what is wrong with number two", "problem", 1),
        ("Why is the second one wrong?", "why", 1),
        ("how do you know that", "why", None),
        ("since when", "since", None),
        ("which release broke it", "since", None),
        ("what is the fix", "fix", None),
        ("what should it say instead", "fix", None),
        ("next one please", "next", None),
        ("are you still working", "working", None),
        ("approve it", "action", None),
        ("approve the first fix", "action", 0),
        ("open a draft pull request", "action", None),
        ("what's the weather", "help", None),
        ("", "help", None),
    ],
)
def test_questions_are_understood(question, intent, which):
    assert spoken.understand(question) == (intent, which)


def test_the_summary_says_what_needs_the_user(report):
    said = ask("what changed")["say"]
    assert said.startswith("1 report needs you. In guide.md, up to httpx 0.20.0: ")
    assert "2 statements are wrong and 1 statement needs a look, of 9 checked." in said
    assert "1 confirmed by a test. 1 fix is ready to read." in said


def test_the_summary_when_nothing_is_wrong(report):
    report.jobs = [clean(without_note=2, releases=3)]
    said = ask("what changed")["say"]
    assert said.startswith("Nothing needs you right now.")
    assert "4 statements checked, no problem found." in said
    assert "2 of 3 releases had no note" in said  # never sounds surer than it is
    report.jobs = []
    assert "I have nothing to report yet" in ask("what changed")["say"]


def by_hand(report, fix: str = "ready", check: str = "own") -> list[dict]:
    """The same problems, found by a check that the user started."""
    guide = {"document_id": "d", "title": "0.20.0", "documents": {"filename": "own.md"}}
    more = {"check_id": check, "guide_checks": guide}
    third = {"test": report.test, "fix": report.fix | {"status": fix}}
    return [
        report.results[2] | more | third,
        report.results[1] | more | {"test": None, "fix": None},
    ]


def test_checks_started_by_hand_are_known(report):
    """The home page showed three wrong sentences, Phantom said "Nothing needs you"."""
    report.jobs, report.by_hand = [], by_hand(report)
    said = ask("what changed")["say"]
    assert said.startswith(
        "1 report needs you. In own.md, checked against 0.20.0: 2 statements are "
        "wrong. 1 confirmed by a test. 1 fix is ready to read."
    )
    first = ask("read the first problem")
    assert "own.md says: It follows redirects." in first["say"]
    assert first["shown"]["check_id"] == "own"
    item = first["item"]
    assert "right in 0.19.0 and is wrong since 0.20.0" in ask("since when", item)["say"]
    assert ask("why", item)["say"].startswith("The text about 0.20.0 says: Redirects")
    assert "It does not follow redirects." in ask("what is the fix", item)["say"]
    second = ask("next", item)
    assert "Untested." in second["say"]
    assert ask("since when", second["item"])["say"] == (
        "I can not name the release. No test confirmed this."
    )
    assert ask("next", second["item"])["say"] == "That was the last one."


def test_a_check_is_not_told_twice(report):
    report.by_hand = by_hand(report, check="c")
    assert ask("what changed")["say"].startswith("1 report needs you. In guide.md")
    report.jobs = [job(read_at="now")]  # read on the report page, so done with
    assert ask("what changed")["say"].startswith("Nothing needs you")


def test_what_waits_in_a_pull_request_needs_nobody(report):
    report.jobs, report.by_hand = [], by_hand(report, fix="opened")[:1]
    said = ask("what changed")["say"]
    assert said.startswith("Nothing needs you right now.")
    assert "every correction is in a pull request" in said


def test_a_closed_pull_request_needs_the_user_again(report):
    report.fix["note"] = spoken.CLOSED
    report.jobs, report.by_hand = [], by_hand(report, fix="opened")[:1]
    assert ask("what changed")["say"].startswith("1 report needs you.")
    said = ask("read the first problem")["say"]
    assert said.endswith("This pull request was closed without merging.")


@pytest.mark.parametrize("night", [True, False])
def test_the_first_problem_is_one_that_still_needs_the_user(report, night):
    if night:
        report.fix["status"] = "opened"
    else:
        report.jobs, report.by_hand = [], by_hand(report, fix="opened")
    assert "Untested." in ask("read the first problem")["say"]


def test_guides_of_both_kinds_are_told_one_after_the_other(report):
    report.by_hand = by_hand(report)
    assert ask("what changed")["say"].startswith("2 reports need you.")
    assert "In own.md" in ask("what about own.md, is it outdated")["say"]
    last = {"job_id": JOB, "statement_id": ONE}
    assert ask("next", last)["shown"]["filename"] == "own.md"


def test_failed_unfinished_and_read_work(report):
    report.jobs = [
        job(id="a", status="failed", note="The check was deleted.", summary=None),
        job(id="b", status="working", summary=None),
        job(id="c", read_at="2026-12-23"),
    ]
    said = ask("what changed")["say"]
    assert said.startswith("1 report needs you.")
    assert "the work stopped. The check was deleted." in said
    assert "still working on 1 guide." in said
    assert ask("read the first problem")["say"] == spoken.NOTHING


def test_a_package_can_be_named(report):
    report.jobs = [job(), clean(id="b", package="flask", read_at="2026-12-23")]
    said = ask("what changed in Flask?")["say"]
    assert "flask" in said and "httpx" not in said


def test_the_surest_problem_comes_first_and_next_goes_on(report):
    first = ask("read the first problem")
    assert first["item"] == {"job_id": JOB, "statement_id": THREE}
    assert (
        "guide.md says: It follows redirects. I think it is wrong now."
        in (first["say"])
    )
    assert "right in 0.19.0 and is wrong since 0.20.0." in first["say"]
    second = ask("next", first["item"])
    assert second["item"]["statement_id"] == TWO
    assert "No test confirmed this." in second["say"]
    third = ask("next", second["item"])
    assert "I am not sure" in third["say"]
    end = ask("next", third["item"])
    assert end["say"] == "That was the last one." and end["item"] == third["item"]


def test_next_goes_on_with_the_next_guide(report):
    other = "88888888-8888-8888-8888-888888888888"
    report.jobs = [job(), job(id=other)]
    last = {"job_id": JOB, "statement_id": ONE}
    assert ask("next", last)["item"]["job_id"] == other


def test_a_test_against_the_alarm_is_said(report):
    report.test["outcome"] = "still_true"
    assert ask("read the first problem")["item"]["statement_id"] == TWO
    assert "may be a false alarm" in ask("third problem")["say"]
    assert ask("fourth problem")["say"] == "There are only 3 problems."


def test_follow_up_questions(report):
    item = ask("first problem")["item"]
    why = ask("why?", item)
    assert f"The release notes up to httpx 0.20.0 say: {QUOTE}" in why["say"]
    assert why["shown"]["quote"] == QUOTE
    assert "wrong since 0.20.0" in ask("since when?", item)["say"]
    fix = ask("what is the fix?", item)
    assert "The corrected text is: It does not follow redirects." in fix["say"]
    assert "can miss mistakes" in fix["say"]
    assert {w["op"] for w in fix["shown"]["words"]} >= {"same", "added"}
    unknown = ask("since when?", {"job_id": JOB, "statement_id": TWO})
    assert unknown["say"].startswith("I can not name the release.")


@pytest.mark.parametrize(
    ("change", "said"),
    [
        ({"status": "rejected"}, "You rejected this fix."),
        ({"status": "opened", "pr_url": "u"}, "draft pull request is open"),
        ({"status": "opened", "note": "It changes nothing"}, "But do not merge it."),
        ({"status": "opened", "note": MERGED}, "request was merged."),
        ({"status": "writing", "new_text": None}, "still working"),
        ({"status": "failed", "new_text": None, "note": "No. Stop"}, "No. Stop."),
        ({"note": "The end of the text may be missing"}, "may be missing."),
        ({"new_text": "```\ncode\n```"}, "The corrected text is on the screen."),
    ],
)
def test_the_state_of_a_fix_is_said(report, change, said):
    report.fix |= change
    item = {"job_id": JOB, "statement_id": THREE}
    assert said in ask("what is the fix", item)["say"]


def test_a_dismissed_alarm_is_not_read_out(report):
    report.results[2]["dismissed_at"] = "2026-12-26"
    assert "Untested." in ask("read the first problem")["say"]


def test_nothing_can_be_approved_by_voice(report):
    for question in (
        "approve it",
        "ignore this",
        "publish the first one",
        "merge it",
        "reject it",
    ):
        assert ask(question)["say"] == spoken.ONLY_READING


def test_an_item_that_is_gone_falls_back_to_the_first(report):
    gone = {"job_id": ONE, "statement_id": TWO}
    assert ask("why?", gone)["item"]["statement_id"] == THREE


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("Use `get` **now**.", "Use get now."),
        ("# Title\nSee [the docs](https://a.b/c).", "Title See the docs."),
        (":meth:`Flask.run` starts it", "Flask.run starts it"),
        ("See https://a.b/c now", "See a link now"),
        (">>> r.url", None),
        ("a\nb\nc\nd\ne", None),
        ("x" * 301, None),
        (None, None),
    ],
)
def test_text_is_made_speakable(text, said):
    assert spoken.speakable(text) == said


def test_only_for_signed_in_users(anon_client):
    assert anon_client.post("/api/voice", json={"question": "why"}).status_code == 401


def test_the_route(client, report):
    body = {"question": "why?", "item": {"job_id": JOB, "statement_id": THREE}}
    assert client.post("/api/voice", json=body).json()["item"] == body["item"]
    for bad in ({"question": ""}, {"question": "x" * 301}, {"item": {"job_id": "x"}}):
        assert client.post("/api/voice", json=body | bad).status_code == 422


def test_a_javascript_package_is_said_by_its_plain_name(report):
    report.jobs = [job(package="npm:express")]
    said = spoken.answer("What changed in express?", None, USER)["say"]
    assert "up to express 0.20.0" in said and "npm" not in said
