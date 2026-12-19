"""The intermediate representation (IR): what every later stage reads.

Every resource of the template is in the IR exactly once, as drawn, generic (a box with no icon)
or folded (counted and listed, not drawn). A resource that is none of these is `unaccounted`, and
that count must be 0. Every "not checked" reason is data here, not a log line, so the writer can
draw it and the evals can count it.

The serialised form is canonical: sorted, no paths, no timestamps. The same template gives the
same bytes whatever the file format or key order.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from aws_diagram_generator.core.catalog import Kind

SCHEMA = 1

# A template refused for one of these is not drawn at all: no partial picture.
REFUSAL_CODES = frozenset(
    {
        "alias",
        "duplicate-key",
        "frame-name-clash",
        "not-a-template",
        "parse-error",
        "too-deep",
        "too-large",
        "too-many-edges",
        "too-many-imports",
        "too-many-resources",
        "unreadable",
        "unsafe-tag",
    }
)


@dataclass(frozen=True)
class Options:
    """Frames that a template cannot know. Both are off by default."""

    account: str | None = None
    region: str | None = None


@dataclass(frozen=True)
class Resource:
    """One resource of the template. `container` is its chain of frames, outermost first."""

    id: str
    type: str
    kind: Kind
    frame: bool
    container: tuple[str, ...] | None  # None for a folded resource: it has no place
    conditional: bool
    fold_reason: str | None


@dataclass(frozen=True)
class Frame:
    """A box that holds other boxes: account, region, VPC, availability zone or subnet."""

    kind: str
    name: str
    parent: tuple[str, ...]


@dataclass(frozen=True)
class Edge:
    """An arrow between two drawn resources. `via` says which rules gave it."""

    source: str
    target: str
    via: tuple[str, ...]


@dataclass(frozen=True)
class External:
    """A name exported by another stack and imported here with `Fn::ImportValue`."""

    name: str
    used_by: tuple[str, ...]


@dataclass(frozen=True, order=True)
class NotChecked:
    """Something the tool could not verify. It never guesses: it says so, with a code."""

    code: str
    subject: str | None
    detail: str


@dataclass(frozen=True)
class Ir:
    options: Options
    resources: tuple[Resource, ...]
    frames: tuple[Frame, ...]
    edges: tuple[Edge, ...]
    externals: tuple[External, ...]
    not_checked: tuple[NotChecked, ...]
    unaccounted: tuple[str, ...]

    @property
    def refused(self) -> bool:
        return any(note.code in REFUSAL_CODES for note in self.not_checked)

    @property
    def exit_code(self) -> int:
        """1 when the template was refused, else 0. Other "not checked" notes do not fail a run."""
        return 1 if self.refused else 0

    @property
    def codes(self) -> frozenset[str]:
        return frozenset(note.code for note in self.not_checked)

    def accounting(self) -> dict[str, Any]:
        by_reason: dict[str, int] = {}
        for resource in self.resources:
            if resource.fold_reason is not None:
                by_reason[resource.fold_reason] = by_reason.get(resource.fold_reason, 0) + 1
        kinds = [resource.kind for resource in self.resources]
        return {
            "drawn": kinds.count("drawn"),
            "folded": kinds.count("folded"),
            "folded_by_reason": dict(sorted(by_reason.items())),
            "generic": kinds.count("generic"),
            "template_resources": len(self.resources) + len(self.unaccounted),
            "unaccounted": len(self.unaccounted),
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "accounting": self.accounting(),
            "edges": [
                {"source": e.source, "target": e.target, "via": list(e.via)} for e in self.edges
            ],
            "externals": [{"name": x.name, "used_by": list(x.used_by)} for x in self.externals],
            "frames": [
                {"kind": f.kind, "name": f.name, "parent": list(f.parent)} for f in self.frames
            ],
            "not_checked": [
                {"code": n.code, "detail": n.detail, "subject": n.subject} for n in self.not_checked
            ],
            "options": {"account": self.options.account, "region": self.options.region},
            "refused": self.refused,
            "resources": [
                {
                    "conditional": r.conditional,
                    "container": None if r.container is None else list(r.container),
                    "fold_reason": r.fold_reason,
                    "frame": r.frame,
                    "id": r.id,
                    "kind": r.kind,
                    "type": r.type,
                }
                for r in self.resources
            ],
            "schema": SCHEMA,
            "unaccounted": list(self.unaccounted),
        }

    def to_json(self) -> str:
        """Canonical JSON: the bytes compared by the determinism evals."""
        return json.dumps(self.to_dict(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"
