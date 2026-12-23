import asyncio

import pytest

from app.services.guides.release_test import parse_js_test, parse_test, write_test

CODE = """import httpx

def old_behaviour():
    return True

def new_behaviour():
    return False
"""


def block(code):
    return f"```python\n{code}```"


def test_code_is_taken_out_of_the_reply():
    assert parse_test("Here you go:\n" + block(CODE) + "\nDone.") == CODE


@pytest.mark.parametrize(
    "raw",
    [
        "NOT TESTABLE",
        CODE,
        block(CODE) + block(CODE),
        block("def old_behaviour(:"),
        block("def old_behaviour():\n    return True\n"),
        block(CODE.replace("old_behaviour()", "old_behaviour(x)")),
        block(CODE.replace("def old", "async def old")),
        block(CODE + "#" * 4000),
    ],
)
def test_anything_else_is_not_a_test(raw):
    assert parse_test(raw) is None


def test_giving_up_is_questioned_once():
    replies = ["NOT TESTABLE", block(CODE)]

    async def ask(_messages):
        return replies.pop(0)

    args = ("httpx", "Follows redirects.", "will follow", "No longer.")
    assert asyncio.run(write_test(ask, *args)) == CODE
    replies = ["NOT TESTABLE"] * 2
    assert asyncio.run(write_test(ask, *args)) is None
    assert replies == []


def test_a_failed_test_is_sent_back_with_the_reason():
    asked = []

    async def ask(messages):
        asked.append(messages)
        return block(CODE)

    args = ("httpx", "Follows redirects.", "will follow", "No longer.")
    assert asyncio.run(write_test(ask, *args)) == CODE
    asyncio.run(write_test(ask, *args, problem=(CODE, "in 0.19.0: TypeError")))
    first, second = asked
    assert len(first) == 2 and "Follows redirects." not in first[0]["content"]
    assert CODE in second[2]["content"] and "TypeError" in second[3]["content"]


# ---------- JavaScript ----------

JS = """import http from "node:http";

export async function old_behaviour() {
  return true;
}

function new_behaviour() {
  return false;
}
"""


def js(code):
    return f"```javascript\n{code}```"


def test_javascript_is_taken_out_without_its_exports():
    assert parse_js_test("Here:\n" + js(JS)) == JS.replace("export ", "")


@pytest.mark.parametrize(
    "raw",
    [
        "NOT TESTABLE",
        js(JS) + js(JS),
        js(JS.replace("new_behaviour", "newBehaviour")),
        js(JS.replace("old_behaviour()", "old_behaviour(x)")),
        js(JS + "function new_behaviour() {}\n"),
        js(JS + "/" * 4000),
        block(JS),
    ],
)
def test_other_javascript_is_not_a_test(raw):
    assert parse_js_test(raw) is None


def test_a_javascript_package_gets_a_javascript_test():
    asked, replies = [], ["NOT TESTABLE", js(JS)]

    async def ask(messages):
        asked.append(messages)
        return replies.pop(0)

    problem = ("old code", "why")
    args = ("npm:express", "Claim.", "Words.", "Change.", problem)
    assert asyncio.run(write_test(ask, *args))
    text = "\n".join(m["content"] for m in asked[-1])
    assert "PACKAGE: express\n" in text and "```javascript\nold code```" in text
    assert "python" not in text.lower()
