"""The independent scorer: one file and one label in, the same numbers for every contender."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "evals"))

from harness import score  # noqa: E402

LABEL: dict[str, Any] = {
    "stack": "t",
    "split": "dev",
    "resources": {
        "Vpc": {"type": "AWS::EC2::VPC", "container": []},
        "SubnetA": {"type": "AWS::EC2::Subnet", "container": ["Vpc", "Az0"]},
        "Fn": {"type": "AWS::Lambda::Function", "container": ["Vpc", "Az0", "SubnetA"]},
        "Bucket": {"type": "AWS::S3::Bucket", "container": []},
        "Role": {"type": "AWS::IAM::Role", "folded": "IAM plumbing"},
    },
}


def mxfile(*cells: str) -> bytes:
    body = "".join(cells)
    return (
        '<mxfile><diagram id="d" name="p"><mxGraphModel><root>'
        '<mxCell id="0"/><mxCell id="1" parent="0"/>'
        f"{body}</root></mxGraphModel></diagram></mxfile>"
    ).encode()


def box(
    cid: str,
    label: str,
    x: int,
    y: int,
    w: int = 40,
    h: int = 40,
    style: str = "rounded=1;",
    parent: str = "1",
) -> str:
    return (
        f'<mxCell id="{cid}" value="{label}" style="{style}" vertex="1" parent="{parent}">'
        f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>'
    )


def arrow(cid: str, source: str, target: str) -> str:
    return (
        f'<mxCell id="{cid}" style="endArrow=classic;" edge="1" parent="1" '
        f'source="{source}" target="{target}"><mxGeometry relative="1" as="geometry"/></mxCell>'
    )


def good_file() -> bytes:
    return mxfile(
        box("v", "Vpc", 0, 0, 400, 300),
        box("a", "Az0", 10, 30, 300, 240),
        box("s", "SubnetA", 20, 60, 200, 160),
        box("f", "Fn", 40, 100),
        box("b", "Bucket", 450, 100),
    )


def test_a_file_that_matches_its_label_is_all_correct() -> None:
    result = score.score_file(good_file(), LABEL)
    assert result.readable
    assert (result.labelled, result.correct, result.correct_no_az) == (4, 4, 4)
    assert (result.missing, result.misplaced, result.invented) == ([], [], [])
    assert result.frames == 3
    assert (result.overlaps, result.crossings) == (0, 0)


def test_a_resource_with_no_box_is_missing() -> None:
    data = mxfile(box("v", "Vpc", 0, 0, 400, 300), box("b", "Bucket", 450, 100))
    result = score.score_file(data, LABEL)
    assert result.missing == ["Fn", "SubnetA"]
    assert result.correct == 2


def test_a_resource_in_the_wrong_frame_is_misplaced() -> None:
    data = mxfile(
        box("v", "Vpc", 0, 0, 400, 300),
        box("a", "Az0", 10, 30, 300, 240),
        box("s", "SubnetA", 20, 60, 200, 160),
        box("f", "Fn", 330, 100),
        box("b", "Bucket", 450, 100),
    )
    result = score.score_file(data, LABEL)
    assert result.misplaced == ["Fn"]
    assert result.correct == 3


def test_the_chain_comes_from_where_the_box_is_not_from_its_parent_in_the_file() -> None:
    """A model may draw every box under the page. The picture is what counts."""
    flat = score.score_file(good_file(), LABEL)
    nested = score.score_file(
        mxfile(
            box("v", "Vpc", 0, 0, 400, 300),
            box("a", "Az0", 10, 30, 300, 240, parent="v"),
            box("s", "SubnetA", 10, 30, 200, 160, parent="a"),
            box("f", "Fn", 20, 40, parent="s"),
            box("b", "Bucket", 450, 100),
        ),
        LABEL,
    )
    assert flat.correct == nested.correct == 4


def test_a_box_that_matches_no_resource_is_invented() -> None:
    data = good_file().replace(b"</root>", box("x", "Mystery", 600, 10).encode() + b"</root>")
    result = score.score_file(data, LABEL)
    assert result.invented == ["Mystery"]


def test_a_second_box_with_the_same_label_is_a_duplicate_not_invented() -> None:
    data = good_file().replace(b"</root>", box("x", "Bucket", 600, 10).encode() + b"</root>")
    result = score.score_file(data, LABEL)
    assert result.duplicates == 1
    assert result.invented == []


def test_a_folded_resource_that_is_drawn_is_reported_but_not_invented() -> None:
    data = good_file().replace(b"</root>", box("x", "Role", 600, 10).encode() + b"</root>")
    result = score.score_file(data, LABEL)
    assert result.folded_drawn == ["Role"]
    assert result.invented == []


def test_labels_with_markup_and_line_breaks_are_matched_by_a_whole_line() -> None:
    data = mxfile(
        box("v", "Vpc", 0, 0, 400, 300),
        box("a", "Az0", 10, 30, 300, 240),
        box("s", "SubnetA", 20, 60, 200, 160),
        box("f", "&lt;b&gt;Fn&lt;/b&gt;&lt;br&gt;AWS::Lambda::Function", 40, 100, style="html=1;"),
        box("b", "Bucket&#xa;AWS::S3::Bucket", 450, 100),
    )
    result = score.score_file(data, LABEL)
    assert result.missing == []
    assert result.misplaced == []
    assert result.invented == []
    assert result.correct == 4


def test_a_label_must_match_a_whole_line_not_a_part_of_one() -> None:
    data = mxfile(box("b", "My Bucket", 450, 100))
    result = score.score_file(data, LABEL)
    assert "Bucket" in result.missing
    assert result.invented == ["My Bucket"]


def test_a_missing_az_frame_fails_the_full_chain_but_not_the_one_without_az() -> None:
    data = mxfile(
        box("v", "Vpc", 0, 0, 400, 300),
        box("s", "SubnetA", 20, 60, 200, 160),
        box("f", "Fn", 40, 100),
        box("b", "Bucket", 450, 100),
    )
    result = score.score_file(data, LABEL)
    assert result.correct == 2  # Vpc and Bucket
    assert result.correct_no_az == 4
    assert sorted(result.misplaced) == ["Fn", "SubnetA"]


def test_ellipses_and_the_legend_are_not_invented() -> None:
    data = good_file().replace(
        b"</root>",
        (
            box("e", "some-export", 600, 10, style="ellipse;dashed=1;")
            + box("legend", "Folded: 1", 0, 400, 200, 50)
        ).encode()
        + b"</root>",
    )
    result = score.score_file(data, LABEL)
    assert result.invented == []
    assert result.markers == 1


def test_overlaps_and_crossings_use_the_shared_method() -> None:
    data = mxfile(
        box("a", "Bucket", 0, 0),
        box("b", "Fn", 20, 20),
        box("c", "Vpc", 200, 0),
        box("d", "SubnetA", 200, 200),
        box("e", "Az0", 0, 200),
        box("g", "Role", 200, 100),
        arrow("x", "a", "d"),
        arrow("y", "c", "e"),
    )
    result = score.score_file(data, LABEL)
    assert result.overlaps >= 1
    assert result.crossings == 1


def test_a_file_that_cannot_be_read_scores_nothing_and_says_why() -> None:
    bad = b'<!DOCTYPE x [<!ENTITY e "boom">]><mxfile/>'
    result = score.score_file(bad, LABEL)
    assert not result.readable
    assert "DOCTYPE" in result.reason
    assert result.labelled == 4
    assert result.correct == 0
    assert sorted(result.missing) == ["Bucket", "Fn", "SubnetA", "Vpc"]


def test_no_file_at_all_is_unreadable_too() -> None:
    result = score.score_file(None, LABEL, reason="the reply held no file")
    assert not result.readable
    assert result.reason == "the reply held no file"
    assert result.correct == 0


def test_the_totals_add_up_and_report_the_share() -> None:
    first = score.score_file(good_file(), LABEL)
    second = score.score_file(None, LABEL, reason="none")
    totals = score.totals([first, second])
    assert totals["stacks"] == 2
    assert totals["unreadable"] == 1
    assert totals["labelled"] == 8
    assert totals["correct"] == 4
    assert totals["containment"] == 0.5
    assert totals["frames"] == 3


def test_containment_is_not_scored_for_a_contender_that_draws_no_frames() -> None:
    flat = mxfile(box("f", "Fn", 40, 100), box("b", "Bucket", 450, 100))
    totals = score.totals([score.score_file(flat, LABEL)])
    assert totals["frames"] == 0
    assert totals["containment"] is None
    assert totals["containment_no_az"] is None


def test_icons_named_like_frames_that_hold_nothing_do_not_make_containment_scored() -> None:
    """cfn-diagram draws the VPC and the subnets as 50 by 50 icons beside everything else."""
    flat = mxfile(
        box("v", "Vpc", 0, 0, 50, 50),
        box("a", "Az0", 100, 0, 50, 50),
        box("s", "SubnetA", 200, 0, 50, 50),
        box("f", "Fn", 300, 0),
        box("b", "Bucket", 400, 0),
    )
    result = score.score_file(flat, LABEL)
    assert result.frames == 3  # three boxes carry a frame name
    assert result.holding == 0  # and none holds another box
    totals = score.totals([result])
    assert totals["containment"] is None
    assert totals["containment_no_az"] is None
    assert totals["correct"] == 2  # the VPC and the bucket need no frame; still reported


def test_arrows_between_two_drawn_boxes_are_counted_so_crossings_have_a_denominator() -> None:
    data = mxfile(
        box("f", "Fn", 40, 100),
        box("b", "Bucket", 450, 100),
        arrow("e1", "f", "b"),
        arrow("e2", "b", "f"),
        arrow("e3", "f", "missing"),
    )
    result = score.score_file(data, LABEL)
    assert result.arrows == 2  # the third arrow ends nowhere
    assert score.totals([result])["arrows"] == 2


def test_a_frame_that_holds_a_box_counts_as_drawn() -> None:
    result = score.score_file(good_file(), LABEL)
    assert result.holding == 3
    assert score.totals([result])["containment"] == 1.0


def test_containment_is_scored_with_no_frames_when_the_labels_need_none() -> None:
    plain = {
        "stack": "p",
        "split": "dev",
        "resources": {"Bucket": {"type": "AWS::S3::Bucket", "container": []}},
    }
    totals = score.totals([score.score_file(mxfile(box("b", "Bucket", 0, 0)), plain)])
    assert totals["containment"] == 1.0


def test_the_scorer_gives_the_same_answer_for_the_same_file_whatever_the_order_of_boxes() -> None:
    forward = good_file()
    cells = [
        box("b", "Bucket", 450, 100),
        box("f", "Fn", 40, 100),
        box("s", "SubnetA", 20, 60, 200, 160),
        box("a", "Az0", 10, 30, 300, 240),
        box("v", "Vpc", 0, 0, 400, 300),
    ]
    backward = mxfile(*cells)
    one, two = score.score_file(forward, LABEL), score.score_file(backward, LABEL)
    assert (one.correct, one.misplaced, one.missing) == (two.correct, two.misplaced, two.missing)


def test_a_box_drawn_on_top_of_a_resource_is_an_overlap_though_it_lies_inside_it() -> None:
    """Only a container can hold a box without overlapping it. A resource is not one."""
    data = mxfile(box("a", "Bucket", 0, 0, 100, 100), box("b", "Fn", 20, 20, 30, 30))
    assert score.score_file(data, LABEL).overlaps == 1


def test_a_box_half_over_a_frame_is_an_overlap_but_one_inside_it_is_not() -> None:
    frame = box("v", "Vpc", 0, 0, 200, 200)
    inside = score.score_file(mxfile(frame, box("b", "Bucket", 20, 20)), LABEL)
    straddling = score.score_file(mxfile(frame, box("b", "Bucket", 180, 20)), LABEL)
    assert inside.overlaps == 0
    assert straddling.overlaps == 1
