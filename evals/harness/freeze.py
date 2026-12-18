"""Hash what must not change between the freeze and the held-out run, and compare later.

The first run of the tool on the held-out stacks is the quoted figure only if the tool, the scorer,
the task text given to the model and the rules page are the ones that were frozen first. The freeze
record lists a SHA-256 for each. After the run, code moves on, and `differences` names what moved,
so a later fix is reported as "not blind" and not passed off as part of the first run.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

TOOL_DIR = Path("src") / "aws_diagram_generator"
FIXED_FILES = (
    "docs/labelling.md",
    "evals/baseline/llm-only-task.md",
    "evals/harness/cfn_diagram.py",
    "evals/harness/contenders.py",
    "evals/harness/drawfile.py",
    "evals/harness/llm_only.py",
    "evals/harness/score.py",
    "uv.lock",
)


def hashes(root: Path) -> dict[str, str]:
    """SHA-256 of every Python file of the tool and every fixed file, by path, sorted."""
    names = {
        path.relative_to(root).as_posix() for path in sorted((root / TOOL_DIR).rglob("*.py"))
    } | set(FIXED_FILES)
    found: dict[str, str] = {}
    for name in sorted(names):
        try:
            found[name] = hashlib.sha256((root / name).read_bytes()).hexdigest()
        except OSError:
            continue
    return found


def differences(frozen: dict[str, str], now: dict[str, str]) -> list[str]:
    """What changed since the freeze: one line for each file added, removed or changed."""
    found: list[str] = []
    for name in sorted(set(frozen) | set(now)):
        if name not in now:
            found.append(f"{name}: removed")
        elif name not in frozen:
            found.append(f"{name}: added")
        elif frozen[name] != now[name]:
            found.append(f"{name}: changed")
    return found


def redraw_rows(first: dict[str, bytes], again: dict[str, bytes]) -> dict[str, dict[str, object]]:
    """For each stack, whether the tool as it is now draws the same bytes as the first run."""
    rows: dict[str, dict[str, object]] = {}
    for stack in sorted(first):
        before = hashlib.sha256(first[stack]).hexdigest()
        after = hashlib.sha256(again[stack]).hexdigest() if stack in again else None
        rows[stack] = {
            "first_run_sha256": before,
            "redrawn_sha256": after,
            "identical": before == after,
        }
    return rows
