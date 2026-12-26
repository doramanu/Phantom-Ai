import hashlib
import os
import re

import requests
from harness import check, says, server
from requests.auth import HTTPDigestAuth

# The settings of this computer must not play a part.
for _name in [name for name in os.environ if "PROXY" in name.upper()]:
    del os.environ[_name]


def steps(request):
    """/3 leads to /2, /2 to /1 and /1 to /0, where the way ends."""
    number = int(request.path.strip("/"))
    if number == 0:
        return 200, {}, f"{request.command} arrived".encode()
    return 302, {"Location": f"/{number - 1}"}, b"further"


@check("history-order")
def history_order():
    with server(steps) as url:
        end = requests.get(url + "/3")
        return (
            [r.url for r in end.history] == [url + "/3", url + "/2", url + "/1"]
            and [r.status_code for r in end.history] == [302, 302, 302]
            and all(isinstance(r, requests.Response) for r in end.history)
            and (end.url, end.status_code) == (url + "/0", 200)
        )


@check("too-many-redirects")
def too_many_redirects():
    with server(steps) as url, requests.Session() as session:
        session.max_redirects = 3
        if session.get(url + "/3").status_code != 200:
            return False
        try:
            session.get(url + "/4")
        except requests.exceptions.TooManyRedirects:
            return True
        return False


@check("head-not-redirected")
def head_not_redirected():
    with server(steps) as url:
        head = requests.head(url + "/1")
        others = [requests.get(url + "/1"), requests.post(url + "/1", data=b"x")]
        return (head.status_code, head.history) == (302, []) and all(
            r.status_code == 200 and len(r.history) == 1 for r in others
        )


def proxy(request):
    # A proxy is asked for a whole address, a website only for a path.
    if request.path.startswith("http://"):
        return 200, {}, b"by proxy: " + request.path.encode()
    return 200, {}, b"directly: " + request.path.encode()


GET = "import requests, sys; print(requests.get(sys.argv[1], timeout=20).text)"
GET_ERROR = """
import requests, sys
try:
    requests.get(sys.argv[1], timeout=20)
except requests.exceptions.ProxyError:
    print("proxy was asked for a tunnel")
"""


@check("proxy-environment")
def proxy_environment():
    site = "http://site.test/a"
    with server(proxy) as url:
        by_http = says(GET, args=[site], http_proxy=url)
        by_all = says(GET, args=[site], all_proxy=url)
        own = says(GET, args=[url + "/a"], http_proxy=url)
        excepted = says(GET, args=[url + "/a"], http_proxy=url, no_proxy="127.0.0.1")
        # This proxy knows no tunnels, so the request to it fails.
        https = says(GET_ERROR, args=["https://site.test/a"], https_proxy=url)
    return (
        by_http == by_all == f"by proxy: {site}"
        and own == f"by proxy: {url}/a"
        and excepted == "directly: /a"
        and https == "proxy was asked for a tunnel"
    )


@check("proxy-scheme-host-key")
def proxy_scheme_host_key():
    with server(proxy) as site, server(lambda r: (200, {}, b"special")) as special:
        proxies = {"http": site, "http://one.test": special}

        def get(url):
            return requests.get(url, proxies=proxies).text

        return (
            get("http://one.test/a") == get("http://one.test:8080/b") == "special"
            and get("http://two.test/a") == "by proxy: http://two.test/a"
            and get("http://sub.one.test/a") == "by proxy: http://sub.one.test/a"
        )


@check("proxies-argument")
def proxies_argument():
    with server(proxy) as url, requests.Session() as session:
        first = session.get(url + "/a", proxies={"http": url}).text
        second = session.get(url + "/a").text
        return first == f"by proxy: {url}/a" and second == "directly: /a"


def md5(text):
    return hashlib.md5(text.encode(), usedforsecurity=False).hexdigest()


def digest_site(request):
    """Lets in only "user" with the password "pass", by the rules of RFC 2617."""
    sent = request.headers.get("Authorization", "")
    given = dict(re.findall(r'(\w+)="?([^",]+)"?', sent.removeprefix("Digest ")))
    if sent.startswith("Digest "):
        secret = md5("user:here:pass")
        what = md5(f"{request.command}:{request.path}")
        parts = [secret, "abc123", given["nc"], given["cnonce"], "auth", what]
        if given["response"] == md5(":".join(parts)):
            return 200, {}, b"welcome"
    challenge = 'Digest realm="here", nonce="abc123", qop="auth", algorithm=MD5'
    return 401, {"WWW-Authenticate": challenge}, b""


@check("digest-auth")
def digest_auth():
    with server(digest_site) as url:
        page = url + "/secret"
        right = requests.get(page, auth=HTTPDigestAuth("user", "pass"))
        wrong = requests.get(page, auth=HTTPDigestAuth("user", "word"))
        basic = requests.get(page, auth=("user", "pass"))
        codes = [r.status_code for r in (right, wrong, basic)]
        return codes == [200, 401, 401] and right.text == "welcome"


@check("params-not-persisted")
def params_not_persisted():
    def echo(request):
        cookie = request.headers.get("Cookie", "none")
        extra = request.headers.get("X-Test", "none")
        return 200, {}, f"{request.path} {cookie} {extra}".encode()

    with server(echo) as url, requests.Session() as session:
        first = session.get(
            url + "/a",
            cookies={"from-my": "browser"},
            headers={"X-Test": "yes"},
            params={"q": "1"},
        )
        second = session.get(url + "/a")
        return first.text == "/a?q=1 from-my=browser yes" and (
            second.text == "/a none none"
        )
