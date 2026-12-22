import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

from sandbox import inside, run
from sandbox.run import JobError, python_for, releases_between, run_job, search


def upload(day, kind="bdist_wheel", yanked=False):
    return {
        "packagetype": kind,
        "yanked": yanked,
        "upload_time_iso_8601": f"2023-01-{day:02}T00:00:00.000000Z",
    }


FILES = {
    "1.0": [upload(1)],
    "1.10": [upload(9)],
    "1.2": [upload(3)],
    "1.3": [upload(4, yanked=True)],
    "1.4": [upload(5, kind="sdist")],
    "1.5": [],
    "2.0rc1": [upload(6)],
    "2.0": [upload(7)],
    "not a version": [upload(8)],
}


def names(releases):
    return [name for name, _ in releases]


def test_releases_are_in_version_order_without_test_and_withdrawn_ones():
    assert names(releases_between(FILES, "1.0", "2.0")) == ["1.0", "1.2", "1.10", "2.0"]
    # Asked for by name: allowed. "1.0.0" is the same release as "1.0".
    assert names(releases_between(FILES, "1.0.0", "1.3")) == ["1.0", "1.2", "1.3"]


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("2.0", "1.0", "older"),
        ("1.0", "1.0", "older"),
        ("1.0", "9.9", "9.9 was not found"),
        ("1.0", "1.4", "1.4 was not found"),
        ("1.0; rm", "2.0", "Not a release number"),
    ],
)
def test_impossible_ranges_are_explained(old, new, message):
    with pytest.raises(JobError, match=message):
        releases_between(FILES, old, new)


def test_too_many_releases_are_refused(monkeypatch):
    monkeypatch.setattr(run, "MAX_RELEASES", 3)
    with pytest.raises(JobError, match="More than 3"):
        releases_between(FILES, "1.0", "2.0")


def test_python_is_one_from_the_time_of_the_release():
    assert python_for("2021-10-13T10:00:00Z") == "3.10"
    assert python_for("2023-01-01T10:00:00Z") == "3.11"
    assert python_for("2026-01-01T10:00:00Z") == "3.12"


# ---------- the search ----------

OLD = {"old_behaviour": {"value": True}, "new_behaviour": {"value": False}}
NEW = {"old_behaviour": {"value": False}, "new_behaviour": {"value": True}}
CRASH = {"old_behaviour": {"error": "E: x"}, "new_behaviour": {"error": "E: x"}}
BOTH = {"old_behaviour": {"value": True}, "new_behaviour": {"value": True}}
RELEASES = [(f"1.{n}", "2023") for n in range(20)]


def fake_run(show):
    """show(test id, release number) -> answers. Keeps every run it was asked for."""
    asked = []

    def run_tests(release, tests):
        number = int(release[0].split(".")[1])
        asked.extend((number, i) for i in tests)
        return {i: show(i, number) for i in tests}

    run_tests.asked = asked
    return run_tests


@pytest.mark.parametrize("first_wrong", [1, 2, 7, 13, 18, 19])
def test_search_finds_the_exact_release_with_few_runs(first_wrong):
    run_tests = fake_run(lambda _, n: OLD if n < first_wrong else NEW)
    result = search(RELEASES, {"a": "code"}, run_tests)["a"]
    assert result == {
        "outcome": "changed",
        "last_true": f"1.{first_wrong - 1}",
        "first_wrong": f"1.{first_wrong}",
        "unclear_between": 0,
    }
    assert len(run_tests.asked) <= 2 + 5
    assert len(set(run_tests.asked)) == len(run_tests.asked)


def test_several_tests_can_change_in_different_releases():
    turns = {"a": 3, "b": 15, "c": 99}
    run_tests = fake_run(lambda i, n: OLD if n < turns[i] else NEW)
    results = search(RELEASES, dict.fromkeys(turns, "code"), run_tests)
    assert results["a"]["first_wrong"] == "1.3"
    assert results["b"]["first_wrong"] == "1.15"
    assert results["c"] == {"outcome": "still_true"}


def test_while_both_ways_work_the_claim_still_holds():
    show = lambda _, n: OLD if n < 5 else BOTH if n < 9 else NEW  # noqa: E731
    result = search(RELEASES, {"a": "code"}, fake_run(show))["a"]
    assert (result["last_true"], result["first_wrong"]) == ("1.8", "1.9")
    deprecated = fake_run(lambda _, n: OLD if n < 5 else BOTH)
    result = search(RELEASES, {"a": "code"}, deprecated)["a"]
    assert result == {"outcome": "still_true"}


def test_releases_without_a_clear_answer_are_admitted():
    show = lambda _, n: CRASH if 8 <= n <= 11 else OLD if n < 8 else NEW  # noqa: E731
    result = search(RELEASES, {"a": "code"}, fake_run(show))["a"]
    assert (result["last_true"], result["first_wrong"]) == ("1.7", "1.12")
    assert result["unclear_between"] == 4


