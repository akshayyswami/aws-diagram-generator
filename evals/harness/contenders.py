"""Score every recorded contender again, from its recorded files, on every run.

A contender is a record `baseline/<name>.json` with a `calls` list. Each call names a stack, the
split it belongs to and the recorded drawing (`file`, relative to `baseline/`, or null when the
run gave no file). The drawings sit in `baseline/runs/<name>/`. Nothing here runs a contender:
the model and cfn-diagram are run once, by their own scripts, and CI reads what they left.

A contender that was not run on a split has null for it, never 0. A run that gave no readable
file scores no resource (see `harness.score`).
"""

from __future__ import annotations

import json
from pathlib import Path, PurePosixPath
from typing import Any

from harness import score

BASELINE = "baseline"
RUNS = "runs"
CONTENDERS = ("cfn-diagram", "llm-only", "tool")
SPLITS = ("dev", "heldout")


def _read(evals: Path, name: str, file: str | None) -> tuple[bytes | None, str, str | None]:
    """The bytes of a recorded file, why there are none, and a problem with the record."""
    if file is None:
        return None, "the run gave no file", None
    relative = PurePosixPath(file)
    allowed = PurePosixPath(RUNS) / name
    if relative.is_absolute() or ".." in relative.parts or relative.parent != allowed:
        return None, "the recorded path was refused", f"{name}: {file} leaves {allowed}"
    path = evals / BASELINE / relative
    try:
        return path.read_bytes(), "", None
    except OSError:
        return None, "the recorded file is missing", f"{name}: {file} is missing"


def _summary(result: score.FileScore) -> dict[str, Any]:
    return {
        "labelled": result.labelled,
        "correct": result.correct,
        "correct_no_az": result.correct_no_az,
        "missing": len(result.missing),
        "misplaced": len(result.misplaced),
        "invented": len(result.invented),
        "frames": result.frames,
        "holding": result.holding,
        "arrows": result.arrows,
        "overlaps": result.overlaps,
        "crossings": result.crossings,
        "readable": result.readable,
    }


def _one(
    evals: Path, name: str, labels: dict[str, dict[str, Any]]
) -> tuple[dict[str, Any] | None, list[str], list[str]]:
    record_path = evals / BASELINE / f"{name}.json"
    if not record_path.is_file():
        return None, [], []
    problems: list[str] = []
    notes: list[str] = []
    try:
        record = json.loads(record_path.read_text(encoding="utf-8"))
        calls = record["calls"]
        if not isinstance(calls, list):
            raise TypeError("calls is not a list")
    except (OSError, ValueError, KeyError, TypeError) as error:
        return None, [f"baseline/{name}.json: cannot read ({type(error).__name__})"], []
    per_split: dict[str, list[score.FileScore]] = {split: [] for split in SPLITS}
    by_stack: dict[str, Any] = {}
    listed: set[str] = set()
    for call in sorted(calls, key=lambda item: str(item.get("stack"))):
        stack = str(call.get("stack"))
        label = labels.get(stack)
        if label is None:
            problems.append(f"{name}: {stack} has no label file")
            continue
        if stack in by_stack:
            problems.append(f"{name}: {stack} is recorded twice")
            continue
        file = call.get("file")
        data, reason, problem = _read(evals, name, file)
        if problem:
            problems.append(problem)
        if file:
            listed.add(PurePosixPath(file).name)
        stop = str(call.get("stop") or "")
        why = reason if stop in ("", "success") else f"{reason} ({stop})"
        result = score.score_file(data, label, reason=why)
        per_split[str(label["split"])].append(result)
        by_stack[stack] = _summary(result)
        if label["split"] == "dev" and (result.misplaced or result.missing or not result.readable):
            notes.append(
                f"{name}: {stack}: missing {result.missing}, misplaced {result.misplaced}"
                + ("" if result.readable else f", unreadable: {result.reason}")
            )
    folder = evals / BASELINE / RUNS / name
    if folder.is_dir():
        problems.extend(
            f"{name}: {path.name} is not listed in baseline/{name}.json"
            for path in sorted(folder.glob("*.drawio"))
            if path.name not in listed
        )
    entry: dict[str, Any] = {
        "runs": len(by_stack),
        "by_stack": by_stack,
        **{split: score.totals(items) if items else None for split, items in per_split.items()},
    }
    for key in ("model", "spent_usd", "date", "version"):
        if key in record:
            entry[key] = record[key]
    return entry, problems, notes


def collect(
    evals: Path, labels: list[dict[str, Any]]
) -> tuple[dict[str, Any], list[str], list[str]]:
    """Results for every recorded contender, the problems with the records, and dev notes."""
    by_label = {str(label["stack"]): label for label in labels}
    results: dict[str, Any] = {}
    problems: list[str] = []
    notes: list[str] = []
    for name in CONTENDERS:
        entry, found, said = _one(evals, name, by_label)
        problems.extend(found)
        notes.extend(said)
        if entry is not None:
            results[name] = entry
    return results, problems, notes
