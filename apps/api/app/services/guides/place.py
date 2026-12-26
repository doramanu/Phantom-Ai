"""Where a quoted text stands in its guide, so that it can be corrected in its place.

In the pilot (docs/PILOT_RESULTS.md) most bad corrections were true but did not fit the
lines around them, because the model saw only the quoted words."""

import re
from dataclasses import dataclass

from app.services.guides.compare import Passage, flat
from app.services.guides.examples import is_example

MAX_TEXT_CHARS = 1200  # a longer passage is not rewritten as a whole
AROUND_CHARS = 600
PASSAGES_AROUND = 3


@dataclass(frozen=True)
class Place:
    text: str  # what gets replaced
    before: str = ""  # what stays, above and below it
    after: str = ""
    # The changed blocks in it, each with its new text, when there are several.
    parts: tuple[tuple["Place", str], ...] = ()


def _end(text: str) -> str:
    return text if len(text) <= AROUND_CHARS else "..." + text[-AROUND_CHARS:]


def _start(text: str) -> str:
    return text if len(text) <= AROUND_CHARS else text[:AROUND_CHARS] + "..."


def _exact(words: str, passage: str) -> str:
    """The quoted lines as they stand in a long block of code. A quote is saved as one
    line, and code cannot be put back like that."""
    found = re.search(r"\s+".join(map(re.escape, words.split())), passage)
    start = passage.rfind("\n", 0, found.start()) + 1
    end = passage.find("\n", found.end())
    return passage[start : end if end >= 0 else None]


def find_place(cited: str, passages: list[Passage]) -> Place:
    """The whole passage with the quoted text, and its neighbours. Only the quoted text
    itself when it is not in the guide, or in more than one passage."""
    words = flat(cited)
    found = [n for n, p in enumerate(passages) if words and words in flat(p.text)]
    if len(found) != 1:
        return Place(cited)
    number, passage = found[0], passages[found[0]].text
    if len(passage) > MAX_TEXT_CHARS:
        if is_example(passage):
            text = _exact(words, passage)
            before, _, after = passage.partition(text)
            return Place(text, _end(before.strip("\n")), _start(after.strip("\n")))
        before, _, after = flat(passage).partition(words)
        return Place(cited, _end(before.strip()), _start(after.strip()))
    above = [p.text for p in passages[max(0, number - PASSAGES_AROUND) : number]]
    below = [p.text for p in passages[number + 1 : number + 1 + PASSAGES_AROUND]]
    if not any(text.startswith("#") for text in above):
        headings = [p.text for p in passages[:number] if p.text.startswith("#")]
        above = headings[-1:] + above
    return Place(passage, _end("\n\n".join(above)), _start("\n\n".join(below)))
