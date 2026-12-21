"""Print ONE JSON object holding every number the README quotes.

M1 state: the parser, the IR and containment exist, so three things are measured:

* faults.yaml: every planted fault is run against the tool, in pairs (must_catch and must_allow).
  A miss in either direction, a missing fixture or a key the runner does not know exits 1.
* labels/*.yaml: the hand-written truth for each stack (which frames each resource sits in). The
  dev stacks are parsed and scored against it. The held-out stacks are not parsed here: they are
  frozen with checksums in heldout.SHA256SUMS, and this script only checks that they have not
  changed. They are scored for the first time in M3.
* resources_unaccounted: every resource in a template must be drawn, generic or folded. Any other
  count than 0 exits 1.

M2 state: the dev stacks are also drawn, and overlaps and arrow crossings are counted from the
real .drawio text (`harness/drawfile.py`), never from the tool's own model.

* The nested grid needs nothing installed, so it is drawn on every run and its numbers are live.
  It also checks that the record below is still current.
* The layout bake-off (grid, Graphviz dot, elkjs) needs tools that CI does not have. It is run by
  `make bakeoff` and recorded in baseline/layout-bakeoff.json with the tool versions and the date.
  The winner's numbers are read from there. When the installed Graphviz is the recorded version,
  the winner is drawn again and must match the record.

M3 adds one scorer that reads only the file (`harness/score.py`), and the contenders: the tool, the
model-only baseline and cfn-diagram. Each is run once by its own script, recorded under
baseline/ with its files, and scored again from those files here. This script runs none of them.
The dev stacks are also drawn with the grid and scored by that scorer, and its count must equal
the IR scorer's.

The rules do not change:

* Deterministic. Same inputs, same output. No timestamps, no network, no live model calls.
* One JSON object on stdout, nothing else. `make evals` redirects it to results/latest.json.
* Fail closed. Exit non-zero if a file is malformed, a fault is missed, a fixture is missing, a
  frozen file changed or a number falls below its floor. Never print a good-looking number to
  cover a failure.
* Anything that needs a live model is recorded once under evals/baseline/ with the model id and
  the date, and read from there. CI does not re-run it.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import run_trigger
import yaml
from harness import containment, contenders, drawfile, freeze, frozen, layouts, render
from harness import faults as fault_runner
from harness import score as file_score

from aws_diagram_generator.adapters import graphviz

EVALS = Path(__file__).resolve().parent
HELDOUT_SUMS = "heldout.SHA256SUMS"
RECORD = "baseline/layout-bakeoff.json"
FROZEN_RECORD = "baseline/frozen-before-heldout.json"
REDRAW_RECORD = "baseline/heldout-redraw.json"
TRIGGER_RECORD = "skill-evals/last-run.json"
E2E_RECORD = "skill-evals/last-e2e.json"
E2E_FIRST_RECORD = "skill-evals/first-e2e.json"
ROW_KEYS = ("boxes", "arrows", "overlaps", "crossings")

# Floors for the headline numbers. A real drop trips CI; ordinary noise does not.
# The fault matrix has no floor: it must be perfect.
FLOORS: dict[str, float] = {"dev_containment_share": 0.98, "dev_file_share": 0.98}

# Counts that must not rise above these. Zero means the number is a gate, not a score.
CEILINGS: dict[str, float] = {
    "dev_overlaps": 0,
    "dev_stacks_refused": 0,
    "faults_failed": 0,
    "layout_grid_cramped_titles": 0,
    "layout_grid_overlaps": 0,
    "layout_grid_problems": 0,
    "layout_grid_unfaithful": 0,
    "resources_unaccounted": 0,
}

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
                continue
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
        if data.get("stack") != path.stem:
            bad.append("`stack` must be the file name without .yaml")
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


def _load_record(path: Path) -> tuple[dict[str, Any] | None, list[str]]:
    """Read the recorded bake-off. Anything wrong with it is a problem, never a guess."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, [f"{RECORD} is missing: run `make bakeoff` and commit the record"]
    except (OSError, ValueError) as exc:
        return None, [f"{RECORD}: cannot read ({exc})"]
    if (
        not isinstance(data, dict)
        or not isinstance(data.get("winner"), str)
        or not isinstance(data.get("contenders"), dict)
    ):
        return None, [f"{RECORD}: expected `winner` and a `contenders` mapping"]
    contenders = data["contenders"]
    if data["winner"] not in contenders:
        return None, [f"{RECORD}: the winner {data['winner']} is not one of the contenders"]
    for name in sorted({"grid", data["winner"]}):
        row = contenders.get(name)
        if not isinstance(row, dict) or not all(isinstance(row.get(k), int) for k in ROW_KEYS):
            return None, [
                f"{RECORD}: contender {name} needs whole numbers for {', '.join(ROW_KEYS)}"
            ]
    return data, []


