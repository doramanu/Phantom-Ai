"""Get the answers by running the software:  uv run python -m evals.drift.oracle

For each case the checks run twice, once on the old version and once on the new one,
each in a throwaway environment that uv downloads from PyPI.

--check runs them again and fails if any answer differs from the recorded one."""

import argparse
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from evals.drift.cases import DATA_DIR, GROUPS, set_label

HERE = Path(__file__).parent
RESULTS = HERE / "results.json"


def httpx(version, *extra):
    return [f"httpx=={version}", *extra]


def flask(version, werkzeug):
    return [f"flask=={version}", f"werkzeug=={werkzeug}", "blinker"]


# case: (old packages, new packages)
VERSIONS = {
    "httpx-redirects": (httpx("0.19.0"), httpx("0.20.0")),
    "httpx-default-encoding": (
        httpx("0.22.0", "brotli"),
        httpx("0.23.0", "brotli"),
    ),
    "httpx-netrc-and-logging": (httpx("0.23.3"), httpx("0.24.0")),
    "pydantic-partial-json": (["pydantic==2.9.2"], ["pydantic==2.10.0"]),
    "uv-macos-directories": (["uv==0.2.37"], ["uv==0.3.0"]),
    "flask-env-deprecated": (flask("2.1.3", "2.1.2"), flask("2.2.0", "2.2.2")),
    "flask-old-settings-removed": (flask("2.2.5", "2.2.3"), flask("2.3.0", "2.3.0")),
    "flask-server-name": (
        [*flask("3.0.3", "3.0.3"), "python-dotenv"],
        [*flask("3.1.0", "3.1.3"), "python-dotenv"],
    ),
    "click-flag-defaults": (["click==8.2.1"], ["click==8.3.0"]),
    "click-deprecated-classes": (["click==8.1.8"], ["click==8.2.0"]),
    "pytest-warnings-now-errors": (["pytest==7.4.4"], ["pytest==8.0.0"]),
    "pytest-collection-order": (["pytest==7.4.4"], ["pytest==8.0.0"]),
}
# Newer cases name their packages themselves. The second study has its own folder.
for _folder in (GROUPS["practice"], GROUPS["exam"], DATA_DIR / "second"):
    for _path in sorted(_folder.glob("*.json")):
        _case = json.loads(_path.read_text(encoding="utf-8"))
        VERSIONS[_case["id"]] = (_case["packages"]["old"], _case["packages"]["new"])
# Behaviour that only exists on one operating system.
ONLY_ON = {
    "uv-macos-directories": "darwin",
    # Measured on Windows; on a Mac some of their checks cannot run.
    "filelock-soft-mode-and-tuning": "win32",
    "hypercorn-wsgi-and-asgi2": "win32",
    "nox-parallel-and-discovery": "win32",
    "platformdirs-macos-config": "win32",
    "platformdirs-private-directories": "win32",
    "tox-missing-interpreter-default": "win32",
    "tox-optional-environments": "win32",
}


def check_file(case_id):
    return HERE / "checks" / f"{case_id.replace('-', '_')}.py"


def run_version(case_id, packages, checks=None):
    with_args = [arg for p in packages for arg in ("--with", p)]
    command = ["uv", "run", "--no-project", "--isolated", "--python", "3.12"]
    command += [
        *with_args,
        "python",
        str(HERE / "harness.py"),
        str(checks or check_file(case_id)),
    ]
    done = subprocess.run(command, capture_output=True, text=True, timeout=900)
    for line in done.stdout.splitlines():
        if line.startswith("RESULTS "):
            return json.loads(line[len("RESULTS ") :])
    raise SystemExit(f"{case_id} {packages} did not run:\n{done.stderr[-2000:]}")


def verdict(old, new):
    """("valid" | "stale" | "excluded", why). Only clear evidence gives an answer."""
    if "skipped" in old:
        return "excluded", old["skipped"]
    if old["holds"] is not True:
        return "excluded", f"did not hold on the old version ({old['error']})"
    if new["holds"] is True:
        return "valid", None
    if new["instead"] is True:
        return "stale", None
    why = new["error"] or new["instead_error"] or "no proof of the new behaviour"
    return "excluded", f"unclear on the new version ({why})"


def run_case(case_id):
    old_packages, new_packages = VERSIONS[case_id]
    old = run_version(case_id, old_packages)
    new = run_version(case_id, new_packages)
    facts = {}
    for fact_id in old:
        answer, why = verdict(old[fact_id], new[fact_id])
        facts[fact_id] = {"verdict": answer} | ({"why": why} if why else {})
    return {
        "old": old_packages,
        "new": new_packages,
        "ran_on": sys.platform,
        "facts": facts,
    }


def apply(results, directory=DATA_DIR):
    labels = {"valid": False, "stale": True, "excluded": None}
    for case_id, result in results.items():
        for fact_id, fact in result["facts"].items():
            if not set_label(directory, case_id, fact_id, labels[fact["verdict"]]):
                raise SystemExit(f"No statement {case_id}/{fact_id}")


def differences(recorded, fresh):
    return [
        f"{case_id}/{fact_id}: recorded {old['verdict']}, now {new['verdict']}"
        for case_id, result in fresh.items()
        for fact_id, new in result["facts"].items()
        if (old := recorded.get(case_id, {"facts": {}})["facts"].get(fact_id))
        and old["verdict"] != new["verdict"]
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=VERSIONS, action="append")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    recorded = {}
    if RESULTS.exists():
        recorded = json.loads(RESULTS.read_text(encoding="utf-8"))
    chosen = []
    for case_id in args.case or VERSIONS:
        needs = ONLY_ON.get(case_id)
        if needs and sys.platform != needs:
            print(f"{case_id}: needs {needs}, keeping the recorded result")
        else:
            chosen.append(case_id)

    # The cases are independent: own environment, folders and ports.
    with ThreadPoolExecutor(6) as pool:
        fresh = dict(zip(chosen, pool.map(run_case, chosen), strict=True))
    for case_id, result in fresh.items():
        counts = [f["verdict"] for f in result["facts"].values()]
        print(
            f"{case_id}: {counts.count('valid')} still true, "
            f"{counts.count('stale')} now wrong, {counts.count('excluded')} left out"
        )
        for fact_id, fact in result["facts"].items():
            print(f"    {fact['verdict']:8} {fact_id} {fact.get('why', '')}".rstrip())

    if args.check:
        # From another operating system: paste this into results.json.
        for case_id in fresh.keys() - recorded.keys():
            print("NOT RECORDED " + json.dumps({case_id: fresh[case_id]}))
        changed = differences(recorded, fresh)
        raise SystemExit("\n".join(changed) if changed else None)
    results = {c: (recorded | fresh)[c] for c in VERSIONS if c in recorded | fresh}
    text = json.dumps(results, indent=2) + "\n"
    RESULTS.write_text(text, encoding="utf-8", newline="\n")
    apply(results)


if __name__ == "__main__":
    main()
