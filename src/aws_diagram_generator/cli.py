"""Command line interface. Thin: parse arguments, call the adapter, print."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Annotated

import typer

from aws_diagram_generator import __version__
from aws_diagram_generator.adapters.files import load_ir
from aws_diagram_generator.core.model import Options

app = typer.Typer(help="aws-diagram-generator command line.", no_args_is_help=True)

_ACCOUNT = re.compile(r"\d{12}")
_REGION = re.compile(r"[a-z]{2}(-[a-z]+)+-\d{1,2}")


def _account(value: str | None) -> str | None:
    if value is not None and not _ACCOUNT.fullmatch(value):
        raise typer.BadParameter("an account is 12 digits")
    return value


def _region(value: str | None) -> str | None:
    if value is not None and not (len(value) <= 30 and _REGION.fullmatch(value)):
        raise typer.BadParameter("a region looks like eu-west-1")
    return value


@app.callback()
def main() -> None:
    """aws-diagram-generator command line."""


@app.command()
def version() -> None:
    """Print the version."""
    typer.echo(__version__)


@app.command()
def ir(
    path: Annotated[Path, typer.Argument(help="A CloudFormation or SAM template (JSON or YAML).")],
    account: Annotated[
        str | None,
        typer.Option(
            callback=_account, help="Draw an account frame with this 12 digit ID. Off by default."
        ),
    ] = None,
    region: Annotated[
        str | None,
        typer.Option(callback=_region, help="Draw a region frame with this name. Off by default."),
    ] = None,
    output: Annotated[
        Path | None, typer.Option("--output", "-o", help="Write the IR here, not to stdout.")
    ] = None,
) -> None:
    """Print the IR of a template as JSON. Exit 1 if the template is refused."""
    built = load_ir(path, options=Options(account=account, region=region))
    text = built.to_json()
    if output is None:
        typer.echo(text, nl=False)
    else:
        output.write_text(text, encoding="utf-8")
    raise typer.Exit(built.exit_code)
