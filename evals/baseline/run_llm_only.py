"""Run the model-only baseline once per stack and record it. CI never runs this.

    uv run python evals/baseline/run_llm_only.py --split dev
    uv run python evals/baseline/run_llm_only.py --split heldout     (after the freeze record)

Each stack gets one call in a clean `claude -p` session (see `harness/llm_only.py`). The reply, the
extracted `.drawio` file and the cost go in `evals/baseline/`. A stack that already has a call in
the ledger is skipped, so a stack is never run twice. A call that gave no reply at all (claude
could not run) is logged as an error and does not count, so it may be tried again. Total spend is
held to `TOTAL_CAP_USD` across every call in the ledger, and each call carries its own cap.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

EVALS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EVALS))

import measure  # noqa: E402
from harness import llm_only  # noqa: E402

BASELINE = EVALS / "baseline"
LEDGER = BASELINE / "llm-only.json"
TASK = BASELINE / "llm-only-task.md"
RUNS = BASELINE / "runs" / "llm-only"
FROZEN = BASELINE / "frozen-before-heldout.json"


def claude_version(binary: str) -> str:
    try:
        done = subprocess.run(  # noqa: S603 - fixed arguments
            [binary, "--version"], capture_output=True, text=True, timeout=30, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    return done.stdout.strip() or "unknown"


def new_ledger(binary: str, task_sha: str) -> dict[str, Any]:
    return {
        "model": llm_only.MODEL,
        "total_cap_usd": llm_only.TOTAL_CAP_USD,
        "cost_basis": (
            "list-price estimate reported by Claude Code on the maintainer's claude.ai login, "
            "not a charge"
        ),
        "claude_code": claude_version(binary),
        "system_prompt": llm_only.SYSTEM_PROMPT,
        "command": [*llm_only.command("claude", 0.0)[:-1], "<cap per call>"],
        "environment": {
            "ENABLE_CLAUDEAI_MCP_SERVERS": "false",
            "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
            "ANTHROPIC_API_KEY": "removed",
        },
        "task_file": "evals/baseline/llm-only-task.md",
        "task_sha256": task_sha,
        "session_check": (
            "a probe call with --output-format stream-json showed tools [], mcp_servers [], "
            "skills [], slash_commands [], apiKeySource none, and 582 input tokens in all"
        ),
        "calls": [],
        "errors": [],
        "probes": [
            {
                "purpose": "clean-session check, one word reply",
                "date": "2026-12-18",
                "cost_usd": 0.002372,
            }
        ],
    }


def costs(ledger: dict[str, Any]) -> list[dict[str, Any]]:
    """Every entry that cost something: counted calls, failed attempts and probes."""
    return [*ledger["calls"], *ledger["errors"], *ledger["probes"]]


def save(ledger: dict[str, Any]) -> None:
    ledger["spent_usd"] = llm_only.spent(costs(ledger))
    LEDGER.write_text(json.dumps(ledger, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("dev", "heldout"), required=True)
    parser.add_argument("--per-call-cap", type=float, default=0.25)
    parser.add_argument("--claude", default="claude")
    parser.add_argument("--only", help="run just this stack")
    args = parser.parse_args(argv)

    if args.split == "heldout" and not FROZEN.is_file():
        print("refused: record the freeze before the held-out run", file=sys.stderr)
        return 2
    labelling = (EVALS.parent / "docs" / "labelling.md").read_text(encoding="utf-8")
    task = llm_only.task_text(labelling)
    task_sha = hashlib.sha256(task.encode()).hexdigest()
    ledger = (
        json.loads(LEDGER.read_text()) if LEDGER.is_file() else new_ledger(args.claude, task_sha)
    )
    if ledger["task_sha256"] != task_sha:
        print("refused: the task text changed since the first call", file=sys.stderr)
        return 2
    TASK.write_text(task, encoding="utf-8")
    RUNS.mkdir(parents=True, exist_ok=True)

    labels, problems = measure.load_labels(EVALS / "labels")
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 2
    wanted = sorted(str(lab["stack"]) for lab in labels if lab.get("split") == args.split)
    done = {entry["stack"] for entry in ledger["calls"]}
    for stack in wanted:
        if stack in done or (args.only and stack != args.only):
            continue
        cap = llm_only.next_cap(llm_only.spent(costs(ledger)), args.per_call_cap)
        if cap is None:
            print(f"stopped: the ${llm_only.TOTAL_CAP_USD:.2f} total is used up", file=sys.stderr)
            return 3
        template = (EVALS / "fixtures" / "stacks" / f"{stack}.yaml").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as workdir:
            reply = llm_only.call(
                args.claude,
                llm_only.prompt_for(task, template),
                cap,
                workdir,
                dict(os.environ),
            )
        entry: dict[str, Any] = {
            "stack": stack,
            "split": args.split,
            "date": datetime.datetime.now(datetime.UTC).date().isoformat(),
            "cap_usd": cap,
            "cost_usd": reply.cost_usd,
            "duration_ms": reply.duration_ms,
            "usage": reply.usage,
            "model": reply.model,
            "stop": reply.subtype or reply.error,
            "file": None,
        }
        if not reply.text and not reply.subtype:
            entry["error"] = reply.error
            ledger["errors"].append(entry)
            save(ledger)
            print(f"{stack}: no reply ({reply.error}), not counted", file=sys.stderr)
            continue
        (RUNS / f"{stack}.reply.txt").write_text(reply.text, encoding="utf-8")
        extracted = llm_only.extract(reply.text)
        if extracted is not None:
            (RUNS / f"{stack}.drawio").write_text(extracted, encoding="utf-8")
            entry["file"] = f"runs/llm-only/{stack}.drawio"
        ledger["calls"].append(entry)
        save(ledger)
        print(
            f"{stack}: stop={entry['stop']} file={'yes' if extracted else 'no'} "
            f"cost=${reply.cost_usd:.4f} out={reply.usage.get('output_tokens', 0)} "
            f"spent=${ledger['spent_usd']:.4f}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
