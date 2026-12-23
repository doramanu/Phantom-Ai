import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from harness import check

PROGRAM = """
def grade(n):
    if n > 5:
        return "high"
    return "low"


print(grade(9))
"""


def measured(*commands, **files):
    """Measure a small program, run the commands, give their output and files."""
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, "prog.py").write_text(files.pop("program", PROGRAM))
        for name, text in files.items():
            Path(tmp, name.replace("_", ".")).write_text(text)
        out = []
        for command in commands:
            done = subprocess.run(
                [sys.executable, "-m", "coverage", *command.split()],
                capture_output=True,
                text=True,
                cwd=tmp,
            )
            out.append(done.stdout)
        found = {
            p.relative_to(tmp).as_posix(): p.read_text(encoding="utf-8")
            for p in Path(tmp).rglob("*")
            if p.suffix in (".json", ".html", ".css")
        }
        return out, found


def report(*options):
    _, found = measured("run --branch prog.py", "json " + " ".join(options))
    return found["coverage.json"]


@check("totals")
def totals():
    found = json.loads(report())["totals"]
    lines, branches = (
        ("covered_lines", "num_statements"),
        ("covered_branches", "num_branches"),
    )
    return [found[n] for n in lines + branches] == [4, 5, 1, 2]


@check("formula")
def formula():
    found = json.loads(report())["totals"]
    done = found["covered_lines"] + found["covered_branches"]
    possible = found["num_statements"] + found["num_branches"]
    return abs(found["percent_covered"] - 100 * done / possible) < 1e-9


@check("json-file")
def json_file():
    _, found = measured("run prog.py", "json")
    return list(found) == ["coverage.json"]


@check("json-small")
def json_small():
    return "\n" not in report().strip() and "\n" in report("--pretty-print").strip()


@check("html-folder")
def html_folder():
    _, found = measured("run prog.py", "html")
    return "htmlcov/index.html" in found


@check("html-title")
def html_title():
    _, found = measured("run prog.py", "html")
    title = re.search("<title>(.*?)</title>", found["htmlcov/index.html"], re.S)
    return title.group(1).strip() == "Coverage report"


@check("extra-css")
def extra_css():
    config = "[html]\nextra_css = mine.css\n"
    _, found = measured(
        "run prog.py", "html", _coveragerc=config, mine_css="a { color: red }"
    )
    copies = [name for name in found if name.startswith("htmlcov/mine")]
    return len(copies) == 1
