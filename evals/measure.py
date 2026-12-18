"""Print ONE JSON object holding every number the README quotes.

M0 state: nothing is measured yet, and this script says so. It reads the two files the later
milestones are scored against, checks that they are well-formed, and counts them:

* faults.yaml: the planted faults, in pairs (must_catch and must_allow).
* labels/*.yaml: the hand-written truth for each stack (which frame each resource belongs in).

M1 adds the parser and scores containment against the labels. M2 adds the layout and scores
overlaps and edge crossings from the real .drawio file. M3 adds the baselines.

The rules do not change:

* Deterministic. Same inputs, same output. No timestamps, no network, no live model calls.
* One JSON object on stdout, nothing else. `make evals` redirects it to results/latest.json.
* Fail closed. Exit non-zero if a file is malformed, a must_catch has no must_allow partner,
  or a number falls below its floor. Never print a good-looking number to cover a failure.
* Anything that needs a live model is recorded once under evals/baseline/ with the model id and
  the date, and read from there. CI does not re-run it.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import yaml

EVALS = Path(__file__).resolve().parent

# Floors for the headline numbers. A real drop trips CI; ordinary noise does not.
# Empty in M0 because nothing is measured. The fault matrix has no floor: it must be perfect.
FLOORS: dict[str, float] = {}

FAULT_KEYS = ("id", "pair", "input", "expect", "reason")
SPLITS = ("dev", "heldout")


def load_faults(path: Path) -> tuple[list[dict[str, Any]], list[str]]:
    """Return every planted fault (with its side added as `side`) and the problems found."""
    problems: list[str] = []
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        return [], [f"{path.name}: cannot read ({exc})"]
    if not isinstance(data, dict):
        return [], [f"{path.name}: expected a mapping with must_catch and must_allow"]

    entries: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    sides: dict[str, set[str]] = {}
    for side in ("must_catch", "must_allow"):
        items = data.get(side)
        if not isinstance(items, list):
            problems.append(f"{path.name}: {side} must be a list")
            continue
        for index, item in enumerate(items):
            where = f"{path.name}: {side}[{index}]"
            if not isinstance(item, dict):
                problems.append(f"{where}: expected a mapping")
                continue
            missing = [key for key in FAULT_KEYS if not item.get(key)]
            if missing:
                problems.append(f"{where}: missing {', '.join(missing)}")
                continue
            fault_id = str(item["id"])
            if fault_id in seen_ids:
                problems.append(f"{where}: duplicate id {fault_id}")
            seen_ids.add(fault_id)
            if not isinstance(item["expect"], dict):
                problems.append(f"{where}: expect must be a mapping")
            sides.setdefault(str(item["pair"]), set()).add(side)
            entries.append({**item, "side": side})

    for pair, present in sorted(sides.items()):
        if present != {"must_catch", "must_allow"}:
            problems.append(f"{path.name}: pair {pair} needs one must_catch and one must_allow")
    return entries, problems


def load_labels(directory: Path) -> tuple[list[dict[str, Any]], list[str]]:
    """Return the label files and the problems found. A missing folder means no labels yet."""
    if not directory.is_dir():
        return [], []
    labels: list[dict[str, Any]] = []
    problems: list[str] = []
    for path in sorted(directory.glob("*.yaml")):
        name = path.name
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError) as exc:
            problems.append(f"labels/{name}: cannot read ({exc})")
            continue
        if not isinstance(data, dict) or not isinstance(data.get("resources"), dict):
            problems.append(f"labels/{name}: expected `stack`, `split` and a `resources` mapping")
            continue
        if data.get("split") not in SPLITS:
            problems.append(f"labels/{name}: split must be one of {', '.join(SPLITS)}")
            continue
        bad = _bad_resources(data["resources"])
        problems.extend(f"labels/{name}: {message}" for message in bad)
        if not bad:
            labels.append(data)
    return labels, problems


def _bad_resources(resources: dict[Any, Any]) -> list[str]:
    """Each resource is drawn (a container chain, [] for region level) or folded (a reason)."""
    problems: list[str] = []
    for logical_id, spec in sorted(resources.items(), key=lambda pair: str(pair[0])):
        if not isinstance(spec, dict) or not spec.get("type"):
            problems.append(f"{logical_id}: needs a `type`")
            continue
        drawn = "container" in spec
        folded = "folded" in spec
        if drawn == folded:
            problems.append(
                f"{logical_id}: give either `container` or `folded`, not both or neither"
            )
        elif drawn and not (
            isinstance(spec["container"], list)
            and all(isinstance(c, str) for c in spec["container"])
        ):
            problems.append(f"{logical_id}: container must be a list of frame names")
        elif folded and not (isinstance(spec["folded"], str) and spec["folded"]):
            problems.append(f"{logical_id}: folded needs a reason")
    return problems


def measure(evals: Path = EVALS) -> tuple[dict[str, object], list[str]]:
    """Return every figure the README quotes and the problems that should fail the run."""
    faults, problems = load_faults(evals / "faults.yaml")
    labels, label_problems = load_labels(evals / "labels")
    problems.extend(label_problems)

    drawn = sum(1 for lab in labels for spec in lab["resources"].values() if "container" in spec)
    folded = sum(1 for lab in labels for spec in lab["resources"].values() if "folded" in spec)
    results: dict[str, object] = {
        "fault_pairs": len({fault["pair"] for fault in faults}),
        "faults_declared": len(faults),
        "faults_with_fixture": sum(1 for fault in faults if (evals / fault["input"]).exists()),
        "faults_run": 0,
        "resources_drawn_labeled": drawn,
        "resources_folded_labeled": folded,
        "stacks_heldout": sum(1 for lab in labels if lab["split"] == "heldout"),
        "stacks_labeled": len(labels),
        "status": "M0: structure only. No parser or layout yet, so no figure is measured.",
    }
    return results, problems


def violations(results: dict[str, object]) -> list[str]:
    """Return a message for every floor that is not met."""
    problems: list[str] = []
    for key, floor in FLOORS.items():
        value = results.get(key)
        if not isinstance(value, (int, float)) or value < floor:
            problems.append(f"{key}={value!r} is below its floor {floor}")
    return problems


def main() -> int:
    results, problems = measure()
    problems.extend(violations(results))
    for problem in problems:
        print(f"evals: {problem}", file=sys.stderr)
    print(json.dumps(results, indent=2, sort_keys=True))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
