"""The two statements about access control lists can only be tested on Windows."""

import ctypes
import re
import subprocess
import tempfile
from ctypes import wintypes
from pathlib import Path

from filelock import (
    FileLock,
    ReadWriteLock,
    SoftFileLock,
    SoftReadWriteLock,
    StrictSoftFileLock,
    WindowsFileLock,
)
from harness import check, instead

OWNER_AND_ACCESS_LIST = 0x1 | 0x4


def security(path):
    """The owner of a file and its access control entries, as (flags, who) pairs.
    The flag ID marks an entry that is inherited from the directory."""
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    descriptor, text = ctypes.c_void_p(), wintypes.LPWSTR()
    failed = advapi.GetNamedSecurityInfoW(
        str(path),
        1,
        OWNER_AND_ACCESS_LIST,
        None,
        None,
        None,
        None,
        ctypes.byref(descriptor),
    )
    if failed:
        raise ctypes.WinError(failed)
    if not advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW(
        descriptor, 1, OWNER_AND_ACCESS_LIST, ctypes.byref(text), None
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    owner = re.search(r"O:(.+?)D:", text.value)[1]
    entries = re.findall(r"\(([^)]*)\)", text.value)
    parts = [entry.split(";") for entry in entries]
    assert all(kind == "A" for kind, *_ in parts)  # nothing but "allow"
    return owner, [(flags, who) for _, flags, _, _, _, who in parts]


def folder_for_everyone():
    """A folder whose files everybody may read, unless a file says otherwise."""
    folder = tempfile.TemporaryDirectory()
    everyone = "*S-1-1-0:(OI)(CI)(R)"
    subprocess.run(
        ["icacls", folder.name, "/grant", everyone], check=True, capture_output=True
    )
    return folder


def files_of(lock, folder):
    """What security() says of each file that the held lock has made, and of the
    directory the file is in."""
    with lock:
        files = [p for p in Path(folder).rglob("*") if p.is_file()]
        assert files
        return [(security(p), security(p.parent)) for p in files]


def inherits(found):
    (_, entries), (_, of_directory) = found
    return {who for _, who in entries} == {who for _, who in of_directory} and all(
        "ID" in flags for flags, _ in entries
    )


def is_private(found):
    (owner, entries), _ = found
    return {who for _, who in entries} <= {owner, "OW", "SY", "BA"} and not any(
        "ID" in flags for flags, _ in entries
    )


def soft_files(**options):
    found = []
    for kind in (SoftFileLock, StrictSoftFileLock):
        with folder_for_everyone() as folder:
            found += files_of(kind(Path(folder, "work.lock"), **options), folder)
    return found


@check("soft-files-inherit-acl")
def soft_files_inherit_acl():
    found = soft_files() + soft_files(mode=0o644) + soft_files(mode=0o600)
    return all(inherits(each) for each in found)


@instead("soft-files-inherit-acl")
def owner_only_soft_files():
    with folder_for_everyone() as folder:
        marker = files_of(SoftFileLock(Path(folder, "a.lock"), mode=0o600), folder)
    return all(is_private(each) for each in marker)


@check("windows-owner-only")
def windows_owner_only():
    def made_with(**options):
        with folder_for_everyone() as folder:
            lock = WindowsFileLock(Path(folder, "work.lock"), **options)
            return files_of(lock, folder)

    # Without the mode, the file is open to everyone, like its directory.
    everyone = ("ID", "WD")
    return all(map(is_private, made_with(mode=0o600))) and all(
        everyone in entries for (_, entries), _ in made_with()
    )


FIRST = {"heartbeat_interval": 2, "stale_threshold": 9, "poll_interval": 0.5}
OTHER = {"heartbeat_interval": 3, "stale_threshold": 100, "poll_interval": 0.75}


def tuning(lock):
    return {name: getattr(lock, name) for name in FIRST}


@check("singleton-keeps-tuning")
def singleton_keeps_tuning():
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder, "data.lock")
        first = SoftReadWriteLock(path, **FIRST)
        for name, value in OTHER.items():
            if SoftReadWriteLock(path, **{name: value}) is not first:
                return False
        second = SoftReadWriteLock(path, **OTHER)
        return second is first and tuning(first) == FIRST


@instead("singleton-keeps-tuning")
def another_tuning_is_refused():
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder, "data.lock")
        first = SoftReadWriteLock(path, **FIRST)
        for name, value in OTHER.items():
            message = refused(ValueError, SoftReadWriteLock, path, **{name: value})
            if message is None or f"cannot be changed to {name}=" not in message:
                return False
        return SoftReadWriteLock(path, **FIRST) is first


def refused(error, make, *args, **options):
    """The message when the call raises exactly this error, None when it works."""
    try:
        make(*args, **options)
    except error as exc:
        return str(exc)
    return None


@check("singleton-timeout-differs")
def singleton_timeout_differs():
    for kind in (SoftReadWriteLock, ReadWriteLock):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "data.db")
            first = kind(path, timeout=5)
            try:
                if kind(path, timeout=5) is not first:
                    return False
                if refused(ValueError, kind, path, timeout=6) is None:
                    return False
                if refused(ValueError, kind, path, timeout=5, blocking=False) is None:
                    return False
            finally:
                first.close()
    return True


@check("get-lock-same")
def get_lock_same():
    with tempfile.TemporaryDirectory() as folder:
        path, tuned = Path(folder, "data.lock"), Path(folder, "tuned.lock")
        made, custom = SoftReadWriteLock(path), SoftReadWriteLock(tuned, **FIRST)
        return (
            SoftReadWriteLock.get_lock(path) is made
            and SoftReadWriteLock(path) is made
            and SoftReadWriteLock.get_lock(tuned) is custom
            and SoftReadWriteLock.get_lock(Path(folder, "new.lock")) is not made
        )


@check("stale-threshold-default")
def stale_threshold_default():
    with tempfile.TemporaryDirectory() as folder:

        def make(**options):
            return SoftReadWriteLock(
                Path(folder, "data.lock"), is_singleton=False, **options
            )

        return (
            (make().heartbeat_interval, make().stale_threshold) == (30, 90)
            and make(heartbeat_interval=4).stale_threshold == 12
            and make(heartbeat_interval=4, stale_threshold=4.5).stale_threshold == 4.5
            and refused(ValueError, make, heartbeat_interval=4, stale_threshold=4)
            is not None
        )


@check("filelock-singleton-frozen")
def filelock_singleton_frozen():
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder, "other.lock")
        first = FileLock(path, is_singleton=True, timeout=10)
        return (
            FileLock(path, is_singleton=True, timeout=10) is first
            and refused(ValueError, FileLock, path, is_singleton=True, timeout=5)
            is not None
            and first.timeout == 10
        )


@check("mode-checked")
def mode_checked():
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder, "work.lock")
        fine = [refused(Exception, FileLock, path, mode=m) for m in (0o600, 0o777)]
        types = [refused(TypeError, FileLock, path, mode=m) for m in ("600", 6.0)]
        values = [
            refused(ValueError, FileLock, path, mode=m) for m in (0o1000, 0o400, 0o200)
        ]
        return fine == [None, None] and None not in types + values
