"""Command line interface. Thin: parse arguments, call the adapter, print."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Annotated

import typer

from aws_diagram_generator import __version__
from aws_diagram_generator.adapters import draw as drawing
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


def _layout(value: str) -> str:
    if value not in drawing.LAYOUTS:
        raise typer.BadParameter(f"use one of: {', '.join(drawing.LAYOUTS)}")
    return value


def _drawio_file(value: Path | None) -> Path | None:
    if value is not None and value.suffix != ".drawio":
        raise typer.BadParameter(
            "the output must end in .drawio, so a template is never overwritten"
        )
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


@app.command()
def draw(
    path: Annotated[Path, typer.Argument(help="A CloudFormation or SAM template (JSON or YAML).")],
    output: Annotated[
        Path | None,
        typer.Option(
            "--output",
            "-o",
            callback=_drawio_file,
            help="Where to write the diagram, a .drawio file. Default: the template's name here.",
        ),
    ] = None,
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
    layout: Annotated[
        str,
        typer.Option(
            callback=_layout,
            help="auto: Graphviz dot if installed, else a nested grid. Or dot, or grid.",
        ),
    ] = "auto",
    svg: Annotated[bool, typer.Option("--svg", help="Also export an SVG with draw.io.")] = False,
    png: Annotated[bool, typer.Option("--png", help="Also export a PNG with draw.io.")] = False,
) -> None:
    """Draw a template as a .drawio file. Exit 1 if refused, 3 if something asked for is missing."""
    target = output if output is not None else Path(f"{path.stem}.drawio")
    exports = tuple(fmt for fmt, wanted in (("svg", svg), ("png", png)) if wanted)
    result = drawing.draw(path, target, Options(account=account, region=region), layout, exports)
    for line in result.messages:
        typer.echo(line, err=True)
    for written in result.written:
        typer.echo(f"wrote {written}")
    raise typer.Exit(result.exit_code)
