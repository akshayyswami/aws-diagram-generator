"""Caps on what the tool will read. Templates are untrusted input.

The defaults are CloudFormation's own limits where it has one: a template is at most 1 MiB and a
stack has at most 500 resources. Nesting has no service limit, and real templates stay under
about 25 levels, so 64 leaves room. References have no service limit. The 15 stacks of the
evals have at most 21 arrows each, so 1,500 arrows and 1,000 imported names are far above
any real template. They are also low enough for Graphviz: on 500 resources it took 2 seconds at
2,000 arrows and ran past 2 minutes at 3,000.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Limits:
    """How much input the tool accepts before it refuses with "not checked"."""

    max_bytes: int = 1_048_576
    max_depth: int = 64
    max_resources: int = 500
    max_edges: int = 1_500
    max_externals: int = 1_000


DEFAULT_LIMITS = Limits()
