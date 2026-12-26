import os
import re
import subprocess
import sys
import tempfile
import zipfile
from contextlib import contextmanager
from pathlib import Path

from harness import check, clean_env, python, write


def wheel(folder, name, version, *requires, extras=()):
    """A tiny package, so that nothing is fetched from the internet."""
    info = f"{name}-{version}.dist-info"
    meta = [f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}"]
    meta += [f"Provides-Extra: {extra}" for extra in extras]
    meta += [f"Requires-Dist: {need}" for need in requires]
    path = Path(folder) / f"{name}-{version}-py3-none-any.whl"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(f"{name}.py", "")
        z.writestr(f"{info}/METADATA", "\n".join(meta) + "\n")
        z.writestr(
            f"{info}/WHEEL",
            "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
        )
        z.writestr(f"{info}/RECORD", "")


class Project:
    """A folder with input files and a folder of wheels to choose from."""

    def __init__(self, folder):
        self.folder = Path(folder)
        self.wheels = self.folder / "wheels"
        self.wheels.mkdir()
        wheel(self.wheels, "apple", "1.0")
        wheel(self.wheels, "apple", "2.0")
        wheel(self.wheels, "apple", "3.0")
        wheel(self.wheels, "cherry", "1.0")
        wheel(self.wheels, "cherry", "2.0")
        wheel(self.wheels, "pie", "1.0", "apple<3")
        wheel(self.wheels, "tart", "1.0", "cherry>=2")

    def write(self, files):
        write(self.folder, files)

    def read(self, name="requirements.txt"):
        return (self.folder / name).read_text(encoding="utf-8")

    def run(self, tool, *args, stdin=None, **env):
        own = {
            "PIP_TOOLS_CACHE_DIR": self.folder / "cache",
            "PIP_CACHE_DIR": self.folder / "cache",
            "PIP_CONFIG_FILE": os.devnull,
            "PYTHONUTF8": "1",
        }
        return subprocess.run(
            [sys.executable, "-m", "piptools", tool, *args],
            cwd=self.folder,
            env=clean_env(**own, **env),
            input=stdin,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=100,
        )

    def compile(self, *args, local=True, **kwargs):
        """Runs pip-compile on the local wheels. Raises when it fails."""
        source = ("--no-index", "--find-links", str(self.wheels)) if local else ()
        done = self.run("compile", *source, *args, **kwargs)
        if done.returncode:
            raise RuntimeError(done.stderr.strip().splitlines()[-1])
        return done


@contextmanager
def project(files):
    """A project with these files."""
    with tempfile.TemporaryDirectory() as folder:
        made = Project(os.path.realpath(folder))
        made.write(files)
        yield made


def pins(text):
    return dict(re.findall(r"^([a-z]+)==([\w.]+)", text, re.M))


APPLE = {"requirements.in": "apple\n"}


@check("pip-args")
def forwarded():
    with project(APPLE) as p:
        source = f"--no-index --find-links '{p.wheels.as_posix()}'"
        for more in ("", " --retries 10 --timeout 30 --prefer-binary"):
            (p.folder / "requirements.txt").unlink(missing_ok=True)
            p.compile("requirements.in", "--pip-args", source + more, local=False)
            if pins(p.read()) != {"apple": "3.0"}:
                return False
        unknown = p.run("compile", "requirements.in", "--pip-args", "--no-such-flag")
    return unknown.returncode != 0 and "--no-such-flag" in unknown.stderr


FLAGS = """
import click
from piptools.scripts import compile, sync
for tool, command in (("compile", compile.cli), ("sync", sync.cli)):
    for option in command.params:
        name = option.opts[-1].lstrip("-")
        if not isinstance(option, click.Option) or name in OWN:
            continue
        if option.is_flag:
            value = "false"
        elif option.count:
            value = "0"
        elif option.multiple:
            value = "[]"
        elif isinstance(option.type, click.Choice):
            value = repr(option.type.choices[0])
        elif name == "max-rounds":
            value = "7"
        else:
            continue
        print(tool, name, value)
"""
# These four are about the call itself: the last two choose the configuration file.
OWN = ["help", "version", "config", "no-config"]


