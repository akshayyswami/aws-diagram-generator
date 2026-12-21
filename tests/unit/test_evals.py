"""The eval files are part of the test suite.

faults.yaml is well-formed and two-sided, label files are checked for shape, and measure.py
runs the faults, scores the dev stacks and checks the frozen held-out files.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load_measure() -> ModuleType:
    # `python evals/measure.py` has evals/ on the path; a test run has to add it.
    if str(ROOT / "evals") not in sys.path:
        sys.path.insert(0, str(ROOT / "evals"))
    spec = importlib.util.spec_from_file_location("measure", ROOT / "evals" / "measure.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["measure"] = module
    spec.loader.exec_module(module)
    return module


measure = _load_measure()

from harness import layouts, render  # noqa: E402

from aws_diagram_generator.adapters import graphviz  # noqa: E402

FAULT_ENTRY = """
must_catch:
  - id: a-catch
    pair: a
    input: fixtures/a.yaml
    expect: {drawn: [X]}
    reason: why
must_allow:
  - id: a-allow
    pair: a
    input: fixtures/b.yaml
    expect: {drawn: []}
    reason: why
"""


def test_declared_faults_are_two_sided_pairs() -> None:
    entries, problems = measure.load_faults(ROOT / "evals" / "faults.yaml")
    assert problems == []
    assert len(entries) == 26
    pairs: dict[str, set[str]] = {}
    for entry in entries:
        pairs.setdefault(entry["pair"], set()).add(entry["side"])
    assert len(pairs) == 13
    assert all(sides == {"must_catch", "must_allow"} for sides in pairs.values())


def test_every_declared_fault_has_a_reason_and_a_unique_id() -> None:
    entries, _ = measure.load_faults(ROOT / "evals" / "faults.yaml")
    ids = [entry["id"] for entry in entries]
    assert len(ids) == len(set(ids))
    assert all(len(entry["reason"]) > 20 for entry in entries)


def test_a_must_catch_without_a_partner_is_reported(tmp_path: Path) -> None:
    path = tmp_path / "faults.yaml"
    path.write_text(FAULT_ENTRY.split("must_allow:")[0] + "must_allow: []\n", encoding="utf-8")
    _, problems = measure.load_faults(path)
    assert any("pair a needs one must_catch and one must_allow" in p for p in problems)


def test_a_fault_with_a_missing_key_is_reported(tmp_path: Path) -> None:
    path = tmp_path / "faults.yaml"
    path.write_text(FAULT_ENTRY.replace("reason: why", "reason: ", 1), encoding="utf-8")
    _, problems = measure.load_faults(path)
    assert any("missing reason" in p for p in problems)


def test_a_duplicate_id_is_reported(tmp_path: Path) -> None:
    path = tmp_path / "faults.yaml"
    path.write_text(FAULT_ENTRY.replace("id: a-allow", "id: a-catch"), encoding="utf-8")
    _, problems = measure.load_faults(path)
    assert any("duplicate id a-catch" in p for p in problems)


def test_unreadable_faults_file_is_reported(tmp_path: Path) -> None:
    _, problems = measure.load_faults(tmp_path / "missing.yaml")
    assert problems
    (tmp_path / "bad.yaml").write_text("- just a list\n", encoding="utf-8")
    _, problems = measure.load_faults(tmp_path / "bad.yaml")
    assert any("expected a mapping" in p for p in problems)


GOOD_LABELS = """
stack: two-az
split: dev
resources:
  Vpc: {type: AWS::EC2::VPC, container: []}
  Fn: {type: AWS::Lambda::Function, container: [Vpc, Az0, SubnetA]}
  Role: {type: AWS::IAM::Role, folded: iam plumbing}
