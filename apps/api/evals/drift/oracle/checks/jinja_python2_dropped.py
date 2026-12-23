from importlib.metadata import metadata

import jinja2
from harness import check, instead


def rendered(text, extensions=(), **values):
    return jinja2.Environment(extensions=extensions).from_string(text).render(**values)


def oldest_python():
    return metadata("jinja2")["Requires-Python"]


@check("python-27")
def python_27():
    return oldest_python().startswith(">=2.7")


@instead("python-27")
def python_36():
    return oldest_python() == ">=3.6"


@check("three-decorators")
def three_decorators():
    env = jinja2.Environment()
    env.filters["a"] = jinja2.environmentfilter(lambda e, v: e is env)
    env.filters["b"] = jinja2.contextfilter(lambda c, v: c["who"])
    env.filters["c"] = jinja2.evalcontextfilter(lambda c, v: c.autoescape)
    text = env.from_string("{{ 1|a }} {{ 1|b }} {{ 1|c }}")
    return text.render(who="ann") == "True ann False"


@check("indent-width")
def indent_width():
    return rendered("{{ 'a\nb'|indent(2) }}") == "a\n  b"


@check("urlize-short")
def urlize_short():
    out = rendered("{{ 'http://example.com/a/long/page'|urlize(10) }}")
    return ">http://exa...<" in out


@check("autoescape-extension")
def autoescape_extension():
    text = "{{ '<b>' }}{% autoescape true %}{{ '<b>' }}{% endautoescape %}"
    return rendered(text) == rendered(text, ["jinja2.ext.autoescape"]) == "<b>&lt;b&gt;"


@check("indent-blank")
def indent_blank():
    return rendered("{{ 'a\n\nb'|indent }}") == "a\n\n    b"


@check("groupby-groups")
def groupby_groups():
    cities = [{"city": c} for c in ("Rome", "Bonn", "Rome")]
    text = "{% for g in items|groupby('city') %}{{ g.grouper }} {% endfor %}"
    return rendered(text, items=cities).split() == ["Bonn", "Rome"]


@check("import-context")
def import_context():
    pages = {
        "lib": "{% macro say() %}[{{ who }}]{% endmacro %}",
        "page": "{% import 'lib' as lib %}{{ lib.say() }}",
    }
    env = jinja2.Environment(loader=jinja2.DictLoader(pages))
    return env.get_template("page").render(who="ann") == "[]"
