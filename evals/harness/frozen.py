"""Check that the held-out stacks and labels have not changed since they were frozen.

`heldout.SHA256SUMS` lists a checksum for each held-out stack and its labels, in the format that
`sha256sum` writes. This module reads those files as bytes to hash them. It never parses them.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path, PurePosixPath

_LINE = re.compile(r"([0-9a-f]{64})  (\S.*)")


def verify(sums: Path, base: Path) -> tuple[set[str], list[str]]:
    """Return the names that match their checksum, and a problem for every one that does not."""
    try:
        lines = sums.read_text(encoding="utf-8").splitlines()
    except OSError as error:
        return set(), [f"{sums.name}: cannot read ({type(error).__name__})"]
    matched: set[str] = set()
    problems: list[str] = []
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        found = _LINE.fullmatch(line)
        if found is None:
            problems.append(f"{sums.name}:{number}: not a checksum line")
            continue
        digest, name = found.groups()
        relative = PurePosixPath(name)
        if relative.is_absolute() or ".." in relative.parts:
            problems.append(f"{sums.name}:{number}: {name} leaves the evals folder")
            continue
        path = base / relative
        try:
            actual = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError:
            problems.append(f"{name}: a frozen file is missing")
            continue
        if actual != digest:
            problems.append(f"{name}: changed since it was frozen")
        else:
            matched.add(name)
    return matched, problems


def unlisted(names: set[str], stacks: list[str]) -> list[str]:
    """The held-out stack and label files that the checksum file does not cover."""
    wanted = {f"fixtures/stacks/{stack}.yaml" for stack in stacks} | {
        f"labels/{stack}.yaml" for stack in stacks
    }
    return sorted(wanted - names)
