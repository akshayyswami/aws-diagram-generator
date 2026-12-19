"""Build the IR from the bytes of a template.

This is the one entry point of the core: `build_ir(data)`. It loads the document, accounts for
every resource, places each one, derives the arrows and lists everything it could not check. It
reads no file and runs no code from the template. A template that is over a limit or unsafe gets an
IR with no picture in it and one refusal code, never a partial picture.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from aws_diagram_generator.core import catalog
from aws_diagram_generator.core.graph import (
    Node,
    derive_edges,
    derive_externals,
    find_cycles,
)
from aws_diagram_generator.core.limits import DEFAULT_LIMITS, Limits
from aws_diagram_generator.core.loader import Refusal, load_document
from aws_diagram_generator.core.model import Frame, Ir, NotChecked, Options, Resource
from aws_diagram_generator.core.placement import place
from aws_diagram_generator.core.refs import Scan, scan_resource

SAM_TRANSFORM = "AWS::Serverless-2016-10-31"
_FOR_EACH = "Fn::ForEach::"


def _refused(code: str, detail: str, options: Options) -> Ir:
    return Ir(options, (), (), (), (), (NotChecked(code, None, detail),), ())


def _transform_names(value: Any) -> list[str]:
    items = value if isinstance(value, list) else [value]
    names: list[str] = []
    for item in items:
        if isinstance(item, str):
            names.append(item)
        elif isinstance(item, dict) and isinstance(item.get("Name"), str):
            names.append(str(item["Name"]))
        else:
            names.append("<expression>")
    return names


def _top_level_transforms(document: Mapping[str, Any]) -> list[NotChecked]:
    if "Transform" not in document:
        return []
    return [
        NotChecked("transform-not-run", None, name)
        for name in _transform_names(document["Transform"])
        if name != SAM_TRANSFORM
    ]


def _option_frames(options: Options) -> list[Frame]:
    frames: list[Frame] = []
    outer: tuple[str, ...] = ()
    if options.account is not None:
        frames.append(Frame("account", options.account, ()))
        outer = (options.account,)
    if options.region is not None:
        frames.append(Frame("region", options.region, outer))
    return frames


def _note_order(note: NotChecked) -> tuple[str, str, str]:
    return (note.code, note.subject or "", note.detail)


def build_ir(data: bytes, limits: Limits = DEFAULT_LIMITS, options: Options | None = None) -> Ir:
    """Read a CloudFormation or SAM template (JSON or YAML) and return its IR."""
    options = options or Options()
    loaded = load_document(data, limits)
    if isinstance(loaded, Refusal):
        return _refused(loaded.code, loaded.detail, options)
    document = loaded

    entries = document.get("Resources")
    if not isinstance(entries, dict):
        return _refused("not-a-template", "there is no Resources mapping", options)

    notes: list[NotChecked] = _top_level_transforms(document)
    bodies: dict[str, dict[str, Any]] = {}
    unaccounted: list[str] = []
    for key, body in entries.items():
        name = str(key)
        if name.startswith(_FOR_EACH):
            notes.append(
                NotChecked(
                    "for-each-not-expanded", name, "the loop is not expanded, so it is not drawn"
                )
            )
        elif isinstance(key, str) and isinstance(body, dict) and isinstance(body.get("Type"), str):
            bodies[name] = body
        else:
            unaccounted.append(name)
            notes.append(
                NotChecked(
                    "invalid-resource", name, "the entry is not a mapping with a string Type"
                )
            )
    if len(bodies) + len(unaccounted) > limits.max_resources:
        return _refused(
            "too-many-resources",
            f"{len(bodies) + len(unaccounted)} resources, the limit is {limits.max_resources}",
            options,
        )

    parameters = document.get("Parameters")
    parameter_names = set(parameters) if isinstance(parameters, dict) else set()
    scans: dict[str, Scan] = {
        name: scan_resource(body, bodies.keys(), parameter_names) for name, body in bodies.items()
    }
    nodes = [
        Node(
            name,
            str(body["Type"]),
            catalog.classify(str(body["Type"]))[0],
            str(body["Type"]) in catalog.FRAME_TYPES,
            body,
            scans[name],
        )
        for name, body in sorted(bodies.items())
    ]

    placement = place(bodies)
    clash = next((note for note in placement.notes if note.code == "frame-name-clash"), None)
    if clash is not None:
        # Refused like every other refusal: blank, with a fixed text and nothing from the template.
        return _refused(clash.code, clash.detail, options)
    notes.extend(placement.notes)
    resources: list[Resource] = []
    for node in nodes:
        kind, fold_reason = catalog.classify(node.type)
        resources.append(
            Resource(
                id=node.id,
                type=node.type,
                kind=kind,
                frame=node.frame,
                container=None if kind == "folded" else placement.containers[node.id],
                conditional="Condition" in node.body,
                fold_reason=fold_reason,
            )
        )
        if kind == "generic":
            notes.append(NotChecked("no-icon", node.id, f"{node.type} has no icon yet"))
        if node.type == catalog.NESTED_STACK:
            notes.append(NotChecked("nested-stack", node.id, "the nested template is not opened"))
        if kind != "folded":
            notes.extend(
                NotChecked("unresolved-reference", node.id, name) for name in node.scan.unresolved
            )
        if node.scan.transforms:
            notes.append(NotChecked("transform-not-run", node.id, "Fn::Transform is not run"))

    edges, edge_notes = derive_edges(nodes)
    externals, external_notes = derive_externals(nodes)
    if len(edges) > limits.max_edges:
        return _refused(
            "too-many-edges",
            f"{len(edges)} references between resources, the limit is {limits.max_edges}",
            options,
        )
    if len(externals) > limits.max_externals:
        return _refused(
            "too-many-imports",
            f"{len(externals)} imported names, the limit is {limits.max_externals}",
            options,
        )
    notes.extend(edge_notes)
    notes.extend(external_notes)
    notes.extend(find_cycles(nodes))

    frames = [*_option_frames(options), *placement.frames]
    return Ir(
        options=options,
        resources=tuple(resources),
        frames=tuple(frames),
        edges=edges,
        externals=externals,
        not_checked=tuple(sorted(notes, key=_note_order)),
        unaccounted=tuple(sorted(unaccounted)),
    )
