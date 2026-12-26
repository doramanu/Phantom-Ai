"""The second study (docs/SECOND_STUDY_PLAN.md): which releases, in which order.

    uv run python -m evals.drift.second FOLDER_WITH_CLONES             # draw the order
    uv run python -m evals.drift.second FOLDER --note PROJECT VERSION  # read one note

Nothing of the first study is changed by this file, so the first exam stays as it was."""

import argparse
import json
import random
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from evals.drift import candidates

HERE = Path(__file__).parent
OUT = HERE / "second_order.json"
SEED = 20261226
MODEL_KNOWS_UNTIL = "2026-03-31"
PER_PROJECT = 3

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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="holds one git clone per project")
    parser.add_argument("--note", nargs=2, metavar=("PROJECT", "VERSION"))
    args = parser.parse_args()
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
