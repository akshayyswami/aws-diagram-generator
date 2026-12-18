"""How cfn-diagram is run for the baseline. This module runs nothing.

The package is `@mhlabs/cfn-diagram`, pinned to one version, installed once with
`npm install --ignore-scripts` in a folder outside this repository, and removed afterwards. Only its
`draw.io` command is used, in CI mode, on one local template at a time. Never its `browse` command
(it reads AWS), never a `--stacks` or CDK option (a template with a top-level `app` key makes it run
`cdk synth`, and a nested stack with `StackImport` calls AWS; none of the 15 fixtures has either).

The run goes in an empty home folder with no AWS variables, and on macOS inside a sandbox profile
that denies all network access and every write outside the output folder and that home, so an
unexpected request fails loudly instead of going out.
"""

from __future__ import annotations

from pathlib import Path

PACKAGE = "@mhlabs/cfn-diagram"
VERSION = "1.1.40"
TIMEOUT_SECONDS = 180


def command(node: str, index_js: str, template: Path, output: Path) -> list[str]:
    """The `draw.io` command for one template. Paths are absolute, so none reads as a flag."""
    return [node, index_js, "draw.io", "-c", "-t", str(template), "-o", str(output)]


def environment(path: str, home: str) -> dict[str, str]:
    """Nothing but a search path and an empty home: no AWS variable, no token, no editor."""
    return {"PATH": path, "HOME": home}


def _quote(path: Path) -> str:
    return str(path).replace("\\", "\\\\").replace('"', '\\"')


def sandbox_profile(output_dir: Path, home_dir: Path) -> str:
    """A macOS sandbox profile: no network, and writes only under two folders (and /dev, temp)."""
    return (
        "(version 1)\n"
        "(allow default)\n"
        "(deny network*)\n"
        "(deny file-write* (require-not (require-any\n"
        f'  (subpath "{_quote(output_dir)}")\n'
        f'  (subpath "{_quote(home_dir)}")\n'
        '  (subpath "/dev")\n'
        '  (subpath "/private/var/folders"))))\n'
    )


def wrap(words: list[str], profile: Path | None) -> list[str]:
    """Run the command under `sandbox-exec` when there is a profile."""
    return words if profile is None else ["sandbox-exec", "-f", str(profile), *words]
