"""Run the tool on every stack of a split and record the drawings. CI never runs this.

    uv run python evals/baseline/run_tool.py --split dev
    uv run python evals/baseline/run_tool.py --split heldout      (once, after record_freeze.py)

The tool is run as it ships: `draw --layout dot`, no account or region frame. The dev run may be
repeated, and replaces the dev drawings. The held-out run happens once: it needs the freeze record,
refuses if the tool or the scorer is not the frozen one, and refuses if a held-out run is already
recorded. A stack that the tool refuses or crashes on is recorded as that, with no file.
"""

from __future__ import annotations

import argparse
import datetime
import json
import sys
from pathlib import Path
from typing import Any

EVALS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EVALS))

import measure  # noqa: E402
from harness import freeze  # noqa: E402

from aws_diagram_generator import __version__  # noqa: E402
from aws_diagram_generator.adapters import draw, graphviz  # noqa: E402

ROOT = EVALS.parent
BASELINE = EVALS / "baseline"
RECORD = BASELINE / "tool.json"
RUNS = BASELINE / "runs" / "tool"
FROZEN = BASELINE / "frozen-before-heldout.json"


def run_one(stack: str, split: str) -> dict[str, Any]:
    source = EVALS / "fixtures" / "stacks" / f"{stack}.yaml"
    target = RUNS / f"{stack}.drawio"
    target.unlink(missing_ok=True)
    entry: dict[str, Any] = {"stack": stack, "split": split, "file": None, "stop": "", "notes": []}
    try:
        result = draw.draw(source, target, layout="dot")
    except Exception as error:
        entry["stop"] = f"crashed: {type(error).__name__}"
        return entry
    entry["notes"] = list(result.messages)
    if result.exit_code == 0 and target.is_file():
        entry["file"] = f"runs/tool/{stack}.drawio"
        entry["stop"] = "success"
    else:
        entry["stop"] = f"exit {result.exit_code}"
    return entry


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("dev", "heldout"), required=True)
    args = parser.parse_args(argv)

    record: dict[str, Any] = json.loads(RECORD.read_text()) if RECORD.is_file() else {"calls": []}
    if args.split == "heldout":
        if not FROZEN.is_file():
            print("refused: record the freeze first (record_freeze.py)", file=sys.stderr)
            return 2
        frozen = json.loads(FROZEN.read_text())
        moved = freeze.differences(frozen["files"], freeze.hashes(ROOT))
        if moved:
            print(
                "refused: the tool is not the frozen one:\n  " + "\n  ".join(moved), file=sys.stderr
            )
            return 2
        if any(call["split"] == "heldout" for call in record["calls"]):
            print("refused: the first held-out run is already recorded", file=sys.stderr)
            return 2
        if graphviz.version() != frozen["graphviz"]:
            print("refused: Graphviz is not the frozen version", file=sys.stderr)
            return 2

    labels, problems = measure.load_labels(EVALS / "labels")
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 2
    wanted = sorted(str(lab["stack"]) for lab in labels if lab.get("split") == args.split)
    RUNS.mkdir(parents=True, exist_ok=True)
    kept = [call for call in record["calls"] if call["split"] != args.split]
    fresh = [run_one(stack, args.split) for stack in wanted]
    record.update(
        {
            "calls": sorted(kept + fresh, key=lambda call: (call["split"], call["stack"])),
            "version": __version__,
            "graphviz": graphviz.version(),
            "command": "aws-diagram-generator draw STACK --layout dot",
            "settings": "no account frame, no region frame, top-to-bottom dot layout",
        }
    )
    record[f"{args.split}_run_on"] = datetime.datetime.now(datetime.UTC).date().isoformat()
    RECORD.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    for call in fresh:
        print(f"{call['stack']}: {call['stop']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
