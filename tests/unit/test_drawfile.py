"""Reading a .drawio file back: refusal of tricks, a structural check, and the measures."""

from __future__ import annotations

import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "evals") not in sys.path:
    sys.path.insert(0, str(ROOT / "evals"))

from harness import drawfile  # noqa: E402

from aws_diagram_generator.core import layout  # noqa: E402
from aws_diagram_generator.core.build import build_ir  # noqa: E402
from aws_diagram_generator.core.diagram import build_diagram  # noqa: E402
from aws_diagram_generator.core.drawio import to_drawio  # noqa: E402


def file_of(*cells: str, extra_root: str = "") -> bytes:
    body = "".join(cells)
    return (
        '<mxfile><diagram id="d" name="p"><mxGraphModel><root>'
        '<mxCell id="0"/><mxCell id="1" parent="0"/>'
        f"{body}{extra_root}</root></mxGraphModel></diagram></mxfile>"
    ).encode()


def box(
    cid: str, x: int, y: int, w: int = 60, h: int = 60, parent: str = "1", label: str = ""
) -> str:
    return (
        f'<mxCell id="{cid}" value="{label or cid}" style="rounded=1;" vertex="1" '
        f'parent="{parent}">'
        f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>'
    )


def frame(cid: str, x: int, y: int, w: int, h: int, parent: str = "1") -> str:
    return (
        f'<mxCell id="{cid}" value="{cid}" style="container=1;" vertex="1" parent="{parent}">'
        f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>'
    )


def arrow(cid: str, source: str, target: str) -> str:
    return (
        f'<mxCell id="{cid}" value="" style="endArrow=classic;" edge="1" parent="1" '
        f'source="{source}" target="{target}"><mxGeometry relative="1" as="geometry"/></mxCell>'
    )


def read(*cells: str) -> drawfile.Drawing:
    return drawfile.read(file_of(*cells))


# --- refusal -----------------------------------------------------------------------------------


def test_a_doctype_is_refused_before_any_entity_is_read() -> None:
    evil = b'<?xml version="1.0"?><!DOCTYPE mxfile [<!ENTITY a "aaaa">]><mxfile>&a;</mxfile>'
    with pytest.raises(drawfile.RefusedError, match="DOCTYPE"):
        drawfile.read(evil)


def test_an_external_entity_is_refused() -> None:
    evil = b'<!DOCTYPE mxfile [<!ENTITY x SYSTEM "file:///etc/passwd">]><mxfile>&x;</mxfile>'
    with pytest.raises(drawfile.RefusedError, match="DOCTYPE"):
        drawfile.read(evil)


def test_a_doctype_in_utf16_is_refused_too() -> None:
    evil = '<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE mxfile><mxfile/>'.encode("utf-16")
    with pytest.raises(drawfile.RefusedError):
        drawfile.read(evil)


@pytest.mark.parametrize(
    ("data", "why"),
    [
        (b"", "not well formed"),
        (b"<mxfile>", "not well formed"),
        (b"<svg/>", "mxfile"),
        (b'<mxfile><diagram id="d">eJzLSM3JyQcABiwCFQ==</diagram></mxfile>', "compressed"),
        (b"<mxfile/>", "one diagram"),
        (b"<mxfile><diagram/><diagram/></mxfile>", "one diagram"),
    ],
)
def test_other_files_that_are_not_ours_are_refused(data: bytes, why: str) -> None:
    with pytest.raises(drawfile.RefusedError, match=why):
        drawfile.read(data)


def test_a_file_that_is_too_large_or_too_deep_is_refused() -> None:
    with pytest.raises(drawfile.RefusedError, match="too large"):
        drawfile.read(b"<mxfile>" + b" " * (drawfile.MAX_BYTES + 1) + b"</mxfile>")
    deep = b"<mxfile>" + b"<a>" * 100 + b"</a>" * 100 + b"</mxfile>"
    with pytest.raises(drawfile.RefusedError, match="too deep"):
        drawfile.read(deep)


def test_a_number_that_is_not_plain_is_refused() -> None:
    bad = (
        '<mxCell id="2" value="x" style="" vertex="1" parent="1">'
        '<mxGeometry x="1e999999" y="0" width="10" height="10" as="geometry"/></mxCell>'
    )
    with pytest.raises(drawfile.RefusedError, match="number"):
        read(bad)


