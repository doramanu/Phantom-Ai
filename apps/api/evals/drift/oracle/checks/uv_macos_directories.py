"""The change is about folders on macOS, so these run on a Mac (in CI)."""

import subprocess
import tempfile
from importlib.metadata import files, version
from pathlib import Path

from harness import check, clean_env, instead, skip, write

# The uv under test, not the one that started this script.
UV = next(str(f.locate()) for f in files("uv") if f.name in ("uv", "uv.exe"))
shown = subprocess.run([UV, "--version"], capture_output=True, text=True).stdout
assert shown.split()[1] == version("uv"), shown


def uv(home, *args, **env):
    done = subprocess.run(
        [UV, *args],
        cwd=home,
        env=clean_env(HOME=home, UV_PREVIEW="1", **env),
        capture_output=True,
        text=True,
        timeout=300,
    )
    if done.returncode:
        raise RuntimeError(done.stderr.strip()[-200:])
    return done.stdout.strip()


def cache_dir(files=None):
    """(home, what `uv cache dir` prints) for a fresh home folder."""
    with tempfile.TemporaryDirectory() as tmp:
        home = str(Path(tmp).resolve())
        write(home, files or {})
        return home, uv(home, "cache", "dir")


def cache_in(folder):
    home, shown = cache_dir()
    return shown == f"{home}/{folder}"


# Two guides make the same claim in different words.
check("cache-help")(lambda: cache_in("Library/Caches/uv"))
instead("cache-help")(lambda: cache_in(".cache/uv"))
check("cache-settings")(lambda: cache_in("Library/Caches/uv"))
instead("cache-settings")(lambda: cache_in(".cache/uv"))


@check("tools-dir")
def tools_dir():
    with tempfile.TemporaryDirectory() as tmp:
        home = str(Path(tmp).resolve())
        return uv(home, "tool", "dir") == f"{home}/.local/share/uv/tools"


@check("tools-bin")
def tools_follow_xdg():
    with tempfile.TemporaryDirectory() as tmp:
        home = str(Path(tmp).resolve())
        uv(home, "tool", "install", "pycowsay")
        return (Path(home) / ".local/bin/pycowsay").exists()


@check("user-config")
def user_config():
    _, shown = cache_dir({".config/uv/uv.toml": 'cache-dir = "/tmp/from-config"\n'})
    return shown == "/tmp/from-config"


@check("cache-dir-command")
def cache_dir_command():
    with tempfile.TemporaryDirectory() as tmp:
        return uv(tmp, "cache", "dir", UV_CACHE_DIR="/tmp/chosen") == "/tmp/chosen"


skip("thread-safe", "Safety under simultaneous use cannot be shown by one run")
skip("no-clean-running", "A race cannot be reproduced reliably")
