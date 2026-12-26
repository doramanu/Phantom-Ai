import base64
import contextlib
import socket
import ssl
import tempfile
import threading
from pathlib import Path

import httpcore
from harness import check

LIMITS = {"timeout": {"connect": 10, "read": 10, "write": 10, "pool": 10}}
OK = b"HTTP/1.1 200 OK\r\nContent-Length: 4\r\nConnection: close\r\n\r\n"

# A throwaway certificate for the made-up name service.test, only for this file.
CERTIFICATE = """\
-----BEGIN CERTIFICATE-----
MIIDKjCCAhKgAwIBAgIUZvH2ArE4L7m+QqC+aWiw8k9Xa44wDQYJKoZIhvcNAQEL
BQAwFzEVMBMGA1UEAwwMc2VydmljZS50ZXN0MCAXDTI2MTIyNjE1NTY1OVoYDzIx
MjYxMjAyMTU1NjU5WjAXMRUwEwYDVQQDDAxzZXJ2aWNlLnRlc3QwggEiMA0GCSqG
SIb3DQEBAQUAA4IBDwAwggEKAoIBAQDAawmhL5IWgdzXSB5fYC9mB+YRnMSMPHYS
xdXvq8QPFRIayksNcb65/1o9lKyxxz9Co+1AhmbBWX12aVVccHByG1ZrIht5N6am
yZk7iwl6MJ+E3jg6OhEgYXU0dAsryeAfgZ1bAce1u5dJ79GV3Vj1RDULwkEr+TsM
k1YlyLYdAPwrVDbLDBxF16Y9hCvg5ivFoEK58FdoMi/YkvRjY1wP2OvkdT16Nkq8
JhV25D08QPJimb59ozvptzZv56Mfd1c0FczCgFgzPiG8F4gif8xTnKq8VzsUZvLV
ZXcHcsPsZfLl3rY/exUgkJSVundEJ+sZ7Yr8m+Fr4vim6jalkOXVAgMBAAGjbDBq
MB0GA1UdDgQWBBSO0smWVrjfS/mEbxOwwKCrvwzxmDAfBgNVHSMEGDAWgBSO0smW
VrjfS/mEbxOwwKCrvwzxmDAPBgNVHRMBAf8EBTADAQH/MBcGA1UdEQQQMA6CDHNl
cnZpY2UudGVzdDANBgkqhkiG9w0BAQsFAAOCAQEAWQyduReUwIDZ5wCHCmjQRlDv
p32VCL5OV6IQSGTNTSqx0Rd5RLIsFC/HUa1pFkhAuAXeHtqLUhDDBqTpkDDztltd
1b8Nye5qzj2FGR/ECgnqzk4faovkvd01oQovobu4A9wYV1q7wt78xGM/7BFTId+y
mkqPh7XmRTzau//oUDB5TN5wElvqI/IAAUmHDpaRae5LkLCWMVg707Vn21n7qtPS
A6QIyNyg8E2sS6EC6b6xmzVY1yUIoYqOrzgniPrrx037BqWsSJ1nBel1MrKE8sMC
XonVRK57SZyxG0CMVKutfUSLEzpxmxqw8neCByeTvkTea2vtoxzjPmZ2m2l0/w==
-----END CERTIFICATE-----
"""
KEY = """\
-----BEGIN PRIVATE KEY-----
MIIEvwIBADANBgkqhkiG9w0BAQEFAASCBKkwggSlAgEAAoIBAQDAawmhL5IWgdzX
SB5fYC9mB+YRnMSMPHYSxdXvq8QPFRIayksNcb65/1o9lKyxxz9Co+1AhmbBWX12
aVVccHByG1ZrIht5N6amyZk7iwl6MJ+E3jg6OhEgYXU0dAsryeAfgZ1bAce1u5dJ
79GV3Vj1RDULwkEr+TsMk1YlyLYdAPwrVDbLDBxF16Y9hCvg5ivFoEK58FdoMi/Y
kvRjY1wP2OvkdT16Nkq8JhV25D08QPJimb59ozvptzZv56Mfd1c0FczCgFgzPiG8
F4gif8xTnKq8VzsUZvLVZXcHcsPsZfLl3rY/exUgkJSVundEJ+sZ7Yr8m+Fr4vim
6jalkOXVAgMBAAECggEAOU7n5FDlwrxUyO2a1i8wjsPlevNk+pt7UyYHDMXss81D
wiTj65IoCv+JofOo553/Mlrea6xb6FQ98Ml4efqnEuUffPMAmb7AbMZ4U+qaHQFk
UU9aEcV/mlRMcx3owdbzYI7bDeLe1zqS2ZuKoYb2Wr5AykrF3FHzi1BKhSBdVQ+U
R/zipNZfNHgIVACyVW2kIwPwC9hhJVsv4nEMWS1BZQs8dAbUY5MXnbH8pVTYwNHD
crgxLG4C3fvo5I9JOGW7JSMMRfIbTZA/qEmZnjxoiLEGfVy/M5V6HUzXDpJNP+5d
kvzwP9jNoVy4orJNm6Ppj8FjrWnJnKHF6MjwvTClVQKBgQDzR29nMdmxATfUQlsr
R1uq4tjjson6V66OF24gv3TWZVEB8PcGaYDMDrNqOOPT/83H8tIQr1huvs3F+ozm
NcZf5h+UttbZGTh6WMlc/XkqlmVb7Z54xoBp+65gIGLqtHn0W+l+D7hEWvOhNgYw
Ud0ekEKaQKzfxjRyqJdjPMNYfwKBgQDKesV/Af0u1ZKnrvIzoVhUXQ2NESA8R4du
oqobwlamr9WaZxNYXCs3ZeHbZdpZWDi4TMQ7ISctEVOcO0bpCYydtvzS34zIl3od
rpj+R2at1+YK0z5RsN+t3XeATk1FOI5yzXFyGA+MMG8B4xvEWAIz03tkKmK5N+Mw
F9x6fC63qwKBgQCZkp+9uhddCJLQuG7K/Ener0MRQhSd5xn28s1/eLzt1plzq0SV
VKaMqj8SMAWKP7IMpbl79OTTTDmj381wScQHp8KJ433vIF+pxEChJhWGD9i+Vlsy
jMRlow5p+ifXV8SgwCC+hnfhFrUzMGJpwFPgxlp0+5zlyj4znz+p0qLSSwKBgQCJ
NCJKCxX+O3jSKakztTw+hoOdOKKoViv+mzk78Dd5YiMTKo+gS2x5cI9YdS89ZZuh
v1slWjTKxDfs4PoPBYqEgK/XUOZ8MrDsFhjUDZwVZvwaD8Tl5D3d+fl1NxoDMuzL
/EzIbGd0rok6NSPmq2Bqr/6oBFS7f5RyTWj4ktexWwKBgQDPWUDNPZAcc8dgVvQU
xBIvlodvJDwCi4wnEjMyQpIWLqPy2JHhf1LM4hm6SFpURpl9vGBRP2vkXvc/Csat
Vr09wkJVobGzKrOIZholALMYwvJ2uAFj6cAva3lCYoZrUK40+hfH3ShaVBREQzaK
ap+norPdQ5PMwGE7JDeeSeCccA==
-----END PRIVATE KEY-----
"""


