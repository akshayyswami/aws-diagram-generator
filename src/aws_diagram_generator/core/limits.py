"""Caps on what the tool will read. Templates are untrusted input.

The defaults are CloudFormation's own limits where it has one: a template is at most 1 MiB and a
stack has at most 500 resources. Nesting has no service limit, and real templates stay under
about 25 levels, so 64 leaves room.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Limits:
    """How much input the tool accepts before it refuses with "not checked"."""

    max_bytes: int = 1_048_576
    max_depth: int = 64
    max_resources: int = 500


DEFAULT_LIMITS = Limits()
