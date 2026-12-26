"""Code in .rst guides, from the file to the corrected file."""

import asyncio
import json

import pytest

from app.services.guides.compare import Passage, flat
from app.services.guides.example_test import session
from app.services.guides.examples import examples, is_example
from app.services.guides.fix import FixError, Refused, write_fix
from app.services.guides.github_pr import replace_once
from app.services.guides.place import find_place
from app.services.guides.rst import (
    is_block,
    is_directive,
    split_guide,
    with_indent,
    word_changes,
)
from app.services.guides.spoken import speakable
from app.services.rag.extract import Page

GUIDE = """\
Quickstart
==========

A small app::

    from web import App

    app = App(debug=True)

Then start it.

.. code-block:: python
   :linenos:

   app.run()

   app.stop()

Sessions
~~~~~~~~

A session keeps its cookies.

.. note::

    A note is normal text.

    >>> web.get(url, follow=False)
    301

.. code-block:: diff

    - old line of code
    + new line of code

The end.
"""


def texts(guide=GUIDE, name="guide.rst"):
    return [p.text for p in split_guide(name, [Page(None, guide)])]


def test_a_block_of_code_stays_together_and_keeps_its_indentation():
    found = texts()
    assert "    from web import App\n\n    app = App(debug=True)" in found
    assert "   app.run()\n\n   app.stop()" in found
    assert "    >>> web.get(url, follow=False)\n    301" in found
    assert ".. code-block:: python\n   :linenos:" in found


def test_everything_else_is_normal_text_and_nothing_is_lost():
    found = texts()
    for sentence in ("A small app::", "Then start it.", "A note is normal text."):
        assert sentence in found
    # In Markdown, this line under a heading would start a block of code.
    assert "Sessions\n~~~~~~~~" in found
    assert "A session keeps its cookies." in found
    assert flat(" ".join(found)) == flat(GUIDE)


def test_only_rst_guides_are_read_like_this():
    assert not any(is_block(t) for t in texts(name="guide.md"))


def test_which_passages_become_examples():
    made = [e["cited"] for t in texts() for e in examples(Passage(t))]
    assert made == [
        "from web import App app = App(debug=True)",
        "app.run() app.stop()",
        ">>> web.get(url, follow=False) 301",
    ]
    # Neither is sent to the model as if it were a sentence.
    assert is_example(".. code-block:: python") and is_directive(
        ".. code:: diff\n\n  a"
    )
    assert not is_example(".. note:: This is text.")


def test_a_very_long_block_is_cut_between_its_parts():
    parts = "\n\n".join(f"    call_{n}({'x' * 90})" for n in range(40))
    found = texts(f"Long::\n\n{parts}\n")
    assert len(found) == 41 and all(is_block(t) for t in found[1:])


def corrected(guide, cited, new, answer="right"):
    place = find_place(cited, split_guide("guide.rst", [Page(None, guide)]))
    seen = []

    async def ask(messages):
        seen.append(messages[-1]["content"])
        if len(seen) == 1:
            return json.dumps({"new_text": new})
        return json.dumps({"answer": answer})

    text, _ = asyncio.run(write_fix(ask, place, cited, "c", {"verdict": "wrong"}, ""))
    return replace_once(guide, place.text, text), seen[0]


NEW = "from web import App\n\napp = App(\n    debug=False,\n)"


@pytest.mark.parametrize("new", [NEW, f"```python\n{NEW}\n```"])
def test_a_correction_lands_in_the_guide_with_its_indentation(new):
    after, asked = corrected(GUIDE, "from web import App app = App(debug=True)", new)
    # The model works on normal code.
    assert "TEXT:\nfrom web import App\n\napp = App(debug=True)\n\n" in asked
    assert after == GUIDE.replace(
        "    app = App(debug=True)", "    app = App(\n        debug=False,\n    )"
    )


@pytest.mark.parametrize("count", [70, 200])  # one long block, and one that is cut
def test_an_example_of_a_long_block_keeps_its_lines(count):
    many = "\n".join(f"    >>> f({n})\n    {n}" for n in range(count))
    guide = f"Many::\n\n{many}\n"
    after, _ = corrected(guide, ">>> f(50) 50", ">>> f(50)\n51")
    assert after == guide.replace("f(50)\n    50", "f(50)\n    51")


def test_a_refused_or_far_too_long_block():
    cited = "from web import App app = App(debug=True)"
    with pytest.raises(Refused) as refused:
        corrected(GUIDE, cited, NEW, "wrong")
    assert refused.value.new.startswith("    from web")
    deep = GUIDE.replace("    ", " " * 90)
    with pytest.raises(FixError, match="too long"):
        corrected(deep, cited, "\n".join(["from web import App", *["a = 1"] * 24]))


def test_blocks_are_shown_as_code_run_as_code_and_never_read_aloud():
    old = "    >>> f(1)\n    2"
    words = word_changes(old, "    >>> f(1)\n    3")
    assert "".join(w["text"] for w in words if w["op"] != "removed") == (
        "```\n>>> f(1)\n3\n```"
    )
    assert word_changes("A text", "A word")[0] == {"op": "same", "text": "A "}
    assert session(old) == ">>> f(1)\n2\n"
    assert speakable("    x = 1") is None
    assert with_indent("Text", "Old text") == "Text"
