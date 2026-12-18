"""Draw the dev stacks with a layout and measure the files that come out.

The numbers come from the `.drawio` text read back with `drawfile`, not from the tool's own model.
The only thing taken from the IR is the check that the writer was faithful: every box has the
frames around it that the IR says, and the boxes are the ones the IR says.

Only dev stacks are drawn here. The held-out stacks are drawn for the first time in M3.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from aws_diagram_generator.adapters.files import load_ir
from aws_diagram_generator.core import layout as grid_module
from aws_diagram_generator.core.diagram import build_diagram
from aws_diagram_generator.core.drawio import to_drawio
from aws_diagram_generator.core.model import Ir
from harness import drawfile, score
from harness.containment import STACKS, _safe_stack
from harness.layouts import Layout


@dataclass
class Drawn:
    stack: str
    boxes: int = 0
    arrows: int = 0
    overlaps: int = 0
    crossings: int = 0
    problems: list[str] = field(default_factory=list)
    unfaithful: list[str] = field(default_factory=list)
    cramped_titles: int = 0
    width: int = 0
    height: int = 0
    sha256: str = ""
    refused: bool = False


def dev_stack_paths(labels: list[dict[str, Any]], evals: Path) -> list[tuple[str, Path]]:
    """Names and paths of the dev stacks, in name order. Held-out stacks are never listed."""
    names = sorted(str(label["stack"]) for label in labels if label.get("split") == "dev")
    return [(n, evals / STACKS / f"{n}.yaml") for n in names if _safe_stack(n)]


def faithful(ir: Ir, drawing: drawfile.Drawing) -> list[str]:
    """Where the file differs from the IR: wrong frames around a box, or other boxes."""
    by_label = {cell.id: cell.label for cell in drawing.cells if cell.vertex}
    in_file = {
        by_label[cid]: tuple(by_label[f] for f in chain)
        for cid, chain in drawfile.resources(drawing).items()
    }
    wanted = {
        r.id: tuple(r.container or ()) for r in ir.resources if r.kind != "folded" and not r.frame
    }
    wanted.update({external.name: () for external in ir.externals})
    found: list[str] = []
    for name in sorted(set(wanted) | set(in_file)):
        if name not in in_file:
            found.append(f"{name}: not in the file")
        elif name not in wanted:
            found.append(f"{name}: in the file but not in the IR")
        elif in_file[name] != wanted[name]:
            found.append(
                f"{name}: frames {list(in_file[name])} but the IR says {list(wanted[name])}"
            )
    return found


def cramped_titles(drawing: drawfile.Drawing) -> int:
    """Frames too narrow for their own title, which would be cut off when drawn."""
    return sum(
        1
        for cell in drawing.cells
        if cell.vertex
        and drawfile.is_frame(cell)
        and cell.geometry is not None
        and cell.geometry[2] < grid_module.title_width(cell.label)
    )


def draw_one(name: str, path: Path, layout: Layout) -> tuple[Drawn, bytes]:
    ir = load_ir(path)
    result = Drawn(name, refused=ir.refused)
    if ir.refused:
        return result, b""
    diagram = build_diagram(ir)
    geometry = layout(diagram)
    data = to_drawio(diagram, geometry).encode()
    drawing = drawfile.read(data)
    result.problems = drawfile.problems(drawing)
    result.sha256 = hashlib.sha256(data).hexdigest()
    result.boxes = sum(1 for cell in drawing.cells if cell.vertex)
    result.arrows = sum(1 for cell in drawing.cells if cell.edge)
    result.width, result.height = grid_module.bounds(diagram, geometry)
    if not result.problems:
        result.overlaps = len(drawfile.overlaps(drawing))
        result.crossings = len(drawfile.crossings(drawing))
        result.unfaithful = faithful(ir, drawing)
        result.cramped_titles = cramped_titles(drawing)
    return result, data


def draw_dev(
    stacks: list[tuple[str, Path]], layout: Layout, out: Path | None = None
) -> list[Drawn]:
    """Draw every dev stack. With `out`, the files are written there (a folder outside the repo)."""
    results: list[Drawn] = []
    for name, path in stacks:
        drawn, data = draw_one(name, path, layout)
        results.append(drawn)
        if out is not None and data:
            (out / f"{name}.drawio").write_bytes(data)
    return results


def totals(results: list[Drawn]) -> dict[str, int]:
    return {
        "stacks": len(results),
        "boxes": sum(r.boxes for r in results),
        "arrows": sum(r.arrows for r in results),
        "overlaps": sum(r.overlaps for r in results),
        "crossings": sum(r.crossings for r in results),
        "problems": sum(len(r.problems) for r in results),
        "unfaithful": sum(len(r.unfaithful) for r in results),
        "cramped_titles": sum(r.cramped_titles for r in results),
        "refused": sum(1 for r in results if r.refused),
        "area": sum(r.width * r.height for r in results),
    }


def digest(results: list[Drawn]) -> str:
    """One hash over every file, in stack order: equal digests mean equal bytes."""
    joined = "\n".join(f"{r.stack} {r.sha256}" for r in results)
    return hashlib.sha256(joined.encode()).hexdigest()


def file_scores(
    stacks: list[tuple[str, Path]], by_label: dict[str, dict[str, Any]], layout: Layout
) -> list[score.FileScore]:
    """Draw each dev stack and score the file with the scorer that sees the file only."""
    found: list[score.FileScore] = []
    for name, path in stacks:
        _, data = draw_one(name, path, layout)
        found.append(score.score_file(data or None, by_label[name], reason="the tool refused it"))
    return found