"""


def test_good_labels_are_counted(tmp_path: Path) -> None:
    labels = tmp_path / "labels"
    labels.mkdir()
    (labels / "two-az.yaml").write_text(GOOD_LABELS, encoding="utf-8")
    loaded, problems = measure.load_labels(labels)
    assert problems == []
    assert len(loaded) == 1


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (GOOD_LABELS.replace("split: dev", "split: test"), "split must be one of"),
        (GOOD_LABELS.replace("container: []", "container: x", 1), "container must be a list"),
        (GOOD_LABELS.replace("folded: iam plumbing", "folded: x, container: []"), "not both or"),
        (GOOD_LABELS.replace("folded: iam plumbing", "note: none"), "not both or neither"),
        (GOOD_LABELS.replace("type: AWS::IAM::Role, ", ""), "needs a `type`"),
        (GOOD_LABELS.replace("folded: iam plumbing", "folded: ''"), "folded needs a reason"),
        ("- nope\n", "expected `stack`, `split`"),
    ],
)
def test_bad_labels_are_reported(tmp_path: Path, text: str, message: str) -> None:
    labels = tmp_path / "labels"
    labels.mkdir()
    (labels / "bad.yaml").write_text(text, encoding="utf-8")
    loaded, problems = measure.load_labels(labels)
    assert loaded == []
    assert any(message in p for p in problems)


def test_no_labels_folder_means_no_labels_yet(tmp_path: Path) -> None:
    assert measure.load_labels(tmp_path / "labels") == ([], [])


def test_measure_reports_the_m3_state_of_the_real_evals() -> None:
    results, problems = measure.measure()
    assert problems == []
    assert measure.violations(results) == []
    assert results["faults_declared"] == 26
    assert results["fault_pairs"] == 13
    assert results["faults_run"] == 26
    assert results["faults_caught"] == 13
    assert results["faults_allowed"] == 13
    assert results["faults_failed"] == 0
    assert results["resources_unaccounted"] == 0
    assert results["stacks_labeled"] == results["dev_stacks"] + results["stacks_heldout"]
    assert results["stacks_heldout"] == 5
    assert results["heldout_files_frozen"] == 10
    assert "M3" in str(results["status"])
    assert results["dev_file_correct"] == results["dev_containment_correct"]
    assert results["dev_file_labelled"] == results["dev_labelled_drawn"]
    assert results["dev_file_share"] == 1.0
    assert results["dev_file_invented"] == 0
    assert set(results["contenders"]) == {"cfn-diagram", "llm-only", "tool"}
    assert results["layout_winner"] == "dot-tb"
    assert results["dev_overlaps"] == 0
    assert results["layout_record_current"] is True
    assert results["layout_grid_problems"] == 0
    assert results["layout_grid_unfaithful"] == 0
    assert results["layout_grid_overlaps"] == 0
    assert results["layout_contenders"] == 5
    assert results["layout_grid_arrows"] == results["layout_bakeoff"]["grid"]["arrows"]


def make_evals(tmp_path: Path, heldout: bool = False) -> Path:
    """A small evals folder: one dev stack that matches its label and one passing fault."""
    evals = tmp_path
    (evals / "labels").mkdir()
    (evals / "labels" / "two-az.yaml").write_text(GOOD_LABELS, encoding="utf-8")
    (evals / "fixtures" / "stacks").mkdir(parents=True)
    (evals / "fixtures" / "stacks" / "two-az.yaml").write_text(STACK, encoding="utf-8")
    (evals / "fixtures" / "queue.yaml").write_text(QUEUE, encoding="utf-8")
    (evals / "fixtures" / "topic.yaml").write_text(TOPIC, encoding="utf-8")
    (evals / "faults.yaml").write_text(FAULT_ENTRY, encoding="utf-8")
    write_record(evals)
    if heldout:
        (evals / "labels" / "later.yaml").write_text(
            GOOD_LABELS.replace("two-az", "later").replace("split: dev", "split: heldout"),
            encoding="utf-8",
        )
        # not a template at all: the held-out stack must never be parsed
        (evals / "fixtures" / "stacks" / "later.yaml").write_text("{", encoding="utf-8")
        lines = [
            f"{hashlib.sha256((evals / name).read_bytes()).hexdigest()}  {name}"
            for name in ("labels/later.yaml", "fixtures/stacks/later.yaml")
        ]
        (evals / "heldout.SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return evals


def write_record(evals: Path, **changes: object) -> Path:
    """A layout record that matches what the grid draws now, with `changes` on top."""
    labels, _ = measure.load_labels(evals / "labels")
    stacks = render.dev_stack_paths(labels, evals)
    grid = render.totals(render.draw_dev(stacks, layouts.grid))
    row = {k: grid[k] for k in ("boxes", "arrows", "overlaps", "crossings", "area")}
    record: dict[str, object] = {
        "winner": "grid",
        "tools": {"dot": "dot - graphviz version 1.0"},
        "contenders": {"grid": row},
        **changes,
    }
    path = evals / "baseline" / "layout-bakeoff.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(record), encoding="utf-8")
    return path


STACK = """
Resources:
  Vpc: {Type: AWS::EC2::VPC}
  SubnetA:
    Type: AWS::EC2::Subnet
    Properties: {VpcId: !Ref Vpc, AvailabilityZone: !Select [0, !GetAZs ""]}
  Fn:
    Type: AWS::Lambda::Function
    Properties: {VpcConfig: {SubnetIds: [!Ref SubnetA]}}
  Role: {Type: AWS::IAM::Role}
