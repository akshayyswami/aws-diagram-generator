"""The skill, its manifest and its trigger cases. Nothing here calls a model."""

from __future__ import annotations

import importlib.util
import json
import re
import sys
import tomllib
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml
from typer.testing import CliRunner

from aws_diagram_generator import __version__
from aws_diagram_generator.cli import app

ROOT = Path(__file__).resolve().parents[2]
SKILL_DIR = ROOT / "skills" / "aws-diagram-generator"
SKILL = SKILL_DIR / "SKILL.md"
CASES = ROOT / "skill-evals"
runner = CliRunner()


def _front(text: str) -> tuple[dict[str, Any], str]:
    match = re.match(r"\A---\n(.*?)\n---\n(.*)\Z", text, re.DOTALL)
    assert match is not None
    return yaml.safe_load(match.group(1)), match.group(2)


def _trigger() -> ModuleType:
    sys.path.insert(0, str(ROOT / "evals"))
    try:
        import run_trigger

        return run_trigger
    finally:
        sys.path.remove(str(ROOT / "evals"))


# --- the skill file --------------------------------------------------------------------------


def test_the_name_matches_the_folder_and_the_manifest() -> None:
    meta, _ = _front(SKILL.read_text(encoding="utf-8"))
    manifest = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    assert meta["name"] == SKILL_DIR.name == manifest["name"]


def test_the_description_says_when_to_use_and_when_not() -> None:
    meta, _ = _front(SKILL.read_text(encoding="utf-8"))
    description = str(meta["description"])
    assert description.startswith("Use when")
    assert "Do not use" in description
    assert len(description) <= 1024
    assert "<" not in description, "the scaffold placeholder is still there"


def test_the_versions_agree() -> None:
    manifest = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert manifest["version"] == project["project"]["version"] == __version__


def test_every_flag_the_skill_names_exists_on_the_command() -> None:
    body = SKILL.read_text(encoding="utf-8")
    named = set(re.findall(r"`(--[a-z][a-z-]*)`", body))
    assert {"--force", "--svg", "--png"} <= named
    # On GitHub Actions typer draws the help in colour, and the codes split `--force` in pieces.
    output = runner.invoke(app, ["draw", "--help"], terminal_width=200).output
    help_text = re.sub(r"\x1b\[[0-9;]*m", "", output)
    for flag in named:
        assert flag in help_text, f"{flag} is in SKILL.md and not in `draw --help`"


def test_the_skill_names_every_exit_code_the_command_can_return() -> None:
    body = SKILL.read_text(encoding="utf-8")
    for code in "0123":
        assert re.search(rf"^\s*\| {code} \|", body, re.MULTILINE), (
            f"exit {code} is not in the table"
        )


def test_the_script_the_skill_runs_exists_and_is_where_it_says() -> None:
    assert "scripts/find_templates.py" in SKILL.read_text(encoding="utf-8")
    assert (SKILL_DIR / "scripts" / "find_templates.py").is_file()


def test_the_skill_never_tells_the_agent_to_run_the_projects_code() -> None:
    body = SKILL.read_text(encoding="utf-8")
    assert "Never run `cdk synth`" in body
    run_lines = [line for line in body.splitlines() if re.search(r"Run `[^`]+`", line)]
    for line in run_lines:
        for command in re.findall(r"Run `([^`]+)`", line):
            assert not command.startswith(("cdk ", "sam ", "npm ", "pip ", "make ")), command


# --- the trigger cases -----------------------------------------------------------------------


def test_the_skill_tells_the_agent_to_quote_every_path_it_passes_to_a_command() -> None:
    text = SKILL.read_text(encoding="utf-8")
    assert "single quotes" in text
    assert "./" in text


def test_the_skill_allows_only_the_draw_command_not_ir() -> None:
    text = SKILL.read_text(encoding="utf-8")
    assert "`aws-diagram-generator draw`" in text
    assert "not `ir`" in text.lower()


def test_the_skill_does_not_ask_the_agent_to_open_the_drawing_to_report_it() -> None:
    text = SKILL.read_text(encoding="utf-8")
    assert "do not open" in text.lower()
    assert "what the legend of the file lists" not in text


