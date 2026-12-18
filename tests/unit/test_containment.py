"""Scoring containment against labels, and the checks on the frozen held-out files."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "evals") not in sys.path:
    sys.path.insert(0, str(ROOT / "evals"))

from harness import containment, frozen  # noqa: E402

from aws_diagram_generator.core.build import build_ir  # noqa: E402

TEMPLATE = """\
Resources:
  Vpc: {Type: AWS::EC2::VPC}
  S:
    Type: AWS::EC2::Subnet
    Properties: {VpcId: !Ref Vpc, AvailabilityZone: us-east-1a}
  Fn:
    Type: AWS::Lambda::Function
    Properties: {VpcConfig: {SubnetIds: [!Ref S]}}
  Queue: {Type: AWS::SQS::Queue}
  Role: {Type: AWS::IAM::Role}
"""

GOOD: dict[str, Any] = {
    "Vpc": {"type": "AWS::EC2::VPC", "container": []},
    "S": {"type": "AWS::EC2::Subnet", "container": ["Vpc", "us-east-1a"]},
    "Fn": {"type": "AWS::Lambda::Function", "container": ["Vpc", "us-east-1a", "S"]},
    "Queue": {"type": "AWS::SQS::Queue", "container": []},
    "Role": {"type": "AWS::IAM::Role", "folded": "IAM plumbing"},
}


def label(resources: dict[str, Any]) -> dict[str, Any]:
    return {"stack": "t", "split": "dev", "resources": resources}


def score(resources: dict[str, Any], text: str = TEMPLATE) -> containment.StackScore:
    return containment.score_stack(label(resources), build_ir(text.encode()))


def test_a_stack_that_matches_its_label_scores_all_correct() -> None:
    result = score(GOOD)
    assert (result.labelled, result.correct) == (4, 4)
    assert result.misplaced == result.missing == result.extra == result.folded_mismatch == []
    assert result.unaccounted == 0


def test_a_wrong_chain_is_misplaced_and_not_correct() -> None:
    wrong = {**GOOD, "Fn": {"type": "AWS::Lambda::Function", "container": ["Vpc"]}}
    result = score(wrong)
    assert (result.labelled, result.correct) == (4, 3)
    assert result.misplaced == ["Fn"]


def test_a_labelled_resource_the_tool_does_not_draw_is_missing() -> None:
    result = score({**GOOD, "Ghost": {"type": "AWS::SQS::Queue", "container": []}})
    assert result.missing == ["Ghost"]
    assert result.correct == 4
    assert result.labelled == 5


def test_a_labelled_drawn_resource_that_the_tool_folds_is_missing() -> None:
    result = score({**GOOD, "Role": {"type": "AWS::IAM::Role", "container": []}})
    assert result.missing == ["Role"]


def test_a_drawn_resource_with_no_label_is_extra() -> None:
    unlabelled = {k: v for k, v in GOOD.items() if k != "Queue"}
    result = score(unlabelled)
    assert result.extra == ["Queue"]
    assert result.labelled == 3


def test_a_labelled_folded_resource_that_is_drawn_is_a_folded_mismatch() -> None:
    result = score({**GOOD, "Queue": {"type": "AWS::SQS::Queue", "folded": "plumbing"}})
    assert result.folded_mismatch == ["Queue"]
    assert result.extra == []
    assert result.labelled == 3


def test_a_type_that_differs_from_the_label_is_reported_and_not_correct() -> None:
    result = score({**GOOD, "Queue": {"type": "AWS::SNS::Topic", "container": []}})
    assert result.type_mismatch == ["Queue"]
    assert result.correct == 3


def test_a_refused_template_scores_nothing_and_says_so() -> None:
    result = score(GOOD, "Resources: !!python/object/apply:os.getcwd []\n")
    assert result.refused
    assert result.correct == 0
    assert result.labelled == 4


def test_totals_add_up_and_the_share_is_correct_over_labelled() -> None:
    first = score(GOOD)
    second = score({**GOOD, "Fn": {"type": "AWS::Lambda::Function", "container": ["Vpc"]}})
    totals = containment.totals([first, second])
    assert (totals.labelled, totals.correct) == (8, 7)
    assert totals.share == pytest.approx(7 / 8)
    assert totals.misplaced == 1


def test_an_empty_set_has_a_zero_share_not_a_crash() -> None:
    assert containment.totals([]).share == 0.0


def test_the_dev_scorer_never_opens_a_heldout_stack(tmp_path: Path) -> None:
    (tmp_path / "fixtures" / "stacks").mkdir(parents=True)
    (tmp_path / "fixtures" / "stacks" / "a.yaml").write_text(TEMPLATE, encoding="utf-8")
    # no file exists for the held-out stack: opening it would be a failure
    labels = [
        {"stack": "a", "split": "dev", "resources": GOOD},
        {"stack": "b", "split": "heldout", "resources": GOOD},
    ]
    scores, problems = containment.score_dev(labels, tmp_path)
    assert problems == []
    assert [s.stack for s in scores] == ["a"]


def test_a_dev_label_without_its_stack_is_a_problem(tmp_path: Path) -> None:
    labels = [{"stack": "a", "split": "dev", "resources": GOOD}]
    scores, problems = containment.score_dev(labels, tmp_path)
    assert scores == []
    assert any("a" in message and "stack file" in message for message in problems)


def test_a_stack_name_that_climbs_out_of_the_folder_is_a_problem(tmp_path: Path) -> None:
    labels = [{"stack": "../x", "split": "dev", "resources": GOOD}]
    _, problems = containment.score_dev(labels, tmp_path)
    assert problems


# ---------------------------------------------------------------- frozen files


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_frozen(root: Path, files: dict[str, bytes]) -> Path:
    lines = []
    for name, data in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        lines.append(f"{digest(data)}  {name}")
    sums = root / "heldout.SHA256SUMS"
    sums.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return sums


def test_frozen_files_that_match_are_counted(tmp_path: Path) -> None:
    sums = write_frozen(tmp_path, {"labels/a.yaml": b"x", "fixtures/stacks/a.yaml": b"y"})
    names, problems = frozen.verify(sums, tmp_path)
    assert problems == []
    assert names == {"labels/a.yaml", "fixtures/stacks/a.yaml"}


def test_a_changed_frozen_file_is_a_problem(tmp_path: Path) -> None:
    sums = write_frozen(tmp_path, {"labels/a.yaml": b"x"})
    (tmp_path / "labels" / "a.yaml").write_bytes(b"changed")
    _, problems = frozen.verify(sums, tmp_path)
    assert any("labels/a.yaml" in message and "changed" in message for message in problems)


def test_a_missing_frozen_file_is_a_problem(tmp_path: Path) -> None:
    sums = write_frozen(tmp_path, {"labels/a.yaml": b"x"})
    (tmp_path / "labels" / "a.yaml").unlink()
    _, problems = frozen.verify(sums, tmp_path)
    assert any("labels/a.yaml" in message for message in problems)


@pytest.mark.parametrize("name", ["../outside.yaml", "/etc/hosts", "labels/../../x"])
def test_a_checksum_path_that_leaves_the_folder_is_a_problem(tmp_path: Path, name: str) -> None:
    sums = tmp_path / "heldout.SHA256SUMS"
    sums.write_text(f"{digest(b'x')}  {name}\n", encoding="utf-8")
    _, problems = frozen.verify(sums, tmp_path)
    assert problems


def test_a_malformed_checksum_line_is_a_problem(tmp_path: Path) -> None:
    sums = tmp_path / "heldout.SHA256SUMS"
    sums.write_text("not a checksum line\n", encoding="utf-8")
    _, problems = frozen.verify(sums, tmp_path)
    assert problems


def test_a_missing_checksum_file_is_a_problem(tmp_path: Path) -> None:
    names, problems = frozen.verify(tmp_path / "heldout.SHA256SUMS", tmp_path)
    assert names == set()
    assert problems


def test_every_heldout_label_and_stack_must_be_listed(tmp_path: Path) -> None:
    sums = write_frozen(tmp_path, {"labels/a.yaml": b"x"})
    names, _ = frozen.verify(sums, tmp_path)
    missing = frozen.unlisted(names, ["a", "b"])
    assert missing == ["fixtures/stacks/a.yaml", "fixtures/stacks/b.yaml", "labels/b.yaml"]
