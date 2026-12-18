"""Reading a template file: what is refused, and in which words."""

from __future__ import annotations

import os
from pathlib import Path

from aws_diagram_generator.adapters.files import load_ir

TEMPLATE = "Resources:\n  Q: {Type: AWS::SQS::Queue}\n"


def test_a_pipe_is_refused_and_does_not_block(tmp_path: Path) -> None:
    fifo = tmp_path / "evil.yaml"
    os.mkfifo(fifo)
    ir = load_ir(fifo)
    assert ir.refused
    note = ir.not_checked[0]
    assert note.code == "unreadable"
    assert "not a regular file" in note.detail


def test_a_device_is_refused_as_not_a_regular_file() -> None:
    ir = load_ir(Path("/dev/zero"))
    assert ir.refused
    assert "not a regular file" in ir.not_checked[0].detail


def test_a_link_to_a_template_is_read(tmp_path: Path) -> None:
    real = tmp_path / "real.yaml"
    real.write_text(TEMPLATE, encoding="utf-8")
    link = tmp_path / "link.yaml"
    link.symlink_to(real)
    assert not load_ir(link).refused
