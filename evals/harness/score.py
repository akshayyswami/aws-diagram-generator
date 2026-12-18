"""The independent scorer: every contender is scored by this code from its `.drawio` file alone.

It reads the file and the hand labels. It never sees this tool's IR, layout or writer, so the tool,
the model-only baseline and cfn-diagram are measured with one ruler. Rules, all applied to every
contender in the same way:

- A box stands for a resource when one whole line of its label (after line breaks and markup are
  removed) is the resource's logical ID. A part of a line does not count.
- A frame is a box whose label is the logical ID of a VPC or subnet, or an availability zone name
  that the labels use in a chain. Nothing about its style matters.
- A resource's chain is the frames whose rectangle holds the centre of its box, outermost first.
  It comes from where the box is, not from its parent in the file, so a model that draws every
  box under the page is read the same as one that nests them.
- A second box with a label already used is a duplicate, not an invented box. A box for a resource
  the labels fold is reported as drawn though folded. A dashed or plain ellipse that matches
  nothing is a marker (an external reference, an "internet" icon) and is not invented. The legend
  of this tool, id `legend`, is skipped. Any other box that matches nothing is invented.
- Overlaps and crossings come from `drawfile`, the same method for every contender.
- A file that cannot be read scores no resource: every labelled resource counts as missing.
- Containment is not scored for a contender that draws no frame that holds another box, though its
  labels ask for some. An icon named like a VPC does not count: it holds nothing. That is "not
  scored", never 0.

`containment_no_az` leaves the availability zone frames out of both chains. cfn-diagram does not
draw them, and the figure shows how much of the gap is only that.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any

from harness import drawfile

FRAME_TYPES = frozenset({"AWS::EC2::VPC", "AWS::EC2::Subnet"})
_BREAK = re.compile(r"<\s*/?\s*(?:br|p|div)\b[^>]*>|\r?\n", re.IGNORECASE)
_TAG = re.compile(r"<[^>]*>")


@dataclass
class FileScore:
    stack: str
    labelled: int = 0
    chained: int = 0
    readable: bool = True
    reason: str = ""
    correct: int = 0
    correct_no_az: int = 0
    missing: list[str] = field(default_factory=list)
    misplaced: list[str] = field(default_factory=list)
    invented: list[str] = field(default_factory=list)
    folded_drawn: list[str] = field(default_factory=list)
    duplicates: int = 0
    markers: int = 0
    frames: int = 0
    holding: int = 0
    arrows: int = 0
    boxes: int = 0
    overlaps: int = 0
    crossings: int = 0
    problems: int = 0


def lines(label: str) -> list[str]:
    """The text lines of a label: line breaks honoured, markup and entities removed."""
    text = html.unescape(_TAG.sub("", _BREAK.sub("\n", label)))
    return [part.strip() for part in text.split("\n") if part.strip()]


def _unreadable(label: dict[str, Any], reason: str) -> FileScore:
    specs = _specs(label)
    drawn = sorted(name for name, spec in specs.items() if "container" in spec)
    return FileScore(
        stack=str(label["stack"]),
        labelled=len(drawn),
        chained=sum(1 for name in drawn if specs[name]["container"]),
        readable=False,
        reason=reason,
        missing=drawn,
    )


def _specs(label: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(name): spec for name, spec in label["resources"].items()}


def _frame_names(specs: dict[str, dict[str, Any]]) -> tuple[set[str], set[str]]:
    """The names that count as frames, and the part of them that is not a template resource."""
    in_chains = {
        str(name) for spec in specs.values() if "container" in spec for name in spec["container"]
    }
    frames = in_chains | {name for name, spec in specs.items() if spec.get("type") in FRAME_TYPES}
    return frames, in_chains - set(specs)


def _is_ellipse(cell: drawfile.Cell) -> bool:
    style = drawfile.style_of(cell)
    return "ellipse" in style or style.get("shape") == "ellipse"


def _holds(frame: drawfile.Box, inner: drawfile.Box) -> bool:
    """The frame is larger than the box and holds its centre. Equal sizes never nest."""
    if frame[2] * frame[3] <= inner[2] * inner[3]:
        return False
    cx, cy = inner[0] + inner[2] / 2, inner[1] + inner[3] / 2
    return frame[0] <= cx <= frame[0] + frame[2] and frame[1] <= cy <= frame[1] + frame[3]


def score_file(
    data: bytes | None, label: dict[str, Any], reason: str = "no file was produced"
) -> FileScore:
    """Score one file (or the lack of one) against one stack's label."""
    if data is None:
        return _unreadable(label, reason)
    try:
        drawing = drawfile.read(data)
        placed = drawfile.boxes(drawing)
        result = _score(drawing, placed, label)
    except drawfile.RefusedError as error:
        return _unreadable(label, str(error))
    return result


