import re
import sys
from concurrent.futures import ThreadPoolExecutor

from harness import check, instead, python

HERE = f"{sys.version_info.major}.{sys.version_info.minor}"
MISSING = "3.99"  # no such Python exists
RUN = "from tox.run import run; run()"


RUNS, POOL = {}, ThreadPoolExecutor(3)


def start(*args, config="", **env):
    """Starts tox in a new project folder, once for the same question."""
    # No check needs pip in the environments, and without it they are made faster.
    env = {"TOX_USER_CONFIG_FILE": "none.ini", "VIRTUALENV_NO_PIP": "1"} | env
    env |= {"NO_COLOR": "1", "PYTHONUTF8": "1"}
    key = (args, config, tuple(sorted(env.items())))
    if key not in RUNS:
        files = {"tox.ini": config}
        RUNS[key] = POOL.submit(python, RUN, files=files, args=args, **env)
    return RUNS[key]


def tox(*args, **kwargs):
    """(exit code, output)"""
    done = start(*args, **kwargs).result()
    return done.returncode, done.stdout + done.stderr


def project(core="", env="", envs=f"{HERE}, {MISSING}"):
    return (
        f"[tox]\nno_package = true\nenv_list = {envs}\n{core}\n"
        f"[testenv]\ncommands = python -c \"print('ran', 'it')\"\n{env}\n"
    )


def outcomes(output):
    """{"3.12": "OK", "3.99": "SKIP"}, from the report at the end."""
    return dict(re.findall(r"^\s+(\S+): (OK|SKIP|FAIL)\b", output, re.MULTILINE))


def run(*args, **kwargs):
    code, output = tox("run", *args, **kwargs)
    return code == 0, outcomes(output)


SKIPPED = (True, {HERE: "OK", MISSING: "SKIP"})
FAILED = (False, {HERE: "OK", MISSING: "FAIL"})


@check("not-installed-skipped")
def not_installed_skipped():
    return run(config=project()) == SKIPPED


@instead("not-installed-skipped")
def not_installed_fails():
    return run(config=project()) == FAILED


@check("setting-true")
def setting_true():
    return run(config=project("skip_missing_interpreters = true")) == SKIPPED


@check("switch-overrides")
def switch_overrides():
    on = project("skip_missing_interpreters = true")
    off = project("skip_missing_interpreters = false")
    return (
        run("--skip-missing-interpreters", "false", config=on) == FAILED
        and run("--skip-missing-interpreters", "true", config=off) == SKIPPED
    )


def spec_of(env, **kwargs):
    code, output = tox("config", "-e", env, "-k", "virtualenv_spec", **kwargs)
    if code:
        raise RuntimeError(output[-300:])
    return re.search(r"^virtualenv_spec =(.*)$", output, re.MULTILINE)[1].strip()


@check("spec-only-when-configured")
def spec_only_when_configured():
    """Nobody configured a virtualenv here, so none may be chosen for any environment."""
    own = project(env="virtualenv_spec = virtualenv<20.22.0")
    return (
        spec_of("py38", config=own) == "virtualenv<20.22.0"
        and spec_of(HERE, config=project()) == ""
        and spec_of("py38", config=project()) == ""
        and spec_of("py36", config=project()) == ""
    )


@instead("spec-only-when-configured")
def older_one_chosen_by_itself():
    return (
        spec_of(HERE, config=project()) == ""
        and re.fullmatch(r"virtualenv<21\.\d+\.\d+", spec_of("py38", config=project()))
        and spec_of("py36", config=project()) == "virtualenv<20.22.0"
    )


@check("skip-env-variable")
def skip_env_variable():
    config = project(envs="lint, docs")
    everything = run(config=config)
    filtered = run(config=config, TOX_SKIP_ENV="docs.*")
    return everything == (True, {"lint": "OK", "docs": "OK"}) and filtered == (
        True,
        {"lint": "OK"},
    )


VERSION = "import sys; print('uses', sys.version_info[:2], sys.base_prefix)"


def used(config):
    code, output = tox("run", config=config)
    return re.findall(r"^uses .*$", output, re.MULTILINE) if code == 0 else None


@check("first-found-wins")
def first_found_wins():
    def config(pythons):
        return (
            "[tox]\nno_package = true\nenv_list = lint\n"
            f"[testenv]\ndefault_base_python = {pythons}\n"
            f'commands = python -c "{VERSION}"\n'
        )

    found = used(config(f"{MISSING}, {HERE}"))
    code, output = tox("run", config=config(MISSING))
    alone = outcomes(output).get("lint")
    return (
        bool(found)
        and found[0].startswith(f"uses {sys.version_info[:2]}")
        and alone in ("SKIP", "FAIL")
    )


@check("same-python-as-tox")
def same_python_as_tox():
    config = (
        "[tox]\nno_package = true\nenv_list = lint\n"
        f'[testenv]\ncommands = python -c "{VERSION}"\n'
    )
    return used(config) == [f"uses {sys.version_info[:2]} {sys.base_prefix}"]


@check("other-platform-skipped")
def other_platform_skipped():
    """The skipped environment does not even start its command."""
    config = (
        "[tox]\nno_package = true\nenv_list = here, elsewhere\n"
        "[testenv]\ncommands = python -c \"print('ran', '{env_name}')\"\n"
        f"[testenv:here]\nplatform = {sys.platform}\n"
        "[testenv:elsewhere]\nplatform = amiga\n"
    )
    _, output = tox("run", config=config)
    return (
        outcomes(output) == {"here": "OK", "elsewhere": "SKIP"}
        and re.search(r"^ran here\s*$", output, re.MULTILINE) is not None
        and re.search(r"^ran elsewhere\s*$", output, re.MULTILINE) is None
    )


# The slow runs start together, so that the checks only have to wait for them.
start("run", config=project())
start("run", config=project("skip_missing_interpreters = true"))
for word, core in (("false", "true"), ("true", "false")):
    core = f"skip_missing_interpreters = {core}"
    start("run", "--skip-missing-interpreters", word, config=project(core))
start("run", config=project(envs="lint, docs"))
start("run", config=project(envs="lint, docs"), TOX_SKIP_ENV="docs.*")
