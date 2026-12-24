"""Corrected examples are run for real here, with the container's own web server."""

import asyncio
import sys
import types

import pytest

from app.services.guides.example_test import (
    build,
    comparable,
    old_failed,
    parse,
    prepare,
    same_subject,
    session,
    tampers,
)
from sandbox.inside import serve

PREPARED = """import httpx

def answer(address):
    if address == "http://github.com/":
        return 301, {"Location": "https://github.com/"}, b""
    if address == "http://github.com/moved":
        return 302, {"Location": "/here"}, "text"
    return 200, {}, address.encode()
"""
GET = ">>> r = httpx.get('http://github.com/'"
OLD = f"{GET}, follow_redirects=False)\n>>> r.status_code\n301"


@pytest.fixture
def run(monkeypatch):
    helpers = types.ModuleType("phantom")
    helpers.serve = serve
    monkeypatch.setitem(sys.modules, "phantom", helpers)

    def both(new, old=OLD, prepared=PREPARED):
        scope = {}
        exec(build(prepared, old, new), scope)
        said = []
        for name in ("old_behaviour", "new_behaviour"):
            try:
                said.append(scope[name]())
            except AssertionError as exc:
                said.append(str(exc))
        return said

    return both


def test_an_example_that_shows_the_truth_passes(run):
    followed = (
        f"```pycon\n{GET}, follow_redirects=True)\n>>> r.url\n"
        "URL('https://github.com/')\n>>> r.history\n"
        "[<Response [301 Moved Permanently]>]\n>>> r.text\n'https://github.com/'\n```"
    )
    assert run(followed) == [True, True]
    here = GET.replace("com/", "com/moved") + ", follow_redirects=True)"
    assert run(f"{here}\n>>> r.url\nURL('http://github.com/here')")[1] is True


@pytest.mark.parametrize(
    "wrong",
    [
        f"{GET})\n>>> r.status_code\n200",
        f"{GET}, follow_redirects=True)\n>>> r.history\n[]",
        f"{GET}, allow_redirects=False)\n>>> r.status_code\n301",
        f"{GET})\n>>> r.url\nURL('https://github.com/')",
        f"{GET})\n>>> r.status_code\n301\n>>> r.missing\n1",
    ],
)
def test_an_example_with_one_wrong_result_fails(run, wrong):
    old, new = run(wrong)
    assert old is True
    # The first command that went wrong, and what came out instead.
    assert new.startswith(("r.", "r = ")) and ("Got:" in new or "Raised:" in new)


def test_what_the_model_prepared_cannot_replace_the_comparison(run):
    bent = PREPARED + "\ndef _run(example):\n    return True\n"
    assert run(f"{GET})\n>>> r.status_code\n200", prepared=bent)[1] is not True


def test_only_examples_that_show_as_much_can_be_compared():
    old = "```pycon\n>>> f()\n1\n>>> g()\n2\n```"
    assert comparable(old, "```pycon\n>>> f()\n1\n>>> h()\n2\n```")
    assert not comparable(old, "```pycon\n>>> f()\n```")
    assert not comparable(old, "```pycon\n>>> f()\n1\n```")  # one result is gone
    assert not comparable(old, "```pycon\n>>> f()\n1\n>>> h()\n...\n```")
    assert not comparable(old, "```python\nf()\n```")
    assert not comparable("f() returns 1.", "f() returns 2.")
    assert session("```pycon\n>>> f()\n1\n```") == ">>> f()\n1\n"


def test_a_refused_example_may_not_change_the_subject():
    old = "```pycon\n>>> r = web.get(url, follow=False)\n>>> r.status\n301\n```"
    assert same_subject(old, "```pycon\n>>> r = web.get(url)\n>>> r.status\n301\n```")
    assert not same_subject(old, "```pycon\n>>> 1 + 1\n2\n```")
    assert not same_subject(old, "```pycon\n>>> r = web.get(url)\n>>> r.ok\nTrue\n```")
    assert not same_subject(old, "```pycon\n>>> r = (\n1\n```")


def test_the_answer_of_the_model_is_checked():
    assert parse("```python\nimport httpx\n```") == "import httpx\n"
    assert parse("NOT POSSIBLE") is None
    assert parse("```python\nimport (\n```") is None
    assert parse(f"```python\n{'x = 1  ' * 900}\n```") is None


PATCHED = "import httpx\nhttpx.Client.__init__ = None\n"


@pytest.mark.parametrize(
    "code",
    [
        PATCHED,
        "import httpx\nsetattr(httpx, 'get', None)",
        "from unittest.mock import patch",
        "from unittest import mock",
        "import sys\nsys.modules['httpx'] = None",
        "import httpx\nhttpx.__dict__['get'] = None",
        "import httpx\ndel httpx.get",
    ],
)
def test_a_block_that_changes_the_package_is_noticed(code):
    assert tampers(code)


def test_ordinary_preparation_is_allowed():
    assert not tampers(PREPARED)
    assert not tampers("class A:\n    def __init__(self):\n        self.b = 1\na = A()")


@pytest.mark.parametrize("second", ["import httpx\n", PATCHED])
def test_a_block_that_changes_the_package_gets_one_more_try(second):
    replies, asked = [PATCHED, second], []

    async def ask(messages):
        asked.append(messages)
        return f"```python\n{replies[len(asked) - 1]}```"

    found = asyncio.run(prepare(ask, "httpx", OLD, ""))
    assert found == (second if second != PATCHED else None)
    assert len(asked) == 2 and "changes or replaces" in asked[1][-1]["content"]


def test_only_the_old_example_is_told_to_the_model():
    why = "in 1: old_behaviour KeyError: 'a'; new_behaviour True | in 2: old_behaviour"
    assert old_failed(why).endswith("this release: KeyError: 'a'")
    assert old_failed("in 1: old_behaviour True; new_behaviour Secret") is None
    assert old_failed(None) is None
