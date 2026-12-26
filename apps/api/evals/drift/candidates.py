"""Lists the releases the full study may use, in a random but repeatable order:

    uv run python -m evals.drift.candidates FOLDER_WITH_CLONES

The rules are in docs/STUDY_PLAN.md. Chance decides which projects are for practice
and which are for the exam, and in which order the releases are read, so nobody can
pick the ones that suit the method. Only release notes are read here, never results."""

import argparse
import json
import random
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

OUT = Path(__file__).with_name("candidates.json")
SEED = 20261223
FIRST_DAY, LAST_DAY = "2021-01-01", "2026-12-22"
MIN_NOTE, MAX_NOTE = 300, 8000  # characters
PRACTICE_PROJECTS = 8

# Projects of the pilot are not here. name: (repository, file with the release notes)
PROJECTS = {
    "aiohttp": ("aio-libs/aiohttp", "CHANGES.rst"),
    "anyio": ("agronholm/anyio", "docs/versionhistory.rst"),
    "apscheduler": ("agronholm/apscheduler", "docs/versionhistory.rst"),
    "arrow": ("arrow-py/arrow", "CHANGELOG.rst"),
    "attrs": ("python-attrs/attrs", "CHANGELOG.md"),
    "black": ("psf/black", "CHANGES.md"),
    "cachetools": ("tkem/cachetools", "CHANGELOG.rst"),
    "cattrs": ("python-attrs/cattrs", "HISTORY.md"),
    "coverage": ("nedbat/coveragepy", "CHANGES.rst"),
    "isort": ("PyCQA/isort", "CHANGELOG.md"),
    "jinja": ("pallets/jinja", "CHANGES.rst"),
    "jsonschema": ("python-jsonschema/jsonschema", "CHANGELOG.rst"),
    "marshmallow": ("marshmallow-code/marshmallow", "CHANGELOG.rst"),
    "more-itertools": ("more-itertools/more-itertools", "docs/versions.rst"),
    "packaging": ("pypa/packaging", "CHANGELOG.rst"),
    "pluggy": ("pytest-dev/pluggy", "CHANGELOG.rst"),
    "pytest-asyncio": ("pytest-dev/pytest-asyncio", "docs/reference/changelog.rst"),
    "requests": ("psf/requests", "HISTORY.md"),
    "rich": ("Textualize/rich", "CHANGELOG.md"),
    "starlette": ("encode/starlette", "CHANGELOG.md"),
    "structlog": ("hynek/structlog", "CHANGELOG.md"),
    "tox": ("tox-dev/tox", "docs/changelog.rst"),
    "trio": ("python-trio/trio", "docs/source/history.rst"),
    "typer": ("fastapi/typer", "docs/release-notes.md"),
    "urllib3": ("urllib3/urllib3", "CHANGES.rst"),
    "uvicorn": ("encode/uvicorn", "CHANGELOG.md"),
    "websockets": ("python-websockets/websockets", "docs/project/changelog.rst"),
    "werkzeug": ("pallets/werkzeug", "CHANGES.rst"),
    "yarl": ("aio-libs/yarl", "CHANGES.rst"),
}

# A note must say that something behaves differently, not only that a bug is gone.
CHANGES_BEHAVIOUR = re.compile(
    r"no longer|\bremov|\bdrop|renam|\bnow\b|default|deprecat|breaking|incompatib",
    re.IGNORECASE,
)
_TAG = re.compile(r"^(?:.*[-_/])?v?(\d+)\.(\d+)(?:\.(\d+))?$")
_VERSION_LINE = re.compile(
    r"^[\s#*\[=]*(?:[A-Za-z][\w-]*\s+)?\[?v?(\d+\.\d+(?:\.\d+)?)(?![\d.]*\d|\w)"
)