"""
QUEUE = "Resources:\n  X: {Type: AWS::SQS::Queue}\n"
TOPIC = "Resources:\n  Y: {Type: AWS::SNS::Topic}\n"


def test_measure_scores_a_dev_stack_and_runs_the_faults(tmp_path: Path) -> None:
    evals = make_evals(tmp_path)
    (evals / "faults.yaml").write_text(
        FAULT_ENTRY.replace("fixtures/a.yaml", "fixtures/queue.yaml").replace(
            "fixtures/b.yaml", "fixtures/topic.yaml"
        ),
        encoding="utf-8",
    )
    results, problems = measure.measure(evals)
    assert problems == []
    assert results["faults_run"] == 2
    assert results["dev_containment_share"] == 1.0
    assert results["dev_labelled_drawn"] == 2
    assert results["dev_extra"] == 1  # SubnetA is in the template and not in the label
    assert results["resources_folded_labeled"] == 1
    assert results["stacks_labeled"] == 1
    assert results["resources_drawn_labeled"] == 2


def test_a_fault_that_is_missed_fails_the_run(tmp_path: Path) -> None:
    evals = make_evals(tmp_path)
    (evals / "faults.yaml").write_text(
        FAULT_ENTRY.replace("fixtures/a.yaml", "fixtures/topic.yaml").replace(
            "fixtures/b.yaml", "fixtures/topic.yaml"
        ),
        encoding="utf-8",
    )
    results, problems = measure.measure(evals)
    assert any(p.startswith("a-catch:") for p in problems)
    assert results["faults_failed"] == 1
    assert measure.violations(results)


def test_a_fault_with_a_missing_fixture_fails_the_run(tmp_path: Path) -> None:
    evals = make_evals(tmp_path)
    results, problems = measure.measure(evals)  # FAULT_ENTRY points at fixtures that do not exist
    assert results["faults_with_fixture"] == 0
    assert results["faults_run"] == 0
    assert any("2 faults are declared but 0 ran" in p for p in problems)


def test_a_dev_label_without_a_stack_file_fails_the_run(tmp_path: Path) -> None:
    evals = make_evals(tmp_path)
    (evals / "fixtures" / "stacks" / "two-az.yaml").unlink()
    _, problems = measure.measure(evals)
    assert any("no stack file" in p for p in problems)


def test_a_misplaced_resource_lowers_the_share(tmp_path: Path) -> None:
    evals = make_evals(tmp_path)
    label = evals / "labels" / "two-az.yaml"
    label.write_text(label.read_text().replace("[Vpc, Az0, SubnetA]", "[Vpc]"), encoding="utf-8")
    results, _ = measure.measure(evals)
    assert results["dev_misplaced"] == 1
    assert results["dev_containment_share"] == pytest.approx(0.5)
    assert any("dev_containment_share" in v for v in measure.violations(results))


def test_label_stack_name_must_match_the_file_name(tmp_path: Path) -> None:
    labels = tmp_path / "labels"
    labels.mkdir()
    (labels / "other.yaml").write_text(GOOD_LABELS, encoding="utf-8")
    _, problems = measure.load_labels(labels)
    assert any("`stack` must be the file name" in p for p in problems)


def test_heldout_files_are_checked_for_change_and_never_parsed(tmp_path: Path) -> None:
    evals = make_evals(tmp_path, heldout=True)
    results, problems = measure.measure(evals)
    assert [p for p in problems if "later" in p] == []
    assert results["stacks_heldout"] == 1
    assert results["heldout_files_frozen"] == 2
    assert results["dev_stacks"] == 1  # the held-out stack is not scored

    stack = evals / "fixtures" / "stacks" / "later.yaml"
    stack.write_text("Resources: {}\n", encoding="utf-8")
    _, problems = measure.measure(evals)
    assert any("later.yaml: changed since it was frozen" in p for p in problems)


def test_a_heldout_file_that_is_not_in_the_checksums_fails_the_run(tmp_path: Path) -> None:
    evals = make_evals(tmp_path, heldout=True)
    sums = evals / "heldout.SHA256SUMS"
    sums.write_text(sums.read_text().splitlines()[0] + "\n", encoding="utf-8")
    _, problems = measure.measure(evals)
    assert any("not covered by heldout.SHA256SUMS" in p for p in problems)


def test_heldout_labels_without_a_checksum_file_fail_the_run(tmp_path: Path) -> None:
    evals = make_evals(tmp_path, heldout=True)
    (evals / "heldout.SHA256SUMS").unlink()
    _, problems = measure.measure(evals)
    assert problems


def test_an_unaccounted_resource_is_above_its_ceiling() -> None:
    assert measure.violations(
        {
            "dev_containment_share": 1.0,
            "dev_stacks_refused": 0,
            "faults_failed": 0,
            "resources_unaccounted": 1,
        }
    )


def test_a_floor_that_is_not_met_is_a_violation() -> None:
    original = dict(measure.FLOORS)
    try:
        measure.FLOORS.clear()
        measure.FLOORS["containment_share"] = 0.9
        zeros = dict.fromkeys(measure.CEILINGS, 0)
        assert measure.violations({"containment_share": 0.5, **zeros})
        assert measure.violations(zeros)
        assert not measure.violations({"containment_share": 0.95, **zeros})
    finally:
        measure.FLOORS.clear()
        measure.FLOORS.update(original)


def make_good_evals(tmp_path: Path) -> Path:
    """Like make_evals, but the faults point at fixtures that exist, so nothing is wrong."""
    evals = make_evals(tmp_path)
    (evals / "faults.yaml").write_text(
        FAULT_ENTRY.replace("fixtures/a.yaml", "fixtures/queue.yaml").replace(
            "fixtures/b.yaml", "fixtures/topic.yaml"
        ),
        encoding="utf-8",
    )
    return evals


def test_a_current_record_gives_the_layout_numbers_and_no_problem(tmp_path: Path) -> None:
    evals = make_good_evals(tmp_path)
    results, problems = measure.measure(evals)
    assert problems == []
    assert results["layout_winner"] == "grid"
    assert results["layout_record_current"] is True
    assert results["dev_overlaps"] == 0
    assert results["dev_crossings"] == results["layout_grid_crossings"]
    assert results["layout_grid_boxes"] > 0
    assert measure.violations(results) == []


def test_a_missing_record_fails_closed(tmp_path: Path) -> None:
    evals = make_evals(tmp_path)
    (evals / "baseline" / "layout-bakeoff.json").unlink()
    results, problems = measure.measure(evals)
    assert any("layout-bakeoff.json" in p and "missing" in p for p in problems)
    assert results["layout_winner"] is None
    assert measure.violations(results)  # dev_overlaps is not a number, so a ceiling is not met


@pytest.mark.parametrize(
    "text",
    ["not json", "[]", '{"winner": "dot-tb"}', '{"winner": "x", "contenders": {"grid": {}}}'],
)
def test_a_record_that_is_malformed_is_a_problem_not_a_crash(tmp_path: Path, text: str) -> None:
    evals = make_evals(tmp_path)
    (evals / "baseline" / "layout-bakeoff.json").write_text(text, encoding="utf-8")
    _, problems = measure.measure(evals)
    assert any("layout-bakeoff.json" in p for p in problems)


def test_a_record_the_grid_no_longer_matches_is_stale(tmp_path: Path) -> None:
    evals = make_evals(tmp_path)
    record = json.loads((evals / "baseline" / "layout-bakeoff.json").read_text())
    record["contenders"]["grid"]["crossings"] += 1
    (evals / "baseline" / "layout-bakeoff.json").write_text(json.dumps(record), encoding="utf-8")
    results, problems = measure.measure(evals)
    assert any("stale" in p for p in problems)
    assert results["layout_record_current"] is False


def test_the_winner_must_be_one_of_the_contenders(tmp_path: Path) -> None:
    evals = make_evals(tmp_path)
    write_record(evals, winner="dot-tb")
    _, problems = measure.measure(evals)
    assert any("winner" in p for p in problems)


def _dot_record(evals: Path, version: str, crossings: int) -> None:
    labels, _ = measure.load_labels(evals / "labels")
    grid = render.totals(render.draw_dev(render.dev_stack_paths(labels, evals), layouts.grid))
    row = {k: grid[k] for k in ("boxes", "arrows", "overlaps", "crossings", "area")}
    write_record(
        evals,
        winner="dot-tb",
        tools={"dot": version},
        contenders={"grid": row, "dot-tb": {**row, "crossings": crossings}},
    )


def test_when_dot_has_the_recorded_version_its_numbers_must_still_match(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    evals = make_good_evals(tmp_path)
    monkeypatch.setattr(graphviz, "version", lambda: "dot - graphviz version 9.9")
    monkeypatch.setitem(layouts.CONTENDERS, "dot-tb", layouts.grid)  # a stand-in "dot"
    live = measure.measure(evals)[0]["layout_grid_crossings"]
    assert isinstance(live, int)
    _dot_record(evals, "dot - graphviz version 9.9", crossings=live)
    assert measure.measure(evals)[1] == []
    _dot_record(evals, "dot - graphviz version 9.9", crossings=live + 3)
    assert any("dot-tb" in p and "record" in p for p in measure.measure(evals)[1])


def test_a_different_dot_version_is_a_note_and_not_a_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    evals = make_good_evals(tmp_path)
    _dot_record(evals, "dot - graphviz version 9.9", crossings=7)
    monkeypatch.setattr(graphviz, "version", lambda: "dot - graphviz version 2.43")
    _, problems, notes = measure._measure(evals)
    assert problems == []
    assert any("dot was not re-run" in n for n in notes)
    monkeypatch.setattr(graphviz, "version", lambda: None)
    assert measure._measure(evals)[1] == []


def test_the_layout_numbers_do_not_depend_on_what_is_installed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """latest.json must be the same on a machine with Graphviz and one without."""
    evals = make_evals(tmp_path)
    monkeypatch.setattr(graphviz, "version", lambda: None)
    without = measure.measure(evals)[0]
    monkeypatch.setattr(graphviz, "version", lambda: "dot - graphviz version 9.9")
    with_dot = measure.measure(evals)[0]
    assert without == with_dot


# --- the freeze before the held-out run ------------------------------------------------------


def make_frozen_tree(root: Path) -> Path:
    """A root with a tool, the fixed files, and a freeze record taken from them."""
    from harness import freeze

    (root / "src" / "aws_diagram_generator").mkdir(parents=True)
    (root / "src" / "aws_diagram_generator" / "__init__.py").write_text("a = 1\n")
    for name in freeze.FIXED_FILES:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{name}\n")
    evals = root / "evals"
    (evals / "baseline").mkdir(parents=True, exist_ok=True)
    record = {"frozen_on": "2026-12-18", "files": freeze.hashes(root)}
    (evals / "baseline" / "frozen-before-heldout.json").write_text(json.dumps(record))
    return evals


def test_no_freeze_record_means_nothing_to_report(tmp_path: Path) -> None:
    results, problems, notes = measure._frozen(tmp_path / "evals")
    assert results["heldout_frozen_on"] is None
    assert results["heldout_tool_unchanged"] is None
    assert (problems, notes) == ([], [])


def test_an_unchanged_tree_is_still_the_frozen_one(tmp_path: Path) -> None:
    evals = make_frozen_tree(tmp_path)
    results, problems, notes = measure._frozen(evals)
    assert results["heldout_frozen_on"] == "2026-12-18"
    assert results["heldout_tool_unchanged"] is True
    assert results["heldout_scorer_unchanged"] is True
    assert (problems, notes) == ([], [])


def test_a_change_to_the_tool_after_the_freeze_is_named_and_is_not_blind(tmp_path: Path) -> None:
    evals = make_frozen_tree(tmp_path)
    (tmp_path / "src" / "aws_diagram_generator" / "__init__.py").write_text("a = 2\n")
    results, problems, notes = measure._frozen(evals)
    assert results["heldout_tool_unchanged"] is False
    assert results["heldout_scorer_unchanged"] is True
    assert results["heldout_files_changed"] == ["src/aws_diagram_generator/__init__.py: changed"]
    assert problems == []  # a later fix is allowed; it is reported, not blocked
    assert any("not blind" in note for note in notes)


def test_a_change_to_the_scorer_after_the_freeze_is_named_too(tmp_path: Path) -> None:
    evals = make_frozen_tree(tmp_path)
    (tmp_path / "evals" / "harness" / "score.py").write_text("changed\n")
    results, _, notes = measure._frozen(evals)
    assert results["heldout_tool_unchanged"] is True
    assert results["heldout_scorer_unchanged"] is False
    assert any("not blind" in note for note in notes)


def test_an_unreadable_freeze_record_is_a_problem(tmp_path: Path) -> None:
    evals = make_frozen_tree(tmp_path)
    (evals / "baseline" / "frozen-before-heldout.json").write_text("{not json")
    _, problems, _ = measure._frozen(evals)
    assert any("frozen-before-heldout.json" in line for line in problems)


# --- facts the README quotes from the baseline records ---------------------------------------


def write_ledgers(evals: Path) -> None:
    base = evals / "baseline"
    base.mkdir(parents=True, exist_ok=True)
    calls = [
        {"stack": "a", "date": "2026-12-18"},
        {"stack": "b", "date": "2026-12-18"},
    ]
    (base / "llm-only.json").write_text(json.dumps({"calls": calls, "total_cap_usd": 3.0}))
    (base / "cfn-diagram.json").write_text(
        json.dumps(
            {
                "calls": [],
                "installed_packages": 184,
                "installed_bytes": 40_757_910,
                "dev_run_on": "2026-12-18",
                "heldout_run_on": "2026-12-19",
            }
        )
    )


def test_records_give_the_facts_the_readme_quotes(tmp_path: Path) -> None:
    write_ledgers(tmp_path)
    facts, problems = measure._records(tmp_path)
    assert problems == []
    assert facts["llm_only_calls"] == 2
    assert facts["llm_only_date"] == "2026-12-18"
    assert facts["llm_only_cap_usd"] == 3.0
    assert facts["cfn_diagram_packages"] == 184
    assert facts["cfn_diagram_installed_mb"] == 40.8
    assert facts["cfn_diagram_run_dates"] == "2026-12-18 to 2026-12-19"


def test_calls_on_two_days_give_a_range_of_dates(tmp_path: Path) -> None:
    write_ledgers(tmp_path)
    ledger = json.loads((tmp_path / "baseline" / "llm-only.json").read_text())
    ledger["calls"][1]["date"] = "2026-12-20"
    (tmp_path / "baseline" / "llm-only.json").write_text(json.dumps(ledger))
    facts, _ = measure._records(tmp_path)
    assert facts["llm_only_date"] == "2026-12-18 to 2026-12-20"


def test_no_ledgers_means_no_facts_and_no_problem(tmp_path: Path) -> None:
    facts, problems = measure._records(tmp_path)
    assert problems == []
    assert facts["llm_only_calls"] == 0
    assert facts["llm_only_date"] is None
    assert facts["cfn_diagram_packages"] is None


def test_an_unreadable_ledger_is_a_problem(tmp_path: Path) -> None:
    write_ledgers(tmp_path)
    (tmp_path / "baseline" / "llm-only.json").write_text("{not json")
    _, problems = measure._records(tmp_path)
    assert any("llm-only.json" in line for line in problems)


# --- the held-out drawings, redrawn by the tool as it is now ---------------------------------


def make_redraw_tree(root: Path, identical: bool = True) -> Path:
    """A frozen tree plus a first-run drawing and a redraw record that matches it."""
    import hashlib

    from harness import freeze

    evals = make_frozen_tree(root)
    runs = evals / "baseline" / "runs" / "tool"
    runs.mkdir(parents=True)
    (runs / "alpha.drawio").write_bytes(b"first")
    first = hashlib.sha256(b"first").hexdigest()
    again = first if identical else hashlib.sha256(b"other").hexdigest()
    record = {
        "date": "2026-12-19",
        "tool_files": {k: v for k, v in freeze.hashes(root).items() if k.startswith("src/")},
        "files": {
            "alpha": {"first_run_sha256": first, "redrawn_sha256": again, "identical": identical}
        },
    }
    (evals / "baseline" / "heldout-redraw.json").write_text(json.dumps(record))
    return evals


def test_no_redraw_record_means_nothing_to_report(tmp_path: Path) -> None:
    results, problems, notes = measure._redraw(make_frozen_tree(tmp_path))
    assert results["heldout_redraw_identical"] is None
    assert (problems, notes) == ([], [])


def test_a_current_identical_redraw_is_reported(tmp_path: Path) -> None:
    results, problems, notes = measure._redraw(make_redraw_tree(tmp_path))
    assert results["heldout_redraw_identical"] is True
    assert results["heldout_redraw_current"] is True
    assert results["heldout_redraw_on"] == "2026-12-19"
    assert (problems, notes) == ([], [])


def test_a_redraw_that_differs_is_not_blind(tmp_path: Path) -> None:
    results, problems, notes = measure._redraw(make_redraw_tree(tmp_path, identical=False))
    assert results["heldout_redraw_identical"] is False
    assert problems == []
    assert any("not blind" in note and "alpha" in note for note in notes)


def test_a_redraw_record_for_an_older_tool_is_stale(tmp_path: Path) -> None:
    evals = make_redraw_tree(tmp_path)
    (tmp_path / "src" / "aws_diagram_generator" / "__init__.py").write_text("a = 2\n")
    results, problems, _ = measure._redraw(evals)
    assert results["heldout_redraw_current"] is False
    assert any("heldout-redraw.json is stale" in line for line in problems)


def test_a_swapped_first_run_file_is_a_problem(tmp_path: Path) -> None:
    evals = make_redraw_tree(tmp_path)
    (evals / "baseline" / "runs" / "tool" / "alpha.drawio").write_bytes(b"swapped")
    _, problems, _ = measure._redraw(evals)
    assert any("alpha" in line and "first run" in line for line in problems)


# --- the recorded trigger run of the skill ----------------------------------------------------


def make_skill_tree(root: Path, current: bool = True, passed: int = 2) -> Path:
    """A skill whose description the record was made for, or not, and a record of one case."""
    import run_trigger

    evals = root / "evals"
    evals.mkdir(parents=True, exist_ok=True)
    folder = root / "skills" / "x"
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text("---\nname: x\ndescription: Use when testing.\n---\n")
    digest = run_trigger.description_hash(root) if current else "0" * 16
    record = {
        "model": "model-1",
        "date": "2026-12-19",
        "descriptions_sha256": digest,
        "cost_usd": 0.5,
        "runs_per_case": 2,
        "stopped_early": False,
        "skills_visible_to_the_session": ["a", "b", "c"],
        "cases": {
            "fires-a": {"expects": "fires", "runs": 2, "passed": passed, "errors": 0},
            "quiet-b": {"expects": "stays quiet", "runs": 2, "passed": 2, "errors": 0},
        },
    }
    (root / "skill-evals").mkdir()
    (root / "skill-evals" / "last-run.json").write_text(json.dumps(record))
    return evals


def test_no_trigger_record_means_nothing_to_report(tmp_path: Path) -> None:
    results, problems = measure._skill_trigger(tmp_path / "evals")
    assert results["skill_trigger_runs"] is None
    assert problems == []


def test_a_current_trigger_record_is_reported(tmp_path: Path) -> None:
    results, problems = measure._skill_trigger(make_skill_tree(tmp_path))
    assert problems == []
    assert results == {
        "skill_trigger_cases": 2,
        "skill_trigger_runs": 4,
        "skill_trigger_runs_per_case": 2,
        "skill_trigger_passed": 4,
        "skill_trigger_model": "model-1",
        "skill_trigger_date": "2026-12-19",
        "skill_trigger_cost_usd": 0.5,
        "skill_trigger_skills_visible": 3,
        "skill_trigger_current": True,
    }


def test_a_failed_case_is_counted_and_reported_as_a_problem(tmp_path: Path) -> None:
    results, problems = measure._skill_trigger(make_skill_tree(tmp_path, passed=1))
    assert results["skill_trigger_passed"] == 3
    assert any("fires-a" in line and "1 of 2" in line for line in problems)


def test_a_record_for_another_description_is_stale(tmp_path: Path) -> None:
    results, problems = measure._skill_trigger(make_skill_tree(tmp_path, current=False))
    assert results["skill_trigger_current"] is False
    assert any("another description" in line for line in problems)


def test_an_unreadable_trigger_record_is_a_problem(tmp_path: Path) -> None:
    evals = make_skill_tree(tmp_path)
    (tmp_path / "skill-evals" / "last-run.json").write_text("{")
    _, problems = measure._skill_trigger(evals)
    assert any("cannot be read" in line for line in problems)


# --- the recorded end-to-end run of the skill ---------------------------------------------------


def make_e2e_tree(
    root: Path, current: bool = True, failing: tuple[str, ...] = (), first: bool = False
) -> Path:
    """A skill tree and a record of two runs, in which the named checks fail."""
    import run_trigger

    evals = make_skill_tree(root, current=current)
    names = ("skill_invoked", "found_templates_first", "file_written")
    run = {"checks": {name: name not in failing for name in names}, "turns": 5, "cost_usd": 0.1}
    record = {
        "model": "model-1",
        "date": "2026-12-21",
        "descriptions_sha256": run_trigger.description_hash(root) if current else "0" * 16,
        "cost_usd": 0.2,
        "stopped_early": False,
        "runs": [run, run],
    }
    (root / "skill-evals" / "last-e2e.json").write_text(json.dumps(record))
    if first:
        bad = {**run, "checks": {name: name != "found_templates_first" for name in names}}
        (root / "skill-evals" / "first-e2e.json").write_text(
            json.dumps({**record, "date": "2026-12-20", "cost_usd": 0.1, "runs": [bad, bad]})
        )
    return evals


def test_no_e2e_record_means_nothing_to_report(tmp_path: Path) -> None:
    results, problems = measure._skill_e2e(tmp_path / "evals")
    assert results["skill_e2e_runs"] is None
    assert results["skill_e2e_first_runs"] is None
    assert problems == []


def test_a_current_e2e_record_is_reported(tmp_path: Path) -> None:
    results, problems = measure._skill_e2e(make_e2e_tree(tmp_path))
    assert problems == []
    assert results["skill_e2e_runs"] == 2
    assert results["skill_e2e_runs_all_checks"] == 2
    assert results["skill_e2e_checks"] == {
        "file_written": 2,
        "found_templates_first": 2,
        "skill_invoked": 2,
    }
    assert results["skill_e2e_model"] == "model-1"
    assert results["skill_e2e_date"] == "2026-12-21"
    assert results["skill_e2e_cost_usd"] == 0.2
    assert results["skill_e2e_current"] is True
    assert results["skill_e2e_first_runs"] is None


def test_the_first_e2e_record_is_kept_apart_from_the_latest(tmp_path: Path) -> None:
    results, problems = measure._skill_e2e(make_e2e_tree(tmp_path, first=True))
    assert problems == []
    assert results["skill_e2e_runs_all_checks"] == 2
    assert results["skill_e2e_first_runs"] == 2
    assert results["skill_e2e_first_runs_all_checks"] == 0
    assert results["skill_e2e_first_checks"] == {
        "file_written": 2,
        "found_templates_first": 0,
        "skill_invoked": 2,
    }
    assert results["skill_e2e_first_date"] == "2026-12-20"
    assert results["skill_e2e_first_cost_usd"] == 0.1


def test_a_failed_e2e_check_is_counted_and_is_not_a_problem(tmp_path: Path) -> None:
    evals = make_e2e_tree(tmp_path, failing=("found_templates_first",))
    results, problems = measure._skill_e2e(evals)
    assert problems == []
    assert results["skill_e2e_runs_all_checks"] == 0
    assert results["skill_e2e_checks"] == {
        "file_written": 2,
        "found_templates_first": 0,
        "skill_invoked": 2,
    }


def test_an_e2e_record_for_another_description_is_stale(tmp_path: Path) -> None:
    results, problems = measure._skill_e2e(make_e2e_tree(tmp_path, current=False))
    assert results["skill_e2e_current"] is False
    assert any("another description" in line for line in problems)


def test_an_unreadable_e2e_record_is_a_problem(tmp_path: Path) -> None:
    evals = make_e2e_tree(tmp_path)
    (tmp_path / "skill-evals" / "last-e2e.json").write_text("{")
    results, problems = measure._skill_e2e(evals)
    assert any("last-e2e.json cannot be read" in line for line in problems)
    assert results["skill_e2e_runs"] is None


def test_an_unreadable_first_e2e_record_is_a_problem(tmp_path: Path) -> None:
    evals = make_e2e_tree(tmp_path, first=True)
    (tmp_path / "skill-evals" / "first-e2e.json").write_text("{")
    _, problems = measure._skill_e2e(evals)
    assert any("first-e2e.json cannot be read" in line for line in problems)
