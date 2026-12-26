import asyncio
import os
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import uvicorn
from harness import check, clean_env, instead, python, says, write


@contextmanager
def serving(app, **options):
    """Uvicorn in a thread of this process, on a free port."""
    options = {"port": 0, "log_config": None, "lifespan": "off", **options}
    server = uvicorn.Server(uvicorn.Config(app, **options))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    end = time.monotonic() + 20
    while not server.started:
        if time.monotonic() > end:
            raise RuntimeError("the server did not start")
        time.sleep(0.02)
    try:
        yield server.servers[0].sockets[0].getsockname()[1], thread
    finally:
        server.should_exit = True
        thread.join(20)


def talk(port, *lines):
    """Sends one raw request and returns the whole reply as text."""
    with socket.create_connection(("127.0.0.1", port), timeout=15) as sock:
        sock.sendall("\r\n".join([*lines, "", ""]).encode())
        reply = b""
        while part := sock.recv(65536):
            reply += part
    return reply.decode("latin-1")


def end_tree(process):
    if sys.platform == "win32":
        command = ["taskkill", "/T", "/F", "/PID", str(process.pid)]
        subprocess.run(command, capture_output=True)
    else:
        os.killpg(process.pid, signal.SIGKILL)
    process.wait(20)


WORKER_APP = """
import asyncio
import os

async def app(scope, receive, send):
    if scope["type"] == "lifespan":
        await receive()
        open(f"up-{os.getpid()}", "w").close()
        await send({"type": "lifespan.startup.complete"})
        await receive()
        await send({"type": "lifespan.shutdown.complete"})
"""


@contextmanager
def workers(*options, **env):
    """Uvicorn on the command line. Each worker leaves a file up-PID when its lifespan
    starts. Gives a function that waits for a number of such files."""
    with tempfile.TemporaryDirectory() as folder:
        write(folder, {"main.py": WORKER_APP})
        own_group = (
            {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
            if sys.platform == "win32"
            else {"start_new_session": True}
        )
        process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "main:app", "--port", "0", *options],
            cwd=folder,
            env=clean_env(**env),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            **own_group,
        )

        def started(number, seconds):
            """The process ids, once there are that many or the time is over."""
            end = time.monotonic() + seconds
            while True:
                ids = {int(p.name[3:]) for p in Path(folder).glob("up-*")}
                if len(ids) >= number or time.monotonic() > end:
                    return ids
                time.sleep(0.1)

        try:
            yield started
        finally:
            end_tree(process)
            time.sleep(0.5)


def after_a_worker_died(seconds):
    """How many workers were started in all when one of two is killed."""
    with workers("--workers", "2") as started:
        first = started(2, 25)
        if len(first) != 2:
            raise RuntimeError(f"{len(first)} workers started")
        time.sleep(1)
        os.kill(min(first), signal.SIGTERM if os.name == "nt" else signal.SIGKILL)
        return len(started(3, seconds))


INSTANCE = """
import uvicorn

async def app(scope, receive, send):
    if scope["type"] == "lifespan":
        await receive()
        print("STARTED", flush=True)
        raise SystemExit(0)

if __name__ == "__main__":
    uvicorn.run(app, port=0, lifespan="on", OPTION)
"""


@check("import-string-needed")
def instance_refused():
    def run(option):
        code = INSTANCE.replace("OPTION", option)
        return python(
            "import runpy; runpy.run_path('m.py', run_name='__main__')",
            files={"m.py": code},
        )

    def refused(done):
        return (
            done.returncode != 0
            and "STARTED" not in done.stdout
            and "application as an import string" in done.stderr
        )

    return (
        "STARTED" in run("workers=1").stdout
        and refused(run("workers=2"))
        and refused(run("reload=True"))
    )


@check("no-process-monitoring")
def not_replaced():
    return after_a_worker_died(10) == 2


@instead("no-process-monitoring")
def replaced():
    return after_a_worker_died(25) == 3


@check("workers-environment")
def number_of_workers():
    def count(*options, **env):
        with workers(*options, **env) as started:
            return len(started(4, 5))

    os.environ.pop("WEB_CONCURRENCY", None)
    return count() == 1 and count(WEB_CONCURRENCY="3") == 3


JSON_CONFIG = """{"version": 1, "disable_existing_loggers": false,
 "handlers": {"h": {"class": "logging.StreamHandler"}},
 "loggers": {"mine": {"handlers": ["h"], "level": "ERROR"}}}"""
INI_CONFIG = """[loggers]
keys=root,mine
[handlers]
keys=h
[formatters]
keys=
[logger_root]
handlers=h
[logger_mine]
handlers=h
level=ERROR
qualname=mine
[handler_h]
class=StreamHandler
args=()
"""
READ_WITH = """
import logging, logging.config, sys
import uvicorn
calls = []
for name in ("dictConfig", "fileConfig"):
    def spy(*args, _name=name, _real=getattr(logging.config, name), **kwargs):
        calls.append(_name)
        return _real(*args, **kwargs)
    setattr(logging.config, name, spy)
uvicorn.Config("main:app", log_config=sys.argv[1])
print(*calls, logging.getLogger("mine").level == logging.ERROR)
"""


@check("log-config-formats")
def who_reads_the_file():
    def read(name, text):
        return says(READ_WITH, files={name: text}, args=[name])

    # JSON is also valid YAML.
    return (
        read("log.json", JSON_CONFIG) == "dictConfig True"
        and read("log.yaml", JSON_CONFIG) == "dictConfig True"
        and read("log.ini", INI_CONFIG) == "fileConfig True"
        and read("log.conf", INI_CONFIG) == "fileConfig True"
    )


GET = ("GET / HTTP/1.1", "Host: localhost", "Connection: close")


async def hello(scope, receive, send):
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": b"hello"})


@check("error-500")
def error_reply():
    async def broken(scope, receive, send):
        raise ValueError("broken")

    with serving(broken) as (port, _):
        return talk(port, *GET).startswith("HTTP/1.1 500 ")


@check("concurrency-503")
def too_many():
    entered, leave = threading.Event(), threading.Event()

    async def slow(scope, receive, send):
        entered.set()
        while not leave.is_set():
            await asyncio.sleep(0.02)
        await hello(scope, receive, send)

    with serving(slow, limit_concurrency=2) as (port, _):
        first = []
        waiting = threading.Thread(target=lambda: first.append(talk(port, *GET)))
        waiting.start()
        try:
            reached = entered.wait(15)
            second = talk(port, *GET)
        finally:
            leave.set()
            waiting.join(15)
    return (
        reached
        and first[0].startswith("HTTP/1.1 200 ")
        and second.startswith("HTTP/1.1 503 Service Unavailable")
    )


@check("chunked-without-length")
def chunked():
    with serving(hello) as (port, _):
        head, _, body = talk(port, *GET).partition("\r\n\r\n")
    return (
        "transfer-encoding: chunked" in head.lower()
        and "content-length" not in head.lower()
        and body == "5\r\nhello\r\n0\r\n\r\n"
    )


@check("max-requests")
def ends_after_three():
    with serving(hello, limit_max_requests=3) as (port, thread):
        for _ in range(2):
            talk(port, *GET)
        thread.join(2)
        still_there = thread.is_alive()
        talk(port, *GET)
        thread.join(15)
        return still_there and not thread.is_alive()
