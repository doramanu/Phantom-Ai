import inspect

from harness import check, instead
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.gzip import GZipMiddleware
from starlette.responses import PlainTextResponse, StreamingResponse
from starlette.routing import Route
from starlette.testclient import TestClient


def options():
    return list(inspect.signature(GZipMiddleware).parameters)[1:]


@check("only-options")
def only_options():
    return options() == ["minimum_size", "compresslevel"]


@instead("only-options")
def a_third_option():
    return options() == ["minimum_size", "compresslevel", "thread_minimum_size"]


def compressed(response, accept="gzip"):
    app = Starlette(
        routes=[Route("/", lambda request: response())],
        middleware=[Middleware(GZipMiddleware)],
    )
    got = TestClient(app).get("/", headers={"Accept-Encoding": accept})
    return got.headers.get("Content-Encoding") == "gzip"


def plain(size):
    return lambda: PlainTextResponse("x" * size)


@check("minimum-size")
def minimum_size():
    return not compressed(plain(499)) and compressed(plain(500))


@check("level")
def level():
    return inspect.signature(GZipMiddleware).parameters["compresslevel"].default == 9


@check("needs-header")
def needs_header():
    return compressed(plain(900)) and not compressed(plain(900), accept="identity")


@check("streaming")
def streaming():
    return compressed(lambda: StreamingResponse(iter(["x" * 400] * 5)))


@check("encoded-already")
def encoded_already():
    ready = {"Content-Encoding": "identity"}
    return not compressed(lambda: PlainTextResponse("x" * 900, headers=ready))


@check("event-stream")
def event_stream():
    events = "text/event-stream"
    return not compressed(lambda: PlainTextResponse("x" * 900, media_type=events))
