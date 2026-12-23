from collections import OrderedDict

from harness import check
from marshmallow import INCLUDE, Schema, ValidationError, fields, post_load


def refused(fn):
    try:
        fn()
    except ValidationError:
        return True
    return False


class Person(Schema):
    email = fields.Email(data_key="emailAddress")


@check("ordered")
def ordered():
    class Sorted(Person):
        class Meta:
            ordered = True

    return type(Sorted().dump({"email": "a@b.co"})) is OrderedDict


@check("ordered-only-way")
def ordered_only_way():
    return type(Person().dump({"email": "a@b.co"})) is dict and ordered()


@check("url-schemes")
def url_schemes():
    field = fields.Url()
    good = [f"{s}://example.com/a" for s in ("http", "https", "ftp", "ftps")]
    return [field.deserialize(u) for u in good] == good and refused(
        lambda: field.deserialize("ssh://example.com/a")
    )


@check("pass-original")
def pass_original():
    class Sum(Schema):
        bar = fields.Int()

        @post_load(pass_original=True)
        def add(self, data, original, **kwargs):
            return data["bar"] + original["baz"]

    return Sum(unknown="exclude").load({"bar": 2, "baz": 3}) == 5


@check("data-key")
def data_key():
    outside, inside = {"emailAddress": "a@b.co"}, {"email": "a@b.co"}
    return Person().dump(inside) == outside and Person().load(outside) == inside


@check("unknown-raise")
def unknown_raise():
    return refused(lambda: Person().load({"zzz": 1}))


@check("unknown-include")
def unknown_include():
    return Person(unknown=INCLUDE).load({"zzz": 1}) == {"zzz": 1}