def _layout(
    evals: Path, labels: list[dict[str, Any]]
) -> tuple[dict[str, object], list[str], list[str]]:
    """Draw the dev stacks with the grid, and bring in the recorded bake-off."""
    problems: list[str] = []
    notes: list[str] = []
    stacks = render.dev_stack_paths(labels, evals)
    try:
        drawn = render.draw_dev(stacks, layouts.grid)
    except drawfile.RefusedError as exc:
        problems.append(f"a drawn file could not be read back ({exc})")
        drawn = []
    live = render.totals(drawn)
    for item in drawn:
        notes.extend(f"{item.stack}: drawing: {line}" for line in item.problems + item.unfaithful)

    results: dict[str, object] = {
        "dev_crossings": None,
        "dev_overlaps": None,
        "layout_bakeoff": {},
        "layout_contenders": 0,
        "layout_grid_arrows": live["arrows"],
        "layout_grid_boxes": live["boxes"],
        "layout_grid_cramped_titles": live["cramped_titles"],
        "layout_grid_crossings": live["crossings"],
        "layout_grid_overlaps": live["overlaps"],
        "layout_grid_problems": live["problems"],
        "layout_grid_unfaithful": live["unfaithful"],
        "layout_record_current": False,
        "layout_winner": None,
    }
    record, record_problems = _load_record(evals / RECORD)
    problems.extend(record_problems)
    if record is None:
        return results, problems, notes

    contenders: dict[str, dict[str, Any]] = record["contenders"]
    winner = record["winner"]
    results["layout_winner"] = winner
    results["layout_contenders"] = len(contenders)
    results["layout_bakeoff"] = {
        name: {k: row[k] for k in ("arrows", "crossings", "dependencies", "overlaps") if k in row}
        for name, row in sorted(contenders.items())
    }
    results["dev_overlaps"] = contenders[winner]["overlaps"]
    results["dev_crossings"] = contenders[winner]["crossings"]

    current = all(contenders["grid"][k] == live[k] for k in ROW_KEYS)
    results["layout_record_current"] = current
    if not current:
        problems.append(
            f"{RECORD} is stale: the grid now draws "
            + ", ".join(f"{live[k]} {k}" for k in ROW_KEYS)
            + " and the record says "
            + ", ".join(f"{contenders['grid'][k]} {k}" for k in ROW_KEYS)
            + ". Run `make bakeoff`."
        )

    if winner.startswith("dot"):
        recorded = (record.get("tools") or {}).get("dot")
        have = graphviz.version()
        if have is not None and have == recorded:
            again = render.totals(render.draw_dev(stacks, layouts.CONTENDERS[winner]))
            for key in ("overlaps", "crossings"):
                if again[key] != contenders[winner][key]:
                    problems.append(
                        f"{winner} now gives {again[key]} {key} and the record says "
                        f"{contenders[winner][key]}. Run `make bakeoff`."
                    )
        else:
            notes.append(
                f"dot was not re-run: installed is {have or 'none'}, the record was made with "
                f"{recorded}"
            )
    return results, problems, notes


