from harness import check, instead
from werkzeug.datastructures import MultiDict
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.security import generate_password_hash
from werkzeug.test import create_environ
from werkzeug.wrappers import Request, Response


@check("pbkdf2-default")
def pbkdf2_default():
    return generate_password_hash("x", "pbkdf2").startswith("pbkdf2:sha256:600000$")


@instead("pbkdf2-default")
def pbkdf2_more_iterations():
    return generate_password_hash("x", "pbkdf2").startswith("pbkdf2:sha256:1000000$")


@check("scrypt-default")
def scrypt_default():
    return generate_password_hash("x").startswith("scrypt:32768:8:1$")


class Limited(Request):
    max_form_memory_size = 100


def multipart(fields):
    parts = [
        f'--foo\r\nContent-Disposition: form-data; name="f{i}"\r\n\r\n{value}\r\n'
        for i, value in enumerate(fields)
    ]
    return "".join(parts).encode() + b"--foo--\r\n"


def too_large(cls, body, content_type, attribute="form"):
    environ = create_environ(method="POST", data=body, content_type=content_type)
    try:
        getattr(cls(environ), attribute)
    except RequestEntityTooLarge:
        return True
    return False


@check("form-memory-limit")
def form_memory_limit():
    boundary = "multipart/form-data; boundary=foo"
    encoded = "application/x-www-form-urlencoded"
    return all(
        too_large(Limited, multipart(["x" * 200]), boundary, attribute)
        and too_large(Limited, b"a=" + b"x" * 200, encoded, attribute)
        and not too_large(Limited, multipart(["x" * 5]), boundary, attribute)
        and not too_large(Limited, b"a=x", encoded, attribute)
        for attribute in ("form", "files")
    )


@check("form-parts-default")
def form_parts_default():
    boundary = "multipart/form-data; boundary=foo"
    return too_large(Request, multipart(["x"] * 1001), boundary) and not too_large(
        Request, multipart(["x"] * 1000), boundary
    )


@check("request-max-age")
def request_max_age():
    request = Request(create_environ(headers={"Cache-Control": "max-age=0"}))
    age = request.cache_control.max_age
    return age == 0 and isinstance(age, int)


@check("getlist-value-error")
def getlist_value_error():
    values = MultiDict([("a", "1"), ("a", "many"), ("a", "3")])
    return values.getlist("a", type=int) == [1, 3]


@check("cookie-path-default")
def cookie_path_default():
    response = Response()
    response.set_cookie("a", "b")
    return "Path=/" in response.headers["Set-Cookie"].split("; ")


@check("to-dict-lists")
def to_dict_lists():
    values = MultiDict([("a", 1), ("a", 2), ("b", 3)])
    return values.to_dict(flat=False) == {"a": [1, 2], "b": [3]} and values.to_dict(
        flat=True
    ) == {"a": 1, "b": 3}
