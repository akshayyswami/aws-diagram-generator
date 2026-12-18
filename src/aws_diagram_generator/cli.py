"""Command line interface. Thin: parse arguments, call core, print."""

from __future__ import annotations

import typer

from aws_diagram_generator import __version__

app = typer.Typer(help="aws-diagram-generator command line.", no_args_is_help=True)


@app.callback()
def main() -> None:
    """aws-diagram-generator command line."""


@app.command()
def version() -> None:
    """Print the version."""
    typer.echo(__version__)
