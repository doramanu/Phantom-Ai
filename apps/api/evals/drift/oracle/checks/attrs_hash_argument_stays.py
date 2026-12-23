import warnings

import attr
import attrs
from harness import check, instead


def hash_warnings():
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")

        @attr.s(hash=True)
        class Thing:
            x = attr.ib()

        hash(Thing(1))
    return [w.category for w in seen]


@check("hash-alias")
def hash_alias():
    @attrs.define(hash=True)
    class Thing:
        x: int

    return hash(Thing(1)) == hash(Thing(1))


@check("hash-warning")
def hash_warning():
    return hash_warnings() == [DeprecationWarning]


@instead("hash-warning")
def no_warning():
    return hash_warnings() == []


@check("pipe")
def pipe():
    @attrs.define
    class Thing:
        x: str = attrs.field(converter=attrs.converters.pipe(int, lambda n: n + 1, str))

    return Thing("4").x == "5"


@attrs.define
class Listed:
    x: str = attrs.field(converter=[int, str])
    y: int = attrs.field(converter=int, default=0)


@check("converter-list")
def converter_list():
    return Listed("04").x == "4"


@check("set-convert")
def set_convert():
    thing = Listed("1")
    thing.y = "7"
    return thing.y == 7


@check("unhashable")
def unhashable():
    try:
        hash(Listed("1"))
    except TypeError:
        return True
    return False


@check("frozen")
def frozen():
    @attrs.define(frozen=True)
    class Thing:
        x: int

    try:
        Thing(1).x = 2
    except attrs.exceptions.FrozenInstanceError:
        return True
    return False


@check("kw-only")
def kw_only():
    @attrs.define(kw_only=True)
    class Thing:
        x: int

    try:
        Thing(1)
    except TypeError:
        return Thing(x=1).x == 1
    return False