CRASH_ONLY = {"old_behaviour": {"error": "E: x"}, "new_behaviour": {"value": False}}


@pytest.mark.parametrize(
    ("old", "new"),
    [(OLD, CRASH), (OLD, CRASH_ONLY), (CRASH, NEW), (NEW, NEW), (BOTH, NEW)],
)
def test_a_crash_or_a_test_that_always_says_yes_proves_nothing(old, new):
    run_tests = fake_run(lambda _, n: old if n == 0 else new)
    result = search(RELEASES[:2], {"a": "code"}, run_tests)["a"]
    assert result["outcome"] == "inconclusive" and "in 1.0" in result["why"]


# ---------- the locked container ----------


def test_container_has_no_network_secrets_or_rights():
    command = " ".join(run.container_command("3.12", Path("/p"), Path("/w")))
    for lock in (
        "--network none",
        "--read-only",
        "--cap-drop ALL",
        "--user 65534:65534",
        "no-new-privileges",
        "--pids-limit",
        "--memory",
        ":/packages:ro",
        ":/work:ro",
    ):
        assert lock in command
    assert "docker.sock" not in command and "GITHUB" not in command


def test_packages_are_installed_without_running_their_code(monkeypatch, tmp_path):
    commands = []

    def fake(command, **_):
        commands.append(command)
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(run.subprocess, "run", fake)
    release = ("0.20.0", "2021-10-13T10:00:00.123456Z")
    assert run.install("httpx", release, "3.10", tmp_path) is None
    text = " ".join(commands[0])
    assert "--only-binary :all:" in text and text.endswith("httpx==0.20.0")
    assert "--exclude-newer 2021-10-14T10:00:00" in text  # dependencies of its time


def test_job_with_a_strange_package_name_goes_nowhere(monkeypatch):
    monkeypatch.setattr(run, "fetch_releases", lambda _: pytest.fail("asked PyPI"))
    for name in ("../x", "--index-url=http://bad", "a b", ""):
        job = {"id": "1", "package": name, "old": "1", "new": "2", "tests": {}}
        assert run_job(job) == {"id": "1", "error": "Not a package name"}


# ---------- what runs inside it ----------


def run_inside(tmp_path, **tests):
    path = tmp_path / "tests.json"
    path.write_text(json.dumps(tests), encoding="utf-8")
    done = subprocess.run(
        [sys.executable, inside.__file__, str(path)], capture_output=True, text=True
    )
    return json.loads(done.stdout.splitlines()[-1][len(inside.MARK) :])


def test_only_true_and_false_are_answers(tmp_path):
    results = run_inside(
        tmp_path,
        good="def old_behaviour(): return True\ndef new_behaviour(): return False",
        crash="def old_behaviour(): return 1 / 0\ndef new_behaviour(): return 1",
        broken="def old_behaviour(:",
        quits="import os\ndef old_behaviour(): os._exit(0)\n"
        "def new_behaviour(): raise SystemExit",
    )
    assert results["good"] == OLD
    assert "ZeroDivisionError" in results["crash"]["old_behaviour"]["error"]
    assert results["crash"]["new_behaviour"] == {"error": "no answer"}
    assert "SyntaxError" in results["broken"]["new_behaviour"]["error"]
    assert "without an answer" in results["quits"]["old_behaviour"]["error"]
    assert "SystemExit" in results["quits"]["new_behaviour"]["error"]


def test_tests_that_hang_do_not_add_up(tmp_path, monkeypatch):
    source = Path(inside.__file__).read_text(encoding="utf-8")
    copy = tmp_path / "inside.py"
    copy.write_text(source.replace("TIMEOUT_S = 20", "TIMEOUT_S = 2"), encoding="utf-8")
    monkeypatch.setattr(inside, "__file__", str(copy))
    hang = "import time\ndef old_behaviour(): time.sleep(60)\nnew_behaviour = None"
    started = time.monotonic()
    results = run_inside(tmp_path, **{f"t{n}": hang for n in range(4)})
    assert time.monotonic() - started < 8  # one after the other: more than 8
    assert results["t3"]["old_behaviour"] == {"error": "took too long"}


def test_tests_can_use_a_local_web_server(tmp_path):
    code = """
import urllib.request
from phantom import serve

def old_behaviour():
    with serve(lambda path: (200, {"X-Path": path}, b"hi")) as url:
        with urllib.request.urlopen(url + "/page") as reply:
            return reply.read() == b"hi" and reply.headers["X-Path"] == "/page"

def new_behaviour():
    return False
"""
    assert run_inside(tmp_path, a=code)["a"] == OLD
