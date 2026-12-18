"""Record the freeze: hashes of the tool, the scorer, the task text and the rules page.

    uv run python evals/baseline/record_freeze.py

Run this once, after the last change made with the dev stacks in view and before any held-out run.
It refuses to overwrite an existing record, so the freeze cannot be moved after a result is seen.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import sys
from pathlib import Path

EVALS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EVALS))

from harness import freeze  # noqa: E402

from aws_diagram_generator import __version__  # noqa: E402
from aws_diagram_generator.adapters import graphviz  # noqa: E402

ROOT = EVALS.parent
RECORD = EVALS / "baseline" / "frozen-before-heldout.json"


def main() -> int:
    if RECORD.exists():
        print(f"refused: {RECORD.name} exists, and a freeze is not moved", file=sys.stderr)
        return 2
    sums = (EVALS / "heldout.SHA256SUMS").read_bytes()
    files = freeze.hashes(ROOT)
    record = {
        "frozen_on": datetime.datetime.now(datetime.UTC).date().isoformat(),
        "meaning": (
            "the tool, the scorer, the task text for the model-only baseline and the rules page "
            "as they were before the held-out stacks were run. A later change is not blind."
        ),
        "tool_version": __version__,
        "graphviz": graphviz.version(),
        "heldout_sums_sha256": hashlib.sha256(sums).hexdigest(),
        "files": files,
    }
    RECORD.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"froze {len(files)} files in {RECORD.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
