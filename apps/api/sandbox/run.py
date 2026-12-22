"""Finds the release in which a claim became wrong, by running small tests.

    uv run --no-project --with packaging python sandbox/run.py jobs.json results.json

Meant for a throwaway machine (.github/workflows/release-tests.yml). The tests are
written by a model, so they are not trusted: they run in a container without network,
secrets or a writable disk. Packages are installed from wheels only, which means that
nothing of theirs runs outside the container either.

A job: {"id", "package", "old", "new", "tests": {test id: code}}. A result per test:
  changed       old behaviour in `old`, new behaviour in `new`; last_true, first_wrong
  still_true    the old behaviour is there in both releases, new or not
  inconclusive  anything else: a test that crashes proves nothing"""

import json
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

from packaging.version import InvalidVersion, Version

try:
    from sandbox.inside import MARK
except ImportError:  # started as a script
    from inside import MARK

HERE = Path(__file__).parent
MAX_RELEASES = 200
AT_ONCE = 3
CONTAINER_TIMEOUT_S = 420
PACKAGE_NAME = re.compile(r"[A-Za-z0-9]([A-Za-z0-9._-]{0,60}[A-Za-z0-9])?")
# The newest Python that already existed when the oldest release came out.
PYTHONS = [("2023-10-02", "3.12"), ("2022-10-24", "3.11"), ("2000-01-01", "3.10")]

Release = tuple[str, str]  # (version, upload time)
# (release, {test id: code}) -> {test id: {function: {"value"} or {"error"}}}
RunTests = Callable[[Release, dict[str, str]], dict[str, dict]]


class JobError(Exception):
    """The job itself cannot be done. The message is shown to the user."""


def fetch_releases(package: str) -> dict:
    url = f"https://pypi.org/pypi/{package}/json"
    try:
        with urllib.request.urlopen(url, timeout=30) as reply:
            return json.load(reply)["releases"]
    except OSError as exc:
        raise JobError(f"Could not find {package} on PyPI") from exc


def releases_between(files: dict, old: str, new: str) -> list[Release]:
    """Installable releases from old to new, in version order. Test releases and
    withdrawn ones are left out, unless asked for by name."""
    try:
        first, last = Version(old), Version(new)
    except InvalidVersion as exc:
        raise JobError(f"Not a release number: {exc}") from None
    if first >= last:
        raise JobError("The first release must be older than the second")
    found = []
    for name, uploads in files.items():
        try:
            version = Version(name)
        except InvalidVersion:
            continue
        wheels = [u for u in uploads if u["packagetype"] == "bdist_wheel"]
        if not wheels or not first <= version <= last:
            continue
        hidden = version.is_prerelease or all(u["yanked"] for u in wheels)
        if version in (first, last) or not hidden:
            found.append(
                (version, name, min(u["upload_time_iso_8601"] for u in wheels))
            )
    found.sort()
    for wanted in (first, last):
        if wanted not in [f[0] for f in found]:
            raise JobError(f"Release {wanted} was not found, or cannot be installed")
    if len(found) > MAX_RELEASES:
        raise JobError(f"More than {MAX_RELEASES} releases lie between these two")
    return [(name, uploaded) for _, name, uploaded in found]


def seen(answers: dict) -> str:
    """Which behaviour one release shows: "old", "new" or "unclear". While both exist,
    as with a deprecated feature, the claim still holds."""
    if answers["old_behaviour"].get("value") is True:
        return "old"
    return "new" if answers["new_behaviour"].get("value") is True else "unclear"


def _why(answers: dict, release: str) -> str:
    said = [
        f"{name} {a['error'] if 'error' in a else a['value']}"
        for name, a in answers.items()
    ]
    return f"in {release}: {'; '.join(said)}"


