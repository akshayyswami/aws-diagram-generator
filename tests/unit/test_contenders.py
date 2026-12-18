"""Recorded contenders are scored again from their files on every run, with no model call."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "evals"))

from harness import contenders  # noqa: E402

DEV: dict[str, Any] = {
    "stack": "alpha",
    "split": "dev",
    "resources": {
        "Vpc": {"type": "AWS::EC2::VPC", "container": []},
        "Fn": {"type": "AWS::Lambda::Function", "container": ["Vpc"]},
    },
}
HELD: dict[str, Any] = {
    "stack": "beta",
    "split": "heldout",
    "resources": {"Bucket": {"type": "AWS::S3::Bucket", "container": []}},
}
GOOD = (
    '<mxfile><diagram><mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/>'
    '<mxCell id="v" value="Vpc" style="" vertex="1" parent="1">'
    '<mxGeometry x="0" y="0" width="200" height="200" as="geometry"/></mxCell>'
    '<mxCell id="f" value="Fn" style="" vertex="1" parent="1">'
    '<mxGeometry x="20" y="20" width="40" height="40" as="geometry"/></mxCell>'
    "</root></mxGraphModel></diagram></mxfile>"
)


def write_record(evals: Path, name: str, calls: list[dict[str, Any]], **extra: Any) -> None:
    baseline = evals / "baseline"
    baseline.mkdir(parents=True, exist_ok=True)
    (baseline / f"{name}.json").write_text(json.dumps({"calls": calls, **extra}), encoding="utf-8")


def write_run(evals: Path, name: str, stack: str, text: str) -> str:
    folder = evals / "baseline" / "runs" / name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{stack}.drawio").write_text(text, encoding="utf-8")
    return f"runs/{name}/{stack}.drawio"


def test_with_no_records_nothing_is_reported_and_nothing_fails(tmp_path: Path) -> None:
    results, problems, notes = contenders.collect(tmp_path, [DEV, HELD])
    assert results == {}
    assert problems == []
    assert notes == []


def test_each_split_is_scored_from_the_recorded_files(tmp_path: Path) -> None:
    file = write_run(tmp_path, "llm-only", "alpha", GOOD)
    write_record(
        tmp_path,
        "llm-only",
        [
            {"stack": "alpha", "split": "dev", "file": file},
            {"stack": "beta", "split": "heldout", "file": None, "stop": "success"},
        ],
        model="m",
        spent_usd=0.5,
    )
    results, problems, _ = contenders.collect(tmp_path, [DEV, HELD])
    assert problems == []
    entry = results["llm-only"]
    assert entry["runs"] == 2
    assert entry["model"] == "m"
    assert entry["spent_usd"] == 0.5
    assert entry["dev"]["correct"] == 2
    assert entry["dev"]["containment"] == 1.0
    assert entry["heldout"]["labelled"] == 1
    assert entry["heldout"]["correct"] == 0
    assert entry["heldout"]["unreadable"] == 1
    assert entry["by_stack"]["beta"]["readable"] is False
    assert entry["by_stack"]["alpha"]["correct"] == 2


def test_a_split_with_no_runs_is_null_not_zero(tmp_path: Path) -> None:
    file = write_run(tmp_path, "tool", "alpha", GOOD)
    write_record(tmp_path, "tool", [{"stack": "alpha", "split": "dev", "file": file}])
    results, _, _ = contenders.collect(tmp_path, [DEV, HELD])
    assert results["tool"]["heldout"] is None
    assert results["tool"]["dev"]["stacks"] == 1


def test_a_recorded_file_that_is_missing_is_a_problem(tmp_path: Path) -> None:
    write_record(
        tmp_path, "tool", [{"stack": "alpha", "split": "dev", "file": "runs/tool/alpha.drawio"}]
    )
    _, problems, _ = contenders.collect(tmp_path, [DEV, HELD])
    assert any("runs/tool/alpha.drawio" in p and "missing" in p for p in problems)


def test_a_drawing_that_no_record_lists_is_a_problem(tmp_path: Path) -> None:
    write_run(tmp_path, "tool", "alpha", GOOD)
    write_record(tmp_path, "tool", [])
    _, problems, _ = contenders.collect(tmp_path, [DEV, HELD])
    assert any("alpha.drawio" in p and "not listed" in p for p in problems)


def test_a_stack_without_a_label_is_a_problem(tmp_path: Path) -> None:
    file = write_run(tmp_path, "tool", "ghost", GOOD)
    write_record(tmp_path, "tool", [{"stack": "ghost", "split": "dev", "file": file}])
    _, problems, _ = contenders.collect(tmp_path, [DEV, HELD])
    assert any("ghost" in p and "no label" in p for p in problems)


def test_a_path_that_leaves_the_runs_folder_is_refused_and_not_read(tmp_path: Path) -> None:
    (tmp_path / "secret.txt").write_text("not a drawing", encoding="utf-8")
    write_record(tmp_path, "tool", [{"stack": "alpha", "split": "dev", "file": "../../secret.txt"}])
    results, problems, _ = contenders.collect(tmp_path, [DEV, HELD])
    assert any("leaves" in p for p in problems)
    assert results["tool"]["by_stack"]["alpha"]["readable"] is False


def test_a_stack_recorded_twice_is_a_problem(tmp_path: Path) -> None:
    file = write_run(tmp_path, "tool", "alpha", GOOD)
    call = {"stack": "alpha", "split": "dev", "file": file}
    write_record(tmp_path, "tool", [call, call])
    _, problems, _ = contenders.collect(tmp_path, [DEV, HELD])
    assert any("alpha" in p and "twice" in p for p in problems)


def test_the_results_are_plain_json_in_a_fixed_order(tmp_path: Path) -> None:
    file = write_run(tmp_path, "tool", "alpha", GOOD)
    write_record(tmp_path, "tool", [{"stack": "alpha", "split": "dev", "file": file}])
    results, _, _ = contenders.collect(tmp_path, [DEV, HELD])
    once = json.dumps(results, sort_keys=True)
    again = json.dumps(contenders.collect(tmp_path, [HELD, DEV])[0], sort_keys=True)
    assert once == again


def test_a_run_with_no_file_says_what_happened_not_just_success(tmp_path: Path) -> None:
    write_record(
        tmp_path,
        "llm-only",
        [
            {"stack": "alpha", "split": "dev", "file": None, "stop": "success"},
            {"stack": "beta", "split": "heldout", "file": None, "stop": "error_max_budget_usd"},
        ],
    )
    _, _, notes = contenders.collect(tmp_path, [DEV, HELD])
    assert any("the run gave no file" in n and "success" not in n for n in notes)
