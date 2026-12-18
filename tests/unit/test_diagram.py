"""The diagram model: the IR turned into boxes, frames, arrows and a legend."""

from __future__ import annotations

import textwrap

from aws_diagram_generator.core.build import build_ir
from aws_diagram_generator.core.diagram import Diagram, Node, build_diagram, with_notes
from aws_diagram_generator.core.model import Options

NETWORK = """\
Resources:
  Vpc: {Type: AWS::EC2::VPC}
  SubnetA:
    Type: AWS::EC2::Subnet
    Properties: {VpcId: !Ref Vpc, AvailabilityZone: !Select [0, !GetAZs ""]}
  SubnetB:
    Type: AWS::EC2::Subnet
    Properties: {VpcId: !Ref Vpc, AvailabilityZone: !Select [1, !GetAZs ""]}
  Fn:
    Type: AWS::Lambda::Function
    Properties: {VpcConfig: {SubnetIds: [!Ref SubnetA]}, Role: !GetAtt Role.Arn}
  Role: {Type: AWS::IAM::Role}
  Queue: {Type: AWS::SQS::Queue}
  Outside: {Type: AWS::S3::Bucket, Properties: {Tags: [{Key: q, Value: !Ref Queue}]}}
  Mystery: {Type: AWS::Foo::Bar}
"""


def diagram_of(text: str, options: Options | None = None) -> Diagram:
    return build_diagram(build_ir(textwrap.dedent(text).encode(), options=options))


def node(diagram: Diagram, label: str) -> Node:
    return next(n for n in diagram.nodes if n.label == label)


def test_frames_and_resources_are_nodes_and_the_frame_chain_is_the_parent_chain() -> None:
    diagram = diagram_of(NETWORK)
    vpc, az0, subnet, fn = (node(diagram, name) for name in ("Vpc", "Az0", "SubnetA", "Fn"))
    assert (vpc.kind, az0.kind, subnet.kind, fn.kind) == ("frame",) * 3 + ("resource",)
    assert vpc.parent is None
    assert az0.parent == vpc.id
    assert subnet.parent == az0.id
    assert fn.parent == subnet.id
    assert node(diagram, "Queue").parent is None


def test_a_parent_always_comes_before_its_children() -> None:
    diagram = diagram_of(NETWORK)
    seen: set[str] = set()
    for item in diagram.nodes:
        assert item.parent is None or item.parent in seen
        seen.add(item.id)


def test_ids_are_unique_and_do_not_depend_on_order() -> None:
    diagram = diagram_of(NETWORK)
    ids = [n.id for n in diagram.nodes]
    assert len(ids) == len(set(ids))
    again = diagram_of(NETWORK.replace("  Queue:", "  Aqueue:").replace("Ref Queue", "Ref Aqueue"))
    assert node(again, "Aqueue").id != node(diagram, "Queue").id  # ids follow the logical ID


def test_folded_resources_are_not_nodes_and_are_in_the_legend() -> None:
    diagram = diagram_of(NETWORK)
    assert "Role" not in {n.label for n in diagram.nodes}
    legend = "\n".join(diagram.legend)
    assert "IAM plumbing" in legend
    assert "Role" in legend


def test_a_generic_box_says_it_is_not_checked_and_a_known_type_does_not() -> None:
    diagram = diagram_of(NETWORK)
    assert node(diagram, "Mystery").style == "generic"
    assert "no-icon" in node(diagram, "Mystery").notes
    assert node(diagram, "Queue").notes == ()
    assert node(diagram, "Queue").style != "generic"


def test_every_not_checked_code_is_in_the_legend() -> None:
    diagram = diagram_of(NETWORK)
    legend = "\n".join(diagram.legend)
    assert "no-icon" in legend
    assert "Mystery" in legend


def test_arrows_join_resource_nodes_and_none_touch_a_frame() -> None:
    diagram = diagram_of(NETWORK)
    ids = {n.id: n for n in diagram.nodes}
    pairs = {(ids[e.source].label, ids[e.target].label) for e in diagram.edges}
    assert pairs == {("Outside", "Queue")}
    assert all(
        ids[e.source].kind != "frame" and ids[e.target].kind != "frame" for e in diagram.edges
    )


