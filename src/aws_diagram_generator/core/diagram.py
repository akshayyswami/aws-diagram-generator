"""The IR as something to draw: nodes with parents, arrows and a legend.

Nothing here has a position. A node is a frame (a box that holds others), a resource (a box with an
icon or a generic box) or an external marker. A resource's parent is the innermost frame of its
chain, so the nesting in the file is the chain in the IR. A folded resource is not a node: it is
counted and listed in the legend, with every "not checked" reason.
"""

from __future__ import annotations

import textwrap
from dataclasses import dataclass, replace
from typing import Literal

from aws_diagram_generator.core import shapes
from aws_diagram_generator.core.model import Ir

NodeKind = Literal["frame", "resource", "external"]
_KIND_RANK = {"frame": 0, "resource": 1, "external": 2}
_LEGEND_WIDTH = 96


@dataclass(frozen=True)
class Node:
    id: str
    kind: NodeKind
    parent: str | None
    label: str
    type: str | None  # the AWS type, for a resource
    style: str  # "frame:<kind>", "icon", "generic" or "external"
    conditional: bool
    notes: tuple[str, ...]  # "not checked" codes that are about this box
    sort: tuple[int, int, str]


@dataclass(frozen=True)
class DiagramEdge:
    source: str
    target: str
    via: tuple[str, ...]
    external: bool


@dataclass(frozen=True)
class Diagram:
    nodes: tuple[Node, ...]
    edges: tuple[DiagramEdge, ...]
    legend: tuple[str, ...]

    def children(self, parent: str | None) -> list[Node]:
        """The nodes directly inside `parent`, frames first, in a fixed order."""
        return sorted(
            (node for node in self.nodes if node.parent == parent),
            key=lambda node: (node.sort, node.label),
        )


def _unique(wanted: str, taken: set[str]) -> str:
    name, number = wanted, 1
    while name in taken:
        number += 1
        name = f"{wanted}~{number}"
    taken.add(name)
    return name


def _legend(ir: Ir) -> tuple[str, ...]:
    lines: list[str] = []
    by_reason: dict[str, list[str]] = {}
    for resource in ir.resources:
        if resource.kind == "folded" and resource.fold_reason is not None:
            by_reason.setdefault(resource.fold_reason, []).append(resource.id)
    if by_reason:
        total = sum(len(ids) for ids in by_reason.values())
        lines.append(f"Folded: counted, not drawn ({total})")
        for reason, ids in sorted(by_reason.items()):
            lines.extend(_wrapped(f"{reason} ({len(ids)}): {', '.join(sorted(ids))}"))
    grouped: dict[str, list[str]] = {}
    for note in ir.not_checked:
        item = note.detail if note.code == "circular-reference" else note.subject or note.detail
        grouped.setdefault(note.code, []).append(item)
    for code, items in sorted(grouped.items()):
        names = sorted(set(items))
        lines.extend(_wrapped(f"not checked: {code} ({len(names)}): {', '.join(names)}"))
    if any(resource.conditional for resource in ir.resources if resource.kind != "folded"):
        lines.append("Faded box: created only when a condition holds")
    if ir.unaccounted:
        lines.extend(_wrapped(f"Unaccounted: {', '.join(ir.unaccounted)}"))
    return tuple(lines)


def _wrapped(text: str) -> list[str]:
    first, *rest = textwrap.wrap(text, _LEGEND_WIDTH, break_long_words=True) or [text]
    return [first, *(f"  {line}" for line in rest)]


def with_notes(diagram: Diagram, notes: tuple[tuple[str, str], ...]) -> Diagram:
    """Add "not checked" lines that come from drawing rather than from the template."""
    lines = [
        line for code, detail in notes for line in _wrapped(f"not checked: {code} (1): {detail}")
    ]
    return replace(diagram, legend=(*diagram.legend, *lines))


def build_diagram(ir: Ir) -> Diagram:
    taken: set[str] = set()
    nodes: list[Node] = []
    option_ids: dict[str, str] = {}
    top: str | None = None

    for frame in ir.frames:
        if frame.kind in ("account", "region"):
            node_id = _unique(f"f:{frame.kind}:{frame.name}", taken)
            option_ids[frame.kind] = node_id
            nodes.append(
                Node(
                    node_id,
                    "frame",
                    top,
                    frame.name,
                    None,
                    f"frame:{frame.kind}",
                    False,
                    (),
                    (0, 0, frame.kind),
                )
            )
            top = node_id

    paths: dict[tuple[str, ...], str] = {}
    types = {resource.id: resource.type for resource in ir.resources}
    conditional = {resource.id for resource in ir.resources if resource.conditional}
    template_frames = sorted(
        (f for f in ir.frames if f.kind not in ("account", "region")),
        key=lambda f: (f.parent, f.name),
    )
    for frame in template_frames:
        path = (*frame.parent, frame.name)
        node_id = _unique("f:" + "/".join(path), taken)
        paths[path] = node_id
        nodes.append(
            Node(
                node_id,
                "frame",
                paths.get(frame.parent, top) if frame.parent else top,
                frame.name,
                types.get(frame.name) if frame.kind != "az" else None,
                f"frame:{frame.kind}",
                frame.name in conditional,
                (),
                (0, 0, frame.name),
            )
        )

    notes_for: dict[str, list[str]] = {}
    for note in ir.not_checked:
        if note.subject is not None:
            notes_for.setdefault(note.subject, []).append(note.code)

    resource_ids: dict[str, str] = {}
    for resource in sorted(ir.resources, key=lambda r: r.id):
        if resource.kind == "folded" or resource.frame:
            continue
        node_id = _unique(f"r:{resource.id}", taken)
        resource_ids[resource.id] = node_id
        container = resource.container or ()
        parent = paths.get(container, top) if container else top
        shape = shapes.SHAPES.get(resource.type)
        rank = shapes.category_rank(shape.category) if shape else len(shapes.CATEGORY_ORDER)
        generic = resource.kind == "generic"
        nodes.append(
            Node(
                node_id,
                "resource",
                parent,
                resource.id,
                resource.type,
                "generic" if generic else "icon",
                resource.conditional,
                tuple(sorted(set(notes_for.get(resource.id, ())))),
                (1, rank, resource.type),
            )
        )

    edges = [
        DiagramEdge(resource_ids[e.source], resource_ids[e.target], e.via, False)
        for e in ir.edges
        if e.source in resource_ids and e.target in resource_ids
    ]
    for external in ir.externals:
        node_id = _unique(f"x:{external.name}", taken)
        nodes.append(
            Node(
                node_id,
                "external",
                top,
                external.name,
                None,
                "external",
                False,
                (),
                (2, 0, external.name),
            )
        )
        edges.extend(
            DiagramEdge(resource_ids[user], node_id, ("import",), True)
            for user in external.used_by
            if user in resource_ids
        )

    return Diagram(tuple(nodes), tuple(edges), _legend(ir))