def test_a_long_plain_decimal_such_as_cfn_diagram_writes_is_read() -> None:
    """cfn-diagram writes y="121.2890625", seven decimals. Refusing it scored a file as empty."""
    ok = (
        '<mxCell id="2" value="x" style="" vertex="1" parent="1">'
        '<mxGeometry x="0" y="121.2890625" width="50" height="50" as="geometry"/></mxCell>'
    )
    assert read(ok) is not None


def test_decimals_stay_bounded_and_no_exponent_or_sign_trick_gets_in() -> None:
    for number in ("1." + "1" * 40, "1e5", "+5", "NaN", "0x10", "1,5"):
        bad = (
            '<mxCell id="2" value="x" style="" vertex="1" parent="1">'
            f'<mxGeometry x="{number}" y="0" width="10" height="10" as="geometry"/></mxCell>'
        )
        with pytest.raises(drawfile.RefusedError, match="number"):
            read(bad)


# --- structure ---------------------------------------------------------------------------------


def test_the_writers_own_output_has_no_problems() -> None:
    text = textwrap.dedent(
        """\
        Resources:
          Vpc: {Type: AWS::EC2::VPC}
          S: {Type: AWS::EC2::Subnet, Properties: {VpcId: !Ref Vpc, AvailabilityZone: a}}
          Fn: {Type: AWS::Lambda::Function, Properties: {VpcConfig: {SubnetIds: [!Ref S]}}}
          Q: {Type: AWS::SQS::Queue, Properties: {RedrivePolicy: !Ref Fn}}
          Role: {Type: AWS::IAM::Role}
        """
    )
    diagram = build_diagram(build_ir(text.encode()))
    drawing = drawfile.read(to_drawio(diagram, layout.grid_layout(diagram)).encode())
    assert drawfile.problems(drawing) == []


def test_each_structural_fault_is_named() -> None:
    cases = {
        "duplicate-id": [box("2", 0, 0), box("2", 100, 0)],
        "missing-parent": [box("2", 0, 0, parent="nope")],
        "parent-cycle": [box("2", 0, 0, parent="3"), box("3", 0, 0, parent="2")],
        "edge-end-missing": [box("2", 0, 0), arrow("9", "2", "nope")],
        "edge-end-not-a-box": [box("2", 0, 0), arrow("9", "2", "1")],
        "empty-box": [box("2", 0, 0, w=0)],
        "html-label": [
            '<mxCell id="2" value="x" style="html=1;" vertex="1" parent="1">'
            '<mxGeometry x="0" y="0" width="9" height="9" as="geometry"/></mxCell>'
        ],
        "child-outside-parent": [frame("2", 0, 0, 100, 100), box("3", 90, 90, parent="2")],
        "no-geometry": ['<mxCell id="2" value="x" style="" vertex="1" parent="1"/>'],
    }
    for expected, cells in cases.items():
        found = drawfile.problems(read(*cells))
        assert any(line.startswith(expected) for line in found), (expected, found)


def test_the_two_root_cells_are_required() -> None:
    drawing = drawfile.read(
        b"<mxfile><diagram><mxGraphModel><root><mxCell id='5'/></root></mxGraphModel>"
        b"</diagram></mxfile>"
    )
    assert any(p.startswith("root-cells") for p in drawfile.problems(drawing))


# --- the measures ------------------------------------------------------------------------------


def test_two_boxes_that_overlap_are_one_overlap() -> None:
    assert drawfile.overlaps(read(box("2", 0, 0), box("3", 30, 30))) == [("2", "3")]


def test_boxes_that_only_touch_or_sit_apart_do_not_overlap() -> None:
    assert drawfile.overlaps(read(box("2", 0, 0), box("3", 60, 0), box("4", 0, 200))) == []


def test_a_child_inside_its_frame_is_nested_not_an_overlap() -> None:
    drawing = read(frame("2", 0, 0, 200, 200), box("3", 20, 20, parent="2"))
    assert drawfile.overlaps(drawing) == []


def test_a_box_drawn_over_a_frame_it_is_not_in_is_an_overlap() -> None:
    drawing = read(frame("2", 0, 0, 200, 200), box("3", 20, 20))
    assert drawfile.overlaps(drawing) == [("2", "3")]


