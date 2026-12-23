import asyncio
import re

import httpx
import pytest
from packaging.version import Version

from app.services.guides import new_releases as module
from app.services.guides import packages
from app.services.guides.new_releases import (
    LookError,
    Release,
    newer,
    notes_by_version,
    npm_repository,
    repository,
)

UP, GONE = [{"yanked": False}], [{"yanked": True}]


def test_only_normal_newer_releases_in_the_right_order():
    files = {
        "1.10.0": UP,
        "1.9.0": UP,
        "2.0.0rc1": UP,
        "1.11.0": GONE,
        "1.12.0": [],
        "1.8.0": UP,
        "strange": UP,
    }
    assert newer(files, "1.8.0") == ["1.9.0", "1.10.0"]


@pytest.mark.parametrize(
    ("info", "expected"),
    [
        ({"project_urls": {"Source": "https://github.com/a/b"}}, ("a", "b")),
        ({"home_page": "http://www.github.com/a/b.git"}, ("a", "b")),
        (
            {
                "project_urls": {
                    "Funding": "https://github.com/sponsors/a",
                    "Changelog": "https://github.com/a/b.c/blob/main/x.md",
                }
            },
            ("a", "b.c"),
        ),
        ({"project_urls": {"Source": "https://evil.test/github.com/a/b"}}, None),
        ({"project_urls": None, "home_page": None}, None),
    ],
)
def test_the_repository(info, expected):
    assert repository(info) == expected


def test_notes_belong_to_the_right_package_and_version():
    rows = [
        {"tag_name": "v1.2.0", "body": "two\r\nlines"},
        {"tag_name": "1.3", "body": "three"},
        {"tag_name": "my-pkg==1.4.0", "body": "four"},
        {"tag_name": "other-pkg-1.5.0", "body": "not ours"},
        {"tag_name": "v1.6.0", "body": "draft", "draft": True},
        {"tag_name": "v1.7.0", "body": None},
        {"tag_name": "nightly", "body": "x"},
    ]
    assert notes_by_version(rows, "My_Pkg") == {
        Version("1.2.0"): "two\nlines",
        Version("1.3.0"): "three",
        Version("1.4.0"): "four",
    }


@pytest.fixture
def web(monkeypatch):
    state = {"asked": []}
    pages = {
        "/pypi/httpx/json": {
            "info": {"project_urls": {"Source": "https://github.com/encode/httpx"}},
            "releases": {"0.19.0": UP, "0.20.0": UP, "0.20.1": UP},
        },
        "/repos/encode/httpx/releases": [{"tag_name": "0.20.0", "body": "Off."}],
        "/@scope%2Fkit": {
            "versions": {"1.9.0": {}, "1.10.0": {}, "2.0.0": {}, "2.0.1-beta.1": {}}
        },
        "/@scope%2Fkit/latest": {
            "repository": {"type": "git", "url": "git+https://github.com/a/many.git"}
        },
        "/repos/a/many/releases": [
            {"tag_name": "@scope/kit@2.0.0", "body": "Two."},
            {"tag_name": "@scope/other@1.10.0", "body": "Not ours."},
        ],
    }

    def answer(request):
        state["asked"].append(request)
        if "status" in state:
            return httpx.Response(state["status"])
        if "raw" in state:
            return httpx.Response(200, content=state["raw"])
        page = pages.get(request.url.raw_path.decode().split("?")[0])
        if request.url.host == "api.github.com" and "many" in state:
            page = state["many"].get(int(request.url.params["page"]), [])
        return httpx.Response(200, json=page) if page else httpx.Response(404)

    client = httpx.AsyncClient
    monkeypatch.setattr(
        module.httpx,
        "AsyncClient",
        lambda **kw: client(transport=httpx.MockTransport(answer), **kw),
    )
    return state


def test_releases_with_and_without_notes(web):
    found = asyncio.run(module.releases_since("httpx", "0.19.0"))
    assert found == [Release("0.20.0", "Off."), Release("0.20.1", "")]
    assert {r.url.host for r in web["asked"]} == {"pypi.org", "api.github.com"}
    assert not any("authorization" in r.headers for r in web["asked"])


