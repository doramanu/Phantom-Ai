"""Runs and scores the second study (docs/SECOND_STUDY_PLAN.md):

    uv run python -m evals.drift.second_study --freeze   # lock the code and the cases
    uv run python -m evals.drift.second_study --run      # ask the model what is missing
    uv run python -m evals.drift.second_study            # the result, without any keys

The methods, the questions and the counting are those of the first study. No result is
shown before every method is finished, not even that of a method that needs no model."""

import argparse
import asyncio
import hashlib
import json
import subprocess
from pathlib import Path

from app.core.config import settings
from evals.drift import names, study
from evals.drift.cases import Case, load_cases
from evals.drift.second import CASES, MODEL_KNOWS_UNTIL, OUT

ROOT = Path(__file__).parent.parent.parent
FOLDER = study.SAVED / "second"
FROZEN = FOLDER / "frozen.json"
MODEL = "gemini-3.5-flash-lite"
METHODS = ("A", "B", "C", "Phantom", "Names")
HERE = "evals/drift"


def fingerprint(root: Path = ROOT, cases: Path = CASES) -> dict[str, str]:
    files = [root / name for name in study.FROZEN_FILES]
    files += [root / HERE / name for name in ("second.py", "second_study.py", OUT.name)]
    files += sorted(cases.glob("*.json"))
    return {
        file.relative_to(root).as_posix(): hashlib.sha256(
            file.read_bytes().replace(b"\r\n", b"\n")
        ).hexdigest()
        for file in files
    }


def freeze() -> None:
    if FROZEN.exists():
        raise SystemExit("Already frozen. The study runs on one version only.")

    def git(*words: str) -> str:
        done = subprocess.run(["git", *words], capture_output=True, text=True)
        return done.stdout.strip()

    commit = git("rev-parse", "HEAD")
    if not commit or git("status", "--porcelain", "--", *fingerprint()):
        raise SystemExit("Commit everything first, so the version can be found.")
    data = {"commit": commit, "model": MODEL, "files": fingerprint()}
    FOLDER.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, indent=2) + "\n"
    FROZEN.write_text(text, encoding="utf-8", newline="\n")


def open_cases(frozen: Path = FROZEN) -> list[Case]:
    if not frozen.exists():
        raise study.Locked("The study is locked until everything is frozen (--freeze).")
    if json.loads(frozen.read_text(encoding="utf-8"))["files"] != fingerprint():
        raise study.Locked("Something changed after it was frozen. It stays locked.")
    return load_cases(CASES)


def finished(found: dict[str, dict]) -> dict[str, dict]:
    if missing := [m for m in METHODS if m not in found]:
        raise study.Locked(f"No result yet: not finished are {', '.join(missing)}.")
    return found


def by_project(per_case: dict[str, dict], project_of: dict[str, str]) -> dict:
    """The same counts, added up per project."""
    summed: dict[str, dict] = {}
    for method, rows in per_case.items():
        summed[method] = {}
        for case_id, row in rows.items():
            before = summed[method].get(project_of[case_id], (0,) * len(row))
            now = tuple(a + b for a, b in zip(before, row, strict=True))
            summed[method][project_of[case_id]] = now
    return summed


def lead(per_case: dict[str, dict]) -> str:
    """Phantom against watching the cited text, with the range of the difference."""
    ours, theirs = per_case["Phantom"], per_case["B"]
    wrong = sum(row[0] for row in ours.values())
    if not wrong:
        return "no wrong statement"
    a, b = (sum(row[1] for row in rows.values()) for rows in (ours, theirs))
    low, high = study.ranges({"Phantom": ours, "B": theirs})[
        ("Phantom minus B", "found")
    ]
    return f"{a} against {b} of {wrong}, range {low:+.1%} to {high:+.1%}"


def report(cases: list[Case], found: dict, first: tuple | None = None) -> str:
    per_case = {m: study.counts(cases, found[m]["verdicts"]) for m in METHODS}
    raw = [json.loads(p.read_text(encoding="utf-8")) for p in CASES.glob("*.json")]
    project_of = {c["id"]: c["project"] for c in raw}
    newer = {c["id"] for c in raw if c["released"] > MODEL_KNOWS_UNTIL}
    with_wrong = sum(row[0] > 0 for row in per_case["Phantom"].values())
    low = study.ranges({m: per_case[m] for m in ("Phantom", "B")})[
        ("Phantom minus B", "found")
    ][0]
    late = {
        m: {i: r for i, r in rows.items() if i in newer} for m, rows in per_case.items()
    }
    lines = [
        study.report(cases, {m: found[m] for m in METHODS}),
        f"\n{len(cases)} releases, {with_wrong} with a wrong statement.",
        f"\nThe goal: {'PROVEN' if low > 0 else 'NOT PROVEN'}. {lead(per_case)}",
        "\nThe rest decides nothing:",
        f"- drawing whole projects: {lead(by_project(per_case, project_of))}",
        f"- {len(newer)} releases after {MODEL_KNOWS_UNTIL}: {lead(late)}",
    ]
    if first:
        old = {m: study.counts(first[0], first[1][m]["verdicts"]) for m in METHODS}
        both = {m: old[m] | per_case[m] for m in METHODS}
        lines.append(f"- both studies together: {lead(both)}")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freeze", action="store_true")
    parser.add_argument("--run", action="store_true", help="ask the model")
    args = parser.parse_args()
    if args.freeze:
        return freeze()
    cases = open_cases()
    if args.run:
        settings.GEMINI_FALLBACK_MODEL = MODEL
        if any(c.id not in names.load_recorded() for c in cases):
            names.record(cases)
        if missing := asyncio.run(study.ask_missing(cases, FOLDER)):
            raise SystemExit(f"Not finished, run again later: {'; '.join(missing)}")
        print("Every question has a reply.")
        return
    found = finished(asyncio.run(study.verdicts_of(cases, FOLDER)))
    exam = study.open_group("exam")
    first = asyncio.run(study.verdicts_of(exam, study.SAVED / "exam"))
    print(report(cases, found, (exam, first)))


if __name__ == "__main__":
    main()
