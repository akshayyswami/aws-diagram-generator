"""The README is the page PyPI shows, and PyPI cannot follow a link that starts at a folder."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
README = ROOT / "README.md"
PREFIXES = ("https://", "http://", "mailto:", "#")


def _targets(text: str) -> list[str]:
    """Every link and image target in the Markdown, and every src and href in raw HTML."""
    found = re.findall(r"!?\[[^\]]*\]\(([^)\s]+)", text)
    found += re.findall(r"""(?:src|href)=["']([^"']+)["']""", text)
    return found


def test_the_readme_has_no_relative_links() -> None:
    relative = [
        t for t in _targets(README.read_text(encoding="utf-8")) if not t.startswith(PREFIXES)
    ]
    assert relative == [], f"PyPI cannot open these, use a full https address: {relative}"


def test_the_readme_links_into_this_repository_by_branch() -> None:
    """A full address into the repository names `main`, as the README of the other repos does."""
    text = README.read_text(encoding="utf-8")
    own = [t for t in _targets(text) if "github.com/akshayyswami/aws-diagram-generator/" in t]
    for target in own:
        assert re.match(
            r"https://github\.com/akshayyswami/aws-diagram-generator/"
            r"(blob/main/|raw/main/|actions|releases|issues|security|tree/main/)",
            target,
        ), target
