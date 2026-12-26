import asyncio

from harness import check, instead
from textual.app import App
from textual.containers import VerticalScroll
from textual.css.query import NoMatches, QueryError, TooManyMatches, WrongType
from textual.widgets import Button, Label, MaskedInput, Static


def drive(make, script):
    """Runs an app without a terminal and returns what the script saw."""
    seen = []

    class Demo(App):
        def compose(self):
            yield from make()

    async def main():
        async with Demo().run_test() as pilot:
            await pilot.pause()
            seen.append(await script(pilot.app, pilot))

    asyncio.run(main())
    return seen[0]


def chat():
    with VerticalScroll():
        yield Static("\n".join(f"line {i}" for i in range(50)))
        yield Static("answer", id="answer")


async def settle(pilot):
    for _ in range(5):
        await pilot.pause(0.02)


async def follow(app, pilot, anchored):
    """Anchors a widget and says after each step if the end of the answer is shown,
    and how far the container was scrolled."""
    view, answer = app.query_one(VerticalScroll), app.query_one("#answer")
    steps = []

    async def look():
        await settle(pilot)
        shown = 0 < answer.region.bottom <= view.region.bottom
        steps.append((shown, view.scroll_y > 0))

    await look()
    (view if anchored == "container" else answer).anchor()
    await look()
    answer.update("\n".join(["more"] * 10))
    await look()
    return steps


STAYS = [(False, False), (False, False), (False, False)]
FOLLOWS = [(False, False), (True, True), (True, True)]


@check("anchor-in-view")
def anchor_in_view():
    return drive(chat, lambda app, pilot: follow(app, pilot, "widget")) == FOLLOWS


@instead("anchor-in-view")
def anchor_the_container():
    # Anchoring the widget does nothing to its container; the container is anchored now.
    return (
        drive(chat, lambda app, pilot: follow(app, pilot, "widget")) == STAYS
        and drive(chat, lambda app, pilot: follow(app, pilot, "container")) == FOLLOWS
    )


@check("clear-anchor")
def clear_anchor():
    async def script(app, pilot):
        answer = app.query_one("#answer")
        answer.clear_anchor()  # not anchored yet: nothing happens
        answer.anchor()
        before = answer.is_anchored
        answer.clear_anchor()
        return before, answer.is_anchored

    return drive(chat, script) == (True, False)


@instead("clear-anchor")
def no_clear_anchor():
    async def script(app, pilot):
        view = app.query_one(VerticalScroll)
        view.anchor()
        before = view.is_anchored
        try:
            view.clear_anchor()
        except AttributeError as exc:
            message = str(exc)
        else:
            return False
        view.anchor(False)
        return "clear_anchor" in message and before and not view.is_anchored

    return drive(chat, script)


def buttons():
    yield Button("Send", id="send", classes="disabled")
    yield Label("Text", id="text", classes="disabled")
    yield Label("More", id="more")


def ask(question):
    """The answer of a query, or the class of the error."""

    async def script(app, pilot):
        try:
            return question(app)
        except QueryError as exc:
            return type(exc)

    return drive(buttons, script)


@check("expected-type")
def expected_type():
    right = ask(lambda app: app.query_one("#send", Button))
    wrong = ask(lambda app: app.query_one("#text", Button))
    return isinstance(right, Button) and wrong in (NoMatches, WrongType)


@check("exactly-one")
def exactly_one():
    return (
        ask(lambda app: app.query_exactly_one("Label")) is TooManyMatches
        and isinstance(ask(lambda app: app.query_one("Label")), Label)
        and isinstance(ask(lambda app: app.query_exactly_one("Button")), Button)
    )


@check("no-matches")
def no_matches():
    return ask(lambda app: app.query_one("#missing")) is NoMatches


@check("last-wrong-type")
def last_wrong_type():
    return ask(
        lambda app: app.query(".disabled").last(Button)
    ) is WrongType and isinstance(
        ask(lambda app: app.query(".disabled").last(Label)), Label
    )


def typed(template, keys):
    async def script(app, pilot):
        app.query_one(MaskedInput).focus()
        await pilot.press(*keys)
        return app.query_one(MaskedInput).value

    return drive(lambda: [MaskedInput(template)], script)


@check("mask-length")
def mask_length():
    return typed("9999", "123456") == "1234"


@check("mask-uppercase")
def mask_uppercase():
    return typed(">AAAA", "abcd") == "ABCD" and typed("AAAA", "abcd") == "abcd"
