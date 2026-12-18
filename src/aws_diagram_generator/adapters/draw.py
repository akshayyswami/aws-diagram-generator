"""Draw one template to a `.drawio` file, and to SVG or PNG when asked.

The layout is Graphviz `dot` when it is installed. Without it, or when it fails, `auto` draws the
nested grid and writes a "not checked: layout-engine" line into the legend of the file, so the
reader of the picture knows. Exit codes: 0 done, 1 the template was refused, 3 something asked for
was not produced. (2 is a usage error, which the command line reports before getting here.)
"""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from aws_diagram_generator.adapters import drawio_cli, graphviz, safe_io
from aws_diagram_generator.adapters.files import load_ir
from aws_diagram_generator.core import layout as grid_module
from aws_diagram_generator.core.diagram import Diagram, build_diagram, with_notes
from aws_diagram_generator.core.dot import LayoutError
from aws_diagram_generator.core.drawio import to_drawio
from aws_diagram_generator.core.layout import Rect
from aws_diagram_generator.core.model import Ir, Options

LAYOUTS = ("auto", "dot", "grid")
MAX_EXPORT_BYTES = 64 * 1024 * 1024


@dataclass(frozen=True)
class DrawResult:
    exit_code: int
    messages: tuple[str, ...]  # lines for stderr, each starting "not checked" or "refused"
    written: tuple[Path, ...]
    summary: str = ""  # one line on what was drawn, folded and not checked; empty if not drawn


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


def _summary(ir: Ir) -> str:
    """One line: where every resource went, then how many things were not checked.

    The resource counts add up to the number of resources. "Not checked" counts notes, which can
    be about a resource that is also counted as drawn, so it is a separate sentence.
    """
    counts = ir.accounting()
    total = counts["template_resources"]
    boxes = counts["drawn"] + counts["generic"]
    drawn = f"{boxes} drawn" + (
        f" ({counts['generic']} without an icon)" if counts["generic"] else ""
    )
    # Only the codes are named. They are a fixed list, so no text of the template is repeated
    # here, and the agent that reads this line has no need to open the file to learn what they are.
    codes = sorted({note.code for note in ir.not_checked})
    kinds = f" ({', '.join(codes)})" if codes else ""
    line = (
        f"{total} {'resource' if total == 1 else 'resources'}: {drawn}, "
        f"{counts['folded']} folded. {len(ir.not_checked)} not checked{kinds}."
    )
    listed = counts["folded"] + len(ir.not_checked)
    return line + (" The legend lists the folded and not checked ones." if listed else "")


def draw(
    source: Path,
    output: Path,
    options: Options | None = None,
    layout: str = "auto",
    exports: tuple[str, ...] = (),
    force: bool = False,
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

    data = to_drawio(diagram, geometry).encode("utf-8")
    problem = place_file(output, data, force)
    if problem is not None:
        messages.append(problem)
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
                problem = _export(binary, output, target, fmt, force)
                if problem is None:
                    written.append(target)
                else:
                    messages.append(problem)
                    failed = True
    return DrawResult(3 if failed else 0, tuple(messages), tuple(written), _summary(ir))


def place_file(path: Path, data: bytes, force: bool) -> str | None:
    """Write `data` to `path` unless that would lose a file or write through a link.

    Returns the line for stderr when nothing was written, and None when the file is in place.
    """
    reason = safe_io.check_target(path, data, force)
    if reason is not None:
        return f"not written: {reason}"
    try:
        safe_io.write_target(path, data, replace=os.path.lexists(path))
    except OSError as error:
        return f"could not write {path} ({type(error).__name__})"
    return None


def _export(binary: str, source: Path, target: Path, fmt: str, force: bool) -> str | None:
    """Export `source` through draw.io into a private folder, then place it like any output.

    draw.io writes wherever it is told and follows links, so it is never pointed at a path in
    the folder being drawn. The result is read back and written by this tool's own guard.
    """
    with tempfile.TemporaryDirectory(prefix="aws-diagram-generator-") as folder:
        staged = Path(folder) / f"export.{fmt}"
        problem = drawio_cli.export(binary, source, staged, fmt)
        if problem is not None:
            return f"not checked: {fmt} export: {problem}"
        try:
            data = safe_io.read_regular(staged, MAX_EXPORT_BYTES + 1, follow_links=False)
        except OSError as error:
            return f"not checked: {fmt} export: could not read the result ({type(error).__name__})"
    if len(data) > MAX_EXPORT_BYTES:
        return f"not checked: {fmt} export: larger than {MAX_EXPORT_BYTES // (1024 * 1024)} MiB"
    return place_file(target, data, force)