def _frozen(evals: Path) -> tuple[dict[str, object], list[str], list[str]]:
    """Whether the tool and the scorer are still the ones frozen before the held-out run.

    A change after the freeze is allowed. It is reported, and the held-out figure is then "not
    blind" for the changed part: it was measured before the change.
    """
    results: dict[str, object] = {
        "heldout_files_changed": [],
        "heldout_files_changed_count": 0,
        "heldout_frozen_on": None,
        "heldout_scorer_unchanged": None,
        "heldout_tool_unchanged": None,
    }
    path = evals / FROZEN_RECORD
    if not path.exists():
        return results, [], []
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        files = {str(name): str(digest) for name, digest in record["files"].items()}
        results["heldout_frozen_on"] = str(record["frozen_on"])
    except (OSError, ValueError, KeyError, AttributeError):
        return results, [f"{FROZEN_RECORD} cannot be read"], []
    changed = freeze.differences(files, freeze.hashes(evals.parent))
    tool = [line for line in changed if line.startswith("src/")]
    results["heldout_files_changed"] = changed
    results["heldout_files_changed_count"] = len(changed)
    results["heldout_tool_unchanged"] = not tool
    results["heldout_scorer_unchanged"] = len(tool) == len(changed)
    notes = [
        f"not blind: {line} since the freeze on {results['heldout_frozen_on']}" for line in changed
    ]
    return results, [], notes


def _redraw(evals: Path) -> tuple[dict[str, object], list[str], list[str]]:
    """Whether the tool as it is now still draws the held-out stacks as the first run did.

    The record is made by `baseline/check_redraw.py` with Graphviz, which CI does not have. CI
    checks that the record belongs to this exact tool and that the first-run files are the ones it
    names. A tool that changed after the record was made is a problem: make the record again.
    """
    results: dict[str, object] = {
        "heldout_redraw_current": None,
        "heldout_redraw_identical": None,
        "heldout_redraw_on": None,
    }
    path = evals / REDRAW_RECORD
    if not path.exists():
        return results, [], []
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        rows: dict[str, dict[str, Any]] = record["files"]
        tool_files = {str(k): str(v) for k, v in record["tool_files"].items()}
        results["heldout_redraw_on"] = str(record["date"])
    except (OSError, ValueError, KeyError, AttributeError):
        return results, [f"{REDRAW_RECORD} cannot be read"], []

    problems: list[str] = []
    notes: list[str] = []
    now = {k: v for k, v in freeze.hashes(evals.parent).items() if k.startswith("src/")}
    current = now == tool_files
    results["heldout_redraw_current"] = current
    if not current:
        problems.append(
            f"{REDRAW_RECORD} is stale: the tool changed after it was made. "
            "Run `uv run python evals/baseline/check_redraw.py`."
        )
    for stack, row in sorted(rows.items()):
        recorded = evals / "baseline" / "runs" / "tool" / f"{stack}.drawio"
        try:
            have = hashlib.sha256(recorded.read_bytes()).hexdigest()
        except OSError:
            have = None
        if have != row.get("first_run_sha256"):
            problems.append(f"{stack}: the first run file is not the one {REDRAW_RECORD} names")
    different = sorted(stack for stack, row in rows.items() if not row.get("identical"))
    results["heldout_redraw_identical"] = bool(rows) and not different
    notes.extend(
        f"not blind: the tool now draws {stack} differently from the first held-out run"
        for stack in different
    )
    return results, problems, notes


