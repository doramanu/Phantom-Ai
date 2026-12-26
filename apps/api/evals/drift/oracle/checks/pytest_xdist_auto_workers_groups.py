import json
from concurrent.futures import ThreadPoolExecutor

from harness import check, says

# Runs pytest in an empty folder and prints the exit code, what the tests wrote down
# with note(), and the output.
RUN = """
import contextlib, io, json, pathlib, sys
import pytest

text = io.StringIO()
with contextlib.redirect_stdout(text):
    code = pytest.main([*sys.argv[1:], "-p", "no:cacheprovider"])
notes = [json.loads(p.read_text()) for p in pathlib.Path().glob("note-*.json")]
print(json.dumps([int(code), notes, text.getvalue()]))
"""
NOTES = """
import json, os, pathlib, uuid

def note(*values):
    values = [os.environ.get("PYTEST_XDIST_WORKER"), *values]
    pathlib.Path(f"note-{uuid.uuid4().hex}.json").write_text(json.dumps(values))
"""


def run(files, *args, **env):
    code, notes, text = json.loads(
        says(RUN, files={"notes.py": NOTES, **files}, args=args, **env)
    )
    return code, notes, text


COUNT = """
import os
from notes import note

def test_count(worker_id):
    note(worker_id, os.environ.get("PYTEST_XDIST_WORKER_COUNT"))
"""


def seen(*args, files=None, **env):
    """The worker's name, the worker_id fixture and the number of workers."""
    code, notes, _ = run({"test_count.py": COUNT, **(files or {})}, *args, **env)
    return tuple(notes[0]) if code == 0 and len(notes) == 1 else None


def workers(*args, **options):
    return int(seen(*args, **options)[2])


def both(first, second):
    """Two runs at the same time, to save time."""
    with ThreadPoolExecutor(2) as pool:
        return [f.result() for f in (pool.submit(first), pool.submit(second))]


@check("auto-physical-cores")
def auto_physical_cores():
    import psutil

    return workers("-n", "auto") == psutil.cpu_count(logical=False)


@check("hook-over-variable")
def hook_over_variable():
    hook = "def pytest_xdist_auto_num_workers(config):\n    return 2\n"
    variable = {"PYTEST_XDIST_AUTO_NUM_WORKERS": "3"}
    return both(
        lambda: workers("-n", "auto", **variable),
        lambda: workers("-n", "auto", files={"conftest.py": hook}, **variable),
    ) == [3, 2]


GROUPS = """
import pytest
from notes import note

@pytest.mark.parametrize("number", range(12))
@pytest.mark.xdist_group("a")
def test_only_a(number):
    note("only a")

@pytest.mark.parametrize("number", range(6))
@pytest.mark.xdist_group("a")
@pytest.mark.xdist_group("b")
def test_a_b(number):
    note("joined")

@pytest.mark.parametrize("number", range(6))
@pytest.mark.xdist_group("b")
@pytest.mark.xdist_group("a")
def test_b_a(number):
    note("joined")
"""


def places(notes):
    """Which workers ran the tests of each kind."""
    found = {}
    for worker, kind in notes:
        found.setdefault(kind, []).append(worker)
    return found


@check("loadgroup-joined")
def loadgroup_joined():
    code, notes, _ = run({"test_groups.py": GROUPS}, "-n", "2", "--dist", "loadgroup")
    found = places(notes)
    return (
        code == 0
        and {k: len(v) for k, v in found.items()} == {"only a": 12, "joined": 12}
        and all(len(set(v)) == 1 for v in found.values())
        and set(found["only a"]) != set(found["joined"])
    )


CRASH = """
import os
from notes import note

def test_crash():
    os._exit(1)

def test_after():
    note("ran")
"""


@check("crash-restart")
def crash_restart():
    files = {"test_crash.py": CRASH}
    (code, notes, text), (limited, notes_limited, text_limited) = both(
        lambda: run(files, "-n", "1"),
        lambda: run(files, "-n", "1", "--max-worker-restart", "0"),
    )
    return (
        code == 1
        and "1 failed, 1 passed" in text
        and [n[1] for n in notes] == ["ran"]
        and notes[0][0] != "gw0"
        and limited != 0
        and notes_limited == []
        and "1 failed" in text_limited
    )


FILE = """
import pytest
from notes import note

@pytest.mark.parametrize("number", range(8))
def test_it(number):
    note(__name__)

class TestMore:
    def test_method(self):
        note(__name__)
"""


@check("loadfile-same-worker")
def loadfile_same_worker():
    files = {f"test_{name}.py": FILE for name in ("one", "two", "three")}
    code, notes, _ = run(files, "-n", "3", "--dist", "loadfile")
    found = places(notes)
    return (
        code == 0
        and len(found) == 3
        and all(len(v) == 9 and len(set(v)) == 1 for v in found.values())
    )


@check("worker-id-master")
def worker_id_master():
    without, single = both(lambda: seen("-n0"), lambda: seen("-n1"))
    return without[:2] == (None, "master") and single[:2] == ("gw0", "gw0")


@check("worker-count-variable")
def worker_count_variable():
    return both(lambda: workers("-n", "4"), lambda: workers("-n", "2")) == [4, 2]


DIFFERENT = """
import os
import pytest
from notes import note

names = ["a", "b", "c"]
if os.environ.get("PYTEST_XDIST_WORKER") == "gw1":
    names.reverse()

@pytest.mark.parametrize("name", names)
def test_it(name):
    note(name)
"""


@check("same-collection-needed")
def same_collection_needed():
    files = {"test_different.py": DIFFERENT}
    (alone, _, _), (code, notes, text) = both(
        lambda: run(files, "-n", "1"), lambda: run(files, "-n", "2")
    )
    return (
        alone == 0
        and code != 0
        and notes == []
        and "Different tests were collected" in text
    )
