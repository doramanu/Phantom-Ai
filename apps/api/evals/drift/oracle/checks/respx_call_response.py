import httpx
import respx
from harness import check
from respx.patterns import M

URL = "https://example.org/"


@check("call-history")
def call_history():
    with respx.mock:
        respx.get(URL) % 201
        response = httpx.get(URL)
        calls = list(respx.calls)
        count = respx.calls.call_count
    return (
        count == len(calls) == 1
        and isinstance(calls[0], tuple)
        and hasattr(calls[0], "_fields")
        and len(calls[0]) == 2
        and str(calls[0].request.url) == URL
        and calls[0].response.status_code == response.status_code == 201
    )


@check("call-unpacking")
def call_unpacking():
    with respx.mock:
        respx.get(URL) % 201
        respx.post(URL) % 202
        httpx.get(URL)
        httpx.post(URL)
        request, response = respx.calls.last
        earlier, first = respx.calls[-2]
        last = respx.calls.last
        return (
            (request.method, response.status_code) == ("POST", 202)
            and (earlier.method, first.status_code) == ("GET", 201)
            and last.request is request
            and last.response is response
        )


@check("m-combines")
def m_combines():
    pattern = M(host="example.org", path="/a/")

    def statuses(router):
        with router:
            urls = (
                "https://example.org/a/",
                "https://example.org/b/",
                "https://x.org/a/",
            )
            return [httpx.get(url).status_code for url in urls]

    first, second = (respx.mock(assert_all_mocked=False) for _ in range(2))
    first.route(pattern) % 201
    second.route(pattern, method="GET") % 202
    return statuses(first) == [201, 200, 200] and statuses(second) == [202, 200, 200]


@check("named-routes")
def named_routes():
    router = respx.mock(assert_all_called=False)
    home = router.get(URL, name="home")
    other = router.get("https://example.org/other/", name="other")
    with router:
        httpx.get(URL)
        return (
            router["home"] is home
            and router["other"] is other
            and router["home"].called
            and not router["other"].called
        )


@check("auto-mock")
def auto_mock():
    with respx.mock(assert_all_mocked=False) as router:
        router.get(URL) % 201
        found = [httpx.get(URL), httpx.get("https://example.org/x/"), httpx.post(URL)]
    return [r.status_code for r in found] == [201, 200, 200]


@check("iterable-effect")
def iterable_effect():
    with respx.mock:
        route = respx.get(URL)
        route.side_effect = [
            httpx.Response(404),
            httpx.ConnectError("no"),
            httpx.Response(200),
        ]
        first = httpx.get(URL).status_code
        try:
            httpx.get(URL)
        except httpx.ConnectError:
            return (first, httpx.get(URL).status_code) == (404, 200)
    return False


@check("reset-history")
def reset_history():
    with respx.mock:
        route = respx.get(URL)
        httpx.get(URL)
        before = (respx.calls.call_count, route.call_count)
        respx.reset()
        after = (respx.calls.call_count, len(respx.calls), route.call_count)
        return before == (1, 1) and after == (0, 0, 0)
