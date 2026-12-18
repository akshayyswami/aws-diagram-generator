from typer.testing import CliRunner

from aws_diagram_generator import __version__
from aws_diagram_generator.cli import app

runner = CliRunner()


def test_version_command() -> None:
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0
    assert result.stdout.strip() == __version__
