import typer
from harness import check, instead
from typer.testing import CliRunner

app = typer.Typer()


@app.command()
def create(name: str):
    typer.echo(f"Creating {name}")


@app.command()
def remove_all(yes: bool = typer.Option(..., prompt="Sure?")):
    typer.echo(f"Removing: {yes}")


@app.command()
def stop(code: int = 0):
    typer.echo("before")
    raise typer.Exit(code)
    typer.echo("after")


@app.command()
def abort():
    raise typer.Abort()


@app.command()
def warn():
    typer.echo("fine")
    typer.echo("careful", err=True)


def run(*args, runner=None, **kwargs):
    return (runner or CliRunner()).invoke(app, list(args), **kwargs)


def separate():
    try:
        return CliRunner(mix_stderr=False)
    except TypeError:
        return None


def readable(runner):
    """Can the error output be read on its own?"""
    try:
        return run("warn", runner=runner).stderr == "careful\n"
    except ValueError:
        return False


@check("mix-stderr")
def mix_stderr():
    runner = separate()
    return runner is not None and readable(runner)


@instead("mix-stderr")
def argument_is_gone():
    return separate() is None and readable(CliRunner())


@check("needs-setting")
def needs_setting():
    return not readable(CliRunner())


@instead("needs-setting")
def always_readable():
    return readable(CliRunner())


@check("invoke-list")
def invoke_list():
    return run("create", "ann").stdout == "Creating ann\n"


@check("exit-zero")
def exit_zero():
    return run("create", "ann").exit_code == 0 != run("create").exit_code


@check("input")
def typed():
    return "Removing: True" in run("remove-all", input="y\n").output


@check("unmodified")
def unmodified():
    def plain():
        return 5

    return typer.Typer().command()(plain) is plain


@check("command-names")
def command_names():
    text = run("--help").output
    return "create" in text and "remove-all" in text
