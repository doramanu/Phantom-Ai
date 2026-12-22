import gzip
import zlib
from importlib.metadata import requires

import brotli
import httpx
from harness import check, instead, server

RUSSIAN = (
    "Сегодня мы проверяем, как программа читает русский текст без указания кодировки. "
    "В этом письме несколько обычных предложений, чтобы определить её было легко."
)


def plain(content, content_type="text/plain"):
    return httpx.Response(200, headers={"Content-Type": content_type}, content=content)


@check("auto-detect")
def auto_detect():
    return plain(RUSSIAN.encode("cp1251")).text == RUSSIAN


@instead("auto-detect")
def assumes_utf8():
    raw = RUSSIAN.encode("cp1251")
    return plain(raw).text == raw.decode("utf-8", errors="replace")


@check("encoding-none")
def encoding_none():
    return plain(b"hello").encoding is None


@instead("encoding-none")
def encoding_utf8():
    return plain(b"hello").encoding.lower() == "utf-8"


@check("charset-dependency")
def depends_on_charset_normalizer():
    return any(d.startswith("charset") for d in requires("httpx") if "extra" not in d)


@instead("charset-dependency")
def no_detector_installed_for_it():
    return not any("charset" in d for d in requires("httpx") if "extra" not in d)


@check("override")
def override():
    response = plain("café".encode("iso-8859-1"))
    response.encoding = "iso-8859-1"
    return response.text == "café"


@check("request-utf8")
def request_utf8():
    request = httpx.Request("POST", "http://127.0.0.1/", content="é€")
    return request.read() == "é€".encode()


@check("inspect")
def inspect():
    return plain(b"x", "text/plain; charset=iso-8859-1").encoding == "iso-8859-1"


def decoded(name, packed):
    with server(lambda _: (200, {"Content-Encoding": name}, packed)) as url:
        return httpx.get(url, trust_env=False).content == b"hello " * 20


@check("gzip")
def gzip_and_deflate():
    text = b"hello " * 20
    return decoded("gzip", gzip.compress(text)) and decoded(
        "deflate", zlib.compress(text)
    )


@check("brotli")
def brotli_supported():
    return decoded("br", brotli.compress(b"hello " * 20))
