"""Code examples in a guide, as statements. No model: when one was asked to list what a
guide claims, it left out 35 of 42 examples, and readers copy those first."""

import re

from app.services.guides.compare import Passage, flat
from app.services.guides.rst import is_block, is_directive

_FENCE = re.compile(r"(`{3,}|~{3,})\s*([\w+-]*)")
_NO_CODE = {"mermaid", "math", "diff"}
_ONLY_NAMES = re.compile(r"(>>> |\.\.\. )?(import|from)\s")  # an import promises little
CLAIM = "This code example works as shown: "
PART = "This part of a code example works as shown: "
MAX_CHARS = 250  # of code in one statement; the database allows 300 with the claim
MIN_CHARS = 12


def is_example(text: str) -> bool:
    marked = text.startswith(("```", "~~~", ">>> "))
    return marked or is_block(text) or is_directive(text)


def _code(text: str) -> list[str]:
    """The lines of the example, without the marks around it."""
    lines = text.splitlines()
    if mark := _FENCE.match(lines[0]):
        if mark[2].lower() in _NO_CODE:
            return []
        lines = lines[1:]
        if lines and lines[-1].strip().startswith(mark[1]):
            lines = lines[:-1]
    return [line.strip() for line in lines if line.strip()]


def _parts(lines: list[str]) -> list[str]:
    """Whole lines together, as many as fit in one statement."""
    parts = [""]
    for line in lines:
        if parts[-1] and len(parts[-1]) + 1 + len(line) > MAX_CHARS:
            parts.append("")
        parts[-1] = f"{parts[-1]} {line}".strip()
    return parts


def examples(passage: Passage) -> list[dict]:
    """One statement for a short example, more for a long one. Each quotes its lines
    exactly, so it can be followed and corrected like any other statement."""
    if not is_example(passage.text) or is_directive(passage.text):
        return []
    lines = _code(passage.text)
    if all(_ONLY_NAMES.match(line) for line in lines):
        return []
    parts = [p for p in map(flat, _parts(lines)) if len(p) >= MIN_CHARS]
    if any(line.startswith(">>> ") for line in lines):
        parts = [p for p in parts if ">>> " in p]  # printed output alone says nothing
    claim = CLAIM if len(parts) == 1 else PART
    return [
        {"content": claim + p[:MAX_CHARS], "cited": p, "page": passage.page}
        for p in parts
    ]


def is_claim(content: str) -> bool:
    """If a statement was made from a code example."""
    return content.startswith((CLAIM, PART))
