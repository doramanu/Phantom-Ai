import os
from pathlib import Path

from harness import check, says

# Every question gets its own interpreter and folder: Windows answers are remembered
# by the package, and the home directory is set from outside.
HOME = "import os; os.environ['USERPROFILE'] = os.getcwd(); os.environ.pop('HOME', 0);"
NO_HOME = (
    "import os;"
    "[os.environ.pop(n, 0) for n in ('HOME', 'USERPROFILE', 'HOMEPATH', 'HOMEDRIVE')];"
)
LOCAL = (
    "import os;"
    "local = os.path.join(os.getcwd(), 'local');"
    "os.environ['WIN_PD_OVERRIDE_LOCAL_APPDATA'] = local;"
)


@check("creates-parents")
def creates_parents():
    code = LOCAL + (
        "from platformdirs import PlatformDirs as D;"
        "plain = D('App', 'Acme', version='1');"
        "seen = [os.path.isdir(plain.user_data_dir)];"
        "dirs = D('App', 'Acme', version='1', ensure_exists=True);"
        "seen.append(os.path.isdir(plain.user_data_dir));"
        "path = dirs.user_data_dir;"
        "seen.append(os.path.isdir(path));"
        "os.removedirs(path) if not os.listdir(path) else None;"
        "seen.append(os.path.isdir(path));"
        "dirs.user_data_dir;"
        "seen.append(os.path.isdir(path));"
        "print(seen, os.path.relpath(path, local))"
    )
    expected = [False, False, True, False, True]
    return says(code) == f"{expected} {os.path.join('Acme', 'App', '1')}"


@check("no-home-raises")
def no_home_raises():
    """Asked of the Linux and the macOS paths, which start with ~."""
    code = NO_HOME + (
        "from platformdirs.unix import Unix; from platformdirs.macos import MacOS\n"
        "for D in (Unix, MacOS):\n"
        "    for name in ('user_data_dir', 'user_cache_dir', 'user_log_dir'):\n"
        "        try: getattr(D('App', ensure_exists=True), name)\n"
        "        except RuntimeError: print('raised', end=' ')\n"
        "        else: print('fine', end=' ')\n"
        "print(os.listdir('.'))"
    )
    with_home = HOME + (
        "from platformdirs.unix import Unix;"
        "print(os.path.isdir(Unix('App', ensure_exists=True).user_data_dir))"
    )
    return says(code) == "raised " * 6 + "[]" and says(with_home) == "True"


@check("defaults-not-created")
def defaults_not_created():
    """In an empty home directory. The data directory shows that creating works."""
    code = HOME + (
        "from platformdirs.unix import Unix; from platformdirs.macos import MacOS\n"
        "names = 'documents downloads fonts bin applications'.split()\n"
        "found = []\n"
        "for D in (Unix, MacOS):\n"
        "    dirs = D('App', ensure_exists=True)\n"
        "    paths = [getattr(dirs, f'user_{n}_dir') for n in names]\n"
        "    assert all(os.path.normpath(p).startswith(os.getcwd()) for p in paths)\n"
        "    found += [os.path.exists(p) for p in paths]\n"
        "    found.append(os.path.isdir(dirs.user_data_dir))\n"
        "print(found)"
    )
    return says(code) == str(([False] * 5 + [True]) * 2)


@check("public-is-machine-wide")
def public_is_machine_wide():
    """The same folder, whoever the user is, and not inside the user's own folder."""
    show = "from platformdirs import user_publicshare_dir as f; print(f())"
    here, other = says(show), says(HOME + show)
    expected = Path(os.environ["SystemDrive"] + "\\", "Users", "Public")
    return Path(here) == Path(other) == expected


@check("user-directory-first")
def user_directory_first():
    code = LOCAL + (
        "from platformdirs import PlatformDirs as D;"
        "dirs = D('App', 'Acme');"
        "found = list(dirs.iter_config_paths());"
        "print(found == [dirs.user_config_path, dirs.site_config_path],"
        " dirs.user_config_path != dirs.site_config_path)"
    )
    return says(code) == "True True"


SHOW_CACHE = "from platformdirs import user_cache_dir as f; print(f('MyApp', 'Acme'))"


@check("override-variable")
def override_variable():
    value = r"X:\appdata"
    return (
        says(SHOW_CACHE, WIN_PD_OVERRIDE_LOCAL_APPDATA=value)
        == r"X:\appdata\Acme\MyApp\Cache"
    )


@check("override-incomplete")
def override_incomplete():
    normal = says(SHOW_CACHE)
    ignored = ("   ", r"\shared", "D:appdata", "appdata")
    return normal != says(SHOW_CACHE, WIN_PD_OVERRIDE_LOCAL_APPDATA="X:\\a") and all(
        says(SHOW_CACHE, WIN_PD_OVERRIDE_LOCAL_APPDATA=value) == normal
        for value in ignored
    )
