"""Run the M2 layout bake-off on the dev stacks and print one JSON object.

    uv run python evals/bakeoff/run.py [--out DIR] [--seeds 0,1,777] [--only grid,dot-tb] [--record]

Every contender draws every dev stack. The files are read back and measured by `harness.drawfile`.
A contender whose tool is missing is reported as unavailable, never scored as zero. Determinism is
checked by running the whole draw again in fresh interpreters under several PYTHONHASHSEED values:
the digests must all be equal.

Needs Graphviz on the PATH for the dot contenders, and node plus the elkjs folder in ELKJS_DIR for
the elk ones. Nothing here is run in CI. `--record` writes `evals/baseline/layout-bakeoff.json`
(tool versions, date, every contender's numbers and the winner), which `measure.py` reads.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import subprocess
import sys
from pathlib import Path

EVALS = Path(__file__).resolve().parents[1]
if str(EVALS) not in sys.path:
    sys.path.insert(0, str(EVALS))

import measure  # noqa: E402
from harness import layouts, render, winner  # noqa: E402

RECORD = EVALS / "baseline" / "layout-bakeoff.json"
RULE = (
    "Eligible: no structural problem, every box as in the IR, no cut-off title, equal bytes over "
    "runs and hash seeds. Lowest overlaps plus crossings wins; a tie goes to fewer system "
    "dependencies, then the smaller page, then the name."
)


def _tool_versions() -> dict[str, str]:
    found: dict[str, str] = {}
    for name, argv in (("dot", ["dot", "-V"]), ("node", ["node", "--version"])):
        try:
            done = subprocess.run(  # noqa: S603  (fixed argv, no shell)
                argv, capture_output=True, text=True, timeout=30, check=False
            )
            found[name] = (done.stdout or done.stderr).strip()
        except (OSError, subprocess.TimeoutExpired):
            found[name] = "not found"
    home = os.environ.get("ELKJS_DIR")
    if home and (Path(home) / "package.json").is_file():
        meta = json.loads((Path(home) / "package.json").read_text(encoding="utf-8"))
        found["elkjs"] = f"{meta.get('version', '?')} ({meta.get('license', '?')})"
    else:
        found["elkjs"] = "not found"
    return found


def run_one(name: str, out: Path | None) -> dict[str, object]:
    labels, _ = measure.load_labels(EVALS / "labels")
    stacks = render.dev_stack_paths(labels, EVALS)
    results = render.draw_dev(stacks, layouts.CONTENDERS[name], out)
    return {
        **render.totals(results),
        "digest": render.digest(results),
        "bad": {r.stack: r.problems + r.unfaithful for r in results if r.problems or r.unfaithful},
    }


def _in_fresh_interpreter(name: str, seed: str, out: Path | None) -> dict[str, object]:
    env = {**os.environ, "PYTHONHASHSEED": seed}
    argv = [sys.executable, str(Path(__file__)), "--child", name]
    if out is not None:
        argv += ["--out", str(out)]
    done = subprocess.run(  # noqa: S603  (our own script, fixed argv, no shell)
        argv, capture_output=True, text=True, timeout=600, check=False, env=env
    )
    if done.returncode != 0:
        raise layouts.UnavailableError(
            done.stderr.strip().splitlines()[-1] if done.stderr else "failed"
        )
    result: dict[str, object] = json.loads(done.stdout)
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, help="write each contender's files under this folder")
    parser.add_argument("--seeds", default="0,1,777")
    parser.add_argument("--only", default="")
    parser.add_argument(
        "--record", action="store_true", help=f"write {RECORD.name} under baseline/"
    )
    parser.add_argument("--child", default="", help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.child:
        out = args.out
        print(json.dumps(run_one(args.child, out), sort_keys=True))
        return 0

    chosen = [c for c in args.only.split(",") if c] or list(layouts.CONTENDERS)
    seeds = [s for s in args.seeds.split(",") if s]
    table: dict[str, object] = {}
    for name in chosen:
        runs: list[dict[str, object]] = []
        try:
            for seed in seeds:
                folder = None
                if args.out is not None:
                    folder = args.out / name
                    folder.mkdir(parents=True, exist_ok=True)
                runs.append(_in_fresh_interpreter(name, seed, folder))
        except layouts.UnavailableError as error:
            table[name] = {"unavailable": str(error)}
            continue
        first = runs[0]
        table[name] = {
            **{k: v for k, v in first.items() if k not in ("digest", "bad")},
            "dependencies": winner.dependencies(name),
            "identical_bytes": len({str(run["digest"]) for run in runs}) == 1,
        }
        if first["bad"]:
            table[name]["bad"] = first["bad"]  # type: ignore[index]
    report: dict[str, object] = {
        "contenders": table,
        "rule": RULE,
        "seeds": seeds,
        "tools": _tool_versions(),
    }
    try:
        report["winner"] = winner.choose(table)  # type: ignore[arg-type]
    except ValueError as error:
        print(f"bakeoff: {error}", file=sys.stderr)
        return 1
    if args.record:
        if args.only:
            print("bakeoff: --record needs every contender, not --only", file=sys.stderr)
            return 2
        report["recorded"] = datetime.datetime.now(tz=datetime.UTC).date().isoformat()
        report["command"] = "uv run python evals/bakeoff/run.py --record"
        RECORD.parent.mkdir(exist_ok=True)
        RECORD.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
