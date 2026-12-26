import asyncio
import re
from io import StringIO

from harness import check, instead, skip
from rich.console import Console
from rich.text import Text
from textual.app import App, SystemCommand
from textual.validation import Integer, Number
from textual.widgets import Input, RichLog, Static, Tree


def drive(widget, script, setup=None):
    """Runs an app without a terminal and returns what the script saw."""
    seen = []

    class Demo(App):
        def compose(self):
            yield widget

        def get_system_commands(self, screen):
            yield SystemCommand("Zap dark mode", "help", lambda: None)
            yield SystemCommand("Ring a bell", "help", lambda: None)

    async def main():
        app = Demo()
        if setup:
            setup(app)
        async with app.run_test() as pilot:
            await pilot.pause()
            seen.append(await script(app, pilot))

    asyncio.run(main())
    return seen[0]


def themeable_colors(setup=None):
    """The codes of the 16 themeable colors that the app sends to a terminal."""

    async def script(app, pilot):
        out = StringIO()
        console = Console(
            file=out,
            force_terminal=True,
            color_system="truecolor",
            legacy_windows=False,
        )
        console.print(app.screen._compositor.render_update(full=True))
        return out.getvalue()

    text = drive(Static(Text("warm", style="red on blue")), script, setup)
    assert "warm" in text
    found = set()
    for codes in re.findall(r"\x1b\[([\d;]+)m", text):
        codes = re.sub(r"[34]8;2;\d+;\d+;\d+|[34]8;5;\d+", "", codes)
        found |= {int(c) for c in codes.split(";") if c}
    return found & {*range(30, 38), *range(40, 48), *range(90, 98), *range(100, 108)}


def allow_ansi(app):
    app.ansi_color = True  # an attribute without meaning where no such switch exists


@check("ansi-never")
def ansi_never():
    return not themeable_colors() and not themeable_colors(allow_ansi)


@instead("ansi-never")
def ansi_with_the_switch():
    return not themeable_colors() and themeable_colors(allow_ansi) == {31, 44}


def typed(keys, **options):
    async def script(app, pilot):
        await pilot.press(*keys)
        return app.query_one(Input).value

    return drive(Input(**options), script)


@check("integer-input")
def integer_input():
    return (
        typed("-1x2.3e", type="integer") == "-123"
        and typed("1x2.3", type="text") == "1x2.3"
    )


@check("type-validator")
def type_validator():
    async def script(app, pilot):
        return None

    kinds = {}
    for kind in ("integer", "number", "text"):
        field = Input(type=kind)
        drive(field, script)
        kinds[kind] = [type(v) for v in field.validators]
    return kinds == {"integer": [Integer], "number": [Number], "text": []}


@check("max-length")
def max_length():
    return typed("abcdef", max_length=4) == "abcd"


@check("valid-empty")
def valid_empty():
    empty = Input(validators=[Number()], valid_empty=True)
    strict = Input(validators=[Number()])
    return empty.validate("") is None and not strict.validate("").is_valid


@check("log-end")
def log_end():
    async def script(app, pilot):
        log = app.query_one(RichLog)
        for word in ("first", "second", "third"):
            log.write(word)
        await pilot.pause()
        return [line.text.strip() for line in log.lines]

    return drive(RichLog(), script) == ["first", "second", "third"]


@check("tree-space")
def tree_space():
    async def script(app, pilot):
        tree = app.query_one(Tree)
        tree.root.add("child")
        tree.focus()
        states = [tree.root.is_expanded]
        for _ in range(2):
            await pilot.press("space")
            await pilot.pause()
            states.append(tree.root.is_expanded)
        return states

    return drive(Tree("root"), script) == [False, True, False]


@check("palette-fuzzy")
def palette_fuzzy():
    async def script(app, pilot):
        await pilot.press("ctrl+p")
        await pilot.press("d", "m")
        from textual.command import CommandList

        for _ in range(100):
            await pilot.pause(0.05)
            options = app.screen.query_one(CommandList)
            if options.option_count == 1:
                break
        out = StringIO()
        for i in range(options.option_count):
            Console(file=out, width=80).print(options.get_option_at_index(i).prompt)
        return out.getvalue()

    shown = drive(Static("x"), script)
    return "Zap dark mode" in shown and "Ring a bell" not in shown


skip(
    "ansi-never",
    "Still true by default; a new switch allows it, so the answer depends on how it is read",
)
