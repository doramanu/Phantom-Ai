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


def implementation(**options):
    config = uvicorn.Config(greeter, **options)
    config.load()
    return config.ws_protocol_class


@check("ws-default-implementation")
def default_is_websockets():
    default = implementation()
    others = [implementation(ws=w) for w in ("websockets-sansio", "wsproto")]
    return default is implementation(ws="websockets") and default not in others


@instead("ws-default-implementation")
def default_is_sansio():
    default = implementation()
    others = [implementation(ws=w) for w in ("websockets", "wsproto")]
    return default is implementation(ws="websockets-sansio") and default not in others


CHOSEN = """
import sys
if sys.argv[1] == "without":
    sys.modules["websockets"] = None
import uvicorn
async def app(scope, receive, send): ...
config = uvicorn.Config(app)
config.load()
print("websockets" in sys.modules and sys.modules["websockets"] is not None,
      "wsproto" in sys.modules)
"""


@check("ws-default-package")
def package_used():
    # wsproto is installed too: it is taken only when websockets is missing.
    return (
        says(CHOSEN, args=["with"]) == "True False"
        and says(CHOSEN, args=["without"]) == "False True"
    )


HANDSHAKE = (
    "GET / HTTP/1.1",
    "Host: localhost",
    "Upgrade: websocket",
    "Connection: Upgrade",
    "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==",
    "Sec-WebSocket-Version: 13",
)


async def greeter(scope, receive, send):
    if scope["type"] == "websocket":
        await receive()
        await send({"type": "websocket.accept"})
        await send({"type": "websocket.close"})
        return
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": b"hello"})


def upgrade(port):
    """The head of the reply to a WebSocket handshake."""
    with socket.create_connection(("127.0.0.1", port), timeout=15) as sock:
        sock.sendall("\r\n".join([*HANDSHAKE, "", ""]).encode())
        reply = b""
        while b"\r\n\r\n" not in reply:
            part = sock.recv(4096)
            if not part:
                break
            reply += part
    return reply.partition(b"\r\n\r\n")[0].decode("latin-1").lower()


@check("no-date-header-websockets")
def date_stays():
    with serving(greeter, ws="websockets", date_header=False) as (port, _):
        plain = talk(port, "GET / HTTP/1.1", "Host: localhost", "Connection: close")
        head = upgrade(port)
    return (
        "\r\ndate:" not in plain.lower()
        and head.startswith("http/1.1 101")
        and "\r\ndate:" in head
    )


@check("dead-worker-restarted")
def replaced():
    return after_a_worker_died(25) == 3


@check("lifespan-per-worker")
def one_lifespan_each():
    with workers("--workers", "3") as started:
        return len(started(4, 8)) == 3


def seen_by_app(*headers, **options):
    """(client, scheme) that the application gets for a request with these headers."""
    seen = []

    async def app(scope, receive, send):
        seen.append((tuple(scope["client"]), scope["scheme"]))
        await greeter(scope, receive, send)

    with serving(app, **options) as (port, _):
        talk(port, "GET / HTTP/1.1", "Host: localhost", "Connection: close", *headers)
    return seen[0]


@check("proxy-client-port")
def port_zero():
    header = "X-Forwarded-For: 1.2.3.4"
    direct = seen_by_app()[0]
    untrusted = seen_by_app(header, forwarded_allow_ips="10.0.0.1")[0]
    return (
        direct[1] != 0
        and untrusted[0] == "127.0.0.1"
        and untrusted[1] != 0
        and seen_by_app(header)[0] == ("1.2.3.4", 0)
    )


@check("proxy-repeated-headers")
def repeated():
    def client(*values):
        return seen_by_app(*(f"X-Forwarded-For: {v}" for v in values))[0][0]

    def scheme(*values):
        return seen_by_app(*(f"X-Forwarded-Proto: {v}" for v in values))[1]

    # The nearest address that is not a trusted proxy is the client.
    return (
        client("1.2.3.4", "127.0.0.1") == client("1.2.3.4, 127.0.0.1") == "1.2.3.4"
        and client("1.1.1.1", "2.2.2.2") == client("1.1.1.1, 2.2.2.2") == "2.2.2.2"
        and scheme("http", "https") == "https"
        and scheme("https", "http") == "http"
    )
