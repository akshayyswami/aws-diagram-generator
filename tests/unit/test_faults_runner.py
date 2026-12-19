"""The fault runner: how each key of `expect` is read, and that a miss is reported by id."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "evals") not in sys.path:
    sys.path.insert(0, str(ROOT / "evals"))

from harness import faults  # noqa: E402

QUEUE = "Resources:\n  Q: {Type: AWS::SQS::Queue}\n"
TWO = "Resources:\n  Q: {Type: AWS::SQS::Queue}\n  T: {Type: AWS::SNS::Topic}\n"
BAD = "Resources: !!python/object/apply:os.getcwd []\n"


def fault(inputs: str, expect: dict[str, Any], side: str = "must_catch") -> dict[str, Any]:
    return {
        "id": "f",
        "pair": "p",
        "input": inputs,
        "expect": expect,
        "reason": "because",
        "side": side,
    }


def run(tmp_path: Path, text: str, expect: dict[str, Any]) -> list[str]:
    (tmp_path / "t.yaml").write_text(text, encoding="utf-8")
    return faults.run_fault(fault("t.yaml", expect), tmp_path)


def test_a_fault_that_is_met_has_no_failures(tmp_path: Path) -> None:
    assert run(tmp_path, QUEUE, {"drawn": ["Q"], "generic": [], "not_checked": []}) == []


def test_a_missing_fixture_is_a_failure(tmp_path: Path) -> None:
    failures = faults.run_fault(fault("nope.yaml", {"drawn": []}), tmp_path)
    assert failures
    assert "f:" in failures[0]
    assert "nope.yaml" in failures[0]


def test_an_unknown_key_in_expect_is_a_failure_not_a_pass(tmp_path: Path) -> None:
    failures = run(tmp_path, QUEUE, {"drwan": ["Q"]})
    assert any("unknown key drwan" in message for message in failures)


@pytest.mark.parametrize(
    ("expect", "ok"),
    [
        ({"drawn": ["Q"]}, True),
        ({"drawn": ["Q", "T"]}, True),
        ({"drawn": ["Q", "Missing"]}, False),
        ({"drawn": 2}, True),
        ({"drawn": 1}, False),
        ({"generic": []}, True),
        ({"generic": ["Q"]}, False),
        ({"conditional": []}, True),
        ({"conditional": ["Q"]}, False),
        ({"external": []}, True),
        ({"external": ["x"]}, False),
        ({"not_checked": []}, True),
        ({"not_checked": ["no-icon"]}, False),
        ({"edges": []}, True),
        ({"edges": [["Q", "T"]]}, False),
        ({"dropped": 0}, True),
        ({"dropped": 1}, False),
        ({"container": {"Q": []}}, True),
        ({"container": {"Q": ["Vpc"]}}, False),
        ({"drawn_times": {"Q": 1}}, True),
        ({"drawn_times": {"Q": 2}}, False),
        ({"exit": "zero"}, True),
        ({"exit": "nonzero"}, False),
        ({"crash": False}, True),
        ({"crash": True}, False),
        ({"hang": False}, True),
        ({"hang": True}, False),
    ],
)
def test_each_key_is_read_as_the_schema_says(
    tmp_path: Path, expect: dict[str, Any], ok: bool
) -> None:
    assert (run(tmp_path, TWO, expect) == []) is ok


def test_sets_must_be_equal_not_just_contained(tmp_path: Path) -> None:
    text = "Resources:\n  M: {Type: AWS::Foo::Bar}\n  W: {Type: AWS::Foo::Baz}\n"
    assert run(tmp_path, text, {"generic": ["M", "W"]}) == []
    assert run(tmp_path, text, {"generic": ["M"]}) != []


def test_a_refused_template_exits_nonzero_and_does_not_crash(tmp_path: Path) -> None:
    assert (
        run(tmp_path, BAD, {"exit": "nonzero", "not_checked": ["unsafe-tag"], "crash": False}) == []
    )


def test_a_failure_names_the_fault_and_both_values(tmp_path: Path) -> None:
    (message,) = run(tmp_path, QUEUE, {"generic": ["Q"]})
    assert message.startswith("f: ")
    assert "generic" in message
    assert "Q" in message


def test_a_folder_runs_every_template_and_not_checked_is_the_union(tmp_path: Path) -> None:
    folder = tmp_path / "hostile"
    folder.mkdir()
    (folder / "a.yaml").write_text(BAD, encoding="utf-8")
    (folder / "b.yaml").write_text("{", encoding="utf-8")
    failures = faults.run_fault(
        fault("hostile", {"exit": "nonzero", "not_checked": ["parse-error", "unsafe-tag"]}),
        tmp_path,
    )
    assert failures == []


def test_a_folder_fails_when_one_template_is_not_refused(tmp_path: Path) -> None:
    folder = tmp_path / "hostile"
    folder.mkdir()
    (folder / "a.yaml").write_text(BAD, encoding="utf-8")
    (folder / "ok.yaml").write_text(QUEUE, encoding="utf-8")
    failures = faults.run_fault(fault("hostile", {"exit": "nonzero"}), tmp_path)
    assert any("ok.yaml" in message for message in failures)


def test_limits_json_in_a_folder_sets_the_caps_and_is_not_a_template(tmp_path: Path) -> None:
    folder = tmp_path / "caps"
    folder.mkdir()
    (folder / "limits.json").write_text(json.dumps({"max_resources": 1}), encoding="utf-8")
    (folder / "two.yaml").write_text(TWO, encoding="utf-8")
    failures = faults.run_fault(
        fault("caps", {"exit": "nonzero", "not_checked": ["too-many-resources"]}), tmp_path
    )
    assert failures == []


def test_a_limits_file_with_an_unknown_cap_is_a_failure(tmp_path: Path) -> None:
    folder = tmp_path / "caps"
    folder.mkdir()
    (folder / "limits.json").write_text(json.dumps({"max_resource": 1}), encoding="utf-8")
    (folder / "two.yaml").write_text(TWO, encoding="utf-8")
    assert faults.run_fault(fault("caps", {"exit": "nonzero"}), tmp_path)


def test_identical_bytes_and_variants(tmp_path: Path) -> None:
    folder = tmp_path / "same"
    folder.mkdir()
    (folder / "a.yaml").write_text(QUEUE, encoding="utf-8")
    (folder / "b.json").write_text(
        json.dumps({"Resources": {"Q": {"Type": "AWS::SQS::Queue"}}}), encoding="utf-8"
    )
    expect = {"variants": 2, "identical_bytes": True}
    assert faults.run_fault(fault("same", expect), tmp_path) == []
    assert faults.run_fault(fault("same", {"variants": 3}), tmp_path)
    assert faults.run_fault(fault("same", {"identical_bytes": False}), tmp_path)


def test_distinct_bytes_must_be_distinct_for_every_pair(tmp_path: Path) -> None:
    folder = tmp_path / "changed"
    folder.mkdir()
    (folder / "a.yaml").write_text(QUEUE, encoding="utf-8")
    (folder / "b.yaml").write_text(TWO, encoding="utf-8")
    (folder / "c.yaml").write_text(TWO, encoding="utf-8")
    assert faults.run_fault(fault("changed", {"identical_bytes": False}), tmp_path)
    (folder / "c.yaml").write_text(QUEUE.replace("Q:", "R:"), encoding="utf-8")
    assert faults.run_fault(fault("changed", {"identical_bytes": False}), tmp_path) == []


def test_a_crash_is_reported_not_raised(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(faults, "load_ir", boom)
    (tmp_path / "t.yaml").write_text(QUEUE, encoding="utf-8")
    assert faults.run_fault(fault("t.yaml", {"crash": True}), tmp_path) == []
    assert faults.run_fault(fault("t.yaml", {"crash": False}), tmp_path)


def test_a_hang_is_stopped_and_reported(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def slow(*_args: object, **_kwargs: object) -> None:
        time.sleep(5)

    monkeypatch.setattr(faults, "load_ir", slow)
    monkeypatch.setattr(faults, "HANG_SECONDS", 0.2)
    (tmp_path / "t.yaml").write_text(QUEUE, encoding="utf-8")
    started = time.monotonic()
    assert faults.run_fault(fault("t.yaml", {"hang": True}), tmp_path) == []
    assert time.monotonic() - started < 3


def test_run_faults_counts_each_side(tmp_path: Path) -> None:
    (tmp_path / "t.yaml").write_text(QUEUE, encoding="utf-8")
    entries = [
        {**fault("t.yaml", {"drawn": ["Q"]}), "id": "c1"},
        {**fault("t.yaml", {"generic": ["Q"]}), "id": "c2"},
        {**fault("t.yaml", {"generic": []}, "must_allow"), "id": "a1"},
        {**fault("gone.yaml", {"generic": []}, "must_allow"), "id": "a2"},
    ]
    report = faults.run_faults(entries, tmp_path)
    assert (report.run, report.caught, report.allowed) == (3, 1, 1)
    assert sorted(message.split(":")[0] for message in report.failures) == ["a2", "c2"]


def test_the_real_faults_all_pass() -> None:
    import yaml

    data = yaml.safe_load((ROOT / "evals" / "faults.yaml").read_text(encoding="utf-8"))
    entries = [
        {**item, "side": side} for side in ("must_catch", "must_allow") for item in data[side]
    ]
    report = faults.run_faults(entries, ROOT / "evals")
    assert report.failures == []
    assert (report.run, report.caught, report.allowed) == (24, 12, 12)
