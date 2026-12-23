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


FULL = "import full\n" + PROGRAM


def html(*options):
    commands = ("run --source=. prog.py", "html " + " ".join(options))
    return measured(*commands, program=FULL, full_py="x = 1\n")[1]


@check("module-links")
def module_links():
    found = html()
    index = found["htmlcov/index.html"]
    pages = re.findall(r'<a href="([^"]*full_py\.html)">', index)
    return bool(pages) and "htmlcov/" + pages[0] in found


@check("html-skip")
def html_skip():
    index = html("--skip-covered")["htmlcov/index.html"]
    return "prog.py" in index and "full.py" not in index


@check("ctracer")
def ctracer():
    out, _ = measured("debug sys")
    return re.search(r"CTracer: (un)?available", out[0]) is not None


@check("config-files")
def config_files():
    config = "[coverage:run]\nbranch = true\n"
    plain, _ = measured("debug config")
    changed, _ = measured("debug config", setup_cfg=config)
    return "branch: False" in plain[0] and "branch: True" in changed[0]


def text(option):
    commands = ("run --source=. prog.py", "report " + option)
    return measured(*commands, program=FULL, full_py="x = 1\n")[0][1]


@check("report-skip")
def report_skip():
    return "full.py" in text("") and "full.py" not in text("--skip-covered")


@check("format-total")
def format_total():
    return re.fullmatch(r"\d+", text("--format=total").strip()) is not None


@check("format-markdown")
def format_markdown():
    return text("--format=markdown").startswith("| Name")
