"""Run Graphviz `dot` on a diagram. Graphviz is a separate program, found on the PATH.

Nothing is bundled and nothing is installed by this tool. The DOT text goes in on stdin and JSON
comes back on stdout, with no shell, a fixed argument list and a time limit.
"""

from __future__ import annotations

import json
import shutil
import subprocess

from aws_diagram_generator.core import dot
from aws_diagram_generator.core.diagram import Diagram
from aws_diagram_generator.core.dot import LayoutError
from aws_diagram_generator.core.layout import Rect

TIMEOUT_SECONDS = 120


class GraphvizError(LayoutError):
    """`dot` is there but failed."""


class GraphvizMissingError(GraphvizError):
    """`dot` is not on the PATH."""


def find_dot() -> str | None:
    return shutil.which("dot")


def version() -> str | None:
    """The line `dot -V` prints, for the record. None when dot is missing or silent."""
    binary = find_dot()
    if binary is None:
        return None
    try:
        done = subprocess.run(  # noqa: S603  (fixed argv, no shell)
            [binary, "-V"], capture_output=True, text=True, timeout=30, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return (done.stderr or done.stdout).strip() or None


def graphviz_layout(diagram: Diagram, direction: str = "TB") -> dict[str, Rect]:
    binary = find_dot()
    if binary is None:
        raise GraphvizMissingError("Graphviz dot not found")
    try:
        done = subprocess.run(  # noqa: S603  (fixed argv, no shell, our own text on stdin)
            [binary, "-Tjson"],
            input=dot.dot_source(diagram, direction),
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise GraphvizError(f"dot could not be run ({type(error).__name__})") from None
    if done.returncode != 0:
        raise GraphvizError(f"dot failed: {done.stderr.strip()[:300]}")
    try:
        data = json.loads(done.stdout)
    except json.JSONDecodeError:
        raise GraphvizError("dot did not give JSON") from None
    if not isinstance(data, dict):
        raise GraphvizError("dot did not give a JSON object")
    return dot.rects_from_json(diagram, data)
