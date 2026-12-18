"""Draw one template to a `.drawio` file, and to SVG or PNG when asked.

The layout is Graphviz `dot` when it is installed. Without it, or when it fails, `auto` draws the
nested grid and writes a "not checked: layout-engine" line into the legend of the file, so the
reader of the picture knows. Exit codes: 0 done, 1 the template was refused, 3 something asked for
was not produced. (2 is a usage error, which the command line reports before getting here.)
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from aws_diagram_generator.adapters import drawio_cli, graphviz
from aws_diagram_generator.adapters.files import load_ir
from aws_diagram_generator.core import layout as grid_module
from aws_diagram_generator.core.diagram import Diagram, build_diagram, with_notes
from aws_diagram_generator.core.dot import LayoutError
from aws_diagram_generator.core.drawio import to_drawio
from aws_diagram_generator.core.layout import Rect
from aws_diagram_generator.core.model import Options

LAYOUTS = ("auto", "dot", "grid")


@dataclass(frozen=True)
class DrawResult:
    exit_code: int
    messages: tuple[str, ...]  # lines for stderr, each starting "not checked" or "refused"
    written: tuple[Path, ...]


def _place(diagram: Diagram, layout: str) -> tuple[dict[str, Rect] | None, tuple[str, str] | None]:
    """The rectangles, and a note when the engine asked for was not the one used."""
    if layout == "grid":
        return grid_module.grid_layout(diagram), None
    try:
        return graphviz.graphviz_layout(diagram), None
    except LayoutError as error:
        reason = str(error)
    if layout == "dot":
        return None, ("layout-engine", reason)
    return grid_module.grid_layout(diagram), ("layout-engine", f"{reason}, drew a nested grid")


def draw(
    source: Path,
    output: Path,
    options: Options | None = None,
    layout: str = "auto",
    exports: tuple[str, ...] = (),
) -> DrawResult:
    if layout not in LAYOUTS:
        raise ValueError(f"layout must be one of {', '.join(LAYOUTS)}")
    for fmt in exports:
        if fmt not in drawio_cli.FORMATS:
            raise ValueError(f"format must be one of {', '.join(drawio_cli.FORMATS)}")

    ir = load_ir(source, options=options)
    if ir.refused:
        lines = tuple(f"refused: {note.code}: {note.detail}" for note in ir.not_checked)
        return DrawResult(1, lines, ())

    diagram = build_diagram(ir)
    geometry, note = _place(diagram, layout)
    messages: list[str] = []
    if note is not None:
        messages.append(f"not checked: {note[0]}: {note[1]}")
    if geometry is None:
        messages.append("nothing was written")
        return DrawResult(3, tuple(messages), ())
    if note is not None:
        diagram = with_notes(diagram, (note,))

    try:
        output.write_text(to_drawio(diagram, geometry), encoding="utf-8", newline="\n")
    except OSError as error:
        messages.append(f"could not write {output} ({type(error).__name__})")
        return DrawResult(3, tuple(messages), ())
    written = [output]

    failed = False
    if exports:
        binary = drawio_cli.find_drawio()
        if binary is None:
            messages.append("not checked: draw.io not found, wrote the .drawio file only")
            failed = True
        else:
            for fmt in exports:
                target = output.with_suffix(f".{fmt}")
                problem = drawio_cli.export(binary, output, target, fmt)
                if problem is None:
                    written.append(target)
                else:
                    messages.append(f"not checked: {fmt} export: {problem}")
                    failed = True
    return DrawResult(3 if failed else 0, tuple(messages), tuple(written))
