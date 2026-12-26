import io

import tomlkit
from harness import check


@check("item-from-python")
def item_from_python():
    from tomlkit.items import Array, Integer, Item, Table

    number = tomlkit.item(42)
    numbers = tomlkit.item([1, 2, 3])
    table = tomlkit.item({"a": 1, "b": 2})
    return (
        all(isinstance(i, Item) for i in (number, numbers, table))
        and isinstance(number, Integer)
        and isinstance(numbers, Array)
        and isinstance(table, Table)
        and number.as_string() == "42"
        and numbers.as_string() == "[1, 2, 3]"
        and table.as_string() == "a = 1\nb = 2\n"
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


@check("integer-item")
def integer_item():
    from tomlkit.items import Integer

    from_text, from_number = tomlkit.integer("42"), tomlkit.integer(42)
    return (
        isinstance(from_text, Integer)
        and isinstance(from_number, Integer)
        and from_text == from_number == 42
        and from_text.as_string() == from_number.as_string() == "42"
    )


@check("float-item")
def float_item():
    from tomlkit.items import Float

    from_text, from_number = tomlkit.float_("1.5"), tomlkit.float_(1.5)
    return (
        isinstance(from_text, Float)
        and isinstance(from_number, Float)
        and from_text == from_number == 1.5
        and from_text.as_string() == from_number.as_string() == "1.5"
    )


@check("super-table")
def super_table():
    def rendered(is_super):
        doc, foo, bar = tomlkit.document(), tomlkit.table(is_super), tomlkit.table()
        bar.update({"x": 1})
        foo.append("bar", bar)
        doc.append("foo", foo)
        return doc.as_string()

    return "[foo]" not in rendered(True) and "[foo]" in rendered(False)


@check("array-add-line")
def array_add_line():
    array = tomlkit.array()
    array.add_line(1, 2, 3)
    array.add_line(4, 5, 6)
    array.add_line(indent="")
    return array.as_string() == "[\n    1, 2, 3,\n    4, 5, 6,\n]" and array == [
        1,
        2,
        3,
        4,
        5,
        6,
    ]


@check("style-kept")
def style_kept():
    content = (
        "# first   comment\n\nz = 1   # last letter first\n"
        "[table]\n   foo = 'bar'\t# String\n\n\n[a.b]\nx = [ 1,2 ,\n  3 ]\n"
    )
    doc = tomlkit.parse(content)
    return doc["table"]["foo"] == "bar" and tomlkit.dumps(doc) == content
