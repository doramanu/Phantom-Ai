import contextlib
import re
import socket
import threading

import websockets
from harness import check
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


def talk(handler, use, stay=True, **options):
    with served(staying(handler) if stay else handler) as port:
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


def pieces(ws):
    ws.send(["a", "b", "c"])


@check("whole-message")
def whole_message():
    return talk(pieces, lambda client: client.recv(timeout=10)) == "abc"


@check("streaming")
def streaming():
    parts = talk(pieces, lambda client: list(client.recv_streaming()))
    return [p for p in parts if p] == ["a", "b", "c"]


@check("send-pieces")
def send_pieces():
    got = []

    def listen(ws):
        got.extend(p for p in ws.recv_streaming() if p)
        ws.send("done")

    def use(client):
        client.send(["one", "two"])
        return client.recv(timeout=10)

    return talk(listen, use) == "done" and got == ["one", "two"]


@check("send-dict")
def send_dict():
    def use(client):
        try:
            client.send({"a": 1})
        except TypeError:
            return True
        return False

    return talk(lambda ws: None, use)


@check("closed-ok")
def closed_ok():
    def use(client):
        try:
            client.recv(timeout=10)
        except websockets.exceptions.ConnectionClosedOK:
            return True
        return False

    return talk(lambda ws: None, use, stay=False)


@check("header-count")
def header_count():
    return handshake(*many(100)) and not handshake(*many(200))


@check("agent")
def agent():
    text = talk(tell_agent, lambda client: client.recv(timeout=10))
    return re.fullmatch(r"Python/[\d.]+\S* websockets/[\d.]+\S*", text) is not None


@check("agent-none")
def agent_none():
    def use(client):
        return client.recv(timeout=10)

    return talk(tell_agent, use, user_agent_header=None) == "none"
