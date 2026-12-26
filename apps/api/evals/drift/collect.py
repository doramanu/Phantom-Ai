"""Fills in what changed for each new case, straight from the projects' own history:

    uv run python -m evals.drift.collect FOLDER_WITH_CLONES [--case ID]

A case file is written with its statements only. This adds `changes`: the release note,
and every edit of a passage that a statement quotes. It also stops when a quote is not
in the old guide word for word, so no quote can be made up or remembered wrongly."""

import argparse
import json
from pathlib import Path

from app.services.guides.compare import flat
from evals.drift.candidates import PROJECTS, git, note_of
from evals.drift.cases import GROUPS

SAME_PASSAGE = 0.5  # share of common words that makes two passages versions of one


class QuoteError(ValueError):
    pass


def passages(text: str) -> list[str]:
    """Blocks between blank lines."""
    blocks, block = [], []
    for line in [*text.splitlines(), ""]:
        if line.strip():
            block.append(line)
        elif block:
            blocks.append("\n".join(block))
            block = []
    return blocks


def passage_with(text: str, quote: str) -> str:
    """The fewest neighbouring blocks that hold the whole quote."""
    blocks, quote = passages(text), flat(quote)
    for size in range(1, 7):
        for start in range(len(blocks) - size + 1):
            joined = "\n\n".join(blocks[start : start + size])
            if quote in flat(joined):
                return joined
    raise QuoteError(f"not in the old guide: {quote[:80]}")


def _alike(a: str, b: str) -> float:
    first, second = set(a.lower().split()), set(b.lower().split())
    return 2 * len(first & second) / (len(first) + len(second) or 1)


def edit_of(old: str, new: str, quote: str) -> tuple[str, str] | None:
    """(before, after) when the quoted passage was edited, None when it still stands.
    `after` is empty when nothing in the new guide resembles it."""
    before = passage_with(old, quote)
    if flat(quote) in flat(new):
        return None
    size = before.count("\n\n") + 1
    blocks = passages(new)
    spans = ["\n\n".join(blocks[i : i + size]) for i in range(len(blocks))]
    best = max(spans, key=lambda span: _alike(before, span), default="")
    return before, best if _alike(before, best) >= SAME_PASSAGE else ""


def file_at(repo: Path, tag: str, path: str) -> str:
    """Empty when the file does not exist in that version."""
    if not git(repo, "ls-tree", "--name-only", tag, path).strip():
        return ""
    return git(repo, "show", f"{tag}:{path}")


def changes_of(case: dict, folder: Path, projects: dict = PROJECTS) -> list[dict]:
    repo, notes = folder / case["project"], projects[case["project"]][1]
    version = case["new"].split("-")[-1].removeprefix("v")
    text = git(repo, "show", f"HEAD:{notes}")
    # A tag 3.7 may have the heading 3.7.0.
    note = note_of(text, version) or note_of(text, f"{version}.0")
    if not note:
        raise QuoteError(f"{case['id']}: no release note")
    changes = [{"path": notes, "before": "", "after": note}]
    files: dict[str, tuple[str, str]] = {}
    for fact in case["facts"]:
        path = fact["path"]
        if path not in files:
            moved = case.get("moved", {}).get(path, path)
            files[path] = (
                file_at(repo, case["old"], path),
                file_at(repo, case["new"], moved),
            )
        try:
            edit = edit_of(*files[path], fact["cited"])
        except QuoteError as exc:
            raise QuoteError(f"{case['id']}/{fact['id']} {path}: {exc}") from None
        if edit:
            change = {"path": path, "before": edit[0], "after": edit[1]}
            if change not in changes:
                changes.append(change)
    return changes


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--case", action="append")
    args = parser.parse_args()
    problems = []
    for group in ("practice", "exam"):
        for path in sorted(GROUPS[group].glob("*.json")):
            case = json.loads(path.read_text(encoding="utf-8"))
            if args.case and case["id"] not in args.case:
                continue
            try:
                case["changes"] = changes_of(case, args.folder)
            except QuoteError as exc:
                problems.append(str(exc))
                continue
            text = json.dumps(case, indent=2, ensure_ascii=False) + "\n"
            path.write_text(text, encoding="utf-8", newline="\n")
            print(f"{case['id']}: {len(case['changes']) - 1} quoted passages edited")
    if problems:
        raise SystemExit("\n".join(problems))


if __name__ == "__main__":
    main()