def test_the_skill_reads_the_finders_count_of_names_it_left_out() -> None:
    assert "unsafe_names_skipped" in SKILL.read_text(encoding="utf-8")


def test_there_are_cases_that_must_fire_and_cases_that_must_not() -> None:
    cases = _trigger().load_cases(CASES)
    assert sum(c.expects_skill for c in cases) >= 3
    assert sum(not c.expects_skill for c in cases) >= 4


def test_every_case_looks_for_this_skill_and_no_other() -> None:
    for case in _trigger().load_cases(CASES):
        for grader in case.graders:
            assert grader.tool == "Skill"
            assert grader.input_match is not None
            assert "aws-diagram-generator" in grader.input_match


def test_the_skill_grader_matches_a_plugin_prefixed_name_and_not_a_longer_one() -> None:
    for case in _trigger().load_cases(CASES):
        pattern = re.compile(case.graders[0].input_match or "")
        assert pattern.search('{"skill": "aws-diagram-generator"}')
        assert pattern.search('{"skill": "aws-diagram-generator:aws-diagram-generator"}')
        assert not pattern.search('{"skill": "aws-diagram-generator-extras"}')
        assert not pattern.search('{"skill": "other"}')


def test_the_sample_project_holds_a_template_the_finder_lists() -> None:
    spec = importlib.util.spec_from_file_location(
        "find_templates", SKILL_DIR / "scripts" / "find_templates.py"
    )
    assert spec is not None
    assert spec.loader is not None
    finder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(finder)
    found = finder.find(CASES / "sample-project")
    assert [t["path"] for t in found["templates"]] == ["infra/stack.yaml"]


def test_the_last_live_run_is_of_this_description_and_every_case_passed() -> None:
    """Editing the description without running the trigger test again fails here."""
    record = json.loads((CASES / "last-run.json").read_text(encoding="utf-8"))
    run = _trigger()
    assert record["descriptions_sha256"] == run.description_hash(), (
        "the description changed after the last live run: "
        "run `uv run python evals/run_trigger.py` (it needs the maintainer's go)"
    )
    assert record["stopped_early"] is False
    assert set(record["cases"]) == {c.name for c in run.load_cases(CASES)}
    for name, row in record["cases"].items():
        assert row["runs"] >= 2, name
        assert row["passed"] == row["runs"], f"{name} did not pass every run"
        assert row["errors"] == 0, name
    assert "aws-diagram-generator:aws-diagram-generator" in record["skills_visible_to_the_session"]


# --- the runner's own logic ------------------------------------------------------------------


def _skill_call(name: str) -> dict[str, Any]:
    return {
        "type": "assistant",
        "message": {
            "content": [{"type": "tool_use", "name": "Skill", "input": {"skill": name}}],
        },
    }


def test_a_fires_case_passes_only_when_the_skill_was_invoked() -> None:
    run = _trigger()
    case = next(c for c in run.load_cases(CASES) if c.expects_skill)
    hit = [_skill_call("aws-diagram-generator:aws-diagram-generator")]
    miss = [_skill_call("some-other-skill")]
    assert all(run.grade(g, hit) for g in case.graders)
    assert not all(run.grade(g, miss) for g in case.graders)
    assert not all(run.grade(g, []) for g in case.graders)


def test_a_quiet_case_fails_when_the_skill_was_invoked() -> None:
    run = _trigger()
    case = next(c for c in run.load_cases(CASES) if not c.expects_skill)
    assert all(run.grade(g, [_skill_call("some-other-skill")]) for g in case.graders)
    assert not all(run.grade(g, [_skill_call("aws-diagram-generator")]) for g in case.graders)


def test_lines_that_are_not_json_are_skipped() -> None:
    items = _trigger().events('not json\n{"type": "system"}\n[1]\n{"type": "result"}\n')
    assert [i["type"] for i in items] == ["system", "result"]


