import os
from pathlib import PureWindowsPath as P

from harness import check, instead, says
from platformdirs.macos import MacOS
from platformdirs.unix import Unix
from platformdirs.windows import Windows

HOME = P(os.path.expanduser("~"))
# The macOS class only joins paths, so it answers the same on every system.
MAC, MAC_1 = MacOS("SuperApp", "Acme"), MacOS("SuperApp", "Acme", version="1.0")


def same(path, *expected):
    """Compares folders, however the separators are written."""
    return P(path) == P(*expected)


def below(folder, prop, home=HOME):
    return same(getattr(MAC, prop), home, folder, "SuperApp") and same(
        getattr(MAC_1, prop), home, folder, "SuperApp", "1.0"
    )


@check("mac-user-config")
def mac_user_config():
    return below("Library/Preferences", "user_config_dir")


@instead("mac-user-config")
def mac_user_config_with_the_data():
    return below("Library/Application Support", "user_config_dir")


@check("mac-site-config")
def mac_site_config():
    return same(MAC.site_config_dir, "/Library/Preferences/SuperApp")


@instead("mac-site-config")
def mac_site_config_with_the_data():
    return same(MAC.site_config_dir, "/Library/Application Support/SuperApp")


@check("mac-user-data")
def mac_user_data():
    return below("Library/Application Support", "user_data_dir")


@check("mac-state-is-data")
def mac_state_is_data():
    return (
        MAC.user_state_dir == MAC.user_data_dir
        and MAC_1.user_state_dir == MAC_1.user_data_dir
        and MAC.user_state_dir != MAC.user_cache_dir
    )


@check("mac-user-cache")
def mac_user_cache():
    return below("Library/Caches", "user_cache_dir")


@check("version-isolation")
def version_isolation():
    first = Windows("SuperApp", "Acme", version="1.0")
    second = Windows("SuperApp", "Acme", version="2.0")
    names = ("user_data_dir", "user_config_dir", "user_cache_dir", "user_log_dir")
    return all(getattr(first, n) != getattr(second, n) for n in names) and same(
        first.user_data_dir, P(Windows("SuperApp", "Acme").user_data_dir), "1.0"
    )


@check("unix-config")
def unix_config():
    code = (
        "import os; from platformdirs.unix import Unix;"
        "path = Unix('SuperApp', version='1.0').user_config_dir;"
        "print(path.replace(os.path.expanduser('~'), '~').replace(os.sep, '/'))"
    )
    return (
        says(code) == "~/.config/SuperApp/1.0"
        and says(code, XDG_CONFIG_HOME="/elsewhere") == "/elsewhere/SuperApp/1.0"
        and Unix("SuperApp").user_config_dir != Unix("SuperApp").user_data_dir
    )