@contextlib.contextmanager
def certificate():
    """The path of the certificate, and a TLS context for a server that shows it."""
    with tempfile.TemporaryDirectory() as folder:
        cert, key = Path(folder, "cert.pem"), Path(folder, "key.pem")
        cert.write_text(CERTIFICATE)
        key.write_text(KEY)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        context.set_alpn_protocols(["h2", "http/1.1"])
        yield str(cert), context


@contextlib.contextmanager
def listen(serve):
    """serve(connection) handles each connection. Gives the port."""
    listener = socket.create_server(("127.0.0.1", 0))

    def one(connection):
        with connection, contextlib.suppress(OSError):
            connection.settimeout(10)
            serve(connection)

    def loop():
        with contextlib.suppress(OSError):
            while True:
                connection, _ = listener.accept()
                threading.Thread(target=one, args=(connection,), daemon=True).start()

    threading.Thread(target=loop, daemon=True).start()
    try:
        yield listener.getsockname()[1]
    finally:
        listener.close()


def head(connection):
    data = b""
    while b"\r\n\r\n" not in data:
        part = connection.recv(4096)
        if not part:
            break
        data += part
    return data


def proxy(seen, tls=None):
    """A proxy that writes down what it is asked. It answers forwarded requests with
    b"fwd!" and plays the far end of a tunnel itself, answering b"tunl"."""

    def serve(connection):
        asked = head(connection)
        seen.append(asked)
        if not asked.startswith(b"CONNECT "):
            connection.sendall(OK + b"fwd!")
            return
        connection.sendall(b"HTTP/1.1 200 OK\r\n\r\n")
        with tls.wrap_socket(connection, server_side=True) as inside:
            seen.append(head(inside))
            inside.sendall(OK + b"tunl")

    return serve


