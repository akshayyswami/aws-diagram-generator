"""Arrows, external markers and cycles, from what the resources refer to.

The arrow rules are in docs/labelling.md. In short: a drawn resource that refers to another drawn
resource gets an arrow to it, except where the reference only says where it lives (the properties
that place it) and for the SAM blocks that are read in their own way. A few folded types (event
source mappings, security group rules, listeners) are the only record of a link, so they still
give an arrow. `DependsOn` is ordering and gives none. No arrow touches a VPC or subnet frame.

Cycles count every reference and `DependsOn`, because CloudFormation does.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from aws_diagram_generator.core import catalog
from aws_diagram_generator.core.catalog import Kind, pattern_matches
from aws_diagram_generator.core.model import Edge, External, NotChecked
from aws_diagram_generator.core.refs import Scan

_SAM_FUNCTION = "AWS::Serverless::Function"
_SAM_EVENTS = ("Properties", "Events")
_SAM_READ_ELSEWHERE = (_SAM_EVENTS, ("Properties", "Policies"))
_API_EVENTS = ("Api", "HttpApi")


@dataclass(frozen=True)
class Node:
    """One resource as the graph sees it."""

    id: str
    type: str
    kind: Kind
    frame: bool
    body: Mapping[str, Any]
    scan: Scan


def _containment(type_name: str) -> list[catalog.Pattern]:
    patterns = list(catalog.SUBNET_CARRIERS.get(type_name, ()))
    group = catalog.GROUP_CARRIERS.get(type_name)
    if group is not None:
        patterns.append(("Properties", group.property))
    vpc_property = catalog.VPC_CARRIERS.get(type_name)
    if vpc_property is not None:
        patterns.append(("Properties", vpc_property))
    return patterns


def _targets_under(node: Node, prefix: catalog.Pattern) -> set[str]:
    return {ref.target for ref in node.scan.references if pattern_matches(prefix, ref.path)}


def _sam_events(node: Node, add: Callable[[str, str, str], None], notes: list[NotChecked]) -> None:
    properties = node.body.get("Properties")
    events = properties.get("Events") if isinstance(properties, dict) else None
    if not isinstance(events, dict):
        return
    for key, event in sorted(events.items(), key=lambda item: str(item[0])):
        if not isinstance(event, dict):
            continue
        prefix = (*_SAM_EVENTS, str(key), "Properties")
        for target in sorted(_targets_under(node, prefix)):
            add(target, node.id, "sam-event")
        event_properties = event.get("Properties")
        names_its_api = isinstance(event_properties, dict) and (
            "RestApiId" in event_properties or "ApiId" in event_properties
        )
        if event.get("Type") in _API_EVENTS and not names_its_api:
            notes.append(
                NotChecked(
                    "implicit-resource",
                    node.id,
                    f"event {key} uses the API that SAM creates when the template is deployed",
                )
            )


def derive_edges(nodes: Sequence[Node]) -> tuple[tuple[Edge, ...], list[NotChecked]]:
    """Return the arrows, each with the rules that gave it, and the notes found on the way."""
    drawable = {node.id for node in nodes if node.kind != "folded" and not node.frame}
    pairs: dict[tuple[str, str], set[str]] = {}
    notes: list[NotChecked] = []

    def add(source: str, target: str, via: str) -> None:
        if source != target and source in drawable and target in drawable:
            pairs.setdefault((source, target), set()).add(via)

    for node in nodes:
        if node.id in drawable:
            skipped = _containment(node.type)
            if node.type == _SAM_FUNCTION:
                skipped.extend(_SAM_READ_ELSEWHERE)
            for ref in node.scan.references:
                if not any(pattern_matches(pattern, ref.path) for pattern in skipped):
                    add(node.id, ref.target, ref.kind)
            if node.type == _SAM_FUNCTION:
                _sam_events(node, add, notes)
        connector = catalog.CONNECTORS.get(node.type)
        if connector is not None and node.kind == "folded":
            sources = _targets_under(node, ("Properties", connector.source))
            targets = _targets_under(node, ("Properties", connector.target))
            for source in sorted(sources):
                for target in sorted(targets):
                    add(source, target, connector.via)

    edges = tuple(
        Edge(source, target, tuple(sorted(via))) for (source, target), via in sorted(pairs.items())
    )
    return edges, notes


def derive_externals(nodes: Sequence[Node]) -> tuple[tuple[External, ...], list[NotChecked]]:
    """Names imported from other stacks. An import used only by folded resources is left out."""
    users: dict[str, set[str]] = {}
    for node in nodes:
        if node.kind == "folded":
            continue
        for name in node.scan.imports:
            users.setdefault(name, set()).add(node.id)
    externals = tuple(External(name, tuple(sorted(ids))) for name, ids in sorted(users.items()))
    notes = [
        NotChecked(
            "defined-in-another-stack", external.name, f"used by {', '.join(external.used_by)}"
        )
        for external in externals
    ]
    return externals, notes


def _depends_on(body: Mapping[str, Any], ids: set[str]) -> set[str]:
    value = body.get("DependsOn")
    names = [value] if isinstance(value, str) else value if isinstance(value, list) else []
    return {name for name in names if isinstance(name, str) and name in ids}


def _strongly_connected(deps: Mapping[str, Sequence[str]]) -> list[tuple[str, ...]]:
    """Tarjan's algorithm without recursion. Returns the cycles, each sorted, in sorted order."""
    index_of: dict[str, int] = {}
    low: dict[str, int] = {}
    on_stack: set[str] = set()
    stack: list[str] = []
    cycles: list[tuple[str, ...]] = []
    counter = 0

    def visit(name: str) -> Iterator[str]:
        nonlocal counter
        index_of[name] = low[name] = counter
        counter += 1
        stack.append(name)
        on_stack.add(name)
        return iter(deps[name])

    for root in sorted(deps):
        if root in index_of:
            continue
        work = [(root, visit(root))]
        while work:
            name, children = work[-1]
            descended = False
            for child in children:
                if child not in index_of:
                    work.append((child, visit(child)))
                    descended = True
                    break
                if child in on_stack:
                    low[name] = min(low[name], index_of[child])
            if descended:
                continue
            work.pop()
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[name])
            if low[name] == index_of[name]:
                component: list[str] = []
                while True:
                    member = stack.pop()
                    on_stack.discard(member)
                    component.append(member)
                    if member == name:
                        break
                if len(component) > 1 or name in deps[name]:
                    cycles.append(tuple(sorted(component)))
    return sorted(cycles)


def find_cycles(nodes: Sequence[Node]) -> list[NotChecked]:
    """Resources that depend on each other, through references or `DependsOn`."""
    ids = {node.id for node in nodes}
    deps: dict[str, list[str]] = {}
    for node in nodes:
        skipped = [_SAM_EVENTS] if node.type == _SAM_FUNCTION else []
        targets = {
            ref.target
            for ref in node.scan.references
            if not any(pattern_matches(pattern, ref.path) for pattern in skipped)
        }
        deps[node.id] = sorted(targets | _depends_on(node.body, ids))
    return [
        NotChecked("circular-reference", members[0], ", ".join(members))
        for members in _strongly_connected(deps)
    ]
