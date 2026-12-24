"""Code examples become statements without a model."""

import pytest

from app.services.guides.compare import Passage, flat
from app.services.guides.examples import CLAIM, MAX_CHARS, PART, examples
from app.services.guides.spoken import speakable
from app.services.guides.statements import make_batches, read_batch

GET = "```pycon\n>>> r = httpx.get(url)\n>>> r.status_code\n200\n```"
PROSE = Passage("Requests are retried three times by default.")


def test_a_short_example_is_one_statement_with_its_exact_lines():
    assert examples(Passage(GET, 4)) == [
        {
            "content": CLAIM + ">>> r = httpx.get(url) >>> r.status_code 200",
            "cited": ">>> r = httpx.get(url) >>> r.status_code 200",
            "page": 4,
        }
    ]


def test_a_long_example_is_cut_between_lines_and_stays_traceable():
    lines = [f"client.configure(option_{n}=True)" for n in range(20)]
    text = "\n".join(["```python", *lines, "```"])
    found = examples(Passage(text))
    assert len(found) > 1
    assert " ".join(s["cited"] for s in found) == " ".join(lines)
    for s in found:
        assert s["content"].startswith(PART) and len(s["content"]) <= 300
        assert len(s["cited"]) <= MAX_CHARS and s["cited"] in flat(text)


def test_one_very_long_line_still_fits_in_the_database():
    [s] = examples(Passage("```\n" + "x" * 1900 + "\n```"))
    assert len(s["content"]) <= 300 and len(s["cited"]) == 1900


@pytest.mark.parametrize(
    "text",
    [
        "A sentence with `code` in it.",
        "```pycon\n>>> import httpx\n```",
        "```python\nfrom httpx import Client\nimport os\n```",
        "```mermaid\ngraph TD; A-->B; B-->C\n```",
        "```\nls\n```",
        "```",
        "```\n```",
    ],
)
def test_what_promises_nothing_is_left_out(text):
    assert examples(Passage(text)) == []


def test_printed_output_alone_is_no_statement():
    text = "```\n>>> r.json()\n" + "\n".join(f'"key {n}": {n},' for n in range(60))
    found = examples(Passage(text + "\n```"))
    assert len(found) == 1 and found[0]["cited"].startswith(">>> r.json()")


async def test_the_model_reads_only_the_text_around_examples():
    seen = []

    async def ask(batch):
        seen.append(batch)
        return [{"content": "Three retries.", "cited": PROSE.text, "page": None}]

    found = await read_batch(ask, [Passage(GET), PROSE])
    assert seen == [[PROSE]]
    assert [s["cited"][:3] for s in found] == [">>>", "Req"]  # as in the guide

    assert len(await read_batch(ask, [Passage(GET)])) == 1
    assert len(seen) == 1  # examples alone cost no question


def test_examples_take_no_room_in_a_question():
    [batch] = make_batches([PROSE, *[Passage(GET)] * 30, PROSE])
    assert len(batch) == 32
    assert make_batches([]) == []


def test_code_is_not_read_aloud():
    assert speakable(CLAIM + "client.get(url)") is None
