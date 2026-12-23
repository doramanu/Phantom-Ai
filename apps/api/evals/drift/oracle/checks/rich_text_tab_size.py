import io

from harness import check, instead
from rich.console import Console
from rich.markup import escape
from rich.text import Text


def printed(item):
    console = Console(file=io.StringIO(), width=60)
    console.print(item)
    return console.file.getvalue().rstrip()


@check("tab-default")
def tab_default():
    return Text("a").tab_size == 8


@instead("tab-default")
def no_own_tab_size():
    return Text("a").tab_size is None


def expanded():
    text = Text("a\tb")
    try:
        text.expand_tabs()
    except AssertionError:
        return None
    return text.plain.rstrip()


@check("expand-default")
def expand_default():
    return expanded() == "a" + " " * 7 + "b"


@instead("expand-default")
def a_size_is_needed():
    text = Text("a\tb")
    text.expand_tabs(8)
    return expanded() is None and text.plain.rstrip() == "a" + " " * 7 + "b"


@check("tab-size")
def tab_size():
    return printed(Text("a\tb", tab_size=4)) == "a   b"


@check("from-ansi")
def from_ansi():
    text = Text.from_ansi("\033[1mHello\033[0m")
    return text.plain == "Hello" and len(text.spans) == 1


@check("escape")
def escaped():
    return printed(escape("[bold]hi")) == "[bold]hi" and printed("[bold]hi") == "hi"


@check("in-place")
def in_place():
    text = Text("Hello, World!")
    result = text.stylize("bold", 0, 6)
    return result is None and [(s.start, s.end) for s in text.spans] == [(0, 6)]


@check("append-chain")
def append_chain():
    text = Text()
    return (
        text.append("Hello").append(" World!") is text and text.plain == "Hello World!"
    )


@check("assemble")
def assemble():
    text = Text.assemble(("Hello", "bold"), " World!")
    return text.plain == "Hello World!" and len(text.spans) == 1
