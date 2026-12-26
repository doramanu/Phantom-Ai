"""Do the wrong statements of both studies still stand in the guides today?

    uv run python -m evals.drift.today                    # the saved result
    uv run python -m evals.drift.today --search FOLDER    # look again (needs internet)

For each statement that a release made wrong, the search downloads today's files of the
project into FOLDER and looks for the cited sentence, word for word. If it is there, the
study's own check runs on the newest release: the software may have changed again.

No checker takes part and no method's result is read. Every hit then has to be read in its
place, because some sentences are right where they stand today. Those are written into
"left_out" in the saved file, with the reason, and a new search keeps them."""

import argparse
import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from pathlib import Path

from evals.drift.cases import DATA_DIR, GROUPS
from evals.drift.oracle.__main__ import VERSIONS, run_version

SAVED = Path(__file__).parent / "today.json"
FOLDERS = {**GROUPS, "second": DATA_DIR / "second"}
STUDIES = {"first": ("pilot", "practice", "exam"), "second": ("second",)}
GUIDES = {".md", ".mdx", ".rst", ".txt", ".py", ".pyi"}  # docstrings are guides too
# Pages about old versions are right to keep old sentences, and tests are no guides.
OLD_PAGES = re.compile(r"change|histor|news|releas|whats_?new|(^|/)tests?/", re.I)
MAX_BYTES = 900_000


def flat(text: str) -> str:
    return " ".join(text.split())


def wrong_statements() -> list[dict]:
    """Every statement that running the software showed to be wrong."""
    found = []
    for group, folder in FOLDERS.items():
        for path in sorted(folder.glob("*.json")):
            case = json.loads(path.read_text(encoding="utf-8"))
            repo = "/".join(case["source"].split("/")[3:5])
            found += [
                {"group": group, "case": case["id"], "fact": f["id"], "repo": repo}
                | {"cited": f["cited"], "since": case.get("released")}
                for f in case["facts"]
                if f["stale"] is True
            ]
    return found


def newest(packages: list[str]) -> list[str]:
    """The same packages without the fixed versions."""
    names = []
    for package in packages:
        name, marker = (package.split(";", 1) + [""])[:2]
        name = re.split(r"[=<>~!]", name)[0].strip()
        names.append(f"{name};{marker}" if marker else name)
    return names


def outcome(answer: dict) -> str:
    if answer.get("holds") is True:
        return "true again"
    return "wrong" if answer.get("instead") is True else "unclear"


def places(cited: str, files: dict[str, str]) -> list[str]:
    return [name for name, text in files.items() if flat(cited) in text]


def _git(*args) -> str:
    done = subprocess.run(
        ["git", *args], capture_output=True, encoding="utf-8", timeout=300, check=True
    )
    return done.stdout.strip()


def _download(repo: str, folder: Path) -> tuple[str, dict[str, str]]:
    """(the commit, {file: its text on one line})"""
    here = folder / repo.replace("/", "__")
    if not here.exists():
        url = f"https://github.com/{repo}"
        _git("clone", "--quiet", "--depth", "1", url, str(here))
    files = {}
    for path in sorted(here.rglob("*")):
        name = path.relative_to(here).as_posix()
        if path.suffix not in GUIDES or OLD_PAGES.search(name) or not path.is_file():
            continue
        if path.stat().st_size <= MAX_BYTES:
            files[name] = flat(path.read_text(encoding="utf-8", errors="replace"))
    return _git("-C", str(here), "rev-parse", "HEAD"), files


def _run(case_id: str) -> dict:
    """{statement: what its check shows on the newest release}"""
    try:
        answers = run_version(case_id, newest(VERSIONS[case_id][1]))
    except (SystemExit, subprocess.SubprocessError):
        return {}
    return {fact: outcome(a) for fact, a in answers.items() if "skipped" not in a}


def search(folder: Path) -> dict:
    folder.mkdir(parents=True, exist_ok=True)
    statements = wrong_statements()
    repos = sorted({s["repo"] for s in statements})
    with ThreadPoolExecutor(8) as pool:
        got = pool.map(lambda r: _download(r, folder), repos)
        downloads = dict(zip(repos, got, strict=True))
    standing = [
        s | {"files": files}
        for s in statements
        if (files := places(s["cited"], downloads[s["repo"]][1]))
    ]
    cases = sorted({s["case"] for s in standing})
    with ThreadPoolExecutor(4) as pool:
        answers = dict(zip(cases, pool.map(_run, cases), strict=True))
    before = load() if SAVED.exists() else {}
    return {
        "looked_on": datetime.now(UTC).date().isoformat(),
        "commits": {r: commit for r, (commit, _) in downloads.items()},
        "statements": {g: sum(s["group"] == g for s in statements) for g in FOLDERS},
        "standing": [
            {k: s[k] for k in ("group", "case", "fact", "repo", "since", "files")}
            | {"newest": answers[s["case"]].get(s["fact"], "unclear")}
            for s in standing
        ],
        "left_out": before.get("left_out", {}),
    }


def load() -> dict:
    return json.loads(SAVED.read_text(encoding="utf-8"))


def still_wrong(result: dict, groups: tuple[str, ...]) -> list[dict]:
    return [
        s
        for s in result["standing"]
        if s["group"] in groups
        and s["newest"] == "wrong"
        and f"{s['case']}/{s['fact']}" not in result["left_out"]
    ]


def years(statement: dict, today: str) -> float | None:
    if not statement["since"]:
        return None
    since = date.fromisoformat(statement["since"])
    return (date.fromisoformat(today) - since).days / 365.25


def report(result: dict) -> str:
    day = result["looked_on"]
    lines = [f"Looked on {day}. Word for word in today's guide, and wrong on the"]
    lines += ["newest release:", ""]
    for study, groups in STUDIES.items():
        found = still_wrong(result, groups)
        total = sum(result["statements"][g] for g in groups)
        projects = len({s["repo"] for s in found})
        share = len(found) / total
        lines.append(
            f"  {study} study: {len(found)} of {total} ({share:.0%}), "
            f"in {projects} projects"
        )
    found = still_wrong(result, tuple(FOLDERS))
    ages = sorted(a for s in found if (a := years(s, day)) is not None)
    if ages:
        middle = ages[len(ages) // 2]
        lines += ["", f"  Wrong for {middle:.1f} years (the middle one of {len(ages)})"]
        lines.append(f"  and at most {ages[-1]:.1f} years.")
    lines += ["", "Each one:"]
    for s in sorted(found, key=lambda s: (s["repo"].lower(), s["fact"])):
        lines.append(f"  {s['repo']}: {s['fact']} ({s['files'][0]})")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--search", type=Path, metavar="FOLDER")
    folder = parser.parse_args().search
    if folder:
        text = json.dumps(search(folder), indent=2, ensure_ascii=False) + "\n"
        SAVED.write_text(text, encoding="utf-8", newline="\n")
    print(report(load()))


if __name__ == "__main__":
    main()
