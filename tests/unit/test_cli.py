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


# --- first-use polish ------------------------------------------------------------------------


def test_version_flag() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert result.stdout.strip() == __version__


def test_the_usage_line_names_the_argument_path() -> None:
    for command in ("draw", "ir"):
        result = runner.invoke(app, [command])
        assert result.exit_code == 2
        assert "{path}" not in result.output
        assert "PATH" in result.output


def test_a_missing_file_says_so_in_words(tmp_path: Path) -> None:
    note = load_ir(tmp_path / "nope.yaml").not_checked[0]
    assert note.code == "unreadable"
    assert note.detail == "no such file"


def test_a_folder_says_so_and_points_at_a_template_file(tmp_path: Path) -> None:
    note = load_ir(tmp_path).not_checked[0]
    assert note.code == "unreadable"
    assert "is a folder" in note.detail
    assert ".template.json" in note.detail


@pytest.mark.skipif(os.geteuid() == 0, reason="root can read any file")
def test_a_file_that_cannot_be_read_says_permission_denied(tmp_path: Path) -> None:
    locked = tmp_path / "locked.yaml"
    locked.write_text(TEMPLATE, encoding="utf-8")
    locked.chmod(0)
    try:
        note = load_ir(locked).not_checked[0]
    finally:
        locked.chmod(0o600)
    assert note.detail == "permission denied"


def test_ir_of_a_refused_template_also_says_so_on_stderr(tmp_path: Path) -> None:
    result = runner.invoke(app, ["ir", str(tmp_path / "nope.yaml")])
    assert result.exit_code == 1
    assert "refused: unreadable: no such file" in result.stderr
    assert json.loads(result.stdout)["refused"] is True


def test_ir_output_must_end_in_json_so_a_template_is_never_replaced(template: Path) -> None:
    before = template.read_text(encoding="utf-8")
    result = runner.invoke(app, ["ir", str(template), "-o", str(template)])
    assert result.exit_code == 2
    assert template.read_text(encoding="utf-8") == before


def test_ir_keeps_an_existing_output_that_differs_unless_forced(
    template: Path, tmp_path: Path
) -> None:
    out = tmp_path / "out.json"
    out.write_text("mine", encoding="utf-8")
    kept = runner.invoke(app, ["ir", str(template), "-o", str(out)])
    assert kept.exit_code == 3
    assert "--force" in kept.stderr
    assert out.read_text(encoding="utf-8") == "mine"
    forced = runner.invoke(app, ["ir", str(template), "-o", str(out), "--force"])
    assert forced.exit_code == 0
    assert out.read_text(encoding="utf-8") == load_ir(template).to_json()
    again = runner.invoke(app, ["ir", str(template), "-o", str(out)])
    assert again.exit_code == 0


def test_ir_does_not_write_through_a_link(template: Path, tmp_path: Path) -> None:
    victim = tmp_path / "victim.txt"
    victim.write_text("keep", encoding="utf-8")
    out = tmp_path / "out.json"
    out.symlink_to(victim)
    result = runner.invoke(app, ["ir", str(template), "-o", str(out), "--force"])
    assert result.exit_code == 3
    assert victim.read_text(encoding="utf-8") == "keep"


def test_ir_prints_a_logical_id_with_a_lone_surrogate_instead_of_crashing(tmp_path: Path) -> None:
    path = tmp_path / "odd.json"
    path.write_text('{"Resources": {"A\\ud800": {"Type": "AWS::SQS::Queue"}}}', encoding="utf-8")
    result = runner.invoke(app, ["ir", str(path)])
    assert result.exit_code == 0
    assert "\\ud800" in result.stdout
