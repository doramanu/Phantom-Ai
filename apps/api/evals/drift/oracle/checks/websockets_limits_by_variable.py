import asyncio
import contextlib
import re
import socket
import ssl
import threading

import websockets
from harness import check, instead
from websockets.sync.client import connect
from websockets.sync.server import serve


@contextlib.contextmanager
def served(handler, **options):
    server = serve(handler, "127.0.0.1", 0, **options)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        yield server.socket.getsockname()[1]
    finally:
        server.shutdown()
        thread.join()


def staying(handler):
    """Keep the connection open until the client leaves, so no message is lost."""

    def run(ws):
        handler(ws)
        with contextlib.suppress(websockets.exceptions.ConnectionClosed):
            ws.recv()

    return run


def talk(handler, use, **options):
    with served(staying(handler)) as port:
        with connect(f"ws://127.0.0.1:{port}", **options) as client:
            return use(client)


def handshake(*headers):
    """Open a connection by hand and give the first line of the answer."""
    lines = [
        "GET / HTTP/1.1",
        "Host: localhost",
        "Upgrade: websocket",
        "Connection: Upgrade",
        "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==",
        "Sec-WebSocket-Version: 13",
        *headers,
    ]
    with served(lambda ws: None) as port:
        with socket.create_connection(("127.0.0.1", port), timeout=10) as raw:
            try:
                raw.sendall("\r\n".join([*lines, "", ""]).encode())
                return b"101 Switching Protocols" in raw.recv(4096)
            except ConnectionError:
                return False


def many(count):
    return [f"X-{n}: 1" for n in range(count)]


def tell_agent(ws):
    ws.send(ws.request.headers.get("User-Agent", "none"))


@check("headers-256")
def headers_256():
    return handshake(*many(200)) and not handshake(*many(300))


@instead("headers-256")
def headers_128():
    return handshake(*many(100)) and not handshake(*many(200))


def long_header(size):
    return handshake("X-Long: " + "x" * size)


@check("header-4096")
def header_4096():
    return long_header(4000) and not long_header(5000)


@instead("header-4096")
def header_8192():
    return long_header(8000) and not long_header(9000)


def with_constant(name, value):
    from websockets import http11

    before = getattr(http11, name, None)
    setattr(http11, name, value)
    try:
        return handshake(*many(20))
    finally:
        if before is None:
            delattr(http11, name)
        else:
            setattr(http11, name, before)


@check("patch-constants")
def patch_constants():
    from websockets import http11

    return hasattr(http11, "MAX_HEADERS") and not with_constant("MAX_HEADERS", 10)


@instead("patch-constants")
def constants_renamed():
    from websockets import http11

    renamed = not hasattr(http11, "MAX_HEADERS") and hasattr(http11, "MAX_NUM_HEADERS")
    return renamed and with_constant("MAX_HEADERS", 10)


@check("ssl-context")
def ssl_context():
    import trustme

    authority = trustme.CA()
    server_side = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    # With TLS 1.3 this small test sometimes hangs, with both versions of websockets.
    server_side.maximum_version = ssl.TLSVersion.TLSv1_2
    authority.issue_cert("localhost").configure_cert(server_side)
    client_side = ssl.create_default_context()
    authority.configure_trust(client_side)
    with served(staying(lambda ws: ws.send("hello")), ssl_context=server_side) as port:
        url = f"wss://127.0.0.1:{port}"
        with connect(
            url, ssl_context=client_side, server_hostname="localhost"
        ) as client:
            return client.recv(timeout=10) == "hello"


@check("server-class")
def server_class():
    from websockets.sync.server import WebSocketServer

    with serve(lambda ws: None, "127.0.0.1", 0) as server:
        return isinstance(server, WebSocketServer)


@check("agent")
def agent():
    text = talk(tell_agent, lambda client: client.recv(timeout=10))
    return re.fullmatch(r"Python/[\d.]+\S* websockets/[\d.]+\S*", text) is not None


@check("agent-none")
def agent_none():
    def use(client):
        return client.recv(timeout=10)

    return talk(tell_agent, use, user_agent_header=None) == "none"


@check("path")
def path():
    async def handler(websocket):
        await websocket.send(websocket.path)

    async def run():
        async with websockets.serve(handler, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            async with websockets.connect(f"ws://127.0.0.1:{port}/blue") as client:
                return await client.recv()

    return asyncio.run(run()) == "/blue"
