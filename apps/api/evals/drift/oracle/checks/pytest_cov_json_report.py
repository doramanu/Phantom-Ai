import ast
from functools import cache

from harness import check, instead, python

FILES = {
    "app.py": "def one():\n    return 1\n\n\ndef two():\n    return 2\n",
    "test_one.py": "import app\n\n\ndef test_one():\n    assert app.one() == 1\n",
    "test_two.py": "import app\n\n\ndef test_two():\n    assert app.two() == 2\n",
}
# Runs pytest once per group of arguments, then prints the exit codes and the files.
RUN = """
import os, subprocess, sys
codes = []
for group in " ".join(sys.argv[1:]).split(" THEN "):
    command = [sys.executable, "-m", "pytest", "-p", "no:cacheprovider"]
    codes.append(subprocess.run([*command, *group.split()]).returncode)
print()
print((codes, sorted(os.listdir())))
"""


@cache
def pytest(*groups, settings=""):
    """(output, exit codes, files afterwards) of one or more test runs in one folder."""
    files = FILES | {"pytest.ini": f"[pytest]\naddopts = {settings}\n"}
    done = python(RUN, files=files, args=" THEN ".join(groups).split())
    if done.returncode:
        raise RuntimeError(done.stderr[-200:])
    codes, files = ast.literal_eval(done.stdout.strip().splitlines()[-1])
    return done.stdout + done.stderr, codes, files


def total(output):
    """The percentages in the TOTAL lines of the terminal reports."""
    lines = [line.split() for line in output.splitlines()]
    return [line[3] for line in lines if line[:1] == ["TOTAL"]]


ONE = "--cov=app test_one.py"


@check("available-reports")
def available_reports():
    files_of = "--cov-report html --cov-report xml --cov-report lcov"
    output, codes, files = pytest(
        f"{ONE} --cov-report term-missing {files_of} --cov-report annotate:notes",
    )
    listed = {"htmlcov", "coverage.xml", "coverage.lcov", "notes"}
    # JSON is the one other report that coverage.py can write.
    _, other, _ = pytest(f"{ONE} --cov-report json")
    usage_error = 4
    return (
        codes == [0]
        and total(output) == ["75%"]
        and listed <= set(files)
        and total(pytest(ONE)[0]) == ["75%"]
        and other == [usage_error]
    )


@instead("available-reports")
def json_report():
    _, codes, files = pytest(f"{ONE} --cov-report json")
    return codes == [0] and "coverage.json" in files


@check("empty-report")
def empty_report():
    silent, codes, files = pytest(f"{ONE} --cov-report=")
    return (
        codes == [0]
        and ".coverage" in files
        and "1 passed" in silent
        and total(silent) == []
        and total(pytest(ONE)[0]) == ["75%"]
    )


@check("fail-under")
def fail_under():
    _, codes, _ = pytest(
        f"{ONE} --cov-fail-under=80 --cov-report=",
        f"{ONE} --cov-fail-under=70 --cov-report=",
    )
    return codes == [1, 0]


@check("xdist-load")
def xdist_load():
    # Each worker gets one of the two tests, and each test alone covers 75 %.
    output, codes, _ = pytest("--cov=app -n 2 --dist load test_one.py test_two.py")
    return (
        codes == [0] and total(output) == ["100%"] and total(pytest(ONE)[0]) == ["75%"]
    )


@check("data-file")
def data_file():
    output, codes, _ = pytest(
        "--cov=app test_one.py",
        "--cov=app test_two.py",
        "--cov=app --cov-append test_one.py",
    )
    return codes == [0, 0, 0] and total(output) == ["75%", "75%", "100%"]


@check("no-cov")
def no_cov():
    output, codes, files = pytest("test_one.py --no-cov", settings="--cov=app")
    return (
        codes == [0]
        and total(output) == []
        and ".coverage" not in files
        and total(pytest(ONE)[0]) == ["75%"]
    )
