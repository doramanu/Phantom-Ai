from harness import check
from markupsafe import Markup, escape, escape_silent, soft_str


def is_markup(value, text):
    return type(value) is Markup and str(value) == text


@check("percent-escapes")
def percent_escapes():
    def same(template, values):
        made = Markup(template) % values
        return type(made) is Markup and str(made) == template % values

    def refused(kind, template, values):
        try:
            kind(template) % values
        except TypeError:
            return True
        return False

    link = Markup('<a href="/user/%d">%s</a>') % (3, "<script>")
    return (
        is_markup(link, '<a href="/user/3">&lt;script&gt;</a>')
        and same("<b>%s: %d, %.2f</b>", ("x", 7, 2.5))
        and all(
            refused(str, "<b>%s</b>", values) and refused(Markup, "<b>%s</b>", values)
            for values in ((), ("x", "y"))
        )
    )


class Tag:
    def __str__(self):
        return "<tag>"


@check("objects-formatted")
def objects_formatted():
    values = (Tag(), "a & b", Markup("<br>"))
    wanted = "<p>&lt;tag&gt; a &amp; b <br></p>"
    return is_markup(Markup("<p>{} {} {}</p>").format(*values), wanted) and is_markup(
        Markup("<p>%s %s %s</p>") % values, wanted
    )


@check("soft-str")
def soft_str_keeps_markup():
    safe = escape("<User 1>")
    return (
        soft_str(Tag()) == "<tag>"
        and type(soft_str(42)) is str
        and soft_str(safe) is safe
        and is_markup(escape(soft_str(safe)), "&lt;User 1&gt;")
        and is_markup(escape(str(safe)), "&amp;lt;User 1&amp;gt;")
    )


@check("escape-silent")
def escape_silent_none():
    return (
        is_markup(escape_silent(None), "")
        and is_markup(escape(None), "None")
        and all(
            is_markup(escape_silent(value), str(escape(value)))
            for value in ("<a>", 0, Markup("<br>"), Tag())
        )
    )


@check("html-format-method")
def html_format_method():
    class User:
        def __format__(self, spec):
            return "wrong"

        def __html_format__(self, spec):
            return Markup("<b>{}</b>").format(spec)

    return is_markup(Markup("{u:link} {u}").format(u=User()), "<b>link</b> <b></b>")


@check("escape-subclass")
def escape_subclass():
    class Own(Markup):
        pass

    made = Own.escape("<a>")
    return (
        type(made) is Own
        and str(made) == "&lt;a&gt;"
        and is_markup(Markup.escape("<a>"), "&lt;a&gt;")
    )
