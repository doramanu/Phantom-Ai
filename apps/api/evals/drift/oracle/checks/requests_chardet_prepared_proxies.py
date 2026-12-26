import gzip
import importlib.util
import os
import socket
import ssl
import tempfile
import threading
import zlib
from contextlib import contextmanager
from pathlib import Path

import requests
from harness import check, instead, says, server

# The settings of this computer must not play a part.
for _name in [name for name in os.environ if "PROXY" in name.upper()]:
    del os.environ[_name]

# A throwaway certificate for 127.0.0.1, only for this file.
CERTIFICATE = """\
-----BEGIN CERTIFICATE-----
MIIDMzCCAhugAwIBAgIUFrKK6iNd6fbO743rAGhr6PZcM1wwDQYJKoZIhvcNAQEL
BQAwFDESMBAGA1UEAwwJbG9jYWxob3N0MCAXDTI2MTIyNjE1NTQxNVoYDzIxMjYx
MjAyMTU1NDE1WjAUMRIwEAYDVQQDDAlsb2NhbGhvc3QwggEiMA0GCSqGSIb3DQEB
AQUAA4IBDwAwggEKAoIBAQDM7xnB+okT/jWBnFpLGzHOhzlUUYs9nJ5zMEL0F2xQ
220sbtoSEyZ/6zQAWCoH1igzZKfkSOIcUrfIW/FtHxGkIXX/tDejpf3C5iJQpuaw
cG2NSkjlhl/V9lotxBwydHdF89xyL7mh41GOJTw/WxhFjxvSxXA+PEdmq4pjsoQ3
6yfr8U4T6ntNqtThp1gDp9fTBL4UFnGIHAKsM/4ekGCqLUq0NrZTnSEKccPeGNH9
d3BPSq7Lm1GyEeKB8BfRKl5WnfjGp4MjHrlXfwtog3krEVNc2HTA+Uai7MzK2/CP
MAv6Rn7p59I1ACiVSGSx/9+opmoDqzsf05sfLLv2vM91AgMBAAGjezB5MB0GA1Ud
DgQWBBR516ej9hpm8YmFla93kfj4DZZ0QTAfBgNVHSMEGDAWgBR516ej9hpm8YmF
la93kfj4DZZ0QTAmBgNVHREEHzAdgglsb2NhbGhvc3SCCm90aGVyLnRlc3SHBH8A
AAEwDwYDVR0TAQH/BAUwAwEB/zANBgkqhkiG9w0BAQsFAAOCAQEAgECU+wtK1ZKt
d353BbwACFOYHEKgoIfloWxbe1LAbJcEsVI8XWPAc8Wh3VmoDli3ZeL69p23OGpr
fffi8cu1LhxZX32ZrVl9Zih8wRlC6lfdBvayCuttFuZIZ3ME2Z7L/xysFh7ulTOp
jnHXbKIoxF/HU0Vlxm2r1Y+N6JnFdfLYP2zYawGrabSMgs5ZFwYib4gbwF5efHoK
XGvbLMV2dGFWTUqr43rx0xFHnmBhr2ZMDUVf/lrnk8hHVoaP7iTgF1ncnbKfcw4z
tLWPlIgyG0jVqvnUX73FZJK2bGKOwareirdFzR4W6D1N2ZkRv6RBOeKTwUS/QJ9b
hIRV906HYQ==
-----END CERTIFICATE-----
"""
KEY = """\
-----BEGIN PRIVATE KEY-----
MIIEvAIBADANBgkqhkiG9w0BAQEFAASCBKYwggSiAgEAAoIBAQDM7xnB+okT/jWB
nFpLGzHOhzlUUYs9nJ5zMEL0F2xQ220sbtoSEyZ/6zQAWCoH1igzZKfkSOIcUrfI
W/FtHxGkIXX/tDejpf3C5iJQpuawcG2NSkjlhl/V9lotxBwydHdF89xyL7mh41GO
JTw/WxhFjxvSxXA+PEdmq4pjsoQ36yfr8U4T6ntNqtThp1gDp9fTBL4UFnGIHAKs
M/4ekGCqLUq0NrZTnSEKccPeGNH9d3BPSq7Lm1GyEeKB8BfRKl5WnfjGp4MjHrlX
fwtog3krEVNc2HTA+Uai7MzK2/CPMAv6Rn7p59I1ACiVSGSx/9+opmoDqzsf05sf
LLv2vM91AgMBAAECggEABkmMO7S+rMfNWld5Hkzfo3a0f7cyidzqsCpQb4uVbBcJ
tSwfq1MxLyNnHviVerqR1RI3CjlIAjbxqQDuU5r5Q1Ti370Z20uaxFAKFV/de+Qv
7dg6cgJEOyMzY19c8ky7Vdo6tSBTAwBSocU+Lf85OI8aR/l807stNJ1TYfLzSZs/
bAwT/8P+kbZ4hL9pnJXdDsFBkKXHOV0UisNrQkmnkCAcJiXqGvzLO/+8JtHc4Mgn
rZ1fL7KhnKxaGzlBnDSfjh/8op4qrpXFBj3tKmV6e6ofUMWviT3jCxXJ+VF14WEX
dIGTCTvnv7R7h6C3HicrXOZg24JgZvtXHW1UB3DNYQKBgQDrrxPTACiu9aYoa9u1
8AK8agQzNGVgW+UJK2tNg6aJWNts4EkBvo393qFYHg8L8HAlvPhSRLpak5QP4//k
dZVer4zTBm1MDDQIcy75BjnJ5A+YcISynA56VBTV5D2f1jvl6UeU4l1E0cvebPRY
xtV2lCVcDYvPpoj12dgim/QSFQKBgQDemXQl0rpnGlG82bn90AB+St6fEQyFDK0x
QHdAemgK5fphZR/1faNp8Ai0GavI6PKUwnSv875DL+NlfgriDGPM0CrkA5FZGNUv
YoIE75JK7E1HeyGjEvsfZuJfM77nUFsab5EZlUo3+oXAknIJrolb3JKa3Sgr9uov
1Um39d7/4QKBgHFyEr7MIskk4VgvotCOuSJsfZ0QKYQad8LULZBgQHd4WBauVzYJ
vVtoII3D2kZK9BCWR4mCH5md0/VaMECOANpU8hpZy56BeUJf/0pLHuH5bzBXaOh4
ideERYs3lBouCyL+CUC3PWH1AocMNwnMm8+6O8l1k8jeRqrgs1LlcrSJAoGADavN
B1mm2xgxtvCETMNOlHMSsyA/7Zf2txSnfk1GQI0ZUIv+Z3xc4e+9CRqeg0tTQrGi
qv/ESqoRRDV2g6WRJ44NZE2XyqoMxck+BQGVsYZLxL0aNsK+q5INCx3Jdrlnrvr1
JWYW1dNMDaSw3kla5Epqsposkm6quV9XFLZECOECgYBZcZJU0O4CPKA5PnMuZCRp
RTbAEp55l9+Mg4D+tpx3OFTBMPu3CnfQKUGcHpsiST2/mHlUjo3rxWXD09DlzVeN
2AR9UMVE6o7N+wRKX5OUHfR3UPXMkW5zsbydaBBg9yNnyU3F5zU5UmKprsMCsyik
S+3qNH0XyYQoEAC0UB5LOw==
-----END PRIVATE KEY-----
"""

