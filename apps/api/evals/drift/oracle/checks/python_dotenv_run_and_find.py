import json
import subprocess
import sys
import tempfile
from io import StringIO

from dotenv import dotenv_values
from harness import check, clean_env, says, write

COMMAND = "from dotenv.cli import cli; cli(prog_name='dotenv')"
USER_AND_EMAIL = "USER=foo\nEMAIL=foo@example.org\n"


def dotenv(*args, files):
    """Runs the dotenv command in a folder with these files. Returns what was printed,
    also by a program that it started."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        write(folder, files)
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
    return done.stdout


SHOW = """import os
os.chdir(os.path.dirname(os.__file__))  # so that the folder can be deleted
print("started", os.environ.get("DOTENV_CHECK"))
"""


@check("run-command")
def run_command():
    files = {".env": "DOTENV_CHECK=foo\n", "foo.py": SHOW}
    return dotenv("run", "--", sys.executable, "foo.py", files=files).split() == [
        "started",
        "foo",
    ]


@check("list-json")
def list_json():
    printed = dotenv("list", "--format=json", files={".env": USER_AND_EMAIL})
    return json.loads(printed) == {"USER": "foo", "EMAIL": "foo@example.org"}


# A script below the folder of the .env file, started from yet another folder.
FIND = """import runpy
runpy.run_path("project/a/b/script.py", run_name="__main__")
"""


@check("find-higher")
def find_higher():
    script = """import os
from dotenv import find_dotenv
found = find_dotenv("check.env")
print(os.path.relpath(found).replace(os.sep, "/"), repr(find_dotenv("no-such-file.env")))
"""
    files = {"main.py": FIND, "project/a/b/script.py": script}
    in_project = says(
        "import runpy; runpy.run_path('main.py')",
        files=files | {"project/check.env": "A=1\n"},
    )
    nearest = says(
        "import runpy; runpy.run_path('main.py')",
        files=files | {"project/check.env": "A=1\n", "project/a/check.env": "A=2\n"},
    )
    return in_project == "project/check.env ''" and nearest == "project/a/check.env ''"


@check("load-uses-find")
def load_uses_find():
    script = """import os
import dotenv
import dotenv.main
real, calls = dotenv.main.find_dotenv, []
def watched(*args, **kwargs):
    calls.append(real(*args, usecwd=True, **kwargs))
    return calls[-1]
dotenv.main.find_dotenv = watched
dotenv.load_dotenv()
print(len(calls), os.path.basename(calls[0]), os.environ.get("DOTENV_CHECK"))
"""
    return says(script, files={".env": "DOTENV_CHECK=foo\n"}) == "1 .env foo"


LOAD = """import os
from io import StringIO
from dotenv import load_dotenv
result = load_dotenv(stream=StringIO({text!r}))
print(result, os.environ.get("DOTENV_CHECK"), os.environ.get("DOTENV_OTHER"))
"""


def after_loading(text, **env):
    return says(LOAD.format(text=text), **env)


@check("no-override")
def no_override():
    text = "DOTENV_CHECK=file\nDOTENV_OTHER=file\n"
    return after_loading(text, DOTENV_CHECK="before") == "True before file"


@check("load-returns")
def load_returns():
    return (
        after_loading("DOTENV_CHECK=1\n") == "True 1 None"
        and after_loading("") == "False None None"
        and after_loading("# only a comment\n") == "False None None"
    )


@check("name-without-value")
def name_without_value():
    text = "DOTENV_CHECK\nDOTENV_OTHER=1\n"
    values = dict(dotenv_values(stream=StringIO(text)))
    return values == {"DOTENV_CHECK": None, "DOTENV_OTHER": "1"} and after_loading(
        text
    ).endswith("None 1")
