import os
import re
import subprocess
import sys
import tempfile
import zipfile
from contextlib import contextmanager
from pathlib import Path

from harness import check, clean_env, write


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


@check("config-next-to-input")
def config_in_the_input_folder():
    config = {"sub/.pip-tools.toml": "[tool.pip-tools]\nannotate = false\n"}
    source = {"sub/requirements.in": "apple\n"}
    texts = []
    for files in (source, source | config):
        with project(files) as p:
            p.compile("sub/requirements.in")
            texts.append(p.read("sub/requirements.txt"))
    return "# via" in texts[0] and "# via" not in texts[1] and "apple==3.0" in texts[1]


@check("config-file-order")
def own_file_first():
    def style(name):
        return {name: f'[tool.pip-tools]\nannotation-style = "{styles[name]}"\n'}

    styles = {".pip-tools.toml": "line", "pyproject.toml": "split"}
    both = style(".pip-tools.toml") | style("pyproject.toml")
    only = {"pyproject.toml": "[tool.pip-tools]\nannotate = false\n"}
    with project(APPLE | both) as p:
        p.compile("requirements.in")
        first = re.search(r"^apple==3.0 +# via", p.read(), re.M)
    with project(APPLE | only) as p:
        p.compile("requirements.in")
        then = "# via" not in p.read()
    return bool(first) and then


@check("config-underscores")
def underscores_or_dashes():
    texts = []
    for key in ("generate_hashes", "generate-hashes"):
        with project(
            APPLE | {".pip-tools.toml": f"[tool.pip-tools]\n{key} = true\n"}
        ) as p:
            p.compile("requirements.in")
            texts.append(p.read())
    return all("--hash=sha256:" in text for text in texts)


@check("config-lists")
def lists_needed():
    def run(value):
        config = f"[tool.pip-tools]\nunsafe-package = {value}\n"
        with project(APPLE | {".pip-tools.toml": config}) as p:
            return p.run(
                "compile",
                "--no-index",
                "--find-links",
                str(p.wheels),
                "requirements.in",
            )

    listed, single = run('["cherry"]'), run('"cherry"')
    return (
        listed.returncode == 0
        and single.returncode != 0
        and "unsafe-package" in single.stderr.replace("_", "-")
        and "Traceback" not in single.stderr
    )


@check("custom-command")
def custom_command():
    with project(APPLE) as p:
        p.compile("requirements.in")
        usual = p.read()
        p.compile("requirements.in", CUSTOM_COMPILE_COMMAND="./wrapper")
        custom = p.read()
    return (
        re.search(r"^# +pip-compile .*requirements\.in$", usual, re.M) is not None
        and re.search(r"^# +\./wrapper$", custom, re.M) is not None
        and "pip-compile " not in custom.partition("command:")[2]
    )


@check("two-resolvers")
def both_resolvers():
    found = []
    for resolver in ("legacy", "backtracking"):
        with project({"requirements.in": "pie\ncherry\n"}) as p:
            p.compile(f"--resolver={resolver}", "requirements.in")
            found.append(pins(p.read()))
    return found == [{"apple": "2.0", "cherry": "2.0", "pie": "1.0"}] * 2


@check("existing-pins-kept")
def nothing_changes():
    with project(APPLE | {"requirements.txt": "apple==1.0\n"}) as p:
        p.compile("requirements.in")
        kept = pins(p.read())
        (p.folder / "requirements.txt").unlink()
        p.compile("requirements.in")
        return kept == {"apple": "1.0"} and pins(p.read()) == {"apple": "3.0"}


@check("layered-constraints")
def constrained_by_the_other_layer():
    files = {
        "requirements.in": "apple<2\n",
        "dev-requirements.in": "-c requirements.txt\npie\n",
    }
    with project(files) as p:
        p.compile("requirements.in")
        p.compile("dev-requirements.in")
        return pins(p.read()) == {"apple": "1.0"} and pins(
            p.read("dev-requirements.txt")
        ) == {"apple": "1.0", "pie": "1.0"}
