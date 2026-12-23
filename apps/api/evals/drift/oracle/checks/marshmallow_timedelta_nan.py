import datetime as dt

from harness import check
from marshmallow import Schema, ValidationError, fields


def shown(value, **options):
    return fields.TimeDelta(**options).serialize("a", {"a": value})


@check("timedelta-float")
def timedelta_float():
    value = shown(dt.timedelta(seconds=1, milliseconds=500))
    return value == 1.5 and type(shown(dt.timedelta(seconds=2))) is float


@check("timedelta-rounding")
def timedelta_rounding():
    loaded = fields.TimeDelta().deserialize("1.1234567")
    return loaded == dt.timedelta(seconds=1, microseconds=123457)


@check("timedelta-units")
def timedelta_units():
    day = dt.timedelta(days=1)
    seen = [shown(day, precision=unit) for unit in ("days", "hours", "milliseconds")]
    return seen == [1, 24, 86400000]


class Person(Schema):
    name = fields.Str()


@check("pluck")
def pluck():
    class Album(Schema):
        artist = fields.Pluck(Person, "name")

    outside, inside = {"artist": "ann"}, {"artist": {"name": "ann"}}
    return Album().dump(inside) == outside and Album().load(outside) == inside


@check("pluck-many")
def pluck_many():
    class User(Schema):
        friends = fields.Pluck(Person, "name", many=True)

    friends = [{"name": "mike"}, {"name": "joe"}]
    return User().dump({"friends": friends}) == {"friends": ["mike", "joe"]}


@check("load-default")
def load_default():
    class Page(Schema):
        size = fields.Int(load_default=10)

    return Page().load({}) == {"size": 10} and Page().dump({}) == {}


@check("strict-integer")
def strict_integer():
    try:
        fields.Integer(strict=True).deserialize("3")
    except ValidationError:
        return fields.Integer().deserialize("3") == 3
    return False
