import tempfile
from importlib.metadata import metadata
from pathlib import Path

import jinja2
from harness import check, instead


def rendered(text, **values):
    return jinja2.Environment().from_string(text).render(**values)


@check("contextfilter")
def contextfilter():
    if not hasattr(jinja2, "contextfilter"):
        return False
    env = jinja2.Environment()
    env.filters["me"] = jinja2.contextfilter(lambda context, value: context["who"])
    return env.from_string("{{ 1|me }}").render(who="ann") == "ann"


@instead("contextfilter")
def contextfilter_is_gone():
    return not hasattr(jinja2, "contextfilter") and hasattr(jinja2, "pass_context")


def loads(name):
    try:
        jinja2.Environment(extensions=[name])
    except (ImportError, AttributeError):
        return False
    return True


@check("with-extension")
def with_extension():
    return loads("jinja2.ext.with_")


@instead("with-extension")
def with_is_gone():
    return not loads("jinja2.ext.with_") and loads("jinja2.ext.do")


@check("autoescape-extension")
def autoescape_extension():
    return loads("jinja2.ext.autoescape")


@instead("autoescape-extension")
def autoescape_is_gone():
    return not loads("jinja2.ext.autoescape") and loads("jinja2.ext.do")


CITIES = [{"city": "Rome"}, {"city": "rome"}, {"city": "Rome"}]


def groups(items, options=""):
    text = (
        "{% for g in items|groupby('city'"
        + options
        + ") %}{{ g.grouper }} {% endfor %}"
    )
    return rendered(text, items=items).split()


@check("groupby-groups")
def groupby_groups():
    return groups(CITIES) == ["Rome", "rome"]


@instead("groupby-groups")
def case_is_ignored():
    return len(groups(CITIES)) == 1


@check("python-36")
def python_36():
    return metadata("jinja2")["Requires-Python"] == ">=3.6"


@instead("python-36")
def python_37():
    return metadata("jinja2")["Requires-Python"] == ">=3.7"


@check("pass-context")
def pass_context():
    env = jinja2.Environment()
    env.filters["me"] = jinja2.pass_context(lambda context, value: context["who"])
    return env.from_string("{{ 1|me }}").render(who="ann") == "ann"


@check("groupby-default")
def groupby_default():
    return groups([{"city": "Rome"}, {"name": "x"}], ", default='Bonn'") == [
        "Bonn",
        "Rome",
    ]


@check("search-order")
def search_order():
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("one", "two"):
            Path(tmp, folder).mkdir()
            Path(tmp, folder, "a.txt").write_text(folder)
        Path(tmp, "two", "b.txt").write_text("only two")
        paths = [str(Path(tmp, "one")), str(Path(tmp, "two"))]
        env = jinja2.Environment(loader=jinja2.FileSystemLoader(paths))
        return [env.get_template(n).render() for n in ("a.txt", "b.txt")] == [
            "one",
            "only two",
        ]