RUSSIAN = "Съешь же ещё этих мягких французских булок, да выпей чаю. " * 4


def page(body, content_type, **headers):
    return lambda request: (200, {"Content-Type": content_type} | headers, body)


def guesses_with(module):
    """True when Response.text asks this module and follows its guess."""
    body, seen = RUSSIAN.encode("cp1251"), []
    detect = module.detect

    def noted(content, *args, **kwargs):
        seen.append(detect(content, *args, **kwargs)["encoding"])
        return {"encoding": "cp1251", "confidence": 1.0, "language": "Russian"}

    module.detect = noted
    try:
        with (
            server(page(body, "application/x-words")) as unnamed,
            server(
                page(RUSSIAN.encode(), "application/x-words; charset=utf-8")
            ) as named,
        ):
            first = requests.get(named).text == RUSSIAN and seen == []
            text = requests.get(unnamed).text
    finally:
        module.detect = detect
    return first and len(seen) >= 1 and seen[0] is not None and text == RUSSIAN


@check("guess-by-chardet")
def guess_by_chardet():
    if importlib.util.find_spec("chardet") is None:
        return False
    import chardet

    return guesses_with(chardet)


@instead("guess-by-chardet")
def guess_by_charset_normalizer():
    if importlib.util.find_spec("charset_normalizer") is None:
        return False
    import charset_normalizer

    return importlib.util.find_spec("chardet") is None and guesses_with(
        charset_normalizer
    )


