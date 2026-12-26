import re

import requests
import responses
from harness import check, says, server

URL = "http://mocked.example/api"


def real(handler):
    return 200, {"Content-Type": "text/plain"}, b"real " + handler.path.encode()


def unreachable(url):
    """True when responses refused the request because nothing matched."""
    try:
        requests.get(url)
    except requests.ConnectionError as exc:
        return "Connection refused by Responses" in str(exc)
    return False


RESET = """
import requests, responses
URL = "http://mocked.example/api"
with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
    rsps.add("GET", URL, body="one")
    rsps.add("POST", URL, body="two")
    before = len(rsps.registered())
    rsps.reset()
    try:
        requests.get(URL)
        refused = False
    except requests.ConnectionError as exc:
        refused = "Connection refused by Responses" in str(exc)
    print(before, len(rsps.registered()), refused)
"""


@check("reset-all")
def reset_all():
    # In its own process, so that reset() cannot influence the other checks.
    return says(RESET) == "2 0 True"


@check("outside-context")
def outside_context():
    with server(real) as base:
        with responses.RequestsMock() as rsps:
            rsps.add("GET", base + "/x", body="mocked")
            inside = requests.get(base + "/x").text
        return inside == "mocked" and requests.get(base + "/x").text == "real /x"


def leave_unfired(**kwargs):
    with responses.RequestsMock(**kwargs) as rsps:
        rsps.add("GET", URL, body="{}")


@check("unfired-default")
def unfired_default():
    try:
        leave_unfired()
    except AssertionError:
        return True
    return False


@check("unfired-off")
def unfired_off():
    try:
        leave_unfired(assert_all_requests_are_fired=False)
    except AssertionError:
        return False
    return True


@check("passthru-prefix")
def passthru_prefix():
    with server(real) as base, responses.RequestsMock() as rsps:
        rsps.add_passthru(base + "/open")
        rsps.add("GET", base + "/open/mock", body="mocked")
        return (
            requests.get(base + "/open/a").text == "real /open/a"
            and requests.get(base + "/open/mock").text == "mocked"
            and unreachable(base + "/closed")
        )


@check("passthru-regex")
def passthru_regex():
    with server(real) as base, responses.RequestsMock() as rsps:
        rsps.add_passthru(re.compile(re.escape(base) + r"/\w+"))
        return requests.get(base + "/abc").text == "real /abc" and unreachable(
            base + "/"
        )


@check("remove-all")
def remove_all():
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        rsps.add("GET", URL, body="one")
        rsps.add("GET", URL, body="two")
        rsps.add("GET", URL + "/other", body="three")
        rsps.remove("GET", URL)
        return [r.url for r in rsps.registered()] == [URL + "/other"]


@check("replace-first")
def replace_first():
    with responses.RequestsMock() as rsps:
        rsps.add("GET", URL, body="one")
        rsps.add("GET", URL, body="two")
        rsps.replace("GET", URL, body="new")
        return [requests.get(URL).text for _ in range(2)] == ["new", "two"]
