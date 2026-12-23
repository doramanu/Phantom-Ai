import asyncio
import gzip
import tempfile
import zlib
from pathlib import Path

import aiohttp
import brotli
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


async def body(client):
    async with client.get("/") as answer:
        return await answer.read()


def unpacked(packed, name):
    async def page(request):
        return web.Response(body=packed, headers={"Content-Encoding": name})

    return ask(page, body)


@check("gzip-deflate")
def gzip_deflate():
    return (
        unpacked(gzip.compress(b"hello"), "gzip")
        == unpacked(zlib.compress(b"hello"), "deflate")
        == b"hello"
    )


@check("brotli")
def with_brotli():
    return unpacked(brotli.compress(b"hello"), "br") == b"hello"


@check("compress-true")
def compress_true():
    async def page(request):
        return web.Response(text=request.headers.get("Content-Encoding", "none"))

    async def send(client):
        async with client.post("/", data=b"x" * 500, compress=True) as answer:
            return await answer.text()

    return ask(page, send) == "deflate"


def disposition(headers):
    async def page(request):
        return web.Response(headers=headers)

    async def read(client):
        async with client.get("/") as answer:
            return answer.content_disposition

    return ask(page, read)


@check("no-disposition")
def no_disposition():
    return disposition({}) is None


@check("disposition-name")
def disposition_name():
    header = 'attachment; filename="a.txt"'
    found = disposition({"Content-Disposition": header})
    return (found.type, found.filename) == ("attachment", "a.txt")


@check("cookie-file")
def cookie_file():
    async def run():
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "jar")
            jar, other = aiohttp.CookieJar(), aiohttp.CookieJar()
            jar.update_cookies({"who": "ann"})
            jar.save(path)
            other.load(path)
            return [(c.key, c.value) for c in other]

    return asyncio.run(run()) == [("who", "ann")]


@check("server-compression")
def server_compression():
    async def page(request):
        answer = web.Response(text="x" * 5000)
        answer.enable_compression()
        return answer

    async def read(client):
        names = []
        for accept in ("gzip", "deflate", "identity"):
            async with client.get("/", headers={"Accept-Encoding": accept}) as answer:
                names.append(answer.headers.get("Content-Encoding"))
        return names

    return ask(page, read) == ["gzip", "deflate", None]