def verify_error(url, **options):
    """True when the request fails because the certificate is not trusted."""
    try:
        with httpcore.HTTPProxy(**options) as http:
            http.request("GET", url, extensions=LIMITS)
    except httpcore.ConnectError as exc:
        return "CERTIFICATE_VERIFY_FAILED" in str(exc)
    return False


@check("proxy-only-http11")
def proxy_only_http11():
    # Even a pool that may only speak HTTP/2 talks HTTP/1.1 to the proxy.
    seen = []
    with certificate() as (cert, tls), listen(proxy(seen, tls)) as port:
        address = f"http://127.0.0.1:{port}"
        for versions in ({"http2": True}, {"http1": False, "http2": True}):
            trusted = ssl.create_default_context(cafile=cert)
            with httpcore.HTTPProxy(address, ssl_context=trusted, **versions) as http:
                http.request("GET", "http://service.test/", extensions=LIMITS)
                with contextlib.suppress(httpcore.ProtocolError, httpcore.NetworkError):
                    # The far end only knows HTTP/1.1, the proxy is asked before that.
                    http.request("GET", "https://service.test/", extensions=LIMITS)
    to_proxy = [s for s in seen if b"service.test" in s.split(b"\r\n")[0]]
    lines = [s.split(b"\r\n")[0] for s in to_proxy]
    return lines == 2 * [
        b"GET http://service.test/ HTTP/1.1",
        b"CONNECT service.test:443 HTTP/1.1",
    ]


@check("sni-hostname")
def sni_hostname():
    def serve(connection):
        with tls.wrap_socket(connection, server_side=True) as inside:
            head(inside)
            inside.sendall(OK + b"safe")

    def get(**extra):
        with httpcore.ConnectionPool(
            ssl_context=ssl.create_default_context(cafile=cert)
        ) as http:
            url = f"https://127.0.0.1:{port}/"
            return http.request("GET", url, extensions=LIMITS | extra).content

    with certificate() as (cert, tls), listen(serve) as port:
        for wrong in ({}, {"sni_hostname": "other.test"}):
            try:
                get(**wrong)
            except httpcore.ConnectError as exc:
                if "CERTIFICATE_VERIFY_FAILED" not in str(exc):
                    raise
            else:
                return False
        return get(sni_hostname="service.test") == b"safe"


class BrokenStream(httpcore.NetworkStream):
    def read(self, max_bytes, timeout=None):
        return b""

    def write(self, buffer, timeout=None):
        raise httpcore.WriteError("the other side is gone")

    def close(self):
        pass

    def get_extra_info(self, info):
        return None


class BrokenBackend(httpcore.NetworkBackend):
    def connect_tcp(self, *args, **kwargs):
        return BrokenStream()


