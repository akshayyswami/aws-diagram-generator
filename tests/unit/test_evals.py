"""The eval files are part of the test suite.

M0: faults.yaml is well-formed and two-sided, label files are checked for shape, and measure.py
says plainly that nothing is measured yet.
"""

from __future__ import annotations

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


def test_measure_reports_that_nothing_is_measured_yet() -> None:
    results, problems = measure.measure()
    assert problems == []
    assert results["faults_declared"] == 20
    assert results["fault_pairs"] == 10
    assert results["faults_run"] == 0
    assert results["stacks_labeled"] == 0
    assert "No parser or layout yet" in str(results["status"])


def test_measure_counts_labels_and_fixtures(tmp_path: Path) -> None:
    evals = tmp_path
    (evals / "labels").mkdir()
    (evals / "labels" / "two-az.yaml").write_text(GOOD_LABELS, encoding="utf-8")
    (evals / "fixtures").mkdir()
    (evals / "fixtures" / "a.yaml").write_text("x: 1\n", encoding="utf-8")
    (evals / "faults.yaml").write_text(FAULT_ENTRY, encoding="utf-8")
    results, problems = measure.measure(evals)
    assert problems == []
    assert results["stacks_labeled"] == 1
    assert results["resources_drawn_labeled"] == 2
    assert results["resources_folded_labeled"] == 1
    assert results["faults_with_fixture"] == 1


def test_a_floor_that_is_not_met_is_a_violation() -> None:
    original = dict(measure.FLOORS)
    try:
        measure.FLOORS["containment_share"] = 0.9
        assert measure.violations({"containment_share": 0.5})
        assert measure.violations({})
        assert not measure.violations({"containment_share": 0.95})
    finally:
        measure.FLOORS.clear()
        measure.FLOORS.update(original)