def _score(
    drawing: drawfile.Drawing, placed: dict[str, drawfile.Box], label: dict[str, Any]
) -> FileScore:
    specs = _specs(label)
    drawn = {name: spec for name, spec in specs.items() if "container" in spec}
    result = FileScore(
        stack=str(label["stack"]),
        labelled=len(drawn),
        chained=sum(1 for spec in drawn.values() if spec["container"]),
    )
    frame_names, az_names = _frame_names(specs)
    first: dict[str, str] = {}
    frame_boxes: list[tuple[str, str]] = []  # (name, cell id), in file order
    for cell in drawing.cells:
        if not cell.vertex or cell.id not in placed or cell.id == drawfile.LEGEND_ID:
            continue
        result.boxes += 1
        names = lines(cell.label)
        resource = next((name for name in names if name in specs), None)
        frame = next((name for name in names if name in frame_names), None)
        if resource is not None:
            if resource in first:
                result.duplicates += 1
                continue
            first[resource] = cell.id
            if "container" not in specs[resource]:
                result.folded_drawn.append(resource)
        if frame is not None:
            frame_boxes.append((frame, cell.id))
            result.frames += 1
        elif resource is None:
            if _is_ellipse(cell):
                result.markers += 1
            else:
                result.invented.append(" / ".join(names) or cell.id)
    order = {cell.id: index for index, cell in enumerate(drawing.cells)}
    for name, spec in sorted(drawn.items()):
        cell_id = first.get(name)
        if cell_id is None:
            result.missing.append(name)
            continue
        holders = [
            (-(placed[fid][2] * placed[fid][3]), order[fid], fname)
            for fname, fid in frame_boxes
            if fid != cell_id and _holds(placed[fid], placed[cell_id])
        ]
        chain = [fname for _, _, fname in sorted(holders)]
        wanted = [str(item) for item in spec["container"]]
        if chain == wanted:
            result.correct += 1
        else:
            result.misplaced.append(name)
        if _without(chain, az_names) == _without(wanted, az_names):
            result.correct_no_az += 1
    result.missing.sort()
    result.misplaced.sort()
    result.folded_drawn.sort()
    others = [
        cell.id
        for cell in drawing.cells
        if cell.vertex and cell.id in placed and cell.id != drawfile.LEGEND_ID
    ]
    result.holding = sum(
        1
        for _, fid in frame_boxes
        if any(other != fid and _holds(placed[fid], placed[other]) for other in others)
    )
    containers = _containers(drawing, {fid for _, fid in frame_boxes})
    result.overlaps = len(drawfile.overlaps(drawing, containers))
    result.crossings = len(drawfile.crossings(drawing))
    result.arrows = sum(
        1 for cell in drawing.cells if cell.edge and cell.source in placed and cell.target in placed
    )
    result.problems = len(drawfile.problems(drawing))
    return result


def _containers(drawing: drawfile.Drawing, frames: set[str]) -> frozenset[str]:
    """Boxes that may hold others: frames, boxes styled as containers, and boxes with children."""
    parents = {cell.parent for cell in drawing.cells if cell.vertex and cell.parent}
    styled = {cell.id for cell in drawing.cells if cell.vertex and drawfile.is_frame(cell)}
    return frozenset(frames | styled | {p for p in parents if p is not None})


def _without(chain: list[str], dropped: set[str]) -> list[str]:
    return [name for name in chain if name not in dropped]


def totals(scores: list[FileScore]) -> dict[str, Any]:
    """Sum a contender's files. Containment is None when it draws no frames its labels ask for."""
    labelled = sum(s.labelled for s in scores)
    frames = sum(s.frames for s in scores)
    holding = sum(s.holding for s in scores)
    needs_frames = sum(s.chained for s in scores) > 0
    scored = labelled > 0 and not (needs_frames and holding == 0)

    def share(count: int) -> Fraction | None:
        return Fraction(count, labelled) if scored else None

    correct, correct_no_az = sum(s.correct for s in scores), sum(s.correct_no_az for s in scores)
    return {
        "stacks": len(scores),
        "unreadable": sum(1 for s in scores if not s.readable),
        "labelled": labelled,
        "correct": correct,
        "correct_no_az": correct_no_az,
        "missing": sum(len(s.missing) for s in scores),
        "misplaced": sum(len(s.misplaced) for s in scores),
        "invented": sum(len(s.invented) for s in scores),
        "duplicates": sum(s.duplicates for s in scores),
        "folded_drawn": sum(len(s.folded_drawn) for s in scores),
        "markers": sum(s.markers for s in scores),
        "frames": frames,
        "holding": holding,
        "arrows": sum(s.arrows for s in scores),
        "boxes": sum(s.boxes for s in scores),
        "overlaps": sum(s.overlaps for s in scores),
        "crossings": sum(s.crossings for s in scores),
        "problems": sum(s.problems for s in scores),
        "containment": _as_float(share(correct)),
        "containment_no_az": _as_float(share(correct_no_az)),
    }


def _as_float(value: Fraction | None) -> float | None:
    return None if value is None else float(value)