def feature_releases(tags: list[tuple[str, str]]) -> list[dict]:
    """tags are (name, day). A feature release is the first of an x.y line. It is
    compared with the last release of the line before it."""
    lines: dict[tuple[int, int], list] = {}
    for name, day in tags:
        if found := _TAG.match(name):
            major, minor, patch = (int(n or 0) for n in found.groups())
            lines.setdefault((major, minor), []).append((patch, name, day))
    order = sorted(lines)
    releases = []
    for before, line in zip(order, order[1:], strict=False):
        _, new_tag, day = min(lines[line])
        # A later repair of the old line may already hold a part of the new one.
        older = [t for t in lines[before] if t[2] <= day] or lines[before]
        if FIRST_DAY <= day <= LAST_DAY:
            releases.append({"old": max(older)[1], "new": new_tag, "day": day})
    return releases


def is_heading(lines: list[str], i: int) -> bool:
    under = lines[i + 1].strip() if i + 1 < len(lines) else ""
    line = lines[i].strip()
    return line.startswith(("#", "**")) or (
        len(under) >= 3 and len(set(under)) == 1 and under[0] in "=-~^*+"
    )


def note_of(text: str, version: str) -> str:
    """The part of the file from this version's heading to the next version's."""
    lines, start = text.splitlines(), None
    for i, line in enumerate(lines):
        found = _VERSION_LINE.match(line)
        if not found or not is_heading(lines, i):
            continue
        if start is not None:
            return "\n".join(lines[start:i]).strip()
        if found[1] in (version, version.removesuffix(".0")):
            start = i
    return "\n".join(lines[start:]).strip() if start is not None else ""


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    if done.returncode:
        raise RuntimeError(f"{repo.name}: {done.stderr.strip()[-200:]}")
    return done.stdout


def look(folder: Path, project: str, notes: str | None = None) -> dict:
    """Every feature release of a project, and why it may or may not be used."""
    repo = folder / project
    listed = git(
        repo,
        "for-each-ref",
        "refs/tags",
        "--format=%(refname:short) %(creatordate:short)",
    )
    releases = feature_releases([tuple(row.split(" ")) for row in listed.splitlines()])
    text = git(repo, "show", f"HEAD:{notes or PROJECTS[project][1]}")
    usable, left_out = [], {}
    for release in releases:
        version = ".".join(n or "0" for n in _TAG.match(release["new"]).groups())
        note = note_of(text, version)
        if not note:
            why = "no note found"
        elif len(note) < MIN_NOTE:
            why = "note too short"
        elif len(note) > MAX_NOTE:
            why = "note too long"
        elif not CHANGES_BEHAVIOUR.search(note):
            why = "note names no changed behaviour"
        else:
            usable.append(release | {"note_chars": len(note)})
            continue
        left_out[why] = left_out.get(why, 0) + 1
    return {"releases": len(releases), "left_out": left_out, "usable": usable}


def arrange(found: dict[str, dict], seed: int = SEED) -> dict[str, dict]:
    """Shuffles projects and releases. The first projects are for practice."""
    dice = random.Random(seed)
    names = sorted(name for name, project in found.items() if project["usable"])
    dice.shuffle(names)
    arranged = {}
    for i, name in enumerate(names):
        releases = sorted(found[name]["usable"], key=lambda r: r["day"])
        dice.shuffle(releases)
        group = "practice" if i < PRACTICE_PROJECTS else "exam"
        arranged[name] = {"group": group, **found[name], "usable": releases}
    return arranged


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="holds one git clone per project")
    parser.add_argument("--note", nargs=2, metavar=("PROJECT", "VERSION"))
    args = parser.parse_args()
    if args.note:
        project, version = args.note
        text = git(args.folder / project, "show", f"HEAD:{PROJECTS[project][1]}")
        print(note_of(text, version))
        return
    with ThreadPoolExecutor(8) as pool:
        looked = pool.map(lambda name: look(args.folder, name), PROJECTS)
        found = dict(zip(PROJECTS, looked, strict=True))
    arranged = arrange(found)
    OUT.write_text(
        json.dumps(arranged, indent=1) + "\n", encoding="utf-8", newline="\n"
    )
    for name, project in arranged.items():
        order = " ".join(r["new"] for r in project["usable"][:6])
        print(
            f"{project['group']:8} {name:15} {len(project['usable']):3} of "
            f"{project['releases']:3} usable {project['left_out']} | {order}"
        )


if __name__ == "__main__":
    main()
