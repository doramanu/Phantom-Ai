import io
import re
import sys
import zipfile
from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor

from harness import check, python

HERE = f"{sys.version_info.major}.{sys.version_info.minor}"
MISSING = "3.99"  # no such Python exists
RUN = "from tox.run import run; run()"
RUNS, POOL = {}, ThreadPoolExecutor(3)


def start(*args, files=None, code=RUN, pip=False, **env):
    """Starts tox in a new project folder, once for the same question."""
    env = {"NO_COLOR": "1", "FORCE_COLOR": "", "TTY_COMPATIBLE": "", "TERM": ""} | env
    env |= {"TOX_USER_CONFIG_FILE": "none.ini", "PYTHONUTF8": "1"}
    if not pip:  # without it the environments are made faster
        env["VIRTUALENV_NO_PIP"] = "1"
    key = (args, code, *sorted(files.items()), *sorted(env.items()))
    if key not in RUNS:
        RUNS[key] = POOL.submit(python, code, files=files, args=args, **env)
    return RUNS[key]


def tox(*args, **kwargs):
    """(exit code, output)"""
    done = start(*args, **kwargs).result()
    return done.returncode, done.stdout + done.stderr


def outcomes(output):
    """[("3.12", "OK"), ("3.99", "SKIP")], in the order of the report at the end."""
    return re.findall(r"^\s+(\S+): (OK|SKIP|FAIL)\b", output, re.MULTILINE)


def said(output):
    """What the commands printed with say(), in this order."""
    return re.findall(r"^said (\S+)\s*$", output, re.MULTILINE)


def say(word):
    return f"python -c \"print('said', '{word}')\""


def missing(setting):
    return {
        "tox.ini": (
            f"[tox]\nno_package = true\nenv_list = {HERE}, {MISSING}\n"
            f"skip_missing_interpreters = {setting}\n"
            f"[testenv]\ncommands = {say('hello')}\n"
        )
    }


@check("setting-true")
def setting_true():
    code, output = tox("run", files=missing("true"))
    other_code, _ = tox("run", files=missing("false"))
    return (
        code == 0
        and outcomes(output) == [(HERE, "OK"), (MISSING, "SKIP")]
        and other_code != 0
    )


def ordered(depends):
    return {
        "tox.ini": (
            "[tox]\nno_package = true\nenv_list = report, unit, lint\n"
            f"[testenv]\ncommands = {say('{env_name}')}\n"
            f"[testenv:report]\ndepends = {depends}\n"
        )
    }


@check("depends-order")
def depends_order():
    """Without the setting the environments run in the order of the list."""
    _, plain = tox("run", files=ordered(""))
    code, output = tox("run", files=ordered("unit, lint"))
    return (
        said(plain) == ["report", "unit", "lint"]
        and code == 0
        and said(output) == ["unit", "lint", "report"]
    )


@check("depends-not-added")
def depends_not_added():
    code, output = tox("run", "-e", "report", files=ordered("unit, lint"))
    return code == 0 and said(output) == ["report"]


CONFIG = {"tox.ini": "[tox]\nno_package = true\n[testenv]\npass_env = MINE_*\n"}
SCREEN = "import sys; sys.stdout.isatty = lambda: True; " + RUN


def colored(*args, **env):
    """Does tox color what it writes to a screen?"""
    args = ("config", "-e", "py", "-k", "pass_env", *args)
    code, output = tox(*args, files=CONFIG, code=SCREEN, **{"NO_COLOR": ""} | env)
    if code or "MINE_" not in output:
        raise RuntimeError(output[-300:])
    return "\x1b[" in output


@check("colors-off")
def colors_off():
    return (
        colored()
        and not colored(TERM="dumb")
        and not colored(NO_COLOR="1")
        and not colored("--colored", "no")
    )


def wheel(name):
    """A tiny package, so that nothing has to come from the internet."""
    info = f"{name}-1.0.dist-info"
    files = {
        f"{name}.py": "",
        f"{info}/METADATA": f"Metadata-Version: 2.1\nName: {name}\nVersion: 1.0\n",
        f"{info}/WHEEL": "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
    }
    files[f"{info}/RECORD"] = "".join(f"{n},,\n" for n in [*files, f"{info}/RECORD"])
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w") as archive:
        for path, text in files.items():
            archive.writestr(path, text)
    return b64encode(packed.getvalue()).decode()


