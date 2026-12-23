import asyncio
import datetime as dt

import aiohttp
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from harness import check


def ask(handler, use, **options):
    """Start a small server with one page and let `use` talk to it."""

    async def run():
        app = web.Application()
        app.router.add_route("*", "/{tail:.*}", handler)
        async with TestClient(TestServer(app), **options) as client:
            return await use(client)

    return asyncio.run(run())


async def show(request):
    agent = request.headers.get("User-Agent")
    return web.json_response([request.path, agent])


def seen(path, base="", **options):
    async def use(client):
        url = str(client.make_url("/")).rstrip("/") + base
        async with aiohttp.ClientSession(url, **options) as session:
            async with session.get(path) as answer:
                return await answer.json()

    return ask(show, use)


@check("base-url")
def base_url():
    return seen("get")[0] == "/get" and seen("bar", "/foo/")[0] == "/foo/bar"


@check("leading-slash")
def leading_slash():
    return seen("/bar", "/foo/")[0] == "/bar"


@check("prepared")
def prepared():
    states = []

    async def page(request):
        answer = web.StreamResponse()
        states.append(answer.prepared)
        await answer.prepare(request)
        states.append(answer.prepared)
        return answer

    async def use(client):
        async with client.get("/") as answer:
            return answer.status

    return ask(page, use) == 200 and states == [False, True]


@check("response-dict")
def response_dict():
    answer = web.Response()
    answer["metric"] = 123
    return answer["metric"] == 123 and list(answer) == ["metric"]


@check("last-modified")
def last_modified():
    when = dt.datetime(2020, 1, 1, tzinfo=dt.UTC)
    text = "Wed, 01 Jan 2020 00:00:00 GMT"
    answer = web.Response()
    for value in (text, when, int(when.timestamp()), when.timestamp()):
        answer.last_modified = value
        if answer.headers["Last-Modified"] != text:
            return False
    answer.last_modified = None
    return "Last-Modified" not in answer.headers


@check("cookie-max-age")
def cookie_max_age():
    answer = web.Response()
    answer.set_cookie("who", "ann", max_age=60)
    return "Max-Age=60" in answer.cookies["who"].OutputString()


@check("skip-headers")
def skip_headers():
    named = seen("get")[1] or ""
    return (
        "aiohttp" in named and seen("get", skip_auto_headers=["User-Agent"])[1] is None
    )
