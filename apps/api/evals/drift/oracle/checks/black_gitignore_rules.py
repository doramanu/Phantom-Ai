import os
import subprocess
import sys
import tempfile
from pathlib import Path

import black
from harness import check


def tidy(code):
    return black.format_str(code, mode=black.Mode())


def formatted(*options, ignore=""):
    """Run Black on a folder and give the files it changed and its cache files."""
    with tempfile.TemporaryDirectory() as tmp:
        folder, cache = Path(tmp, "code"), Path(tmp, "cache")
        folder.mkdir()
        for name in ("one", "two", "three"):
            Path(folder, name + ".py").write_text("x = ( 1 )\n")
        Path(folder, ".gitignore").write_text(ignore)
        subprocess.run(
            [sys.executable, "-m", "black", *options, "."],
            capture_output=True,
            cwd=folder,
            env={**os.environ, "BLACK_CACHE_DIR": str(cache)},
            check=True,
        )
        changed = {p.stem for p in folder.glob("*.py") if "(" not in p.read_text()}
        return changed, [p for p in cache.rglob("*") if p.is_file()]


@check("gitignore")
def gitignore():
    return formatted(ignore="two.py\n")[0] == {"one", "three"}


@check("extend-exclude")
def extend_exclude():
    changed, _ = formatted("--extend-exclude", "three", ignore="two.py\n")
    return changed == {"one"}


@check("cache-dir")
def cache_dir():
    return len(formatted()[1]) > 0


@check("stdin")
def stdin():
    done = subprocess.run(
        [sys.executable, "-m", "black", "-q", "-"],
        input="x = ( 1 )\n",
        capture_output=True,
        text=True,
    )
    return done.stdout == "x = 1\n"


@check("magic-comma")
def magic_comma():
    return (
        tidy("a = [1, 2,]\n") == "a = [\n    1,\n    2,\n]\n"
        and tidy("a = [\n    1,\n    2\n]\n") == "a = [1, 2]\n"
    )


@check("backslashes")
def backslashes():
    long = "some_quite_long_condition_name_number_"
    out = tidy(f"if {long}1 \\\n  and {long}2 \\\n  and {long}3:\n    pass\n")
    return "\\" not in out and out.startswith("if (\n")


@check("two-lines")
def two_lines():
    out = tidy("x = 1\ndef f():\n    pass\ny = 2\n")
    return out == "x = 1\n\n\ndef f():\n    pass\n\n\ny = 2\n"
