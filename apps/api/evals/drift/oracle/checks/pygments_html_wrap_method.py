import inspect
import re
from html.parser import HTMLParser

from harness import check, instead
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_all_lexers, get_lexer_by_name

CODE = "a = 1\nb = 2\n"


def html(formatter):
    return highlight(CODE, get_lexer_by_name("python"), formatter)


class Tree(HTMLParser):
    """Each tag with its class and the tags around it, and the text in each tag."""

    def __init__(self, text):
        super().__init__()
        self.open, self.tags, self.text = [], [], []
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs), tuple(self.open)))
        self.open.append(tag)

    def handle_endtag(self, tag):
        while self.open.pop() != tag:
            pass

    def handle_data(self, data):
        self.text.append((data, tuple(self.open)))

    def named(self, tag):
        return [attrs for name, attrs, _ in self.tags if name == tag]


def cells(text):
    """The words in each cell of the table."""
    return [
        re.sub(r"<[^>]*>", "", cell).split()
        for cell in re.findall(r"<td.*?</td>", text, re.S)
    ]


def added_by_wrap():
    """The names of the tags that wrap() itself puts around the lines."""
    formatter = HtmlFormatter()
    arguments = [iter([(1, "a line\n")])]
    if "outfile" in inspect.signature(formatter.wrap).parameters:
        arguments.append(None)
    pieces = list(formatter.wrap(*arguments))
    assert "a line" in "".join(piece for _, piece in pieces)
    return set(re.findall(r"<(\w+)", "".join(piece for _, piece in pieces)))


@check("default-wrap")
def default_wrap():
    return {"div", "pre"} <= added_by_wrap()


@instead("default-wrap")
def only_pre():
    # The <div> is in the output all the same: format() adds it after wrap().
    names = added_by_wrap()
    return "pre" in names and "div" not in names and "<div" in html(HtmlFormatter())


class CodeHtmlFormatter(HtmlFormatter):
    """The example of the guide."""

    def wrap(self, source, outfile):
        return self._wrap_code(source)

    def _wrap_code(self, source):
        yield 0, "<code>"
        for i, t in source:
            if i == 1:
                # it's a line of formatted code
                t += "<br>"
            yield i, t
        yield 0, "</code>"


@check("custom-wrap")
def custom_wrap():
    text = html(CodeHtmlFormatter())
    code = re.search(r"<code>(.*)</code>", text, re.S)
    return code is not None and code[1].count("<br>") == 2 and "<pre" not in text


@instead("custom-wrap")
def wrap_gets_no_outfile():
    try:
        html(CodeHtmlFormatter())
    except TypeError as exc:
        # highlight() replaces the error with a misleading one, the real one is inside.
        real = str(exc.__context__ or exc)
        return "wrap() missing 1 required positional argument: 'outfile'" in real
    return False


@check("linenos-table-cells")
def linenos_table_cells():
    text = html(HtmlFormatter(linenos="table"))
    tree = Tree(text)
    around_pre = [around for tag, _, around in tree.tags if tag == "pre"]
    return (
        len(tree.named("table")) == len(tree.named("tr")) == 1
        and cells(text) == [["1", "2"], ["a", "=", "1", "b", "=", "2"]]
        and all("table" in around for around in around_pre)
        and "table" not in html(HtmlFormatter())
    )


@check("all-lexers-tuples")
def all_lexers_tuples():
    found = list(get_all_lexers())
    shapes = all(
        isinstance(entry, tuple)
        and len(entry) == 4
        and isinstance(entry[0], str)
        and all(isinstance(part, (tuple, list)) for part in entry[1:])
        for entry in found
    )
    ruby = next(e for e in found if e[0] == "Ruby")
    return (
        shapes
        and len(found) > 400
        and "rb" in ruby[1]
        and "*.rb" in ruby[2]
        and "text/x-ruby" in ruby[3]
    )


@check("table-class")
def table_class():
    def classes(**options):
        return [t["class"] for t in Tree(html(HtmlFormatter(**options))).named("table")]

    return classes(linenos="table") == ["highlighttable"] and classes(
        linenos="table", cssclass="mine"
    ) == ["minetable"]


@check("filename-row")
def filename_row():
    tree = Tree(html(HtmlFormatter(linenos="table", filename="some.py")))
    rows = [tag for tag, _, _ in tree.tags if tag in ("tr", "th", "td")]
    where = next(around for data, around in tree.text if data == "some.py")
    return (
        rows == ["tr", "th", "tr", "td", "td"]
        and tree.named("th")[0]["colspan"] == "2"
        and "th" in where
    )


@check("nowrap")
def nowrap():
    names = {tag for tag, _, _ in Tree(html(HtmlFormatter(nowrap=True))).tags}
    usual = {tag for tag, _, _ in Tree(html(HtmlFormatter())).tags}
    return names == {"span"} and {"pre", "div"} <= usual


@check("wrapcode")
def wrapcode():
    def places(**options):
        tree = Tree(html(HtmlFormatter(**options)))
        code = [around for tag, _, around in tree.tags if tag == "code"]
        text = [around for data, around in tree.text if data.strip()]
        return code, text

    code, text = places(wrapcode=True)
    return (
        len(code) == 1
        and "pre" in code[0]
        and all("code" in around for around in text)
        and places()[0] == []
    )
