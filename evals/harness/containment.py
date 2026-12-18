"""Score the tool's placement against the hand labels.

The headline is the share of labelled drawn resources whose chain of frames equals the label. A
resource counts as correct only when the tool draws it, the type matches and the chain is equal.
Anything else is named: missing (labelled drawn, not drawn), misplaced (drawn, wrong chain), extra
(drawn, no label), a folded mismatch (labelled folded but drawn, or not listed at all) or a type
mismatch. The score is made from the IR, which the writer reads in M2, so a wrong chain here is a
wrong frame in the diagram.

Only the dev split is ever parsed here. The held-out stacks are scored for the first time in M3.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from aws_diagram_generator.adapters.files import load_ir
from aws_diagram_generator.core.model import Ir

STACKS = Path("fixtures") / "stacks"


@dataclass
class StackScore:
    stack: str
    labelled: int = 0
    correct: int = 0
    misplaced: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    extra: list[str] = field(default_factory=list)
    folded_mismatch: list[str] = field(default_factory=list)
    type_mismatch: list[str] = field(default_factory=list)
    unaccounted: int = 0
    refused: bool = False


@dataclass(frozen=True)
class Totals:
    stacks: int
    labelled: int
    correct: int
    misplaced: int
    missing: int
    extra: int
    folded_mismatch: int
    type_mismatch: int
    unaccounted: int
    refused: int

    @property
    def share(self) -> float:
        return self.correct / self.labelled if self.labelled else 0.0


def score_stack(label: dict[str, Any], ir: Ir) -> StackScore:
    """Compare one stack's IR with its label."""
    result = StackScore(str(label["stack"]), refused=ir.refused, unaccounted=len(ir.unaccounted))
    by_id = {resource.id: resource for resource in ir.resources}
    specs: dict[str, dict[str, Any]] = label["resources"]
    for name, spec in sorted(specs.items(), key=lambda pair: str(pair[0])):
        name = str(name)
        resource = by_id.get(name)
        if "container" in spec:
            result.labelled += 1
            if resource is None or resource.kind == "folded":
                result.missing.append(name)
            elif resource.type != spec["type"]:
                result.type_mismatch.append(name)
            elif list(resource.container or ()) != list(spec["container"]):
                result.misplaced.append(name)
            else:
                result.correct += 1
        elif resource is None or resource.kind != "folded":
            result.folded_mismatch.append(name)
    labelled_ids = {str(name) for name in specs}
    result.extra = sorted(
        r.id for r in ir.resources if r.kind != "folded" and r.id not in labelled_ids
    )
    return result


def _safe_stack(name: str) -> bool:
    return bool(name) and "/" not in name and "\\" not in name and not name.startswith(".")


def score_dev(labels: list[dict[str, Any]], evals: Path) -> tuple[list[StackScore], list[str]]:
    """Parse and score every dev stack. A held-out label is skipped without its stack being read."""
    scores: list[StackScore] = []
    problems: list[str] = []
    for label in labels:
        if label.get("split") != "dev":
            continue
        stack = str(label["stack"])
        path = evals / STACKS / f"{stack}.yaml"
        if not _safe_stack(stack) or not path.is_file():
            problems.append(f"labels/{stack}.yaml: there is no stack file at {STACKS / stack}.yaml")
            continue
        scores.append(score_stack(label, load_ir(path)))
    return scores, problems


def totals(scores: list[StackScore]) -> Totals:
    return Totals(
        stacks=len(scores),
        labelled=sum(s.labelled for s in scores),
        correct=sum(s.correct for s in scores),
        misplaced=sum(len(s.misplaced) for s in scores),
        missing=sum(len(s.missing) for s in scores),
        extra=sum(len(s.extra) for s in scores),
        folded_mismatch=sum(len(s.folded_mismatch) for s in scores),
        type_mismatch=sum(len(s.type_mismatch) for s in scores),
        unaccounted=sum(s.unaccounted for s in scores),
        refused=sum(1 for s in scores if s.refused),
    )


def describe(score: StackScore) -> list[str]:
    """One line per kind of miss, for the log. Only dev stacks are ever described."""
    lines: list[str] = []
    for kind in ("misplaced", "missing", "extra", "folded_mismatch", "type_mismatch"):
        names = getattr(score, kind)
        if names:
            lines.append(f"{score.stack}: {kind.replace('_', ' ')}: {', '.join(names)}")
    if score.refused:
        lines.append(f"{score.stack}: the template was refused")
    return lines
