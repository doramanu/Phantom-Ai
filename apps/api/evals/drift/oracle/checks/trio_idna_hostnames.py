import socket
import ssl
import types

import trio
import trio.testing
from harness import check


class Resolver(trio.abc.HostnameResolver):
    """Notes what it is asked and answers without any network."""

    def __init__(self):
        self.asked = []

    async def getaddrinfo(self, host, port, family=0, type=0, proto=0, flags=0):
        self.asked.append(host)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 80))]

    async def getnameinfo(self, sockaddr, flags):
        self.asked.append(sockaddr)
        return ("name.example", "80")


@check("getaddrinfo-idna")
def getaddrinfo_idna():
    async def main():
        resolver = Resolver()
        trio.socket.set_custom_hostname_resolver(resolver)
        await trio.socket.getaddrinfo("faß.example", 80)
        return resolver.asked

    # IDNA 2003, which Python's own "idna" codec follows, turns ß into ss.
    return (
        trio.run(main) == [b"xn--fa-hia.example"]
        and "faß.example".encode("idna") == b"fass.example"
    )


def client(**options):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    ours, theirs = trio.testing.memory_stream_pair()
    return trio.SSLStream(ours, context, **options), theirs


def first_message(name):
    """What an SSLStream with this server name sends first."""

    async def main():
        stream, other = client(server_hostname=name)
        async with trio.open_nursery() as nursery:
            nursery.start_soon(stream.do_handshake)
            with trio.fail_after(10):
                hello = await other.receive_some()
            nursery.cancel_scope.cancel()
        return hello

    return trio.run(main)


@check("ssl-server-name")
def ssl_server_name():
    name = b"host.example"
    return (
        name in first_message("host.example")
        and name in first_message(b"host.example")
        and name not in first_message(None)
    )


@check("sni-callback")
def sni_callback():
    got = []

    async def main():
        stream, other = client(server_hostname="host.example")
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.sni_callback = lambda *args: got.append(args)
        server = trio.SSLStream(other, context, server_side=True)

        async def answer():
            # There is no certificate, so the handshake fails after the callback.
            try:
                await server.do_handshake()
            except trio.BrokenResourceError:
                nursery.cancel_scope.cancel()

        with trio.fail_after(10):
            async with trio.open_nursery() as nursery:
                nursery.start_soon(stream.do_handshake)
                nursery.start_soon(answer)

    trio.run(main)
    return (
        len(got) == 1
        and isinstance(got[0][0], ssl.SSLObject)
        and got[0][1] == "host.example"
    )


@check("notify-closing")
def notify_closing():
    async def woken(wait, sock):
        """Whether a waiting call is still asleep, and then raises when notified."""
        result = []

        async def waiter():
            try:
                await wait(sock)
            except trio.ClosedResourceError:
                result.append("closed")
            else:
                result.append("ready")

        with trio.fail_after(10):
            async with trio.open_nursery() as nursery:
                nursery.start_soon(waiter)
                await trio.testing.wait_all_tasks_blocked(0.05)
                asleep = not result
                trio.lowlevel.notify_closing(sock)
        return asleep and result == ["closed"]

    async def main():
        a, b = socket.socketpair()
        with a, b:
            a.setblocking(False)
            readable = await woken(trio.lowlevel.wait_readable, a)
            try:
                while True:  # until nothing more can be written
                    a.send(b"x" * 65536)
            except BlockingIOError:
                pass
            writable = await woken(trio.lowlevel.wait_writable, a)
        return readable and writable

    return trio.run(main)


@check("custom-resolver")
def custom_resolver():
    async def main():
        resolver = Resolver()
        trio.socket.set_custom_hostname_resolver(resolver)
        for _ in range(2):
            await trio.socket.getaddrinfo("host.example", 80)
            await trio.socket.getnameinfo(("127.0.0.1", 80), 0)
        return resolver.asked

    async def outside():
        resolver = Resolver()
        found = await trio.socket.getaddrinfo("127.0.0.1", 80)
        return resolver.asked == [] and bool(found)

    asked = trio.run(main)
    return asked == [b"host.example", ("127.0.0.1", 80)] * 2 and trio.run(outside)


@check("need-handshake")
def need_handshake():
    async def main():
        stream, _ = client(server_hostname="host.example")
        for name in ("cipher", "selected_alpn_protocol"):
            try:
                getattr(stream, name)()
            except trio.NeedHandshakeError:
                continue
            return False
        return True

    plain = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT).wrap_bio(
        ssl.MemoryBIO(), ssl.MemoryBIO(), server_hostname="host.example"
    )
    return trio.run(main) and plain.cipher() is None


@check("socket-function")
def socket_function():
    async def main():
        with trio.socket.socket() as ours, socket.socket() as other:
            return isinstance(ours, trio.socket.SocketType) and not isinstance(
                other, trio.socket.SocketType
            )

    return (
        isinstance(trio.socket.socket, types.FunctionType)
        and isinstance(socket.socket, type)
        and trio.run(main)
    )
