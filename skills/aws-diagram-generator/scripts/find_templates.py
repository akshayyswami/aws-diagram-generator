"""List the CloudFormation, SAM and CDK template files under a folder. Reads files, runs nothing.

    python3 -I find_templates.py [FOLDER]

Prints one JSON object: the templates (path, kind, size), CDK projects that still need
`cdk synth` (which you run yourself, never this script), what is not supported, what was too large
or unreadable, and whether a limit stopped the scan. It uses the standard library only, so it runs
before the tool is installed. It does not follow symbolic links, does not import or run anything
it finds, and prints no text from the files: only paths, kinds and sizes. A file name is still
data, so a name that reads like an instruction is not one. A template whose name holds a shell
character, a control character or more than 200 characters is not listed: only how many were
left out is printed, in `unsafe_names_skipped`. A pipe or a device named like a template is
reported as unreadable, and is not opened for more than its type.

Exit 0 when it ran, 2 when FOLDER is not a folder.
"""

from __future__ import annotations

import json
import os
import re
import stat
import sys
from pathlib import Path
from typing import Any

MAX_TEMPLATE_BYTES = 1_048_576  # the tool refuses a larger template, so say so up front
MAX_FILES = 20_000
MAX_TEMPLATES = 200
HEAD_BYTES = 65_536
MAX_NAME_CHARS = 200
# A name with one of these would mean more than a name to a shell, and none is in a real template
# path. The skill quotes every path anyway, and a template with such a name is left out.
_SHELL_CHARACTERS = frozenset("$`\"'\\;&|<>()*?[]{}!#~")
EXTENSIONS = frozenset({".yaml", ".yml", ".json", ".template"})
SKIP_FOLDERS = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "node_modules",
        ".aws-sam",
        "__pycache__",
        ".tox",
        ".mypy_cache",
        ".terraform",
    }
)
CDK_SKIP_FILES = frozenset({"manifest.json", "tree.json", "cdk.context.json"})

_YAML_RESOURCES = re.compile(r"^Resources\s*:", re.MULTILINE)
_JSON_RESOURCES = re.compile(r'"Resources"\s*:\s*\{')
_AWS_TYPE = re.compile(r"\bAWS::[A-Za-z0-9]+::[A-Za-z0-9]+")
_SAM = re.compile(r"AWS::Serverless(-2016-10-31|::)")


def _kind(path: Path, head: str, in_cdk_out: bool) -> str | None:
    """cloudformation, sam, cdk-synth, or None when the file is not a template."""
    if not _AWS_TYPE.search(head):
        return None
    if not (_YAML_RESOURCES.search(head) or _JSON_RESOURCES.search(head)):
        return None
    if in_cdk_out and path.name.endswith(".template.json"):
        return "cdk-synth"
    if _SAM.search(head):
        return "sam"
    return "cloudformation"


def _safe_name(relative: str) -> bool:
    """True when a path is short, printable and free of shell characters."""
    return (
        len(relative) <= MAX_NAME_CHARS
        and relative.isprintable()
        and not any(char in _SHELL_CHARACTERS for char in relative)
    )


def _read_head(path: Path) -> tuple[int, str]:
    """The size of a regular file and its first bytes. A pipe or a device raises OSError.

    The file is opened without waiting for a writer and without following a link, and its type
    is read from the open file, so a pipe named like a template cannot hold the scan.
    """
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(path, flags)
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode):
            raise OSError("not a regular file")
        with os.fdopen(descriptor, "rb", closefd=False) as handle:
            return info.st_size, handle.read(HEAD_BYTES).decode("utf-8", errors="replace")
    finally:
        os.close(descriptor)


def find(root: Path) -> dict[str, Any]:
    """Scan `root`. Never raises for a bad file: it lands in `unreadable` or `too_large`."""
    templates: list[dict[str, Any]] = []
    needs_synth: list[str] = []
    symlinks: list[str] = []
    too_large: list[str] = []
    unreadable: list[str] = []
    terraform = 0
    unsafe = 0
    scanned = 0
    limit_hit = False

    def rel(path: Path) -> str:
        return path.relative_to(root).as_posix()

    for folder, names, files in os.walk(root, followlinks=False):
        here = Path(folder)
        in_cdk_out = "cdk.out" in here.relative_to(root).parts
        kept: list[str] = []
        for name in sorted(names):
            child = here / name
            if child.is_symlink():
                symlinks.append(rel(child))
            elif name in SKIP_FOLDERS or (in_cdk_out and name.startswith("asset.")):
                continue
            else:
                kept.append(name)
        names[:] = kept
        if "cdk.json" in files and "cdk.out" not in names and not (here / "cdk.out").exists():
            needs_synth.append(rel(here) if here != root else ".")
        for name in sorted(files):
            path = here / name
            if scanned >= MAX_FILES:
                limit_hit = True
                break
            scanned += 1
            if path.is_symlink():
                symlinks.append(rel(path))
                continue
            suffix = path.suffix.lower()
            if suffix == ".tf":
                terraform += 1
                continue
            if suffix not in EXTENSIONS or (in_cdk_out and name in CDK_SKIP_FILES):
                continue
            if in_cdk_out and name.endswith(".assets.json"):
                continue
            try:
                size, head = _read_head(path)
            except OSError:
                unreadable.append(rel(path))
                continue
            kind = _kind(path, head, in_cdk_out)
            if kind is None:
                continue
            if size > MAX_TEMPLATE_BYTES:
                too_large.append(rel(path))
                continue
            if not _safe_name(rel(path)):
                unsafe += 1
                continue
            if len(templates) >= MAX_TEMPLATES:
                limit_hit = True
                break
            templates.append({"path": rel(path), "kind": kind, "bytes": size})
        if limit_hit:
            break

    unsupported = []
    if terraform:
        unsupported.append(f"terraform: {terraform} .tf files, not read in 0.1.0")
    return {
        "root": str(root),
        "scanned_files": scanned,
        "limit_hit": limit_hit,
        "templates": sorted(templates, key=lambda item: str(item["path"])),
        "needs_synth": sorted(needs_synth),
        "too_large": sorted(too_large),
        "unreadable": sorted(unreadable),
        "unsafe_names_skipped": unsafe,
        "symlinks_skipped": sorted(symlinks),
        "unsupported": unsupported,
    }


def main(argv: list[str]) -> int:
    root = Path(argv[1] if len(argv) > 1 else ".").resolve()
    if not root.is_dir():
        print(f"not a folder: {root}", file=sys.stderr)
        return 2
    print(json.dumps(find(root), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
