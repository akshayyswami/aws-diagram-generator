"""The model-only baseline's plumbing. No test here makes a model call."""

from __future__ import annotations

import json
import os
import stat
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "evals"))

from harness import llm_only  # noqa: E402

from aws_diagram_generator.core import catalog  # noqa: E402

LABELLING = (ROOT / "docs" / "labelling.md").read_text(encoding="utf-8")


def fake_claude(path: Path, stdout: str, code: int = 0) -> str:
    """A stand-in for `claude` that logs its arguments, its folder and two variables."""
    log = path.with_suffix(".log")
    path.write_text(
        "#!/bin/sh\n"
        f'echo "ARGS $@" >> "{log}"\n'
        f'echo "CWD $(pwd)" >> "{log}"\n'
        f'echo "KEY ${{ANTHROPIC_API_KEY:-unset}}" >> "{log}"\n'
        f'echo "MCP ${{ENABLE_CLAUDEAI_MCP_SERVERS:-unset}}" >> "{log}"\n'
        f'cat > "{log}.stdin"\n'
        f"cat <<'JSON'\n{stdout}\nJSON\n"
        f"exit {code}\n",
        encoding="utf-8",
    )
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return str(path)


GOOD = json.dumps(
    {
        "type": "result",
        "subtype": "success",
        "is_error": False,
        "result": "<mxfile>x</mxfile>",
        "total_cost_usd": 0.1234,
        "duration_ms": 900,
        "usage": {"input_tokens": 10, "output_tokens": 20, "cache_creation_input_tokens": 5},
        "modelUsage": {"claude-sonnet-5-5": {"costUSD": 0.1234}},
    }
)


def test_the_task_text_holds_the_rules_and_not_the_notes_about_the_number() -> None:
    task = llm_only.task_text(LABELLING)
    for heading in ("## The chain", "## Which properties place a resource", "## What is folded"):
        assert heading in task
    assert "## Arrows" in task
    assert "## What the number does and does not check" not in task
    assert "## Limits on input" not in task
    assert "evals/labels" not in task


def test_every_folded_type_in_the_catalog_is_in_the_task_text() -> None:
    task = llm_only.task_text(LABELLING)
    missing = sorted(name for name in catalog.FOLDED_TYPES if name not in task)
    assert missing == []
    for prefix, _reason in catalog.FOLDED_PREFIXES:
        assert prefix in task


def test_the_prompt_ends_with_the_template_as_given() -> None:
    task = llm_only.task_text(LABELLING)
    prompt = llm_only.prompt_for(task, "Resources:\n  A: {Type: AWS::SQS::Queue}\n")
    assert prompt.startswith("You are given an AWS CloudFormation template.")
    assert prompt.endswith("```\nResources:\n  A: {Type: AWS::SQS::Queue}\n```\n")


def test_the_file_is_cut_out_of_the_reply_and_the_text_around_it_is_dropped() -> None:
    reply = "Here you go:\n```xml\n<mxfile><diagram/></mxfile>\n```\nHope it helps."
    assert llm_only.extract(reply) == "<mxfile><diagram/></mxfile>\n"


@pytest.mark.parametrize("reply", ["", "no file", "<mxGraphModel/>", "</mxfile> then <mxfile"])
def test_a_reply_without_a_whole_mxfile_gives_no_file(reply: str) -> None:
    assert llm_only.extract(reply) is None


def test_the_command_is_a_clean_session_on_the_login() -> None:
    words = llm_only.command("claude", 0.25)
    assert "--bare" not in words
    assert words[words.index("--tools") + 1] == ""
    assert "--strict-mcp-config" in words
    assert words[words.index("--setting-sources") + 1] == "project"
    assert "--disable-slash-commands" in words
    assert "--no-session-persistence" in words
    assert words[words.index("--max-budget-usd") + 1] == "0.25"
    assert words[words.index("--model") + 1] == llm_only.MODEL
    assert words[words.index("--output-format") + 1] == "json"


def test_the_environment_never_carries_an_api_key() -> None:
    env = llm_only.environment(
        {"ANTHROPIC_API_KEY": "k", "ANTHROPIC_AUTH_TOKEN": "t", "HOME": "/h"}
    )
    assert "ANTHROPIC_API_KEY" not in env
    assert "ANTHROPIC_AUTH_TOKEN" not in env
    assert env["HOME"] == "/h"
    assert env["ENABLE_CLAUDEAI_MCP_SERVERS"] == "false"
    assert env["CLAUDE_CODE_DISABLE_AUTO_MEMORY"] == "1"


def test_a_good_reply_is_read_with_its_cost_and_tokens() -> None:
    reply = llm_only.parse_output(GOOD)
    assert reply.ok
    assert reply.text == "<mxfile>x</mxfile>"
    assert reply.cost_usd == pytest.approx(0.1234)
    assert reply.usage["output_tokens"] == 20
    assert reply.model == "claude-sonnet-5-5"


def test_a_list_of_events_is_read_by_its_last_result() -> None:
    events = json.dumps([{"type": "system"}, json.loads(GOOD)])
    assert llm_only.parse_output(events).ok


@pytest.mark.parametrize("stdout", ["", "not json", "[]", "{}", "[1, 2]"])
def test_output_that_holds_no_result_is_an_error_not_a_crash(stdout: str) -> None:
    reply = llm_only.parse_output(stdout)
    assert not reply.ok
    assert reply.error


def test_a_budget_stop_is_a_failed_reply_that_keeps_its_cost() -> None:
    stopped = json.dumps(
        {
            "type": "result",
            "subtype": "error_max_budget_usd",
            "is_error": True,
            "total_cost_usd": 0.3,
        }
    )
    reply = llm_only.parse_output(stopped)
    assert not reply.ok
    assert reply.error == "error_max_budget_usd"
    assert reply.cost_usd == pytest.approx(0.3)


def test_next_cap_stays_inside_the_total() -> None:
    assert llm_only.next_cap(0.0, 0.25) == 0.25
    assert llm_only.next_cap(2.90, 0.25) == 0.10
    assert llm_only.next_cap(2.999, 0.25) is None
    assert llm_only.next_cap(3.5, 0.25) is None


def test_spent_adds_the_costs_of_every_call() -> None:
    assert llm_only.spent([{"cost_usd": 0.1}, {"cost_usd": 0.25}, {}]) == pytest.approx(0.35)


def test_a_call_runs_in_the_folder_given_with_no_key_and_the_prompt_on_stdin(
    tmp_path: Path,
) -> None:
    binary = fake_claude(tmp_path / "claude", GOOD)
    workdir = tmp_path / "work"
    workdir.mkdir()
    reply = llm_only.call(binary, "the prompt", 0.2, str(workdir), {"ANTHROPIC_API_KEY": "secret"})
    assert reply.ok
    log = (tmp_path / "claude.log").read_text()
    assert "--max-budget-usd 0.20" in log
    assert f"CWD {workdir.resolve()}" in log or f"CWD {workdir}" in log
    assert "KEY unset" in log
    assert "MCP false" in log
    assert (tmp_path / "claude.log.stdin").read_text() == "the prompt"


def test_a_failed_run_is_an_error_not_a_raise(tmp_path: Path) -> None:
    missing = llm_only.call(str(tmp_path / "nope"), "p", 0.1, str(tmp_path), dict(os.environ))
    assert not missing.ok
    assert "could not run" in missing.error
    failing = fake_claude(tmp_path / "claude2", "", code=3)
    reply = llm_only.call(failing, "p", 0.1, str(tmp_path), {})
    assert not reply.ok
    assert reply.error
