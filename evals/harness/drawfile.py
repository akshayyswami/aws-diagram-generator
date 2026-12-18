"""Read a `.drawio` file and measure it, from the file alone.

Nothing here imports the tool's IR or layout. It sees what draw.io would see: cells, parents,
geometry and styles. That is what makes the numbers fair across layout engines (and, in M3, across
other tools): every contender is measured by the same code on the file it wrote.

The XML is read with expat directly. A DOCTYPE, and with it every entity, is refused the moment the
parser meets it, in any encoding. Only plain uncompressed files are read: a compressed `<diagram>`
is refused until M3 needs it, with its own size cap on the way out.

Measures:
    overlaps   pairs of boxes whose areas intersect and that are not nested (one is not inside the
               other by parent). A box over a frame it is not a child of counts.
    crossings  pairs of arrows that cross, each arrow taken as a straight segment between the
               borders of its two boxes. A shared end, touching ends or arrows on one line do not
               count. Exact arithmetic, so the count never depends on the platform.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any
from xml.parsers import expat

MAX_BYTES = 8 * 1024 * 1024
MAX_DEPTH = 16
MAX_ELEMENTS = 200_000
LEGEND_ID = "legend"
_NUMBER = re.compile(r"-?\d{1,9}(\.\d{1,12})?")

Box = tuple[Fraction, Fraction, Fraction, Fraction]  # x, y, width, height


class RefusedError(ValueError):
    """The file is not one this reader will read."""


@dataclass
class _Element:
    tag: str
    attrs: dict[str, str]
    children: list[_Element] = field(default_factory=list)
    text: str = ""


@dataclass(frozen=True)
class Cell:
    id: str
    label: str
    style: str
    parent: str | None
    vertex: bool
    edge: bool
    source: str | None
    target: str | None
    geometry: Box | None


@dataclass(frozen=True)
class Drawing:
    cells: tuple[Cell, ...]

    def by_id(self) -> dict[str, Cell]:
        return {cell.id: cell for cell in self.cells}


def _refuse(*_: Any) -> None:
    raise RefusedError("a DOCTYPE is not allowed")


def _refuse_external(*_: Any) -> int:
    raise RefusedError("a DOCTYPE is not allowed")


def _parse(data: bytes) -> _Element:
    if len(data) > MAX_BYTES:
        raise RefusedError("file too large")
    parser = expat.ParserCreate()
    parser.buffer_text = True
    parser.StartDoctypeDeclHandler = _refuse
    parser.EntityDeclHandler = _refuse
    parser.ExternalEntityRefHandler = _refuse_external
    stack: list[_Element] = []
    roots: list[_Element] = []
    seen = 0

    def start(tag: str, attrs: dict[str, str]) -> None:
        nonlocal seen
        seen += 1
        if seen > MAX_ELEMENTS:
            raise RefusedError("too many elements")
        if len(stack) >= MAX_DEPTH:
            raise RefusedError("file too deep")
        element = _Element(tag, dict(attrs))
        if stack:
            stack[-1].children.append(element)
        else:
            roots.append(element)
        stack.append(element)

    def end(_: str) -> None:
        stack.pop()

    def text(chunk: str) -> None:
        if stack:
            stack[-1].text += chunk

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = text
    try:
        parser.Parse(data, True)
    except expat.ExpatError as error:
        raise RefusedError(f"not well formed: {expat.ErrorString(error.code)}") from None
    return roots[0]


def _number(text: str) -> Fraction:
    if not _NUMBER.fullmatch(text):
        raise RefusedError("geometry holds a number that is not plain")
    return Fraction(text)


def _geometry(cell: _Element) -> Box | None:
    for child in cell.children:
        if child.tag == "mxGeometry" and "width" in child.attrs and "height" in child.attrs:
            return (
                _number(child.attrs.get("x", "0")),
                _number(child.attrs.get("y", "0")),
                _number(child.attrs["width"]),
                _number(child.attrs["height"]),
            )
    return None


def read(data: bytes) -> Drawing:
    root = _parse(data)
    if root.tag != "mxfile":
        raise RefusedError("the root element is not mxfile")
    pages = [child for child in root.children if child.tag == "diagram"]
    if len(pages) != 1:
        raise RefusedError("the file must hold exactly one diagram")
    page = pages[0]
    models = [child for child in page.children if child.tag == "mxGraphModel"]
    if not models:
        raise RefusedError("the diagram is compressed or empty, and only plain files are read")
    holders = [child for child in models[0].children if child.tag == "root"]
    if len(holders) != 1:
        raise RefusedError("the model has no root")
    cells: list[Cell] = []
    for item in holders[0].children:
        if item.tag != "mxCell":
            raise RefusedError(f"unsupported element {item.tag}")
        attrs = item.attrs
        cells.append(
            Cell(
                id=attrs.get("id", ""),
                label=attrs.get("value", ""),
                style=attrs.get("style", ""),
                parent=attrs.get("parent"),
                vertex=attrs.get("vertex") == "1",
                edge=attrs.get("edge") == "1",
                source=attrs.get("source"),
                target=attrs.get("target"),
                geometry=_geometry(item),
            )
        )
    return Drawing(tuple(cells))


def style_of(cell: Cell) -> dict[str, str]:
    pairs = (part.partition("=") for part in cell.style.split(";") if part)
    return {key: value for key, _, value in pairs}


def is_frame(cell: Cell) -> bool:
    return style_of(cell).get("container") == "1"


def _ancestors(cell: Cell, by_id: dict[str, Cell]) -> list[Cell] | None:
    """The cells above `cell`, nearest first, up to but not including the layer. None if broken."""
    found: list[Cell] = []
    seen = {cell.id}
    current = cell
    while current.parent not in (None, "0", "1"):
        parent = by_id.get(current.parent or "")
        if parent is None or parent.id in seen:
            return None
        found.append(parent)
        seen.add(parent.id)
        current = parent
    return found


def problems(drawing: Drawing) -> list[str]:
    """Structural faults, each starting with a short code. An empty list is a sound file."""
    found: list[str] = []
    cells = drawing.cells
    if (
        len(cells) < 2
        or (cells[0].id, cells[0].parent) != ("0", None)
        or (cells[1].id, cells[1].parent) != ("1", "0")
    ):
        found.append("root-cells: the file must start with cells 0 and 1 (1 under 0)")
    ids = [cell.id for cell in cells]
    for dup in sorted({i for i in ids if ids.count(i) > 1}):
        found.append(f"duplicate-id: {dup!r}")
    by_id = {cell.id: cell for cell in cells}
    for cell in cells:
        if cell.id == "0":
            continue
        if cell.parent not in by_id:
            found.append(f"missing-parent: {cell.id!r} has parent {cell.parent!r}")
            continue
        if _ancestors(cell, by_id) is None:
            found.append(f"parent-cycle: {cell.id!r}")
        if cell.vertex:
            _check_vertex(cell, by_id, found)
        if cell.edge:
            for end in (cell.source, cell.target):
                terminal = by_id.get(end or "")
                if terminal is None:
                    found.append(f"edge-end-missing: {cell.id!r} ends at {end!r}")
                elif not terminal.vertex:
                    found.append(f"edge-end-not-a-box: {cell.id!r} ends at {end!r}")
    return found


def _check_vertex(cell: Cell, by_id: dict[str, Cell], found: list[str]) -> None:
    if style_of(cell).get("html") == "1":
        found.append(f"html-label: {cell.id!r} would be read as HTML")
    if cell.geometry is None:
        found.append(f"no-geometry: {cell.id!r}")
        return
    x, y, width, height = cell.geometry
    if width <= 0 or height <= 0:
        found.append(f"empty-box: {cell.id!r}")
    parent = by_id.get(cell.parent or "")
    if parent is not None and parent.vertex and parent.geometry is not None:
        _, _, pw, ph = parent.geometry
        if x < 0 or y < 0 or x + width > pw or y + height > ph:
            found.append(f"child-outside-parent: {cell.id!r} sticks out of {parent.id!r}")


def boxes(drawing: Drawing) -> dict[str, Box]:
    """Every vertex as a box in page coordinates (a child's position is relative to its parent)."""
    by_id = drawing.by_id()
    placed: dict[str, Box] = {}
    for cell in drawing.cells:
        if not cell.vertex or cell.geometry is None:
            continue
        above = _ancestors(cell, by_id)
        if above is None:
            raise RefusedError(f"parents of {cell.id!r} do not lead to the page")
        x, y, width, height = cell.geometry
        for parent in above:
            if parent.geometry is not None:
                x += parent.geometry[0]
                y += parent.geometry[1]
        placed[cell.id] = (x, y, width, height)
    return placed


def _inside(inner: Box, outer: Box) -> bool:
    return (
        outer[0] <= inner[0]
        and outer[1] <= inner[1]
        and inner[0] + inner[2] <= outer[0] + outer[2]
        and inner[1] + inner[3] <= outer[1] + outer[3]
    )


def overlaps(drawing: Drawing, containers: frozenset[str] = frozenset()) -> list[tuple[str, str]]:
    """Pairs of boxes that cover each other and are not nested.

    Nested means one is an ancestor of the other in the file. With `containers`, a box that lies
    wholly inside a container box is nested in it too, even when the file does not say so: a model
    may draw a frame and put boxes on it without making them its children.
    """
    by_id = drawing.by_id()
    placed = boxes(drawing)
    order = [cell.id for cell in drawing.cells if cell.id in placed]
    above = {cid: {a.id for a in _ancestors(by_id[cid], by_id) or []} for cid in order}
    found: list[tuple[str, str]] = []
    for index, first in enumerate(order):
        ax, ay, aw, ah = placed[first]
        for second in order[index + 1 :]:
            if second in above[first] or first in above[second]:
                continue
            bx, by, bw, bh = placed[second]
            if not (ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah):
                continue
            if (first in containers and _inside(placed[second], placed[first])) or (
                second in containers and _inside(placed[first], placed[second])
            ):
                continue
            found.append((first, second))
    return found


Point = tuple[Fraction, Fraction]


def _segment(source: Box, target: Box) -> tuple[Point, Point] | None:
    """The straight arrow from the border of one box to the border of the other, or None."""
    scx, scy = source[0] + source[2] / 2, source[1] + source[3] / 2
    tcx, tcy = target[0] + target[2] / 2, target[1] + target[3] / 2
    dx, dy = tcx - scx, tcy - scy
    if dx == 0 and dy == 0:
        return None

    def leave(box: Box) -> Fraction:
        reach = []
        if dx != 0:
            reach.append(box[2] / 2 / abs(dx))
        if dy != 0:
            reach.append(box[3] / 2 / abs(dy))
        return min(reach)

    t_start, t_end = leave(source), 1 - leave(target)
    if t_start >= t_end:
        return None
    return (scx + dx * t_start, scy + dy * t_start), (scx + dx * t_end, scy + dy * t_end)


def _side(p: Point, q: Point, r: Point) -> int:
    value = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return (value > 0) - (value < 0)


def crossings(drawing: Drawing) -> list[tuple[str, str]]:
    placed = boxes(drawing)
    segments: list[tuple[str, Point, Point]] = []
    for cell in drawing.cells:
        if cell.edge and cell.source in placed and cell.target in placed:
            line = _segment(placed[cell.source], placed[cell.target])
            if line is not None:
                segments.append((cell.id, line[0], line[1]))
    found: list[tuple[str, str]] = []
    for index, (first, a1, a2) in enumerate(segments):
        for second, b1, b2 in segments[index + 1 :]:
            if (
                _side(a1, a2, b1) * _side(a1, a2, b2) < 0
                and _side(b1, b2, a1) * _side(b1, b2, a2) < 0
            ):
                found.append((first, second))
    return found


def labels(drawing: Drawing) -> dict[str, str]:
    return {cell.id: cell.label for cell in drawing.cells if cell.vertex}


def resources(drawing: Drawing) -> dict[str, tuple[str, ...]]:
    """Each box that is not a frame (and not the legend), with the ids of the frames around it."""
    by_id = drawing.by_id()
    found: dict[str, tuple[str, ...]] = {}
    for cell in drawing.cells:
        if not cell.vertex or is_frame(cell) or cell.id == LEGEND_ID:
            continue
        above = _ancestors(cell, by_id)
        if above is None:
            raise RefusedError(f"parents of {cell.id!r} do not lead to the page")
        found[cell.id] = tuple(a.id for a in reversed(above))
    return found
