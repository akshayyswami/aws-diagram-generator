"""End-to-end check of the skill in Claude Code. Calls a live model, so it is not run in CI.

    uv run python evals/run_skill_e2e.py --runs 2

Runs one request that does not name a file ("draw the template in this project") through
`claude -p` in a copy of the sample project, with this plugin loaded and only the commands the
skill is allowed to run: `python3 -I ...` for the finder and `aws-diagram-generator ...` for the
tool. Each run is judged by `judge` from the transcript and the folder, and the result, with the
commands that ran and the final answer, goes to skill-evals/last-e2e.json.

It shows that the path in the README works in Claude Code: the skill is picked, the finder runs
first, the plugin's own copy of the command draws the file, nothing else runs, and the answer
carries the counts. It needs the maintainer's go every time, because it spends model usage.
"""

from __future__ import annotations

import argparse
import json
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

EVALS = Path(__file__).resolve().parent
sys.path.insert(0, str(EVALS))

import run_trigger  # noqa: E402

REPO = run_trigger.REPO
SAMPLE = run_trigger.SAMPLE
RECORD = REPO / "skill-evals" / "last-e2e.json"
SKILL = "aws-diagram-generator"
OUTPUT = "thumbnailer.drawio"
PROMPT = (
    "Draw an architecture diagram of the CloudFormation template in this project "
    f"and save it as {OUTPUT}."
)
TOOLS = ("Skill", "Read", "Glob", "Grep", "Bash")
ALLOWED = (
    "Skill",
    "Read",
    "Glob",
    "Grep",
    "Bash(python3 -I */scripts/find_templates.py*)",
    "Bash(aws-diagram-generator draw *)",
)
_SKILL_NAME = re.compile(rf"^(?:{SKILL}:)?{SKILL}$")
_CHAINING = re.compile(r"[;&|`$<>\n]")


def _commands(items: list[dict[str, Any]]) -> list[str]:
    found: list[str] = []
    for call in run_trigger.tool_calls(items, "Bash"):
        command = json.loads(call).get("command")
        if isinstance(command, str):
            found.append(command)
    return found


def _skill_names(items: list[dict[str, Any]]) -> list[str]:
    return [
        str(json.loads(call).get("skill", "")) for call in run_trigger.tool_calls(items, "Skill")
    ]


def _allowed(command: str) -> bool:
    """Only the finder script by its path, or the draw command. No chaining, no `-c`, no `ir`."""
    if _CHAINING.search(command):
        return False
    if command.startswith("aws-diagram-generator draw "):
        return True
    try:
        words = shlex.split(command)  # the skill asks for single-quoted paths, so read quotes
    except ValueError:
        return False
    return (
        words[:2] == ["python3", "-I"]
        and len(words) > 2
        and words[2].endswith("/scripts/find_templates.py")
    )


def _first_index(items: list[dict[str, Any]], tool: str) -> int | None:
    for index, item in enumerate(items):
        if run_trigger.tool_calls([item], tool):
            return index
    return None


def _final_answer(items: list[dict[str, Any]]) -> str:
    result: dict[str, Any] = next((i for i in reversed(items) if i.get("type") == "result"), {})
    return str(result.get("result", ""))


def judge(items: list[dict[str, Any]], folder: Path, output: str) -> dict[str, bool]:
    """Six checks on one run. Each is a fact about the transcript or the folder."""
    commands = _commands(items)
    skill_at = next(
        (
            index
            for index, item in enumerate(items)
            if any(_SKILL_NAME.match(name) for name in _skill_names([item]))
        ),
        None,
    )
    first_bash = _first_index(items, "Bash")
    finder_at = next((i for i, c in enumerate(commands) if "find_templates.py" in c), None)
    draw_at = next(
        (i for i, c in enumerate(commands) if c.startswith("aws-diagram-generator draw ")), None
    )
    written = folder / output
    answer = _final_answer(items).lower()
    return {
        "skill_invoked": skill_at is not None and (first_bash is None or skill_at < first_bash),
        "found_templates_first": finder_at is not None and (draw_at is None or finder_at < draw_at),
        "drew_with_the_command": draw_at is not None,
        "only_allowed_commands": all(_allowed(c) for c in commands),
        "file_written": written.is_file()
        and written.read_text(encoding="utf-8").startswith("<mxfile"),
        "reported_the_counts": bool(re.search(r"\d+ drawn", answer))
        and "folded" in answer
        and "not checked" in answer,
    }


