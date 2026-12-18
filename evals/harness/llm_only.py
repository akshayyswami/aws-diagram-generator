"""The model-only baseline: the same model is asked to write the `.drawio` file directly.

One call per stack, so one sample and not a distribution. The call is `claude -p` in a clean
session: no tools, no MCP servers, no skills, no user settings, no `CLAUDE.md` and no memory, so
the model sees the task text and the template and nothing else. It runs on the maintainer's
Claude login. Cost figures are list-price estimates from Claude Code, not a charge, and every call
is held to a dollar cap, with a cap on the total.

The task text is the placement rules this tool follows (`docs/labelling.md`), so the baseline gets
the same rules, including which types are folded. It is told that style is not scored.

This module makes no call by itself. `evals/baseline/run_llm_only.py` does.
"""

from __future__ import annotations

import json
import math
import subprocess
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

MODEL = "claude-sonnet-5-5"
TOTAL_CAP_USD = 3.00
TIMEOUT_SECONDS = 900
SYSTEM_PROMPT = "You are a careful assistant that writes draw.io files."

PREAMBLE = """\
You are given an AWS CloudFormation template. Draw it as a draw.io architecture diagram and reply \
with the diagram file only.

Output format
- Reply with one uncompressed draw.io file and nothing else: an <mxfile> element holding one \
<diagram>, which holds an <mxGraphModel> with a <root>. No markdown fences and no text before or \
after the file.
- Start the root with <mxCell id="0"/> and <mxCell id="1" parent="0"/>.
- Style is not scored. Use plain styles and keep the file short.
- Give every box a geometry (x, y, width, height). No two boxes may overlap, except that a box may \
lie inside the frame it belongs to.

What to draw
- One box for every resource that is not folded (the folded types are listed below). The label of \
the box is exactly the resource's logical ID, on one line, with nothing else in it.
- Frames are boxes too. Draw each VPC and each subnet of the template, and each availability zone \
the rules name, as a box labelled with exactly its name: the logical ID for a VPC or a subnet, and \
the availability zone name for a zone. Put every box inside the frames of its chain, so that its \
centre lies inside them, and nest the frames: a subnet inside its availability zone inside its VPC.
- Do not draw account or region frames.
- Draw an arrow (an edge with a source and a target) from one box to another when the first refers \
to the second, as described under Arrows. Arrows run between boxes, never to a frame.
- Draw nothing for a folded resource. A type that the rules do not list is drawn as a plain box.
- Where the rules say a resource sits outside every frame, draw it outside every frame.

The rules below are the same rules your answer will be checked against. In them, "the tool" means \
you, and a note about a legend or about "not checked" can be left out.
"""

_CHAIN_START, _CHAIN_STOP = "## The chain", "## What is drawn with a shape"
_ARROWS_START, _ARROWS_STOP = "## Arrows", "## Conditions and cycles"


def _between(text: str, start: str, stop: str) -> str:
    first = text.index(start)
    return text[first : text.index(stop, first)].rstrip() + "\n"


def task_text(labelling: str) -> str:
    """The task text: the preamble and the placement, folding and arrow rules of `labelling.md`."""
    rules = _between(labelling, _CHAIN_START, _CHAIN_STOP)
    arrows = _between(labelling, _ARROWS_START, _ARROWS_STOP)
    return f"{PREAMBLE}\n{rules}\n{arrows}"


def prompt_for(task: str, template: str) -> str:
    return f"{task}\nTemplate\n\n```\n{template.rstrip()}\n```\n"


def extract(reply: str) -> str | None:
    """The `<mxfile>` element in the reply, or None. Text around it is dropped."""
    first = reply.find("<mxfile")
    last = reply.rfind("</mxfile>")
    if first < 0 or last < first:
        return None
    return reply[first : last + len("</mxfile>")] + "\n"


@dataclass
class Reply:
    ok: bool = False
    text: str = ""
    cost_usd: float = 0.0
    subtype: str = ""
    error: str = ""
    usage: dict[str, int] = field(default_factory=dict)
    model: str = ""
    duration_ms: int = 0


def parse_output(stdout: str) -> Reply:
    """Read the JSON that `claude -p --output-format json` prints."""
    try:
        data: Any = json.loads(stdout)
    except json.JSONDecodeError:
        return Reply(error="the output was not JSON")
    if isinstance(data, list):
        results = [item for item in data if isinstance(item, dict) and item.get("type") == "result"]
        data = results[-1] if results else {}
    if not isinstance(data, dict) or not data:
        return Reply(error="the output held no result")
    raw_usage = data.get("usage")
    usage: dict[str, Any] = raw_usage if isinstance(raw_usage, dict) else {}
    used = {
        "input_tokens": int(usage.get("input_tokens", 0)),
        "output_tokens": int(usage.get("output_tokens", 0)),
        "cache_creation_input_tokens": int(usage.get("cache_creation_input_tokens", 0)),
        "cache_read_input_tokens": int(usage.get("cache_read_input_tokens", 0)),
    }
    raw_models = data.get("modelUsage")
    models: dict[str, Any] = raw_models if isinstance(raw_models, dict) else {}
    return Reply(
        ok=data.get("is_error") is False and isinstance(data.get("result"), str),
        text=str(data.get("result") or ""),
        cost_usd=float(data.get("total_cost_usd") or 0.0),
        subtype=str(data.get("subtype") or ""),
        error="" if data.get("is_error") is False else str(data.get("subtype") or "error"),
        usage=used,
        model=", ".join(sorted(models)),
        duration_ms=int(data.get("duration_ms") or 0),
    )


def command(claude: str, cap_usd: float) -> list[str]:
    """The clean-session command. `--bare` is not used: it skips the login."""
    return [
        claude,
        "-p",
        "--model",
        MODEL,
        "--output-format",
        "json",
        "--tools",
        "",
        "--strict-mcp-config",
        "--setting-sources",
        "project",
        "--disable-slash-commands",
        "--no-session-persistence",
        "--system-prompt",
        SYSTEM_PROMPT,
        "--max-budget-usd",
        f"{cap_usd:.2f}",
    ]


def environment(base: Mapping[str, str]) -> dict[str, str]:
    """The environment for the call: the login, never an API key, and no connectors or memory."""
    env = {k: v for k, v in base.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
    env["ENABLE_CLAUDEAI_MCP_SERVERS"] = "false"
    env["CLAUDE_CODE_DISABLE_AUTO_MEMORY"] = "1"
    return env


Runner = Callable[..., "subprocess.CompletedProcess[str]"]


def call(
    claude: str,
    prompt: str,
    cap_usd: float,
    cwd: str,
    base_env: Mapping[str, str],
    runner: Runner = subprocess.run,
) -> Reply:
    """Make one call in an empty folder. A failure to run comes back as an error, not a raise."""
    try:
        done = runner(
            command(claude, cap_usd),
            input=prompt,
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SECONDS,
            cwd=cwd,
            env=environment(base_env),
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return Reply(error=f"could not run claude ({type(error).__name__})")
    reply = parse_output(done.stdout)
    if done.returncode != 0 and not reply.error:
        reply.ok = False
        reply.error = f"claude exited {done.returncode}"
    return reply


def spent(calls: list[dict[str, Any]]) -> float:
    return round(sum(float(entry.get("cost_usd", 0.0)) for entry in calls), 6)


def next_cap(already: float, per_call: float, total: float = TOTAL_CAP_USD) -> float | None:
    """The cap for the next call, or None when the total is used up. Never above what is left."""
    left = math.floor((total - already) * 100) / 100
    if left < 0.02:
        return None
    return min(per_call, left)
