import json

from harness import check, instead, python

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


def known():
    return shown_config()["known_standard_library"]


@check("stdlib-list")
def stdlib_list():
    return min(known()) == "_dummy_thread"


@instead("stdlib-list")
def one_more_module():
    return min(known()) == "_ast" and "_dummy_thread" in known()


@check("append-only")
def append_only():
    options = ("--add-import", "import os", "--append-only")
    return "import os" not in sort("x = 1\n", *options) and "import os" in sort(
        "import sys\n", *options
    )


@check("add-import")
def add_import():
    out = sort('"""Doc."""\nimport sys\n', "--add-import", "import os")
    return out.split() == ['"""Doc."""', "import", "os", "import", "sys"]


@check("extend-skip")
def extend_skip():
    seen = shown_config("--extend-skip", "mine.py")
    return "mine.py" in seen["extend_skip"] and "build" in seen["skip"]


@check("pyproject")
def pyproject():
    text = "from os import path, sep\n"
    settings = {"pyproject.toml": "[tool.isort]\nforce_single_line = true\n"}
    return (
        len(sort(text).splitlines()) == 1
        and len(sort(text, files=settings).splitlines()) == 2
    )


@check("single-line")
def single_line():
    out = sort("from os import path, sep\n", "--force-single-line-imports")
    return out.splitlines() == ["from os import path", "from os import sep"]


@check("filter-files")
def filter_files():
    files = {"a.py": WRONG}
    with_filter = ("a.py", "--check-only", "--skip", "a.py", "--filter-files")
    done = python(RUN, files, args=with_filter)
    unfiltered = python(RUN, files, args=("a.py", "--check-only", "--skip", "a.py"))
    return done.returncode == 0 and unfiltered.returncode == 1