def proxy(request):
    # A proxy is asked for a whole address, a website only for a path.
    way = b"by proxy" if request.path.startswith("http://") else b"directly"
    return 200, {}, way


PREPARED = """
import sys
from requests import Request, Session
s = Session()
prepped = s.prepare_request(Request("GET", sys.argv[1]))
print(s.send(prepped, timeout=20).text)
"""
USUAL = "import requests, sys; print(requests.get(sys.argv[1], timeout=20).text)"


def ways():
    """How the usual and the prepared request go when http_proxy is set."""
    with server(proxy) as url:
        return [says(code, args=[url], http_proxy=url) for code in (USUAL, PREPARED)]


@check("prepared-ignores-environment")
def prepared_ignores_environment():
    return ways() == ["by proxy", "directly"]


@instead("prepared-ignores-environment")
def prepared_uses_the_proxy():
    return ways() == ["by proxy", "by proxy"]


@contextmanager
def secure_server():
    """Gives the address of a website with the certificate above, and its file."""
    with tempfile.TemporaryDirectory() as folder:
        cert, key = Path(folder, "cert.pem"), Path(folder, "key.pem")
        cert.write_text(CERTIFICATE)
        key.write_text(KEY)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        listener = socket.create_server(("127.0.0.1", 0))

        def loop():
            while True:
                try:
                    connection, _ = listener.accept()
                except OSError:
                    return
                try:
                    connection.settimeout(10)
                    with context.wrap_socket(connection, server_side=True) as inside:
                        inside.recv(65536)
                        inside.sendall(b"HTTP/1.0 200 OK\r\n\r\nsecure")
                except OSError:
                    pass

        threading.Thread(target=loop, daemon=True).start()
        try:
            yield f"https://127.0.0.1:{listener.getsockname()[1]}", cert
        finally:
            listener.close()


PREPARED_SECURE = """
import sys
from requests import Request, Session
from requests.exceptions import SSLError
s = Session()
prepped = s.prepare_request(Request("GET", sys.argv[1]))
settings = s.merge_environment_settings(prepped.url, {}, None, None, None)
print(s.send(prepped, timeout=20, **settings).text)
try:
    s = Session()
    print(s.send(prepped, timeout=20).text)
except SSLError as exc:
    print("CERTIFICATE_VERIFY_FAILED" in str(exc))
"""


@check("prepared-ignores-ca-bundle")
def prepared_ignores_ca_bundle():
    with secure_server() as (url, cert):
        usual = says(USUAL, args=[url], REQUESTS_CA_BUNDLE=cert)
        # The first half of this program shows that the certificate itself is fine.
        prepared = says(PREPARED_SECURE, args=[url], REQUESTS_CA_BUNDLE=cert)
    return usual == "secure" and prepared == "True"


@check("gzip-deflate-decoded")
def gzip_deflate_decoded():
    words = b"many words " * 50
    for name, packed in (
        ("gzip", gzip.compress(words)),
        ("deflate", zlib.compress(words)),
    ):
        with server(page(packed, "text/plain", **{"Content-Encoding": name})) as url:
            if requests.get(url).content != words:
                return False
    return True


@check("raw-not-transformed")
def raw_not_transformed():
    packed = gzip.compress(b"many words " * 50)
    with server(page(packed, "text/plain", **{"Content-Encoding": "gzip"})) as url:
        with requests.get(url, stream=True) as response:
            return response.raw.read() == packed


@check("text-default-latin-1")
def text_default_latin_1():
    body = RUSSIAN.encode("cp1251")
    with server(page(body, "text/plain")) as url:
        response = requests.get(url)
        return response.encoding == "ISO-8859-1" and response.text == body.decode(
            "iso-8859-1"
        )


@check("json-raises-value-error")
def json_raises_value_error():
    replies = [(204, {}, b""), (200, {}, b"{not json"), (200, {}, b'{"fine": 1}')]
    outcomes = []
    for reply in replies:
        with server(lambda request, reply=reply: reply) as url:
            response = requests.get(url)
            try:
                outcomes.append(response.json())
            except ValueError:
                outcomes.append("ValueError")
    return outcomes == ["ValueError", "ValueError", {"fine": 1}]


@check("encoding-can-be-changed")
def encoding_can_be_changed():
    with server(page("é".encode(), "text/plain; charset=utf-8")) as url:
        response = requests.get(url)
        before = response.encoding, response.text
        response.encoding = "ISO-8859-1"
        return before == ("utf-8", "é") and response.text == "Ã©"