@check("config-all-flags")
def every_flag():
    listed = python(f"OWN = {OWN}\n{FLAGS}").stdout.split("\n")
    flags = {"compile": [], "sync": []}
    for line in filter(None, listed):
        tool, name, value = line.split(" ", 2)
        flags[tool].append(f"{name} = {value}")

    def accepted(tool, lines):
        # "resolver" gets its first choice, the legacy one.
        config = "\n".join([f"[tool.pip-tools.{tool}]", *lines])
        files = {".pip-tools.toml": config, "requirements.txt": ""}
        with project(files | {"requirements.in": "\n"}) as p:
            end = ["requirements.in"] if tool == "compile" else ["--dry-run"]
            done = p.run(tool, *end)
        return done.returncode in (0, 1) and "No such config key" not in done.stderr

    def visible(line, args=()):
        with project(APPLE | {".pip-tools.toml": f"[tool.pip-tools]\n{line}\n"}) as p:
            p.compile(*args, "requirements.in", "--output-file", "out.txt")
            path = p.folder / "out.txt"
            return p.read("out.txt") if path.exists() else None

    return (
        len(flags["compile"]) > 25
        and len(flags["sync"]) > 8
        and accepted("compile", flags["compile"])
        and accepted("sync", flags["sync"])
        and not accepted("compile", ["no-such-flag = true"])
        and "autogenerated" not in visible("header = false")
        and "--hash=" in visible("generate-hashes = true")
        and visible("dry-run = true") is None
    )


@check("config-local-first")
def command_section_wins():
    config = """[tool.pip-tools]
generate-hashes = true
dry-run = true
[tool.pip-tools.compile]
dry-run = false
"""
    with project(APPLE | {".pip-tools.toml": config}) as p:
        p.compile("requirements.in")
        text = p.read()
    with project(
        APPLE | {".pip-tools.toml": config.partition("[tool.pip-tools.c")[0]}
    ) as p:
        p.compile("requirements.in")
        dry = not (p.folder / "requirements.txt").exists()
    return "--hash=sha256:" in text and dry


@check("sync-default-file")
def sync_reads_requirements():
    files = {"requirements.txt": "apple==1.0\n", "other.txt": "cherry==1.0\n"}
    with project(files) as p:
        default = p.run("sync", "--dry-run").stdout
        named = p.run("sync", "--dry-run", "requirements.txt").stdout
        other = p.run("sync", "--dry-run", "other.txt").stdout
    return (
        "apple==1.0" in default
        and "cherry" not in default
        and default == named
        and "cherry==1.0" in other
    )


@check("discarded-pin-warning")
def conflicting_pin():
    files = {"requirements.in": "tart\napple\n"}
    old = {"requirements.txt": "cherry==1.0\napple==1.0\n"}
    with project(files | old) as p:
        done = p.compile("requirements.in")
        found = pins(p.read())
    return (
        found["cherry"] == "2.0"
        and re.search(r"Discarding cherry==1\.0 .*to proceed", done.stderr) is not None
    )


BOTH = {
    "requirements.in": "apple\ncherry\n",
    "requirements.txt": "apple==1.0\ncherry==1.0\n",
}


@check("upgrade-one-package")
def only_one():
    with project(BOTH) as p:
        p.compile("--upgrade-package", "apple", "requirements.in")
        latest = pins(p.read())
    with project(BOTH) as p:
        p.compile("-P", "apple==2.0", "requirements.in")
        specific = pins(p.read())
    return latest == {"apple": "3.0", "cherry": "1.0"} and specific == {
        "apple": "2.0",
        "cherry": "1.0",
    }


@check("upgrade-with-limit")
def all_but_limited():
    with project(BOTH) as p:
        p.compile("--upgrade", "--upgrade-package", "apple<3.0", "requirements.in")
        return pins(p.read()) == {"apple": "2.0", "cherry": "2.0"}


@check("standard-output")
def to_standard_output():
    with project(APPLE) as p:
        done = p.compile("--output-file=-", "requirements.in")
        return (
            pins(done.stdout) == {"apple": "3.0"}
            and not (p.folder / "requirements.txt").exists()
        )