def _skill_trigger(evals: Path) -> tuple[dict[str, object], list[str]]:
    """The recorded trigger run of the skill: how many requests passed, and for which description.

    The run needs a live model, so CI reads the record and does not repeat it. A record made for
    another description than the one in `skills/` is a problem: the description was edited and the
    test was not run again.
    """
    results: dict[str, object] = {
        "skill_trigger_cases": None,
        "skill_trigger_runs": None,
        "skill_trigger_runs_per_case": None,
        "skill_trigger_passed": None,
        "skill_trigger_model": None,
        "skill_trigger_date": None,
        "skill_trigger_cost_usd": None,
        "skill_trigger_skills_visible": None,
        "skill_trigger_current": None,
    }
    path = evals.parent / TRIGGER_RECORD
    if not path.exists():
        return results, []
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        cases: dict[str, dict[str, Any]] = record["cases"]
        results.update(
            skill_trigger_cases=len(cases),
            skill_trigger_runs=sum(int(c["runs"]) for c in cases.values()),
            skill_trigger_runs_per_case=int(record["runs_per_case"]),
            skill_trigger_passed=sum(int(c["passed"]) for c in cases.values()),
            skill_trigger_model=str(record["model"]),
            skill_trigger_date=str(record["date"]),
            skill_trigger_cost_usd=float(record["cost_usd"]),
            skill_trigger_skills_visible=len(record["skills_visible_to_the_session"]),
        )
        digest = str(record["descriptions_sha256"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return results, [f"{TRIGGER_RECORD} cannot be read"]

    problems: list[str] = []
    current = digest == run_trigger.description_hash(evals.parent)
    results["skill_trigger_current"] = current
    if not current:
        problems.append(
            f"{TRIGGER_RECORD} is for another description than skills/ holds: run "
            "`uv run python evals/run_trigger.py` (it needs the maintainer's go)"
        )
    for name, case in sorted(cases.items()):
        if int(case["passed"]) != int(case["runs"]):
            problems.append(f"skill trigger {name}: {case['passed']} of {case['runs']} runs passed")
    return results, problems


def _e2e_facts(path: Path, prefix: str) -> tuple[dict[str, object], str | None]:
    """The facts of one end-to-end record, and the description hash it was made for."""
    results: dict[str, object] = {
        f"{prefix}_runs": None,
        f"{prefix}_runs_all_checks": None,
        f"{prefix}_checks": None,
        f"{prefix}_model": None,
        f"{prefix}_date": None,
        f"{prefix}_cost_usd": None,
    }
    if not path.exists():
        return results, None
    record = json.loads(path.read_text(encoding="utf-8"))
    runs: list[dict[str, Any]] = record["runs"]
    names = sorted({name for run in runs for name in run["checks"]})
    results.update(
        {
            f"{prefix}_runs": len(runs),
            f"{prefix}_runs_all_checks": sum(all(run["checks"].values()) for run in runs),
            f"{prefix}_checks": {
                name: sum(1 for run in runs if run["checks"].get(name) is True) for name in names
            },
            f"{prefix}_model": str(record["model"]),
            f"{prefix}_date": str(record["date"]),
            f"{prefix}_cost_usd": float(record["cost_usd"]),
        }
    )
    return results, str(record["descriptions_sha256"])


def _skill_e2e(evals: Path) -> tuple[dict[str, object], list[str]]:
    """The recorded end-to-end runs of the skill: how many runs passed each of their checks.

    `last-e2e.json` is the latest run. `first-e2e.json`, when it exists, is the run made before the
    skill was changed on purpose after a failed first run, and it stays as the record of that run.
    A run that fails a check is a result, not a problem: the record says what happened and the
    README says it too. CI only needs the records to be readable and the latest one to be for the
    description that is in `skills/` now. It does not repeat the runs, which need a live model.
    """
    results: dict[str, object] = {"skill_e2e_current": None}
    problems: list[str] = []
    for prefix, name in (("skill_e2e", E2E_RECORD), ("skill_e2e_first", E2E_FIRST_RECORD)):
        try:
            facts, digest = _e2e_facts(evals.parent / name, prefix)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            facts, digest = _e2e_facts(evals.parent / "missing", prefix)[0], None
            problems.append(f"{name} cannot be read")
        results.update(facts)
        if prefix == "skill_e2e" and digest is not None:
            current = digest == run_trigger.description_hash(evals.parent)
            results["skill_e2e_current"] = current
            if not current:
                problems.append(
                    f"{name} is for another description than skills/ holds: run "
                    "`uv run python evals/run_skill_e2e.py` (it needs the maintainer's go)"
                )
    return results, problems


def _load_ledger(path: Path) -> tuple[dict[str, Any] | None, list[str]]:
    if not path.exists():
        return None, []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, [f"baseline/{path.name} cannot be read"]
    return (
        (data, []) if isinstance(data, dict) else (None, [f"baseline/{path.name} is not an object"])
    )


def _span(days: list[str]) -> str | None:
    days = sorted(set(days))
    if not days:
        return None
    return days[0] if len(days) == 1 else f"{days[0]} to {days[-1]}"


def _records(evals: Path) -> tuple[dict[str, object], list[str]]:
    """Facts from the baseline records that the README quotes: dates, cap, install size."""
    base = evals / "baseline"
    llm, problems = _load_ledger(base / "llm-only.json")
    cfn, more = _load_ledger(base / "cfn-diagram.json")
    problems.extend(more)
    llm = llm or {}
    cfn = cfn or {}
    packages = cfn.get("installed_packages")
    size = cfn.get("installed_bytes")
    facts: dict[str, object] = {
        "cfn_diagram_installed_mb": round(size / 1_000_000, 1) if isinstance(size, int) else None,
        "cfn_diagram_packages": packages if isinstance(packages, int) else None,
        "cfn_diagram_run_dates": _span(
            [str(cfn[key]) for key in ("dev_run_on", "heldout_run_on") if key in cfn]
        ),
        "llm_only_calls": len(llm.get("calls", [])),
        "llm_only_cap_usd": llm.get("total_cap_usd"),
        "llm_only_date": _span(
            [str(call["date"]) for call in llm.get("calls", []) if "date" in call]
        ),
    }
    return facts, problems


def _measure(evals: Path) -> tuple[dict[str, object], list[str], list[str]]:
    faults, problems = load_faults(evals / "faults.yaml")
    labels, label_problems = load_labels(evals / "labels")
    problems.extend(label_problems)
    notes: list[str] = []

    report = fault_runner.run_faults(faults, evals)
    problems.extend(report.failures)
    with_fixture = sum(1 for fault in faults if (evals / fault["input"]).exists())
    if faults and report.run != len(faults):
        problems.append(f"{len(faults)} faults are declared but {report.run} ran")

    scores, score_problems = containment.score_dev(labels, evals)
    problems.extend(score_problems)
    totals = containment.totals(scores)
    for score in scores:
        notes.extend(containment.describe(score))

    heldout = sorted(str(lab["stack"]) for lab in labels if lab["split"] == "heldout")
    frozen_files: set[str] = set()
    if heldout:
        frozen_files, frozen_problems = frozen.verify(evals / HELDOUT_SUMS, evals)
        problems.extend(frozen_problems)
        problems.extend(
            f"{name}: the held-out file is not covered by {HELDOUT_SUMS}"
            for name in frozen.unlisted(frozen_files, heldout)
        )

    layout_results, layout_problems, layout_notes = _layout(evals, labels)
    problems.extend(layout_problems)
    notes.extend(layout_notes)

    by_label = {str(lab["stack"]): lab for lab in labels}
    file_totals = file_score.totals(
        render.file_scores(render.dev_stack_paths(labels, evals), by_label, layouts.grid)
    )
    if file_totals["correct"] != totals.correct or file_totals["labelled"] != totals.labelled:
        problems.append(
            f"the scorer that reads only the file finds {file_totals['correct']} of "
            f"{file_totals['labelled']} dev resources in the right frames, and the IR scorer finds "
            f"{totals.correct} of {totals.labelled}"
        )

    record_facts, record_problems = _records(evals)
    problems.extend(record_problems)
    trigger_results, trigger_problems = _skill_trigger(evals)
    problems.extend(trigger_problems)
    e2e_results, e2e_problems = _skill_e2e(evals)
    problems.extend(e2e_problems)
    redraw_results, redraw_problems, redraw_notes = _redraw(evals)
    problems.extend(redraw_problems)
    notes.extend(redraw_notes)
    frozen_results, frozen_problems, frozen_notes = _frozen(evals)
    problems.extend(frozen_problems)
    notes.extend(frozen_notes)

    recorded, recorded_problems, recorded_notes = contenders.collect(evals, labels)
    problems.extend(recorded_problems)
    notes.extend(recorded_notes)

    drawn = sum(1 for lab in labels for spec in lab["resources"].values() if "container" in spec)
    folded = sum(1 for lab in labels for spec in lab["resources"].values() if "folded" in spec)
    results: dict[str, object] = {
        "dev_by_stack": {
            score.stack: {"correct": score.correct, "labelled": score.labelled} for score in scores
        },
        "dev_containment_correct": totals.correct,
        "dev_containment_share": round(totals.share, 4),
        "dev_extra": totals.extra,
        "dev_file_correct": file_totals["correct"],
        "dev_file_invented": file_totals["invented"],
        "dev_file_labelled": file_totals["labelled"],
        "dev_file_share": round(file_totals["containment"] or 0.0, 4),
        "dev_folded_mismatch": totals.folded_mismatch,
        "dev_labelled_drawn": totals.labelled,
        "dev_misplaced": totals.misplaced,
        "dev_missing": totals.missing,
        "dev_stacks": totals.stacks,
        "dev_stacks_refused": totals.refused,
        "dev_type_mismatch": totals.type_mismatch,
        "fault_pairs": len({fault["pair"] for fault in faults}),
        "contenders": recorded,
        **frozen_results,
        **redraw_results,
        **trigger_results,
        **e2e_results,
        **record_facts,
        "faults_allowed": report.allowed,
        "faults_caught": report.caught,
        "faults_declared": len(faults),
        "faults_failed": len(report.failures),
        "faults_run": report.run,
        "faults_with_fixture": with_fixture,
        "heldout_files_frozen": len(frozen_files),
        "resources_drawn_labeled": drawn,
        "resources_folded_labeled": folded,
        "resources_unaccounted": totals.unaccounted,
        "stacks_heldout": len(heldout),
        "stacks_labeled": len(labels),
        "status": (
            "M3: one scorer reads only the .drawio file and scores the tool and the baselines. "
            "Recorded runs are scored again from their files, and nothing is run."
        ),
        **layout_results,
    }
    return results, problems, notes


def measure(evals: Path = EVALS) -> tuple[dict[str, object], list[str]]:
    """Return every figure the README quotes and the problems that should fail the run."""
    results, problems, _ = _measure(evals)
    return results, problems


def violations(results: dict[str, object]) -> list[str]:
    """Return a message for every floor that is not met and every ceiling that is passed."""
    problems: list[str] = []
    for key, floor in FLOORS.items():
        value = results.get(key)
        if not isinstance(value, (int, float)) or value < floor:
            problems.append(f"{key}={value!r} is below its floor {floor}")
    for key, ceiling in CEILINGS.items():
        value = results.get(key)
        if not isinstance(value, (int, float)) or value > ceiling:
            problems.append(f"{key}={value!r} is above its ceiling {ceiling}")
    return problems


def main() -> int:
    results, problems, notes = _measure(EVALS)
    problems.extend(violations(results))
    for note in notes:
        print(f"evals: dev: {note}", file=sys.stderr)
    for problem in problems:
        print(f"evals: {problem}", file=sys.stderr)
    print(json.dumps(results, indent=2, sort_keys=True))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
