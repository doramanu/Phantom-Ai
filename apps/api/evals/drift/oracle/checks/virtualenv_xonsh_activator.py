import json
import os
import subprocess
import sys
import tempfile
from argparse import Namespace
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

from harness import check, clean_env, instead, write

PLAIN = ("--no-seed", "--no-periodic-update")  # nothing to download


@contextmanager
def folder():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        yield Path(tmp).resolve()


def run(args, cwd, **env):
    private = {
        k: v for k, v in clean_env().items() if not k.upper().startswith("VIRTUALENV")
    }
    private |= {
        "VIRTUALENV_OVERRIDE_APP_DATA": str(cwd / "app"),
        "VIRTUALENV_CONFIG_FILE": str(cwd / "none.ini"),
        **env,
    }
    done = subprocess.run(
        [sys.executable, *args],
        cwd=cwd,
        env=private,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if done.returncode:
        raise RuntimeError(done.stderr[-300:] or done.stdout[-300:])
    return done.stdout


def create(cwd, *options, **env):
    """The names of the files next to the Python of a new environment, and the output."""
    out = run(["-m", "virtualenv", *options, "box"], cwd, **env)
    return {p.name for p in scripts(cwd / "box").iterdir()}, out


def scripts(env):
    return env / ("Scripts" if os.name == "nt" else "bin")


def activators(system):
    from virtualenv.run.plugin.base import PluginLoader

    found = PluginLoader.entry_points_for("virtualenv.activate").values()
    return {c.__name__: c for c in found if c.supports(SimpleNamespace(os=system))}


ON_LINUX = {
    "BashActivator",
    "CShellActivator",
    "FishActivator",
    "NushellActivator",
    "PowerShellActivator",
    "PythonActivator",
}


@check("linux-activators")
def linux_activators():
    return set(activators("posix")) == ON_LINUX


@instead("linux-activators")
def one_more_activator():
    with folder() as tmp:
        names, out = create(tmp, *PLAIN)
    return (
        set(activators("posix")) == ON_LINUX | {"XonshActivator"}
        and "XonshActivator" in out
        and "activate.xsh" in names
    )


@check("shell-list")
def shell_list():
    # Every activator writes its script, also those that this system would leave out.
    from virtualenv import cli_run

    with folder() as tmp:
        creator = cli_run(
            [*PLAIN, "--app-data", str(tmp / "app"), str(tmp / "box")]
        ).creator
        for cls in (activators("posix") | activators("nt")).values():
            cls(Namespace(prompt=None)).generate(creator)
        names = {p.name for p in scripts(tmp / "box").iterdir()}
    return names >= {
        "activate",
        "activate.fish",
        "activate.csh",
        "activate.ps1",
        "activate.bat",
        "activate.nu",
        "activate_this.py",
    }


PLUGIN = {
    "site/extra_shell.py": (
        "from virtualenv.activation.activator import Activator\n"
        "class ExtraActivator(Activator):\n"
        "    def generate(self, creator):\n"
        "        (creator.bin_dir / 'activate.extra').write_text(str(creator.dest))\n"
        "        return []\n"
    ),
    "site/extra_shell-1.0.dist-info/METADATA": (
        "Metadata-Version: 2.1\nName: extra-shell\nVersion: 1.0\n"
    ),
    "site/extra_shell-1.0.dist-info/entry_points.txt": (
        "[virtualenv.activate]\nextra = extra_shell:ExtraActivator\n"
    ),
}


@check("plugin-available")
def plugin_available():
    with folder() as tmp:
        without, _ = create(tmp, *PLAIN)
        write(tmp, PLUGIN)
        extra, out = create(tmp, *PLAIN, "--clear", PYTHONPATH=str(tmp / "site"))
    return (
        "activate.extra" not in without
        and {"activate.extra", "activate"} <= extra
        and "ExtraActivator" in out
    )


@check("seed-defaults")
def seed_defaults():
    with folder() as tmp:
        create(tmp, "--no-periodic-update")
        site = [p for p in (tmp / "box").rglob("site-packages") if p.is_dir()][0]
        names = {p.name for p in site.iterdir() if p.is_dir() and "." not in p.name}
    return "pip" in names and not names & {"setuptools", "wheel"}


@check("several-activators")
def several_activators():
    with folder() as tmp:
        names, _ = create(tmp, *PLAIN, "--activators", "bash,nushell")
    return {n for n in names if n.startswith("activate")} == {"activate", "activate.nu"}


@check("activate-this")
def activate_this():
    with folder() as tmp:
        create(tmp, *PLAIN)
        site = [p for p in (tmp / "box").rglob("site-packages") if p.is_dir()][0]
        write(site, {"only_in_box.py": "word = 'inside'\n"})
        code = (
            "import importlib.util, json, os, runpy, sys\n"
            "before = importlib.util.find_spec('only_in_box') is None\n"
            "runpy.run_path(sys.argv[1])\n"
            "import only_in_box\n"
            "print(json.dumps([before, only_in_box.word, os.environ['VIRTUAL_ENV']]))"
        )
        out = run(["-c", code, str(scripts(tmp / "box") / "activate_this.py")], tmp)
        before, word, env = json.loads(out)
        return before and word == "inside" and Path(env).resolve() == tmp / "box"


@check("session-only-describes")
def session_only_describes():
    from virtualenv import session_via_cli

    with folder() as tmp:
        options = [*PLAIN, "--app-data", str(tmp / "app"), str(tmp / "box")]
        session = session_via_cli(options)
        return (
            Path(session.creator.dest).resolve() == tmp / "box"
            and len(session.activators) > 0
            and not (tmp / "box").exists()
        )


@check("ignore-file")
def ignore_file():
    with folder() as tmp:
        create(tmp, *PLAIN)
        ignored = (tmp / "box" / ".gitignore").exists()
        create(tmp, *PLAIN, "--clear", "--no-vcs-ignore")
        return ignored and not (tmp / "box" / ".gitignore").exists()
