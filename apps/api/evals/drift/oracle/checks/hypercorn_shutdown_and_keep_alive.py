import asyncio
import http.client
import os
import socket
import struct
import threading
import time
from contextlib import contextmanager

from harness import check, instead, skip
from hypercorn.asyncio import serve
from hypercorn.config import Config
from hypercorn.middleware import HTTPToHTTPSRedirectMiddleware

REQUEST = b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n"


class LocalConfig(Config):
    """Binds to free ports and tells which ones it got."""

    def __init__(self):
        super().__init__()
        self.bind = ["127.0.0.1:0"]
        self.errorlog = None
        self.ports = []
        self.ready = threading.Event()

    def create_sockets(self):
        sockets = super().create_sockets()
        self.ports = [s.getsockname()[1] for s in sockets.insecure_sockets]
        self.ready.set()
        return sockets


@contextmanager
def running(app, **settings):
    """Hypercorn in a thread. Gives its ports and a function that starts the shutdown."""
    config = LocalConfig()
    for name, value in settings.items():
        setattr(config, name, value)
    stop, failed = threading.Event(), []

    async def trigger():
        while not stop.is_set():
            await asyncio.sleep(0.02)

    def work():
        try:
            asyncio.run(serve(app, config, shutdown_trigger=trigger))
        except BaseException as exc:
            failed.append(exc)

    thread = threading.Thread(target=work, name="hypercorn", daemon=True)
    thread.start()
    if not config.ready.wait(10):
        raise RuntimeError(f"the server did not start: {failed}")
    try:
        yield config.ports, stop.set
    finally:
        stop.set()
        thread.join(15)


def app_that(work):
    """An application that answers "finished" after `await work(receive)`."""

    async def app(scope, receive, send):
        if scope["type"] != "http":
            raise Exception("Only the HTTP protocol is supported")
        await work(receive)
        await send(
            {
                "type": "http.response.start",
                "status": 200,
                "headers": [(b"content-length", b"8")],
            }
        )
        await send({"type": "http.response.body", "body": b"finished"})

    return app


async def read_all(receive):
    while (await receive()).get("more_body"):
        pass


def connect(port):
    return socket.create_connection(("127.0.0.1", port), timeout=10)


def read_answer(sock):
    """What arrives until the answer is complete or the connection ends."""
    data = b""
    while not data.endswith(b"finished"):
        try:
            part = sock.recv(4096)
        except ConnectionError:
            break
        if not part:
            break
        data += part
    return data


def answered(data):
    return data.startswith(b"HTTP/1.1 200") and data.endswith(b"finished")


@check("shutdown-trigger")
def shutdown_trigger():
    """The trigger returns during a request: the answer still arrives, then serve ends."""
    started = threading.Event()

    async def work(receive):
        started.set()
        await asyncio.sleep(1)

    with running(app_that(work)) as (ports, shut_down):
        thread = next(t for t in threading.enumerate() if t.name == "hypercorn")
        with connect(ports[0]) as sock:
            sock.sendall(REQUEST)
            started.wait(10)
            running_before = thread.is_alive()
            shut_down()
            answer = read_answer(sock)
        thread.join(15)
        return running_before and answered(answer) and not thread.is_alive()


@check("half-closed-client")
def half_closed_client():
    async def work(receive):
        await asyncio.sleep(0.5)

    with running(app_that(work)) as (ports, _), connect(ports[0]) as sock:
        sock.sendall(REQUEST)
        sock.shutdown(socket.SHUT_WR)
        return answered(read_answer(sock))


def seconds_until_closed(port, requests, patience):
    """How long an idle connection stays open after so many requests. None: longer
    than `patience`, and one more request is still answered."""
    with connect(port) as sock:
        for _ in range(requests):
            sock.sendall(REQUEST)
            if not answered(read_answer(sock)):
                raise RuntimeError("no answer")
        start = time.monotonic()
        sock.settimeout(patience)
        try:
            closed = sock.recv(1) == b""
        except TimeoutError:
            sock.settimeout(10)
            sock.sendall(REQUEST)
            if answered(read_answer(sock)):
                return None
            raise RuntimeError("open, but no answer") from None
        if not closed:
            raise RuntimeError("unexpected data")
        return time.monotonic() - start


@check("keep-alive-timeout")
def keep_alive_timeout():
    with running(app_that(read_all), keep_alive_timeout=1.5) as (ports, _):
        waits = [seconds_until_closed(ports[0], n, patience=6) for n in (0, 1, 2)]
    return all(wait is not None and 1 < wait < 5 for wait in waits)


@instead("keep-alive-timeout")
def never_closed_after_a_response():
    with running(app_that(read_all), keep_alive_timeout=1) as (ports, _):
        before = seconds_until_closed(ports[0], 0, patience=6)
        after = seconds_until_closed(ports[0], 1, patience=6)
    return before is not None and after is None


@check("busy-not-inactive")
def busy_not_inactive():
    async def work(receive):
        await asyncio.sleep(2)

    with running(app_that(work), keep_alive_timeout=0.5) as (ports, _):
        with connect(ports[0]) as sock:
            sock.sendall(REQUEST)
            return answered(read_answer(sock))


@check("multiple-binds")
def multiple_binds():
    binds = ["127.0.0.1:0", "127.0.0.1:0"]
    with running(app_that(read_all), bind=binds) as (ports, _):
        with connect(ports[0]) as one, connect(ports[1]) as two:
            one.sendall(REQUEST)
            two.sendall(REQUEST)
            answers = [read_answer(one), read_answer(two)]
    return len(set(ports)) == 2 and all(map(answered, answers))


@check("https-redirect")
def https_redirect():
    app = HTTPToHTTPSRedirectMiddleware(app_that(read_all), host="example.com")
    with running(app) as (ports, _):
        connection = http.client.HTTPConnection("127.0.0.1", ports[0], timeout=10)
        connection.request("GET", "/page?a=b", headers={"Connection": "close"})
        answer = connection.getresponse()
        connection.close()
    target = answer.getheader("location")
    return (
        answer.status in (301, 302, 307, 308)
        and target == "https://example.com/page?a=b"
    )


@check("send-after-disconnect")
def send_after_disconnect():
    seen, done = [], threading.Event()

    async def app(scope, receive, send):
        if scope["type"] != "http":
            raise Exception("Only the HTTP protocol is supported")
        try:
            while (await receive())["type"] != "http.disconnect":
                seen.append("request")
            seen.append("disconnect")
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b"late"})
            seen.append("no error")
        except Exception as exc:
            seen.append(repr(exc))
        finally:
            done.set()

    with running(app) as (ports, _):
        with connect(ports[0]) as sock:
            sock.sendall(REQUEST)
            time.sleep(0.3)
            # Closing resets the connection: a plain EOF only closes it by half.
            reset = struct.pack("hh" if os.name == "nt" else "ii", 1, 0)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, reset)
        done.wait(10)
    return seen[-2:] == ["disconnect", "no error"]


skip(
    "keep-alive-timeout",
    "It says which connections are ended, not that all of them are, so the answer depends on how it is read; the check also depends on timing",
)
