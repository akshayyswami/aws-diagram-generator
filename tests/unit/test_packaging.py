"""What ships in the package, and what must not."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def test_the_source_distribution_leaves_out_the_files_that_point_at_private_notes() -> None:
    excluded = PROJECT["tool"]["hatch"]["build"]["targets"]["sdist"]["exclude"]
    for name in (".claude", "CLAUDE.md", ".github", ".pre-commit-config.yaml"):
        assert name in excluded


def test_the_wheel_holds_the_package_and_nothing_else_is_named() -> None:
    wheel = PROJECT["tool"]["hatch"]["build"]["targets"]["wheel"]
    assert wheel["packages"] == ["src/aws_diagram_generator"]


def test_the_command_is_the_one_the_docs_name() -> None:
    assert PROJECT["project"]["scripts"] == {
        "aws-diagram-generator": "aws_diagram_generator.cli:app"
    }


def test_the_readme_images_use_absolute_urls_so_pypi_can_show_them() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for target in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", readme):
        assert target.startswith("https://"), f"{target} is relative and breaks on PyPI"
    for tag in re.findall(r"<img [^>]*src=\"([^\"]+)\"", readme):
        assert tag.startswith("https://"), f"{tag} is relative and breaks on PyPI"


def test_every_image_the_readme_names_is_in_the_repo() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    base = "https://raw.githubusercontent.com/akshayyswami/aws-diagram-generator/main/"
    names = re.findall(re.escape(base) + r"([\w./-]+\.(?:png|svg|gif))", readme)
    for name in names:
        assert (ROOT / name).is_file(), f"{name} is named in the README and is not in the repo"
