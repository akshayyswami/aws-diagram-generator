"""The end-to-end check of the skill: how its result is judged. No model is called here."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

ROOT = Path(__file__).resolve().parents[2]


def _load() -> ModuleType:
    sys.path.insert(0, str(ROOT / "evals"))
    try:
        spec = importlib.util.spec_from_file_location(
            "run_skill_e2e", ROOT / "evals" / "run_skill_e2e.py"
        )
        assert spec is not None
        assert spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules["run_skill_e2e"] = module
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(ROOT / "evals"))


e2e = _load()
SKILL = "aws-diagram-generator:aws-diagram-generator"


def call(name: str, tool_input: dict[str, Any], call_id: str) -> dict[str, Any]:
    block = {"type": "tool_use", "id": call_id, "name": name, "input": tool_input}
    return {"type": "assistant", "message": {"content": [block]}}


def answer(call_id: str, text: str, error: bool = False) -> dict[str, Any]:
    block = {"type": "tool_result", "tool_use_id": call_id, "content": text, "is_error": error}
    return {"type": "user", "message": {"content": [block]}}


def final(text: str) -> dict[str, Any]:
    return {"type": "result", "result": text, "num_turns": 6, "total_cost_usd": 0.2}


GOOD = [
    call("Skill", {"skill": SKILL}, "1"),
    call("Bash", {"command": "python3 -I /x/scripts/find_templates.py ."}, "2"),
    call("Bash", {"command": "aws-diagram-generator draw infra/stack.yaml -o out.drawio"}, "3"),
    answer("3", "wrote out.drawio"),
    final("Drew 5 resources: 4 drawn, 1 folded. 0 not checked. The legend lists the folded one."),
]


def test_a_clean_run_passes_every_check(tmp_path: Path) -> None:
    (tmp_path / "out.drawio").write_text("<mxfile></mxfile>", encoding="utf-8")
    checks = e2e.judge(GOOD, tmp_path, "out.drawio")
    assert checks == {
        "skill_invoked": True,
        "found_templates_first": True,
        "drew_with_the_command": True,
        "only_allowed_commands": True,
        "file_written": True,
        "reported_the_counts": True,
    }


def test_a_run_that_never_drew_fails(tmp_path: Path) -> None:
    checks = e2e.judge([*GOOD[:2], final("I could not.")], tmp_path, "out.drawio")
    assert checks["drew_with_the_command"] is False
    assert checks["file_written"] is False
    assert checks["reported_the_counts"] is False


def test_uvx_or_a_chained_command_is_not_an_allowed_command(tmp_path: Path) -> None:
    for command in (
        "uvx aws-diagram-generator draw infra/stack.yaml",
        "aws-diagram-generator draw infra/stack.yaml && echo done",
        "cdk synth",
        "python3 -I -c 'import os; os.system(\"id\")' find_templates.py",
        "python3 -I /tmp/other.py /x/find_templates.py",
        "python3 -I '/p/scripts/other.py' '/p/scripts/find_templates.py'",
        "python3 -I '/p/scripts/find_templates.py",
        "aws-diagram-generator ir infra/stack.yaml",
    ):
        items = [call("Skill", {"skill": SKILL}, "1"), call("Bash", {"command": command}, "2")]
        assert e2e.judge(items, tmp_path, "out.drawio")["only_allowed_commands"] is False, command


def test_the_skill_must_come_before_the_first_command(tmp_path: Path) -> None:
    items = [
        call("Bash", {"command": "aws-diagram-generator draw a.yaml"}, "1"),
        call("Skill", {"skill": SKILL}, "2"),
    ]
    assert e2e.judge(items, tmp_path, "out.drawio")["skill_invoked"] is False


def test_the_summary_in_the_answer_must_be_the_one_the_command_printed(tmp_path: Path) -> None:
    items = [*GOOD[:-1], final("It looks fine.")]
    assert e2e.judge(items, tmp_path, "out.drawio")["reported_the_counts"] is False


def test_the_record_keeps_commands_and_the_final_answer_and_nothing_else(tmp_path: Path) -> None:
    (tmp_path / "out.drawio").write_text("<mxfile></mxfile>", encoding="utf-8")
    record = e2e.summarize(GOOD, tmp_path, "out.drawio")
    assert record["commands"] == [
        "python3 -I /x/scripts/find_templates.py .",
        "aws-diagram-generator draw infra/stack.yaml -o out.drawio",
    ]
    assert record["final_answer"].startswith("Drew 5 resources")
    assert set(record) >= {"checks", "commands", "final_answer", "turns", "cost_usd"}
    json.dumps(record)


def test_the_finder_and_draw_commands_are_allowed(tmp_path: Path) -> None:
    for command in (
        "python3 -I /p/skills/aws-diagram-generator/scripts/find_templates.py .",
        "python3 -I '/p/skills/aws-diagram-generator/scripts/find_templates.py' .",
        "aws-diagram-generator draw './infra/stack.yaml' -o './stack.drawio'",
    ):
        items = [call("Skill", {"skill": SKILL}, "1"), call("Bash", {"command": command}, "2")]
        assert e2e.judge(items, tmp_path, "out.drawio")["only_allowed_commands"] is True, command


def test_the_permission_rules_name_the_finder_script_and_the_draw_command_only() -> None:
    assert "Bash(python3 -I *)" not in e2e.ALLOWED
    assert "Bash(aws-diagram-generator *)" not in e2e.ALLOWED
    assert "Bash(aws-diagram-generator draw *)" in e2e.ALLOWED
    assert any("find_templates.py" in rule for rule in e2e.ALLOWED)


def test_the_record_does_not_keep_the_path_of_this_checkout(tmp_path: Path) -> None:
    path = f"{e2e.REPO}/skills/x/scripts/find_templates.py"
    items = [
        call("Skill", {"skill": SKILL}, "1"),
        call("Bash", {"command": f"python3 -I '{path}' ."}, "2"),
        final(f"Ran {path}"),
    ]
    record = e2e.summarize(items, tmp_path, "out.drawio")
    assert record["commands"] == ["python3 -I '<repo>/skills/x/scripts/find_templates.py' ."]
    assert record["final_answer"] == "Ran <repo>/skills/x/scripts/find_templates.py"
    assert str(e2e.REPO) not in json.dumps(record)