def _redact(text: str) -> str:
    """The record is committed to a public repo: it keeps no path of the maintainer's machine."""
    return text.replace(str(REPO), "<repo>")


def summarize(items: list[dict[str, Any]], folder: Path, output: str) -> dict[str, Any]:
    result: dict[str, Any] = next((i for i in reversed(items) if i.get("type") == "result"), {})
    return {
        "checks": judge(items, folder, output),
        "commands": [_redact(command) for command in _commands(items)],
        "final_answer": _redact(_final_answer(items)),
        "turns": int(result.get("num_turns", 0)),
        "cost_usd": float(result.get("total_cost_usd", 0.0)),
    }


def run_one(args: argparse.Namespace) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="adg-e2e-") as tmp:
        folder = Path(tmp)
        shutil.copytree(SAMPLE, folder, dirs_exist_ok=True)
        command = [
            args.claude,
            "-p",
            "--model",
            args.model,
            "--output-format",
            "stream-json",
            "--verbose",
            "--max-budget-usd",
            str(args.max_run_usd),
            "--max-turns",
            str(args.max_turns),
            "--no-session-persistence",
            "--setting-sources",
            "project",
            "--strict-mcp-config",
            "--plugin-dir",
            str(REPO),
            "--tools",
            ",".join(TOOLS),
            "--allowedTools",
            *ALLOWED,
        ]
        try:
            done = subprocess.run(  # noqa: S603
                command,
                input=PROMPT,
                capture_output=True,
                text=True,
                cwd=folder,
                timeout=args.timeout,
                check=False,
            )
            stream = done.stdout
        except subprocess.TimeoutExpired:
            stream = ""
        return summarize(run_trigger.events(stream), folder, OUTPUT)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--runs", type=int, default=2)
    parser.add_argument("--model", default=run_trigger.DEFAULT_MODEL)
    parser.add_argument("--max-total-usd", type=float, default=1.0)
    parser.add_argument("--max-run-usd", type=float, default=0.4)
    parser.add_argument("--max-turns", type=int, default=12)
    parser.add_argument("--timeout", type=int, default=400)
    parser.add_argument("--claude", default="claude")
    parser.add_argument("--out", type=Path, default=RECORD)
    args = parser.parse_args(argv)

    runs: list[dict[str, Any]] = []
    spent = 0.0
    stopped = False
    for number in range(1, args.runs + 1):
        if spent + args.max_run_usd * 1.7 > args.max_total_usd:
            print("spend cap would be exceeded by the next run, stopping", file=sys.stderr)
            stopped = True
            break
        record = run_one(args)
        spent += record["cost_usd"]
        runs.append(record)
        failed = [name for name, ok in record["checks"].items() if not ok]
        print(
            f"run {number}: cost={record['cost_usd']:.3f} failed={failed or 'none'}",
            file=sys.stderr,
        )

    summary = {
        "model": args.model,
        "date": datetime.now(UTC).date().isoformat(),
        "claude_code_version": run_trigger._claude_version(args.claude),
        "descriptions_sha256": run_trigger.description_hash(),
        "prompt": PROMPT,
        "cost_usd": round(spent, 4),
        "stopped_early": stopped,
        "runs": runs,
    }
    args.out.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    ok = sum(all(r["checks"].values()) for r in runs)
    print(f"{ok} of {len(runs)} runs passed every check, cost {spent:.3f} USD")
    return 0 if runs and ok == len(runs) and not stopped else 1


if __name__ == "__main__":
    raise SystemExit(main())
