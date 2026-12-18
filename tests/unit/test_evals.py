"""The eval files are part of the test suite.

faults.yaml is well-formed and two-sided, label files are checked for shape, and measure.py
runs the faults, scores the dev stacks and checks the frozen held-out files.
"""

from __future__ import annotations

import hashlib
import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load_measure() -> ModuleType:
    # `python evals/measure.py` has evals/ on the path; a test run has to add it.
    if str(ROOT / "evals") not in sys.path:
        sys.path.insert(0, str(ROOT / "evals"))
    spec = importlib.util.spec_from_file_location("measure", ROOT / "evals" / "measure.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["measure"] = module
    spec.loader.exec_module(module)
    return module


measure = _load_measure()

FAULT_ENTRY = """
must_catch:
  - id: a-catch
    pair: a
    input: fixtures/a.yaml
    expect: {drawn: [X]}
    reason: why
must_allow:
  - id: a-allow
    pair: a
    input: fixtures/b.yaml
    expect: {drawn: []}
    reason: why
"""


def test_declared_faults_are_two_sided_pairs() -> None:
    entries, problems = measure.load_faults(ROOT / "evals" / "faults.yaml")
    assert problems == []
    assert len(entries) == 20
    pairs: dict[str, set[str]] = {}
    for entry in entries:
        pairs.setdefault(entry["pair"], set()).add(entry["side"])
    assert len(pairs) == 10
    assert all(sides == {"must_catch", "must_allow"} for sides in pairs.values())


def test_every_declared_fault_has_a_reason_and_a_unique_id() -> None:
    entries, _ = measure.load_faults(ROOT / "evals" / "faults.yaml")
    ids = [entry["id"] for entry in entries]
    assert len(ids) == len(set(ids))
    assert all(len(entry["reason"]) > 20 for entry in entries)


def test_a_must_catch_without_a_partner_is_reported(tmp_path: Path) -> None:
    path = tmp_path / "faults.yaml"
    path.write_text(FAULT_ENTRY.split("must_allow:")[0] + "must_allow: []\n", encoding="utf-8")
    _, problems = measure.load_faults(path)
    assert any("pair a needs one must_catch and one must_allow" in p for p in problems)


def test_a_fault_with_a_missing_key_is_reported(tmp_path: Path) -> None:
    path = tmp_path / "faults.yaml"
    path.write_text(FAULT_ENTRY.replace("reason: why", "reason: ", 1), encoding="utf-8")
    _, problems = measure.load_faults(path)
    assert any("missing reason" in p for p in problems)


def test_a_duplicate_id_is_reported(tmp_path: Path) -> None:
    path = tmp_path / "faults.yaml"
    path.write_text(FAULT_ENTRY.replace("id: a-allow", "id: a-catch"), encoding="utf-8")
    _, problems = measure.load_faults(path)
    assert any("duplicate id a-catch" in p for p in problems)


def test_unreadable_faults_file_is_reported(tmp_path: Path) -> None:
    _, problems = measure.load_faults(tmp_path / "missing.yaml")
    assert problems
    (tmp_path / "bad.yaml").write_text("- just a list\n", encoding="utf-8")
    _, problems = measure.load_faults(tmp_path / "bad.yaml")
    assert any("expected a mapping" in p for p in problems)


GOOD_LABELS = """
stack: two-az
split: dev
resources:
  Vpc: {type: AWS::EC2::VPC, container: []}
  Fn: {type: AWS::Lambda::Function, container: [Vpc, Az0, SubnetA]}
  Role: {type: AWS::IAM::Role, folded: iam plumbing}
"""


def test_good_labels_are_counted(tmp_path: Path) -> None:
    labels = tmp_path / "labels"
    labels.mkdir()
    (labels / "two-az.yaml").write_text(GOOD_LABELS, encoding="utf-8")
    loaded, problems = measure.load_labels(labels)
    assert problems == []
    assert len(loaded) == 1


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (GOOD_LABELS.replace("split: dev", "split: test"), "split must be one of"),
        (GOOD_LABELS.replace("container: []", "container: x", 1), "container must be a list"),
        (GOOD_LABELS.replace("folded: iam plumbing", "folded: x, container: []"), "not both or"),
        (GOOD_LABELS.replace("folded: iam plumbing", "note: none"), "not both or neither"),
        (GOOD_LABELS.replace("type: AWS::IAM::Role, ", ""), "needs a `type`"),
        (GOOD_LABELS.replace("folded: iam plumbing", "folded: ''"), "folded needs a reason"),
        ("- nope\n", "expected `stack`, `split`"),
    ],
)
def test_bad_labels_are_reported(tmp_path: Path, text: str, message: str) -> None:
    labels = tmp_path / "labels"
    labels.mkdir()
    (labels / "bad.yaml").write_text(text, encoding="utf-8")
    loaded, problems = measure.load_labels(labels)
    assert loaded == []
    assert any(message in p for p in problems)


