# ruff: noqa: B023  (each function is used inside its own turn of the loop)
import re
import socket
import tempfile
import threading
import time
from pathlib import Path

from filelock import (
    FileLock,
    ReadWriteLock,
    SoftFileLease,
    SoftFileLock,
    StrictSoftFileLock,
    Timeout,
)
from harness import check, instead

# A malformed marker is evicted after two seconds: this is clearly longer.
PATIENCE = 5


def folder():
    return tempfile.TemporaryDirectory(ignore_cleanup_errors=True)


def enters(path, timeout=PATIENCE):
    """How many seconds a SoftFileLock waited before it got the lock, or None."""
    lock, start = SoftFileLock(path), time.monotonic()
    try:
        lock.acquire(timeout=timeout)
    except Timeout:
        return None
    waited = time.monotonic() - start
    lock.release()
    return waited


def lease_of_another_computer(path):
    """Leaves the marker that SoftFileLease itself writes, with the name of another
    computer in it. Its holder is alive as far as anyone here can tell. (Windows does
    not let anybody delete a marker that a program on this computer keeps open.)"""
    lease = SoftFileLease(path, lease_duration=600)
    with lease:
        text = Path(path).read_text(encoding="utf-8")
        mine = lease.owner.hostname
    changed = text.replace(f"host={mine}\n", "host=another-computer\n")
    assert mine and changed != text
    Path(path).write_text(changed, encoding="utf-8", newline="\n")
    owner = SoftFileLease(path, lease_duration=600).owner
    assert (owner.mode, owner.hostname) == ("lease", "another-computer")
    return changed


@check("lease-marker-evicted")
def lease_marker_evicted():
    with folder() as tmp:
        path = Path(tmp, "work.lock")
        lease_of_another_computer(path)
        waited = enters(path)
        return waited is not None and waited > 1.5 and not path.exists()


@instead("lease-marker-evicted")
def soft_lock_waits_for_the_lease():
    with folder() as tmp:
        path = Path(tmp, "work.lock")
        marker = lease_of_another_computer(path)
        return enters(path) is None and path.read_text(encoding="utf-8") == marker


@check("malformed-two-seconds")
def malformed_two_seconds():
    with folder() as tmp:
        path = Path(tmp, "work.lock")
        path.write_text("this is not a record\n", encoding="utf-8")
        too_early = enters(path, timeout=1.2)
        waited = enters(path)
        return too_early is None and waited is not None and waited > 1.5


@check("parent-directories")
def parent_directories():
    for kind in (FileLock, SoftFileLock):
        with folder() as tmp:
            path = Path(tmp, "not", "there", "yet", "work.lock")
            with kind(path):
                if not path.is_file():
                    return False
    return True


def in_thread(call):
    """Runs call() in another thread. Gives the error it raised, or None."""
    errors = []

    def run():
        try:
            call()
        except Exception as exc:
            errors.append(exc)

    thread = threading.Thread(target=run)
    thread.start()
    thread.join()
    return errors[0] if errors else None


@check("force-from-any-thread")
def force_from_any_thread():
    with folder() as tmp:
        path = Path(tmp, "data.db")

        def is_free():
            other = ReadWriteLock(path, is_singleton=False)
            try:
                other.acquire_write(timeout=0.2)
            except Timeout:
                return False
            finally:
                other.close()
            return True

        for drop in (lambda: lock.release(force=True), lambda: lock.close()):
            lock = ReadWriteLock(path, is_singleton=False)
            lock.acquire_write()
            plain = in_thread(lock.release)
            if not isinstance(plain, RuntimeError) or is_free():
                return False
            if in_thread(drop) is not None or not is_free():
                return False
            lock.close()
    return True


@check("empty-marker-stays")
def empty_marker_stays():
    with folder() as tmp:
        path = Path(tmp, "work.lock")
        path.touch()
        kept = enters(path) is None and path.exists()
        SoftFileLock(path).break_lock()
        return kept and not path.exists() and enters(path, timeout=1) is not None


@check("strict-sentinel-respected")
def strict_sentinel_respected():
    with folder() as tmp:
        path = Path(tmp, "work.lock")
        with StrictSoftFileLock(path):
            sentinel = path.read_bytes()
        # Nobody keeps the file open any more: only its content protects it.
        return enters(path) is None and path.read_bytes() == sentinel != b""


@check("owner-none")
def owner_none():
    with folder() as tmp:
        path = Path(tmp, "work.lock")
        lease = SoftFileLease(path, lease_duration=30)
        missing = lease.owner
        path.write_text("this is not a record\n", encoding="utf-8")
        malformed = lease.owner
        path.unlink()
        with SoftFileLock(path):
            protocol_1 = lease.owner
            assert re.match(r"\d+\n", path.read_text(encoding="utf-8"))
        with lease:
            known = lease.owner
        return (missing, malformed, protocol_1) == (None, None, None) and (
            known.mode == "lease" and known.hostname == socket.gethostname()
        )


@check("rw-singleton-default")
def rw_singleton_default():
    with folder() as tmp:
        path, plain = Path(tmp, "data.db"), Path(tmp, "work.lock")
        first, apart = ReadWriteLock(path), ReadWriteLock(path, is_singleton=False)
        try:
            return (
                ReadWriteLock(path) is first
                and apart is not first
                and FileLock(plain) is not FileLock(plain)
            )
        finally:
            first.close()
            apart.close()
