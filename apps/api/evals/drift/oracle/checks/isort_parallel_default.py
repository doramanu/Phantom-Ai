import json

from harness import check, python

RUN = "import sys; from isort.main import main; main(sys.argv[1:])"


def sort(text, *args, files=None):
    """What isort makes of a file, without touching it."""
    done = python(
        RUN, {"a.py": text, **(files or {})}, args=("a.py", "--stdout", *args)
    )
    if done.returncode:
        raise RuntimeError(done.stderr[-200:])
    lines = [line for line in done.stdout.splitlines() if line]  # \r on Windows
    return "\n".join(lines)


def checked(files, *args):
    """The files isort complains about when it looks through a folder."""
    done = python(RUN, files, args=(".", "--check-only", *args))
    return sorted(name for name in files if name in done.stderr)


def shown_config(*args):
    return json.loads(python(RUN, args=("--show-config", *args)).stdout)


WRONG = "import sys\nimport os\n"
RIGHT = "import os\nimport sys\n"


@check("skip-twice")
def skip_twice():
    files = {"one.py": WRONG, "two.py": WRONG, "three.py": WRONG}
    return checked(files, "--skip", "one.py", "--skip", "two.py") == ["three.py"]


@check("skip-default")
def skip_default():
    files = {"a.py": WRONG, "build/b.py": WRONG, "node_modules/c.py": WRONG}
    done = python(RUN, files, args=(".", "--check-only"))
    return "a.py" in done.stderr and not any(n in done.stderr for n in ("b.py", "c.py"))


@check("jobs")
def jobs():
    files = {f"f{n}.py": WRONG for n in range(3)}
    return checked(files, "--jobs", "2") == sorted(files)


@check("combine-star")
def combine_star():
    text = "from os import path\nfrom os import *\n"
    return sort(text, "--combine-star") == "from os import *"


@check("reverse-relative")
def reverse_relative():
    text = "from . import a\nfrom .. import b\n"
    return sort(text) != sort(text, "--reverse-relative")


@check("skip-file")
def skip_file():
    files = {"a.py": "# isort: skip_file\n" + WRONG, "b.py": WRONG}
    return checked(files) == ["b.py"]


@check("skip-line")
def skip_line():
    text = "import sys\nimport abc  # isort: skip\nimport os\n"
    plain = text.replace("  # isort: skip", "")
    return sort(plain).startswith("import abc") and not sort(text).startswith(
        "import abc"
    )
