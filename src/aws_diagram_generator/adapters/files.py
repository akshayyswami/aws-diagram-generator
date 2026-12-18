"""Read a template file and hand its bytes to the core.

The file is read up to the size limit plus one byte. A larger file is refused as `too-large`
without reading the rest of it, so a huge file cannot fill memory. Nothing in the file is run.
"""

from __future__ import annotations

from pathlib import Path

from aws_diagram_generator.adapters.safe_io import NotRegularFileError, read_regular
from aws_diagram_generator.core.build import build_ir
from aws_diagram_generator.core.limits import DEFAULT_LIMITS, Limits
from aws_diagram_generator.core.model import Ir, NotChecked, Options


def read_limited(path: Path, limits: Limits = DEFAULT_LIMITS) -> bytes:
    """Return at most `max_bytes + 1` bytes of the file. Raises OSError when it cannot be read."""
    return read_regular(path, limits.max_bytes + 1)


def _why(error: OSError) -> str:
    """The reason a file could not be read, in words a person can act on."""
    if isinstance(error, FileNotFoundError):
        return "no such file"
    if isinstance(error, IsADirectoryError):
        return (
            "is a folder, not a file. Pass one template file "
            "(for CDK, a .template.json file in cdk.out)"
        )
    if isinstance(error, NotRegularFileError):
        return "not a regular file (a pipe, a device or a socket)"
    if isinstance(error, PermissionError):
        return "permission denied"
    return f"the file could not be read ({type(error).__name__})"


def load_ir(path: Path, limits: Limits = DEFAULT_LIMITS, options: Options | None = None) -> Ir:
    """Read `path` and build its IR. A file that cannot be read is refused, not raised."""
    try:
        data = read_limited(path, limits)
    except OSError as error:
        return Ir(
            options or Options(),
            (),
            (),
            (),
            (),
            (NotChecked("unreadable", None, _why(error)),),
            (),
        )
    return build_ir(data, limits, options)
