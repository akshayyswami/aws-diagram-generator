"""Graphviz `dot` as a layout engine: the DOT text to send and the JSON to read back.

Frames become clusters, and every other box a node the size of its slot. No text from the template
goes into the DOT source: nodes are named `n0`, `n1`, and a frame's title is an empty cell of fixed
size. So a template cannot add an attribute (an `image`, a `URL`) or another statement to the graph,
and the width of a title does not depend on which fonts the machine has. Running the program is
`adapters/graphviz.py`.
"""

from __future__ import annotations

import math
from typing import Any

from aws_diagram_generator.core import layout
from aws_diagram_generator.core.diagram import Diagram
from aws_diagram_generator.core.layout import Rect

PT = 72  # Graphviz sizes boxes in inches, 72 points to the inch
DIRECTIONS = ("TB", "LR")


class LayoutError(RuntimeError):
    """The engine ran but did not give a layout we can use."""


def _title(label: str) -> str:
    """An empty cell of fixed size as the cluster's title.

    Graphviz adds 16 points to the width and 8 to the height of an HTML label, and then the cluster
    margin, which gives the 40 points of header the other layouts use. Only the width is taken from
    the label, as a number.
    """
    width = layout.title_width(label) - 16
    return (
        '<<TABLE BORDER="0" CELLBORDER="0" CELLPADDING="0" CELLSPACING="0"><TR>'
        f'<TD WIDTH="{width}" HEIGHT="8" FIXEDSIZE="TRUE"></TD></TR></TABLE>>'
    )


def dot_source(diagram: Diagram, direction: str = "TB") -> str:
    if direction not in DIRECTIONS:
        raise ValueError(f"direction must be one of {', '.join(DIRECTIONS)}")
    names = {node.id: f"n{index}" for index, node in enumerate(diagram.nodes)}
    has_children = {node.parent for node in diagram.nodes if node.parent is not None}
    lines = [
        "digraph G {",
        f"  graph [rankdir={direction}, nodesep={layout.GAP_X / PT:.3f}, "
        f"ranksep={layout.GAP_Y / PT:.3f}, compound=true, newrank=true, splines=line];",
        '  node [shape=box, fixedsize=true, fontsize=12, label=""];',
    ]

    def emit(parent: str | None, indent: str) -> None:
        for kid in diagram.children(parent):
            name = names[kid.id]
            if kid.kind == "frame" and kid.id in has_children:
                lines.append(f"{indent}subgraph cluster_{name} {{")
                lines.append(f"{indent}  label={_title(kid.label)}; labeljust=l; labelloc=t;")
                lines.append(f"{indent}  margin={layout.FRAME_PAD};")
                emit(kid.id, indent + "  ")
                lines.append(f"{indent}}}")
            else:
                width, height = layout.leaf_size(kid)
                lines.append(f"{indent}{name} [width={width / PT:.4f}, height={height / PT:.4f}];")

    emit(None, "  ")
    lines.extend(f"  {names[edge.source]} -> {names[edge.target]};" for edge in diagram.edges)
    lines.append("}")
    return "\n".join(lines) + "\n"


def _floats(text: object) -> list[float]:
    try:
        return [float(part) for part in str(text).split(",")]
    except ValueError:
        raise LayoutError("a coordinate in the output is not a number") from None


def rects_from_json(diagram: Diagram, data: dict[str, Any]) -> dict[str, Rect]:
    """Read `dot -Tjson` back as rectangles: relative to the parent, y counted from the top."""
    names = {f"n{index}": node.id for index, node in enumerate(diagram.nodes)}
    try:
        page = _floats(data["bb"])
        height = page[3]
        absolute: dict[str, tuple[int, int, int, int]] = {}
        for item in data["objects"]:
            name = str(item["name"])
            if name.startswith("cluster_") and name.removeprefix("cluster_") in names:
                llx, lly, urx, ury = _floats(item["bb"])
                x0, y0 = math.floor(llx), math.floor(height - ury)
                x1, y1 = math.ceil(urx), math.ceil(height - lly)
                absolute[names[name.removeprefix("cluster_")]] = (x0, y0, x1 - x0, y1 - y0)
            elif name in names:
                cx, cy = _floats(item["pos"])
                w, h = float(item["width"]) * PT, float(item["height"]) * PT
                absolute[names[name]] = (
                    round(cx - w / 2),
                    round(height - cy - h / 2),
                    round(w),
                    round(h),
                )
    except (KeyError, IndexError, TypeError, ValueError) as error:
        raise LayoutError(f"the output is not the JSON that was expected ({error!r})") from None
    out: dict[str, Rect] = {}
    for node in diagram.nodes:
        if node.id not in absolute:
            raise LayoutError(f"dot gave no box for {node.label!r}")
        x, y, w, h = absolute[node.id]
        if node.parent is None:
            out[node.id] = Rect(x + layout.PAGE_MARGIN, y + layout.PAGE_MARGIN, w, h)
        else:
            px, py, _, _ = absolute[node.parent]
            out[node.id] = Rect(x - px, y - py, w, h)
    return out
