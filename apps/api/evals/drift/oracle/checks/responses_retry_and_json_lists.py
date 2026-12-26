import re
from importlib.metadata import requires

import requests
import responses
from harness import check, instead, server
from responses import matchers, registries
from urllib3.util import Retry

URL = "https://mocked.example/api"


def lowest_requests():
    """The lowest version of requests that an installer may put next to this package."""
    (line,) = [r for r in requires("responses") if re.match(r"requests\b", r)]
    return re.search(r">=\s*([\d.]+)", line).group(1)


@check("requests-minimum")
def requests_minimum():
    return lowest_requests() == "2.0"


@instead("requests-minimum")
def requests_minimum_now():
    return lowest_requests() == "2.22.0"


@check("retry-ordered")
def retry_ordered():
    @responses.activate(registry=registries.OrderedRegistry)
    def run():
        rsps = [responses.get(URL, body="Error", status=500) for _ in range(3)]
        rsps.append(responses.get(URL, body="OK", status=200))
        session = requests.Session()
        retry = Retry(total=4, backoff_factor=0.01, status_forcelist=[500])
        session.mount("https://", requests.adapters.HTTPAdapter(max_retries=retry))
        status = session.get(URL).status_code
        return status == 200 and [r.call_count for r in rsps] == [1, 1, 1, 1]

    return run()


def refused(send):
    try:
        send()
    except requests.ConnectionError:
        return True
    return False


@check("json-matcher")
def json_matcher():
    data = {"page": {"name": "first", "type": "json"}}
    with responses.RequestsMock() as rsps:
        rsps.post(URL, body="one", match=[matchers.json_params_matcher(data)])
        return requests.post(URL, json=data).text == "one" and refused(
            lambda: requests.post(URL, json={"page": {"name": "second"}})
        )


class CustomRegistry(registries.FirstMatchRegistry):
    pass


@check("registry-after-test")
def registry_after_test():
    seen = []

    @responses.activate(registry=CustomRegistry)
    def run():
        seen.append(type(responses.mock.get_registry()))

    run()
    after = type(responses.mock.get_registry())
    return seen == [CustomRegistry] and after is registries.FirstMatchRegistry


def real(handler):
    return 200, {"Content-Type": "text/plain"}, b"real"


@check("passthrough-response")
def passthrough_response():
    with server(real) as base, responses.RequestsMock() as rsps:
        rsps.add(responses.PassthroughResponse("GET", base + "/open"))
        rsps.add("GET", base + "/mock", body="mocked")
        return (
            requests.get(base + "/open").text == "real"
            and requests.get(base + "/mock").text == "mocked"
        )


@check("passthrough-attribute")
def passthrough_attribute():
    with server(real) as base, responses.RequestsMock() as rsps:
        response = responses.Response("GET", base + "/", body="not used")
        response.passthrough = True
        rsps.add(response)
        return requests.get(base + "/").text == "real"


@check("no-match-error")
def no_match_error():
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        rsps.get(URL, body="x")
        return refused(lambda: requests.get(URL + "/other"))


@check("call-count")
def call_count():
    with responses.RequestsMock() as rsps:
        plain = rsps.get(URL, match=(matchers.query_param_matcher({}),))
        hello = rsps.get(URL, match=(matchers.query_param_matcher({"a": "b"}),))
        for query in ("", "", "?a=b"):
            requests.get(URL + query)
        return (plain.call_count, hello.call_count) == (2, 1)
