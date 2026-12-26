import datetime
import decimal
import enum
import re
import sys
import uuid

import msgspec
from harness import check


@check("ext-hook-view")
def ext_hook_view():
    seen = []

    def ext_hook(code, data):
        seen.append(data)
        return code

    message = msgspec.msgpack.encode(["before", msgspec.msgpack.Ext(5, b"payload")])
    msgspec.msgpack.decode(message, ext_hook=ext_hook)
    (data,) = seen
    return (
        isinstance(data, memoryview)
        and bytes(data) == b"payload"
        and data.obj is message
    )


@check("encode-into-capacity")
def encode_into_capacity():
    def keeps(encoder):
        buffer = bytearray(64)
        encoder.encode_into("x", buffer)
        small = sys.getsizeof(buffer)
        encoder.encode_into("x" * 100_000, buffer)
        large = sys.getsizeof(buffer)
        encoder.encode_into("x", buffer)
        return (
            small < 1000
            and large >= 100_000
            and len(buffer) < 10
            and sys.getsizeof(buffer) >= large
        )

    return keeps(msgspec.json.Encoder()) and keeps(msgspec.msgpack.Encoder())


@check("str-keys-all")
def str_keys_all():
    day = datetime.date(2020, 1, 2)
    number = uuid.UUID(int=7)
    mixed = {1: "a", 2.5: "b", "c": {3: "d"}, day: "e", number: "f"}
    simple = {1: "a", "c": {3: "d"}}
    return (
        msgspec.to_builtins(mixed, str_keys=True)
        == {"1": "a", "2.5": "b", "c": {"3": "d"}, "2020-01-02": "e", str(number): "f"}
        and msgspec.to_builtins(simple) == simple
    )


class Point(msgspec.Struct):
    x: int


def error_of(message):
    try:
        msgspec.json.decode(message, type=Point)
    except Exception as exc:
        return type(exc)


@check("malformed-vs-mismatch")
def malformed_vs_mismatch():
    malformed = [b'{"x": 1', b"{x: 1}", b'{"x": 1,}', b""]
    mismatch = [b'{"x": "one"}', b"{}", b"[1]"]
    return (
        all(error_of(m) is msgspec.DecodeError for m in malformed)
        and all(error_of(m) is msgspec.ValidationError for m in mismatch)
        and issubclass(msgspec.ValidationError, msgspec.DecodeError)
    )


@check("json-numbers")
def json_numbers():
    values = msgspec.json.decode(b"[1, -20, 1.0, 1e10, 2.5]")
    return [type(v) for v in values] == [int, int, float, float, float]


@check("duration-segments")
def duration_segments():
    def read(text):
        return msgspec.json.decode(f'"{text}"', type=datetime.timedelta)

    lengths = [
        datetime.timedelta(hours=5, minutes=7),
        datetime.timedelta(days=3, hours=1, seconds=2.5),
        datetime.timedelta(minutes=90),
        datetime.timedelta(days=2),
    ]
    written = [msgspec.json.decode(msgspec.json.encode(v)) for v in lengths]
    return (
        read("PT2H") == datetime.timedelta(hours=2)
        and read("PT1H30M") == datetime.timedelta(minutes=90)
        and all(re.fullmatch(r"P(\d+D)?(T[\d.]+S)?", text) for text in written)
        and [read(text) for text in written] == lengths
    )


@check("array-keys-tuples")
def array_keys_tuples():
    decoded = msgspec.msgpack.decode(msgspec.msgpack.encode({(1, 2): [(3, 4), [5]]}))
    ((key, value),) = decoded.items()
    return type(key) is tuple and value == [[3, 4], [5]] and type(value[0]) is list


class Color(enum.Enum):
    RED = "red"


class Everything(msgspec.Struct):
    child: Point
    raw: bytes
    when: datetime.datetime
    number: uuid.UUID
    price: decimal.Decimal
    color: Color


@check("asdict-raw-values")
def asdict_raw_values():
    item = Everything(
        Point(1),
        b"abc",
        datetime.datetime(2020, 1, 2),
        uuid.UUID(int=1),
        decimal.Decimal("1.5"),
        Color.RED,
    )
    result = msgspec.structs.asdict(item)
    names = ("child", "raw", "when", "number", "price", "color")
    return tuple(result) == names and all(
        result[name] is getattr(item, name) for name in names
    )
