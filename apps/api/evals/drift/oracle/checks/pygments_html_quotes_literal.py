import json
import re

from harness import check, instead, python
from pygments import highlight
from pygments.filters import get_all_filters
from pygments.formatters import HtmlFormatter
from pygments.lexers import PythonLexer, TextLexer
from pygments.style import Style
from pygments.styles import get_all_styles, get_style_by_name
from pygments.token import Name, Token

CODE = 'print "Hello World"'
RUN = "import sys; from pygments.cmdline import main; sys.exit(main())"


def pygmentize(*args, files=None):
    done = python(RUN, files=files, args=args, PYTHONIOENCODING="utf-8")
    if done.returncode:
        raise RuntimeError(done.stderr.strip()[-200:] or f"exit {done.returncode}")
    return done.stdout


def without_tags(html):
    return re.sub(r"<[^>]*>", "", html).strip()


@check("html-quot")
def html_quot():
    text = without_tags(highlight(CODE, PythonLexer(), HtmlFormatter()))
    return text == "print &quot;Hello World&quot;"


@instead("html-quot")
def quotes_are_literal():
    text = without_tags(highlight(CODE, PythonLexer(), HtmlFormatter()))
    return text == 'print "Hello World"'


@check("bg-transparent")
def bg_transparent():
    class Mine(Style):
        styles = {
            Token: "",
            Name: "bg:#ff0000",
            Name.Class: "bg:",
            Name.Function: "bold",
        }

    rules = HtmlFormatter(style=Mine).get_style_defs(".x").splitlines()
    of = {
        css: next((r for r in rules if r.startswith(f".x .{css} ")), "")
        for css in ("n", "nc", "nf")
    }
    # A sub-token takes over the red background unless it says "bg:".
    return (
        "background-color" in of["n"]
        and "background-color" in of["nf"]
        and "background-color" not in of["nc"]
        and Mine.style_for_token(Name.Class)["bgcolor"] is None
    )


@check("list-one-category")
def list_one_category():
    names = set(get_all_filters())
    text = pygmentize("-L", "filters")
    listed = set(re.findall(r"^\* (.+):$", text, re.M))
    data = json.loads(pygmentize("-L", "filters", "--json"))
    headings = re.findall(r"^(\w+):$", text, re.M)
    return (
        len(names) > 5
        and listed == names
        and headings == ["Filters"]
        and set(data) == {"filters"}
    )


@check("stripnl")
def stripnl():
    source = "\n\nwords\n\n\n"

    def text(**options):
        return "".join(v for _, v in TextLexer(**options).get_tokens(source))

    # ensurenl puts one newline back at the end.
    default, off = text(ensurenl=False), text(ensurenl=False, stripnl=False)
    return default == "words" and off == source


@check("css-classes-default")
def css_classes_default():
    default = highlight(CODE, PythonLexer(), HtmlFormatter())
    changed = highlight(CODE, PythonLexer(), HtmlFormatter(noclasses=True))
    spans = [s for s in re.findall(r"<span[^>]*>", default) if s != "<span>"]
    return (
        len(spans) >= 2
        and all(s.startswith('<span class="') and "style=" not in s for s in spans)
        and '<span style="' in changed
    )


@check("name-for-filename")
def name_for_filename():
    return pygmentize("-N", "setup.py").strip() == "python"


@check("styles-as-json")
def styles_as_json():
    styles = json.loads(pygmentize("-L", "styles", "--json"))["styles"]
    for name, about in styles.items():
        # The description is the first paragraph of the text in the style's class.
        words = " ".join((get_style_by_name(name).__doc__ or "").split())
        if not words.startswith(" ".join(about["doc"].split())):
            return False
    described = [about for about in styles.values() if about["doc"]]
    return set(styles) == set(get_all_styles()) and len(described) > 20


@check("big-p-option")
def big_p_option():
    title = "Pygments, the = Python highlighter"
    html = pygmentize(
        "-f",
        "html",
        "-l",
        "python",
        "-P",
        "full=1",
        "-P",
        f"title={title}",
        "a.py",
        files={"a.py": "x = 1\n"},
    )
    return f"<title>{title}</title>" in html
