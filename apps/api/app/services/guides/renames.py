"""Finds names that a release note calls renamed, and statements that still use them.
No model is asked, so the same texts always give the same answer.

A model that reads a long note can pass over one line of a list. But a rename does not
prove that the old name stopped working: many projects keep it for some releases. So
this only says that a sentence needs a look, never that it is wrong.

"X instead of Y" is left out on purpose. It is the most common wording in release notes
and is nearly always about behaviour, not about a name."""

import re
from dataclasses import dataclass

from app.services.guides.examples import is_claim

MIN_CHARS = 4
MAX_LINE_CHARS = 300

_LINK = re.compile(r"\[([^\[\]]*)\]\([^()\s]*(?:\([^()\s]*\)[^()\s]*)*\)")
_ROLE = re.compile(r"(?::[\w:]+:|\{[\w:]+\})(?=`)")
_ITEM = re.compile(r"\n\s*\n|\n(?=\s*(?:[-*+]|\d+\.)\s)")
_MARK = r"`+([^`\n]+)`+"
_GAP = r"[^`.;:]"  # inside one part of a sentence
_FORMS = [
    # (pattern, which group is the old name, which one the new)
    (rf"{_MARK} *(?:→|->|=>) *{_MARK}", 1, 2),
    (
        rf"\brenam\w+\b{_GAP}{{0,40}}{_MARK}{_GAP}{{0,30}} to {_GAP}{{0,12}}{_MARK}",
        1,
        2,
    ),
    (rf"{_MARK}{_GAP}{{0,40}}\brenamed (?:to )?{_GAP}{{0,12}}{_MARK}", 1, 2),
    (rf"{_MARK}{_GAP}{{0,30}}\breplaced by {_GAP}{{0,12}}{_MARK}", 1, 2),
    (rf"{_MARK} (?:replaces|replaced) (?:the )?{_MARK}", 2, 1),
    (rf"\b[Rr]emoved? {_GAP}{{0,20}}{_MARK}{_GAP}{{0,30}} in favou?r of {_MARK}", 1, 2),
]
_NOW = re.compile(rf"{_MARK}(?: \w+)? (?:is|are) now (?:called )?{_MARK}")
# Rename `make_parser`'s `strict` to `careful`: owner, old name, new name.
_OWNED = re.compile(
    rf"\brenam\w+\b{_GAP}{{0,40}}{_MARK}(?: function| method| class)?(?:'s)? {_MARK}"
    rf"{_GAP}{{0,30}} to {_GAP}{{0,12}}{_MARK}",
    re.IGNORECASE,
)
_PATTERNS = [(re.compile(p, re.IGNORECASE), old, new) for p, old, new in _FORMS]

_WHOLE_NAME = re.compile(r"(?:--?|[@.])?[A-Za-z_][\w-]*(?:\.[A-Za-z_][\w-]*)*")
_VALUES = {"none", "true", "false", "null", "undefined", "nan"}
_SPECIAL = re.compile(r"[._-]|[a-z][A-Z]|^[A-Z]{3}")  # no word of a normal sentence


@dataclass(frozen=True)
class Rename:
    old: str
    new: str
    line: str  # the words of the note that say so
    owner: str | None = None  # `owner` `old` renamed: only the one that belongs to it


def _name(marked: str) -> str | None:
    """`chalk.Instance()` is chalk.Instance. Values and whole calls are no names."""
    text = re.sub(r"\(\)$|=$", "", marked.strip()).lstrip("~")
    if not _WHOLE_NAME.fullmatch(text) or text.lower() in _VALUES:
        return None
    return text if len(text.strip("-_.@")) >= MIN_CHARS else None


def _words(name: str) -> set[str]:
    parts = re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])", name)
    return {p.lower() for p in parts if len(p) >= MIN_CHARS}


def find_renames(note: str) -> list[Rename]:
    """What a release note calls renamed, in its order, each old name once."""
    found: dict[tuple[str, str | None], Rename] = {}
    for item in _ITEM.split(note):
        words = " ".join(item.split())  # as the note says it, for the proof
        line = " ".join(_ROLE.sub("", _LINK.sub(r"\1", item)).split())
        pairs = []
        for pattern, old, new in _PATTERNS:
            for m in pattern.finditer(line):
                pairs.append((m.start(), m[old], m[new], None))
        for m in _NOW.finditer(line):
            # "`timeout` is now `Timeout`" may be a type or a value. A new name
            # nearly always keeps a word of the old one.
            if _words(m[1]) & _words(m[2]):
                pairs.append((m.start(), m[1], m[2], None))
        for m in _OWNED.finditer(line):
            pairs.append((m.start(), m[2], m[3], m[1]))
        for _, marked_old, marked_new, owner in sorted(pairs, key=lambda p: p[0]):
            old, new = _name(marked_old), _name(marked_new)
            if not old or not new or old == new:
                continue
            at = max(words.find(old) - 100, 0) if len(words) > MAX_LINE_CHARS else 0
            quote = words[at : at + MAX_LINE_CHARS].strip(" -*+")
            owned = _name(owner) if owner else None
            found.setdefault((old, owned), Rename(old, new, quote, owned))
    return list(found.values())


def _uses(name: str, text: str, code: bool) -> bool:
    """If a text uses this name. A normal word such as `signal` counts only where it is
    marked as code, or is the name of an argument in an example."""
    end = r"(?![\w-])"
    if _SPECIAL.search(name):  # also as a part of a longer one, like obj.get_name()
        start = "" if name[0] == "." else r"(?<![\w-])"
        return bool(re.search(start + re.escape(name) + end, text))
    exact = r"(?<![\w.-])" + re.escape(name) + end
    if code:
        return bool(re.search(exact + r"\s*[=:(]", text))
    return any(re.search(exact, m) for m in re.findall(r"`+([^`]+)`+", text))


def still_uses(statement: dict, renames: list[Rename]) -> Rename | None:
    """The first rename that a statement does not know yet. The longest name counts:
    `chalk.stderr.supportsColor` is not `chalk.stderr`."""
    code = is_claim(statement["content"])
    texts = [statement["cited"]] if code else [statement["cited"], statement["content"]]
    for rename in sorted(renames, key=lambda r: -len(r.old)):
        for text in texts:
            if not _uses(rename.old, text, code):
                continue
            if rename.owner and not _uses(rename.owner, text, code):
                continue
            if not re.search(
                rf"(?<![\w-]){re.escape(rename.new)}(?![\w-])",
                text.replace(rename.old, " "),
            ):
                return rename
    return None


def doubt_about(rename: Rename) -> dict:
    """What is saved for a statement that uses a renamed name."""
    reason = f"It uses `{rename.old}`, which the note calls renamed to `{rename.new}`."
    return {"verdict": "unsure", "quote": rename.line, "reason": reason}