def test_no_labels_folder_means_no_labels_yet(tmp_path: Path) -> None:
    assert measure.load_labels(tmp_path / "labels") == ([], [])


def test_measure_reports_the_m1_state_of_the_real_evals() -> None:
    results, problems = measure.measure()
    assert problems == []
    assert measure.violations(results) == []
    assert results["faults_declared"] == 20
    assert results["fault_pairs"] == 10
    assert results["faults_run"] == 20
    assert results["faults_caught"] == 10
    assert results["faults_allowed"] == 10
    assert results["faults_failed"] == 0
    assert results["resources_unaccounted"] == 0
    assert results["stacks_labeled"] == results["dev_stacks"] + results["stacks_heldout"]
    assert results["stacks_heldout"] == 5
    assert results["heldout_files_frozen"] == 10
    assert "M1" in str(results["status"])


def make_evals(tmp_path: Path, heldout: bool = False) -> Path:
    """A small evals folder: one dev stack that matches its label and one passing fault."""
    evals = tmp_path
    (evals / "labels").mkdir()
    (evals / "labels" / "two-az.yaml").write_text(GOOD_LABELS, encoding="utf-8")
    (evals / "fixtures" / "stacks").mkdir(parents=True)
    (evals / "fixtures" / "stacks" / "two-az.yaml").write_text(STACK, encoding="utf-8")
    (evals / "fixtures" / "queue.yaml").write_text(QUEUE, encoding="utf-8")
    (evals / "fixtures" / "topic.yaml").write_text(TOPIC, encoding="utf-8")
    (evals / "faults.yaml").write_text(FAULT_ENTRY, encoding="utf-8")
    if heldout:
        (evals / "labels" / "later.yaml").write_text(
            GOOD_LABELS.replace("two-az", "later").replace("split: dev", "split: heldout"),
            encoding="utf-8",
        )
        # not a template at all: the held-out stack must never be parsed
        (evals / "fixtures" / "stacks" / "later.yaml").write_text("{", encoding="utf-8")
        lines = [
            f"{hashlib.sha256((evals / name).read_bytes()).hexdigest()}  {name}"
            for name in ("labels/later.yaml", "fixtures/stacks/later.yaml")
        ]
        (evals / "heldout.SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return evals


STACK = """
Resources:
  Vpc: {Type: AWS::EC2::VPC}
  SubnetA:
    Type: AWS::EC2::Subnet
    Properties: {VpcId: !Ref Vpc, AvailabilityZone: !Select [0, !GetAZs ""]}
  Fn:
    Type: AWS::Lambda::Function
    Properties: {VpcConfig: {SubnetIds: [!Ref SubnetA]}}
  Role: {Type: AWS::IAM::Role}
"""
QUEUE = "Resources:\n  X: {Type: AWS::SQS::Queue}\n"
TOPIC = "Resources:\n  Y: {Type: AWS::SNS::Topic}\n"


def test_measure_scores_a_dev_stack_and_runs_the_faults(tmp_path: Path) -> None:
    evals = make_evals(tmp_path)
    (evals / "faults.yaml").write_text(
        FAULT_ENTRY.replace("fixtures/a.yaml", "fixtures/queue.yaml").replace(
            "fixtures/b.yaml", "fixtures/topic.yaml"
        ),
        encoding="utf-8",
    )
    results, problems = measure.measure(evals)
    assert problems == []
    assert results["faults_run"] == 2
    assert results["dev_containment_share"] == 1.0
    assert results["dev_labelled_drawn"] == 2
    assert results["dev_extra"] == 1  # SubnetA is in the template and not in the label
    assert results["resources_folded_labeled"] == 1
    assert results["stacks_labeled"] == 1
    assert results["resources_drawn_labeled"] == 2


def test_a_fault_that_is_missed_fails_the_run(tmp_path: Path) -> None:
    evals = make_evals(tmp_path)
    (evals / "faults.yaml").write_text(
        FAULT_ENTRY.replace("fixtures/a.yaml", "fixtures/topic.yaml").replace(
            "fixtures/b.yaml", "fixtures/topic.yaml"
        ),
        encoding="utf-8",
    )
    results, problems = measure.measure(evals)
    assert any(p.startswith("a-catch:") for p in problems)
    assert results["faults_failed"] == 1
    assert measure.violations(results)


def test_a_fault_with_a_missing_fixture_fails_the_run(tmp_path: Path) -> None:
    evals = make_evals(tmp_path)
    results, problems = measure.measure(evals)  # FAULT_ENTRY points at fixtures that do not exist
    assert results["faults_with_fixture"] == 0
    assert results["faults_run"] == 0
    assert any("2 faults are declared but 0 ran" in p for p in problems)


def test_a_dev_label_without_a_stack_file_fails_the_run(tmp_path: Path) -> None:
    evals = make_evals(tmp_path)
    (evals / "fixtures" / "stacks" / "two-az.yaml").unlink()
    _, problems = measure.measure(evals)
    assert any("no stack file" in p for p in problems)


def test_a_misplaced_resource_lowers_the_share(tmp_path: Path) -> None:
    evals = make_evals(tmp_path)
    label = evals / "labels" / "two-az.yaml"
    label.write_text(label.read_text().replace("[Vpc, Az0, SubnetA]", "[Vpc]"), encoding="utf-8")
    results, _ = measure.measure(evals)
    assert results["dev_misplaced"] == 1
    assert results["dev_containment_share"] == pytest.approx(0.5)
    assert any("dev_containment_share" in v for v in measure.violations(results))


def test_label_stack_name_must_match_the_file_name(tmp_path: Path) -> None:
    labels = tmp_path / "labels"
    labels.mkdir()
    (labels / "other.yaml").write_text(GOOD_LABELS, encoding="utf-8")
    _, problems = measure.load_labels(labels)
    assert any("`stack` must be the file name" in p for p in problems)


def test_heldout_files_are_checked_for_change_and_never_parsed(tmp_path: Path) -> None:
    evals = make_evals(tmp_path, heldout=True)
    results, problems = measure.measure(evals)
    assert [p for p in problems if "later" in p] == []
    assert results["stacks_heldout"] == 1
    assert results["heldout_files_frozen"] == 2
    assert results["dev_stacks"] == 1  # the held-out stack is not scored

    stack = evals / "fixtures" / "stacks" / "later.yaml"
    stack.write_text("Resources: {}\n", encoding="utf-8")
    _, problems = measure.measure(evals)
    assert any("later.yaml: changed since it was frozen" in p for p in problems)


def test_a_heldout_file_that_is_not_in_the_checksums_fails_the_run(tmp_path: Path) -> None:
    evals = make_evals(tmp_path, heldout=True)
    sums = evals / "heldout.SHA256SUMS"
    sums.write_text(sums.read_text().splitlines()[0] + "\n", encoding="utf-8")
    _, problems = measure.measure(evals)
    assert any("not covered by heldout.SHA256SUMS" in p for p in problems)


def test_heldout_labels_without_a_checksum_file_fail_the_run(tmp_path: Path) -> None:
    evals = make_evals(tmp_path, heldout=True)
    (evals / "heldout.SHA256SUMS").unlink()
    _, problems = measure.measure(evals)
    assert problems


def test_an_unaccounted_resource_is_above_its_ceiling() -> None:
    assert measure.violations(
        {
            "dev_containment_share": 1.0,
            "dev_stacks_refused": 0,
            "faults_failed": 0,
            "resources_unaccounted": 1,
        }
    )


def test_a_floor_that_is_not_met_is_a_violation() -> None:
    original = dict(measure.FLOORS)
    try:
        measure.FLOORS.clear()
        measure.FLOORS["containment_share"] = 0.9
        zeros = dict.fromkeys(measure.CEILINGS, 0)
        assert measure.violations({"containment_share": 0.5, **zeros})
        assert measure.violations(zeros)
        assert not measure.violations({"containment_share": 0.95, **zeros})
    finally:
        measure.FLOORS.clear()
        measure.FLOORS.update(original)
