import argparse
import asyncio
import json
import os

import pytest

from app import check_guide
from app.check_guide import Finding, Stop, arguments, clean, line_of, prepare, report
from app.services.guides import new_releases
from app.services.guides.new_releases import Release
from app.services.llm.router import AllProvidersFailed

GUIDE = """# Redirects

The client follows redirects by default, for every request.

The default timeout of the client is five seconds.
"""
NOTE = "Redirects are no longer followed by default."
WRONG = "The client follows redirects by default."
RIGHT = "The default timeout is five seconds."


class Model:
    """Answers like a model: reads the guide, then judges, then doubts."""

    def __init__(self, fail_after: int | None = None):
        self.purposes, self.fail_after = [], fail_after

    async def stream_chat(self, messages, *, purpose, tier, user_id):
        if self.fail_after is not None and len(self.purposes) >= self.fail_after:
            raise AllProvidersFailed("busy")
        self.purposes.append(purpose)
        yield json.dumps(self.answer(purpose, messages[-1]["content"]))

    def answer(self, purpose: str, question: str) -> dict:
        if purpose == "statements":
            lines = question.split("\n\n")
            place = {
                key: next(n for n, line in enumerate(lines, 1) if key in line)
                for key in ("follows redirects", "five seconds")
            }
            return {
                "statements": [
                    {
                        "passage": place["follows redirects"],
                        "text": WRONG,
                        "quote": "follows redirects by default",
                    },
                    {
                        "passage": place["five seconds"],
                        "text": RIGHT,
                        "quote": "timeout of the client is five seconds",
                    },
                ]
            }
        raise AssertionError(purpose)


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr("app.services.guides.model.RATE_LIMIT_WAITS_S", ())


@pytest.fixture
def judged(monkeypatch):
    """The judge is tested elsewhere. This one finds the sentence about redirects."""
    from app.services.guides.judge import Verdict

    seen = []

    async def judge_and_doubt(ask, statements, parts):
        await ask([{"role": "user", "content": "x"}])
        seen.append((statements, parts))
        verdicts = [
            Verdict("wrong", NOTE, "They are not followed now.")
            if s == WRONG and NOTE in parts
            else Verdict("true")
            for s in statements
        ]
        return verdicts, verdicts

    monkeypatch.setattr("app.services.guides.judge.judge_and_doubt", judge_and_doubt)
    return seen


class Judging(Model):
    def answer(self, purpose, question):
        return {} if purpose == "check" else super().answer(purpose, question)


def start(tmp_path, monkeypatch, model, **options) -> tuple[int, list[str]]:
    guide, said = tmp_path / "guide.md", []
    guide.write_text(GUIDE, encoding="utf-8")
    monkeypatch.setattr(check_guide, "_router", lambda keys: model)
    given = {"package": "httpx", "since": "0.19.0", "until": None, "note": None}
    given["questions"] = 80
    args = argparse.Namespace(guide=guide, **(given | options))
    return asyncio.run(check_guide.run(args, ["GROQ_API_KEY"], said.append)), said


def releases(monkeypatch, *found):
    async def releases_since(package, since):
        return [Release(*r) for r in found]

    monkeypatch.setattr(new_releases, "releases_since", releases_since)


def test_shows_the_wrong_sentence_and_the_release(
    tmp_path, monkeypatch, judged, capsys
):
    releases(monkeypatch, ("0.19.1", "Faster."), ("0.20.0", NOTE), ("0.21.0", NOTE))
    code, _ = start(tmp_path, monkeypatch, Judging())
    out = capsys.readouterr().out
    assert code == 1
    assert "WRONG  guide.md, line 3  (since httpx 0.20.0)" in out
    assert f"Note:  {NOTE}" in out and "1 wrong, 0 to look at." in out
    # A sentence that is known to be wrong is not compared with later releases.
    assert [s for s, _ in judged] == [[WRONG, RIGHT], [WRONG, RIGHT], [RIGHT]]


def test_a_guide_that_is_still_right_ends_with_0(tmp_path, monkeypatch, judged, capsys):
    releases(monkeypatch, ("0.19.1", "Faster."))
    assert start(tmp_path, monkeypatch, Judging())[0] == 0
    assert "0 wrong, 0 to look at." in capsys.readouterr().out


def test_reads_a_file_instead_of_release_notes(tmp_path, monkeypatch, judged, capsys):
    note = tmp_path / "changes.txt"
    note.write_text(NOTE, encoding="utf-8")
    options = {"package": None, "since": None, "note": note}
    assert start(tmp_path, monkeypatch, Judging(), **options)[0] == 1
    assert "(since changes.txt)" in capsys.readouterr().out


def test_until_and_releases_without_a_note(tmp_path, monkeypatch, judged):
    releases(monkeypatch, ("0.19.1", ""), ("0.19.2", "Faster."), ("0.20.0", NOTE))
    code, said = start(tmp_path, monkeypatch, Judging(), until="0.19.2")
    assert code == 0 and len(judged) == 1
    assert "No note on GitHub, so not checked: 0.19.1" in said


@pytest.mark.parametrize(
    ("found", "options", "message"),
    [
        ([], {}, "There is no release"),
        ([("0.20.0", "")], {}, "no note on GitHub"),
        ([("0.20.0", NOTE)], {"since": "last week"}, "Write releases like"),
        ([("0.20.0", NOTE)], {"until": "0.19.5"}, "There is no release"),
    ],
)
def test_says_why_it_cannot_start(tmp_path, monkeypatch, found, options, message):
    releases(monkeypatch, *found)
    with pytest.raises(Stop, match=message):
        start(tmp_path, monkeypatch, Judging(), **options)


