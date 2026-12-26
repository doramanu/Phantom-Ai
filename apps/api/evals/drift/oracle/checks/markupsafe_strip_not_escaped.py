from harness import check, instead, skip
from markupsafe import Markup, escape


def is_markup(value, text):
    return type(value) is Markup and str(value) == text


def always_escaping():
    """Methods that put their argument into the result."""
    return (
        is_markup(Markup("<b>{}</b>").format("<"), "<b>&lt;</b>")
        and is_markup(Markup("<br>").join(["<", "&"]), "&lt;<br>&amp;")
        and is_markup(Markup("<b>x</b>").replace("x", "<"), "<b>&lt;</b>")
    )


# Each looks for "<" or "&". The text holds these characters in their escaped form,
# so what comes out shows whether the argument was escaped. (Pure search methods such
# as `find` return no text and are not part of this check.)
SEARCHES = {
    "replace": lambda: [Markup("a&lt;b").replace("<", "-")],
    "strip": lambda: [Markup("&amp;x&amp;").strip("&")],
    "removeprefix": lambda: [Markup("&lt;x").removeprefix("<")],
    "removesuffix": lambda: [Markup("x&lt;").removesuffix("<")],
    "partition": lambda: list(Markup("a&lt;b").partition("<")),
    "rpartition": lambda: list(Markup("a&lt;b").rpartition("<")),
}


def results():
    found = {name: run() for name, run in SEARCHES.items()}
    assert all(type(part) is Markup for parts in found.values() for part in parts)
    return {name: [str(part) for part in parts] for name, parts in found.items()}


@check("methods-escape")
def methods_escape():
    return always_escaping() and results() == {
        "replace": ["a-b"],
        "strip": ["x"],
        "removeprefix": ["x"],
        "removesuffix": ["x"],
        "partition": ["a", "&lt;", "b"],
        "rpartition": ["a", "&lt;", "b"],
    }


@instead("methods-escape")
def some_methods_take_it_as_it_is():
    return always_escaping() and results() == {
        "replace": ["a&lt;b"],
        "strip": ["amp;x&amp;"],
        "removeprefix": ["&lt;x"],
        "removesuffix": ["x&lt;"],
        "partition": ["a&lt;b", "", ""],
        "rpartition": ["", "", "a&lt;b"],
    }


@check("operators-escape")
def operators_escape():
    return (
        is_markup(Markup("<b>Hello</b> ") + "<foo>", "<b>Hello</b> &lt;foo&gt;")
        and is_markup("<foo>" + Markup("<br>"), "&lt;foo&gt;<br>")
        and is_markup(Markup("<em>%s</em>") % "a & b", "<em>a &amp; b</em>")
    )


class Tag:
    def __str__(self):
        return "<tag>"


@check("formatted-escaped")
def formatted_escaped():
    wanted = "<p>&lt;tag&gt; 3 <br></p>"
    values = (Tag(), 3, Markup("<br>"))
    return (
        is_markup(Markup("<p>{} {} {}</p>").format(*values), wanted)
        and is_markup(Markup("<p>%s %d %s</p>") % values, wanted)
        and is_markup(
            Markup("<p>{t}</p>").format_map({"t": Tag()}), "<p>&lt;tag&gt;</p>"
        )
    )


class Image(Tag):
    def __html__(self):
        return '<img src="/logo.png">'


@check("html-not-escaped")
def html_not_escaped():
    html = '<img src="/logo.png">'
    return (
        is_markup(escape(Image()), html)
        and is_markup(Markup(Image()), html)
        and is_markup(escape(Tag()), "&lt;tag&gt;")
    )


@check("format-specifier")
def format_specifier():
    class Both(Image):
        def __html_format__(self, spec):
            return Markup(f"<b>{spec}</b>")

    try:
        Markup("{:link}").format(Image())
    except ValueError:
        return is_markup(Markup("{:link}").format(Both()), "<b>link</b>") and (
            "logo.png" in Markup("{}").format(Image())
        )
    return False


@check("striptags")
def striptags():
    text = Markup("Main &raquo;\t\n <em>About</em>  <b>us</b>").striptags()
    return type(text) is str and text == "Main \u00bb About us"


@check("constructor")
def constructor():
    return (
        is_markup(Markup("<em>World</em>"), "<em>World</em>")
        and is_markup(Markup(42), "42")
        and is_markup(Markup(Tag()), "<tag>")
        and is_markup(escape(Markup("<em>")), "<em>")
    )


skip(
    "methods-escape",
    "The guide speaks of all methods, but split and find never escaped their arguments, so it was not strictly true before",
)