def search(
    releases: list[Release], tests: dict[str, str], run_tests: RunTests
) -> dict[str, dict]:
    """Tests both ends, then halves the distance until two neighbours differ."""
    known: dict[tuple[str, str], dict] = {}

    def run_round(wanted: dict[Release, list[str]]) -> None:
        jobs = {r: {i: tests[i] for i in ids} for r, ids in wanted.items() if ids}
        with ThreadPoolExecutor(AT_ONCE) as pool:
            done = pool.map(lambda job: run_tests(*job), jobs.items())
            for release, results in zip(jobs, list(done), strict=True):
                for test_id in jobs[release]:
                    known[release[0], test_id] = results[test_id]

    first, last = releases[0], releases[-1]
    run_round({first: list(tests), last: list(tests)})

    results, open_ranges = {}, {}
    for test_id in tests:
        old, new = known[first[0], test_id], known[last[0], test_id]
        told_apart = old["new_behaviour"].get("value") is not True
        if seen(old) == seen(new) == "old":
            results[test_id] = {"outcome": "still_true"}
        elif seen(old) == "old" and seen(new) == "new" and told_apart:
            open_ranges[test_id] = releases
        else:
            why = _why(old, first[0]) + " | " + _why(new, last[0])
            results[test_id] = {"outcome": "inconclusive", "why": why[:700]}

    while todo := {i: r for i, r in open_ranges.items() if len(r) > 2}:
        wanted: dict[Release, list[str]] = {}
        for test_id, span in todo.items():
            wanted.setdefault(span[len(span) // 2], []).append(test_id)
        run_round(wanted)
        for test_id, span in todo.items():
            middle = len(span) // 2
            state = seen(known[span[middle][0], test_id])
            if state == "old":
                span = span[middle:]
            elif state == "new":
                span = span[: middle + 1]
            else:  # says nothing: look at the others
                span = span[:middle] + span[middle + 1 :]
            open_ranges[test_id] = span
    for test_id, (before, after) in open_ranges.items():
        names = [r[0] for r in releases]
        results[test_id] = {
            "outcome": "changed",
            "last_true": before[0],
            "first_wrong": after[0],
            # Releases between the two that gave no clear answer.
            "unclear_between": names.index(after[0]) - names.index(before[0]) - 1,
        }
    return results


def python_for(uploaded: str) -> str:
    return next(python for since, python in PYTHONS if uploaded >= since)


def install(package: str, release: Release, python: str, target: Path) -> str | None:
    """Downloads a release and the dependencies of its time. Returns an error."""
    version, uploaded = release
    when = datetime.fromisoformat(uploaded) + timedelta(days=1)
    command = ["uv", "pip", "install", "--quiet", "--target", str(target)]
    command += ["--only-binary", ":all:", "--python-version", python]
    command += ["--python-platform", "x86_64-manylinux_2_28"]
    command += ["--exclude-newer", when.isoformat(), f"{package}=={version}"]
    done = subprocess.run(command, capture_output=True, text=True, timeout=300)
    return done.stderr[-300:] or "failed" if done.returncode else None


def container_command(python: str, packages: Path, work: Path) -> list[str]:
    return [
        *("docker", "run", "--rm", "--network", "none", "--read-only"),
        *("--tmpfs", "/tmp:rw,size=128m", "--memory", "1g", "--cpus", "1"),
        *("--pids-limit", "128", "--cap-drop", "ALL", "--user", "65534:65534"),
        *("--security-opt", "no-new-privileges"),
        *("-v", f"{packages}:/packages:ro", "-v", f"{work}:/work:ro"),
        *("-e", "PYTHONPATH=/packages", "-e", "HOME=/tmp", "-w", "/tmp"),
        *("-e", "PYTHONDONTWRITEBYTECODE=1"),
        *(f"python:{python}-slim", "python", "/work/inside.py", "/work/tests.json"),
    ]


def in_container(package: str, python: str, folder: Path) -> RunTests:
    def run_tests(release: Release, tests: dict[str, str]) -> dict[str, dict]:
        def all_failed(reason: str) -> dict:
            error = {"error": reason[:300]}
            return {i: {"old_behaviour": error, "new_behaviour": error} for i in tests}

        packages = folder / release[0]
        if not packages.exists():
            packages.mkdir()
            if problem := install(package, release, python, packages):
                shutil.rmtree(packages)
                return all_failed(f"could not install: {problem}")
        work = Path(tempfile.mkdtemp(dir=folder))
        shutil.copy(HERE / "inside.py", work)
        text = json.dumps(tests)
        (work / "tests.json").write_text(text, encoding="utf-8")
        work.chmod(0o755)
        packages.chmod(0o755)
        try:
            done = subprocess.run(
                container_command(python, packages, work),
                capture_output=True,
                timeout=CONTAINER_TIMEOUT_S,
            )
        except subprocess.TimeoutExpired:
            return all_failed("took too long")
        for line in reversed(done.stdout.decode("utf-8", "replace").splitlines()):
            if line.startswith(MARK):
                return json.loads(line[len(MARK) :])
        return all_failed(done.stderr.decode("utf-8", "replace")[-300:] or "no answer")

    return run_tests


def run_job(job: dict) -> dict:
    result = {"id": job["id"]}
    try:
        if not PACKAGE_NAME.fullmatch(job["package"]):
            raise JobError("Not a package name")
        files = fetch_releases(job["package"])
        releases = releases_between(files, job["old"], job["new"])
        python = python_for(releases[0][1])
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            run_tests = in_container(job["package"], python, Path(folder))
            tests = search(releases, job["tests"], run_tests)
        return result | {"python": python, "releases": len(releases), "tests": tests}
    except JobError as exc:
        return result | {"error": str(exc)}
    except Exception as exc:
        print(f"{job['id']}: {exc!r}", file=sys.stderr)
        return result | {"error": "The test run failed"}


def main(jobs_path: str, results_path: str) -> None:
    jobs = json.loads(Path(jobs_path).read_text(encoding="utf-8"))
    results = [run_job(job) for job in jobs]
    text = json.dumps(results, indent=2) + "\n"
    Path(results_path).write_text(text, encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main(*sys.argv[1:])
