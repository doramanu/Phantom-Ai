from harness import check, instead, python, skip

RUN = "import sys, pytest; sys.exit(pytest.main(['-q', '-p', 'no:cacheprovider']))"


def run(files):
    """(exit code, output) of pytest over these files."""
    done = python(RUN, files={"pytest.ini": "[pytest]\n"} | files)
    return done.returncode, done.stdout + done.stderr


def passes(test_file):
    return run({"test_it.py": test_file})[0] == 0


def refused(test_file):
    code, output = run({"test_it.py": test_file})
    return code != 0 and "PytestRemovedIn8Warning" in output


NOSE_CLASS = """
class TestIt:
    def setup(self):
        self.value = 1
    def test_it(self):
        assert self.value == 1
"""
NOSE_MODULE = """
calls = []
def setup():
    calls.append(1)
def test_it():
    assert calls == [1]
"""
WITH_SETUP = """
calls = []
def prepare():
    calls.append(1)
def test_it():
    assert calls == [1]
test_it.setup = prepare
"""

check("nose-support")(lambda: passes(NOSE_CLASS))
instead("nose-support")(lambda: refused(NOSE_CLASS))
# The statement covers functions and methods, so both must work.
check("nose-setup")(lambda: passes(NOSE_MODULE) and passes(NOSE_CLASS))
instead("nose-setup")(lambda: refused(NOSE_CLASS))
check("nose-run")(lambda: passes(WITH_SETUP))
instead("nose-run")(lambda: refused(WITH_SETUP))

PRIVATE = """
from _pytest.config.argparsing import Parser
def test_it():
    Parser()
"""
check("private-constructors")(lambda: passes(PRIVATE))
instead("private-constructors")(lambda: not passes(PRIVATE))


@check("tmpdir")
def tmpdir_is_legacy_path():
    return passes(
        "def test_it(tmpdir):\n    assert type(tmpdir).__name__ == 'LocalPath'\n"
    )


@check("filterwarnings")
def filterwarnings():
    test = "import warnings\ndef test_it():\n    warnings.warn('x', UserWarning)\n"
    ini = "[pytest]\nfilterwarnings = error\n"
    return passes(test) and run({"test_it.py": test, "pytest.ini": ini})[0] == 1


skip("policy", "A project policy, not the behaviour of one version")
skip("nose-doctests", "Too vague to turn into a check")