BACKEND = f'''
import base64, pathlib
HELPER, PROJECT = "{wheel("helper")}", "{wheel("project")}"

def build_wheel(wheel_directory, config_settings=None, metadata_directory=None):
    name = "project-1.0-py3-none-any.whl"
    pathlib.Path(wheel_directory, name).write_bytes(base64.b64decode(PROJECT))
    return name
'''
UNPACK = (
    "import backend, base64, pathlib;"
    "data = base64.b64decode(backend.HELPER);"
    "pathlib.Path('helper-1.0-py3-none-any.whl').write_bytes(data);"
)


def with_extras(names):
    return {
        "backend.py": BACKEND,
        "pyproject.toml": (
            '[project]\nname = "project"\nversion = "1.0"\n'
            '[project.optional-dependencies]\ntesting = ["helper"]\nother = []\n'
            '[build-system]\nrequires = []\nbuild-backend = "backend"\n'
            'backend-path = ["."]\n'
        ),
        "tox.ini": (
            "[tox]\nenv_list = unit\n[testenv]\npackage = wheel\n"
            f'extras = {names}\ncommands = python -c "import project; '
            "from importlib.util import find_spec; "
            "print('said', find_spec('helper') is not None)\"\n"
        ),
    }


OFFLINE = {"PIP_NO_INDEX": "1", "PIP_FIND_LINKS": ".", "PIP_NO_CACHE_DIR": "1"}
OFFLINE |= {"code": UNPACK + RUN, "pip": True}


@check("extras-installed")
def extras_installed():
    code, output = tox("run", files=with_extras("testing"), **OFFLINE)
    _, without = tox("run", files=with_extras("other"), **OFFLINE)
    return code == 0 and said(output) == ["True"] and said(without) == ["False"]


@check("config-one-key")
def config_one_key():
    code, output = tox("config", "-e", "py", "-k", "pass_env", files=CONFIG)
    keys = re.findall(r"^(\w+) =", output, re.MULTILINE)
    return (
        code == 0
        and keys == ["pass_env"]
        and "[testenv:py]" in output
        and re.search(r"^\s+MINE_\*$", output, re.MULTILINE) is not None
    )


PASSED = {
    "tox.ini": (
        "[tox]\nno_package = true\nenv_list = lint\n[testenv]\npass_env = MINE_*\n"
        "commands = python -c \"import os; print('said', "
        "'+'.join(k for k in ('MINE_A', 'MINE_B', 'YOURS') if k in os.environ))\"\n"
    )
}
SET = {"MINE_A": "1", "MINE_B": "1", "YOURS": "1"}


@check("pass-env-wildcards")
def pass_env_wildcards():
    code, output = tox("run", files=PASSED, **SET)
    return code == 0 and said(output) == ["MINE_A+MINE_B"]


FAIL = 'python -c "raise SystemExit(3)"'
STOPS = {
    "tox.ini": (
        "[tox]\nno_package = true\nenv_list = strict, relaxed\n"
        f"[testenv:strict]\ncommands =\n  {say('one')}\n  {FAIL}\n  {say('two')}\n"
        f"[testenv:relaxed]\ncommands =\n  - {FAIL}\n  {say('three')}\n"
    )
}


@check("dash-ignores-exit-code")
def dash_ignores_exit_code():
    code, output = tox("run", files=STOPS)
    return (
        code != 0
        and said(output) == ["one", "three"]
        and outcomes(output) == [("strict", "FAIL"), ("relaxed", "OK")]
    )


# The slow runs start together, so that the checks only have to wait for them.
start("run", files=with_extras("testing"), **OFFLINE)
start("run", files=with_extras("other"), **OFFLINE)
start("run", files=missing("true"))
start("run", files=missing("false"))
start("run", files=ordered(""))
start("run", files=ordered("unit, lint"))
start("run", "-e", "report", files=ordered("unit, lint"))
start("run", files=PASSED, **SET)
start("run", files=STOPS)
