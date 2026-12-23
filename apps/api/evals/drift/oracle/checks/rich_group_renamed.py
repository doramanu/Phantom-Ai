import io

import rich.console
import rich.repr
from harness import check


def printed(item):
    console = rich.console.Console(file=io.StringIO(), width=60)
    console.print(item)
    return console.file.getvalue().split()


@check("render-group")
def render_group():
    return printed(rich.console.RenderGroup("one", "two")) == ["one", "two"]


@check("decorator")
def decorator():
    @rich.console.render_group()
    def rows():
        yield "one"
        yield "two"

    return printed(rows()) == ["one", "two"]


@rich.repr.auto
class Bird:
    def __init__(self, name, fly=True):
        self.name, self.fly = name, fly


@rich.repr.auto(angular=True)
class Angular:
    def __init__(self, name):
        self.name = name


@rich.repr.auto
class Own:
    def __rich_repr__(self):
        yield "first"
        yield "seen", 1, 2
        yield "hidden", 2, 2


@check("argument")
def argument():
    return repr(Own()).startswith("Own('first'")


@check("default-hidden")
def default_hidden():
    return repr(Own()) == "Own('first', seen=1)"


@check("auto")
def auto():
    return repr(Bird("gull", fly=False)) == "Bird('gull', fly=False)"


@check("auto-repr")
def auto_repr():
    return repr(Bird("gull")) == "Bird('gull')"


@check("angular")
def angular():
    return repr(Angular("gull")) == "<Angular 'gull'>"
