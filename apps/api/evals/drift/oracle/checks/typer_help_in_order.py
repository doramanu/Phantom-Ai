import typer
from harness import check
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


@check("mix-stderr")
def mix_stderr():
    result = run("warn", runner=CliRunner(mix_stderr=False))
    return (result.stdout, result.stderr) == ("fine\n", "careful\n")


@check("exit")
def exit_normally():
    result = run("stop")
    return result.exit_code == 0 and result.stdout == "before\n"


@check("exit-code")
def exit_code():
    return run("stop", "--code", "3").exit_code == 3


@check("abort")
def aborted():
    result = run("abort")
    return result.exit_code == 1 and "Aborted" in result.output


@check("command-names")
def command_names():
    text = run("--help").output
    return "create" in text and "remove-all" in text


@check("no-args-help")
def no_args_help():
    helpful = typer.Typer(no_args_is_help=True)
    helpful.command()(create)
    helpful.command()(abort)
    return "Usage:" in CliRunner().invoke(helpful, []).output


@check("input")
def typed():
    return "Removing: True" in run("remove-all", input="y\n").output
