"""Write the diagram as an uncompressed draw.io file.

The file holds nothing the reader cannot see in the drawing: labels are plain text (no HTML), shapes
are named by draw.io's own AWS stencils and no icon file is bundled. Arrows are straight lines, so
the picture and the crossing count in `evals/` describe the same thing. No timestamps or ids that
change between runs: the same diagram is the same bytes.
"""

from __future__ import annotations

import unicodedata
from xml.sax.saxutils import escape

from aws_diagram_generator.core import layout, shapes
from aws_diagram_generator.core.diagram import Diagram, DiagramEdge, Node
from aws_diagram_generator.core.layout import Rect

LEGEND_ID = "legend"
_INK = "#232F3E"
_GREY = "#879196"
_CHAR_W = 7  # the legend is set in a fixed-width font at 11 points
_LINE_H = 15
_LEGEND_PAD = 10
_FRAME_FONT = "fontSize=12;fontStyle=0;"


def _clean(text: str) -> str:
    """Drop what XML 1.0 cannot hold and what can reorder or hide text in a label."""
    kept = [
        " " if char in "\t\r\n" else char
        for char in text
        if unicodedata.category(char) not in ("Cc", "Cf", "Cs", "Co", "Cn") or char in "\t\r\n"
    ]
    return "".join(kept)


def _attr(text: str) -> str:
    return escape(text, {'"': "&quot;", "\n": "&#xa;"})


def _label(text: str) -> str:
    return _attr(_clean(text))


def _frame_style(node: Node) -> str:
    kind = node.style.split(":", 1)[1]
    look = shapes.FRAME_STYLES[kind]
    colour = look["colour"]
    parts = ["container=1", "collapsible=0", "recursiveResize=0", "pointerEvents=0"]
    if look["icon"]:
        parts += [
            "shape=mxgraph.aws4.group",
            f"grIcon=mxgraph.aws4.{look['icon']}",
            "spacingLeft=30",
        ]
    else:
        parts += ["rounded=0", "spacingLeft=10"]
    parts += [
        "fillColor=none",
        f"strokeColor={colour}",
        f"fontColor={colour}",
        "verticalAlign=top",
        "align=left",
        f"dashed={look['dashed']}",
        _FRAME_FONT,
    ]
    return ";".join(parts) + ";"


def _box_style(node: Node) -> str:
    label = (
        f"verticalLabelPosition=bottom;verticalAlign=top;align=center;fontColor={_INK};fontSize=12"
    )
    faded = ";opacity=55" if node.conditional else ""
    if node.style == "external":
        return f"ellipse;dashed=1;fillColor=none;strokeColor={_GREY};{label}{faded};"
    if node.style == "generic":
        return f"rounded=1;dashed=1;fillColor=#F2F3F3;strokeColor={_GREY};{label}{faded};"
    shape = shapes.SHAPES[node.type or ""]
    return (
        f"shape=mxgraph.aws4.resourceIcon;resIcon=mxgraph.aws4.{shape.icon};"
        f"fillColor={shape.colour};strokeColor=#ffffff;aspect=fixed;{label}{faded};"
    )


def _style(node: Node) -> str:
    return _frame_style(node) if node.kind == "frame" else _box_style(node)


def _edge_style(edge: DiagramEdge) -> str:
    dash = "dashed=1;" if edge.external else ""
    return f"endArrow=classic;endFill=1;strokeColor={_INK};{dash}"


def _legend_cell(lines: tuple[str, ...], x: int, y: int) -> tuple[str, int, int]:
    width = max(len(line) for line in lines) * _CHAR_W + 2 * _LEGEND_PAD
    height = len(lines) * _LINE_H + 2 * _LEGEND_PAD
    style = (
        "rounded=0;whiteSpace=nowrap;align=left;verticalAlign=top;fontFamily=Courier New;"
        f"fontSize=11;fontColor={_INK};fillColor=#FFFFFF;strokeColor={_GREY};"
        f"spacingLeft={_LEGEND_PAD};spacingTop={_LEGEND_PAD};"
    )
    text = "&#xa;".join(_label(line) for line in lines)
    cell = (
        f'<mxCell id="{LEGEND_ID}" value="{text}" style="{style}" vertex="1" parent="1">'
        f'<mxGeometry x="{x}" y="{y}" width="{width}" height="{height}" as="geometry"/></mxCell>'
    )
    return cell, width, height


def to_drawio(diagram: Diagram, geometry: dict[str, Rect]) -> str:
    ids = {node.id: str(index) for index, node in enumerate(diagram.nodes, start=2)}
    edge_start = len(diagram.nodes) + 2
    out: list[str] = ['<mxCell id="0"/>', '<mxCell id="1" parent="0"/>']

    for node in diagram.nodes:
        rect = layout.vertex_rect(node, geometry[node.id])
        parent = ids[node.parent] if node.parent is not None else "1"
        out.append(
            f'<mxCell id="{ids[node.id]}" value="{_label(node.label)}" style="{_style(node)}" '
            f'vertex="1" parent="{parent}">'
            f'<mxGeometry x="{rect.x}" y="{rect.y}" width="{rect.w}" height="{rect.h}" '
            f'as="geometry"/></mxCell>'
        )
    for number, edge in enumerate(diagram.edges, start=edge_start):
        out.append(
            f'<mxCell id="{number}" value="" style="{_edge_style(edge)}" edge="1" parent="1" '
            f'source="{ids[edge.source]}" target="{ids[edge.target]}">'
            '<mxGeometry relative="1" as="geometry"/></mxCell>'
        )

    width, height = layout.bounds(diagram, geometry)
    if diagram.legend:
        cell, legend_w, legend_h = _legend_cell(diagram.legend, layout.PAGE_MARGIN, height)
        out.append(cell)
        width = max(width, layout.PAGE_MARGIN + legend_w + layout.PAGE_MARGIN)
        height += legend_h + layout.PAGE_MARGIN

    page_w, page_h = max(850, width), max(1100, height)
    model = (
        f'<mxGraphModel dx="{page_w}" dy="{page_h}" grid="1" gridSize="10" guides="1" '
        f'tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" '
        f'pageWidth="{page_w}" pageHeight="{page_h}" math="0" shadow="0">'
    )
    body = "".join(out)
    return (
        '<mxfile host="aws-diagram-generator">'
        f'<diagram id="diagram" name="Page-1">{model}<root>{body}</root></mxGraphModel></diagram>'
        "</mxfile>\n"
    )
