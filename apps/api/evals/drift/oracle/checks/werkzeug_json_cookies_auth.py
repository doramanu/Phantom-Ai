from harness import check, instead
from werkzeug.exceptions import HTTPException
from werkzeug.http import dump_cookie, parse_cookie
from werkzeug.test import Client
from werkzeug.wrappers import Request, Response


def posted(body, content_type):
    return Request.from_values(method="POST", data=body, content_type=content_type)


def json_status(content_type):
    try:
        _ = posted(b'{"a": 1}', content_type).json
    except HTTPException as exc:
        return exc.code
    return 200


@check("json-content-type")
def json_content_type():
    return json_status("text/plain") == 400 and json_status("application/json") == 200


@instead("json-content-type")
def json_unsupported_media_type():
    return json_status("text/plain") == 415 and json_status("application/json") == 200


def attributes(header):
    """The part after name=value, as a dictionary with lower case names."""
    pairs = (part.strip().partition("=") for part in header.split(";")[1:])
    return {name.lower(): value for name, _, value in pairs}


@check("dump-cookie-path")
def dump_cookie_path():
    return attributes(dump_cookie("a", "b")).get("path") == "/"


@instead("dump-cookie-path")
def dump_cookie_without_path():
    # Without a path a browser limits the cookie to the folder of the request.
    return dump_cookie("a", "b") == "a=b"


@Request.application
def show_cookies(request):
    return Response(request.headers.get("Cookie", "none"))


def cookies_after(*args, **kwargs):
    client = Client(show_cookies)
    client.set_cookie(*args, **kwargs)
    return client.get("/").get_data(as_text=True)


@check("client-cookie-server")
def client_cookie_server():
    try:
        cookies_after(key="a", value="b")
    except TypeError:
        required = True
    else:
        required = False
    return required and cookies_after("localhost", "a", "b") == "a=b"


@instead("client-cookie-server")
def client_cookie_without_server():
    return cookies_after(key="a", value="b") == "a=b"


@check("set-basic-auth")
def set_basic_auth():
    response = Response("Hello World!")
    response.www_authenticate.set_basic("My protected resource")
    return response.headers["www-authenticate"] == 'Basic realm="My protected resource"'


@check("json-force")
def json_force():
    return posted(b'{"a": 1}', "text/plain").get_json(force=True) == {"a": 1}


@check("json-silent")
def json_silent():
    wrong_type = posted(b'{"a": 1}', "text/plain")
    broken = posted(b"{", "application/json")
    good = posted(b'{"a": 1}', "application/json")
    return (
        wrong_type.get_json(silent=True) is None
        and broken.get_json(silent=True) is None
        and good.get_json(silent=True) == {"a": 1}
    )


@check("cookie-sync-expires")
def cookie_sync_expires():
    with_age = attributes(dump_cookie("a", "b", max_age=60))
    return "expires" in with_age and "expires" not in attributes(dump_cookie("a", "b"))


@check("parse-cookie-repeated")
def parse_cookie_repeated():
    cookies = parse_cookie("a=1; b=2; a=3")
    return cookies["a"] == "1" and cookies.getlist("a") == ["1", "3"]
