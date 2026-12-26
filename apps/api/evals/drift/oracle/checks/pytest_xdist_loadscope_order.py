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


def both(first, second):
    """Two runs at the same time, to save time."""
    with ThreadPoolExecutor(2) as pool:
        return [f.result() for f in (pool.submit(first), pool.submit(second))]


def places(notes):
    """Which workers ran the tests of each kind."""
    found = {}
    for worker, kind in notes:
        found.setdefault(kind, []).append(worker)
    return found


SCOPES = """
import pytest
from notes import note

@pytest.mark.parametrize("number", range(6))
def test_function(number):
    note(__name__)

class TestOne:
    @pytest.mark.parametrize("number", range(6))
    def test_method(self, number):
        note(__name__ + ".TestOne")

def test_last():
    note(__name__)
"""


@check("loadscope-units")
def loadscope_units():
    files = {"test_first.py": SCOPES, "test_second.py": SCOPES}
    code, notes, _ = run(files, "-n", "3", "--dist", "loadscope")
    found = places(notes)
    return (
        code == 0
        and {k: len(v) for k, v in found.items()}
        == {
            "test_first": 7,
            "test_first.TestOne": 6,
            "test_second": 7,
            "test_second.TestOne": 6,
        }
        and all(len(set(v)) == 1 for v in found.values())
        and len({w for v in found.values() for w in v}) == 3
    )


@check("loadscope-class-first")
def loadscope_class_first():
    # One module with two groups and two workers: each worker gets one group.
    code, notes, _ = run({"test_first.py": SCOPES}, "-n", "2", "--dist", "loadscope")
    found = places(notes)
    return (
        code == 0
        and len(set(found["test_first"])) == 1
        and len(set(found["test_first.TestOne"])) == 1
        and found["test_first"][0] != found["test_first.TestOne"][0]
    )


COLLECT = """
from notes import note

def pytest_collection_modifyitems(items):
    note(len(items))
"""


@check("workers-collect")
def workers_collect():
    files = {"conftest.py": COLLECT, "test_first.py": SCOPES}
    code, notes, _ = run(files, "-n", "2")
    collected = sorted((w, n) for w, n in notes if isinstance(n, int))
    return code == 0 and collected == [("gw0", 13), ("gw1", 13)]


ONE = """
import os
from notes import note

def test_it(request):
    config = request.config
    note(
        os.getpid(),
        os.environ.get("PYTEST_XDIST_WORKER_COUNT"),
        getattr(config, "workerinput", {}).get("mainargv"),
    )
"""


@check("maxprocesses-limit")
def maxprocesses_limit():
    def workers(*args):
        _, notes, _ = run(
            {"test_one.py": ONE}, "-n", "auto", *args, PYTEST_XDIST_AUTO_NUM_WORKERS=3
        )
        return notes[0][2]

    return both(lambda: workers(), lambda: workers("--maxprocesses", "2")) == ["3", "2"]


CONFTEST_PID = """
import os
from notes import note

def pytest_configure(config):
    if not hasattr(config, "workerinput"):
        note("main", os.getpid())
"""


@check("n0-main-process")
def n0_main_process():
    files = {"conftest.py": CONFTEST_PID, "test_one.py": ONE}

    def same_process(number):
        _, notes, _ = run(files, "-n", number)
        (main,) = [n[2] for n in notes if n[1] == "main"]
        (test,) = [n[1] for n in notes if n[1] != "main"]
        return main == test

    return both(lambda: same_process("0"), lambda: same_process("1")) == [True, False]


@check("mainargv")
def mainargv():
    code, notes, _ = run({"test_one.py": ONE}, "-n", "1", "--color=no")
    given = notes[0][3]
    return code == 0 and given[1:] == ["-n", "1", "--color=no"]


LOAD = """
import time
import pytest
from notes import note

@pytest.mark.parametrize("number", range(12))
def test_it(number):
    time.sleep(0.05)
    note("load")
"""


@check("tx-prefix")
def tx_prefix():
    code, notes, _ = run({"test_load.py": LOAD}, "-d", "--tx", "3*popen")
    ran = [worker for worker, _ in notes]
    return code == 0 and len(ran) == 12 and set(ran) == {"gw0", "gw1", "gw2"}
