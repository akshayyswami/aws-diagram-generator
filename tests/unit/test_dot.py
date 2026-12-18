"""The Graphviz layout: the DOT text we send, the JSON we read back, and the program call."""

from __future__ import annotations

import shutil
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "evals") not in sys.path:
    sys.path.insert(0, str(ROOT / "evals"))

from harness import drawfile  # noqa: E402

from aws_diagram_generator.adapters import graphviz  # noqa: E402
from aws_diagram_generator.core import dot, layout  # noqa: E402
from aws_diagram_generator.core.build import build_ir  # noqa: E402
from aws_diagram_generator.core.diagram import Diagram, build_diagram  # noqa: E402
from aws_diagram_generator.core.drawio import to_drawio  # noqa: E402
from aws_diagram_generator.core.layout import Rect  # noqa: E402

TEXT = """\
Resources:
  Vpc: {Type: AWS::EC2::VPC}
  SubnetA:
    Type: AWS::EC2::Subnet
    Properties: {VpcId: !Ref Vpc, AvailabilityZone: !Select [0, !GetAZs ""]}
  Empty:
    Type: AWS::EC2::Subnet
    Properties: {VpcId: !Ref Vpc, AvailabilityZone: !Select [1, !GetAZs ""]}
  F1: {Type: AWS::Lambda::Function, Properties: {VpcConfig: {SubnetIds: [!Ref SubnetA]}}}
  F2: {Type: AWS::Lambda::Function, Properties: {VpcConfig: {SubnetIds: [!Ref SubnetA]}}}
  Q: {Type: AWS::SQS::Queue, Properties: {RedrivePolicy: !Ref F1}}
"""


def diagram_of(text: str = TEXT) -> Diagram:
    return build_diagram(build_ir(textwrap.dedent(text).encode()))


def test_the_source_has_a_cluster_for_each_frame_with_something_in_it() -> None:
    source = dot.dot_source(diagram_of(), "TB")
    # Vpc, both zones and the subnet that holds two boxes. The empty subnet is a box, not a cluster.
    assert source.count("subgraph cluster_") == 4
    assert "rankdir=TB" in source
    assert source.count("->") == 1


def test_an_empty_frame_is_a_box_the_size_of_a_whole_frame() -> None:
    source = dot.dot_source(diagram_of(), "TB")
    width = layout.FRAME_MIN_W / dot.PT
    assert f"width={width:.4f}" in source


def test_no_text_from_the_template_is_in_the_source() -> None:
    hostile = TEXT.replace("Q:", 'Q"];\nsystem [shell=1]; x["y:')
    for template in (TEXT, hostile):
        source = dot.dot_source(diagram_of(template), "TB")
        assert "Vpc" not in source
        assert "SubnetA" not in source
        assert "system" not in source


def test_the_direction_is_one_of_two() -> None:
    with pytest.raises(ValueError, match="direction"):
        dot.dot_source(diagram_of(), "RL; x=")


def test_json_back_becomes_rectangles_relative_to_the_parent() -> None:
    diagram = diagram_of("Resources:\n  Vpc: {Type: AWS::EC2::VPC}\n  Q: {Type: AWS::SQS::Queue}\n")
    names = {node.label: f"n{index}" for index, node in enumerate(diagram.nodes)}
    slot_w, slot_h = layout.footprint(next(n for n in diagram.nodes if n.label == "Q"))
    data = {
        "bb": "0,0,400,300",
        "objects": [
            {"name": f"cluster_{names['Vpc']}", "bb": "10,20,210.5,120.25"},
            {
                "name": names["Q"],
                "pos": "300,100",
                "width": str(slot_w / 72),
                "height": str(slot_h / 72),
            },
        ],
    }
    rects = dot.rects_from_json(diagram, data)
    by_label = {n.label: rects[n.id] for n in diagram.nodes}
    assert by_label["Vpc"] == Rect(10 + layout.PAGE_MARGIN, 179 + layout.PAGE_MARGIN, 201, 101)
    assert by_label["Q"].w == slot_w
    assert by_label["Q"].x == 300 - slot_w // 2 + layout.PAGE_MARGIN


def test_a_box_that_dot_did_not_place_is_an_error_not_a_guess() -> None:
    with pytest.raises(dot.LayoutError, match="no box"):
        dot.rects_from_json(diagram_of(), {"bb": "0,0,10,10", "objects": []})


def test_without_dot_the_layout_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    assert graphviz.find_dot() is None
    with pytest.raises(graphviz.GraphvizMissingError, match="not found"):
        graphviz.graphviz_layout(diagram_of())


def test_a_program_that_fails_is_an_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = tmp_path / "dot"
    fake.write_text("#!/bin/sh\necho oops >&2\nexit 3\n")
    fake.chmod(0o755)
    monkeypatch.setattr(graphviz, "find_dot", lambda: str(fake))
    with pytest.raises(graphviz.GraphvizError, match="oops"):
        graphviz.graphviz_layout(diagram_of())


def test_output_that_is_not_json_is_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = tmp_path / "dot"
    fake.write_text("#!/bin/sh\necho not json\n")
    fake.chmod(0o755)
    monkeypatch.setattr(graphviz, "find_dot", lambda: str(fake))
    with pytest.raises(graphviz.GraphvizError, match="JSON"):
        graphviz.graphviz_layout(diagram_of())


needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz is not installed")


@needs_dot
def test_real_dot_places_every_box_inside_its_frame_with_no_overlap() -> None:
    diagram = diagram_of()
    drawing = drawfile.read(to_drawio(diagram, graphviz.graphviz_layout(diagram)).encode())
    assert drawfile.problems(drawing) == []
    assert drawfile.overlaps(drawing) == []


@needs_dot
def test_real_dot_gives_the_same_rectangles_twice() -> None:
    diagram = diagram_of()
    assert graphviz.graphviz_layout(diagram) == graphviz.graphviz_layout(diagram)


@needs_dot
def test_the_version_is_reported() -> None:
    assert "graphviz" in (graphviz.version() or "").lower()
