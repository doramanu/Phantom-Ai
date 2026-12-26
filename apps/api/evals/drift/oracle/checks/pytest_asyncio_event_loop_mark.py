import json

from harness import check, instead, python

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


WIDE = """
import asyncio
import pytest
import pytest_asyncio

MARKS

LOOP

@pytest_asyncio.fixture(scope="module")
async def wide():
    return asyncio.get_running_loop()

@pytest.mark.asyncio
async def test_one(wide):
    assert wide is asyncio.get_running_loop()

@pytest.mark.asyncio
async def test_two(wide):
    assert wide is asyncio.get_running_loop()
"""
LOOP = """
@pytest.fixture(scope="module")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()
"""


def wide_fixture(marks="", loop=""):
    """How two tests end that use an async fixture with module scope."""
    ended, _, text = run(WIDE.replace("MARKS", marks).replace("LOOP", loop))
    return sorted(ended.values()), "ScopeMismatch" in text


def wide_fixture_with_mark():
    return wide_fixture(marks="pytestmark = pytest.mark.asyncio_event_loop")


@check("wider-scope-needs-loop")
def wider_scope_needs_loop():
    # An unknown mark does nothing, so this is also a fair test of the old version.
    refused = ["failed", "failed"], True
    return (
        wide_fixture(loop=LOOP) == (["passed", "passed"], False)
        and wide_fixture() == refused
        and wide_fixture_with_mark() == refused
    )


@instead("wider-scope-needs-loop")
def the_mark_is_enough():
    return wide_fixture_with_mark() == (["passed", "passed"], False)


OVERRIDDEN = """
import asyncio
import pytest
from notes import note

@pytest.mark.asyncio
async def test_one():
    note(getattr(asyncio.get_running_loop(), "ours", None))

@pytest.mark.asyncio
async def test_two():
    note(getattr(asyncio.get_running_loop(), "ours", None))
"""
OVERRIDE = """
import asyncio
import pytest

made = []

@pytest.fixture(scope="module")
def event_loop():
    loop = asyncio.new_event_loop()
    made.append(loop)
    loop.ours = len(made)
    yield loop
    loop.close()
"""


@check("override-event-loop")
def override_event_loop():
    _, normal, _ = run(OVERRIDDEN)
    _, in_file, _ = run(OVERRIDE + OVERRIDDEN)
    _, in_conftest, _ = run({"conftest.py": OVERRIDE, "test_it.py": OVERRIDDEN})
    return normal == [[None], [None]] and in_file == in_conftest == [[1], [1]]


TASK = """
import asyncio
import pytest
from notes import note

@pytest.mark.asyncio
async def test_task(event_loop):
    task = asyncio.current_task()
    note(isinstance(task, asyncio.Task), task.get_loop() is event_loop)
"""


@check("coroutine-as-task")
def coroutine_as_task():
    ended, notes, _ = run(TASK)
    return list(ended.values()) == ["passed"] and notes == [[True, True]]


OWN = """
import asyncio
import pytest
from notes import note

loops = []

@pytest.mark.asyncio
@pytest.mark.parametrize("number", range(3))
async def test_it(number):
    loops.append(asyncio.get_running_loop())
    note(len({id(loop) for loop in loops}))
"""


@check("own-loop-per-test")
def own_loop_per_test():
    _, notes, _ = run(OWN)
    return notes == [[1], [2], [3]]


UNMARKED = """
import asyncio
from notes import note

async def test_it():
    note("ran", asyncio.get_running_loop().is_running())
"""


def unmarked_runs(*args, ini=None):
    files = {"test_it.py": UNMARKED}
    if ini:
        files["pytest.ini"] = f"[pytest]\nasyncio_mode = {ini}\n"
    _, notes, _ = run(files, *args)
    return notes == [["ran", True]]


@check("option-precedence")
def option_precedence():
    return (
        unmarked_runs(ini="auto")
        and not unmarked_runs(ini="strict")
        and not unmarked_runs("--asyncio-mode=strict", ini="auto")
        and unmarked_runs("--asyncio-mode=auto", ini="strict")
    )


@check("strict-default")
def strict_default():
    marked = UNMARKED.replace(
        "async def", "import pytest\n@pytest.mark.asyncio\nasync def"
    )
    _, notes, _ = run(marked)
    return (
        notes == [["ran", True]]
        and not unmarked_runs()
        and unmarked_runs("--asyncio-mode=auto")
    )


CLOSED = """
import pytest
from notes import note

loops = []

def test_first(event_loop):
    loops.append(event_loop)
    note(event_loop.is_closed())

def test_second():
    note(loops[0].is_closed())
"""


@check("loop-closed-at-end")
def loop_closed_at_end():
    _, notes, _ = run(CLOSED)
    return notes == [[False], [True]]


PORTS = """
import socket
from notes import note

def test_ports(unused_tcp_port_factory):
    ports = [unused_tcp_port_factory() for _ in range(20)]
    for port in ports[:3]:
        with socket.socket() as server:
            server.bind(("127.0.0.1", port))
    note(len(set(ports)))
"""


@check("different-ports")
def different_ports():
    ended, notes, _ = run(PORTS)
    return ended == {"test_ports": "passed"} and notes == [[20]]
