"""The shape table covers every known type, and the diagram only asks for shapes that exist."""

from __future__ import annotations

import re

from aws_diagram_generator.core import catalog, layout, shapes
from aws_diagram_generator.core.build import build_ir
from aws_diagram_generator.core.diagram import build_diagram
from aws_diagram_generator.core.drawio import to_drawio


def test_every_known_type_has_a_shape_or_is_drawn_as_a_frame() -> None:
    without = set(catalog.KNOWN_TYPES) - set(shapes.SHAPES)
    assert without == set(catalog.FRAME_TYPES)


def test_no_shape_is_for_a_type_the_tool_does_not_know() -> None:
    assert set(shapes.SHAPES) <= set(catalog.KNOWN_TYPES)


def test_every_shape_has_a_known_category_and_a_colour() -> None:
    for shape in shapes.SHAPES.values():
        assert shape.category in shapes.CATEGORY_COLOURS
        assert re.fullmatch(r"#[0-9A-F]{6}", shape.colour)
        assert re.fullmatch(r"[a-z0-9_]+", shape.icon)


def test_every_kind_of_frame_has_a_style() -> None:
    assert set(shapes.FRAME_STYLES) == {"account", "region", "vpc", "az", "subnet"}


def test_a_template_of_every_known_type_draws_as_icons_and_frames_never_generic() -> None:
    lines = ["Resources:"]
    for index, name in enumerate(sorted(catalog.KNOWN_TYPES)):
        lines.append(f"  R{index}: {{Type: {name}}}")
    diagram = build_diagram(build_ir("\n".join(lines).encode()))
    assert [n.label for n in diagram.nodes if n.style == "generic"] == []
    assert sum(1 for n in diagram.nodes if n.style == "icon") == len(shapes.SHAPES)
    xml = to_drawio(diagram, layout.grid_layout(diagram))
    assert xml.count("resIcon=mxgraph.aws4.") == len(shapes.SHAPES)
