import asyncio
import json

import pytest

from app.services.guides import section as module
from app.services.guides.compare import Passage
from app.services.guides.fix import LOST_END, UNSURE, FixError, Refused
from app.services.guides.section import (
    MAX_SECTION_CHARS,
    Section,
    Unusable,
    apply_edits,
    cut_out,
    find_section,
    write_edits,
)

TEXT = "The client follows redirects.\n(Up to 20 times.)"
CODE = "```python\n>>> get(url).status\n200\n```"
BLOCKS = ("## Redirects", TEXT, CODE, "- `a`", "- `b`")
SECTION = Section(BLOCKS, 1)
FOUND = {"verdict": "wrong", "quote": "Off now.", "reason": None}
RIGHT = '{"why": "Fits.", "answer": "right"}'


def edits(*found) -> str:
    return json.dumps({"edits": list(found)})


def swap(block, find, replace):
    return {"block": block, "find": find, "replace": replace}


FIRST = swap(2, "follows redirects", "does not follow redirects")


def passages(*texts):
    return [Passage(t) for t in texts]


def test_a_section_goes_from_its_heading_to_the_next_one():
    guide = passages("# A", "one", *BLOCKS, "Next\n====", "last")
    assert find_section("client follows\nredirects.", guide) == SECTION
    assert find_section("last", guide) == Section(("Next\n====", "last"), 1)
    assert find_section("## Redirects", guide) == Section(BLOCKS, 0)


def test_no_section_without_one_clear_place():
    assert find_section("a", passages("a", "a")) is None
    assert find_section("x", passages("a")) is None
    assert find_section(" ", passages("a")) is None


def test_a_very_long_section_is_cut_around_the_words():
    long = "x" * (MAX_SECTION_CHARS // 3)
    found = find_section("words", passages(*[long] * 5, "words", *[long] * 5))
    assert found.blocks[found.at] == "words"
    assert sum(map(len, found.blocks)) <= MAX_SECTION_CHARS
    assert 0 < found.at < len(found.blocks) - 1  # it sees both sides


def test_only_the_named_words_change():
    raw = edits(FIRST, swap(3, "200", "301"))
    blocks = apply_edits(raw, SECTION, "")
    assert blocks[1] == TEXT.replace("follows", "does not follow")
    assert blocks[2] == CODE.replace("200", "301")
    place, new = cut_out(SECTION, blocks)
    assert place.text == f"{TEXT}\n\n{CODE}" and new == "\n\n".join(blocks[1:3])
    assert place.before == "## Redirects" and place.after == "- `a`\n- `b`"


@pytest.mark.parametrize(
    "raw",
    [
        "no",
        "[]",
        '{"edits": 5}',
        '{"edits": ["x"]}',
        edits({"block": 2}),
        edits(swap(2, "follows", None)),
        edits(swap(0, "a", "b")),
        edits(swap(9, "a", "b")),
        edits(swap(2, "not there", "b")),
        edits(swap(2, "e", "b")),  # more than once
        edits(swap(2, " ", "b")),
        edits(swap(3, "200", "301")),  # the wrong statement itself stays
        edits(swap(2, "client", "client\n")),
        edits(swap(2, "client", "client (http://bad.example)")),
        edits(*[FIRST] * 7),
    ],
)
def test_edits_that_cannot_be_used(raw):
    with pytest.raises(Unusable):
        apply_edits(raw, SECTION, "")


def test_an_address_from_the_release_note_is_fine():
    raw = edits(swap(2, "client", "client (https://a.example/x)"))
    assert "a.example" in apply_edits(raw, SECTION, "See https://a.example/x.")[1]


def test_a_removed_block_is_shown_with_its_neighbour():
    blocks = apply_edits(edits({"block": 2, "remove": True}), SECTION, "")
    place, new = cut_out(SECTION, blocks)
    assert place.text == f"## Redirects\n\n{TEXT}" and new == "## Redirects"
    first = Section(("wrong", "next"), 0)
    place, new = cut_out(first, ["", "next"])
    assert (place.text, new) == ("wrong\n\nnext", "next")
    with pytest.raises(FixError, match="whole section"):
        cut_out(Section(("wrong",), 0), [""])


def test_only_the_named_words_are_removed():
    raw = edits({"block": 2, "find": "(Up to 20 times.)", "remove": True})
    assert apply_edits(raw, SECTION, "")[1] == "The client follows redirects."


def test_edits_far_from_the_statement_are_left_out():
    apart = Section(("wrong", "x" * 2000, "wrong too"), 0)
    place, new = cut_out(apart, ["right", "x" * 2000, "right too"])
    assert (place.text, new) == ("wrong", "right") and len(place.parts) == 1
    with pytest.raises(FixError, match="too long"):
        cut_out(Section(("x" * 2001,), 0), ["y"])


def test_indented_code_stays_where_it_was():
    section = Section(("Example::", "    >>> a()\n    1"), 1)
    blocks = apply_edits(edits(swap(2, "1", "2\n>>> b()\n3")), section, "")
    assert blocks[1] == "    >>> a()\n    2\n    >>> b()\n    3"


def run(*replies, section=SECTION, found=FOUND):
    left, asked = list(replies), []

    async def ask(messages):
        asked.append(list(messages))
        return left.pop(0)

    try:
        answer = asyncio.run(write_edits(ask, section, TEXT, "c", found, "Off now."))
    except FixError as exc:
        answer = exc
    return answer, asked


@pytest.mark.parametrize(
    ("second", "warning"), [(RIGHT, None), ('{"answer": "unsure"}', UNSURE)]
)
def test_the_second_look_reads_only_what_changed(second, warning):
    (place, new, found), asked = run(edits(FIRST), second)
    assert (place.text, found) == (TEXT, warning) and "does not follow" in new
    for part in ("[2]\nThe client", CODE, "(block 2)", "Off now."):
        assert part in asked[0][1]["content"]
    assert (
        CODE not in asked[1][1]["content"]
    )  # another wrong sentence has its own alarm


def test_unusable_edits_get_one_more_try():
    answer, asked = run(edits(swap(2, "nope", "x")), edits(FIRST), RIGHT)
    assert answer[2] is None and "is not in that block" in asked[1][-1]["content"]
    answer, asked = run("no", "no")
    assert isinstance(answer, Unusable) and len(asked) == 2


def test_a_section_that_is_still_wrong_is_refused():
    answer, _ = run(edits(FIRST), '{"answer": "wrong"}')
    assert isinstance(answer, Refused) and "does not follow" in answer.new


def test_a_cut_off_block_is_warned_about():
    (_, _, warning), _ = run(edits(swap(2, "20 times.)", "5 times")), RIGHT)
    assert warning == LOST_END


def test_only_an_unproven_alarm_may_be_called_still_right():
    for verdict, allowed in (("wrong", False), ("unsure", True)):
        answer, asked = run(edits(), found=FOUND | {"verdict": verdict})
        assert "still right" in str(answer)
        assert (module.MAYBE_RIGHT in asked[0][0]["content"]) is allowed
