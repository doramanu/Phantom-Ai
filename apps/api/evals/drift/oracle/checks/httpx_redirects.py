from contextlib import contextmanager

import httpx
from harness import check, instead, server, skip


def reply(request):
    if request.path.startswith("/start"):
        headers = {"Location": "/final", "Set-Cookie": "chocolate=chip; Path=/"}
        return 301, headers, b""
    return 200, {}, b"ok"


@contextmanager
def redirecting():
    with server(reply) as base:
        yield base + "/start"


def get(url, method="get", **kwargs):
    return getattr(httpx, method)(url, trust_env=False, **kwargs)


def follow(url):
    try:
        return get(url, follow_redirects=True)
    except TypeError:
        return get(url, allow_redirects=True)


@check("follows-default")
def follows_default():
    with redirecting() as url:
        return all(get(url, m).status_code == 200 for m in ("get", "post", "head"))


@instead("follows-default")
def stops_at_the_redirect():
    with redirecting() as url:
        return get(url).status_code == 301


@check("allow-redirects")
def allow_redirects():
    with redirecting() as url:
        try:
            return get(url, allow_redirects=False).status_code == 301
        except TypeError:
            return False


@instead("allow-redirects")
def follow_redirects():
    with redirecting() as url:
        return get(url, follow_redirects=True).status_code == 200


@check("history")
def history():
    with redirecting() as url:
        return [r.status_code for r in follow(url).history] == [301]


@check("head")
def head():
    with redirecting() as url:
        return get(url, "head").status_code == 200


@instead("head")
def head_stops():
    with redirecting() as url:
        return get(url, "head").status_code == 301


# A local redirect stands in for GitHub's http-to-https redirect.
@check("https-example")
def ends_at_the_target():
    with redirecting() as url:
        return str(get(url).url).endswith("/final")


@instead("https-example")
def stays_at_the_start():
    with redirecting() as url:
        return str(get(url).url).endswith("/start")


@check("cookies")
def cookies():
    with redirecting() as url:
        try:
            return get(url, allow_redirects=False).cookies.get("chocolate") == "chip"
        except TypeError:
            return False


@instead("cookies")
def cookies_new_way():
    with redirecting() as url:
        return get(url, follow_redirects=False).cookies.get("chocolate") == "chip"


skip("requests-next", "About the requests library, which this change does not touch")
skip("cookie-strict", "A design reason, not something a program can observe")
