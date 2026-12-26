"""The second study (docs/SECOND_STUDY_PLAN.md): which releases, in which order.

    uv run python -m evals.drift.second FOLDER_WITH_CLONES             # draw the order
    uv run python -m evals.drift.second FOLDER --note PROJECT VERSION  # read one note
    uv run python -m evals.drift.second FOLDER --try DRAFT.json        # test one draft
    uv run python -m evals.drift.second FOLDER --collect               # add the changes

Nothing of the first study is changed by this file, so the first exam stays as it was."""

import argparse
import json
import random
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from evals.drift import candidates, collect
from evals.drift.cases import DATA_DIR
from evals.drift.oracle import __main__ as oracle

HERE = Path(__file__).parent
OUT = HERE / "second_order.json"
CASES = DATA_DIR / "second"
SEED = 20261226
MODEL_KNOWS_UNTIL = "2026-03-31"
PER_PROJECT = 3
ENOUGH = 40  # releases with at least one wrong statement
AT_MOST = 110

# Drawn for the first exam, but it was full before any of their releases was read.
NEVER_READ = (
    "apscheduler",
    "arrow",
    "pytest-asyncio",
    "requests",
    "tox",
    "trio",
    "uvicorn",
    "werkzeug",
    "yarl",
)
# name: (repository, file with the release notes)
NEW_PROJECTS = {
    "apispec": ("marshmallow-code/apispec", "CHANGELOG.rst"),
    "argon2-cffi": ("hynek/argon2-cffi", "CHANGELOG.md"),
    "blinker": ("pallets-eco/blinker", "CHANGES.rst"),
    "filelock": ("tox-dev/filelock", "docs/changelog.rst"),
    "frozenlist": ("aio-libs/frozenlist", "CHANGES.rst"),
    "h2": ("python-hyper/h2", "CHANGELOG.rst"),
    "httpcore": ("encode/httpcore", "CHANGELOG.md"),
    "hypercorn": ("pgjones/hypercorn", "CHANGELOG.rst"),
    "itsdangerous": ("pallets/itsdangerous", "CHANGES.rst"),
    "janus": ("aio-libs/janus", "CHANGES.rst"),
    "markdown": ("Python-Markdown/markdown", "docs/changelog.md"),
    "markdown-it-py": ("executablebooks/markdown-it-py", "CHANGELOG.md"),
    "markupsafe": ("pallets/markupsafe", "CHANGES.rst"),
    "mistune": ("lepture/mistune", "docs/changes.rst"),
    "msgspec": ("jcrist/msgspec", "docs/changelog.md"),
    "multidict": ("aio-libs/multidict", "CHANGES.rst"),
    "nox": ("wntrblm/nox", "CHANGELOG.md"),
    "pendulum": ("python-pendulum/pendulum", "CHANGELOG.md"),
    "pip-tools": ("jazzband/pip-tools", "CHANGELOG.md"),
    "platformdirs": ("tox-dev/platformdirs", "docs/changelog.rst"),
    "psutil": ("giampaolo/psutil", "docs/changelog.rst"),
    "pygments": ("pygments/pygments", "CHANGES"),
    "pyparsing": ("pyparsing/pyparsing", "CHANGES"),
    "pytest-cov": ("pytest-dev/pytest-cov", "CHANGELOG.rst"),
    "pytest-mock": ("pytest-dev/pytest-mock", "CHANGELOG.rst"),
    "pytest-xdist": ("pytest-dev/pytest-xdist", "CHANGELOG.rst"),
    "python-dotenv": ("theskumar/python-dotenv", "CHANGELOG.md"),
    "quart": ("pallets/quart", "CHANGES.md"),
    "respx": ("lundberg/respx", "CHANGELOG.md"),
    "responses": ("getsentry/responses", "CHANGES"),
    "stamina": ("hynek/stamina", "CHANGELOG.md"),
    "svcs": ("hynek/svcs", "CHANGELOG.md"),
    "textual": ("Textualize/textual", "CHANGELOG.md"),
    "tomlkit": ("python-poetry/tomlkit", "CHANGELOG.md"),
    "virtualenv": ("pypa/virtualenv", "docs/changelog.rst"),
    "webargs": ("marshmallow-code/webargs", "CHANGELOG.rst"),
}
PROJECTS = {n: candidates.PROJECTS[n] for n in NEVER_READ} | NEW_PROJECTS


def order_of(releases: list[dict], dice: random.Random) -> list[dict]:
    """In random order, but one the model cannot know comes first if there is one."""
    releases = sorted(releases, key=lambda r: r["day"])
    dice.shuffle(releases)
    newer = next((r for r in releases if r["day"] > MODEL_KNOWS_UNTIL), None)
    return releases if newer is None else [newer, *(r for r in releases if r != newer)]


