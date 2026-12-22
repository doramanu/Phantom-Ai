"""What changed between two versions of a guide. Plain code, no model: the same
two versions always give the same answer.

A guide is cut into passages (a paragraph, list item, heading or code block). Those
with identical text in both versions are unchanged, even if they moved. The rest are
paired up when they are similar enough to be the same passage, edited."""

import re
from collections import Counter
from dataclasses import dataclass
from difflib import SequenceMatcher

from app.services.rag.extract import Page, file_extension

MAX_PASSAGE_CHARS = 2000
SIMILAR = 0.5  # share of words two passages must have in common to be "edited"
MAX_PAIRS = 250_000  # above this, skip pairing instead of blocking the server

_FENCE = re.compile(r"\s*(```|~~~)")
_STARTS_PASSAGE = re.compile(r"\s*(#{1,6}\s|[-*+]\s|\d{1,3}[.)]\s)")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class Passage:
    text: str
    page: int | None = None


@dataclass(frozen=True)
class Change:
    kind: str  # "edited" | "added" | "removed"
    before: Passage | None
    after: Passage | None


@dataclass(frozen=True)
class Comparison:
    changes: list[Change]
    unchanged: int


def flat(text: str) -> str:
    return " ".join(text.split())


def _is_code(text: str) -> bool:
    return bool(_FENCE.match(text))


def _key(passage: Passage) -> str:
    # Line wrapping does not matter in prose, but it does in code.
    return passage.text if _is_code(passage.text) else flat(passage.text)


def _blocks(text: str) -> list[str]:
    """Paragraphs, headings, list items and whole code blocks."""
    blocks: list[list[str]] = [[]]
    fence = None
    for line in text.splitlines():
        mark = _FENCE.match(line)
        if fence:
            blocks[-1].append(line)
            if mark and mark.group(1) == fence:
                fence = None
                blocks.append([])
        elif mark:
            fence = mark.group(1)
            blocks.append([line])
        elif not line.strip():
            blocks.append([])
        elif _STARTS_PASSAGE.match(line):
            blocks.append([line])
            if line.lstrip().startswith("#"):
                blocks.append([])
        else:
            blocks[-1].append(line)
    return ["\n".join(b).strip() for b in blocks]


def _shorten(block: str) -> list[str]:
    """Cuts an over-long block at every line or sentence. Cutting at fixed lengths
    would shift every later piece after one small edit."""
    if len(block) <= MAX_PASSAGE_CHARS:
        return [block]
    parts = block.splitlines() if _is_code(block) else _SENTENCE_END.split(block)
    size = MAX_PASSAGE_CHARS
    return [p[i : i + size] for p in parts for i in range(0, len(p), size)]


def split_passages(filename: str, pages: list[Page]) -> list[Passage]:
    ext = file_extension(filename)
    found = []
    for page in pages:
        if ext == ".pdf":  # lines are only visual there, so sentences are the unit
            blocks = _SENTENCE_END.split(flat(page.text))
        elif ext == ".docx":  # one line per paragraph
            blocks = page.text.splitlines()
        else:
            blocks = _blocks(page.text)
        for block in blocks:
            found += [Passage(p.strip(), page.number) for p in _shorten(block)]
    return [p for p in found if p.text]


def _words(passage: Passage) -> set[str]:
    return set(re.findall(r"\w+", passage.text.lower()))


def _leftover(passages: list[Passage], common: Counter) -> list[tuple[int, Passage]]:
    """Passages (with their position) that have no identical twin."""
    left, rest = Counter(common), []
    for position, passage in enumerate(passages):
        if left[_key(passage)] > 0:
            left[_key(passage)] -= 1
        else:
            rest.append((position, passage))
    return rest


def _pair(removed: list, added: list, old_size: int, new_size: int) -> dict[int, int]:
    """{index in added: index in removed} for passages that look like edits."""
    if len(removed) * len(added) > MAX_PAIRS:
        return {}
    old_words = [_words(p) for _, p in removed]
    new_words = [_words(p) for _, p in added]
    options = []
    for a, (new_at, _) in enumerate(added):
        for r, (old_at, _) in enumerate(removed):
            total = len(new_words[a]) + len(old_words[r])
            shared = len(new_words[a] & old_words[r])
            if total and (score := 2 * shared / total) >= SIMILAR:
                distance = abs(new_at / new_size - old_at / old_size)
                options.append((-score, distance, a, r))
    pairs: dict[int, int] = {}
    used = set()
    for *_, a, r in sorted(options):
        if a not in pairs and r not in used:
            pairs[a] = r
            used.add(r)
    return pairs


def compare(old: list[Passage], new: list[Passage]) -> Comparison:
    common = Counter(map(_key, old)) & Counter(map(_key, new))
    removed, added = _leftover(old, common), _leftover(new, common)
    pairs = _pair(removed, added, len(old) or 1, len(new) or 1)

    placed = []  # (how far into the guide, change)
    for a, (position, passage) in enumerate(added):
        before = removed[pairs[a]][1] if a in pairs else None
        kind = "edited" if before else "added"
        placed.append((position / len(new), Change(kind, before, passage)))
    edited = set(pairs.values())
    for r, (position, passage) in enumerate(removed):
        if r not in edited:
            placed.append((position / len(old), Change("removed", passage, None)))
    placed.sort(key=lambda item: item[0])
    return Comparison([change for _, change in placed], common.total())


def word_changes(before: str, after: str) -> list[dict]:
    """The edited passage as pieces marked same, removed or added."""
    old, new = re.findall(r"\S+\s*", before), re.findall(r"\S+\s*", after)
    matcher = SequenceMatcher(
        None, [w.strip() for w in old], [w.strip() for w in new], autojunk=False
    )
    pieces = []
    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        if op == "equal":
            pieces.append({"op": "same", "text": "".join(new[j1:j2])})
            continue
        if i2 > i1:
            pieces.append({"op": "removed", "text": "".join(old[i1:i2])})
        if j2 > j1:
            pieces.append({"op": "added", "text": "".join(new[j1:j2])})
    for piece in pieces[:-1]:  # the last word of a passage has no space after it
        if not piece["text"][-1].isspace():
            piece["text"] += " "
    return pieces
