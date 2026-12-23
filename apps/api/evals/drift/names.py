"""The "Names" method: an alarm when a code name in a statement is in the old version
of the package but no longer in the new one. Uses no model.

    uv run python -m evals.drift.names    # install the versions and record the names

It is here for comparison. If something this simple is as good as Phantom, the study
has to say so."""

import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from evals.drift.cases import GROUPS, Case, load_cases
from evals.drift.oracle.__main__ import VERSIONS

RECORDED = Path(__file__).with_name("names.json")
SCRIPT = Path(__file__).with_name("package_names.py")
_CODE = re.compile(r"`([^`]+)`")
_NAME = re.compile(r"[A-Za-z_]\w*")


def code_names(text: str) -> set[str]:
    """The names inside `code marks` of a statement."""
    return {name for code in _CODE.findall(text) for name in _NAME.findall(code)}


def gone(case: Case, old: set[str], new: set[str]) -> list[str]:
    used = set().union(*(code_names(f.text) for f in case.facts))
    return sorted((used & old) - new)


def alarms(case: Case, gone_names: list[str]) -> dict[str, str]:
    return {
        f.id: "stale" if code_names(f.text) & set(gone_names) else "valid"
        for f in case.facts
    }


def names_of(package: str) -> set[str]:
    done = subprocess.run(
        ["uv", "run", "--no-project", "--isolated", "--python", "3.12"]
        + ["--with", package, "python", str(SCRIPT), package.split("==")[0]],
        capture_output=True,
        text=True,
        timeout=300,
    )
    if done.returncode:
        raise SystemExit(f"{package}: {done.stderr[-1000:]}")
    return set(json.loads(done.stdout.splitlines()[-1]))


def load_recorded(path: Path = RECORDED) -> dict[str, list[str]]:
    return json.loads(path.read_text(encoding="utf-8"))


def record(cases: list[Case], path: Path = RECORDED) -> None:
    def one(case: Case) -> list[str]:
        old, new = (names_of(packages[0]) for packages in VERSIONS[case.id])
        return gone(case, old, new)

    with ThreadPoolExecutor(4) as pool:
        found = dict(zip((c.id for c in cases), pool.map(one, cases), strict=True))
    saved = {**(load_recorded(path) if path.exists() else {}), **found}
    text = json.dumps(dict(sorted(saved.items())), indent=2) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


def main() -> None:
    # Not the exam: no method runs on it before the checker is finished.
    record(load_cases(GROUPS["pilot"]) + load_cases(GROUPS["practice"]))


if __name__ == "__main__":
    main()