def arrange(found: dict[str, dict], seed: int = SEED) -> dict[str, dict]:
    """Projects in random order. They are read in rounds: one suitable release of each
    project, then a second one of each, then a third."""
    dice = random.Random(seed)
    names = sorted(name for name, project in found.items() if project["usable"])
    dice.shuffle(names)
    return {
        name: {**found[name], "usable": order_of(found[name]["usable"], dice)}
        for name in names
    }


def members(built: list[dict], order: dict[str, dict]) -> list[str]:
    """The cases of the study: in rounds through the projects, until ENOUGH of them hold
    a wrong statement. Which ones a method finds plays no part."""
    position = {
        (name, release["new"]): i
        for name, project in order.items()
        for i, release in enumerate(project["usable"])
    }
    per_project: dict[str, list[dict]] = {}
    for case in sorted(built, key=lambda c: position[c["project"], c["new"]]):
        per_project.setdefault(case["project"], []).append(case)
    taken, with_wrong = [], 0
    for turn in range(PER_PROJECT):
        for name in order:
            if len(cases := per_project.get(name, [])) <= turn:
                continue
            if with_wrong == ENOUGH or len(taken) == AT_MOST:
                return taken
            taken.append(cases[turn]["id"])
            with_wrong += any(f["stale"] for f in cases[turn]["facts"])
    return taken


def try_draft(draft: Path, folder: Path) -> list[str]:
    """What is wrong with a draft (NAME.json with NAME.py next to it), and what its
    checks say on both versions. It never says whether a quoted passage was edited:
    that is the result of a method."""
    case, lines = json.loads(draft.read_text(encoding="utf-8")), []
    if case["id"] != draft.stem:
        lines.append(f"The id is {case['id']}, the file is {draft.stem}")
    for fact in case["facts"]:
        text = collect.file_at(folder / case["project"], case["old"], fact["path"])
        try:
            collect.passage_with(text, fact["cited"])
        except collect.QuoteError as exc:
            lines.append(f"QUOTE {fact['id']}: {exc}")
    old, new = (
        oracle.run_version(case["id"], packages, draft.with_suffix(".py").resolve())
        for packages in (case["packages"]["old"], case["packages"]["new"])
    )
    ids = {f["id"] for f in case["facts"]}
    lines += [f"NO CHECK {i}" for i in sorted(ids - set(old))]
    lines += [f"NO STATEMENT {i}" for i in sorted(set(old) - ids)]
    for fact_id in old:
        answer, why = oracle.verdict(old[fact_id], new[fact_id])
        lines.append(f"{answer:8} {fact_id} {why or ''}".rstrip())
    return lines


def add_changes(folder: Path) -> list[str]:
    """Fills in the release note and the edits. Prints only problems, for the same
    reason as above."""
    problems = []
    for path in sorted(CASES.glob("*.json")):
        case = json.loads(path.read_text(encoding="utf-8"))
        try:
            case["changes"] = collect.changes_of(case, folder, PROJECTS)
        except collect.QuoteError as exc:
            problems.append(f"{case['id']}: {exc}")
            continue
        text = json.dumps(case, indent=2, ensure_ascii=False) + "\n"
        path.write_text(text, encoding="utf-8", newline="\n")
    return problems


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="holds one git clone per project")
    parser.add_argument("--note", nargs=2, metavar=("PROJECT", "VERSION"))
    parser.add_argument("--try", dest="draft", type=Path)
    parser.add_argument("--collect", action="store_true")
    args = parser.parse_args()
    if args.draft:
        print("\n".join(try_draft(args.draft, args.folder)))
        return
    if args.collect:
        problems = add_changes(args.folder)
        print("\n".join(problems) or "Every case has its changes.")
        return
    if args.note:
        project, version = args.note
        file = PROJECTS[project][1]
        text = candidates.git(args.folder / project, "show", f"HEAD:{file}")
        print(candidates.note_of(text, version))
        return
    if OUT.exists():
        raise SystemExit("The order is already drawn. It is drawn only once.")
    with ThreadPoolExecutor(8) as pool:
        looked = pool.map(
            lambda name: candidates.look(args.folder, name, PROJECTS[name][1]), PROJECTS
        )
        found = dict(zip(PROJECTS, looked, strict=True))
    arranged = arrange(found)
    text = json.dumps(arranged, indent=1) + "\n"
    OUT.write_text(text, encoding="utf-8", newline="\n")
    for name, project in arranged.items():
        print(f"{name:16} {len(project['usable']):3} of {project['releases']:3} usable")


if __name__ == "__main__":
    main()
