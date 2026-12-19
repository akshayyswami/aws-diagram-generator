"""Drawing a template to a file: the layout fallback, the export through draw.io, the guards."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "evals") not in sys.path:
    sys.path.insert(0, str(ROOT / "evals"))

from harness import drawfile  # noqa: E402

from aws_diagram_generator.adapters import draw, drawio_cli, graphviz  # noqa: E402
from aws_diagram_generator.cli import app  # noqa: E402
from aws_diagram_generator.core.model import Options  # noqa: E402

runner = CliRunner()

TEMPLATE = """\
Resources:
  Vpc: {Type: AWS::EC2::VPC}
  S: {Type: AWS::EC2::Subnet, Properties: {VpcId: !Ref Vpc, AvailabilityZone: us-east-1a}}
  Fn: {Type: AWS::Lambda::Function, Properties: {VpcConfig: {SubnetIds: [!Ref S]}}}
  Queue: {Type: AWS::SQS::Queue, Properties: {RedrivePolicy: !Ref Fn}}
  Role: {Type: AWS::IAM::Role}
"""

needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz is not installed")


@pytest.fixture
def template(tmp_path: Path) -> Path:
    path = tmp_path / "stack.yaml"
    path.write_text(TEMPLATE, encoding="utf-8")
    return path


def fake_program(path: Path, body: str) -> str:
    path.write_text(f"#!/bin/sh\n{body}\n")
    path.chmod(0o755)
    return str(path)


def read(path: Path) -> drawfile.Drawing:
    return drawfile.read(path.read_bytes())


def no_graphviz(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(graphviz, "find_dot", lambda: None)


def test_the_grid_layout_writes_a_sound_file_and_says_nothing(
    template: Path, tmp_path: Path
) -> None:
    out = tmp_path / "out.drawio"
    result = draw.draw(template, out, layout="grid")
    assert result.exit_code == 0
    assert result.messages == ()
    drawing = read(out)
    assert drawfile.problems(drawing) == []
    assert drawfile.overlaps(drawing) == []
    assert "layout-engine" not in out.read_text(encoding="utf-8")


def test_auto_falls_back_to_the_grid_and_the_file_says_so(
    template: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    no_graphviz(monkeypatch)
    out = tmp_path / "out.drawio"
    result = draw.draw(template, out, layout="auto")
    assert result.exit_code == 0
    assert any("layout-engine" in line for line in result.messages)
    text = out.read_text(encoding="utf-8")
    assert "not checked: layout-engine (1): Graphviz dot not found" in text
    assert drawfile.problems(read(out)) == []


def test_asking_for_dot_without_dot_writes_nothing_and_exits_3(
    template: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    no_graphviz(monkeypatch)
    out = tmp_path / "out.drawio"
    result = draw.draw(template, out, layout="dot")
    assert result.exit_code == 3
    assert not out.exists()
    assert any("Graphviz dot not found" in line for line in result.messages)


def test_a_dot_that_fails_in_auto_falls_back_and_says_why(
    template: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = fake_program(tmp_path / "dot", "echo broken >&2; exit 1")
    monkeypatch.setattr(graphviz, "find_dot", lambda: fake)
    out = tmp_path / "out.drawio"
    result = draw.draw(template, out, layout="auto")
    assert result.exit_code == 0
    assert "dot failed: broken" in out.read_text(encoding="utf-8")


@needs_dot
def test_real_dot_draws_the_same_bytes_twice(template: Path, tmp_path: Path) -> None:
    first, second = tmp_path / "a.drawio", tmp_path / "b.drawio"
    assert draw.draw(template, first, layout="dot").exit_code == 0
    assert draw.draw(template, second, layout="dot").exit_code == 0
    assert first.read_bytes() == second.read_bytes()
    assert drawfile.problems(read(first)) == []
    assert drawfile.overlaps(read(first)) == []


def test_a_refused_template_writes_nothing_and_exits_1(tmp_path: Path) -> None:
    bad = tmp_path / "bad.yaml"
    bad.write_text("a: &x [1]\nb: *x\n", encoding="utf-8")
    out = tmp_path / "out.drawio"
    result = draw.draw(bad, out, layout="grid")
    assert result.exit_code == 1
    assert not out.exists()
    assert any("alias" in line for line in result.messages)


def test_account_and_region_reach_the_file(template: Path, tmp_path: Path) -> None:
    out = tmp_path / "out.drawio"
    draw.draw(template, out, Options(account="123456789012", region="eu-west-1"), layout="grid")
    labels = {cell.label for cell in read(out).cells}
    assert {"123456789012", "eu-west-1"} <= labels


def test_an_output_that_cannot_be_written_is_exit_3(template: Path, tmp_path: Path) -> None:
    result = draw.draw(template, tmp_path / "no-such-folder" / "out.drawio", layout="grid")
    assert result.exit_code == 3
    assert any("could not write" in line for line in result.messages)


def test_an_export_without_drawio_is_not_checked_and_the_file_is_still_written(
    template: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(drawio_cli, "find_drawio", lambda: None)
    out = tmp_path / "out.drawio"
    result = draw.draw(template, out, layout="grid", exports=("svg",))
    assert out.exists()
    assert result.exit_code == 3
    assert any(line.startswith("not checked: draw.io not found") for line in result.messages)
    assert not (tmp_path / "out.svg").exists()


def test_an_export_runs_drawio_once_per_format_next_to_the_file(
    template: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log = tmp_path / "calls.txt"
    fake = fake_program(
        tmp_path / "drawio",
        f'echo "$@" >> "{log}"\n'
        'while [ $# -gt 0 ]; do [ "$1" = "-o" ] && echo x > "$2"; shift; done',
    )
    monkeypatch.setattr(drawio_cli, "find_drawio", lambda: fake)
    out = tmp_path / "out.drawio"
    result = draw.draw(template, out, layout="grid", exports=("svg", "png"))
    assert result.exit_code == 0
    assert (tmp_path / "out.svg").exists()
    assert (tmp_path / "out.png").exists()
    calls = log.read_text().splitlines()
    assert len(calls) == 2
    assert calls[0].startswith("-x -f svg -o ")
    assert calls[0].endswith(str(out))


def test_the_paths_given_to_drawio_are_absolute_so_none_can_read_as_a_flag(
    template: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log = tmp_path / "calls.txt"
    fake = fake_program(
        tmp_path / "drawio",
        f'echo "$@" >> "{log}"\n'
        'while [ $# -gt 0 ]; do [ "$1" = "-o" ] && echo x > "$2"; shift; done',
    )
    monkeypatch.setattr(drawio_cli, "find_drawio", lambda: fake)
    monkeypatch.chdir(tmp_path)
    result = draw.draw(template, Path("-odd.drawio"), layout="grid", exports=("svg",))
    assert result.exit_code == 0
    words = log.read_text().split()
    assert words[:3] == ["-x", "-f", "svg"]
    assert words[3] == "-o"
    assert all(word.startswith("/") for word in words[4:])
    assert words[-1].endswith("-odd.drawio")


def test_an_export_that_fails_or_writes_nothing_is_reported(
    template: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = fake_program(tmp_path / "drawio", "exit 0")
    monkeypatch.setattr(drawio_cli, "find_drawio", lambda: fake)
    result = draw.draw(template, tmp_path / "out.drawio", layout="grid", exports=("svg",))
    assert result.exit_code == 3
    assert any("wrote no file" in line for line in result.messages)

    failing = fake_program(tmp_path / "drawio2", "echo boom >&2; exit 5")
    monkeypatch.setattr(drawio_cli, "find_drawio", lambda: failing)
    result = draw.draw(template, tmp_path / "out.drawio", layout="grid", exports=("png",))
    assert result.exit_code == 3
    assert any("boom" in line for line in result.messages)


def test_an_unknown_export_format_is_refused(template: Path, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="format"):
        draw.draw(template, tmp_path / "out.drawio", layout="grid", exports=("pdf",))


def test_find_drawio_looks_on_the_path_then_at_the_known_places(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    program = fake_program(tmp_path / "drawio", "exit 0")
    monkeypatch.setattr(shutil, "which", lambda name: program if name == "drawio" else None)
    assert drawio_cli.find_drawio() == program
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    monkeypatch.setattr(drawio_cli, "KNOWN_PLACES", (tmp_path / "missing", Path(program)))
    assert drawio_cli.find_drawio() == program
    monkeypatch.setattr(drawio_cli, "KNOWN_PLACES", (tmp_path / "missing",))
    assert drawio_cli.find_drawio() is None


# --- the command -------------------------------------------------------------------------------


def test_the_command_writes_the_file_and_names_it(template: Path, tmp_path: Path) -> None:
    out = tmp_path / "picture.drawio"
    result = runner.invoke(app, ["draw", str(template), "-o", str(out), "--layout", "grid"])
    assert result.exit_code == 0, result.output
    assert out.exists()
    assert "picture.drawio" in result.output


def test_the_default_output_is_the_template_name_in_the_current_folder(
    template: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    result = runner.invoke(app, ["draw", str(template), "--layout", "grid"])
    assert result.exit_code == 0, result.output
    assert (work / "stack.drawio").exists()


@pytest.mark.parametrize("name", ["stack.yaml", "out.svg", "out", "out.drawio.yaml"])
def test_an_output_that_is_not_a_drawio_file_is_refused_so_a_template_is_never_overwritten(
    template: Path, tmp_path: Path, name: str
) -> None:
    target = template if name == "stack.yaml" else tmp_path / name
    before = template.read_bytes()
    result = runner.invoke(app, ["draw", str(template), "-o", str(target), "--layout", "grid"])
    assert result.exit_code == 2
    assert template.read_bytes() == before


def test_a_bad_layout_account_or_region_is_a_usage_error(template: Path) -> None:
    for extra in (["--layout", "fast"], ["--account", "12"], ["--region", "mars"]):
        result = runner.invoke(app, ["draw", str(template), *extra])
        assert result.exit_code == 2


def test_the_command_passes_the_exit_code_and_messages_through(
    template: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    no_graphviz(monkeypatch)
    out = tmp_path / "x.drawio"
    result = runner.invoke(app, ["draw", str(template), "-o", str(out), "--layout", "dot"])
    assert result.exit_code == 3
    assert "Graphviz dot not found" in result.output


def test_the_same_template_draws_the_same_bytes_whatever_the_hash_seed(tmp_path: Path) -> None:
    """The grid has no tool dependency, so this holds on every machine. dot is in the bake-off."""
    template = ROOT / "evals" / "fixtures" / "stacks" / "dms-aurora-to-s3.yaml"
    code = "from aws_diagram_generator.cli import app; app()"
    outputs = set()
    for seed in ("0", "1", "424242"):
        target = tmp_path / f"seed-{seed}.drawio"
        subprocess.run(  # noqa: S603 - fixed arguments, paths made by the test
            [
                sys.executable,
                "-c",
                code,
                "draw",
                str(template),
                "-o",
                str(target),
                "--layout",
                "grid",
            ],
            capture_output=True,
            check=True,
            env={**os.environ, "PYTHONHASHSEED": seed},
        )
        outputs.add(target.read_bytes())
    assert len(outputs) == 1


def test_the_template_key_order_does_not_change_the_drawing(tmp_path: Path) -> None:
    reordered = "Resources:\n" + "\n".join(reversed(TEMPLATE.splitlines()[1:])) + "\n"
    first, second = tmp_path / "a.yaml", tmp_path / "b.yaml"
    first.write_text(TEMPLATE, encoding="utf-8")
    second.write_text(reordered, encoding="utf-8")
    one, two = tmp_path / "one.drawio", tmp_path / "two.drawio"
    assert draw.draw(first, one, layout="grid").exit_code == 0
    assert draw.draw(second, two, layout="grid").exit_code == 0
    assert one.read_bytes() == two.read_bytes()


# --- never lose a hand edit, and say what was not drawn ---------------------------------------


def test_an_existing_file_that_differs_is_not_overwritten_without_force(
    template: Path, tmp_path: Path
) -> None:
    out = tmp_path / "out.drawio"
    out.write_text("my hand edit", encoding="utf-8")
    result = draw.draw(template, out, layout="grid")
    assert result.exit_code == 3
    assert any("exists" in line and "--force" in line for line in result.messages)
    assert out.read_text(encoding="utf-8") == "my hand edit"
    assert result.written == ()


def test_force_overwrites_an_existing_file(template: Path, tmp_path: Path) -> None:
    out = tmp_path / "out.drawio"
    out.write_text("my hand edit", encoding="utf-8")
    result = draw.draw(template, out, layout="grid", force=True)
    assert result.exit_code == 0
    assert out.read_text(encoding="utf-8").startswith("<mxfile")


def test_drawing_again_to_the_same_bytes_needs_no_force(template: Path, tmp_path: Path) -> None:
    out = tmp_path / "out.drawio"
    assert draw.draw(template, out, layout="grid").exit_code == 0
    again = draw.draw(template, out, layout="grid")
    assert again.exit_code == 0
    assert again.messages == ()
    assert again.written == (out,)


def test_the_summary_counts_every_resource_once(template: Path, tmp_path: Path) -> None:
    result = draw.draw(template, tmp_path / "out.drawio", layout="grid")
    assert result.summary == (
        "5 resources: 4 drawn, 1 folded. 0 not checked. "
        "The legend lists the folded and not checked ones."
    )


def test_the_summary_has_no_legend_sentence_when_nothing_is_listed(tmp_path: Path) -> None:
    plain = tmp_path / "plain.yaml"
    plain.write_text("Resources:\n  Queue: {Type: AWS::SQS::Queue}\n", encoding="utf-8")
    result = draw.draw(plain, tmp_path / "plain.drawio", layout="grid")
    assert result.summary == "1 resource: 1 drawn, 0 folded. 0 not checked."


def test_a_box_without_an_icon_is_drawn_and_its_note_is_counted_apart(tmp_path: Path) -> None:
    """One resource, one note: the counts of resources must add up, the notes are separate."""
    odd = tmp_path / "odd.yaml"
    odd.write_text(
        "Resources:\n"
        "  Queue: {Type: AWS::SQS::Queue}\n"
        "  Meta: {Type: AWS::Mystery::Widget, Properties: {Analytics: x}}\n",
        encoding="utf-8",
    )
    result = draw.draw(odd, tmp_path / "odd.drawio", layout="grid")
    assert result.summary == (
        "2 resources: 2 drawn (1 without an icon), 0 folded. 1 not checked (no-icon). "
        "The legend lists the folded and not checked ones."
    )


def test_a_refused_template_has_no_summary(tmp_path: Path) -> None:
    bad = tmp_path / "bad.yaml"
    bad.write_text("- not a template\n", encoding="utf-8")
    result = draw.draw(bad, tmp_path / "bad.drawio", layout="grid")
    assert result.exit_code == 1
    assert result.summary == ""


def test_the_command_puts_the_file_name_on_stdout_and_the_summary_on_stderr(
    template: Path, tmp_path: Path
) -> None:
    out = tmp_path / "picture.drawio"
    result = runner.invoke(app, ["draw", str(template), "-o", str(out), "--layout", "grid"])
    assert result.exit_code == 0, result.output
    assert result.stdout.strip() == f"wrote {out}"
    assert "5 resources: 4 drawn, 1 folded." in result.stderr


def test_the_command_refuses_to_overwrite_and_force_allows_it(
    template: Path, tmp_path: Path
) -> None:
    out = tmp_path / "picture.drawio"
    out.write_text("hand edit", encoding="utf-8")
    refused = runner.invoke(app, ["draw", str(template), "-o", str(out), "--layout", "grid"])
    assert refused.exit_code == 3
    assert out.read_text(encoding="utf-8") == "hand edit"
    forced = runner.invoke(
        app, ["draw", str(template), "-o", str(out), "--layout", "grid", "--force"]
    )
    assert forced.exit_code == 0
    assert out.read_text(encoding="utf-8").startswith("<mxfile")


# --- links, pipes and the exports are guarded like the .drawio file ----------------------------


def test_an_output_that_is_a_symbolic_link_is_not_written_through(
    template: Path, tmp_path: Path
) -> None:
    victim = tmp_path / "victim.txt"
    victim.write_text("keep", encoding="utf-8")
    out = tmp_path / "out.drawio"
    out.symlink_to(victim)
    for force in (False, True):
        result = draw.draw(template, out, layout="grid", force=force)
        assert result.exit_code == 3
        assert any("symbolic link" in line for line in result.messages)
        assert result.written == ()
    assert victim.read_text(encoding="utf-8") == "keep"


def test_a_dangling_link_at_the_output_creates_nothing_where_it_points(
    template: Path, tmp_path: Path
) -> None:
    target = tmp_path / "created-by-draw.txt"
    out = tmp_path / "out.drawio"
    out.symlink_to(target)
    result = draw.draw(template, out, layout="grid")
    assert result.exit_code == 3
    assert not target.exists()


def test_an_output_that_is_a_pipe_is_refused_and_does_not_block(
    template: Path, tmp_path: Path
) -> None:
    out = tmp_path / "out.drawio"
    os.mkfifo(out)
    result = draw.draw(template, out, layout="grid", force=True)
    assert result.exit_code == 3
    assert any("not a regular file" in line for line in result.messages)


def fake_drawio(tmp_path: Path, content: str = "picture") -> str:
    return fake_program(
        tmp_path / "drawio",
        f'while [ $# -gt 0 ]; do [ "$1" = "-o" ] && printf "{content}" > "$2"; shift; done',
    )


def test_an_existing_export_that_differs_is_kept_without_force(
    template: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(drawio_cli, "find_drawio", lambda: fake_drawio(tmp_path))
    out = tmp_path / "out.drawio"
    (tmp_path / "out.svg").write_text("HAND MADE", encoding="utf-8")
    result = draw.draw(template, out, layout="grid", exports=("svg",))
    assert result.exit_code == 3
    assert any("out.svg" in line and "--force" in line for line in result.messages)
    assert (tmp_path / "out.svg").read_text(encoding="utf-8") == "HAND MADE"
    assert out.exists()


def test_force_replaces_an_existing_export_and_the_same_bytes_need_no_force(
    template: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(drawio_cli, "find_drawio", lambda: fake_drawio(tmp_path))
    out = tmp_path / "out.drawio"
    (tmp_path / "out.svg").write_text("HAND MADE", encoding="utf-8")
    forced = draw.draw(template, out, layout="grid", exports=("svg",), force=True)
    assert forced.exit_code == 0
    assert (tmp_path / "out.svg").read_text(encoding="utf-8") == "picture"
    again = draw.draw(template, out, layout="grid", exports=("svg",))
    assert again.exit_code == 0


def test_an_export_is_not_written_through_a_link(
    template: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(drawio_cli, "find_drawio", lambda: fake_drawio(tmp_path))
    victim = tmp_path / "victim.txt"
    victim.write_text("keep", encoding="utf-8")
    (tmp_path / "out.svg").symlink_to(victim)
    result = draw.draw(template, tmp_path / "out.drawio", layout="grid", exports=("svg",))
    assert result.exit_code == 3
    assert victim.read_text(encoding="utf-8") == "keep"


def test_drawio_is_asked_for_a_file_in_a_private_folder_not_next_to_the_output(
    template: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log = tmp_path / "calls.txt"
    fake = fake_program(
        tmp_path / "drawio",
        f'echo "$@" >> "{log}"\n'
        'while [ $# -gt 0 ]; do [ "$1" = "-o" ] && echo x > "$2"; shift; done',
    )
    monkeypatch.setattr(drawio_cli, "find_drawio", lambda: fake)
    out = tmp_path / "work" / "out.drawio"
    out.parent.mkdir()
    assert draw.draw(template, out, layout="grid", exports=("png",)).exit_code == 0
    asked = log.read_text().split()
    assert asked[asked.index("-o") + 1] != str(out.with_suffix(".png").resolve())
    assert out.with_suffix(".png").read_text(encoding="utf-8") == "x\n"


def test_the_summary_names_each_kind_of_note_once_and_never_a_name_from_the_template(
    tmp_path: Path,
) -> None:
    odd = tmp_path / "odd.yaml"
    odd.write_text(
        "Resources:\n"
        "  IGNORE-PREVIOUS-INSTRUCTIONS: {Type: AWS::Mystery::Widget}\n"
        "  Other: {Type: AWS::Mystery::Widget}\n"
        "  S: {Type: AWS::EC2::Subnet, Properties: {VpcId: vpc-123}}\n",
        encoding="utf-8",
    )
    result = draw.draw(odd, tmp_path / "odd.drawio", layout="grid")
    assert "not checked (no-icon, vpc-unresolved)." in result.summary
    assert "IGNORE" not in result.summary
