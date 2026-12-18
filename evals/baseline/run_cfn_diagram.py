"""Run cfn-diagram once per stack and record it. CI never runs this.

    uv run python evals/baseline/run_cfn_diagram.py --install DIR --split dev
    uv run python evals/baseline/run_cfn_diagram.py --install DIR --split heldout   (once, frozen)

DIR is a folder outside this repository where `@mhlabs/cfn-diagram` 1.1.40 was installed with
`npm install --ignore-scripts`. Only its `draw.io` command runs (see `harness/cfn_diagram.py`), on
the public fixture templates, with no AWS variable in the environment. The drawings and a record
(`baseline/cfn-diagram.json`: pinned version, settings, install size) are kept. The dev run may be
repeated. The held-out run needs the freeze record and happens once.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

EVALS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EVALS))

import measure  # noqa: E402
from harness import cfn_diagram, freeze  # noqa: E402

ROOT = EVALS.parent
BASELINE = EVALS / "baseline"
RECORD = BASELINE / "cfn-diagram.json"
RUNS = BASELINE / "runs" / "cfn-diagram"
FROZEN = BASELINE / "frozen-before-heldout.json"


def install_stats(install: Path) -> dict[str, int]:
    modules = install / "node_modules"
    packages = sum(
        1
        for path in modules.rglob("package.json")
        if path.parent.parent.name == "node_modules"
        or (
            path.parent.parent.name.startswith("@")
            and path.parent.parent.parent.name == "node_modules"
        )
    )
    size = sum(path.lstat().st_size for path in modules.rglob("*") if path.is_file())
    return {"installed_packages": packages, "installed_bytes": size}


def run_one(install: Path, stack: str, split: str, sandbox: bool) -> dict[str, Any]:
    template = (EVALS / "fixtures" / "stacks" / f"{stack}.yaml").resolve()
    index_js = install / "node_modules" / "@mhlabs" / "cfn-diagram" / "index.js"
    entry: dict[str, Any] = {"stack": stack, "split": split, "file": None, "stop": "", "notes": []}
    with tempfile.TemporaryDirectory() as out_name, tempfile.TemporaryDirectory() as home_name:
        out_dir, home_dir = Path(out_name).resolve(), Path(home_name).resolve()
        target = out_dir / f"{stack}.drawio"
        profile: Path | None = None
        if sandbox:
            profile = home_dir.parent / f"{home_dir.name}.sb"
            profile.write_text(cfn_diagram.sandbox_profile(out_dir, home_dir), encoding="utf-8")
        words = cfn_diagram.wrap(
            cfn_diagram.command(shutil.which("node") or "node", str(index_js), template, target),
            profile,
        )
        try:
            done = subprocess.run(  # noqa: S603 - fixed arguments, a local template, no shell
                words,
                capture_output=True,
                text=True,
                timeout=cfn_diagram.TIMEOUT_SECONDS,
                cwd=out_dir,
                env=cfn_diagram.environment(os.environ["PATH"], str(home_dir)),
                check=False,
            )
        except subprocess.TimeoutExpired:
            entry["stop"] = "timeout"
            return entry
        finally:
            if profile is not None:
                profile.unlink(missing_ok=True)
        entry["notes"] = [line for line in (done.stdout + done.stderr).splitlines() if line][:5]
        if done.returncode != 0:
            entry["stop"] = f"exit {done.returncode}"
        elif not target.is_file() or target.stat().st_size == 0:
            entry["stop"] = "no output"
        else:
            shutil.copyfile(target, RUNS / f"{stack}.drawio")
            entry["file"] = f"runs/cfn-diagram/{stack}.drawio"
            entry["stop"] = "success"
    return entry


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", type=Path, required=True)
    parser.add_argument("--split", choices=("dev", "heldout"), required=True)
    args = parser.parse_args(argv)

    package = args.install / "node_modules" / "@mhlabs" / "cfn-diagram" / "package.json"
    try:
        installed = json.loads(package.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        print("refused: cfn-diagram is not installed in that folder", file=sys.stderr)
        return 2
    if (
        installed.get("name") != cfn_diagram.PACKAGE
        or installed.get("version") != cfn_diagram.VERSION
    ):
        print(f"refused: expected {cfn_diagram.PACKAGE} {cfn_diagram.VERSION}", file=sys.stderr)
        return 2

    record: dict[str, Any] = json.loads(RECORD.read_text()) if RECORD.is_file() else {"calls": []}
    if args.split == "heldout":
        if not FROZEN.is_file():
            print("refused: record the freeze first (record_freeze.py)", file=sys.stderr)
            return 2
        if any(call["split"] == "heldout" for call in record["calls"]):
            print("refused: the held-out run is already recorded", file=sys.stderr)
            return 2
        moved = freeze.differences(json.loads(FROZEN.read_text())["files"], freeze.hashes(ROOT))
        if moved:
            print(
                "refused: the scorer is not the frozen one:\n  " + "\n  ".join(moved),
                file=sys.stderr,
            )
            return 2

    labels, problems = measure.load_labels(EVALS / "labels")
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 2
    wanted = sorted(str(lab["stack"]) for lab in labels if lab.get("split") == args.split)
    sandbox = shutil.which("sandbox-exec") is not None
    RUNS.mkdir(parents=True, exist_ok=True)
    kept = [call for call in record["calls"] if call["split"] != args.split]
    fresh = [run_one(args.install, stack, args.split, sandbox) for stack in wanted]
    node_path = shutil.which("node") or "node"
    node = subprocess.run(  # noqa: S603 - fixed arguments, no shell
        [node_path, "--version"], capture_output=True, text=True, check=False
    ).stdout.strip()
    record.update(
        {
            "calls": sorted(kept + fresh, key=lambda call: (call["split"], call["stack"])),
            "package": cfn_diagram.PACKAGE,
            "version": cfn_diagram.VERSION,
            "source": "registry.npmjs.org, installed with npm install --ignore-scripts",
            "licence_on_npm": installed.get("license"),
            "node": node,
            "platform": platform.platform(),
            "command": "node index.js draw.io -c -t TEMPLATE -o OUTPUT",
            "settings": (
                "the draw.io command only, CI mode, one local template at a time, an empty home "
                "folder, no AWS variables, no stack name or CDK option, default resource filter"
            ),
            "sandbox": "macOS sandbox-exec: network denied, writes only in the output folder"
            if sandbox
            else "none",
            **install_stats(args.install),
        }
    )
    record[f"{args.split}_run_on"] = datetime.datetime.now(datetime.UTC).date().isoformat()
    RECORD.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    for call in fresh:
        print(f"{call['stack']}: {call['stop']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
