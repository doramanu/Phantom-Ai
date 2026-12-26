import ast
from functools import cache

from harness import check, python

FILES = {
    "app.py": "def one(x=1):\n    if x:\n        return 1\n    return 0\n",
    "test_one.py": "import app\n\n\ndef test_one():\n    assert app.one() == 1\n",
}
# Runs pytest, then prints the exit code, what is in the folder and what was recorded.
RUN = """
import os, subprocess, sys
import coverage
command = [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", *sys.argv[1:]]
code = subprocess.run(command).returncode
kinds = {name: "dir" if os.path.isdir(name) else "file" for name in os.listdir()}
data = coverage.CoverageData()
data.read()
print()
print((code, kinds, sorted(data.measured_contexts()), data.has_arcs()))
"""


@cache
def pytest(*args, config="[run]\n"):
    """(output, exit code, files and folders, contexts, whether branches were measured)"""
    args = ("--cov=app", "--cov-config=.coveragerc", *args)
    done = python(RUN, files=FILES | {".coveragerc": config}, args=args)
    if done.returncode:
        raise RuntimeError(done.stderr[-200:])
    return done.stdout, *ast.literal_eval(done.stdout.strip().splitlines()[-1])


def total(output):
    """The last column of the TOTAL lines in the terminal reports."""
    lines = [line.split() for line in output.splitlines()]
    return [line[-1] for line in lines if line[:1] == ["TOTAL"]]


FILE_REPORTS = [
    "--cov-report=html:out_html",
    "--cov-report=annotate:out_notes",
    "--cov-report=xml:out.xml",
    "--cov-report=json:out.json",
    "--cov-report=markdown:out.md",
    "--cov-report=lcov:out.info",
]
OUTPUTS = {
    "out_html": "dir",
    "out_notes": "dir",
    "out.xml": "file",
    "out.json": "file",
    "out.md": "file",
    "out.info": "file",
}


@check("fail-under")
def fail_under():
    # Three of the four lines run: 75 %.
    return (
        pytest("--cov-fail-under=80")[1] == 1
        and pytest("--cov-fail-under=70")[1] == 0
        and pytest("--cov-fail-under=80", "--cov-report=")[1] == 1
    )


@check("no-default-term")
def no_default_term():
    output, code, *_ = pytest(*FILE_REPORTS)
    default = pytest("--cov-fail-under=70")[0]
    return code == 0 and total(output) == [] and total(default) == ["75%"]


@check("combined-reports")
def combined_reports():
    output, code, found, *_ = pytest("--cov-report=term", *FILE_REPORTS)
    only_two = pytest("--cov-report=term", "--cov-report=json:out.json")
    return (
        code == only_two[1] == 0
        and total(output) == total(only_two[0]) == ["75%"]
        and set(OUTPUTS) <= set(found)
        and set(OUTPUTS) & set(only_two[2]) == {"out.json"}
    )


@check("empty-report")
def empty_report():
    output, code, found, *_ = pytest("--cov-report=")
    return (
        code == 0
        and total(output) == []
        and ".coverage" in found
        and total(pytest("--cov-fail-under=70")[0]) == ["75%"]
    )


@check("output-paths")
def output_paths():
    found = pytest(*FILE_REPORTS)[2]
    return {name: found.get(name) for name in OUTPUTS} == OUTPUTS


@check("branch-option")
def branch_option():
    off = "[run]\nbranch = False\n"
    return (
        pytest("--cov-branch", config=off)[4] is True
        and pytest("--cov-report=")[4] is False
    )


@check("test-context")
def test_context():
    contexts = set(pytest("--cov-context=test")[3])
    return "test_one.py::test_one|run" in contexts and contexts <= {
        "",
        "test_one.py::test_one|setup",
        "test_one.py::test_one|run",
        "test_one.py::test_one|teardown",
    }