def test_exists(web):
    assert asyncio.run(module.exists("httpx", "0.20"))
    assert not asyncio.run(module.exists("httpx", "9.9"))
    assert not asyncio.run(module.exists("no-such-package", "1.0"))


def test_problems_are_readable(web, monkeypatch):
    for state in ({"status": 503}, {"raw": b"<html>"}):
        web |= state
        with pytest.raises(LookError):
            asyncio.run(module.releases_since("httpx", "0.19.0"))
        for key in state:
            del web[key]
    monkeypatch.setattr(module, "MAX_BYTES", 10)
    with pytest.raises(LookError, match="too large"):
        asyncio.run(module.releases_since("httpx", "0.19.0"))


# ---------- JavaScript packages ----------


@pytest.mark.parametrize("name", ["httpx", "npm:express", "npm:@scope/kit", "npm:a"])
def test_names_of_packages(name):
    assert re.search(packages.PATTERN, name)


@pytest.mark.parametrize(
    "name",
    ["npm:", "npm:-g", "npm:../x", "npm:a/b", "npm:@a", "npm:@a/-b", "npm:a b", "@a/b"]
    + ["npm:a@1", "npm:a%2Fb", "npm:a?x", "pip:a", "npm:.a"],
)
def test_what_is_not_the_name_of_a_package(name):
    assert not re.search(packages.PATTERN, name)


@pytest.mark.parametrize(
    ("where", "expected"),
    [
        ({"url": "git+https://github.com/a/express.git"}, ("a", "express")),
        ({"url": "git://github.com/a/b.js.git"}, ("a", "b.js")),
        ({"url": "git+ssh://git@github.com/a/b.git"}, ("a", "b")),
        ("git@github.com:a/b.git", ("a", "b")),
        ("github:a/b", ("a", "b")),
        ("a/b", ("a", "b")),
        ("https://github.com/a/b/tree/main/packages/c", ("a", "b")),
        ("https://gitlab.com/a/b", None),
        ("gitlab:a/b", None),
        ("https://evil.test/github.com/a/b", None),
        ({"url": None}, None),
        (None, None),
    ],
)  # fmt: skip
def test_the_repository_of_a_javascript_package(where, expected):
    assert npm_repository({"repository": where}) == expected


def test_releases_of_a_javascript_package(web):
    found = asyncio.run(module.releases_since("npm:@scope/kit", "1.9.0"))
    assert found == [Release("1.10.0", ""), Release("2.0.0", "Two.")]
    hosts = {r.url.host for r in web["asked"]}
    assert hosts == {"registry.npmjs.org", "api.github.com"}
    assert asyncio.run(module.exists("npm:@scope/kit", "2.0.0"))
    assert not asyncio.run(module.exists("npm:@scope/kit", "2.0.1-beta.1"))
    assert not asyncio.run(module.exists("npm:nothing", "1.0.0"))


def test_a_package_that_left_npm(web):
    with pytest.raises(LookError, match="no longer on npm"):
        asyncio.run(module.releases_since("npm:nothing", "1.0.0"))


def test_notes_on_later_pages_are_found(web):
    def pages_asked():
        return [r for r in web["asked"] if r.url.host == "api.github.com"]

    noise = [{"tag_name": f"v3.0.0-canary.{n}", "body": "x"} for n in range(100)]
    note = [{"tag_name": "0.20.0", "body": "a"}, {"tag_name": "0.20.1", "body": "b"}]
    web["many"] = {1: noise, 2: note + noise[:98], 3: noise}
    found = asyncio.run(module.releases_since("httpx", "0.19.0"))
    assert [r.note for r in found] == ["a", "b"]
    assert len(pages_asked()) == 2  # nothing is missing any more

    web["asked"].clear()
    web["many"] = dict.fromkeys(range(1, 50), noise)
    asyncio.run(module.releases_since("httpx", "0.19.0"))
    assert len(pages_asked()) == module.NOTE_PAGES