def test_an_import_is_a_marker_with_a_dashed_arrow_from_each_user() -> None:
    diagram = diagram_of(
        """\
        Resources:
          A: {Type: AWS::SQS::Queue, Properties: {QueueName: !ImportValue shared-name}}
          B: {Type: AWS::SNS::Topic, Properties: {TopicName: !ImportValue shared-name}}
        """
    )
    marker = next(n for n in diagram.nodes if n.kind == "external")
    assert marker.label == "shared-name"
    assert marker.style == "external"
    users = {e.source for e in diagram.edges if e.target == marker.id}
    assert users == {node(diagram, "A").id, node(diagram, "B").id}
    assert all(e.external for e in diagram.edges if e.target == marker.id)


def test_a_conditional_resource_is_marked() -> None:
    diagram = diagram_of(
        """\
        Conditions: {IsProd: !Equals [a, b]}
        Resources:
          P: {Type: AWS::SQS::Queue, Condition: IsProd}
          Q: {Type: AWS::SQS::Queue}
        """
    )
    assert node(diagram, "P").conditional
    assert not node(diagram, "Q").conditional


def test_account_and_region_frames_wrap_everything_when_asked() -> None:
    diagram = diagram_of(NETWORK, Options(account="123456789012", region="eu-west-1"))
    account = node(diagram, "123456789012")
    region = node(diagram, "eu-west-1")
    assert account.kind == region.kind == "frame"
    assert account.parent is None
    assert region.parent == account.id
    assert node(diagram, "Vpc").parent == region.id
    assert node(diagram, "Queue").parent == region.id
    assert node(diagram, "Fn").parent == node(diagram, "SubnetA").id


def test_a_region_alone_is_the_outer_frame() -> None:
    diagram = diagram_of(NETWORK, Options(region="eu-west-1"))
    assert node(diagram, "eu-west-1").parent is None
    assert node(diagram, "Queue").parent == node(diagram, "eu-west-1").id


def test_without_options_nothing_is_wrapped() -> None:
    diagram = diagram_of(NETWORK)
    assert [n.label for n in diagram.nodes if n.kind == "frame" and n.parent is None] == ["Vpc"]


def test_the_legend_has_one_line_per_not_checked_code_and_a_key_for_faded_boxes() -> None:
    diagram = diagram_of(
        """\
        Conditions: {IsProd: !Equals [a, b]}
        Resources:
          P: {Type: AWS::Foo::Bar, Condition: IsProd}
        """
    )
    legend = "\n".join(diagram.legend)
    assert "not checked: no-icon (1): P" in legend
    assert "Faded box" in legend


def test_a_template_with_nothing_to_say_has_no_legend() -> None:
    diagram = diagram_of("Resources:\n  Q: {Type: AWS::SQS::Queue}\n")
    assert diagram.legend == ()


def test_a_frame_name_with_a_slash_cannot_collide_with_a_path() -> None:
    diagram = diagram_of(
        """\
        Resources:
          Vpc: {Type: AWS::EC2::VPC}
          S1: {Type: AWS::EC2::Subnet, Properties: {VpcId: !Ref Vpc, AvailabilityZone: a/b}}
          b: {Type: AWS::EC2::Subnet, Properties: {VpcId: !Ref Vpc, AvailabilityZone: a}}
        """
    )
    ids = [n.id for n in diagram.nodes]
    assert len(ids) == len(set(ids))


def test_children_come_back_frames_first_then_boxes_in_a_fixed_order() -> None:
    diagram = diagram_of(NETWORK)
    names = [n.label for n in diagram.children(None)]
    assert names[0] == "Vpc"
    assert names[1:] == sorted(names[1:], key=lambda n: (node(diagram, n).sort, n))


def test_a_note_from_drawing_joins_the_legend_in_the_same_form() -> None:
    diagram = diagram_of("Resources:\n  Q: {Type: AWS::SQS::Queue}\n")
    noted = with_notes(diagram, (("layout-engine", "Graphviz dot not found, drew a nested grid"),))
    assert noted.legend == (
        "not checked: layout-engine (1): Graphviz dot not found, drew a nested grid",
    )
    assert noted.nodes == diagram.nodes
