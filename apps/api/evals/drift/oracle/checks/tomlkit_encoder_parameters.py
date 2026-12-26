import io
from decimal import Decimal

import tomlkit
from harness import check


def with_encoder(encoder, data):
    tomlkit.register_encoder(encoder)
    try:
        return tomlkit.dumps(data)
    finally:
        tomlkit.unregister_encoder(encoder)


@check("encoder-single-value")
def encoder_single_value():
    from tomlkit.exceptions import ConvertError

    def encode(value):
        if isinstance(value, Decimal):
            return tomlkit.float_(str(value))
        raise ConvertError("only decimals")

    if with_encoder(encode, {"price": Decimal("1.5")}) != "price = 1.5\n":
        return False
    try:
        with_encoder(encode, {"price": object()})
    except ConvertError:
        return True
    return False


@check("encoder-last-resort")
def encoder_last_resort():
    asked = []

    def encode(value):
        asked.append(value)
        return tomlkit.string("from the encoder")

    text = with_encoder(encode, {"a": 1, "b": "x", "c": [True], "d": Decimal("1.5")})
    return (
        asked == [Decimal("1.5")]
        and text == 'a = 1\nb = "x"\nc = [true]\nd = "from the encoder"\n'
    )


@check("boolean-item")
def boolean_item():
    from tomlkit.items import Bool

    yes, no = tomlkit.boolean("true"), tomlkit.boolean("false")
    return (
        isinstance(yes, Bool)
        and isinstance(no, Bool)
        and (yes.unwrap(), no.unwrap()) == (True, False)
        and (yes.as_string(), no.as_string()) == ("true", "false")
    )


@check("string-kinds")
def string_kinds():
    return (
        tomlkit.string("abc").as_string() == '"abc"'
        and tomlkit.string("abc", literal=True).as_string() == "'abc'"
        and tomlkit.string("abc", multiline=True).as_string() == '"""abc"""'
        and tomlkit.string("abc", literal=True, multiline=True).as_string()
        == "'''abc'''"
    )


@check("string-escape")
def string_escape():
    return (
        tomlkit.string('say "hi"\n').as_string() == '"say \\"hi\\"\\n"'
        and tomlkit.string("a\\nb", escape=False).as_string() == '"a\\nb"'
        and tomlkit.string("a\\nb").as_string() == '"a\\\\nb"'
    )


@check("dump-sort-keys")
def dump_sort_keys():
    def dumped(**options):
        out = io.StringIO()
        tomlkit.dump({"b": 1, "c": 2, "a": 3}, out, **options)
        return out.getvalue()

    return (
        dumped(sort_keys=True) == "a = 3\nb = 1\nc = 2\n"
        and dumped() == "b = 1\nc = 2\na = 3\n"
    )


@check("dotted-key")
def dotted_key():
    doc = tomlkit.document()
    doc.append(tomlkit.key("foo"), 1)
    doc.append(tomlkit.key(["bar", "baz"]), 2)
    return doc.as_string() == "foo = 1\nbar.baz = 2\n"


@check("array-multiline")
def array_multiline():
    array = tomlkit.item([1, 2, 3])
    before = array.as_string()
    after = array.multiline(True).as_string()
    return (
        before == "[1, 2, 3]"
        and after == "[\n    1,\n    2,\n    3,\n]"
        and array.multiline(False).as_string() == before
    )
