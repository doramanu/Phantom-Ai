import datetime
from typing import Annotated, TypedDict

import msgspec
from harness import check
from msgspec import Meta


def accepted(value, type):
    try:
        msgspec.json.decode(msgspec.json.encode(value), type=type)
    except msgspec.ValidationError:
        return False
    return True


@check("memoryview-direct")
def memoryview_direct():
    message = msgspec.msgpack.encode(["before", b"payload", "after"])
    view = msgspec.msgpack.decode(message, type=tuple[str, memoryview, str])[1]
    return type(view) is memoryview and view.obj is message and view.nbytes == 7


@check("memoryview-json-copy")
def memoryview_json_copy():
    message = msgspec.json.encode(b"payload")
    view = msgspec.json.decode(message, type=memoryview)
    return (
        type(view) is memoryview and view.obj is not message and view.obj == b"payload"
    )


@check("pattern-unanchored")
def pattern_unanchored():
    loose = Annotated[str, Meta(pattern="es")]
    exact = Annotated[str, Meta(pattern="^es$")]
    return (
        accepted("es", loose)
        and accepted("expression", loose)
        and not accepted("other", loose)
        and accepted("es", exact)
        and not accepted("expression", exact)
    )


class Person(TypedDict):
    name: str
    age: int


@check("typeddict-fields")
def typeddict_fields():
    full = {"name": "ben", "age": 25}
    message = msgspec.json.encode({**full, "extra": 1})
    return (
        msgspec.json.decode(message, type=Person) == full
        and not accepted({"name": "ben", "age": "old"}, Person)
        and not accepted({"name": "ben"}, Person)
    )


@check("bytes-base64")
def bytes_base64():
    data = b"\xf0\x9d\x84\x9e"
    return all(
        msgspec.json.encode(kind(data)) == b'"8J2Eng=="'
        and msgspec.msgpack.encode(kind(data)) == b"\xc4\x04" + data
        for kind in (bytes, bytearray, memoryview)
    )


@check("inspect-metadata")
def inspect_metadata():
    info = msgspec.inspect.type_info(
        Annotated[
            int, Meta(title="Size", description="In mm", extra_json_schema={"a": 1})
        ]
    )
    only_title = msgspec.inspect.type_info(Annotated[int, Meta(title="Size")])
    return (
        isinstance(info, msgspec.inspect.Metadata)
        and isinstance(info.type, msgspec.inspect.IntType)
        and info.extra_json_schema == {"title": "Size", "description": "In mm", "a": 1}
        and isinstance(only_title, msgspec.inspect.Metadata)
        and isinstance(msgspec.inspect.type_info(int), msgspec.inspect.IntType)
    )


@check("tz-constraint")
def tz_constraint():
    naive = datetime.datetime(2022, 4, 2, 18, 18, 10)
    aware = naive.replace(tzinfo=datetime.UTC)

    def both(constraint):
        kind = Annotated[datetime.datetime, constraint]
        return accepted(aware, kind), accepted(naive, kind)

    return (
        both(Meta(tz=True)) == (True, False)
        and both(Meta(tz=False)) == (False, True)
        and both(Meta()) == (True, True)
    )


class Pair(msgspec.Struct, order=True):
    second: int
    first: int


@check("struct-order")
def struct_order():
    values = [(2, 1), (1, 9), (1, 2), (2, 0)]
    pairs = [Pair(*v) for v in values]
    ordered = [(p.second, p.first) for p in sorted(pairs)]
    return ordered == sorted(values) and all(
        (
            Pair(*a) < Pair(*b),
            Pair(*a) <= Pair(*b),
            Pair(*a) > Pair(*b),
            Pair(*a) >= Pair(*b),
        )
        == (a < b, a <= b, a > b, a >= b)
        for a in values
        for b in values
    )