def test_the_description_hash_changes_when_the_description_does(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = _trigger()
    before = run.description_hash()
    folder = tmp_path / "skills" / "x"
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text("---\nname: x\ndescription: one\n---\n", encoding="utf-8")
    monkeypatch.setattr(run, "REPO", tmp_path)
    one = run.description_hash()
    (folder / "SKILL.md").write_text("---\nname: x\ndescription: two\n---\n", encoding="utf-8")
    assert run.description_hash() != one
    assert one != before


def test_the_runner_reads_no_secret_and_gives_the_session_only_read_tools() -> None:
    run = _trigger()
    assert set(run.TOOLS) == {"Skill", "Read", "Glob", "Grep"}
    source = (ROOT / "evals" / "run_trigger.py").read_text(encoding="utf-8")
    assert "ANTHROPIC_API_KEY" not in source
    assert "--bare" not in source


# --- the runner end to end, with a stand-in for the claude program ----------------------------

FAKE_CLAUDE = """#!/usr/bin/env python3
import json, os, sys
if "--version" in sys.argv:
    print("9.9.9 (Claude Code)")
    raise SystemExit(0)
prompt = sys.stdin.read()
entry = {"argv": sys.argv[1:], "cwd": os.getcwd(), "files": sorted(os.listdir("."))}
with open(os.environ["FAKE_LOG"], "a") as log:
    log.write(json.dumps(entry) + "\\n")
name = "aws-diagram-generator:aws-diagram-generator"
print(json.dumps({"type": "system", "subtype": "init", "skills": [name]}))
block = {"type": "tool_use", "name": "Skill", "input": {"skill": name}}
print(json.dumps({"type": "assistant", "message": {"content": [block]}}))
print(json.dumps({"type": "result", "num_turns": 1, "total_cost_usd": 0.01}))
"""


def _fake(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    program = tmp_path / "claude"
    program.write_text(FAKE_CLAUDE, encoding="utf-8")
    program.chmod(0o755)
    log = tmp_path / "calls.jsonl"
    monkeypatch.setenv("FAKE_LOG", str(log))
    return program, log


def test_the_runner_builds_a_locked_down_command_and_records_the_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = _trigger()
    program, log = _fake(tmp_path, monkeypatch)
    out = tmp_path / "record.json"
    code = run.main(["--claude", str(program), "--runs", "1", "--out", str(out)])
    record = json.loads(out.read_text(encoding="utf-8"))
    calls = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    assert len(calls) == len(run.load_cases(CASES)) == len(record["runs"])
    argv = calls[0]["argv"]
    assert argv[argv.index("--setting-sources") + 1] == "project"
    assert "--strict-mcp-config" in argv
    assert argv[argv.index("--plugin-dir") + 1] == str(ROOT)
    assert argv[argv.index("--tools") + 1] == "Skill,Read,Glob,Grep"
    assert float(argv[argv.index("--max-budget-usd") + 1]) > 0
    assert calls[0]["files"] == ["README.md", "infra"], "it starts in a copy of the sample"
    assert Path(calls[0]["cwd"]).resolve() != ROOT
    assert record["claude_code_version"] == "9.9.9"
    assert record["descriptions_sha256"] == run.description_hash()
    assert record["stopped_early"] is False
    # The stand-in invokes the skill on every request, so must-fire cases pass and quiet ones fail.
    assert record["cases"]["fires-named-tool"]["passed"] == 1
    assert record["cases"]["quiet-sequence-diagram"]["passed"] == 0
    assert code == 1, "a failing case makes the run fail"


def test_the_runner_stops_before_it_can_pass_the_spend_cap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = _trigger()
    program, log = _fake(tmp_path, monkeypatch)
    out = tmp_path / "record.json"
    code = run.main(
        [
            "--claude",
            str(program),
            "--max-total-usd",
            "0.05",
            "--max-run-usd",
            "0.2",
            "--out",
            str(out),
        ]
    )
    record = json.loads(out.read_text(encoding="utf-8"))
    assert code == 1
    assert record["stopped_early"] is True
    assert record["runs"] == []
    assert not log.exists(), "no call was made"
