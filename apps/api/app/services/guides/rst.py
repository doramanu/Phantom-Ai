"""Finds the code in a reStructuredText guide (.rst).

There, code has no marks around it: it is indented under a line that ends with "::" or
under a directive. Cutting it like normal text took every block with an empty line apart
and sent the pieces to the model as sentences."""

import re
from textwrap import dedent, indent

from app.services.guides import compare
from app.services.guides.compare import MAX_PASSAGE_CHARS, Passage, split_passages
from app.services.rag.extract import Page, file_extension

_DIRECTIVE = re.compile(r"\s*\.\. ([\w:+-]+)::(?:\s+(\S+))?")
_CODE = re.compile(
    r"code|code-block|sourcecode|doctest|testcode|testoutput|ipython3?|prompt"
    r"|parsed-literal|\w+:(example|run)"
)
# Not for readers, or no code: these stay together with their first line.
_HIDDEN = {"testsetup", "testcleanup", "math", "mermaid", "graphviz", "raw"}
_NO_CODE = {"mermaid", "math", "diff"}
# Under a heading. In Markdown, the same line starts a block of code.
_UNDERLINE = re.compile(r"(?m)^\s*[~`]{3,}\s*$")
_HIDE = str.maketrans("~`", "\ue000\ue001")
_SHOW = str.maketrans("\ue000\ue001", "~`")
_COMMENT = re.compile(r"\s*\.\.(\s|$)")
_OPTION = re.compile(r"\s*:[\w-]+:")


def _indent(line: str) -> int:
    return len(line.expandtabs()) - len(line.expandtabs().lstrip())


def _announces(line: str) -> str | None:
    """ "code" or "hidden", if the block under this line is not normal text."""
    found = _DIRECTIVE.match(line)
    if not found:
        return None
    if found[1] in _HIDDEN:
        return "hidden"
    if not _CODE.fullmatch(found[1]):
        return None
    return "hidden" if (found[2] or "").lower() in _NO_CODE else "code"


def is_directive(text: str) -> bool:
    """If a passage only announces code, or is something that is no example."""
    return bool(text) and _announces(text.splitlines()[0]) is not None


def is_block(text: str) -> bool:
    """If a passage is indented code. All other passages are saved without the spaces
    before their first line."""
    return text[:1] in (" ", "\t")


def _deeper(lines: list[str], at: int, than: int) -> int:
    """The end of the block that starts at `at` and is indented more than `than`."""
    end = at
    for n in range(at, len(lines)):
        if lines[n].strip():
            if _indent(lines[n]) <= than:
                break
            end = n + 1
    return end


def _pieces(text: str) -> list[tuple[str, bool]]:
    """The guide in order, as (text, is it code)."""
    lines = text.splitlines()
    pieces, prose, at = [], [], 0

    def add(start: int, end: int) -> None:
        nonlocal prose
        block = "\n".join(lines[start:end]).strip("\n")
        if block.strip():
            pieces.append(("\n".join(prose), False))
            pieces.append((block, True))
            prose = []

    while at < len(lines):
        line = lines[at]
        if kind := _announces(line):
            start = at + 1
            while start < len(lines) and _OPTION.match(lines[start]):
                start += 1
            end = max(start, _deeper(lines, start, _indent(line)))
            if kind == "hidden":
                add(at, end)
            else:
                add(at, start)
                add(start, end)
            at = end
        elif line.rstrip().endswith("::") and not _COMMENT.match(line):
            prose.append(line)
            end = _deeper(lines, at + 1, _indent(line))
            add(at + 1, end)
            at = max(at + 1, end)
        elif line.lstrip().startswith(">>> "):
            end = at
            while end < len(lines) and lines[end].strip():
                end += 1
            add(at, end)
            at = end
        else:
            prose.append(line)
            at += 1
    return [*pieces, ("\n".join(prose), False)]


def _fitting(block: str) -> list[str]:
    """A very long block is cut at its empty lines, then before each command, and only
    then at every line."""
    parts = [block]
    for cut in (r"\n\s*\n", r"\n(?=\s*>>> )", r"\n"):
        parts = [
            piece
            for p in parts
            for piece in ([p] if len(p) <= MAX_PASSAGE_CHARS else re.split(cut, p))
        ]
    return [p.strip("\n")[:MAX_PASSAGE_CHARS] for p in parts if p.strip()]


def _prose(text: str, page: int | None) -> list[Passage]:
    hidden = _UNDERLINE.sub(lambda line: line[0].translate(_HIDE), text)
    found = split_passages("guide.rst", [Page(page, hidden)])
    return [Passage(p.text.translate(_SHOW), p.page) for p in found]


def split_guide(filename: str, pages: list[Page]) -> list[Passage]:
    """Like split_passages, but in .rst a block of code stays together. It keeps its
    indentation, also in the first line: that is how code is recognised later."""
    if file_extension(filename) != ".rst":
        return split_passages(filename, pages)
    found = []
    for page in pages:
        for text, code in _pieces(page.text):
            if code and is_directive(text):
                found.append(Passage(text.strip()[:MAX_PASSAGE_CHARS], page.number))
            elif code:
                found += [Passage(p, page.number) for p in _fitting(text)]
            else:
                found += _prose(text, page.number)
    return found


def without_indent(text: str) -> str:
    return dedent(text.expandtabs()).strip() if is_block(text) else text


def with_indent(new: str, old: str) -> str:
    """A corrected block, moved to where the old one stood. A model may add marks around
    code that this kind of guide does not have."""
    if not is_block(old):
        return new
    lines = new.strip().splitlines()
    if len(lines) > 2 and lines[0].startswith("```") and lines[-1].strip() == "```":
        lines = lines[1:-1]
    spaces = old[: len(old) - len(old.lstrip(" \t"))]
    return indent(dedent("\n".join(lines)), spaces)


def word_changes(before: str, after: str) -> list[dict]:
    """As in compare, with marks around indented code, so that pages show it as code."""

    def marked(text: str) -> str:
        return f"```\n{without_indent(text)}\n```"

    if is_block(before) and is_block(after):
        before, after = marked(before), marked(after)
    return compare.word_changes(before, after)
