import os
import subprocess
import sys
import time
from contextlib import contextmanager

import psutil
from harness import check


@contextmanager
def child():
    """Another Python, which waits until this block ends."""
    process = subprocess.Popen(
        [sys.executable, "-c", "print('up', flush=True); input()"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    process.stdout.readline()
    try:
        yield process
    finally:
        process.communicate(b"\n")


def listed(**kwargs):
    return {p.pid: p for p in psutil.process_iter(**kwargs)}


@check("created-once")
def created_once():
    """The same objects come back for processes that live on, new ones are added."""
    with child() as running:
        first, second = listed(), listed()
        both = set(first) & set(second)
        return (
            {running.pid, os.getpid()} <= both
            and len(both) > 5
            and first[running.pid] is second[running.pid]
            and first[os.getpid()] is second[os.getpid()]
        )


@check("cache-clear")
def cache_clear():
    before = listed()[os.getpid()]
    kept = listed()[os.getpid()]
    psutil.process_iter.cache_clear()
    after = listed()[os.getpid()]
    return kept is before and after is not before and after == before


@check("hash-identifies")
def hash_identifies():
    with child() as running:
        one, same = psutil.Process(running.pid), psutil.Process(running.pid)
        other = psutil.Process()
        together = hash(one) == hash(same) and len({one, same, other}) == 2
        # The same number with another creation time is another process.
        reused = psutil.Process(running.pid)
        reused._ident = (running.pid, one.create_time() + 60)
        reused._hash = None
        return together and hash(reused) != hash(one) and len({one, reused}) == 2


@check("creation-time")
def creation_time():
    before = time.time()
    with child() as running:
        started = psutil.Process(running.pid).create_time()
    # Clocks are read with different precision.
    return isinstance(started, float) and before - 1 <= started <= time.time() + 1


@check("sorted-by-pid")
def sorted_by_pid():
    pids = [p.pid for p in psutil.process_iter()]
    return len(pids) > 5 and pids == sorted(pids)


@check("info-attribute")
def info_attribute():
    names = ["pid", "name", "ppid"]
    me = listed(attrs=names)[os.getpid()]
    return me.info == psutil.Process().as_dict(attrs=names) and set(me.info) == set(
        names
    )


@check("own-pid-by-default")
def own_pid_by_default():
    return psutil.Process().pid == os.getpid() and psutil.Process() == psutil.Process(
        os.getpid()
    )


@check("unknown-pid")
def unknown_pid():
    unused = max(psutil.pids()) + 100_000
    try:
        psutil.Process(unused)
    except psutil.NoSuchProcess as error:
        return error.pid == unused
    return False
