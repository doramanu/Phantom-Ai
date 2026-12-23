import json

import urllib3
from harness import check, server


def reply(request):
    if request.path == "/hop":
        return 302, {"Location": "/hop"}, b""
    size = int(request.headers.get("Content-Length") or 0)
    seen = {
        "path": request.path,
        "type": request.headers.get("Content-Type"),
        "accept": request.headers.get_all("Accept"),
        "body": request.rfile.read(size).decode(),
    }
    return 200, {"X-Reply": "yes"}, json.dumps(seen).encode()


def ask(method="GET", path="/", **kwargs):
    with server(reply) as base:
        return urllib3.request(method, base + path, **kwargs)


@check("json-type")
def json_type():
    return ask("POST", json={"a": 1}).json()["type"] == "application/json"


@check("json-own-type")
def json_own_type():
    own = {"Content-Type": "application/ld+json"}
    return ask("POST", json={}, headers=own).json()["type"] == "application/ld+json"


@check("fields-query")
def fields_query():
    return ask(fields={"arg": "value"}).json()["path"] == "/?arg=value"


@check("header-dict")
def header_dict():
    headers = urllib3.HTTPHeaderDict()
    headers.add("Accept", "application/json")
    headers.add("Accept", "text/plain")
    return ask(headers=headers).json()["accept"] == ["application/json", "text/plain"]


@check("no-retries")
def no_retries():
    return ask(path="/hop", retries=False).status == 302


@check("too-many")
def too_many():
    policy = urllib3.Retry(redirect=2, raise_on_redirect=False)
    return ask(path="/hop", retries=policy).status == 302


@check("reader")
def reader():
    with server(lambda request: (200, {}, b"abcdefgh")) as base:
        response = urllib3.request("GET", base, preload_content=False)
        return response.read(4) == b"abcd" and response.read(4) == b"efgh"
