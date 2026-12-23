import ssl
from importlib.metadata import metadata, version
from importlib.util import find_spec

import urllib3
from harness import check, instead, server, skip
from urllib3.util.ssl_ import create_urllib3_context


def extras():
    return metadata("urllib3").get_all("Provides-Extra")


# Found, not imported: importing it only works on a Mac.
@check("securetransport")
def securetransport():
    return find_spec("urllib3.contrib.securetransport") is not None


@instead("securetransport")
def securetransport_is_gone():
    return find_spec("urllib3.contrib.securetransport") is None


@check("secure-extra")
def secure_extra():
    return "secure" in extras()


@instead("secure-extra")
def secure_extra_is_gone():
    return "secure" not in extras() and "socks" in extras()


@check("python-37")
def python_37():
    return metadata("urllib3")["Requires-Python"] == ">=3.7"


@instead("python-37")
def python_38():
    return metadata("urllib3")["Requires-Python"] == ">=3.8"


skip("getheaders", "A plan for the future, so it was not true in the old version")


@check("pyopenssl")
def pyopenssl():
    return find_spec("urllib3.contrib.pyopenssl") is not None


@check("tls12")
def tls12():
    return create_urllib3_context().minimum_version == ssl.TLSVersion.TLSv1_2


@check("brotli-extra")
def brotli_extra():
    return "brotli" in extras()


@check("three-redirects")
def three_redirects():
    hops = []

    def reply(request):
        hops.append(request.path)
        return 302, {"Location": "/again"}, b""

    with server(reply) as base:
        try:
            urllib3.request("GET", base)
        except urllib3.exceptions.MaxRetryError:
            return len(hops) == 4  # the first request and three redirects
    return bool(version("urllib3")) and False
