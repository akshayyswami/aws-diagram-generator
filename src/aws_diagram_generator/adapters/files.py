"""Read a template file and hand its bytes to the core.

The file is read up to the size limit plus one byte. A larger file is refused as `too-large`
without reading the rest of it, so a huge file cannot fill memory. Nothing in the file is run.
"""

from __future__ import annotations

from pathlib import Path

from aws_diagram_generator.core.build import build_ir
from aws_diagram_generator.core.limits import DEFAULT_LIMITS, Limits
from aws_diagram_generator.core.model import Ir, NotChecked, Options


def read_limited(path: Path, limits: Limits = DEFAULT_LIMITS) -> bytes:
    """Return at most `max_bytes + 1` bytes of the file. Raises OSError when it cannot be read."""
    with path.open("rb") as handle:
        return handle.read(limits.max_bytes + 1)


def load_ir(path: Path, limits: Limits = DEFAULT_LIMITS, options: Options | None = None) -> Ir:
    """Read `path` and build its IR. A file that cannot be read is refused, not raised."""
    try:
        data = read_limited(path, limits)
    except OSError as error:
        reason = type(error).__name__
        return Ir(
            options or Options(),
            (),
            (),
            (),
            (),
            (NotChecked("unreadable", None, f"the file could not be read: {reason}"),),
            (),
        )
    return build_ir(data, limits, options)
