import json

from harness import check, python

# Runs pytest in an empty folder and prints, for each test, how it ended, and what the
# tests wrote down with note(), and the output.
RUN = """
import contextlib, io, json, sys
import pytest

class Results:
    ended = {}

    def pytest_runtest_logreport(self, report):
        name = report.nodeid.split("::", 1)[-1]
        if report.when == "call" or report.outcome != "passed":
            self.ended[name] = report.outcome

text = io.StringIO()
with contextlib.redirect_stdout(text):
    pytest.main([*sys.argv[1:], "-p", "no:cacheprovider"], plugins=[Results()])
import notes
print(json.dumps([Results.ended, notes.NOTES, text.getvalue()]))
"""
NOTES = """
NOTES = []

def note(*values):
    NOTES.append(list(values))
"""


def run(files, *args):
    if isinstance(files, str):
        files = {"test_it.py": files}
    done = python(RUN, files={"notes.py": NOTES, **files}, args=args)
    return json.loads(done.stdout.strip().splitlines()[-1])


STRICT = """
import inspect
import pytest
import pytest_asyncio
from notes import note

@pytest.fixture
async def plain():
    note("plain fixture ran")
    return "value"

@pytest_asyncio.fixture
async def own():
    return "value"

@pytest.mark.asyncio
async def test_plain(plain):
    note("plain", inspect.isawaitable(plain))
    if inspect.iscoroutine(plain):
        plain.close()

@pytest.mark.asyncio
async def test_own(own):
    note("own", own)
"""


@check("strict-only-own")
def strict_only_own():
    _, notes, _ = run(STRICT, "--asyncio-mode=strict")
    return notes == [["plain", True], ["own", "value"]]


MARK = """
import pytest

@pytest.mark.asyncio(ARGUMENT="module")
async def test_it():
    pass
"""


@check("mark-scope-deprecated")
def mark_scope_deprecated():
    option = "asyncio_default_fixture_loop_scope=function"

    def warned(argument):
        ended, _, text = run(MARK.replace("ARGUMENT", argument), "-o", option)
        return ended == {"test_it": "passed"} and "DeprecationWarning" in text

    ended, _, text = run(MARK.replace("ARGUMENT", "loop_scope"), "-o", option)
    return (
        warned("scope")
        and ended == {"test_it": "passed"}
        and "DeprecationWarning" not in text
    )


DEFAULT = """
import asyncio
import pytest
import pytest_asyncio
from notes import note

loops = []

@pytest_asyncio.fixture(scope="SCOPE")
async def loop_of_fixture():
    loops.append(asyncio.get_running_loop())

@pytest.mark.asyncio(loop_scope="SCOPE")
async def test_one(loop_of_fixture):
    note(len(loops), loops[-1] is asyncio.get_running_loop())

@pytest.mark.asyncio(loop_scope="SCOPE")
async def test_two(loop_of_fixture):
    note(len(loops), loops[-1] is asyncio.get_running_loop(), loops[0] is loops[-1])
"""


@check("default-fixture-scope")
def default_fixture_scope():
    _, module, _ = run(DEFAULT.replace("SCOPE", "module"))
    _, function, _ = run(DEFAULT.replace("SCOPE", "function"))
    return module == [[1, True], [1, True, True]] and function == [
        [1, True],
        [2, True, False],
    ]


TASK = """
import asyncio
import pytest
from notes import note

@pytest.mark.asyncio
async def test_task(event_loop_policy):
    task = asyncio.current_task()
    note(isinstance(task, asyncio.Task), task.get_loop() is asyncio.get_running_loop())
"""


@check("runs-as-task")
def runs_as_task():
    ended, notes, _ = run(TASK)
    return ended == {"test_task": "passed"} and notes == [[True, True]]


POLICY = """
import asyncio
import pytest
from notes import note

class One(asyncio.DefaultEventLoopPolicy):
    pass

class Two(asyncio.DefaultEventLoopPolicy):
    pass

@pytest.fixture(params=[One(), Two()])
def event_loop_policy(request):
    return request.param

@pytest.mark.asyncio
async def test_a():
    note("a", type(asyncio.get_event_loop_policy()).__name__)

@pytest.mark.asyncio
async def test_b():
    note("b", type(asyncio.get_event_loop_policy()).__name__)
"""


@check("policy-per-parameter")
def policy_per_parameter():
    _, notes, _ = run(POLICY)
    return sorted(notes) == [
        ["a", "One"],
        ["a", "Two"],
        ["b", "One"],
        ["b", "Two"],
    ]


PACKAGE = """
import asyncio
import pytest
from notes import note

@pytest.mark.asyncio(loop_scope="package")
async def test_one():
    note(__name__, id(asyncio.get_running_loop()))

@pytest.mark.asyncio(loop_scope="package")
async def test_two():
    note(__name__, id(asyncio.get_running_loop()))
    KEEP.append(asyncio.get_running_loop())

KEEP = []
"""


@check("subpackages-own-loop")
def subpackages_own_loop():
    files = {
        "pkg/__init__.py": "",
        "pkg/test_top.py": PACKAGE,
        "pkg/test_top_too.py": PACKAGE,
        "pkg/sub/__init__.py": "",
        "pkg/sub/test_below.py": PACKAGE,
    }
    _, notes, _ = run(files)
    loops = {}
    for module, loop in notes:
        loops.setdefault(module.split(".")[-1], set()).add(loop)
    return (
        len(notes) == 6
        and loops["test_top"] == loops["test_top_too"]
        and len(loops["test_top"]) == len(loops["test_below"]) == 1
        and loops["test_top"] != loops["test_below"]
    )


AUTO = """
import pytest
from notes import note

@pytest.fixture
async def coroutine():
    return "returned"

@pytest.fixture
async def generator():
    yield "yielded"
    note("cleaned up")

async def test_it(coroutine, generator):
    note(coroutine, generator)
"""


@check("auto-converts")
def auto_converts():
    ended, notes, _ = run(AUTO, "--asyncio-mode=auto")
    return ended == {"test_it": "passed"} and notes == [
        ["returned", "yielded"],
        ["cleaned up"],
    ]


CACHED = """
import asyncio
import pytest
import pytest_asyncio
from notes import note

loops = []

@pytest_asyncio.fixture(loop_scope="module", scope="function")
async def again():
    loops.append(asyncio.get_running_loop())

@pytest.mark.asyncio(loop_scope="module")
async def test_one(again):
    pass

@pytest.mark.asyncio(loop_scope="module")
async def test_two(again):
    note(len(loops), loops[0] is loops[1])
"""
TOO_NARROW = """
import pytest
import pytest_asyncio

@pytest_asyncio.fixture(loop_scope="function", scope="module")
async def wide():
    pass

@pytest.mark.asyncio
async def test_it(wide):
    pass
"""


@check("cached-same-loop")
def cached_same_loop():
    ended, notes, _ = run(CACHED)
    narrow, _, _ = run(TOO_NARROW)
    return (
        ended == {"test_one": "passed", "test_two": "passed"}
        and notes == [[2, True]]
        and narrow == {"test_it": "failed"}
    )
