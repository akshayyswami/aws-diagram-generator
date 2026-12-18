"""The layout contenders of the M2 bake-off, behind one interface.

Each contender takes a `Diagram` (nodes with parents, arrows) and returns one rectangle per node,
child positions relative to the parent frame, as the `.drawio` writer expects. The same writer and
the same file reader then score every one of them, so none gets a friendlier ruler.

    grid       the pure-Python nested grid in `core/layout.py` (no arrows considered, no install)
    dot        Graphviz `dot`, frames as clusters, coordinates read back as JSON
    elk        elkjs layered layout through a small Node helper (`evals/bakeoff/elk.mjs`)

`dot` and `elk` need a tool on this machine. When it is missing the contender says so with
`UnavailableError` and is left out of the table: it is never scored as zero.
"""

from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

from aws_diagram_generator.adapters import graphviz
from aws_diagram_generator.core import layout as grid_module
from aws_diagram_generator.core.diagram import Diagram, Node
from aws_diagram_generator.core.layout import Rect

Layout = Callable[[Diagram], dict[str, Rect]]

HELPER = Path(__file__).resolve().parents[1] / "bakeoff" / "elk.mjs"
TIMEOUT = 120


class UnavailableError(RuntimeError):
    """The tool this contender needs is not on this machine."""


def grid(diagram: Diagram) -> dict[str, Rect]:
    return grid_module.grid_layout(diagram)


# --- Graphviz dot: the code the tool ships --------------------------------------------------------


def dot(direction: str = "TB") -> Layout:
    def run(diagram: Diagram) -> dict[str, Rect]:
        try:
            return graphviz.graphviz_layout(diagram, direction)
        except graphviz.GraphvizMissingError as error:
            raise UnavailableError(str(error)) from None

    return run


# --- elkjs ---------------------------------------------------------------------------------------


def elk_graph(diagram: Diagram, direction: str) -> dict[str, object]:
    pad = grid_module.FRAME_PAD

    def build(node: Node) -> dict[str, object]:
        kids = diagram.children(node.id)
        if node.kind != "frame" or not kids:
            width, height = grid_module.leaf_size(node)
            return {"id": node.id, "width": width, "height": height}
        return {
            "id": node.id,
            "layoutOptions": {
                "elk.padding": f"[top={grid_module.FRAME_TOP},left={pad},bottom={pad},right={pad}]",
                "elk.nodeSize.constraints": "MINIMUM_SIZE",
                "elk.nodeSize.minimum": f"({grid_module.title_width(node.label)}, 0)",
            },
            "children": [build(kid) for kid in kids],
        }

    return {
        "id": "root",
        "layoutOptions": {
            "elk.algorithm": "layered",
            "elk.direction": direction,
            "elk.hierarchyHandling": "INCLUDE_CHILDREN",
            "elk.spacing.nodeNode": str(grid_module.GAP_Y),
            "elk.layered.spacing.nodeNodeBetweenLayers": str(grid_module.GAP_X),
            "elk.edgeRouting": "POLYLINE",
        },
        "children": [build(node) for node in diagram.children(None)],
        "edges": [
            {"id": f"e{index}", "sources": [edge.source], "targets": [edge.target]}
            for index, edge in enumerate(diagram.edges)
        ],
    }


def elk(direction: str = "DOWN") -> Layout:
    def run(diagram: Diagram) -> dict[str, Rect]:
        node = shutil.which("node")
        home = os.environ.get("ELKJS_DIR")
        if node is None or not home or not (Path(home) / "lib" / "elk.bundled.js").is_file():
            raise UnavailableError("node, or elkjs (set ELKJS_DIR to its folder), not found")
        done = subprocess.run(  # noqa: S603  (fixed argv, no shell, our own JSON on stdin)
            [node, str(HELPER)],
            input=json.dumps(elk_graph(diagram, direction)),
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
            check=False,
            env={"ELKJS_DIR": home, "PATH": os.environ.get("PATH", "")},
        )
        if done.returncode != 0:
            raise RuntimeError(f"elk failed: {done.stderr.strip()[:200]}")
        return _from_elk(diagram, json.loads(done.stdout))

    return run


def _from_elk(diagram: Diagram, data: dict[str, object]) -> dict[str, Rect]:
    out: dict[str, Rect] = {}

    def walk(items: list[dict[str, object]], top: bool) -> None:
        for item in items:
            x, y = float(item["x"]), float(item["y"])  # type: ignore[arg-type]
            w, h = float(item["width"]), float(item["height"])  # type: ignore[arg-type]
            offset = grid_module.PAGE_MARGIN if top else 0
            out[str(item["id"])] = Rect(
                round(x) + offset, round(y) + offset, math.ceil(w), math.ceil(h)
            )
            walk(item.get("children", []), False)  # type: ignore[arg-type]

    walk(data["children"], True)  # type: ignore[arg-type]
    for node in diagram.nodes:
        if node.id not in out:
            raise RuntimeError(f"elk gave no box for {node.id!r}")
    return out


CONTENDERS: dict[str, Layout] = {
    "grid": grid,
    "dot-tb": dot("TB"),
    "dot-lr": dot("LR"),
    "elk-down": elk("DOWN"),
    "elk-right": elk("RIGHT"),
}
