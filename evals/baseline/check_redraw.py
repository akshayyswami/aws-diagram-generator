"""Redraw the held-out stacks with the tool as it is now and compare with the first run.

    uv run python evals/baseline/check_redraw.py

Needs Graphviz at the version frozen before the held-out run. It draws each held-out stack into a
temporary folder with the same command as the first run (`--layout dot`), compares the bytes with
the files of the first run in `baseline/runs/tool/`, and writes `baseline/heldout-redraw.json` with
the hash of every tool source file. CI does not run this: it checks that the record belongs to the
tool as it is. Run it again after any change to `src/`. It reads no held-out label.
"""

from __future__ import annotations

import datetime
import json
import sys
import tempfile
from pathlib import Path

EVALS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EVALS))

import measure  # noqa: E402
from harness import freeze  # noqa: E402

from aws_diagram_generator.adapters import draw, graphviz  # noqa: E402

ROOT = EVALS.parent
BASELINE = EVALS / "baseline"
FROZEN = BASELINE / "frozen-before-heldout.json"
RECORD = BASELINE / "heldout-redraw.json"


def main() -> int:
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
    if graphviz.version() != frozen["graphviz"]:
        print("refused: Graphviz is not the frozen version", file=sys.stderr)
        return 2
    labels, problems = measure.load_labels(EVALS / "labels")
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 2
    stacks = sorted(str(lab["stack"]) for lab in labels if lab.get("split") == "heldout")
    first = {s: (BASELINE / "runs" / "tool" / f"{s}.drawio").read_bytes() for s in stacks}
    again: dict[str, bytes] = {}
    with tempfile.TemporaryDirectory() as folder:
        for stack in stacks:
            target = Path(folder) / f"{stack}.drawio"
            result = draw.draw(
                EVALS / "fixtures" / "stacks" / f"{stack}.yaml", target, layout="dot"
            )
            if result.exit_code == 0 and target.is_file():
                again[stack] = target.read_bytes()
    rows = freeze.redraw_rows(first, again)
    record = {
        "date": datetime.datetime.now(datetime.UTC).date().isoformat(),
        "graphviz": graphviz.version(),
        "meaning": (
            "the held-out stacks drawn again by the tool as it is on this date, compared with the "
            "files of the first held-out run"
        ),
        "tool_files": {k: v for k, v in freeze.hashes(ROOT).items() if k.startswith("src/")},
        "files": rows,
    }
    RECORD.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    same = sum(1 for row in rows.values() if row["identical"])
    print(f"{same} of {len(rows)} held-out drawings are byte-identical to the first run")
    return 0 if same == len(rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
