import contextlib
import functools
import io
import json
import os
import subprocess
import tarfile
import tempfile
import urllib.request
from importlib.metadata import version
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import black
from harness import check, instead

RELEASE = version("black")


def fetched(url):
    with urllib.request.urlopen(url, timeout=60) as answer:
        return answer.read()


@functools.cache
def action_code():
    """The code of the GitHub action, from the source package of this release."""
    files = json.loads(fetched(f"https://pypi.org/pypi/black/{RELEASE}/json"))["urls"]
    url = next(f["url"] for f in files if f["packagetype"] == "sdist")
    with tarfile.open(fileobj=io.BytesIO(fetched(url))) as package:
        return package.extractfile(f"black-{RELEASE}/action/main.py").read()


def requested(wanted=""):
    """Run the action without installing anything; give what it asks pip for."""
    calls = []

    def note(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(returncode=0, stdout="")

    with tempfile.TemporaryDirectory() as tmp:
        # GitHub writes the name of the chosen tag into this file.
        Path(tmp, ".git_archival.txt").write_text(f"describe-name: {RELEASE}\n")
        settings = {"GITHUB_ACTION_PATH": tmp, "INPUT_VERSION": wanted}
        with (
            mock.patch.dict(os.environ, settings),
            mock.patch.object(subprocess, "run", note),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.suppress(SystemExit),
        ):
            exec(compile(action_code(), "main.py", "exec"), {"__name__": "__main__"})
    return next(c[-1] for c in calls if "install" in c)


@check("action-latest")
def action_latest():
    return requested() == "black[colorama]"


@instead("action-latest")
def action_pins_a_release():
    return requested() == f"black[colorama]=={RELEASE}"


@check("action-independent")
def action_independent():
    return RELEASE not in requested()


@instead("action-independent")
def action_decides():
    return RELEASE in requested()


@check("action-version")
def action_version():
    return requested("22.1.0") == "black[colorama]==22.1.0"


def tidy(code):
    return black.format_str(code, mode=black.Mode())


@check("line-length")
def line_length():
    def call(length):
        start = "call(aaaaaaaa, "
        return start + "b" * (length - len(start) - 1) + ")\n"

    return tidy(call(88)) == call(88) and tidy(call(89)) != call(89)


@check("quotes")
def quotes():
    return tidy("x = 'a'\n") == 'x = "a"\n'


@check("numbers")
def numbers():
    return tidy("x = 0XAB + 1E10\n") == "x = 0xAB + 1e10\n"


@check("fmt-skip")
def fmt_skip():
    line = "x = ( 1 )  # fmt: skip\n"
    return tidy(line) == line and tidy("x = ( 1 )\n") == "x = 1\n"