def test_asks_before_it_uses_up_the_free_limit(tmp_path, monkeypatch, judged):
    releases(monkeypatch, *((f"0.20.{n}", NOTE) for n in range(81)))
    with pytest.raises(Stop, match="more than 80"):
        start(tmp_path, monkeypatch, Judging())
    assert judged == []


def test_shows_what_it_has_when_the_limit_is_reached(
    tmp_path, monkeypatch, judged, capsys
):
    releases(monkeypatch, ("0.20.0", NOTE), ("0.21.0", "Faster."))
    with pytest.raises(Stop, match="not complete"):
        start(tmp_path, monkeypatch, Judging(fail_after=2))
    assert "1 wrong" in capsys.readouterr().out


def test_unsure_is_shown_once_and_not_as_wrong():
    statement = {"content": RIGHT, "cited": "is five seconds", "page": None}
    unsure = Finding(statement, "unsure", None, "The note is vague.", "0.20.0")
    text = report([unsure], GUIDE, "guide.md", "httpx")
    assert "NEEDS A LOOK  guide.md, line 5" in text and "0 wrong, 1 to look at" in text
    wrong = Finding(statement, "wrong", NOTE, None, "0.21.0")
    text = report([unsure, wrong], GUIDE, "guide.md", "httpx")
    assert "NEEDS A LOOK" not in text and "1 wrong, 0 to look at" in text


def test_a_release_note_cannot_control_the_terminal():
    assert "\x1b" not in clean("\x1b[2J\x1b]0;title\x07 gone \u202eback")


def test_line_of_a_sentence_over_two_lines():
    assert line_of("one two", "x\n\none\ntwo") == 3
    assert line_of("missing", "x") is None and line_of("", "x") is None


@pytest.mark.parametrize(
    "given",
    [
        ["g.md"],
        ["g.md", "--package", "httpx"],
        ["g.md", "--package", "httpx", "--since", "1", "--note", "n.txt"],
        ["g.md", "--package", "../x", "--since", "1"],
    ],
)
def test_refuses_unclear_arguments(given):
    with pytest.raises(SystemExit) as stopped:
        arguments(given)
    assert stopped.value.code == 2


@pytest.fixture
def empty(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(os, "environ", {})


def test_one_key_is_enough_and_no_database_is_needed(empty):
    os.environ["GEMINI_API_KEY"] = "real"
    assert prepare() == ["GEMINI_API_KEY"]
    assert os.environ["GEMINI_API_KEY"] == "real"
    assert {"SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "GROQ_API_KEY"} <= set(
        os.environ
    )


def test_the_saved_settings_are_used_and_not_replaced(empty, tmp_path):
    saved = "GROQ_API_KEY=real\nSUPABASE_URL=https://mine\n"
    (tmp_path / ".env").write_text(saved, encoding="utf-8")
    assert prepare() == ["GROQ_API_KEY"]
    assert "GROQ_API_KEY" not in os.environ and "SUPABASE_URL" not in os.environ


def test_asks_for_a_key_or_says_where_to_get_one(empty):
    with pytest.raises(Stop, match="console.groq.com"):
        prepare()
    with pytest.raises(Stop, match="console.groq.com"):
        prepare(lambda: ("GROQ_API_KEY", ""))
    assert prepare(lambda: ("GROQ_API_KEY", "typed")) == ["GROQ_API_KEY"]


def test_reading_a_long_guide_counts_too(tmp_path, monkeypatch, judged):
    releases(monkeypatch, ("0.20.0", NOTE))
    model = Judging()
    with pytest.raises(Stop, match="at least 2 questions to a model, more than 1"):
        start(tmp_path, monkeypatch, model, questions=1)
    assert model.purposes == []


def test_shows_what_it_has_when_it_is_stopped(tmp_path, monkeypatch, judged, capsys):
    releases(monkeypatch, ("0.20.0", NOTE), ("0.21.0", "Faster."))

    class Stopped(Judging):
        async def stream_chat(self, *args, **options):
            if len(self.purposes) == 2:
                raise asyncio.CancelledError
            async for part in super().stream_chat(*args, **options):
                yield part

    with pytest.raises(asyncio.CancelledError):
        start(tmp_path, monkeypatch, Stopped())
    assert "1 wrong" in capsys.readouterr().out


def test_a_renamed_name_is_found_without_the_model(
    tmp_path, monkeypatch, judged, capsys
):
    note = "`follows redirects` is gone. `five seconds` stays."
    releases(monkeypatch, ("0.20.0", "- Renamed the `timeout` option to `deadline`."))
    monkeypatch.setattr(
        check_guide,
        "read_guide",
        _fixed(
            [{"content": note, "cited": "Set `timeout` to wait longer.", "page": None}]
        ),
    )
    with pytest.raises(Stop, match="not complete"):
        start(tmp_path, monkeypatch, Judging(fail_after=0))
    out = capsys.readouterr().out
    assert "NEEDS A LOOK" in out and "calls renamed to `deadline`" in out


def _fixed(statements):
    async def read_guide(router, batches, say):
        return statements

    return read_guide


@pytest.mark.parametrize("output_is_a_terminal", [True, False])
def test_waits_for_a_typed_key_only_when_somebody_is_there(
    tmp_path, monkeypatch, empty, output_is_a_terminal
):
    asked = []
    monkeypatch.setattr(check_guide.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(check_guide.sys.stdout, "isatty", lambda: output_is_a_terminal)
    monkeypatch.setattr(
        check_guide, "_ask_for_key", lambda: asked.append(1) or ("GROQ_API_KEY", "")
    )
    (tmp_path / "guide.md").write_text(GUIDE, encoding="utf-8")
    code = check_guide.main(["guide.md", "--package", "httpx", "--since", "0.19.0"])
    assert code == 2
    assert bool(asked) is output_is_a_terminal
