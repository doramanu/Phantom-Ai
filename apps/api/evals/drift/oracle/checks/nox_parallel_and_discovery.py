import os
import re
import subprocess
import sys
import tempfile

from harness import check, clean_env, instead, write


def run(noxfile, *args, script=False, files=None, **extra):
    """Runs Nox on a Noxfile in an empty folder. Returns (exit code, all output)."""
    env = {
        k: v
        for k, v in clean_env().items()
        if not k.upper().startswith("NOX")
        and k.upper() not in ("CI", "FORCE_COLOR", "NO_COLOR", "PYTHONPATH")
    }
    env |= {"PYTHONIOENCODING": "utf-8", "PIP_NO_INDEX": "1"} | extra
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        write(folder, {"noxfile.py": noxfile} | (files or {}))
        env = {k: v.replace("{folder}", folder) for k, v in env.items()}
        start = ["noxfile.py"] if script else ["-m", "nox"]
        done = subprocess.run(
            [sys.executable, *start, *args],
            cwd=folder,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
    return done.returncode, done.stdout


def ran(output):
    """What the sessions printed, in order."""
    return re.findall(r"^RAN (.*?)\s*$", output, re.M)


# A stand-in for the Python launcher: it notes how it was called and then runs
# a real Python, as py.exe does.
LAUNCHER = f"""@echo off
echo called %1>>"%~dp0calls.txt"
shift
"{getattr(sys, "_base_executable", sys.executable)}" -c "import sys; print(sys.executable)"
"""

TWELVE = """
import os
import nox

@nox.session(python="3.12")
def tests(session):
    session.run("python", "-c", "import sys; print('RAN %d.%d' % sys.version_info[:2])")
    calls = os.path.join("bin", "calls.txt")
    print(open(calls).read() if os.path.exists(calls) else "launcher not used")
"""


def session_on_312():
    """No Python on the PATH, only the launcher."""
    windows = os.environ["SYSTEMROOT"]
    return run(
        TWELVE,
        "--download-python",
        "never",
        files={"bin/py.bat": LAUNCHER},
        PATH=os.pathsep.join(["{folder}\\bin", f"{windows}\\System32", windows]),
    )


@check("windows-launcher")
def windows_launcher():
    code, output = session_on_312()
    return code == 0 and ran(output) == ["3.12"] and "called -3.12" in output


@instead("windows-launcher")
def found_without_launcher():
    code, output = session_on_312()
    return code == 0 and ran(output) == ["3.12"] and "launcher not used" in output


SCRIPT = """
# /// script
# dependencies = [DEPENDENCY]
# requires-python = "PYTHON"
# ///
import nox

@nox.session(python=False)
def tests(session):
    print("RAN tests")

if __name__ == "__main__":
    nox.main()
"""


def script(python=">=3.8", dependency='"nox"', *args, **env):
    text = SCRIPT.replace("PYTHON", python).replace("DEPENDENCY", dependency)
    return run(text, *args, script=True, **env)


def needs_python_99():
    return script(">=3.99", '"nox"', "--script-venv-backend", "none")


@check("script-requires-python")
def script_requires_python():
    code, output = needs_python_99()
    return code == 0 and ran(output) == ["tests"]


@instead("script-requires-python")
def requires_python_is_read():
    code, output = needs_python_99()
    fine, fine_output = script(">=3.8", '"nox"', "--script-venv-backend", "none")
    return (
        code != 0
        and ran(output) == []
        and re.search(r'does not\s+satisfy "requires-python"', output) is not None
        and fine == 0
        and ran(fine_output) == ["tests"]
    )


@check("script-mode-none")
def script_mode_none():
    missing = '"nox", "a-package-that-is-not-installed"'
    backend = ("--script-venv-backend", "virtualenv")
    default, default_output = script(">=3.8", missing, *backend)
    option, option_output = script(">=3.8", missing, *backend, "--script-mode", "none")
    variable, variable_output = script(
        ">=3.8", missing, *backend, NOX_SCRIPT_MODE="none"
    )
    return (
        default != 0
        and ran(default_output) == []
        and option == variable == 0
        and ran(option_output) == ran(variable_output) == ["tests"]
    )


@check("python-versions")
def python_versions():
    import nox.project

    project = {
        "project": {
            "requires-python": ">=3.10",
            "classifiers": [
                "Programming Language :: Python :: 3 :: Only",
                "Programming Language :: Python :: 3.8",
                "Programming Language :: Python :: 3.9",
            ],
        }
    }
    return nox.project.python_versions(project) == [
        "3.8",
        "3.9",
    ] and nox.project.python_versions(project, max_version="3.13") == [
        "3.10",
        "3.11",
        "3.12",
        "3.13",
    ]


STOP = """
import nox

nox.options.stop_on_first_error = True

@nox.session(python=False)
def first(session):
    print("RAN first")
    session.error("no")

@nox.session(python=False)
def second(session):
    print("RAN second")
"""


@check("no-stop-on-first-error")
def no_stop_on_first_error():
    _, output = run(STOP)
    _, overridden = run(STOP, "--no-stop-on-first-error")
    return ran(output) == ["first"] and ran(overridden) == ["first", "second"]


STACKED = """
import nox

@nox.session(python=False)
@nox.parametrize('django', ['1.9', '2.0'])
@nox.parametrize('database', ['postgres', 'mysql'])
def tests(session, django, database):
    print("RAN", database, django)
"""


@check("stacked-parametrize")
def stacked_parametrize():
    _, listed = run(STACKED, "--list")
    _, output = run(STACKED)
    return re.findall(r"^\* (.*?)\s*$", listed, re.M) == [
        "tests(database='postgres', django='1.9')",
        "tests(database='mysql', django='1.9')",
        "tests(database='postgres', django='2.0')",
        "tests(database='mysql', django='2.0')",
    ] and ran(output) == ["postgres 1.9", "mysql 1.9", "postgres 2.0", "mysql 2.0"]


DEFAULT = """
import nox

@nox.session(python=False)
def tests(session):
    print("RAN tests")

@nox.session(python=False, default=False)
def docs(session):
    print("RAN docs")
"""


@check("default-false")
def default_false():
    _, output = run(DEFAULT)
    _, chosen = run(DEFAULT, "-s", "docs")
    return ran(output) == ["tests"] and ran(chosen) == ["docs"]


USAGE = '''
import nox

@nox.session(python=False)
def tests(session):
    """Run the test suite.

    The test suite consists of all tests in tests/.
    """
'''


@check("usage-docstring")
def usage_docstring():
    _, listed = run(USAGE, "--list")
    _, usage = run(USAGE, "--usage", "tests")
    first, second = "Run the test suite.", "consists of all tests in tests/."
    return (
        re.search(r"^\* tests -> Run the test suite\.\s*$", listed, re.M) is not None
        and second not in listed
        and first in usage
        and second in usage
    )
