"""Both sides are a plain `pip install httpcore`, the install command of the guide."""

import asyncio
import inspect
from concurrent.futures import ThreadPoolExecutor

import httpcore
from harness import check, instead, server

NEEDS_EXTRA = "Running with asyncio requires installation of 'httpcore[asyncio]'."
NO_ANYIO = "Attempted to use 'httpcore.AnyIOBackend' but 'anyio' is not installed."


def echo(request):
    return 200, {"Content-Type": "text/plain"}, request.path.encode()


def fails_with(message, coroutine_function):
    """True when the coroutine fails because of a RuntimeError with this message.
    Closing the pool after it fails once more, so the cause may be further down."""
    try:
        asyncio.run(coroutine_function())
    except Exception as exc:
        while exc is not None:
            if type(exc) is RuntimeError and str(exc) == message:
                return True
            exc = exc.__context__
    return False


async def ask(url, **options):
    async with httpcore.AsyncConnectionPool(**options) as http:
        response = await http.request("GET", url + "/hello")
    return response.status, response.content


@check("both-interfaces")
def both_interfaces():
    with server(echo) as url:
        with httpcore.ConnectionPool() as http:
            response = http.request("GET", url + "/hello")
        sync_works = (response.status, response.content) == (200, b"/hello")
        return sync_works and asyncio.run(ask(url)) == (200, b"/hello")


@instead("both-interfaces")
def only_sync_without_an_extra():
    with server(echo) as url:
        with httpcore.ConnectionPool() as http:
            sync_works = http.request("GET", url + "/hello").content == b"/hello"
        return sync_works and fails_with(NEEDS_EXTRA, lambda: ask(url))


@check("anyio-backend-asyncio")
def anyio_backend_asyncio():
    async def main():
        return await ask(url, network_backend=httpcore.AnyIOBackend())

    with server(echo) as url:
        return asyncio.run(main()) == (200, b"/hello")


@instead("anyio-backend-asyncio")
def anyio_backend_is_not_there():
    async def main():
        httpcore.AnyIOBackend()

    return fails_with(NO_ANYIO, main)


async def many_tasks(url):
    async with httpcore.AsyncConnectionPool(max_connections=3) as http:
        paths = [f"/{n}" for n in range(12)]
        responses = await asyncio.gather(*(http.request("GET", url + p) for p in paths))
    return [r.content.decode() for r in responses] == paths


@check("pool-task-safe")
def pool_task_safe():
    with server(echo) as url:
        return asyncio.run(many_tasks(url))


@instead("pool-task-safe")
def tasks_cannot_use_the_pool():
    with server(echo) as url:
        return fails_with(NEEDS_EXTRA, lambda: many_tasks(url))


@check("async-pool-aclose")
def async_pool_aclose():
    async def main():
        http = httpcore.AsyncConnectionPool()
        try:
            await http.request("GET", url + "/hello")
            before = len(http.connections)
        finally:
            await http.aclose()
        return before, len(http.connections)

    with server(echo_kept_open) as url:
        return asyncio.run(main()) == (1, 0)


def echo_kept_open(request):
    # HTTP/1.1, so that the connection stays in the pool after the response.
    request.protocol_version = "HTTP/1.1"
    request.close_connection = False
    return echo(request)


@instead("async-pool-aclose")
def closing_fails():
    async def main():
        await httpcore.AsyncConnectionPool().aclose()

    return fails_with(NEEDS_EXTRA, main)


@check("async-needs-await")
def async_needs_await():
    seen = []

    def note(request):
        seen.append(request.path)
        return echo(request)

    async def main():
        result = httpcore.AsyncConnectionPool().request("GET", url + "/hello")
        await asyncio.sleep(0.3)
        waiting = inspect.isawaitable(result)
        result.close()
        return waiting and not isinstance(result, httpcore.Response)

    with server(note) as url:
        # The same call on the sync pool sends the request at once.
        httpcore.ConnectionPool().request("GET", url + "/sync")
        return asyncio.run(main()) and seen == ["/sync"]


@check("pool-thread-safe")
def pool_thread_safe():
    paths = [f"/{n}" for n in range(40)]
    with server(echo) as url, httpcore.ConnectionPool(max_connections=3) as http:
        with ThreadPoolExecutor(8) as threads:
            answers = threads.map(lambda p: http.request("GET", url + p).content, paths)
            return [a.decode() for a in answers] == paths


@check("mock-backends")
def mock_backends():
    parts = [b"one", b"two"]

    async def read_async():
        stream = await httpcore.AsyncMockBackend(list(parts)).connect_tcp("a.test", 80)
        return [await stream.read(100), await stream.read(100)]

    stream = httpcore.MockBackend(list(parts)).connect_tcp("a.test", 80)
    return [stream.read(100), stream.read(100)] == parts == asyncio.run(read_async())


@check("request-reads-content")
def request_reads_content():
    body = b"x" * 300_000
    with server(lambda request: (200, {}, body)) as url:
        with httpcore.stream("GET", url) as response:
            try:
                _ = response.content
            except RuntimeError:
                pass  # a streamed response is not read by itself
            else:
                return False
        return httpcore.request("GET", url).content == body
