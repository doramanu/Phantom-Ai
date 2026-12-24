"""Looks for an outdated name in the rest of a guide. No model.

A model that judges statements one by one can call a name outdated in one sentence and
accept it in the next example. Once a release test has shown that the old way stopped
working, a name that was replaced is known, and code can find it everywhere."""

import re

from app.services.guides.examples import is_claim

_NAME = re.compile(r"(?<![\w-])-{0,2}[A-Za-z_]\w*(?:-\w+)*")
_COMMENT = re.compile(r"(?m)(?:^|\s)(?:#|//) .*$|^\s*\"{3}[\s\S]*?\"{3}")
_FUNCTION = re.compile(r"(?m)^(?:async +)?(?:def|function) +(\w+)")
_MARKED = re.compile(r"`+([^`]+)`+")
_SPECIAL = re.compile(r"_|-|[a-z][A-Z]|^[A-Z]{3}")  # no word of a normal sentence
MIN_CHARS = 4
MAX_LINE_CHARS = 300


def _names(text: str) -> set[str]:
    return {n for n in _NAME.findall(text) if len(n.strip("-_")) >= MIN_CHARS}


def _as_code(text: str) -> set[str]:
    """The names in a text that mean code, and are not just words."""
    marked = _names(" ".join(_MARKED.findall(text)))
    return marked | {n for n in _names(text) if _SPECIAL.search(n)}


def _bodies(code: str) -> dict[str, str]:
    code = _COMMENT.sub("", code)
    starts = [*_FUNCTION.finditer(code)]
    ends = [*(m.start() for m in starts), len(code)][1:]
    return {m[1]: code[m.end() : end] for m, end in zip(starts, ends, strict=False)}


def used(statement: dict) -> set[str]:
    """The names of the software that a statement uses."""
    if is_claim(statement["content"]):
        return _names(statement["cited"])
    return _as_code(statement["cited"]) | _as_code(statement["content"])


def replaced(statement: dict, code: str, change: str) -> dict[str, tuple[str, str]]:
    """{old name: (new name, the line of the change with both)}. The old one is used by
    the statement, and its release test needed it only for the old behaviour and the new
    one only for the new. A name that is just missing in a test proves nothing."""
    bodies = _bodies(code)
    if not {"old_behaviour", "new_behaviour"} <= bodies.keys():
        return {}
    before, after = _names(bodies["old_behaviour"]), _names(bodies["new_behaviour"])
    found = {}
    for line in change.splitlines():
        names = _as_code(line)
        new = sorted(names & (after - before))
        for old in names & (before - after) & used(statement):
            if len(new) == 1:
                found.setdefault(old, (new[0], line.strip(" -*\t")[:MAX_LINE_CHARS]))
    return found


def still_using(statement: dict, names: dict[str, tuple[str, str]]) -> str | None:
    """The outdated name a statement uses. One that knows the new name is left alone."""
    here = used(statement)
    return next(
        (n for n in sorted(names) if n in here and names[n][0] not in here), None
    )


def search(
    confirmed: list[tuple[dict, str, str]], others: list[dict], change: str
) -> list[tuple[dict, str, str]]:
    """The other statements that use a replaced name: (statement, quote, reason).
    `confirmed` has the statements that a test proved wrong, with their test and the
    first release in which they are wrong."""
    names, since = {}, {}
    for statement, code, release in confirmed:
        for old, new in replaced(statement, code, change).items():
            names.setdefault(old, new)
            since.setdefault(old, release)
    return [
        (
            statement,
            names[old][1],
            f"It uses `{old}`. A test of another statement showed that "
            f"`{names[old][0]}` has taken its place since {since[old]}.",
        )
        for statement in others
        if (old := still_using(statement, names))
    ]
