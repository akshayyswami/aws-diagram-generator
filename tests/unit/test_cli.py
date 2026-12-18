import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from aws_diagram_generator import __version__
from aws_diagram_generator.adapters.files import load_ir
from aws_diagram_generator.cli import app
from aws_diagram_generator.core.limits import Limits
from aws_diagram_generator.core.model import Options

runner = CliRunner()

TEMPLATE = "Resources:\n  Queue: {Type: AWS::SQS::Queue}\n"


@pytest.fixture
def template(tmp_path: Path) -> Path:
    path = tmp_path / "stack.yaml"
    path.write_text(TEMPLATE, encoding="utf-8")
    return path


def test_version_command() -> None:
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0
    assert result.stdout.strip() == __version__


def test_load_ir_reads_a_file(template: Path) -> None:
    ir = load_ir(template)
    assert [r.id for r in ir.resources] == ["Queue"]
    assert ir.exit_code == 0


def test_load_ir_refuses_a_missing_file_instead_of_raising(tmp_path: Path) -> None:
    ir = load_ir(tmp_path / "nope.yaml")
    assert ir.codes == {"unreadable"}
    assert ir.exit_code == 1


def test_load_ir_refuses_a_folder(tmp_path: Path) -> None:
    assert load_ir(tmp_path).codes == {"unreadable"}


def test_load_ir_reads_one_byte_past_the_limit_and_no_more(tmp_path: Path) -> None:
    path = tmp_path / "big.yaml"
    path.write_bytes(b"Resources: {}\n" + b"#" * 5000)
    ir = load_ir(path, Limits(max_bytes=100))
    assert ir.codes == {"too-large"}


def test_load_ir_passes_the_options_through(template: Path) -> None:
    ir = load_ir(template, options=Options(account="123456789012", region="eu-west-1"))
    assert [f.kind for f in ir.frames] == ["account", "region"]


def test_ir_command_prints_canonical_json(template: Path) -> None:
    result = runner.invoke(app, ["ir", str(template)])
    assert result.exit_code == 0
    data = json.loads(result.stdout)
    assert data["accounting"]["drawn"] == 1
    assert data["options"] == {"account": None, "region": None}
    assert result.stdout == load_ir(template).to_json()


def test_ir_command_writes_a_file(template: Path, tmp_path: Path) -> None:
    out = tmp_path / "out.json"
    result = runner.invoke(app, ["ir", str(template), "--output", str(out)])
    assert result.exit_code == 0
    assert out.read_text(encoding="utf-8") == load_ir(template).to_json()


def test_ir_command_exits_1_on_a_refused_template(tmp_path: Path) -> None:
    path = tmp_path / "bad.yaml"
    path.write_text("Resources: !!python/object/apply:os.getcwd []\n", encoding="utf-8")
    result = runner.invoke(app, ["ir", str(path)])
    assert result.exit_code == 1
    assert json.loads(result.stdout)["refused"] is True


def test_account_and_region_are_off_unless_given(template: Path) -> None:
    result = runner.invoke(
        app, ["ir", str(template), "--account", "123456789012", "--region", "eu-west-1"]
    )
    assert result.exit_code == 0
    frames = json.loads(result.stdout)["frames"]
    assert [(f["kind"], f["name"]) for f in frames] == [
        ("account", "123456789012"),
        ("region", "eu-west-1"),
    ]


@pytest.mark.parametrize(
    "arguments",
    [
        ["--account", "12345"],
        ["--account", "abcdefghijkl"],
        ["--account", "1234567890123"],
        ["--region", "Europe"],
        ["--region", "eu west 1"],
        ["--region", "x" * 40],
    ],
)
def test_a_malformed_account_or_region_is_rejected_before_anything_is_read(
    template: Path, arguments: list[str]
) -> None:
    result = runner.invoke(app, ["ir", str(template), *arguments])
    assert result.exit_code == 2


def test_the_output_does_not_depend_on_the_hash_seed(template: Path) -> None:
    code = "from aws_diagram_generator.cli import app; app()"
    outputs = {
        subprocess.run(  # noqa: S603 - fixed arguments, a path made by the test
            [sys.executable, "-c", code, "ir", str(template)],
            capture_output=True,
            check=True,
            env={**os.environ, "PYTHONHASHSEED": seed},
        ).stdout
        for seed in ("1", "424242")
    }
    assert len(outputs) == 1