@check("write-error")
def write_error():
    # "May be raised": with one of the two HTTP versions is enough.
    raised = []
    for versions in ({}, {"http1": False, "http2": True}):
        with httpcore.ConnectionPool(
            network_backend=BrokenBackend(), **versions
        ) as http:
            try:
                http.request("GET", "http://service.test/")
            except Exception as exc:
                raised.append(type(exc))
    return httpcore.WriteError in raised


@check("proxy-ssl-context")
def proxy_ssl_context():
    import certifi

    url = "https://service.test/"
    with certificate() as (cert, tls), listen(proxy([], tls)) as port:
        address = f"http://127.0.0.1:{port}"
        trusted = ssl.create_default_context(cafile=cert)
        with httpcore.HTTPProxy(address, ssl_context=trusted) as http:
            given = http.request("GET", url, extensions=LIMITS).content == b"tunl"
        refused = verify_error(url, proxy_url=address)
        # default_ssl_context() trusts the certificates of certifi: add ours to them.
        usual, certifi.where = certifi.where, lambda: cert
        try:
            with httpcore.HTTPProxy(address) as http:
                default = http.request("GET", url, extensions=LIMITS).content == b"tunl"
        finally:
            certifi.where = usual
        return given and refused and default


@check("forward-or-tunnel")
def forward_or_tunnel():
    seen = []
    with certificate() as (cert, tls), listen(proxy(seen, tls)) as port:
        trusted = ssl.create_default_context(cafile=cert)
        with httpcore.HTTPProxy(
            f"http://127.0.0.1:{port}", ssl_context=trusted
        ) as http:
            plain = http.request("GET", "http://service.test/a", extensions=LIMITS)
            secure = http.request("GET", "https://service.test/b", extensions=LIMITS)
    lines = [s.split(b"\r\n")[0] for s in seen]
    return (plain.content, secure.content) == (b"fwd!", b"tunl") and lines == [
        b"GET http://service.test/a HTTP/1.1",
        b"CONNECT service.test:443 HTTP/1.1",
        b"GET /b HTTP/1.1",
    ]


@check("proxy-auth-header")
def proxy_auth_header():
    seen = []
    with certificate() as (cert, tls), listen(proxy(seen, tls)) as port:
        trusted = ssl.create_default_context(cafile=cert)
        with httpcore.HTTPProxy(
            f"http://127.0.0.1:{port}", proxy_auth=("me", "word"), ssl_context=trusted
        ) as http:
            http.request("GET", "https://service.test/", extensions=LIMITS)
    line = b"proxy-authorization: basic " + base64.b64encode(b"me:word").lower()
    connect, inside = seen
    return line in connect.lower() and b"proxy-authorization" not in inside.lower()


@check("http2-off-by-default")
def http2_off_by_default():
    # The server offers HTTP/2 first. It is only chosen when the client offers it too.
    chosen = []

    def serve(connection):
        with tls.wrap_socket(connection, server_side=True) as inside:
            chosen.append(inside.selected_alpn_protocol())
            if chosen[-1] != "h2":
                head(inside)
                inside.sendall(OK + b"safe")

    with certificate() as (cert, tls), listen(serve) as port:
        for options in ({}, {"http2": True}):
            trusted = ssl.create_default_context(cafile=cert)
            with httpcore.ConnectionPool(ssl_context=trusted, **options) as http:
                with contextlib.suppress(httpcore.ProtocolError, httpcore.NetworkError):
                    http.request(
                        "GET",
                        f"https://127.0.0.1:{port}/",
                        extensions=LIMITS | {"sni_hostname": "service.test"},
                    )
    return chosen == ["http/1.1", "h2"]


@check("reason-phrase-bytes")
def reason_phrase_bytes():
    def serve(connection):
        head(connection)
        connection.sendall(b"HTTP/1.1 404 Went Fishing\r\nContent-Length: 0\r\n\r\n")

    with listen(serve) as port:
        response = httpcore.request("GET", f"http://127.0.0.1:{port}/")
    return response.extensions["reason_phrase"] == b"Went Fishing"
