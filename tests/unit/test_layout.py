"""The nested grid: the control layout and the fallback that needs nothing installed."""

from __future__ import annotations

import textwrap
from dataclasses import replace

from aws_diagram_generator.core import layout
from aws_diagram_generator.core.build import build_ir
from aws_diagram_generator.core.diagram import Diagram, build_diagram
from aws_diagram_generator.core.layout import Rect

TEXT = """\
Resources:
  Vpc: {Type: AWS::EC2::VPC}
  SubnetA:
    Type: AWS::EC2::Subnet
    Properties: {VpcId: !Ref Vpc, AvailabilityZone: !Select [0, !GetAZs ""]}
  SubnetB:
    Type: AWS::EC2::Subnet
    Properties: {VpcId: !Ref Vpc, AvailabilityZone: !Select [1, !GetAZs ""]}
  Empty:
    Type: AWS::EC2::Subnet
    Properties: {VpcId: !Ref Vpc, AvailabilityZone: !Select [2, !GetAZs ""]}
  F1: {Type: AWS::Lambda::Function, Properties: {VpcConfig: {SubnetIds: [!Ref SubnetA]}}}
  F2: {Type: AWS::Lambda::Function, Properties: {VpcConfig: {SubnetIds: [!Ref SubnetA]}}}
  F3: {Type: AWS::Lambda::Function, Properties: {VpcConfig: {SubnetIds: [!Ref SubnetA]}}}
  D1: {Type: AWS::DynamoDB::Table}
  D2: {Type: AWS::DynamoDB::Table}
  Q: {Type: AWS::SQS::Queue}
  X: {Type: AWS::S3::Bucket, Properties: {Tags: [{Key: a, Value: !ImportValue elsewhere}]}}
"""


def diagram() -> Diagram:
    return build_diagram(build_ir(textwrap.dedent(TEXT).encode()))


def inside(inner: Rect, outer: Rect) -> bool:
    return (
        inner.x >= 0
        and inner.y >= 0
        and inner.x + inner.w <= outer.w
        and inner.y + inner.h <= outer.h
    )


def apart(a: Rect, b: Rect) -> bool:
    return a.x + a.w <= b.x or b.x + b.w <= a.x or a.y + a.h <= b.y or b.y + b.h <= a.y


def test_every_node_gets_a_rectangle() -> None:
    d = diagram()
    geometry = layout.grid_layout(d)
    assert set(geometry) == {n.id for n in d.nodes}


def test_a_resource_has_the_footprint_the_engines_are_given() -> None:
    d = diagram()
    geometry = layout.grid_layout(d)
    for node in d.nodes:
        if node.kind != "frame":
            width, height = layout.footprint(node)
            assert (geometry[node.id].w, geometry[node.id].h) == (width, height)


def test_a_long_label_gets_a_wider_slot_than_a_short_one_up_to_a_cap() -> None:
    d = diagram()
    short = next(n for n in d.nodes if n.label == "Q")
    long_name = replace(short, label="A" * 24)
    huge = replace(short, label="A" * 400)
    assert layout.footprint(short)[0] == layout.NODE_W
    assert layout.footprint(long_name)[0] > layout.NODE_W
    assert layout.footprint(huge)[0] == layout.SLOT_MAX_W
    assert layout.footprint(short)[1] == layout.NODE_H + layout.LABEL_H


def test_the_icon_is_centred_at_the_top_of_its_slot() -> None:
    d = diagram()
    node = next(n for n in d.nodes if n.label == "Q")
    slot = Rect(100, 50, 140, 88)
    icon = layout.vertex_rect(node, slot)
    assert (icon.w, icon.h) == (layout.NODE_W, layout.NODE_H)
    assert icon.y == slot.y
    assert icon.x - slot.x == (slot.x + slot.w) - (icon.x + icon.w)


def test_a_frame_is_never_drawn_over_by_its_own_title() -> None:
    d = diagram()
    geometry = layout.grid_layout(d)
    for node in d.nodes:
        if node.kind == "frame":
            assert geometry[node.id].w >= layout.title_width(node.label)


def test_a_frame_vertex_is_its_own_rectangle() -> None:
    d = diagram()
    frame = next(n for n in d.nodes if n.kind == "frame")
    rect = Rect(1, 2, 300, 200)
    assert layout.vertex_rect(frame, rect) == rect


def test_children_sit_inside_their_frame_below_the_header() -> None:
    d = diagram()
    geometry = layout.grid_layout(d)
    for node in d.nodes:
        if node.parent is not None:
            child, parent = geometry[node.id], geometry[node.parent]
            assert inside(child, parent), node.id
            assert child.x >= layout.FRAME_PAD
            assert child.y >= layout.FRAME_TOP


def test_siblings_never_overlap() -> None:
    d = diagram()
    geometry = layout.grid_layout(d)
    parents = {n.parent for n in d.nodes}
    for parent in parents:
        siblings = d.children(parent)
        for index, first in enumerate(siblings):
            for second in siblings[index + 1 :]:
                assert apart(geometry[first.id], geometry[second.id]), (first.id, second.id)


def test_an_empty_frame_still_has_a_size() -> None:
    d = diagram()
    geometry = layout.grid_layout(d)
    empty = next(n for n in d.nodes if n.label == "Empty")
    assert geometry[empty.id].w >= layout.FRAME_MIN_W
    assert geometry[empty.id].h >= layout.FRAME_MIN_H


def test_the_same_diagram_gives_the_same_rectangles() -> None:
    assert layout.grid_layout(diagram()) == layout.grid_layout(diagram())


def test_more_children_make_a_wider_grid_not_one_tall_column() -> None:
    d = diagram()
    geometry = layout.grid_layout(d)
    subnet = next(n for n in d.nodes if n.label == "SubnetA")
    xs = {geometry[c.id].x for c in d.children(subnet.id)}
    ys = {geometry[c.id].y for c in d.children(subnet.id)}
    assert len(xs) >= 2
    assert len(ys) >= 1


def test_the_bounds_of_a_layout_are_the_union_of_its_top_level_boxes() -> None:
    d = diagram()
    geometry = layout.grid_layout(d)
    width, height = layout.bounds(d, geometry)
    for node in d.children(None):
        rect = geometry[node.id]
        assert rect.x + rect.w <= width
        assert rect.y + rect.h <= height
