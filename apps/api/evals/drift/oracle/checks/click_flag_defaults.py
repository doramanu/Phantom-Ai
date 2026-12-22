import click
from click.testing import CliRunner
from harness import check, instead


def run(params, args=(), env=None):
    """The values the command received, plus its output."""
    seen = {}
    command = click.Command("x", params=params, callback=lambda **kw: seen.update(kw))
    result = CliRunner().invoke(command, list(args), env=env)
    if result.exit_code:
        raise RuntimeError(result.output)
    return seen, result.output


@check("default-flag")
def default_flag():
    params = [
        click.Option(["--upper", "way"], flag_value="upper", default=True),
        click.Option(["--lower", "way"], flag_value="lower"),
    ]
    return run(params)[0]["way"] == "upper"


@check("flag-value")
def flag_value():
    option = click.Option(["--upper", "way"], flag_value="upper")
    return run([option], ["--upper"])[0]["way"] == "upper"


@check("optional-value")
def optional_value():
    option = click.Option(
        ["--name"], is_flag=False, flag_value="Flag", default="Default"
    )
    # Only the claim itself. (In 8.3.0 a bare --name fails; that is another claim.)
    return run([option], ["--name", "x"])[0]["name"] == "x"


@check("boolean")
def boolean():
    option = click.Option(["--shout"], is_flag=True)
    return (run([option])[0]["shout"], run([option], ["--shout"])[0]["shout"]) == (
        False,
        True,
    )


@check("envvar-list")
def envvar_list():
    option = click.Option(["--who"], envvar=["FIRST_WHO", "SECOND_WHO"])
    env = {"FIRST_WHO": "a", "SECOND_WHO": "b"}
    return run([option], env=env)[0]["who"] == "a"


@check("type-from-default")
def type_from_default():
    return run([click.Argument(["n"], default=1)], ["5"])[0]["n"] == 5


def help_text():
    option = click.Option(["--gr"], is_flag=True, show_default=True, default=False)
    return run([option], ["--help"])[1]


@check("hidden-false")
def hidden_false():
    return "default" not in help_text().split("--gr", 1)[1].split("--help")[0]


@instead("hidden-false")
def false_is_shown():
    return "default: False" in help_text()


@check("default-source")
def default_source():
    return run([click.Option(["--n"], default=7)])[0]["n"] == 7
