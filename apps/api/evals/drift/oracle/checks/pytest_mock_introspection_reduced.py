import re
import subprocess
import sys
import tempfile

from harness import check, clean_env, write


def run(tests, *args, ini=""):
    """Runs pytest on one test file in an empty folder: (exit code, output).
    Exit code 0 means that every test passed, 1 that a test failed."""
    with tempfile.TemporaryDirectory() as folder:
        write(folder, {"test_it.py": tests, "pytest.ini": f"[pytest]\n{ini}\n"})
        done = subprocess.run(
            [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", *args],
            cwd=folder,
            env=clean_env(PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1"),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=100,
        )
    if done.returncode not in (0, 1):
        raise RuntimeError(done.stdout[-150:] + done.stderr[-150:])
    return done.returncode, done.stdout


def passes(tests, count):
    code, output = run(tests)
    return code == 0 and re.search(rf"\b{count} passed\b", output) is not None


WRONG = """
def test_wrong_arguments(mocker):
    m = mocker.Mock()
    m("fo")
    m.assert_called_once_with("", bar=4)
"""


def compared(*args, **options):
    """Whether the failure explains which arguments differ. It must fail anyway."""
    code, output = run(WRONG, *args, **options)
    if code != 1 or "AssertionError" not in output:
        raise RuntimeError("the assertion did not fail")
    return (
        "pytest introspection follows" in output
        and re.search(r"assert \('fo',\) == \('',\)", output) is not None
        and re.search(r"assert \{\} == \{'bar': 4\}", output) is not None
    )


@check("introspection")
def introspection():
    return compared()


@check("introspection-off")
def introspection_off():
    return compared() and not compared(ini="mock_traceback_monkeypatch = false")


@check("introspection-native")
def introspection_native():
    return compared("--tb=short") and not compared("--tb=native")


@check("spy-attributes-reset")
def spy_attributes_reset():
    return passes(
        """
import pytest

class Foo:
    def bar(self, v):
        return 10 // v

def values(spy):
    return spy.spy_return, list(spy.spy_return_list), spy.spy_exception

def test_reset(mocker):
    foo = Foo()
    spy = mocker.spy(foo, "bar")
    initial = values(spy)
    assert foo.bar(5) == 2
    assert values(spy) == (2, [2], None)
    mocker.resetall()
    assert values(spy) == initial == (None, [], None)
    with pytest.raises(ZeroDivisionError):
        foo.bar(0)
    assert isinstance(spy.spy_exception, ZeroDivisionError)
    mocker.resetall()
    assert values(spy) == initial
""",
        1,
    )


@check("stop-spy")
def stop_spy():
    return passes(
        """
import os

class Foo:
    def bar(self):
        return 42

def test_stop(mocker):
    spy = mocker.spy(Foo, "bar")
    foo = Foo()
    assert foo.bar() == 42
    assert spy.call_count == 1
    mocker.stop(spy)
    assert foo.bar() == 42
    assert spy.call_count == 1

def test_stop_patch(mocker):
    real = os.getcwd
    one = mocker.patch("os.getcwd", return_value="nowhere")
    two = mocker.patch("os.listdir", return_value=["nothing"])
    assert os.getcwd() == "nowhere"
    mocker.stop(one)
    assert os.getcwd is real
    assert os.listdir() == ["nothing"]
""",
        2,
    )


@check("async-stub-call")
def async_stub_call():
    return passes(
        """
import asyncio
import pytest

def test_async_stub(mocker):
    async def main():
        stub = mocker.async_stub(name="on_something_stub")
        pending = stub("foo", "bar")
        stub.assert_called_once_with("foo", "bar")
        with pytest.raises(AssertionError):
            stub.assert_awaited_once_with("foo", "bar")
        await pending
        stub.assert_awaited_once_with("foo", "bar")

    asyncio.run(main())
""",
        1,
    )


@check("context-manager-warning")
def context_manager_warning():
    return passes(
        """
import warnings
import pytest
from pytest_mock import PytestMockWarning

class A:
    def do_it(self):
        return False

def test_patch(mocker):
    with pytest.warns(PytestMockWarning):
        with mocker.patch.object(A, "do_it", return_value=True):
            pass

def test_context_manager(mocker):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        with mocker.patch.context_manager(A, "do_it", return_value=True):
            assert A().do_it() is True
""",
        2,
    )
