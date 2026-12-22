import click
import click.parser
from click.testing import CliRunner
from harness import check, instead, skip

# The deprecated names still exist after the change but warn when read; the
# harness silences warnings.


@check("group-multi")
def group_is_a_multicommand():
    # Not issubclass(): 8.2 fakes a "yes" there to keep old code running.
    return click.MultiCommand in click.Group.__mro__


@instead("group-multi")
def group_is_built_on_command():
    return click.Group.__bases__ == (click.Command,)


def custom(base):
    class Custom(base):
        def list_commands(self, ctx):
            return ["hi"]

        def get_command(self, ctx, name):
            return click.Command("hi", callback=lambda: click.echo("hello"))

    return Custom("x")


@check("subclass-multi")
def subclass_multicommand():
    result = CliRunner().invoke(custom(click.MultiCommand), ["hi"])
    return result.output == "hello\n"


@check("lazy-loading")
def lazy_loading():
    return all(
        hasattr(click.MultiCommand, name) for name in ("list_commands", "get_command")
    )


@check("error-handling")
def main_lives_in_basecommand():
    return "main" in vars(click.BaseCommand)


@instead("error-handling")
def main_lives_in_command():
    return "main" in vars(click.Command)


@check("version-attr")
def version_attribute():
    return click.__version__.count(".") >= 2


@check("split-arg")
def split_arg_from_parser():
    from click.parser import split_arg_string

    return split_arg_string("a 'b c'") == ["a", "b c"]


@check("multicommand-callback")
def result_callback():
    got = []
    group = click.Group("x", chain=True)
    group.add_command(click.Command("one", callback=lambda: 1))
    group.add_command(click.Command("two", callback=lambda: 2))
    group.result_callback()(got.append)
    CliRunner().invoke(group, ["one", "two"])
    return got == [[1, 2]]


skip("virtualenv", "Advice about what is recommended, not behaviour")
