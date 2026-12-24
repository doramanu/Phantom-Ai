"""Runs inside the locked container: no network, no secrets, read-only disk.
Standard library only, and old Python versions must understand it.

/work/tests.json holds {test id: code}. Each piece of code defines old_behaviour()
and new_behaviour(). Every function runs in a process and an empty folder of its own,
so a crash or a changed setting cannot touch another test."""

import json
import os
import subprocess
import sys
import tempfile
import threading
import types
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

FUNCTIONS = ("old_behaviour", "new_behaviour")
TIMEOUT_S = 20
AT_ONCE = 4  # a few tests that hang must not use up all the time
MARK = "PHANTOM-RESULT "


@contextmanager
def serve(reply):
    """A web server for tests. reply(path) returns (status, headers, body bytes)."""

    class Handler(BaseHTTPRequestHandler):
        def answer(self):
            length = int(self.headers.get("Content-Length") or 0)
            self.rfile.read(length)
            status, headers, body = reply(self.path)
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        do_GET = do_HEAD = do_POST = do_PUT = do_DELETE = do_OPTIONS = answer

        def log_message(self, *args):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{httpd.server_address[1]}"
    finally:
        httpd.shutdown()
        httpd.server_close()


def run_one(tests_path, test_id, function):
    """In its own process: calls one function and prints what it returned."""
    with open(tests_path, encoding="utf-8") as file:
        code = json.load(file)[test_id]
    helpers = types.ModuleType("phantom")
    helpers.serve = serve
    sys.modules["phantom"] = helpers
    warnings.simplefilter("ignore")
    try:
        scope = {"__name__": "check"}
        exec(compile(code, "check.py", "exec"), scope)
        value = scope[function]()
        # Only a real True or False is an answer.
        result = {"value": value} if type(value) is bool else {"error": "no answer"}
    except BaseException as exc:
        result = {"error": f"{type(exc).__name__}: {exc}"[:300]}
    print("\n" + MARK + json.dumps(result), flush=True)
    os._exit(0)  # leftover threads must not keep the process alive


def outcome(tests_path, test_id, function):
    command = [sys.executable, os.path.abspath(__file__), tests_path, test_id, function]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        try:
            done = subprocess.run(
                command, cwd=folder, capture_output=True, timeout=TIMEOUT_S
            )
            printed, problem = done.stdout, "stopped without an answer"
        except subprocess.TimeoutExpired as exc:
            # A program that the test left running keeps it open after the answer.
            printed, problem = exc.stdout or b"", "took too long"
    for line in reversed(printed.decode("utf-8", "replace").splitlines()):
        if line.startswith(MARK):
            return json.loads(line[len(MARK) :])
    return {"error": problem}


def main(tests_path):
    with open(tests_path, encoding="utf-8") as file:
        ids = list(json.load(file))
    with ThreadPoolExecutor(AT_ONCE) as pool:
        running = {
            i: {f: pool.submit(outcome, tests_path, i, f) for f in FUNCTIONS}
            for i in ids
        }
    results = {i: {f: r.result() for f, r in fs.items()} for i, fs in running.items()}
    print(MARK + json.dumps(results))


if __name__ == "__main__":
    if len(sys.argv) == 4:
        run_one(*sys.argv[1:])
    else:
        main(sys.argv[1])
