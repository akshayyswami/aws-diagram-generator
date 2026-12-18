"""The nested grid: every frame packs its children in rows, smallest box that holds them.

This layout is the control of the bake-off and the fallback that needs nothing installed. It does
not look at arrows at all, so it shows what any engine has to beat. Child positions are relative to
the parent frame, as in a draw.io file. Top-level boxes are absolute.

A box that is not a frame occupies a slot: the icon with its label below it. The slot is what every
layout engine is given, so labels do not run into each other. The file holds only the icon (see
`vertex_rect`), and that is the box the overlap and crossing counts are made from.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from aws_diagram_generator.core.diagram import Diagram, Node

NODE_W = 64  # the icon
NODE_H = 64
LABEL_H = 24  # one line of label under the icon
SLOT_MAX_W = 200  # a label wider than this runs over into the gap, which is stated in Limits
CHAR_W = 7  # an average character of a 12 point label
GAP_X = 40  # between two slots
GAP_Y = 40
TITLE_ICON = 40  # the group icon and its space, left of a frame's title
FRAME_PAD = 24
FRAME_TOP = 40  # the frame's own title
FRAME_MIN_W = 160
FRAME_MIN_H = 100
PAGE_MARGIN = 40
_ROW_STRETCH = 1.4  # rows are a little wider than tall, as on a screen


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    w: int
    h: int


def _even(value: int) -> int:
    return value + value % 2


def footprint(node: Node) -> tuple[int, int]:
    """The slot of a box that is not a frame. Frames take their size from what they hold."""
    width = _even(min(SLOT_MAX_W, max(NODE_W, len(node.label) * CHAR_W + 12)))
    return (width, NODE_H + LABEL_H)


def leaf_size(node: Node) -> tuple[int, int]:
    """The size of a box an engine places as one piece. An empty frame is still a whole frame."""
    if node.kind != "frame":
        return footprint(node)
    return (max(FRAME_MIN_W, title_width(node.label)), FRAME_MIN_H)


def title_width(label: str) -> int:
    """The least width at which a frame's own title is not cut off."""
    return len(label) * CHAR_W + TITLE_ICON + FRAME_PAD


def vertex_rect(node: Node, rect: Rect) -> Rect:
    """The box written to the file: a frame as is, any other box as the icon in its slot."""
    if node.kind == "frame":
        return rect
    return Rect(rect.x + (rect.w - NODE_W) // 2, rect.y, NODE_W, NODE_H)


def _row_width(sizes: list[tuple[int, int]]) -> int:
    area = sum((w + GAP_X) * (h + GAP_Y) for w, h in sizes)
    widest = max(w for w, _ in sizes)
    return max(widest, math.ceil(math.sqrt(area * _ROW_STRETCH)))


def _pack(sizes: list[tuple[int, int]]) -> tuple[list[tuple[int, int]], int, int]:
    """Place boxes left to right in rows. Returns offsets, total width and total height."""
    if not sizes:
        return [], 0, 0
    limit = _row_width(sizes)
    offsets: list[tuple[int, int]] = []
    x = y = row_h = used_w = 0
    for w, h in sizes:
        if x > 0 and x + w > limit:
            y += row_h + GAP_Y
            x = row_h = 0
        offsets.append((x, y))
        x += w + GAP_X
        row_h = max(row_h, h)
        used_w = max(used_w, x - GAP_X)
    return offsets, used_w, y + row_h


def grid_layout(diagram: Diagram) -> dict[str, Rect]:
    sizes: dict[str, tuple[int, int]] = {}
    offsets: dict[str, tuple[int, int]] = {}

    def size_of(node: Node) -> tuple[int, int]:
        if node.id in sizes:
            return sizes[node.id]
        if node.kind != "frame":
            sizes[node.id] = footprint(node)
            return sizes[node.id]
        kids = diagram.children(node.id)
        child_sizes = [size_of(kid) for kid in kids]
        placed, width, height = _pack(child_sizes)
        for kid, offset in zip(kids, placed, strict=True):
            offsets[kid.id] = (offset[0] + FRAME_PAD, offset[1] + FRAME_TOP)
        sizes[node.id] = (
            max(FRAME_MIN_W, title_width(node.label), width + 2 * FRAME_PAD),
            max(FRAME_MIN_H, height + FRAME_TOP + FRAME_PAD),
        )
        return sizes[node.id]

    top = diagram.children(None)
    top_sizes = [size_of(node) for node in top]
    placed, _, _ = _pack(top_sizes)
    for node, offset in zip(top, placed, strict=True):
        offsets[node.id] = (offset[0] + PAGE_MARGIN, offset[1] + PAGE_MARGIN)

    # Anything not reached (a parent that is not in the diagram) would be a bug in build_diagram.
    return {
        node.id: Rect(offsets[node.id][0], offsets[node.id][1], *sizes[node.id])
        for node in diagram.nodes
    }


def bounds(diagram: Diagram, geometry: dict[str, Rect]) -> tuple[int, int]:
    """The width and height of the page that holds every top-level box, with a margin."""
    right = bottom = 0
    for node in diagram.children(None):
        rect = geometry[node.id]
        right = max(right, rect.x + rect.w)
        bottom = max(bottom, rect.y + rect.h)
    return (right + PAGE_MARGIN, bottom + PAGE_MARGIN)
