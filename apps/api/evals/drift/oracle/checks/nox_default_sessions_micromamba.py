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


SIMPLE = """
import nox

@nox.session(python=False)
def zebra(session):
    print("RAN zebra")

@nox.session(python=False)
def ant(session):
    print("RAN ant")
"""

NAMES = ("none", "uv", "virtualenv", "conda", "mamba", "venv")


def accepted(name):
    """Whether the option takes this name. Listing the sessions needs no backend."""
    code, output = run(SIMPLE, "--force-venv-backend", name, "--list")
    if code == 0:
        return "* zebra" in output
    if "invalid choice" in output:
        return False
    raise RuntimeError(output[-150:])


@check("backend-names")
def backend_names():
    return all(map(accepted, NAMES)) and not any(
        map(accepted, ("micromamba", "something"))
    )


@instead("backend-names")
def one_more_backend():
    return all(map(accepted, (*NAMES, "micromamba"))) and not accepted("something")


@check("all-sessions-by-default")
def all_sessions_by_default():
    _, output = run(SIMPLE)
    _, chosen = run(SIMPLE, "-s", "ant")
    return ran(output) == ["zebra", "ant"] and ran(chosen) == ["ant"]


INSTALL = """
import nox

@nox.session(venv_backend="none")
def tests(session):
    session.install("something")
    print("RAN after install")
"""


@check("install-without-venv")
def install_without_venv():
    code, output = run(INSTALL)
    return code != 0 and ran(output) == [] and "is no longer allowed" in output


ENV = """
import nox

SHOW = "import os; print('RAN', os.environ.get('OUTER'), os.environ.get('SOME_ENV'))"

@nox.session(python=False)
def tests(session):
    session.run("python", "-c", SHOW)
    session.run("python", "-c", SHOW, env={"SOME_ENV": "Hello"})
"""


def with_python(noxfile, *args, **env):
    path = os.path.dirname(sys.executable) + os.pathsep + os.environ["PATH"]
    return run(noxfile, *args, PATH=path, **env)


@check("run-env")
def run_env():
    code, output = with_python(ENV, OUTER="outside")
    return code == 0 and ran(output) == ["outside None", "outside Hello"]


SILENT = """
import nox

@nox.session(python=False)
def tests(session):
    out = session.run("python", "-c", "print('from the ' + 'command')", silent=True)
    print("RAN", repr(out.strip()))
"""


@check("run-silent")
def run_silent():
    code, output = with_python(SILENT)
    return (
        code == 0
        and ran(output) == ["'from the command'"]
        and output.count("from the command") == 1
    )


CODES = """
import nox

@nox.session(python=False)
def accepted(session):
    session.run("python", "-c", "raise SystemExit(5)", success_codes=[0, 5])
    print("RAN accepted")

@nox.session(python=False)
def refused(session):
    session.run("python", "-c", "raise SystemExit(5)")
    print("RAN refused")
"""


@check("run-success-codes")
def run_success_codes():
    good, output = with_python(CODES, "-s", "accepted")
    bad, bad_output = with_python(CODES, "-s", "refused")
    return (
        good == 0 and ran(output) == ["accepted"] and bad != 0 and ran(bad_output) == []
    )


NOTIFY = """
import nox

@nox.session(python=False)
def test(session):
    session.notify("coverage")
    session.notify("coverage")
    print("RAN test")

@nox.session(python=False)
def lint(session):
    print("RAN lint")

@nox.session(python=False)
def coverage(session):
    print("RAN coverage")
"""


@check("notify-once")
def notify_once():
    _, output = run(NOTIFY, "-s", "test", "lint")
    return ran(output) == ["test", "lint", "coverage"]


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
