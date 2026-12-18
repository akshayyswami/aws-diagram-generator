"""Reading and writing files without following links or blocking on special files."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from aws_diagram_generator.adapters import safe_io


def test_reading_stops_at_the_limit(tmp_path: Path) -> None:
    path = tmp_path / "big"
    path.write_bytes(b"x" * 1000)
    assert safe_io.read_regular(path, 10) == b"x" * 10


def test_a_pipe_is_not_read_and_does_not_block(tmp_path: Path) -> None:
    fifo = tmp_path / "pipe"
    os.mkfifo(fifo)
    with pytest.raises(safe_io.NotRegularFileError):
        safe_io.read_regular(fifo, 10)


def test_a_device_is_not_read() -> None:
    with pytest.raises(safe_io.NotRegularFileError):
        safe_io.read_regular(Path("/dev/zero"), 10)


def test_a_link_to_a_file_is_read_when_links_are_followed_and_refused_when_not(
    tmp_path: Path,
) -> None:
    real = tmp_path / "real"
    real.write_bytes(b"abc")
    link = tmp_path / "link"
    link.symlink_to(real)
    assert safe_io.read_regular(link, 10) == b"abc"
    with pytest.raises(OSError, match="symbolic links"):
        safe_io.read_regular(link, 10, follow_links=False)


def test_a_missing_target_is_free_to_write(tmp_path: Path) -> None:
    assert safe_io.check_target(tmp_path / "new", b"data", force=False) is None


def test_a_symbolic_link_is_refused_even_with_force_and_even_when_dangling(
    tmp_path: Path,
) -> None:
    victim = tmp_path / "victim"
    victim.write_text("keep")
    live = tmp_path / "live"
    live.symlink_to(victim)
    dangling = tmp_path / "dangling"
    dangling.symlink_to(tmp_path / "nowhere")
    for link in (live, dangling):
        for force in (False, True):
            problem = safe_io.check_target(link, b"data", force=force)
            assert problem is not None
            assert "symbolic link" in problem


def test_a_file_that_is_not_regular_is_refused_even_with_force(tmp_path: Path) -> None:
    fifo = tmp_path / "pipe"
    os.mkfifo(fifo)
    problem = safe_io.check_target(fifo, b"data", force=True)
    assert problem is not None
    assert "not a regular file" in problem


def test_an_existing_file_is_kept_unless_it_is_the_same_bytes_or_force_is_given(
    tmp_path: Path,
) -> None:
    path = tmp_path / "out"
    path.write_bytes(b"mine")
    problem = safe_io.check_target(path, b"data", force=False)
    assert problem is not None
    assert "--force" in problem
    assert safe_io.check_target(path, b"mine", force=False) is None
    assert safe_io.check_target(path, b"data", force=True) is None


def test_the_comparison_reads_no_more_than_the_new_bytes_plus_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "out"
    path.write_bytes(b"x" * 10_000)
    seen: list[int] = []
    real = safe_io.read_regular

    def spy(target: Path, limit: int, follow_links: bool = True) -> bytes:
        seen.append(limit)
        return real(target, limit, follow_links)

    monkeypatch.setattr(safe_io, "read_regular", spy)
    assert safe_io.check_target(path, b"data", force=False) is not None
    assert seen == [5]


def test_writing_creates_replaces_and_never_follows_a_link(tmp_path: Path) -> None:
    path = tmp_path / "out"
    safe_io.write_target(path, b"one", replace=False)
    assert path.read_bytes() == b"one"
    with pytest.raises(FileExistsError):
        safe_io.write_target(path, b"two", replace=False)  # exists: not replaced by accident
    safe_io.write_target(path, b"two", replace=True)
    assert path.read_bytes() == b"two"

    victim = tmp_path / "victim"
    victim.write_text("keep")
    link = tmp_path / "link"
    link.symlink_to(victim)
    with pytest.raises(OSError, match="symbolic links"):
        safe_io.write_target(link, b"bad", replace=True)
    dangling = tmp_path / "dangling"
    dangling.symlink_to(tmp_path / "created-by-write")
    with pytest.raises(OSError, match=r"symbolic links|File exists"):
        safe_io.write_target(dangling, b"bad", replace=False)
    assert victim.read_text() == "keep"
    assert not (tmp_path / "created-by-write").exists()
