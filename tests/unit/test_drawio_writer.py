"""The .drawio writer: a diagram and its rectangles turned into an uncompressed mxfile."""

from __future__ import annotations

import textwrap
import xml.etree.ElementTree as ET

from aws_diagram_generator.core import layout, shapes
from aws_diagram_generator.core.build import build_ir
from aws_diagram_generator.core.diagram import build_diagram
from aws_diagram_generator.core.drawio import to_drawio
from aws_diagram_generator.core.model import Options

NETWORK = """\
Resources:
  Vpc: {Type: AWS::EC2::VPC}
  SubnetA:
    Type: AWS::EC2::Subnet
    Properties: {VpcId: !Ref Vpc, AvailabilityZone: !Select [0, !GetAZs ""]}
  Fn:
    Type: AWS::Lambda::Function
    Properties: {VpcConfig: {SubnetIds: [!Ref SubnetA]}, Role: !GetAtt Role.Arn}
  Role: {Type: AWS::IAM::Role}
  Queue: {Type: AWS::SQS::Queue}
  Other:
    Type: AWS::SNS::Topic
    Properties: {TopicName: !ImportValue shared, DisplayName: !Ref Queue}
  Mystery: {Type: AWS::Foo::Bar}
"""


def draw(text: str = NETWORK, options: Options | None = None) -> tuple[str, ET.Element]:
    diagram = build_diagram(build_ir(textwrap.dedent(text).encode(), options=options))
    text_out = to_drawio(diagram, layout.grid_layout(diagram))
    return text_out, ET.fromstring(text_out)  # noqa: S314


def cells(root: ET.Element) -> list[ET.Element]:
    return list(root.iter("mxCell"))


def by_label(root: ET.Element, label: str) -> ET.Element:
    return next(c for c in cells(root) if c.get("value") == label)


def test_the_file_is_an_uncompressed_mxfile_with_one_page() -> None:
    _, root = draw()
    assert root.tag == "mxfile"
    pages = root.findall("diagram")
    assert len(pages) == 1
    assert pages[0].find("mxGraphModel/root") is not None


def test_the_two_root_cells_come_first_and_every_id_is_unique() -> None:
    _, root = draw()
    all_cells = cells(root)
    assert [c.get("id") for c in all_cells[:2]] == ["0", "1"]
    assert all_cells[1].get("parent") == "0"
    ids = [c.get("id") for c in all_cells]
    assert len(ids) == len(set(ids))


def test_every_parent_source_and_target_exists_and_a_parent_is_written_first() -> None:
    _, root = draw()
    seen: set[str] = set()
    for cell in cells(root):
        parent = cell.get("parent")
        if parent is not None:
            assert parent in seen, cell.get("id")
        seen.add(cell.get("id") or "")
    for cell in cells(root):
        for end in ("source", "target"):
            if cell.get(end) is not None:
                assert cell.get(end) in seen


def test_nesting_in_the_file_is_the_frame_chain() -> None:
    _, root = draw()
    ids = {c.get("id"): c for c in cells(root)}
    fn = by_label(root, "Fn")
    chain = []
    parent = ids[fn.get("parent")]
    while parent.get("id") != "1":
        chain.append(parent.get("value"))
        parent = ids[parent.get("parent")]
    assert chain == ["SubnetA", "Az0", "Vpc"]
    assert by_label(root, "Queue").get("parent") == "1"


def test_a_frame_is_a_container_and_a_resource_is_not() -> None:
    _, root = draw()
    assert "container=1" in (by_label(root, "Vpc").get("style") or "")
    assert "container=1" not in (by_label(root, "Fn").get("style") or "")


def test_a_known_type_gets_its_draw_io_shape_by_name() -> None:
    _, root = draw()
    style = by_label(root, "Fn").get("style") or ""
    assert f"resIcon=mxgraph.aws4.{shapes.SHAPES['AWS::Lambda::Function'].icon}" in style
    assert shapes.SHAPES["AWS::Lambda::Function"].colour in style


def test_a_generic_box_is_dashed_and_says_why() -> None:
    _, root = draw()
    mystery = by_label(root, "Mystery")
    assert "dashed=1" in (mystery.get("style") or "")
    assert "shape=mxgraph.aws4.resourceIcon" not in (mystery.get("style") or "")
    assert by_label(root, "Mystery").get("value") == "Mystery"
    assert any("not checked: no-icon (1): Mystery" in (c.get("value") or "") for c in cells(root))


