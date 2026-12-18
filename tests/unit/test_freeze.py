"""The freeze record: what was frozen before the held-out run, and whether it still is."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "evals"))

from harness import freeze  # noqa: E402


def make_tree(root: Path) -> None:
    (root / "src" / "aws_diagram_generator" / "core").mkdir(parents=True)
    (root / "src" / "aws_diagram_generator" / "__init__.py").write_text("a = 1\n")
    (root / "src" / "aws_diagram_generator" / "core" / "x.py").write_text("b = 2\n")
    (root / "src" / "aws_diagram_generator" / "core" / "notes.txt").write_text("not code\n")
    (root / "evals" / "harness").mkdir(parents=True)
    (root / "evals" / "baseline").mkdir(parents=True)
    (root / "docs").mkdir()
    for name in freeze.FIXED_FILES:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{name}\n")


def test_every_python_file_of_the_tool_and_every_fixed_file_is_hashed(tmp_path: Path) -> None:
    make_tree(tmp_path)
    found = freeze.hashes(tmp_path)
    assert "src/aws_diagram_generator/__init__.py" in found
    assert "src/aws_diagram_generator/core/x.py" in found
    assert "src/aws_diagram_generator/core/notes.txt" not in found
    for name in freeze.FIXED_FILES:
        assert name in found
    assert all(len(digest) == 64 for digest in found.values())
    assert list(found) == sorted(found)


def test_an_unchanged_tree_has_no_differences(tmp_path: Path) -> None:
    make_tree(tmp_path)
    assert freeze.differences(freeze.hashes(tmp_path), freeze.hashes(tmp_path)) == []


def test_a_changed_added_and_removed_file_are_each_named(tmp_path: Path) -> None:
    make_tree(tmp_path)
    frozen = freeze.hashes(tmp_path)
    (tmp_path / "src" / "aws_diagram_generator" / "core" / "x.py").write_text("b = 3\n")
    (tmp_path / "src" / "aws_diagram_generator" / "core" / "y.py").write_text("c = 1\n")
    (tmp_path / "src" / "aws_diagram_generator" / "__init__.py").unlink()
    found = freeze.differences(frozen, freeze.hashes(tmp_path))
    assert found == [
        "src/aws_diagram_generator/__init__.py: removed",
        "src/aws_diagram_generator/core/x.py: changed",
        "src/aws_diagram_generator/core/y.py: added",
    ]


def test_a_missing_fixed_file_is_left_out_not_a_crash(tmp_path: Path) -> None:
    make_tree(tmp_path)
    (tmp_path / freeze.FIXED_FILES[0]).unlink()
    assert freeze.FIXED_FILES[0] not in freeze.hashes(tmp_path)


def test_a_redraw_is_identical_when_every_file_has_the_same_bytes() -> None:
    first = {"a": b"one", "b": b"two"}
    rows = freeze.redraw_rows(first, dict(first))
    assert [row["identical"] for row in rows.values()] == [True, True]
    assert rows["a"]["first_run_sha256"] == rows["a"]["redrawn_sha256"]


def test_a_changed_or_missing_redraw_is_not_identical() -> None:
    rows = freeze.redraw_rows({"a": b"one", "b": b"two"}, {"a": b"changed"})
    assert rows["a"]["identical"] is False
    assert rows["b"]["identical"] is False
    assert rows["b"]["redrawn_sha256"] is None
    assert list(rows) == ["a", "b"]
