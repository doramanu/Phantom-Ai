import json
import os
import subprocess
import sys
from functools import cache

import psutil
from harness import check, instead, python, says

# The whole test suite needs many minutes. This runs the documented module as it is,
# but lets the test runner run only a few of the tests that were found.
SOME = """
import json, runpy, sys, unittest

def tests_in(suite):
    for test in suite:
        yield from tests_in(test) if isinstance(test, unittest.TestSuite) else [test]

run = unittest.TextTestRunner.run

def run_some(self, suite):
    found = list(tests_in(suite))
    some = [t for t in found if ".TestSpecialMethods." in t.id()]
    done = run(self, unittest.TestSuite(some))
    facts = {"found": len(found), "ran": done.testsRun, "ok": done.wasSuccessful()}
    print(json.dumps(facts | {"pytest": sys.modules["pytest"].__name__}))
    return done

unittest.TextTestRunner.run = run_some
sys.argv = ["psutil.tests"]
runpy.run_module("psutil.tests", run_name="__main__", alter_sys=True)
"""


@cache
def result():
    """Runs in an empty folder, so only the installed package can be found."""
    done = python(SOME)
    lines = [x for x in done.stdout.splitlines() if x.startswith("{")]
    if not lines:
        raise RuntimeError(done.stderr.strip().splitlines()[-1])
    return json.loads(lines[-1])


def no_such_module():
    """The documented command. Where the module exists it is not started here,
    because it would run every test."""
    found = says("from importlib.util import find_spec as f; print(f('psutil.tests'))")
    if found != "None":
        return False
    done = python(
        "import subprocess, sys;"
        "sys.exit(subprocess.call([sys.executable, '-m', 'psutil.tests']))"
    )
    return done.returncode == 1 and done.stderr.strip().endswith(
        "No module named psutil.tests"
    )


@check("run-tests-module")
def run_tests_module():
    seen = result()
    return seen["found"] > 100 and seen["ran"] > 3 and seen["ok"]


@instead("run-tests-module")
def tests_module_is_gone():
    return no_such_module()


@check("tests-without-pytest")
def tests_without_pytest():
    """pytest is not in this environment, and there is no source code around."""
    without = says("from importlib.util import find_spec as f; print(f('pytest'))")
    seen = result()
    return without == "None" and seen["pytest"] == "fake_pytest" and seen["ran"] > 3


@instead("tests-without-pytest")
def installed_package_has_no_tests():
    return no_such_module()


@check("nic-stats")
def nic_stats():
    stats, names = psutil.net_if_stats(), set(psutil.net_if_addrs())
    return (
        len(stats) > 0
        and names & set(stats) != set()
        and all(isinstance(name, str) for name in stats)
        and all(
            isinstance(nic, tuple)
            and nic._fields[:4] == ("isup", "duplex", "speed", "mtu")
            and isinstance(nic.isup, bool)
            and isinstance(nic.mtu, int)
            for nic in stats.values()
        )
    )


@check("nic-duplex")
def nic_duplex():
    allowed = {
        psutil.NIC_DUPLEX_FULL,
        psutil.NIC_DUPLEX_HALF,
        psutil.NIC_DUPLEX_UNKNOWN,
    }
    seen = {nic.duplex for nic in psutil.net_if_stats().values()}
    return len(allowed) == 3 and bool(seen) and seen <= allowed


@check("nic-addresses")
def nic_addresses():
    found = psutil.net_if_addrs()
    fields = ("family", "address", "netmask", "broadcast", "ptp")
    addresses = [a for nic in found.values() for a in nic]
    return (
        all(isinstance(nic, list) for nic in found.values())
        and all(a._fields == fields for a in addresses)
        and "127.0.0.1" in [a.address for a in addresses]
    )


@check("traffic-per-nic")
def traffic_per_nic():
    total, each = psutil.net_io_counters(), psutil.net_io_counters(pernic=True)
    return (
        isinstance(each, dict)
        and set(each) <= set(psutil.net_if_stats())
        and len(each) > 0
        and all(nic._fields == total._fields for nic in each.values())
        and total._fields[:4]
        == ("bytes_sent", "bytes_recv", "packets_sent", "packets_recv")
    )


@check("command-line-as-list")
def command_line_as_list():
    command = [sys.executable, "-c", "input()", "one", "two words"]
    child = subprocess.Popen(command, stdin=subprocess.PIPE)
    try:
        seen = psutil.Process(child.pid).cmdline()
    finally:
        child.communicate(b"\n")
    return isinstance(seen, list) and seen[-4:] == command[-4:]


@check("executable-path")
def executable_path():
    path = psutil.Process().exe()
    return os.path.isabs(path) and os.path.basename(path).lower().startswith("python")
