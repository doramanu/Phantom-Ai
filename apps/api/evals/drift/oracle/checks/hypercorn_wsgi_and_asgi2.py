import asyncio
import http.client
import logging
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path

from harness import check, instead
from hypercorn.asyncio import serve
from hypercorn.config import Config
from hypercorn.middleware import AsyncioWSGIMiddleware, DispatcherMiddleware


class LocalConfig(Config):
    """Binds to a free port and tells which one it got."""

    def __init__(self):
        super().__init__()
        self.bind = ["127.0.0.1:0"]
        self.errorlog = None
        self.keep_alive_timeout = 1
        self.port = None
        self.ready = threading.Event()

    def create_sockets(self):
        sockets = super().create_sockets()
        self.port = sockets.insecure_sockets[0].getsockname()[1]
        self.ready.set()
        return sockets


@contextmanager
def running(app, **settings):
    """Hypercorn in a thread. On leaving, the shutdown_trigger returns."""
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

    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    if not config.ready.wait(10):
        raise RuntimeError(f"the server did not start: {failed}")
    try:
        yield config.port
    finally:
        stop.set()
        thread.join(15)
    if thread.is_alive() or failed:
        raise RuntimeError(f"the server did not stop well: {failed}")


def ask(port, path="/", method="GET", body=None, **headers):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        connection.request(
            method, path, body=body, headers={"Connection": "close", **headers}
        )
        answer = connection.getresponse()
        return answer.status, answer.read()
    finally:
        connection.close()


async def reply(send, body):
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": body})


def asgi3(body):
    async def app(scope, receive, send):
        if scope["type"] != "http":
            raise Exception("Only the HTTP protocol is supported")
        await reply(send, body)

    return app


def asgi2_function(scope):
    if scope["type"] != "http":
        raise Exception("Only the HTTP protocol is supported")

    async def instance(receive, send):
        await reply(send, b"two")

    return instance


class Asgi2Class:
    def __init__(self, scope):
        if scope["type"] != "http":
            raise Exception("Only the HTTP protocol is supported")

    async def __call__(self, receive, send):
        await reply(send, b"two")


def answer_of(app, *args, settings=None, **kwargs):
    with running(app, **(settings or {})) as port:
        return ask(port, *args, **kwargs)


@check("asgi2-supported")
def asgi2_supported():
    return all(answer_of(app) == (200, b"two") for app in (asgi2_function, Asgi2Class))


@instead("asgi2-supported")
def asgi2_answers_with_an_error():
    return answer_of(asgi3(b"three")) == (200, b"three") and all(
        answer_of(app)[0] == 500 for app in (asgi2_function, Asgi2Class)
    )


def wsgi_echo(environ, start_response):
    start_response("200 OK", [("Content-Type", "text/plain")])
    return [environ["REQUEST_METHOD"].encode(), environ["wsgi.input"].read()]


@check("wsgi-middleware")
def wsgi_middleware():
    app = AsyncioWSGIMiddleware(wsgi_echo)
    return answer_of(app, method="POST", body=b"hello") == (200, b"POSThello")


@check("wsgi-response-stored")
def wsgi_response_stored():
    events = []

    def slow(environ, start_response):
        start_response("200 OK", [])
        for part in (b"a", b"b", b"c"):
            events.append("made")
            yield part

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        events.append(message.get("body", message["type"]))

    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": "GET",
        "path": "/",
        "query_string": b"",
        "headers": [],
    }
    asyncio.run(AsyncioWSGIMiddleware(slow)(scope, receive, send))
    return events == ["made"] * 3 + ["http.response.start", b"abc"]


LOGGING = """[loggers]
keys=root,special
[handlers]
keys=nowhere
[formatters]
keys=
[logger_root]
handlers=nowhere
[logger_special]
level=CRITICAL
qualname=configured.by.file
handlers=nowhere
[handler_nowhere]
class=NullHandler
args=()
"""


@check("logconfig-file")
def logconfig_file():
    logger = logging.getLogger("configured.by.file")
    before = logger.level
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "logging.ini"
        path.write_text(LOGGING, encoding="utf-8")
        config = Config()
        config.logconfig = str(path)
        _ = config.log  # creates the logger, which reads the file
    return before == logging.NOTSET and logger.level == logging.CRITICAL


@check("server-names-404")
def server_names_404():
    settings = {"server_names": ["good.example"]}
    with running(asgi3(b"ok"), **settings) as port:
        good = ask(port, Host="good.example")
        bad = ask(port, Host="bad.example")
    return good == (200, b"ok") and bad[0] == 404


@check("shutdown-trigger")
def shutdown_trigger():
    """The trigger returns during a request: the answer still arrives, then serve ends."""
    started = threading.Event()

    async def slow(scope, receive, send):
        if scope["type"] != "http":
            raise Exception("Only the HTTP protocol is supported")
        started.set()
        await asyncio.sleep(1)
        await reply(send, b"finished")

    answers = []
    with running(slow) as port:
        client = threading.Thread(target=lambda: answers.append(ask(port)))
        client.start()
        started.wait(10)
    client.join(10)
    return answers == [(200, b"finished")]


@check("wsgi-max-body")
def wsgi_max_body():
    def status(size, **limit):
        app = AsyncioWSGIMiddleware(wsgi_echo, **limit)
        return answer_of(app, method="POST", body=b"x" * size)[0]

    return (
        status(20, max_body_size=20) == 200
        and status(21, max_body_size=20) == 400
        and status(21) == 200
        and status(1_000_000) == 400
    )


def body_of(app, path):
    """Calls the application directly, without a server."""
    sent = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "method": "GET", "path": path, "asgi": {}, "headers": []}
    asyncio.run(app(scope, receive, send))
    return b"".join(message.get("body", b"") for message in sent)


@check("dispatcher-order")
def dispatcher_order():
    long, short = asgi3(b"long"), asgi3(b"short")
    first = DispatcherMiddleware({"/a/b": long, "/a": short})
    last = DispatcherMiddleware({"/a": short, "/a/b": long})
    return (
        body_of(first, "/a/b") == b"long"
        and body_of(first, "/a/c") == b"short"
        and body_of(last, "/a/b") == b"short"
    )
