#!/usr/bin/env python3
"""Check that every icon name in core/shapes.py is a stencil in draw.io's AWS shape library.

draw.io is not bundled, so this reads the stencils from an installed copy of the desktop app, or
from an `aws4.xml` you point at. It is a local check, not part of `make check`:

    uv run python scripts/check-drawio-shapes.py [--stencils PATH_TO_aws4.xml]

Exit 0 when every name exists, 1 when one is missing, 2 when no stencil file can be found.
"""

from __future__ import annotations

import argparse
import json
import re
import struct
import sys
from pathlib import Path

from aws_diagram_generator.core import shapes

APP_ASAR = Path("/Applications/draw.io.app/Contents/Resources/app.asar")
STENCIL_PATH = "/drawio/src/main/webapp/stencils/aws4.xml"
NAME = re.compile(r'<shape [^>]*?name="([^"]+)"')


def stencils_from_asar(asar: Path) -> str | None:
    """Read one file out of an Electron .asar archive without unpacking the rest."""
    with asar.open("rb") as handle:
        handle.read(4)
        header_size = struct.unpack("<I", handle.read(4))[0]
        handle.read(4)
        json_len = struct.unpack("<I", handle.read(4))[0]
        header = json.loads(handle.read(json_len))
        node = header
        for part in STENCIL_PATH.strip("/").split("/"):
            node = node.get("files", {}).get(part)
            if node is None:
                return None
        handle.seek(8 + header_size + int(node["offset"]))
        return handle.read(int(node["size"])).decode("utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stencils", type=Path, help="an aws4.xml from draw.io")
    args = parser.parse_args()
    if args.stencils is not None:
        text = args.stencils.read_text(encoding="utf-8")
    elif APP_ASAR.is_file():
        text = stencils_from_asar(APP_ASAR) or ""
    else:
        text = ""
    names = {name.replace(" ", "_") for name in NAME.findall(text)}
    if not names:
        print("no AWS stencils found: install draw.io or pass --stencils", file=sys.stderr)
        return 2
    wanted = {s.icon for s in shapes.SHAPES.values()}
    wanted |= {look["icon"] for look in shapes.FRAME_STYLES.values() if look["icon"]}
    missing = sorted(wanted - names)
    for icon in missing:
        print(f"not a draw.io AWS stencil: {icon}", file=sys.stderr)
    print(f"{len(wanted) - len(missing)} of {len(wanted)} icons found among {len(names)} stencils")
    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
