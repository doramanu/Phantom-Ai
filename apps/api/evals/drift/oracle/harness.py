"""Runs one case's checks in an environment that holds ONE version of a library.

Standard library only, because it runs outside this project's environment.
Each check answers: is the statement true here?  Prints one JSON line."""

import json
import os
import runpy
import subprocess
import sys
import tempfile
import threading
import warnings
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

CHECKS: dict = {}
INSTEAD: dict = {}
SKIPPED: dict = {}


def check(fact_id):
    """The statement, as code. True when it holds."""

    def register(fn):
        CHECKS[fact_id] = fn
        return fn

    return register


def instead(fact_id):
    """What happens in the new version when the statement no longer holds. A check
    that merely crashes is not proof, so "now wrong" also needs this to be True."""

    def register(fn):
        INSTEAD[fact_id] = fn
        return fn

    return register


def skip(fact_id, reason):
    SKIPPED[fact_id] = reason


# Variables on the developer's machine that would change the result.
_PRIVATE = ("FLASK_", "HTTPX_", "UV_", "XDG_", "PYTEST_", "NETRC", "VIRTUAL_ENV")


def clean_env(**extra):
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.upper().startswith(_PRIVATE) and "PROXY" not in k.upper()
    }
    return env | {k: str(v) for k, v in extra.items()}


def python(code, files=None, args=(), **env):
    """Runs code in a fresh interpreter and an empty folder, so that settings and
    imports cannot leak from one check into the next."""
    with tempfile.TemporaryDirectory() as tmp:
        write(tmp, files or {})
        return subprocess.run(
            [sys.executable, "-c", code, *args],
            cwd=tmp,
            env=clean_env(**env),
            capture_output=True,
            text=True,
            timeout=120,
        )


def write(folder, files):
    for name, text in files.items():
        path = Path(folder) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def says(code, **kwargs):
    """The last line the code printed. Raises if it crashed."""
    done = python(code, **kwargs)
    if done.returncode:
        raise RuntimeError(done.stderr.strip().splitlines()[-1])
    return done.stdout.strip().splitlines()[-1]


@contextmanager
def server(reply):
    """A web server on this computer. reply(handler) returns
    (status, headers, body). No check talks to the internet."""

    class Handler(BaseHTTPRequestHandler):
        def answer(self):
            status, headers, body = reply(self)
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        do_GET = do_HEAD = do_POST = answer

        def log_message(self, *args):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{httpd.server_address[1]}"
    finally:
        httpd.shutdown()
        httpd.server_close()


def outcome(fn):
    if fn is None:
        return None, None
    try:
        return bool(fn()), None
    except Exception as exc:  # reported, never silently counted as "wrong"
        return None, f"{type(exc).__name__}: {exc}"[:200]


def main(path):
    sys.modules["harness"] = sys.modules[__name__]
    warnings.simplefilter("ignore")
    runpy.run_path(path)
    results = {}
    for fact_id, fn in CHECKS.items():
        holds, error = outcome(fn)
        proof, proof_error = outcome(INSTEAD.get(fact_id))
        results[fact_id] = {
            "holds": holds,
            "instead": proof,
            "error": error,
            "instead_error": proof_error,
        }
    results |= {k: {"skipped": v} for k, v in SKIPPED.items()}
    print("RESULTS " + json.dumps(results))


if __name__ == "__main__":
    main(sys.argv[1])
