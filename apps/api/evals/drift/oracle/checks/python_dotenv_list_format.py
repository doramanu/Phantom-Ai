import os
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from io import StringIO
from pathlib import Path

from dotenv import dotenv_values
from harness import check, clean_env, instead, says, write

COMMAND = "from dotenv.cli import cli; cli(prog_name='dotenv')"


@contextmanager
def folder_with(files):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        write(folder, files)
        yield folder


def dotenv(folder, *args):
    """Runs the dotenv command in this folder and returns the lines it printed."""
    done = subprocess.run(
        [sys.executable, "-c", COMMAND, *args],
        cwd=folder,
        env=clean_env(),
        capture_output=True,
        text=True,
        timeout=60,
    )
    if done.returncode:
        raise RuntimeError(done.stderr.strip())
    return done.stdout.splitlines()


def listed_after_two_sets():
    with folder_with({".env": ""}) as folder:
        dotenv(folder, "set", "USER", "foo")
        dotenv(folder, "set", "EMAIL", "foo@example.org")
        return dotenv(folder, "list")


@check("list-output")
def list_output():
    return listed_after_two_sets() == ["USER=foo", "EMAIL=foo@example.org"]


@instead("list-output")
def listed_by_name():
    return listed_after_two_sets() == ["EMAIL=foo@example.org", "USER=foo"]


SHOW = """import os
print("started", os.environ.get("DOTENV_CHECK"))
"""


@check("run-command")
def run_command():
    with folder_with({".env": "DOTENV_CHECK=foo\n", "foo.py": SHOW}) as folder:
        return dotenv(folder, "run", "--", sys.executable, "foo.py") == ["started foo"]


LOAD = """import os
from dotenv import load_dotenv
load_dotenv(".env", override={override})
print(*(os.environ.get(name) for name in ("DOTENV_A", "DOTENV_B", "DOTENV_C")))
"""


def after_loading(text, override=False, **env):
    return says(LOAD.format(override=override), files={".env": text}, **env)


@check("load-all")
def load_all():
    return after_loading("DOTENV_A=1\nDOTENV_B='two'\nDOTENV_C=3\n") == "1 two 3"


@check("values-no-environment")
def values_no_environment():
    before = dict(os.environ)
    with folder_with({".env": "DOTENV_A=1\nDOTENV_B=2\n"}) as folder:
        values = dotenv_values(Path(folder) / ".env")
    return (
        isinstance(values, dict)
        and dict(values) == {"DOTENV_A": "1", "DOTENV_B": "2"}
        and dict(os.environ) == before
    )


def parsed(text):
    return dict(dotenv_values(stream=StringIO(text)))


@check("bare-variable")
def bare_variable():
    values = parsed("DOTENV_A=example.org\nBARE=x@$DOTENV_A\nBRACES=x@${DOTENV_A}\n")
    return values["BARE"] == "x@$DOTENV_A" and values["BRACES"] == "x@example.org"


@check("stream-argument")
def stream_argument():
    code = """import os
from io import StringIO
from dotenv import load_dotenv
load_dotenv(stream=StringIO("DOTENV_A=foo"))
print(os.environ.get("DOTENV_A"))
"""
    return (
        parsed("DOTENV_A=foo\nDOTENV_B=x")
        == {
            "DOTENV_A": "foo",
            "DOTENV_B": "x",
        }
        and says(code) == "foo"
    )


@check("spaces-and-comments")
def spaces_and_comments():
    return parsed("  A  =  one  \nB=two # comment\nC = 'three' # comment\n") == {
        "A": "one",
        "B": "two",
        "C": "three",
    }


@check("environment-first")
def environment_first():
    text = (
        "DOTENV_A=file\nDOTENV_B=${DOTENV_A:-default}\nDOTENV_C=${DOTENV_NO:-default}\n"
    )
    return (
        after_loading(text, DOTENV_A="environment") == "environment environment default"
        and after_loading(text) == "file file default"
    )
