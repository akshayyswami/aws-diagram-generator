"""Export a `.drawio` file to SVG or PNG with the draw.io desktop program, if it is installed.

draw.io is a separate program. It is looked for on the PATH and in its usual install folders, and
it is run only when the person asks for an SVG or a PNG. Nothing is downloaded or installed here.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

FORMATS = ("svg", "png")
TIMEOUT_SECONDS = 180
KNOWN_PLACES = (
    Path("/Applications/draw.io.app/Contents/MacOS/draw.io"),
    Path("/opt/drawio/drawio"),
    Path("/usr/bin/drawio"),
    Path("C:/Program Files/draw.io/draw.io.exe"),
)


def find_drawio() -> str | None:
    for name in ("drawio", "draw.io"):
        found = shutil.which(name)
        if found is not None:
            return found
    for place in KNOWN_PLACES:
        if place.is_file():
            return str(place)
    return None


def export(binary: str, source: Path, target: Path, fmt: str) -> str | None:
    """Export `source` to `target`. Returns what went wrong, or None when the file is there."""
    if fmt not in FORMATS:
        raise ValueError(f"format must be one of {', '.join(FORMATS)}")
    try:
        done = subprocess.run(  # noqa: S603  (fixed argv, no shell, paths are arguments)
            # Absolute paths, so a name that starts with "-" cannot be read as a flag.
            [binary, "-x", "-f", fmt, "-o", str(target.resolve()), str(source.resolve())],
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return f"draw.io could not be run ({type(error).__name__})"
    if done.returncode != 0:
        return f"draw.io failed: {(done.stderr or done.stdout).strip()[:300]}"
    if not target.is_file() or target.stat().st_size == 0:
        return "draw.io wrote no file"
    return None
