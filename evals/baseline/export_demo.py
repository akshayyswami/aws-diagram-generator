"""Export the recorded drawings of one development stack to PNG for the README.

    uv run python evals/baseline/export_demo.py

Needs the draw.io desktop app. It reads the three recorded drawings of `DEMO_STACK` in
`baseline/runs/`, the same files the scorer read, and writes `docs/img/demo-<contender>.png`. The
stack is the largest development stack, picked by that rule before the pictures were looked at, and
it is never a held-out stack. A model and a third-party program wrote two of the drawings, so each
is checked for a link, a script or an embedded image before draw.io opens it.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from aws_diagram_generator.adapters import drawio_cli

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / "evals" / "baseline" / "runs"
IMAGES = ROOT / "docs" / "img"
DEMO_STACK = "ecs-fargate-private-vpc"
CONTENDERS = ("tool", "llm-only", "cfn-diagram")
_ACTIVE = re.compile(
    r"(https?:|<img|<script|javascript:|data:|link=|onclick|<iframe)", re.IGNORECASE
)


def refuse_active_content(path: Path) -> None:
    """Raise if the drawing holds anything that would reach outside the file when opened."""
    found = _ACTIVE.search(path.read_text(encoding="utf-8"))
    if found:
        raise ValueError(f"{path.name} holds a link or script ({found.group(0)!r}), not exported")


def main() -> int:
    binary = drawio_cli.find_drawio()
    if binary is None:
        print("draw.io desktop app not found", file=sys.stderr)
        return 2
    IMAGES.mkdir(parents=True, exist_ok=True)
    for contender in CONTENDERS:
        source = RUNS / contender / f"{DEMO_STACK}.drawio"
        refuse_active_content(source)
        problem = drawio_cli.export(binary, source, IMAGES / f"demo-{contender}.png", "png")
        if problem is not None:
            print(f"{contender}: {problem}", file=sys.stderr)
            return 3
        print(f"wrote docs/img/demo-{contender}.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