def test_a_box_is_written_as_its_icon_rectangle_inside_the_slot_it_was_given() -> None:
    diagram = build_diagram(build_ir(textwrap.dedent(NETWORK).encode()))
    geometry = layout.grid_layout(diagram)
    root = ET.fromstring(to_drawio(diagram, geometry))  # noqa: S314
    queue = next(n for n in diagram.nodes if n.label == "Queue")
    rect = layout.vertex_rect(queue, geometry[queue.id])
    geo = by_label(root, "Queue").find("mxGeometry")
    assert geo is not None
    assert (geo.get("x"), geo.get("y"), geo.get("width"), geo.get("height")) == (
        str(rect.x),
        str(rect.y),
        str(rect.w),
        str(rect.h),
    )
    assert geo.get("as") == "geometry"


def test_an_arrow_joins_two_boxes_and_an_import_is_dashed() -> None:
    _, root = draw()
    ids = {c.get("id"): c.get("value") for c in cells(root)}
    edges = [c for c in cells(root) if c.get("edge") == "1"]
    pairs = {(ids[e.get("source")], ids[e.get("target")]) for e in edges}
    assert ("Other", "Queue") in pairs
    assert ("Other", "shared") in pairs
    dashed = next(e for e in edges if ids[e.get("target")] == "shared")
    assert "dashed=1" in (dashed.get("style") or "")
    plain = next(e for e in edges if ids[e.get("target")] == "Queue")
    assert "dashed=1" not in (plain.get("style") or "")


def test_an_arrow_is_a_straight_line_so_the_file_and_the_score_agree() -> None:
    _, root = draw()
    for edge in (c for c in cells(root) if c.get("edge") == "1"):
        assert "edgeStyle" not in (edge.get("style") or "")


def test_the_legend_lists_the_folded_resource_and_sits_outside_every_other_box() -> None:
    diagram = build_diagram(build_ir(textwrap.dedent(NETWORK).encode()))
    geometry = layout.grid_layout(diagram)
    root = ET.fromstring(to_drawio(diagram, geometry))  # noqa: S314
    legend = next(c for c in cells(root) if c.get("id") == "legend")
    assert "Role" in (legend.get("value") or "")
    assert "Folded" in (legend.get("value") or "")
    geo = legend.find("mxGeometry")
    assert geo is not None
    top = int(float(geo.get("y") or 0))
    assert top >= max(rect.y + rect.h for rect in (geometry[n.id] for n in diagram.children(None)))


def test_no_legend_when_there_is_nothing_to_say() -> None:
    _, root = draw("Resources:\n  Q: {Type: AWS::SQS::Queue}\n")
    assert all(c.get("id") != "legend" for c in cells(root))


def test_hostile_labels_stay_text_and_the_file_stays_well_formed() -> None:
    text, root = draw(
        """\
        Resources:
          Vpc: {Type: AWS::EC2::VPC}
          S:
            Type: AWS::EC2::Subnet
            Properties:
              VpcId: !Ref Vpc
              AvailabilityZone: "<img src=x onerror=alert(1)>&amp;\\"'\\u0001\\u202e"
        """
    )
    assert "<img" not in text
    assert "\x01" not in text
    labels = {c.get("value") for c in cells(root)}
    assert any(label and "<img src=x onerror=alert(1)>&amp;" in label for label in labels)
    assert all("html=1" not in (c.get("style") or "") for c in cells(root))


def test_the_same_diagram_gives_the_same_bytes() -> None:
    first, _ = draw()
    second, _ = draw()
    assert first == second
    assert "\r" not in first


def test_an_account_and_region_wrap_everything_in_the_file() -> None:
    _, root = draw(options=Options(account="123456789012", region="eu-west-1"))
    ids = {c.get("id"): c for c in cells(root)}
    queue = by_label(root, "Queue")
    region = ids[queue.get("parent")]
    assert region.get("value") == "eu-west-1"
    assert ids[region.get("parent")].get("value") == "123456789012"


def test_the_page_is_big_enough_for_the_diagram() -> None:
    diagram = build_diagram(build_ir(textwrap.dedent(NETWORK).encode()))
    geometry = layout.grid_layout(diagram)
    width, height = layout.bounds(diagram, geometry)
    root = ET.fromstring(to_drawio(diagram, geometry))  # noqa: S314
    model = root.find("diagram/mxGraphModel")
    assert model is not None
    assert int(model.get("pageWidth") or 0) >= width
    assert int(model.get("pageHeight") or 0) >= height
