"""Open files without following links and without blocking on pipes, devices or sockets.

The folder a template comes from is not trusted. It can hold a link where an output file would
go, or a pipe where a template would be. So a file is opened without waiting for a writer, its
type is read from the open file (not from its name, which can change between a check and the
open), and a file this tool writes is opened without following a link.
"""

from __future__ import annotations

import errno
import os
import stat
from pathlib import Path

_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_NONBLOCK = getattr(os, "O_NONBLOCK", 0)


class NotRegularFileError(OSError):
    """The path is a pipe, a device, a socket or a folder, not a file."""


def _open_regular(path: Path, flags: int) -> int:
    """Open `path`, and close it again with an error unless it is a regular file."""
    descriptor = os.open(path, flags | _NONBLOCK)
    try:
        mode = os.fstat(descriptor).st_mode
        if stat.S_ISDIR(mode):
            raise IsADirectoryError(errno.EISDIR, "is a folder", str(path))
        if not stat.S_ISREG(mode):
            raise NotRegularFileError(errno.EINVAL, "not a regular file", str(path))
    except BaseException:
        os.close(descriptor)
        raise
    return descriptor


def read_regular(path: Path, limit: int, follow_links: bool = True) -> bytes:
    """Read at most `limit` bytes of a regular file. Raises OSError for anything else."""
    descriptor = _open_regular(path, os.O_RDONLY | (0 if follow_links else _NOFOLLOW))
    with os.fdopen(descriptor, "rb") as handle:
        return handle.read(limit)


def check_target(path: Path, data: bytes, force: bool) -> str | None:
    """Why `data` must not be written to `path`, or None when it may be.

    A link is never written through, and neither is anything that is not a regular file, with or
    without `force`. A regular file that holds other bytes is kept unless `force` is given.
    """
    try:
        mode = os.lstat(path).st_mode
    except FileNotFoundError:
        return None
    except OSError as error:
        return f"{path} could not be checked ({type(error).__name__})"
    if stat.S_ISLNK(mode):
        return f"{path} is a symbolic link, and this tool does not write through links"
    if not stat.S_ISREG(mode):
        return f"{path} is not a regular file"
    if force:
        return None
    try:
        existing = read_regular(path, len(data) + 1, follow_links=False)
    except OSError:
        return f"{path} exists, use --force to replace it"
    return None if existing == data else f"{path} exists, use --force to replace it"


def write_target(path: Path, data: bytes, replace: bool) -> None:
    """Write `data` to `path` without following a link. Raises OSError when it cannot.

    With `replace` False the file must not exist yet, so a file created after the check is not
    overwritten. With `replace` True an existing regular file is emptied first.
    """
    flags = os.O_WRONLY | os.O_CREAT | _NOFOLLOW | _NONBLOCK
    flags |= 0 if replace else os.O_EXCL
    descriptor = os.open(path, flags, 0o666)
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise NotRegularFileError(errno.EINVAL, "not a regular file", str(path))
        os.ftruncate(descriptor, 0)
        view = memoryview(data)
        while view:
            view = view[os.write(descriptor, view) :]
    finally:
        os.close(descriptor)
