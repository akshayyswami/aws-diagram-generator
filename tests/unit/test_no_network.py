"""The README says the tool makes no network calls. This test makes that claim fail loudly."""

from __future__ import annotations

import socket
from pathlib import Path

import pytest
from typer.testing import CliRunner

from aws_diagram_generator.cli import app

ROOT = Path(__file__).resolve().parents[2]
DEV_STACK = ROOT / "evals" / "fixtures" / "stacks" / "ecs-fargate-private-vpc.yaml"


class NetworkUsedError(AssertionError):
    pass


@pytest.fixture
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args: object, **_kwargs: object) -> None:
        raise NetworkUsedError("the tool tried to use the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


def test_the_guard_itself_stops_a_connection(no_network: None) -> None:
    with pytest.raises(NetworkUsedError):
        socket.create_connection(("127.0.0.1", 9))


def test_a_template_is_read_without_the_network(no_network: None, tmp_path: Path) -> None:
    path = tmp_path / "stack.yaml"
    path.write_text("Resources:\n  Queue: {Type: AWS::SQS::Queue}\n", encoding="utf-8")
    result = CliRunner().invoke(app, ["ir", str(path), "--account", "123456789012"])
    assert result.exit_code == 0
    assert not isinstance(result.exception, NetworkUsedError)


def test_a_dev_stack_is_read_without_the_network(no_network: None) -> None:
    result = CliRunner().invoke(app, ["ir", str(DEV_STACK)])
    assert result.exit_code == 0
    assert not isinstance(result.exception, NetworkUsedError)


@pytest.mark.parametrize("layout", ["grid", "auto"])
def test_a_dev_stack_is_drawn_without_the_network(
    no_network: None, tmp_path: Path, layout: str
) -> None:
    """This guards the Python process. Graphviz and draw.io are separate programs it may run."""
    out = tmp_path / "picture.drawio"
    result = CliRunner().invoke(app, ["draw", str(DEV_STACK), "-o", str(out), "--layout", layout])
    assert result.exit_code == 0
    assert not isinstance(result.exception, NetworkUsedError)
    assert out.stat().st_size > 0