def test_two_frames_that_overlap_are_one_overlap_when_their_children_stay_clear() -> None:
    drawing = read(
        frame("2", 0, 0, 100, 100),
        frame("3", 80, 0, 100, 100),
        box("4", 10, 10, parent="2"),
        box("5", 30, 10, parent="3"),
    )
    assert drawfile.overlaps(drawing) == [("2", "3")]


def test_child_coordinates_are_relative_to_the_parent() -> None:
    drawing = read(
        frame("2", 100, 100, 200, 200),
        box("3", 10, 10, parent="2"),
        box("4", 100, 100),
    )
    # 3 sits at 110,110 on the page, so it is clear of 4 at 100,100 only if it is not absolute.
    assert ("3", "4") in drawfile.overlaps(drawing)


def test_arrows_that_cross_are_one_crossing() -> None:
    drawing = read(
        box("2", 0, 0),
        box("3", 300, 300),
        box("4", 300, 0),
        box("5", 0, 300),
        arrow("a", "2", "3"),
        arrow("b", "4", "5"),
    )
    assert drawfile.crossings(drawing) == [("a", "b")]


def test_parallel_arrows_and_arrows_that_share_a_box_do_not_cross() -> None:
    drawing = read(
        box("2", 0, 0),
        box("3", 300, 0),
        box("4", 0, 200),
        box("5", 300, 200),
        arrow("a", "2", "3"),
        arrow("b", "4", "5"),
        arrow("c", "2", "5"),
        arrow("d", "2", "4"),
    )
    assert drawfile.crossings(drawing) == []


def test_arrows_in_opposite_directions_on_one_line_are_not_a_crossing() -> None:
    drawing = read(box("2", 0, 0), box("3", 300, 0), arrow("a", "2", "3"), arrow("b", "3", "2"))
    assert drawfile.crossings(drawing) == []


def test_an_arrow_is_measured_between_box_borders_not_centres() -> None:
    # The centre lines of a and b cross at x=390, but arrow a only starts at the right border of
    # the wide box 2 (x=400), so the arrows as drawn do not cross.
    drawing = read(
        box("2", 0, 0, w=400, h=20),
        box("3", 500, 0, w=20, h=20),
        box("4", 380, 100, w=20, h=20),
        box("5", 380, -100, w=20, h=20),
        arrow("a", "2", "3"),
        arrow("b", "4", "5"),
    )
    assert drawfile.crossings(drawing) == []


def test_the_legend_is_a_box_for_overlaps_but_not_a_resource() -> None:
    legend = (
        '<mxCell id="legend" value="Folded" style="rounded=0;" vertex="1" parent="1">'
        '<mxGeometry x="0" y="0" width="100" height="50" as="geometry"/></mxCell>'
    )
    drawing = read(box("2", 10, 10), legend)
    assert drawfile.overlaps(drawing) == [("2", "legend")]
    assert "legend" not in drawfile.resources(drawing)


def test_chains_are_the_labels_of_the_frames_around_a_resource() -> None:
    drawing = read(
        frame("2", 0, 0, 400, 400),
        frame("3", 20, 20, 300, 300, parent="2"),
        box("4", 20, 20, parent="3", label="Fn"),
        box("5", 600, 600, label="Q"),
    )
    assert drawfile.resources(drawing) == {"4": ("2", "3"), "5": ()}
    assert drawfile.labels(drawing)["4"] == "Fn"


def test_overlaps_with_containers_treat_a_box_wholly_inside_a_container_as_nested() -> None:
    cells = (
        '<mxCell id="a" value="A" style="" vertex="1" parent="1">'
        '<mxGeometry x="0" y="0" width="100" height="100" as="geometry"/></mxCell>'
        '<mxCell id="b" value="B" style="" vertex="1" parent="1">'
        '<mxGeometry x="10" y="10" width="20" height="20" as="geometry"/></mxCell>'
    )
    data = (
        '<mxfile><diagram><mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/>'
        f"{cells}</root></mxGraphModel></diagram></mxfile>"
    ).encode()
    drawing = drawfile.read(data)
    assert drawfile.overlaps(drawing) == [("a", "b")]
    assert drawfile.overlaps(drawing, frozenset({"a"})) == []
    assert drawfile.overlaps(drawing, frozenset({"b"})) == [("a", "b")]
